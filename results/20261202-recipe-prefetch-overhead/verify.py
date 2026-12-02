"""Verify package files and every selected original archive member, without extraction."""
import hashlib,json,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def digest(stream):
 h=hashlib.sha256()
 for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def main():
 manifest=json.loads((ROOT/'manifest.json').read_text())
 for name,want in manifest['files'].items():
  with (ROOT/name).open('rb') as f:assert digest(f)==want,name
 mapping=json.loads((ROOT/'source-map.json').read_text());archives={};count=0
 for r in mapping:
  if 'archive' in r:archives.setdefault(r['archive'],{})[r['member']]=r['sha256']
  elif not r.get('gzip_encoded'):
   with (ROOT/r['file']).open('rb')as f:assert digest(f)==r['sha256'],r['file']
  else:
   import gzip
   with gzip.open(ROOT/r['file'],'rb')as f:assert digest(f)==r['sha256'],r['file']
 for name,wanted in archives.items():
  seen=set()
  with tarfile.open(ROOT/name,'r|xz')as tar:
   for member in tar:
    assert member.isfile()and member.name in wanted and member.name not in seen,member.name
    with tar.extractfile(member)as f:assert digest(f)==wanted[member.name],member.name
    seen.add(member.name);count+=1
  assert seen==set(wanted),name
 print(json.dumps({'passed':True,'package_files':len(manifest['files']),'archive_members':count,'archives':len(archives)}))
if __name__=='__main__':main()
