import base64
import hashlib
import io
import json
import os
import re
import sys
import time
import wave
from pathlib import Path
from google import genai

VOICE = "Koda"
MODEL = "gemini-3.8-flash-tts"
OUT_DIR = Path("output")
CHUNKS_DIR = OUT_DIR / "chunks"
FINAL_WAV = OUT_DIR / "narration.wav"
CLEAN_TRANSCRIPT = OUT_DIR / "clean_transcript.txt"
MAX_WORDS_PER_CALL = 620
SECONDS_BETWEEN_CALLS = 22  # Stays safely under 3 RPM free-tier limit

# List of (style, text) speech blocks tailored to the 1-minute Great Salad Oil Swindle script
BLOCKS = [
    (
        "clear, engaging documentary narrator, steady pace",
        "In 1963, a Bronx meatpacker convinced Wall Street he owned more salad oil than the entire United States. <short pause> Anthony De Angelis borrowed 180 million dollars using phantom vegetable oil as collateral, nearly sinking American Express. <short pause> The trick was embarrassingly simple.",
    ),
    (
        "calm, clear conversational narrator, steady pace",
        "<long pause> Banks trusted warehouse receipts, basically pawn-shop tickets stamped by American Express guaranteeing the oil existed. <short pause> The catch? American Express hired De Angelis's own former workers to inspect his New Jersey tank farm. Because oil floats on water, they filled giant tanks with water, built hidden compartments, and piped the same real oil ahead of auditors.",
    ),
    (
        "firm, serious full-voiced narrator, measured pace",
        "<long pause> The machine broke in November 1963 when oil futures crashed and inspectors finally checked the tanks. <short pause> Over ninety percent of the oil was missing. American Express's warehousing unit collapsed under 210 million dollars in claims.",
    ),
    (
        "clear, dryly amused documentary narrator, steady pace",
        "<long pause> De Angelis served just seven years, walked out in 1972, and launched a livestock scam by 1975. <short pause> On Wall Street, nobody opens the tank while the fees keep flowing.",
    ),
]


def clean_spoken_text(text):
    cleaned = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def write_clean_transcript(blocks, out_path):
    lines = [clean_spoken_text(text) for _, text in blocks]
    lines = [line for line in lines if line]
    out_path.write_text("\n\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def batch_blocks(blocks, max_words=MAX_WORDS_PER_CALL):
    batches, current, count = [], [], 0
    for style, text in blocks:
        words = len(text.split())
        if current and count + words > max_words:
            batches.append(current)
            current, count = [], 0
        current.append((style, text))
        count += words
    if current:
        batches.append(current)
    return batches


def chunk_hash(voice, model, batch):
    payload = json.dumps({"voice": voice, "model": model, "batch": batch}, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def validate_wav_bytes(raw_bytes):
    with wave.open(io.BytesIO(raw_bytes), "rb") as w:
        if w.getnframes() == 0:
            raise ValueError("Returned WAV contains zero audio frames.")


def stitch_wavs(wav_paths, out_path):
    total_frames = 0
    framerate = 24000
    with wave.open(str(out_path), "wb") as out_wav:
        for i, path in enumerate(wav_paths):
            with wave.open(str(path), "rb") as w:
                if i == 0:
                    out_wav.setparams(w.getparams())
                    framerate = w.getframerate()
                frames = w.readframes(w.getnframes())
                out_wav.writeframes(frames)
                total_frames += w.getnframes()
    return total_frames / float(framerate)


def generate_chunk(client, batch):
    content = [
        {
            "type": "text",
            "text": text,
            "annotations": [{"type": "speech_metadata", "style": style}],
        }
        for style, text in batch
    ]
    interaction = client.interactions.create(
        model=MODEL,
        input=[{"type": "user_input", "content": content}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": VOICE}]},
    )
    if not getattr(interaction, "output_audio", None) or not interaction.output_audio.data:
        raise RuntimeError("API returned no audio data.")
    raw = base64.b64decode(interaction.output_audio.data)
    validate_wav_bytes(raw)
    return raw


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY is not set. No API requests were made.")
        print('  Windows PowerShell: $env:GEMINI_API_KEY="YOUR_API_KEY"')
        print('  Windows CMD:        set GEMINI_API_KEY=YOUR_API_KEY')
        print('  macOS / Linux:      export GEMINI_API_KEY="YOUR_API_KEY"')
        sys.exit(1)

    if not BLOCKS:
        print("ERROR: BLOCKS is empty. Nothing to generate.")
        sys.exit(1)

    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    write_clean_transcript(BLOCKS, CLEAN_TRANSCRIPT)
    batches = batch_blocks(BLOCKS)

    plan = []
    for idx, batch in enumerate(batches, start=1):
        h = chunk_hash(VOICE, MODEL, batch)
        path = CHUNKS_DIR / f"chunk_{idx:02d}_{h}.wav"
        plan.append((idx, batch, path))

    to_generate = sum(1 for _, _, p in plan if not p.exists())
    cached = len(plan) - to_generate
    total_words = sum(len(t.split()) for _, t in BLOCKS)
    print(
        f"Plan: {len(BLOCKS)} blocks ({total_words} words) -> "
        f"{len(plan)} chunk(s) | {cached} cached | {to_generate} API call(s) needed (Free Tier: 10/day)"
    )

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    calls_made = 0

    for idx, batch, path in plan:
        if path.exists():
            print(f"  [{idx}/{len(plan)}] Cached -> {path}")
            continue

        if calls_made > 0:
            print(f"  Waiting {SECONDS_BETWEEN_CALLS}s to stay under 3 RPM limit...")
            time.sleep(SECONDS_BETWEEN_CALLS)

        print(f"  [{idx}/{len(plan)}] Generating ({len(batch)} blocks)...")
        for attempt in (1, 2):
            try:
                raw_wav = generate_chunk(client, batch)
                path.write_bytes(raw_wav)
                calls_made += 1
                print(f"  [{idx}/{len(plan)}] Saved -> {path}")
                break
            except Exception as exc:
                msg = str(exc)
                low = msg.lower()
                is_fatal = any(
                    k in low
                    for k in ("400", "401", "403", "invalid_argument", "permission", "daily", "rpd")
                )
                if is_fatal or attempt == 2:
                    print(f"\nSTOPPED on chunk {idx}: {msg}")
                    print(f"Progress is safely cached in: {CHUNKS_DIR.resolve()}")
                    print("Re-run this exact script later to resume without re-charging completed chunks.")
                    sys.exit(1)
                print(f"  Temporary error on chunk {idx} ({msg}). Waiting 30s for 1 safe retry...")
                time.sleep(30)

    duration = stitch_wavs([p for _, _, p in plan], FINAL_WAV)
    mins, secs = divmod(int(round(duration)), 60)
    print(f"\nDONE! Final audio ({mins}m {secs:02d}s) saved to: {FINAL_WAV.resolve()}")
    print(f"Clean transcript saved to: {CLEAN_TRANSCRIPT.resolve()}")


if __name__ == "__main__":
    main()
