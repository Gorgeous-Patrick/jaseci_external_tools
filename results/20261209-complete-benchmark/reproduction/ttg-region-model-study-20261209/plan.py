"""Prospective new two-app scope; immutable source snapshot, no outcome-dependent counts."""
import sys,os,json,hashlib,shutil,ast
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
EXEC=ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0,str(EXEC))
from remote import RemoteOwned

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,d):
 with p.open('x') as f:json.dump(d,f,indent=2);f.write('\n')
def build(out, stage, correctness_index):
 assert stage == 'models3'
 completed=json.loads(Path(correctness_index).read_text())
 assert completed['passed'] and completed['source_after_passed'] and len(completed['rows'])==6
 assert not completed['cleanup_errors'] and completed['stopped']['after']['pg_status']==3
 out=Path(out).resolve();base=Path('/run/user')/str(os.getuid());assert out.parent==base and not out.exists()
 if not base.exists():base.mkdir(mode=0o700)
 assert base.is_dir() and not base.is_symlink() and base.stat().st_uid==os.getuid()
 parentpath=Path('/run/user')/str(os.getuid())/'ttg-complete-missing36-plan-20261207-ready-v4/plan.json';parent=json.loads(parentpath.read_text())
 remote=RemoteOwned(parent['reservation']['path']);status=remote.rpc('status',record=False);assert status['pg_status']==3 and not status['pidfile_exists']
 cap=remote.capacity();MiB=1024**2;GiB=1024**3
 r=dict(disk_floor=128*MiB,source_proof_workspace_cap=8*MiB,tmpfs_file_cap=1536*MiB,runtime_snapshot_cap=128*MiB,cache_cap=256*MiB,retained_status_maps_cap=512*MiB,per_cell_raw_cap=512*MiB,per_cell_archive_cap=32*MiB,misc_private_proof_cap=96*MiB,tmpfs_free_headroom=GiB,process_rss_reserve=4*GiB,helper_rss_reserve=GiB,memavailable_headroom=GiB,remote_PG_delta_cap=GiB,remote_archive_cap=9*32*MiB,remote_free_floor=10*GiB)
 disk=shutil.disk_usage(HERE).free;free=shutil.disk_usage(base).free;mem=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
 assert disk>r['disk_floor']+r['source_proof_workspace_cap'];assert free>r['tmpfs_file_cap']+r['tmpfs_free_headroom'] and mem>8*GiB;assert cap['free_bytes']>r['remote_free_floor']+r['remote_PG_delta_cap']+r['remote_archive_cap']
 out.mkdir(mode=0o700);live=ROOT/'jac-ttg/jac';snapshot=out/'runtime';rows=[]
 for p in sorted(live.rglob('*')):
  rel=p.relative_to(live)
  if any(x in ('__pycache__','.jac','tests','examples') for x in rel.parts):continue
  if not (rel.parts[0]=='jaclang' or len(rel.parts)==1 and p.suffix=='.py'):continue
  if not p.is_file():continue
  assert not p.is_symlink();q=snapshot/'jac'/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q);rows.append(dict(live=ref(p),snapshot=ref(q)))
 size=sum(Path(x['snapshot']['path']).stat().st_size for x in rows);assert size<=r['runtime_snapshot_cap']
 freeze=out/'runtime-source.json';write(freeze,dict(live_source=str(live),files=rows,snapshot_bytes=size))
 files={Path(x['snapshot']['path']) for x in rows}
 # Bind every actual support path carried by the established harness; skip former RAM snapshots.
 for x in json.loads(Path(parent['sources']['path']).read_text())['files']:
  p=Path(x['path'])
  if p.is_relative_to(ROOT) and p.is_file():files.add(p)
 files.update(HERE.glob('*.py'))
 for p in (ROOT/'jaseci_external_tools/deep_visit_suite').rglob('*'):
  if p.is_file() and p.suffix in ('.py','.jac') and '__pycache__' not in p.parts:files.add(p)
 for app in ('erpnext_cost_rollup','openfga_check','openmrs_concept_set','keycloak_attribute_inheritance'):
  for p in (ROOT/'jaseci_external_tools/conditional_business_suite'/app).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:files.add(p)
 for family in ('daytrader_visit_suite',):
  for p in (ROOT/'jaseci_external_tools'/family).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:files.add(p)
 files.add(ROOT/'reproduction/ttg-conditional-ablation-remaining-20261206/suite_adapters.py')
 files.update([parentpath,freeze,ROOT/'reproduction/ttg-continuation-performance/runtime.sh'])
 source=out/'sources.json';write(source,dict(files=sorted([ref(p) for p in files],key=lambda x:x['path'])))
 sys.path.insert(0,str(ROOT/'jaseci_external_tools'))
 from deep_visit_suite.catalog import catalog as deep_catalog
 cases=['openmrs_concept_set/larger','keycloak_attribute_inheritance/larger','openfga_check/larger']
 assert len(cases)==3
 modes=['adaptive'];labels=dict(off='Off',base='TTG Base',adaptive='TTG Adaptive');cells=[]
 for ci,case in enumerate(cases):
  for rep in range(3):
   o=0
   for mode in modes[o:]+modes[:o]:cells.append(dict(cell_id=f'formal-cell-dec9-complete-{stage}-{len(cells):03d}-{ci}-r{rep}-{mode}',case_id=case,repeat=rep,mode=mode,arm=mode,label=labels[mode],version='candidate'))
 root=str(base/('ttg-cost-model-accuracy-20261203-replacement-visit-'+out.name));assert not Path(root).exists()
 p={k:parent[k] for k in ('reservation','launch_argv','python_paths','observer_installers','control_module','metrics_source')}
 env=dict(parent['environment']);env.update(TTG_RUNTIME_SOURCE=str(snapshot),TTG_RUNTIME_CACHE=root+'/cache/runtime',TTG_CACHE_DIR=root+'/cache/compiler',TMPDIR=root+'/tmp')
 p.update(ready=True,RAM_root=root,staging_base=str(base),environment=env,sources=ref(source),source_freeze=ref(freeze),runtime_snapshot_bytes=size,cases=cases,cells=cells,modes=['off','base','adaptive'],arms=modes,carry_cases=[],carry_rows=[],resources=r,service_entrypoint=ref(HERE/'serve.py'),SQL_semantic_helper=None,stage='Dec9 passive production-region-model diagnostics '+stage,correctness_handoff=ref(correctness_index),declared=dict(process_cells=len(cells),cold=1,warmup=16,evaluation=8,workflows_per_process=25,max_business_HTTP=900,native_deadline_seconds=7200),fixture_seed=42,no_DROP=True,no_wait_injection=True,release_verified_new_duplicates=True,all_evidence_preserved_losslessly=True,old_study_evidence_untouched=True,actual_capacity=dict(disk_free=disk,tmpfs_free=free,MemAvailable=mem,remote=cap,owned_status=status),primary='Exact actual forecast before native activation; per-process count error then equal mean across 3 processes; diagnostic HTTP excluded from main E2E',scope='OpenMRS larger, original Keycloak attributes larger, OpenFGA larger; passive actual-model forecasts and complete native traces. Fixed committed runtime 55e707b25. Diagnostic timings excluded from primary E2E; no branch/model/threshold changes.')
 candidate=out/'candidate-plan.json';write(candidate,p);p['versions']=dict(candidate=dict(plan=ref(candidate),source=ref(freeze)));write(out/'plan.json',p);write(out/'manifest.json',dict(passed=True,plan=ref(out/'plan.json'),native_launched=False,actual_capacity=p['actual_capacity']))
 print(json.dumps(dict(passed=True,plan=ref(out/'plan.json'),actual_capacity=p['actual_capacity'])),flush=True)
if __name__=='__main__':build(*sys.argv[1:])
