"""Package exact public evidence; private connection files and caches stay local."""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

ROOT = Path('/home/baichuan/jaseci')
OUT = Path(__file__).resolve().parent
E = ROOT / 'project-notes/measurements/visitweave-region-wait-fix-20261216'
ARCHIVE = OUT / 'public-evidence.tar.gz'
assert not ARCHIVE.exists()

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            h.update(chunk)
    return h.hexdigest()

def private(path):
    return path.name.startswith('private-') or path.name in {
        'credentials.json', 'auth-secret.json', 'init-password'}

files, excluded = [], []
for base, dirs, names in os.walk(E):
    dirs[:] = [n for n in dirs if not ('cache' in n or n == 'runtime-after' or n == '.jac')]
    for name in names:
        path = Path(base) / name
        assert not path.is_symlink()
        if private(path):
            excluded.append(str(path))
        else:
            files.append(path)
sources = sorted((ROOT / 'reproduction').glob('visitweave-region-wait-*-20261216'))
for directory in sources:
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix in {'.py', '.md', '.json'}:
            assert not private(path) and not path.is_symlink()
            files.append(path)
files += [ROOT / 'project-notes/visitweave-storage-policy.md']
plan = ROOT / 'project-notes/measurements/visitweave-capacity-trial-20261215/plan-v3'
files += [plan / n for n in ['capacity-only.patch', 'runtime-large-plan.json', 'runtime-large-source.json']]
files = sorted(set(files))

# Check actual local credentials without disclosing their values in logs.
secrets = set()
def collect(value):
    if isinstance(value, dict):
        for k,v in value.items():
            if k.lower() in {'password', 'secret'} and isinstance(v,str) and v:
                secrets.add(v.encode())
            else:
                collect(v)
    elif isinstance(value,list):
        for item in value: collect(item)
for path in excluded:
    if Path(path).suffix == '.json':
        collect(json.loads(Path(path).read_text()))
members = []
for path in files:
    data = path.read_bytes()
    assert not any(secret in data for secret in secrets), 'Credential found in public file: ' + str(path)
    members.append(dict(path=str(path.relative_to(ROOT)), source=str(path), bytes=len(data),
                        sha256=hashlib.sha256(data).hexdigest()))

with ARCHIVE.open('xb') as raw:
    with gzip.GzipFile(filename='', fileobj=raw, mode='wb', compresslevel=6, mtime=0) as packed:
        with tarfile.open(fileobj=packed, mode='w|') as archive:
            for path in files:
                archive.add(path, arcname=str(path.relative_to(ROOT)), recursive=False)
assert ARCHIVE.stat().st_size < 95 * 1024**2, 'Keep each Git object below hosting file limit'
expected = {m['path']:m for m in members}
seen = set()
with tarfile.open(ARCHIVE, 'r:gz') as archive:
    for member in archive:
        assert member.isfile() and member.name in expected and member.name not in seen
        data = archive.extractfile(member).read()
        assert len(data) == expected[member.name]['bytes']
        assert hashlib.sha256(data).hexdigest() == expected[member.name]['sha256']
        seen.add(member.name)
assert seen == set(expected)

# Browsable reports; full data and original manifests remain exact inside archive.
for stage in ['delivery-ssd-v1', 'delivery-analyzed-v1']:
    target = OUT / 'evidence' / stage
    target.mkdir(parents=True)
    for path in (E / stage).iterdir():
        if path.name not in {'mechanism.json', 'manifest.json'}:
            shutil.copyfile(path, target / path.name)
for name in ['ssd-final1/index.json','ssd-commit-log-v1.json','ssd-final-config-proof-v1.json',
             'COMMIT-diagnosis-zh-v1.md','commit-storage-config-v1.json','commit-wal-location-v1.json',
             'production.patch','focused-tests.log','python-environment.json','storage-policy-applied-v1.json']:
    target=OUT/'evidence'/name
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(E/name,target)
for directory in sources:
    target=OUT/'source'/directory.name
    target.mkdir(parents=True)
    for path in directory.iterdir():
        if path.is_file() and path.suffix in {'.py','.md','.json'}:
            shutil.copyfile(path,target/path.name)
shutil.copyfile(ROOT/'project-notes/visitweave-storage-policy.md',OUT/'STORAGE-zh.md')
core=subprocess.check_output(['git','-C',str(ROOT/'jac-ttg'),'rev-parse','HEAD'],text=True).strip()
manifest=dict(runtime_commit=core, baseline_commit='3dceeed7f3b6be94f941a51d017447ab95cce758',
              archive=dict(path=ARCHIVE.name,bytes=ARCHIVE.stat().st_size,sha256=digest(ARCHIVE)),
              public_members=members,excluded_private_files=excluded,
              exclusions=['compiler caches','runtime snapshot copies (source hashes and capacity/runtime patches retained)',
                          'remote physical databases and full server logs (paths, SHA and derived log evidence retained)'],
              credential_scan_passed=True, archive_full_readback_passed=True)
(OUT/'PACKAGING-MANIFEST.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(dict(files=len(members),original_bytes=sum(m['bytes'] for m in members),
                      archive_bytes=ARCHIVE.stat().st_size,sha256=digest(ARCHIVE),core_commit=core)))
