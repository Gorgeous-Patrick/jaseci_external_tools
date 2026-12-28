"""Lossless closed NEW-batch archive on the HDD; optional verified-copy release.

No old experiment/source/image files are candidates. All member hashes are
verified remotely before any local release. Never used inside an HTTP timer.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path
from uuid import uuid4

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'reproduction/visitweave-db-volume-images-20261216'))
from remote_owned import ssh
from image import RestoredRemote
from seed_case_v2 import ref,write

REMOTE = r'''
from pathlib import Path,PurePosixPath
import hashlib,json,os,shutil,sys,tarfile
root=Path(sys.argv[1]);owner=sys.argv[2];name=sys.argv[3];digest=sys.argv[4];mapsha=sys.argv[5];cap=int(sys.argv[6])
assert root.parent==Path('/data/fast/baichuan/visitweave/active') and root.name=='visitweave-db-volume-images-20261216-'+owner[:8]
assert not root.is_symlink() and json.loads((root/'owner.json').read_text())['owner']==owner
cold=Path('/home/baichuan/data/visitweave/cold-storage/db-images')/root.name/'measurements'
cold.mkdir(mode=0o700,exist_ok=True);assert not cold.is_symlink()
assert name.startswith('batch-') and Path(name).name==name and name.endswith('.tar.gz')
assert shutil.disk_usage(cold).free-cap>50*1024**3
dest=cold/name;partial=cold/(name+'.partial');assert not dest.exists() and not partial.exists()
h=hashlib.sha256();size=0
fd=os.open(partial,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'wb') as stream:
 while True:
  block=sys.stdin.buffer.read(1024**2)
  if not block:break
  size+=len(block);assert size<=cap;h.update(block);stream.write(block)
 stream.flush();os.fsync(stream.fileno())
assert h.hexdigest()==digest
seen=set();expected=None
with tarfile.open(partial,'r|gz') as bundle:
 for member in bundle:
  assert member.isfile() and not PurePosixPath(member.name).is_absolute() and '..' not in PurePosixPath(member.name).parts
  f=bundle.extractfile(member);assert f is not None
  if member.name=='RESTORE-MAP.json':
   assert expected is None and not seen
   raw=f.read();assert hashlib.sha256(raw).hexdigest()==mapsha
   mapping=json.loads(raw);expected={r['relative']:r for r in mapping['files']};assert len(expected)==len(mapping['files'])
  else:
   assert expected is not None and member.name in expected and member.name not in seen
   row=expected[member.name];assert member.size==row['bytes'];h=hashlib.sha256()
   for block in iter(lambda:f.read(1024**2),b''):h.update(block)
   assert h.hexdigest()==row['sha256'];seen.add(member.name)
assert expected is not None and set(expected)==seen
os.rename(partial,dest)
receipt=dict(passed=True,path=str(dest),sha256=digest,bytes=size,map_sha256=mapsha,verified_members=len(seen),owner=owner)
with dest.with_suffix(dest.suffix+'.verified.json').open('x') as stream:
 json.dump(receipt,stream,indent=2);stream.flush();os.fsync(stream.fileno())
fd=os.open(cold,os.O_RDONLY);os.fsync(fd);os.close(fd)
print(json.dumps(receipt))
'''


def release_verified_copies(batch, files, protected, local, localref, out):
    """Caller has verified the whole remote bundle; preflight every local path."""
    batch=Path(batch).resolve();out=Path(out).resolve();local=Path(local)
    receipt=json.loads((out/'verified.json').read_text())
    assert receipt['passed'] and receipt['local_archive']==localref
    assert receipt['sha256']==localref['sha256'] and receipt['verified_members']==len(files)
    mapping=json.loads(Path(receipt['restore_map']['path']).read_text())
    assert ref(receipt['restore_map']['path'])==receipt['restore_map'] and mapping['files']==files
    candidates=[r for r in files if Path(r['path']).name not in protected]
    for row in candidates:
        p=Path(row['path'])
        assert p.is_relative_to(batch) and not p.is_symlink() and p.resolve().is_relative_to(batch)
        assert ref(p)['sha256']==row['sha256']
    assert not local.is_symlink() and local.parent.resolve()==out and ref(local)==localref
    write(out/'release-intent.json',dict(verified=ref(out/'verified.json'),candidates=candidates,source=ref(__file__)),private=True)
    with (out/'release-journal.jsonl').open('x') as journal:
        for row in candidates:
            Path(row['path']).unlink();journal.write(json.dumps(dict(path=row['path'],sha256=row['sha256']))+'\n');journal.flush();os.fsync(journal.fileno())
        local.unlink()
        journal.write(json.dumps(dict(path=str(local),sha256=localref['sha256'],archive_duplicate=True))+'\n');journal.flush();os.fsync(journal.fileno())
    return len(candidates)+1


def archive(index_path, output, release=False):
    index_path=Path(index_path).resolve();batch=index_path.parent
    from binding import STAGE
    allowed=STAGE
    assert batch.is_relative_to(allowed) and batch!=allowed and index_path.name=='index-final.json'
    index=json.loads(index_path.read_text());assert index['passed'] and index['source_after_passed'] and not index.get('active')
    assert ref(index['plan']['path'])==index['plan']
    plan=json.loads(Path(index['plan']['path']).read_text());assert Path(plan['output'])==batch
    remote=RestoredRemote(plan['image']['owner'])
    status=index['stopped']
    assert index['app']==plan['image']['app'] and len(index['completed'])==1
    assert status['pg_status']==3 and not status['pidfile_exists']
    for cell in index['completed']:
        assert ref(cell['receipt']['path'])==cell['receipt']
        receipt=json.loads(Path(cell['receipt']['path']).read_text())
        assert receipt['passed'] and all(r['exit_code']==0 for r in receipt['children'])
    out=Path(output).resolve();assert not out.is_relative_to(batch)
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    files=[]
    for p in sorted(batch.rglob('*')):
        assert not p.is_symlink(),'No implicit symlink dereference'
        if p.is_dir():continue
        assert p.is_file()
        files.append(dict(**ref(p),relative=p.relative_to(batch).as_posix(),bytes=p.stat().st_size))
    mapping=dict(schema='visitweave-volume-batch-lossless-v1',index=ref(index_path),original_root=str(batch),files=files,
                 authority='Only this accepted new measurement batch; full verified HDD copy precedes duplicate release')
    mapref=write(out/'restore-map.json',mapping,private=True);raw=(out/'restore-map.json').read_bytes()
    name='batch-'+batch.name+'-'+uuid4().hex[:12]+'.tar.gz';local=out/name
    cap=2*1024**3
    fd=os.open(local,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as target,gzip.GzipFile(fileobj=target,mode='wb',compresslevel=1,mtime=0) as compressed,tarfile.open(fileobj=compressed,mode='w|') as bundle:
        info=tarfile.TarInfo('RESTORE-MAP.json');info.size=len(raw);info.mode=0o600;bundle.addfile(info,io.BytesIO(raw))
        for row in files:
            assert ref(row['path'])['sha256']==row['sha256']
            info=tarfile.TarInfo(row['relative']);info.size=row['bytes'];info.mode=0o600
            with Path(row['path']).open('rb') as source:bundle.addfile(info,source)
            assert target.tell()<=cap,'Compressed cap exceeded; all originals retained'
    assert local.stat().st_size<=cap
    localref=ref(local);r=remote.reservation
    argv=ssh()+[shlex.join(['python3','-c',REMOTE,r['remote_root'],r['owner'],name,localref['sha256'],mapref['sha256'],str(local.stat().st_size)])]
    with local.open('rb') as source:
        transfer=subprocess.run(argv,stdin=source,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=1800)
    (out/'transfer-stderr.log').write_bytes(transfer.stderr)
    assert transfer.returncode==0,'Transfer failed; retain all local copies'
    receipt=json.loads(transfer.stdout);assert receipt['passed'] and receipt['sha256']==localref['sha256'] and receipt['verified_members']==len(files)
    write(out/'verified.json',dict(receipt,restore_map=mapref,local_archive=localref),private=True)
    # Persist the two small receipts independently of the RAM staging area.
    import shutil
    for path in [index_path,Path(index['completed'][0]['receipt']['path'])]:
        dest=out/('saved-'+path.name)
        assert not dest.exists()
        shutil.copyfile(path,dest)
        assert ref(dest)['sha256']==ref(path)['sha256']
    protected={'cell-receipt.json','index-final.json'}
    candidates=[r for r in files if Path(r['path']).name not in protected]
    if release:
        release_verified_copies(batch,files,protected,local,localref,out)
    write(out/'result.json',dict(passed=True,verified=ref(out/'verified.json'),released=release,
        released_files=len(candidates)+1 if release else 0,protected_names=sorted(protected)),private=True)
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--index',required=True);p.add_argument('--output',required=True);p.add_argument('--release',action='store_true')
    a=p.parse_args();print(json.dumps(archive(a.index,a.output,a.release)))
