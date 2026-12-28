"""Reconcile OpenMRS foreground protocol time against the six closed archives."""
import collections,csv,gzip,hashlib,io,json,math,shlex,statistics,subprocess,tarfile
from pathlib import Path
F=Path(__file__).resolve().parents[1]
H=F.parents[1]/'project-notes/measurements'/F.name
def checked(ref):
 raw=Path(ref['path']).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==ref['sha256']
 return json.loads(raw)
def fetch(d):
 a=checked(d['archive'])
 assert d['passed'] and a['passed'] and a['map_sha256']==a['restore_map']['sha256']
 m,=[r for r in checked(a['restore_map'])['files'] if r['relative'].endswith('/exchanges.jsonl.gz')]
 path=Path(a['path'])
 assert path.is_relative_to('/home/baichuan/data/visitweave/cold-storage/db-images') and '..' not in path.parts
 assert path.name.startswith('batch-'+d['item']['key']+'-')
 archive=subprocess.run(['ssh','-o','BatchMode=yes','clarity1',shlex.join(['cat','--',str(path)])],check=True,capture_output=True,timeout=120).stdout
 assert len(archive)==a['bytes'] and hashlib.sha256(archive).hexdigest()==a['sha256']
 with tarfile.open(mode='r:gz',fileobj=io.BytesIO(archive)) as t:
  member=t.getmember(m['relative']);assert member.isfile()
  buf=t.extractfile(member).read()
 assert len(buf)==m['bytes'] and hashlib.sha256(buf).hexdigest()==m['sha256']
 return gzip.decompress(buf).splitlines()
def analyze(arm,i):
 f=H/'other-v2'/f'external-openmrs_concept_set-main-{i}-{arm}.json.gz'
 d=json.load(gzip.open(f))
 ev=d['times']['evaluation'];tot=ev['totals']
 assert ev['workflows']==8 and tot['background_exchanges']==tot['protocol_overlap_ms']==0
 groups=collections.defaultdict(collections.Counter)
 for line in fetch(d):
  r=json.loads(line)
  if r['phase']!='evaluation':continue
  assert r['role']=='foreground'
  c=r['fig7_category']
  pt=r['protocol_ms'];pg=r['server_processing_ms']
  assert abs(pt-(r['ready_ns']-r['send_ns'])/1e6)<1e-5
  groups[c].update(exchanges=1,sql=len(r['server_statements']),sent_bytes=r['sent_bytes'],protocol_ms=pt,server_ms=pg,remainder_ms=pt-pg)
 assert set(groups)=={'combined','control','payload'},list(groups)
 for cat,val in groups.items():assert val['exchanges']==tot['fig7_'+cat]
 for field,col in [('exchanges','exchanges'),('sql','sql_completed'),('protocol_ms','all_protocol_union_ms'),('server_ms','server_processing_sum_ms')]:
  assert math.isclose(sum(v[field] for v in groups.values()),tot[col],abs_tol=1e-5),field
 return [dict(arm=arm,repeat=i,category=k,**{c:v/8 for c,v in row.items()})for k,row in sorted(groups.items())]
rows=[]
for arm in ['sequelize_original','jac-off']:
 for i in range(3):
  rows+=analyze(arm,i)
  print(arm,i,'ok',flush=True)
 for cat in ['combined','payload','control']:
  print(arm,cat,{c:round(statistics.mean(r[c] for r in rows if r['arm']==arm and r['category']==cat),4) for c in list(rows[0])[3:]},flush=True)
with (H/'openmrs-foreground.csv').open('x',newline='') as stream:
 writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
 writer.writeheader();writer.writerows(rows)
