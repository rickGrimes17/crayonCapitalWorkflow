#!/usr/bin/env python3
"""Run the repository's fixed Gemini TTS pipeline from a JSON episode config."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any


DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "Koda"
MAX_WORDS_PER_REQUEST = 600
MAX_REQUESTS_PER_RUN = 10
MIN_REQUEST_INTERVAL_SECONDS = 22.0
PAUSE_TAG = re.compile(r"<[^>]*>")


class ConfigError(ValueError):
    """Invalid or unsupported episode configuration."""


def read_config(path: Path) -> dict[str, Any]:
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {path}") from exc
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Could not read valid UTF-8 JSON from {path}: {exc}") from exc

    if not isinstance(config, dict):
        raise ConfigError("Config root must be a JSON object")
    if type(config.get("schema_version")) is not int or config["schema_version"] != 1:
        raise ConfigError("schema_version must be 1")
    model = config.get("model")
    if model != DEFAULT_MODEL:
        raise ConfigError(f"Unsupported model {model!r}; production executor is locked to {DEFAULT_MODEL!r}")
    voice = config.get("voice")
    if not isinstance(voice, str) or not voice.strip() or len(voice) > 80:
        raise ConfigError("voice must be a non-empty string of at most 80 characters")
    blocks = config.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ConfigError("blocks must be a non-empty array")

    clean_blocks = []
    total_words = 0
    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            raise ConfigError(f"blocks[{index - 1}] must be an object")
        style, text = block.get("style"), block.get("text")
        if not isinstance(style, str) or not style.strip() or len(style) > 1000:
            raise ConfigError(f"blocks[{index - 1}].style must be non-empty text (max 1000 characters)")
        if not isinstance(text, str) or not text.strip():
            raise ConfigError(f"blocks[{index - 1}].text must be non-empty text")
        word_count = len(text.split())
        if word_count > MAX_WORDS_PER_REQUEST:
            raise ConfigError(
                f"blocks[{index - 1}] contains {word_count} words; split it into blocks of at most "
                f"{MAX_WORDS_PER_REQUEST} words to keep requests within the configured limit"
            )
        total_words += word_count
        clean_blocks.append({"style": style.strip(), "text": text.strip()})

    if total_words == 0:
        raise ConfigError("Narration contains no words")
    config["voice"] = voice.strip()
    config["blocks"] = clean_blocks
    return config


def batch_blocks(blocks: list[dict[str, str]]) -> list[list[dict[str, str]]]:
    batches: list[list[dict[str, str]]] = []
    current: list[dict[str, str]] = []
    current_words = 0
    for block in blocks:
        words = len(block["text"].split())
        if current and current_words + words > MAX_WORDS_PER_REQUEST:
            batches.append(current)
            current, current_words = [], 0
        current.append(block)
        current_words += words
    if current:
        batches.append(current)
    return batches


def batch_digest(model: str, voice: str, blocks: list[dict[str, str]]) -> str:
    payload = json.dumps(
        {"model": model, "voice": voice, "blocks": blocks},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:20]


def wav_info(path: Path) -> tuple[tuple[int, int, int, str], int]:
    try:
        with wave.open(str(path), "rb") as wav:
            params = wav.getparams()
            if params.nframes <= 0 or params.framerate <= 0:
                raise ValueError(f"WAV has no audio frames: {path}")
            data = wav.readframes(params.nframes)
            if len(data) != params.nframes * params.nchannels * params.sampwidth:
                raise ValueError(f"Truncated WAV chunk: {path}")
            return (params.nchannels, params.sampwidth, params.framerate, params.comptype), params.nframes
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"Invalid WAV chunk {path}: {exc}") from exc


def validate_wav_bytes(data: bytes) -> tuple[int, int, int, str]:
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            params = wav.getparams()
            if params.nframes <= 0 or params.framerate <= 0:
                raise ValueError("Gemini returned a WAV with no audio frames")
            # Force a read so truncated frame data is detected before caching.
            payload = wav.readframes(params.nframes)
            if len(payload) != params.nframes * params.nchannels * params.sampwidth:
                raise ValueError("Gemini returned a truncated WAV")
            return (params.nchannels, params.sampwidth, params.framerate, params.comptype)
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"Gemini returned invalid WAV data: {exc}") from exc


def generate_batch(client: Any, model: str, voice: str, blocks: list[dict[str, str]]) -> bytes:
    content = [
        {
            "type": "text",
            "text": block["text"],
            "annotations": [{"type": "speech_metadata", "style": block["style"]}],
        }
        for block in blocks
    ]
    response = client.interactions.create(
        model=model,
        input=[{"type": "user_input", "content": content}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]},
    )
    audio = getattr(response, "output_audio", None)
    encoded = getattr(audio, "data", None) if audio is not None else None
    if not encoded:
        raise RuntimeError("Gemini returned no output_audio data")
    data = base64.b64decode(encoded, validate=True)
    validate_wav_bytes(data)
    return data


def clean_transcript(blocks: list[dict[str, str]]) -> str:
    lines = []
    for block in blocks:
        # Keep spoken words and punctuation, omit TTS-only directions such as
        # <short pause> or <gasp> from the transcript sent to Whisper.
        text = PAUSE_TAG.sub(" ", block["text"])
        text = " ".join(text.split())
        if text:
            lines.append(text)
    transcript = "\n\n".join(lines).strip()
    if not transcript:
        raise ConfigError("Narration contains no transcript text after removing TTS cues")
    return transcript + "\n"


def stitch_wavs(paths: list[Path], output: Path) -> float:
    if not paths:
        raise ValueError("No generated or cached WAV chunks to stitch")
    first_params, _ = wav_info(paths[0])
    total_frames = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    # Write beside destination, then replace atomically so interrupted runs do
    # not leave a truncated narration.wav that looks complete.
    with tempfile.NamedTemporaryFile(prefix="narration-", suffix=".wav", dir=output.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        with wave.open(str(temp_path), "wb") as combined:
            with wave.open(str(paths[0]), "rb") as first:
                combined.setparams(first.getparams())
            for path in paths:
                params, frames = wav_info(path)
                if params != first_params:
                    raise ValueError(f"WAV chunk format mismatch in {path}: {params} != {first_params}")
                with wave.open(str(path), "rb") as wav:
                    combined.writeframes(wav.readframes(frames))
                total_frames += frames
        os.replace(temp_path, output)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    return total_frames / first_params[2]


def run(config_path: Path, out_dir: Path, *, api_key: str | None = None, client: Any = None,
        sleep_fn=time.sleep) -> dict[str, Any]:
    config = read_config(config_path)
    transcript = clean_transcript(config["blocks"])
    batches = batch_blocks(config["blocks"])
    chunk_dir = out_dir / "chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)

    plan = []
    for index, batch in enumerate(batches, start=1):
        digest = batch_digest(config["model"], config["voice"], batch)
        plan.append((index, batch, chunk_dir / f"chunk_{index:02d}_{digest}.wav"))

    missing = [(index, batch, path) for index, batch, path in plan if not path.is_file()]
    if len(missing) > MAX_REQUESTS_PER_RUN:
        raise ConfigError(
            f"This config needs {len(missing)} new Gemini requests, exceeding the per-run cap of "
            f"{MAX_REQUESTS_PER_RUN}. Reduce the episode length or divide it into separate episodes. No requests were made."
        )
    total_words = sum(len(block["text"].split()) for block in config["blocks"])
    print(f"Plan: {total_words} words, {len(plan)} request(s), {len(plan)-len(missing)} cached, {len(missing)} new (per-run cap {MAX_REQUESTS_PER_RUN}).")

    cached_format = None
    for _, _, cached_path in plan:
        if cached_path.is_file():
            params, _ = wav_info(cached_path)
            if cached_format is not None and params != cached_format:
                raise ValueError(f"Cached WAV chunk format mismatch: {cached_path}")
            cached_format = params

    if missing:
        api_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        if not api_key:
            raise ConfigError("GEMINI_API_KEY is required when uncached TTS requests are needed")
        if client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise RuntimeError("Missing google-genai. Install requirements-audio.txt.") from exc
            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    calls = 0
    last_call = None
    for index, batch, path in plan:
        if path.exists():
            # Reject corrupted or empty cached data before trying to reuse it.
            wav_info(path)
            print(f"  [{index}/{len(plan)}] Cached -> {path}")
            continue
        if last_call is not None:
            delay = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - last_call)
            if delay > 0:
                print(f"  Waiting {delay:.1f}s between Gemini requests...")
                sleep_fn(delay)
        print(f"  [{index}/{len(plan)}] Generating {len(batch)} block(s)...")
        # No automatic retry: after a network timeout it may be unclear whether
        # Gemini accepted and charged the request. Successful chunks are saved
        # immediately so reruns resume without regenerating them.
        data = generate_batch(client, config["model"], config["voice"], batch)
        chunk_format = validate_wav_bytes(data)
        if cached_format is not None and chunk_format != cached_format:
            raise ValueError(f"Generated WAV format does not match cached chunks: {path}")
        cached_format = chunk_format
        with tempfile.NamedTemporaryFile(prefix="chunk-", suffix=".tmp", dir=chunk_dir, delete=False) as tmp:
            temp_path = Path(tmp.name)
            try:
                tmp.write(data)
            except BaseException:
                temp_path.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
        calls += 1
        last_call = time.monotonic()
        print(f"  [{index}/{len(plan)}] Saved -> {path}")

    transcript_path = out_dir / "clean_transcript.txt"
    transcript_path.write_text(transcript, encoding="utf-8")
    duration = stitch_wavs([path for _, _, path in plan], out_dir / "narration.wav")
    result = {
        "model": config["model"],
        "voice": config["voice"],
        "block_count": len(config["blocks"]),
        "request_count": len(plan),
        "api_calls_this_run": calls,
        "cached_chunks": len(plan) - calls,
        "word_count": total_words,
        "duration_sec": duration,
        "narration_wav": str(out_dir / "narration.wav"),
        "transcript": str(transcript_path),
    }
    print(f"Done: {duration:.2f}s narration -> {out_dir / 'narration.wav'}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="Path to voiceover_config.json")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output directory for WAV, transcript and resumable chunks")
    args = parser.parse_args(argv)
    try:
        run(args.config, args.out_dir)
        return 0
    except (ConfigError, OSError, RuntimeError, ValueError) as exc:
        print(f"TTS failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
