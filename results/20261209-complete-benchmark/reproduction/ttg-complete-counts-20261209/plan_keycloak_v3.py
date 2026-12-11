"""Bind isolated count-only runs to the completed two-app performance source."""
import hashlib,json,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution'))
from remote import RemoteOwned

def ref(p):
 p=Path(p).resolve();return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def checked(r):
 assert ref(r['path'])==r;return Path(r['path'])
def write(p,d):
 with Path(p).open('x') as f:json.dump(d,f,indent=2);f.write('\n')
def build(perf_index,out):
 ip=Path(perf_index);idx=json.loads(ip.read_text());assert idx['passed'] and idx['source_after_passed'] and not idx['cleanup_errors'] and idx['guard_error'] is None
 p=json.loads(checked(idx['plan']).read_text());assert len(idx['rows'])==36
 p['cases']=['keycloak_attribute_inheritance/larger']
 old_sources=json.loads(checked(p['sources']).read_text())['files']
 for r in old_sources:checked(r)
 out=Path(out).resolve();base=Path('/run/user')/str(os.getuid());assert out.parent==base and not out.exists()
 remote=RemoteOwned(p['reservation']['path']);status=remote.rpc('status',record=False);cap=remote.capacity();assert status['pg_status']==3 and not status['pidfile_exists']
 root=base/('ttg-cost-model-accuracy-20261203-replacement-visit-count-'+out.name);assert not root.exists()
 GiB=1024**3;MiB=1024**2
 r=dict(p['resources']);r.update(tmpfs_file_cap=768*MiB,cache_cap=64*MiB,per_cell_raw_cap=128*MiB,per_cell_archive_cap=32*MiB,remote_archive_cap=96*MiB,retained_status_maps_cap=128*MiB,misc_private_proof_cap=280*MiB,plan_metadata_cap=8*MiB)
 disk=shutil.disk_usage(HERE).free;free=shutil.disk_usage(base).free;mem=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
 assert free+p['runtime_snapshot_bytes']>r['tmpfs_file_cap']+r['tmpfs_free_headroom'] and mem>8*GiB and disk>r['disk_floor']+r['source_proof_workspace_cap']
 assert cap['free_bytes']>r['remote_free_floor']+r['remote_PG_delta_cap']+r['remote_archive_cap']
 out.mkdir(mode=0o700)
 reuse=dict(passed=True,performance_index=ref(ip),performance_plan=idx['plan'],source_manifest=p['sources'],all_source_hashes_match=True,fixtures='same seed42 and identical current adapters; freshly imported into NEW count-only databases',timing_reuse=False)
 accepted_summaries=[json.loads(checked(row['summary']).read_text()) for row in idx['rows']]
 expected={}
 for ci,case in enumerate(p['cases']):
  matched=[s for s in accepted_summaries if s['cell']['case_id']==case]
  assert len(matched)==9
  app=Path(matched[-1]['source']['source_dir'])
  for previous in matched:
   other=Path(previous['source']['source_dir'])
   for name in ['server.jac','dataset/fixture.json','expected.json']:
    assert ref(other/name)['sha256']==ref(app/name)['sha256']
  expected[case]={n:ref(app/n) for n in ['server.jac','native_suite.py','native_seed.py','assemble.py','dataset/fixture.json','expected.json'] if (app/n).is_file()}
 reuse['expected_prepared_files']=expected
 write(out/'source-reuse.json',reuse)
 files={Path(x['path']) for x in old_sources};files.update(HERE.glob('*.py'))
 for d in ['ttg-complete-experiment-20261207','ttg-complete-report-20261207']:
  files.update((ROOT/'reproduction'/d).glob('*.py'))
 source=out/'sources.json';write(source,dict(files=sorted([ref(f) for f in files],key=lambda x:x['path'])))
 cells=[]
 for case in p['cases']:
  for mode in ['off','base','adaptive']:
   cells.append(dict(cell_id=f'formal-cell-dec9-count-{len(cells):02d}-{mode}',case_id=case,policy_mode=mode,mode=mode,index=len(cells)))
 env=dict(p['environment']);env.update(TTG_RUNTIME_CACHE=str(root/'cache/runtime'),TTG_CACHE_DIR=str(root/'cache/compiler'),TMPDIR=str(root/'tmp'))
 q={k:p[k] for k in ['reservation','launch_argv','python_paths','observer_installers','control_module','metrics_source','source_freeze','runtime_snapshot_bytes','fixture_seed','cases']}
 q['expected_prepared_files']=expected
 q.update(schema='ttg-complete-counts-plan-v1',ready=True,stage='Dec9 renewed OpenMRS/Keycloak dynamic counts; no timing inference',RAM_root=str(root),staging_base=str(base),plan_metadata_dir=str(out),sources=ref(source),source_reuse_receipt_ref=ref(out/'source-reuse.json'),environment=env,modes=['off','base','adaptive'],cells=cells,carry_rows=[],resources=r,service_entrypoint=ref(HERE/'serve_count_bind_entries_v4.py'),catalog_source=ref(HERE/'catalog.py'),release_verified_new_duplicates=False,declared=dict(cells=3,cases=1,workflows_per_cell=1,business_http=15,native_deadline_seconds=3600,cold=1,warmup=0,evaluation=0,no_performance_claim=True,no_runtime_waits=True,no_DROP=True),actual_capacity=dict(disk_free=disk,tmpfs_free=free,MemAvailable=mem,remote=cap,owned_status=status))
 write(out/'plan.json',q);write(out/'manifest.json',dict(passed=True,plan=ref(out/'plan.json'),native_launched=False))
 print(json.dumps(dict(plan=ref(out/'plan.json'),actual_capacity=q['actual_capacity'])))
if __name__=='__main__':build(*sys.argv[1:])
