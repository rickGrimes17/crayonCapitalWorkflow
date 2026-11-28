#!/usr/bin/env python3
"""Fetch an episode's committed metadata and release audio."""
import argparse
import json
import subprocess
from pathlib import Path, PurePosixPath


def run(*args):
    return subprocess.check_output(args)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--branch', required=True)
    p.add_argument('--out', default='./local_episode')
    p.add_argument('--work-dir', default='.', help='Episode directory in the repository')
    args = p.parse_args()
    subprocess.run(['git', 'check-ref-format', '--branch', args.branch], check=True, stdout=subprocess.DEVNULL)
    directory = PurePosixPath(args.work_dir)
    if directory.is_absolute() or '..' in directory.parts:
        p.error('work-dir must be a repository-relative path')
    subprocess.run(['git', 'fetch', 'origin', f'+refs/heads/{args.branch}:refs/remotes/origin/{args.branch}'], check=True)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ('beats.json', 'timecoded_script.txt', 'clean_transcript.txt', 'pipeline_manifest.json'):
        path = str(directory / 'output' / name)
        (out / name).write_bytes(run('git', 'show', f'refs/remotes/origin/{args.branch}:{path}'))
    manifest = json.loads((out / 'pipeline_manifest.json').read_text(encoding='utf-8'))
    if manifest['branch'] != args.branch:
        raise ValueError('Manifest branch does not match requested branch')
    if manifest.get('audio_release_tag'):
        subprocess.run(['gh', 'release', 'download', manifest['audio_release_tag'], '--pattern', 'narration.wav',
                        '--dir', str(out), '--clobber'], check=True)
    else:
        audio = str(directory / 'output' / 'narration.wav')
        (out / 'narration.wav').write_bytes(run('git', 'show', f'refs/remotes/origin/{args.branch}:{audio}'))


if __name__ == '__main__':
    main()
