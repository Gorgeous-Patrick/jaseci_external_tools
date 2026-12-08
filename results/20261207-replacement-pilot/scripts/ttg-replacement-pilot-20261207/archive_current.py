# NEW formal-only version: accepted preservation body unchanged except exact
# post-compression/pre-transfer capacity callback and exact remote transfer cap.
"""Lossless NEW-study closed-cell preservation, outside all HTTP windows.

No deletion/reclamation path exists here. Local originals and local archive are
retained even after remote verified readback. Secret/config/cache targets are
not followed. This module never imports Jac or starts a database.
"""
import hashlib
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import tarfile
from uuid import uuid4

from remote import RemoteOwned, ssh_args


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            digest.update(chunk)
    return digest.hexdigest()


class LimitedWriter:
    def __init__(self, stream, cap):
        self.stream, self.cap, self.total = stream, cap, 0

    def write(self, value):
        assert self.total + len(value) <= self.cap, 'Archive cap reached; originals retained'
        result = self.stream.write(value)
        self.total += result
        return result

    def flush(self):
        return self.stream.flush()


REMOTE_VERIFY = r'''
import hashlib,json,os,pathlib,shutil,sys,tarfile
root=pathlib.Path(sys.argv[1]);owner=sys.argv[2];name=sys.argv[3];expected=sys.argv[4];manifest_sha=sys.argv[5];cap=int(sys.argv[6]);floor=int(sys.argv[7])
assert root.parent==pathlib.Path.home()/'.local/share' and root.name=='ttg-cost-model-accuracy-20261203-'+owner[:8]
declaration=json.loads((root/'owner.json').read_text())
assert not root.is_symlink() and declaration['owner']==owner and declaration['root']==str(root) and declaration['uid']==os.getuid()
assert (root/'archives').is_dir() and not (root/'archives').is_symlink()
assert pathlib.Path(name).name==name and name.startswith('cell-') and name.endswith('.tar.xz')
archive=root/'archives'/name;partial=archive.with_name(archive.name+'.partial')
assert not archive.exists() and not partial.exists() and shutil.disk_usage(root).free-cap>=floor
size=0;digest=hashlib.sha256()
with partial.open('xb')as target:
    while True:
        block=sys.stdin.buffer.read(1024**2)
        if not block:break
        size+=len(block);assert size<=cap
        target.write(block);digest.update(block)
assert digest.hexdigest()==expected
seen=set();files=None
with tarfile.open(partial,'r:xz')as bundle:
    for item in bundle:
        assert item.isfile() and not pathlib.PurePosixPath(item.name).is_absolute() and '..'not in pathlib.PurePosixPath(item.name).parts
        stream=bundle.extractfile(item);assert stream is not None
        if item.name=='RESTORE-MAP.json':
            assert files is None
            raw=stream.read();assert hashlib.sha256(raw).hexdigest()==manifest_sha
            mapping=json.loads(raw);files={r['archive_path']:r for r in mapping['files']}
        else:
            assert files is not None and item.name in files and item.name not in seen
            row=files[item.name];assert item.size==row['bytes']
            h=hashlib.sha256()
            for block in iter(lambda:stream.read(1024**2),b''):h.update(block)
            assert h.hexdigest()==row['sha256'];seen.add(item.name)
assert files is not None and seen==set(files)
os.rename(partial,archive)
receipt=dict(passed=True,owner=owner,archive=str(archive),sha256=expected,archive_bytes=size,manifest_sha256=manifest_sha,verified_members=len(seen),uncompressed_bytes=sum(r['bytes']for r in files.values()),local_originals_retained=True,remote_free_bytes=shutil.disk_usage(root).free)
with archive.with_name(archive.name+'.verified.json').open('x')as output:json.dump(receipt,output,indent=2);output.write('\n')
print(json.dumps(receipt))
'''


def preserve(sample, closed_receipt, reservation, output, *, max_archive_bytes, remote_floor_bytes, before_transfer):
    """No active cell; preserve the exact completed sample and a restore map.

    The caller supplies the explicit closed-cell receipt and prospective caps.
    `.jac` and `jac.toml` are declared external cache/private config exclusions;
    public run settings must already be in the closed sample's public metadata.
    No other source/evidence file is silently excluded.
    """
    sample, output = Path(sample).resolve(), Path(output).resolve()
    staging_base = Path('/run/user') / str(os.getuid())
    root = sample.parent
    assert staging_base.is_dir() and staging_base.stat().st_uid == os.getuid()
    assert root.parent == staging_base and not root.is_symlink()
    assert root.name.startswith('ttg-cost-model-accuracy-20261203-replacement-pilot-')
    assert sample.is_dir() and sample.name.startswith('formal-cell-dec7-replacement-')
    assert sample != root, 'Archive a closed cell, never the entire staging namespace'
    assert output.is_relative_to(root) and not output.exists()
    assert type(max_archive_bytes) is int and 0 < max_archive_bytes <= 4 * 1024**3
    assert type(remote_floor_bytes) is int and remote_floor_bytes >= 2 * 1024**3
    closed = json.loads(Path(closed_receipt).read_text())
    remote = RemoteOwned(reservation)
    assert closed['owner'] == remote.reservation['owner']
    assert Path(closed['sample']).resolve() == sample
    assert closed['measurement_finished'] and closed['services_stopped']
    assert closed['HTTP_active'] is False
    activity = json.loads((root / 'activity.json').read_text())
    assert activity['owner'] == closed['owner'] and activity['active_cell'] is None
    assert not output.is_relative_to(sample), 'Do not include an archive in itself'
    rows, exclusions = [], []
    for path in sorted(sample.rglob('*')):
        relative = path.relative_to(sample)
        if relative.parts[0] in ('.jac', 'jac.toml'):
            if len(relative.parts) == 1:
                exclusions.append(dict(path=str(relative), reason='Declared external regenerable cache/private runtime config; not followed or hashed'))
            continue
        assert not any(part in ('.jac', 'jac.toml') for part in relative.parts[1:]), \
            'Nested runtime config/cache requires an explicit layout contract; never archive it implicitly'
        assert not path.is_symlink(), 'Unexpected evidence symlink: ' + str(relative)
        if path.is_dir():
            continue
        assert path.is_file()
        assert not any(part in ('private', 'pg-secret.json', 'auth-secret.json', 'init-password', 'private-context.json')
                       for part in relative.parts), 'Private material must live outside evidence'
        archive_path = 'sample/' + relative.as_posix()
        rows.append(dict(original_path=str(path), archive_path=archive_path,
                         restore_relative_path=relative.as_posix(), bytes=path.stat().st_size,
                         sha256=sha(path)))
    assert rows
    mapping = dict(kind='accuracy-closed-cell-lossless-v1', owner=closed['owner'],
                   original_sample=str(sample), files=rows, explicit_exclusions=exclusions,
                   restore='Extract only validated regular members sample/* into a NEW directory; keep original bytes and names. No old JSON/path rewrites.',
                   local_release_authorized=False)
    raw_mapping = (json.dumps(mapping, indent=2) + '\n').encode()
    output.mkdir(parents=True)
    (output / 'RESTORE-MAP.json').write_bytes(raw_mapping)
    archive = output / ('cell-' + uuid4().hex + '.tar.xz')
    with archive.open('xb') as stream:
        limited = LimitedWriter(stream, max_archive_bytes)
        # Python3.13 streaming tarfile does not accept preset; make the lossless
        # compressor explicit while retaining the same bounded output writer.
        with lzma.LZMAFile(limited, mode='w', preset=3) as compressed:
            with tarfile.open(fileobj=compressed, mode='w|') as bundle:
                member = tarfile.TarInfo('RESTORE-MAP.json'); member.size = len(raw_mapping)
                bundle.addfile(member, io.BytesIO(raw_mapping))
                for row in rows:
                    bundle.add(row['original_path'], arcname=row['archive_path'], recursive=False)
        limited.flush()
    # All local source bytes must still match before any remote verification.
    assert all(sha(r['original_path']) == r['sha256'] for r in rows)
    digest = sha(archive)
    before_transfer(archive.stat().st_size)  # Exact already-bounded local archive; outside HTTP.
    args = [remote.reservation['remote_root'], remote.reservation['owner'], archive.name,
            digest, hashlib.sha256(raw_mapping).hexdigest(), str(archive.stat().st_size), str(remote_floor_bytes)]
    command = shlex.join(['python3', '-c', REMOTE_VERIFY, *args])
    with archive.open('rb') as stream:
        process = subprocess.run(ssh_args() + [command], stdin=stream, capture_output=True,
                                 text=False, timeout=1800)
    if process.returncode:
        (output / 'transfer-failure.json').write_text(json.dumps(dict(passed=False,
            exit=process.returncode, error=process.stderr.decode(errors='replace'),
            local_originals_retained=True, local_archive_retained=True), indent=2) + '\n')
        raise RuntimeError('Remote archive/readback failed; every local input retained')
    receipt = json.loads(process.stdout)
    assert receipt['passed'] and receipt['sha256'] == digest and receipt['verified_members'] == len(rows)
    receipt.update(local_archive=str(archive), restore_map=str(output / 'RESTORE-MAP.json'),
                   local_originals_retained=True, local_archive_retained=True)
    (output / 'verified.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt
