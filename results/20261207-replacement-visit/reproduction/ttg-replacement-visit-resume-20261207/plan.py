"""Prospective remaining-six scope after an evidence-retention boundary stop."""
import ast,hashlib,json,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution'))
from remote import RemoteOwned

def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):
 assert ref(r['path'])==r;return Path(r['path'])
def write(p,d):
 with Path(p).open('x') as f:json.dump(d,f,indent=2);f.write('\n')
def build(oldindex,out):
 ip=Path(oldindex);idx=json.loads(ip.read_text());p=json.loads(checked(idx['plan']).read_text());assert not idx['passed'] and idx['error']=='AssertionError: Retained cell evidence cap'
 assert idx['source_after_passed'] and not idx['cleanup_errors'] and idx['guard_error'] is None and idx['tunnel_exit']==0
 assert all(c['exit_code']==0 for c in idx['owned_processes']);assert idx['stopped']['after']['pg_status']==3 and not idx['stopped']['after']['pidfile_exists']
 assert len(idx['rows'])==12 and [r['cell_id'] for r in idx['rows']]==[c['cell_id'] for c in p['cells'][:12]]
 for row in idx['rows']:
  s=json.loads(checked(row['summary']).read_text());assert s['passed'] and s['native_and_physical_oracles_passed'];assert len(s['workflows'])==6
  checked(row['archive']);checked(row['release'])
 sources=json.loads(checked(p['sources']).read_text())['files']
 for r in sources:checked(r)
 root0=Path(p['RAM_root']);metadata_sizes=[sum(x.stat().st_size for x in s.iterdir() if x.is_file() and not x.is_symlink()) for s in root0.glob('formal-cell-*') if s.is_dir() and not s.name.endswith('-archive')]
 out=Path(out).resolve();base=Path('/run/user')/str(os.getuid());assert out.parent==base and not out.exists()
 remote=RemoteOwned(p['reservation']['path']);status=remote.rpc('status',record=False);cap=remote.capacity();assert status['pg_status']==3 and not status['pidfile_exists']
 MiB=1024**2;GiB=1024**3
 limits=dict(p['resources']);limits.update(retained_status_maps_cap=GiB,misc_private_proof_cap=64*MiB,remote_archive_cap=6*32*MiB)
 assert limits['retained_status_maps_cap']+limits['per_cell_raw_cap']+limits['cache_cap']+limits['runtime_snapshot_cap']+limits['misc_private_proof_cap']+limits['per_cell_archive_cap']<=limits['tmpfs_file_cap']
 # Four remaining TTG cells; two remaining Off cells have much smaller receipts.
 forecast=2*max(metadata_sizes)*4+2*2*100000
 assert forecast<limits['retained_status_maps_cap']
 disk=shutil.disk_usage(HERE).free;free=shutil.disk_usage(base).free;mem=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
 assert disk>limits['disk_floor']+limits['source_proof_workspace_cap'] and free>3*GiB and mem>8*GiB
 assert cap['free_bytes']>limits['remote_free_floor']+limits['remote_PG_delta_cap']+limits['remote_archive_cap']
 out.mkdir(mode=0o700);root=base/('ttg-cost-model-accuracy-20261203-replacement-visit-'+out.name);assert not root.exists()
 q=dict(p);q.pop('versions');q.update(RAM_root=str(root),resources=limits,carry_cases=[p['cases'][0]],carry_rows=idx['rows'],continuation=dict(parent_index=ref(ip),accepted_carry=12,fresh_cells=6,excluded_completed_boundary_cell=p['cells'][12]['cell_id'],old_data_untouched=True,physical_database_note='ERPNext all repeats and OpenFGA r0 carried. OpenFGA r1/r2 use a fresh DB/actor with byte-identical fixture and common modes; no model/DB context carry.'),actual_capacity=dict(disk_free=disk,tmpfs_free=free,MemAvailable=mem,remote=cap,owned_status=status),retention_forecast=dict(max_observed_retained_cell_bytes=max(metadata_sizes),two_times_remaining_four_TTG_plus_two_Off=forecast,prospective_retained_cap=GiB,old_512MiB_failure_preserved=True))
 env=dict(q['environment']);env.update(TTG_RUNTIME_CACHE=str(root/'cache/runtime'),TTG_CACHE_DIR=str(root/'cache/compiler'),TMPDIR=str(root/'tmp'));q['environment']=env
 q['service_entrypoint']=ref(HERE/'serve.py')
 files={Path(r['path']) for r in sources};files.update(HERE.glob('*.py'));files.update([ip,Path(p['sources']['path'])])
 sf=out/'sources.json';write(sf,dict(files=sorted([ref(x) for x in files],key=lambda r:r['path'])));q['sources']=ref(sf)
 candidate=out/'candidate-plan.json';write(candidate,q);q['versions']=dict(candidate=dict(plan=ref(candidate),source=p['source_freeze']))
 write(out/'plan.json',q);write(out/'manifest.json',dict(passed=True,plan=ref(out/'plan.json'),native_launched=False))
 print(json.dumps(dict(plan=ref(out/'plan.json'),actual_capacity=q['actual_capacity'],forecast=q['retention_forecast'])))
if __name__=='__main__':build(*sys.argv[1:])
