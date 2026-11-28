#!/usr/bin/env python3
"""Align Whisper word timestamps into contiguous, audio-length beats."""
import argparse
import json
import re
import subprocess
import tempfile
import wave
from pathlib import Path


def audio_duration(path):
    try:
        with wave.open(str(path), 'rb') as audio:
            return audio.getnframes() / audio.getframerate()
    except (wave.Error, EOFError):
        result = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries',
            'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', str(path)], text=True)
        return float(result.strip())


def prompt_hint(text):
    # Capitalized names and all-cap acronyms, deduplicated in first-seen order.
    candidates = re.findall(r'\b(?:[A-Z]{2,}[A-Za-z0-9]*|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\b', text)
    unique = list(dict.fromkeys(candidates))
    hint = 'Key terms: ' + ', '.join(unique) if unique else text
    return hint[:600].rstrip(', ')


def make_beats(words, total, target, min_sec, max_sec):
    if not words or total <= 0:
        raise ValueError('No word timestamps or invalid audio duration')
    normalized = []
    for word in words:
        start = max(0.0, min(float(word['start']), total))
        if normalized:
            start = max(start, normalized[-1]['start'])
        end = max(start, min(float(word['end']), total))
        normalized.append({**word, 'start': start, 'end': end})
    words = normalized
    groups, group = [], []
    for i, word in enumerate(words):
        start, end = word['start'], word['end']
        group.append(word)
        length = end - float(group[0]['start'])
        next_word = words[i+1] if i+1 < len(words) else None
        pause = float(next_word['start']) - end if next_word else 0
        punct = bool(re.search(r'[.!?][\"\'”’)]*$', word['word'].strip()))
        next_exceeds = next_word and float(next_word['end']) - float(group[0]['start']) > max_sec
        if next_word and (length >= max_sec or (length >= min_sec and (next_exceeds or (punct or pause >= .35 or length >= target)))):
            groups.append(group)
            group = []
    if group:
        groups.append(group)
    beats = []
    for i, group in enumerate(groups):
        start = float(group[0]['start'])
        end = min(float(group[-1]['end']), total)
        clip_start = 0.0 if i == 0 else start
        clip_end = float(groups[i+1][0]['start']) if i+1 < len(groups) else total
        seconds = max(0, int(round(start)))
        stamp = f'{seconds // 60}:{seconds % 60:02d}'
        duration = clip_end - clip_start
        text = ' '.join(w['word'].strip() for w in group).strip()
        beats.append(dict(index=i+1, start=start, end=end, spoken_duration=end-start,
                          clip_duration=duration, duration_sec=duration, timestamp=f'({stamp})',
                          filename=f'{seconds // 60}-{seconds % 60:02d}.png', text=text))
    return beats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--wav', default='output/narration.wav')
    p.add_argument('--transcript', default='output/clean_transcript.txt')
    p.add_argument('--model', default='whisper-large-v3-turbo')
    p.add_argument('--target', type=float, default=4.0)
    p.add_argument('--min-sec', type=float, default=3.0)
    p.add_argument('--max-sec', type=float, default=5.5)
    p.add_argument('--out-txt', default='output/timecoded_script.txt')
    p.add_argument('--out-json', default='output/beats.json')
    args = p.parse_args()
    if not 0 < args.min_sec <= args.target <= args.max_sec:
        p.error('Require 0 < min-sec <= target <= max-sec')
    from groq import Groq
    wav = Path(args.wav)
    total = audio_duration(wav)
    hint = prompt_hint(Path(args.transcript).read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        upload = wav
        if wav.stat().st_size > 20 * 1024 * 1024:
            upload = Path(tmp) / 'narration.mp3'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(wav),
                            '-ac', '1', '-b:a', '64k', str(upload)], check=True)
        if upload.stat().st_size > 25 * 1000 * 1000:
            raise ValueError('Audio exceeds Groq upload limit even after compression')
        with upload.open('rb') as f:
            result = Groq().audio.transcriptions.create(file=(upload.name, f.read()), model=args.model,
                response_format='verbose_json', timestamp_granularities=['word'], temperature=0.0, prompt=hint)
    data = result.model_dump() if hasattr(result, 'model_dump') else dict(result)
    words = []
    for item in data.get('words') or []:
        token = (item.get('word') or '').strip()
        if token:
            start = float(item.get('start', 0))
            words.append({'word': token, 'start': start, 'end': max(start, float(item.get('end', start)))})
    if not words:
        # Whisper segments are a fallback only: their word timings are estimates.
        for segment in data.get('segments') or []:
            parts = (segment.get('text') or '').split()
            start, end = float(segment.get('start', 0)), float(segment.get('end', 0))
            if parts and end >= start:
                span = (end - start) / len(parts)
                words.extend({'word': token, 'start': start + i * span,
                              'end': start + (i + 1) * span} for i, token in enumerate(parts))
        if words:
            print('Warning: word timestamps unavailable; estimating from segments.')
    beats = make_beats(words, total, args.target, args.min_sec, args.max_sec)
    for path in (args.out_txt, args.out_json):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_txt).write_text(''.join(f"{b['timestamp']} {b['text']}\n" for b in beats), encoding='utf-8')
    Path(args.out_json).write_text(json.dumps(beats, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
