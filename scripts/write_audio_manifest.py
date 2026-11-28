#!/usr/bin/env python3
"""Build a manifest after the release asset has been uploaded."""
import datetime
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import quote
from align_audio import audio_duration

output = Path(os.environ['WORK_DIR']) / 'output'
tag = os.environ.get('AUDIO_TAG', '')
if os.environ.get('AUDIO_STORAGE') == 'git':
    repo = os.environ['GITHUB_REPOSITORY']
    branch = quote(os.environ['BRANCH'], safe='')
    audio_url = f'https://raw.githubusercontent.com/{repo}/{branch}/output/narration.wav'
else:
    release = json.loads(subprocess.check_output(['gh', 'release', 'view', tag, '--json', 'assets'], text=True))
    audio_url = next(a['url'] for a in release['assets'] if a['name'] == 'narration.wav')
beats = json.loads((output / 'beats.json').read_text(encoding='utf-8'))
manifest = {'branch': os.environ['BRANCH'], 'generated_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'audio_release_tag': tag or None, 'audio_download_url': audio_url,
            'audio_duration_sec': audio_duration(output / 'narration.wav'), 'beat_count': len(beats),
            'clean_transcript': 'clean_transcript.txt', 'timecoded_script': 'timecoded_script.txt', 'beats': 'beats.json'}
(output / 'pipeline_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
