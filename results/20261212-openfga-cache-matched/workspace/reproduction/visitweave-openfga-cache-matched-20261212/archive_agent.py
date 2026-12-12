"""One NEW study owner's lossless archive transport. No DB or old-data actions."""
import hashlib,json,os,re,shutil,sys,tarfile
from pathlib import Path
from uuid import UUID
STUDY='visitweave-openfga-cache-matched-20261212'
MAX_ARCHIVE=128*1024**2
MAX_RAW=512*1024**2
MAX_STUDY_ARCHIVES=2*1024**3
REMOTE_FLOOR=10*1024**3

def checked(owner,root_arg,name):
 assert str(UUID(owner))==owner
 root=Path(root_arg)
 assert root==Path.home()/'.local/share'/(STUDY+'-'+owner[:8])
 assert re.fullmatch(r'[A-Za-z0-9_.-]+\.tar\.gz',name) and '/' not in name
 for p in (root,root/'owner.json',root/'archives'):
  assert not p.is_symlink() and p.stat().st_uid==os.getuid()
 record=json.loads((root/'owner.json').read_text())
 assert (record['owner'],record['root'],record['uid'])==(owner,str(root),os.getuid())
 assert record['study']==STUDY
 return root/'archives'/name

def syncdir(path):
 fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)

def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024**2),b''):h.update(block)
 return h.hexdigest()

def capacity_before_upload(root,expected_bytes):
 """Only this NEW study's owned roots; count partials too, never old namespaces."""
 base=Path.home()/'.local/share';total=0;owners=0
 for candidate in base.glob(STUDY+'-*'):
  assert candidate.is_dir() and not candidate.is_symlink() and candidate.stat().st_uid==os.getuid()
  owner_path=candidate/'owner.json';assert not owner_path.is_symlink()
  record=json.loads(owner_path.read_text());owner=record['owner']
  assert str(UUID(owner))==owner and candidate.name==STUDY+'-'+owner[:8]
  assert (record['study'],record['root'],record['uid'])==(STUDY,str(candidate),os.getuid())
  archives=candidate/'archives';assert archives.is_dir() and not archives.is_symlink()
  for p in archives.iterdir():
   assert p.is_file() and not p.is_symlink() and p.stat().st_uid==os.getuid()
   total+=p.stat().st_size
  owners+=1
 free=shutil.disk_usage(root).free
 assert total+expected_bytes<=MAX_STUDY_ARCHIVES,'New study cumulative archive cap; no upload'
 assert free-expected_bytes>=REMOTE_FLOOR,'Remote free-space floor; no upload'
 return dict(owned_roots=owners,archive_bytes_before=total,incoming_bytes=expected_bytes,
   cumulative_cap=MAX_STUDY_ARCHIVES,free_before=free,free_floor=REMOTE_FLOOR)


def main():
 action,owner,root,name=sys.argv[1:5];path=checked(owner,root,name)
 expected_sha=sys.argv[5];expected_bytes=int(sys.argv[6])
 assert re.fullmatch('[a-f0-9]{64}',expected_sha) and 0<expected_bytes<=MAX_ARCHIVE
 if action=='upload':
  capacity=capacity_before_upload(path.parent.parent,expected_bytes)
  assert not path.exists() and not path.is_symlink()
  partial=path.with_name(path.name+'.partial');assert not partial.exists() and not partial.is_symlink()
  h=hashlib.sha256();total=0
  fd=os.open(partial,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'wb') as f:
   for block in iter(lambda:sys.stdin.buffer.read(1024**2),b''):
    total+=len(block);assert total<=expected_bytes;h.update(block);f.write(block)
   f.flush();os.fsync(f.fileno())
  assert total==expected_bytes and h.hexdigest()==expected_sha
  os.rename(partial,path);syncdir(path.parent)
  print(json.dumps(dict(passed=True,action=action,owner=owner,path=str(path),sha256=h.hexdigest(),bytes=total,capacity=capacity)))
 elif action=='verify':
  assert path.is_file() and not path.is_symlink() and path.stat().st_size==expected_bytes and sha(path)==expected_sha
  rows=json.load(sys.stdin);expected={r['member']:r for r in rows};assert len(expected)==len(rows)
  assert sum(r['bytes']for r in rows)<=MAX_RAW
  for member in expected:
   p=Path(member);assert not p.is_absolute() and '..' not in p.parts and 'private' not in p.parts
   assert p.name not in ('credentials.json','auth-secret.json')
  seen=set()
  with tarfile.open(path,'r:gz') as archive:
   for member in archive:
    assert member.isfile() and member.name in expected and member.name not in seen
    row=expected[member.name];assert member.size==row['bytes']
    h=hashlib.sha256();stream=archive.extractfile(member)
    for block in iter(lambda:stream.read(1024**2),b''):h.update(block)
    assert h.hexdigest()==row['sha256'];seen.add(member.name)
  assert seen==set(expected)
  print(json.dumps(dict(passed=True,action=action,owner=owner,path=str(path),sha256=expected_sha,bytes=expected_bytes,
    member_count=len(seen),uncompressed_bytes=sum(r['bytes']for r in rows),full_member_readback=True)))
 elif action=='download':
  assert path.is_file() and not path.is_symlink() and path.stat().st_size==expected_bytes
  with path.open('rb') as f:
   for block in iter(lambda:f.read(1024**2),b''):sys.stdout.buffer.write(block)
 else:raise ValueError(action)
if __name__=='__main__':main()
