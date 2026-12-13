"""One-batch synthetic audio smoke test. No credentials in source."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import time
import wave

MODEL = "gemini-3.8-flash-tts"
VOICE = "Koda"
BASE = "https://generativelanguage.googleapis.com"
BLOCKS = [
    [
        "clear, engaging documentary narrator, steady pace",
        "You get paid on Friday. Your car insurance is due the day before. On paper, you earn enough for every bill this month. On Thursday, the insurance payment still puts your account below zero."
    ],
    [
        "clear, calm documentary narrator, steady pace",
        "So you draw two columns on a sheet of paper. In one, you write what comes out before payday. In the other, you write what can wait. There’s enough money for both columns, just not on the same day. Your insurer lets you move the due date without a fee. Next month, the bill is the same. The order is different."
    ]
]
OUT = Path("output")
EXPECTED_FORMAT = (1, 2, 24000, "NONE")
TRANSIENT = (500, 502, 503, 504)


def validate_wav(raw):
    with wave.open(io.BytesIO(raw), "rb") as wav:
        actual = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getcomptype())
        frames = wav.getnframes()
        if actual != EXPECTED_FORMAT or frames <= 0:
            raise ValueError("Expected nonempty mono 24 kHz 16-bit PCM WAV")
        if len(wav.readframes(frames)) != frames * 2:
            raise ValueError("Incomplete WAV payload")


def save(path, data):
    temp = path.with_suffix(path.suffix + ".partial")
    temp.write_bytes(data)
    temp.replace(path)


def generate():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("Gemini credential unavailable; 0 attempts")
    from google import genai
    from google.genai import errors, types

    opts = types.HttpOptions(
        api_version="v1beta", base_url=BASE,
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    content = [
        {"type": "text", "text": words,
         "annotations": [{"type": "speech_metadata", "style": style}]}
        for style, words in BLOCKS
    ]
    with genai.Client(api_key=key, vertexai=False, http_options=opts) as client:
        for attempt in (1, 2):
            print(f"Gemini request attempt {attempt}", flush=True)
            try:
                interaction = client.interactions.create(
                    model=MODEL, input=[{"type": "user_input", "content": content}],
                    response_format={"type": "audio"},
                    generation_config={"speech_config": [{"voice": VOICE}]},
                )
            except errors.APIError as err:
                if attempt == 1 and err.code in TRANSIENT:
                    print(f"Transient provider status {err.code}; waiting for one retry", flush=True)
                    time.sleep(30)
                    continue
                raise SystemExit("Gemini provider request failed; no further retry") from None
            except Exception:
                raise SystemExit("Gemini request failed ambiguously; no retry") from None
            try:
                raw = base64.b64decode(interaction.output_audio.data, validate=True)
                validate_wav(raw)
            except Exception:
                raise SystemExit("Gemini response was not the expected WAV; no retry") from None
            print(f"Gemini WAV validated after {attempt} attempt(s)", flush=True)
            return raw
    raise SystemExit("Gemini did not produce audio")


def main():
    if Path.cwd() != Path(__file__).resolve().parent:
        raise SystemExit("Run from the generator directory")
    clean = "\n\n".join(words for _, words in BLOCKS) + "\n"
    if not 80 <= len(clean.split()) <= 120 or len({style for style, _ in BLOCKS}) < 2:
        raise SystemExit("Smoke-test block validation failed")
    fingerprint = hashlib.sha256(
        json.dumps([MODEL, VOICE, EXPECTED_FORMAT, BLOCKS], ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    chunks = OUT / "chunks"
    chunks.mkdir(parents=True, exist_ok=True)
    cache = chunks / (fingerprint + ".wav")
    raw = None
    if cache.is_file():
        candidate = cache.read_bytes()
        try:
            validate_wav(candidate)
        except (wave.Error, EOFError, ValueError):
            print("Ignoring invalid cached WAV", flush=True)
        else:
            raw = candidate
    if raw is None:
        print("Plan: one initial Gemini request; one retry only for a confirmed transient status", flush=True)
        raw = generate()
        save(cache, raw)
    else:
        print("Validated cached WAV; 0 Gemini requests", flush=True)
    save(OUT / "narration.wav", raw)
    save(OUT / "clean_transcript.txt", clean.encode("utf-8"))


if __name__ == "__main__":
    main()
