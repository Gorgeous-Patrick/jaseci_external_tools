"""Post-stop audit: counts, source, restoration receipts, dedicated lifecycle only."""
import collections,hashlib,json,sys,time
from pathlib import Path
E=Path(__file__).resolve().parents[1];ROOT=E.parents[2];RUN=E/'run-v1'
sys.path.insert(0,str(ROOT/'reproduction/visitweave-openfga-cache-matched-20261212'))
from remote_owned import Remote

def ref(p):
 p=Path(p);return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def check(r):
 a=ref(r['path']);assert a['sha256']==r['sha256'],r['path']
 if 'bytes'in r:assert Path(r['path']).stat().st_size==r['bytes']
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
suite=json.loads((RUN/'native/suite-index.json').read_text());plan=json.loads((RUN/'plan.json').read_text())
assert suite['passed'] and suite['source_after_passed']
assert len(suite['rows'])==3 and all(r['exit_code']==0 and r['status']=='passed'for r in suite['rows'])
assert suite['planned_apps']==plan['apps']
counts=collections.Counter();phasecounts={};owners=[];cells=[];children=[];archives=0
for app in plan['apps']:
 task=RUN/'native'/app;config=json.loads((task/'prepared.json').read_text())
 assert 'jac-adaptive-wait'in config['arms'] and 'jac-adaptive'not in config['arms']
 for stage in ('pilot','main'):
  path=task/stage/'index.json';index=json.loads(path.read_text());assert index['passed'] and index['source_after_passed'] and not index.get('failure')
  reps=range(1 if stage=='pilot'else 3)
  expected={(r,arm)for r in reps for arm in config['arms']}
  assert {(r['cell']['repeat'],r['cell']['arm'])for r in index['rows']}==expected and len(index['rows'])==len(expected)
  for row in index['rows']:
   assert row['passed'];receipt=row['archive_receipt'];assert receipt['passed']
   assert receipt['remote_full_readback']['full_member_readback'] and receipt['independent_download']['passed']
   assert receipt['archive']['sha256']==receipt['independent_download']['sha256']
   for k in ('member_map','status','journal'):check(receipt[k])
   status=json.loads(Path(receipt['status']['path']).read_text());assert status['passed']
   assert row['summary']['sha256']==receipt['summary_archive']['sha256']
   counts[stage+'_cells']+=1;archives+=receipt['archive']['bytes']
   for phase,v in status['phases'].items():
    counts[stage+'_workflows']+=v['workflows'];counts[stage+'_http']+=v['business_requests']
    key=stage+'/'+phase;phasecounts.setdefault(key,collections.Counter()).update(v)
   cells.append(dict(app=app,stage=stage,cell=row['cell'],summary_archive=receipt['summary_archive'],status=receipt['status'],member_map=receipt['member_map'],journal=receipt['journal']))
 for path in task.glob('lifecycle-*.json'):
  v=json.loads(path.read_text());assert v['guard_error']is None
  assert v['stopped']['after']['pg_status']==3 and not v['stopped']['after']['pidfile_exists']
  assert all(c['exit_code']==0 for c in v['children']);children+=v['children']
 remote=Remote(task/'remote');state=remote.rpc('status',record=False)
 assert state['pg_status']==3 and not state['pidfile_exists'];owners.append(dict(app=app,reservation=ref(task/'remote/reservation.json'),state=state))
assert dict(counts)==dict(main_cells=12,pilot_cells=4,main_workflows=132,pilot_workflows=16,main_http=528,pilot_http=64),counts
sources=json.loads((RUN/'source-manifest.json').read_text())
for r in sources['files']:check(r)
write(E/'completed-cell-index.json',dict(passed=True,cells=cells))
write(E/'verification-v1.json',dict(passed=True,utc=time.time(),counts=counts,phase_counts=phasecounts,source_files=len(sources['files']),all_sources_unchanged=True,owned_children=len(children),all_owned_children_exit0=True,owners=owners,archive_bytes=archives,archives=16,cell_index=ref(E/'completed-cell-index.json'),suite=ref(RUN/'native/suite-index.json'),plan=ref(RUN/'plan.json'),performance_analysis_deferred=True))
print(json.dumps(dict(passed=True,counts=counts,archives=16,archive_bytes=archives,owned_children=len(children),source_files=len(sources['files']))))
