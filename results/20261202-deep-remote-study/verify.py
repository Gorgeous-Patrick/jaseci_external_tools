"""Verify packaged bytes and original-byte mappings without external dependencies."""
from pathlib import Path
import gzip
import hashlib
import json

ROOT = Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest = json.loads((ROOT / 'manifest.json').read_text())
    actual = {str(p.relative_to(ROOT)) for p in ROOT.rglob('*')
              if p.is_file() and p != ROOT / 'manifest.json'}
    assert actual == set(manifest['files']), 'Package inventory differs'
    for name, expected in manifest['files'].items():
        data = (ROOT / name).read_bytes()
        assert len(data) == expected['bytes'] and digest(data) == expected['sha256'], name
    mappings = json.loads((ROOT / 'source-map.json').read_text())
    for row in mappings:
        data = (ROOT / row['package_path']).read_bytes()
        if row['encoding'] == 'gzip':
            data = gzip.decompress(data)
        assert digest(data) == row['original_sha256'], row['package_path']
    print(f"PASS: {len(actual)} package files; {len(mappings)} original-byte mappings")


if __name__ == '__main__':
    main()
