#!/usr/bin/env python3
"""Write the clean transcript from a generator's literal BLOCKS, if needed."""
import ast
import re
from pathlib import Path

output = Path('output/clean_transcript.txt')
if not output.is_file() or not output.stat().st_size:
    tree = ast.parse(Path('generate_voiceover.py').read_text(encoding='utf-8-sig'))
    blocks = None
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == 'BLOCKS' for t in targets):
                blocks = ast.literal_eval(node.value)
                break
    if not isinstance(blocks, (list, tuple)):
        raise SystemExit('Generator must produce clean_transcript.txt or contain literal BLOCKS.')
    lines = []
    for block in blocks:
        if not isinstance(block, (tuple, list)) or len(block) != 2 or not isinstance(block[1], str):
            raise SystemExit('Expected BLOCKS entries of (style, narration text).')
        text = re.sub(r'<[^>]*>', '', block[1])
        lines.append(' '.join(text.split()))
    if not any(lines):
        raise SystemExit('Transcript from BLOCKS is empty.')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n\n'.join(lines) + '\n', encoding='utf-8')
