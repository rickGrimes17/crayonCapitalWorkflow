#!/usr/bin/env python3
"""Build a manifest after the release asset has been uploaded."""
import datetime
import json
import os
import subprocess
from pathlib import Path
from align_audio import audio_duration

output = Path(os.environ['WORK_DIR']) / 'output'
tag = os.environ['AUDIO_TAG']
release = json.loads(subprocess.check_output(['gh', 'release', 'view', tag, '--json', 'assets'], text=True))
asset = next(a for a in release['assets'] if a['name'] == 'narration.wav')
beats = json.loads((output / 'beats.json').read_text(encoding='utf-8'))
manifest = {'branch': os.environ['BRANCH'], 'generated_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'audio_release_tag': tag, 'audio_download_url': asset['url'],
            'audio_duration_sec': audio_duration(output / 'narration.wav'), 'beat_count': len(beats),
            'clean_transcript': 'clean_transcript.txt', 'timecoded_script': 'timecoded_script.txt', 'beats': 'beats.json'}
(output / 'pipeline_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
