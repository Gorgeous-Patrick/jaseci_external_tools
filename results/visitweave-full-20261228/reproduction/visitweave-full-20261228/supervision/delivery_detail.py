"""Recheck only closed archives. Copy selected measurements to a private scratch area."""
from pathlib import Path
import sys,csv,json,gzip,io,tarfile,hashlib,subprocess,shlex
F=Path(__file__).resolve().parents[1]
H=F.parents[1]/'project-notes/measurements'/F.name
out=H/'detail-extract'
def sha(b):return hashlib.sha256(b).hexdigest()
def checked(ref):
 b=Path(ref['path']).read_bytes();assert sha(b)==ref['sha256'];return json.loads(b)
def main():
 out.mkdir(exist_ok=True,mode=0o700)
 for kind,files in [('prediction',('prediction-normalized.json',)),('external',('workflows.jsonl.gz','requests.jsonl.gz'))]:
  rows=sorted((H/'other-v2').glob(kind+'-*-main-*.json.gz'))
  assert len(rows)==(15 if kind=='prediction' else 198)
  for i,p in enumerate(rows):
   v=json.load(gzip.open(p));a=checked(v['archive']);m=checked(a['restore_map']);k=v['item']['key']
   assert a['passed'] and v['passed'] and p.name==k+'.json.gz' and a['map_sha256']==a['restore_map']['sha256']
   members=[x for x in m['files'] if Path(x['relative']).name in files]
   assert len(members)==len(files)==len({Path(x['relative']).name for x in members})
   if kind=='prediction':assert v['prediction']['normalized_source']['sha256']==members[0]['sha256']
   path=Path(a['path'])
   assert path.is_relative_to('/home/baichuan/data/visitweave/cold-storage/db-images') and '..' not in path.parts and path.name.startswith('batch-'+k+'-')
   target=out/k
   target.mkdir(exist_ok=True)
   missing=[x for x in members if not (target/Path(x['relative']).name).exists()]
   if missing:
    buf=subprocess.run(['ssh','-o','BatchMode=yes','clarity1',shlex.join(['cat','--',str(path)])],capture_output=True,check=True,timeout=160).stdout
    assert len(buf)==a['bytes'] and sha(buf)==a['sha256']
    with tarfile.open(fileobj=io.BytesIO(buf),mode='r:gz') as t:
     for x in missing:
      f=t.getmember(x['relative']);assert f.isfile()
      b=t.extractfile(f).read();assert len(b)==x['bytes'] and sha(b)==x['sha256']
      with (target/Path(f.name).name).open('xb') as stream:stream.write(b)
   for x in members:assert sha((target/Path(x['relative']).name).read_bytes())==x['sha256']
   if (i+1)%20==0 or i+1==len(rows) or i==0: print(kind,i+1,len(rows),flush=True)
if __name__=='__main__':main()
