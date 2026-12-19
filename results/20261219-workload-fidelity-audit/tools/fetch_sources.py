"""Restore only missing source files from the fixed upstream commits."""
import csv
import hashlib
import re
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with (root / 'evidence/source-files.csv').open() as f:
    for row in csv.DictReader(f):
        target = (root / row['local']).resolve()
        assert target.is_relative_to(root / 'upstream')
        assert re.fullmatch('[0-9a-f]{40}', row['revision'])
        if target.exists():
            content = target.read_bytes()
        else:
            url = 'https://raw.githubusercontent.com/{repository}/{revision}/{path}'.format(**row)
            content = subprocess.check_output(['curl', '-fsS', '--retry', '2', '--max-time', '45', url])
        if hashlib.sha256(content).hexdigest() != row['sha256']:
            raise ValueError(row['local'])
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as dst:
                dst.write(content)
