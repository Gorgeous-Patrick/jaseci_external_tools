"""Bind two count-only Keycloak workflows to a passive block-entry recorder."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'reproduction/ttg-cost-model-accuracy-20261203/execution'))
from remote import RemoteOwned


def ref(p):
    p=Path(p).resolve(strict=True)
    return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def checked(r):
    assert ref(r['path'])==r,r['path']
    return Path(r['path'])


def main(args):
    previous=json.loads(args.parent.read_text())
    stopped=json.loads(args.stopped.read_text())
    assert stopped['passed'] and stopped['plan']==ref(args.parent)
    assert stopped['controller_exit_code']==0 and stopped['source_after_passed']
    assert stopped['final_status']['pg_status']==3 and stopped['tunnel_exit']==0
    failed_path=ROOT/'project-notes/measurements/ttg-complete-experiment-20261207/count-keycloak-entries-v1-failed-stopped.json'
    failed=json.loads(failed_path.read_text())
    assert failed['controller_exit_code']==1 and failed['source_after_passed']
    failed_index=json.loads(checked(failed['index']).read_text())
    failed_plan=json.loads(checked(failed_index['plan']).read_text())
    for old in json.loads(checked(failed_plan['sources']).read_text())['files']:
        checked(old)
    oldsources=json.loads(checked(previous['sources']).read_text())['files']
    permitted={str(HERE/'test_member_proofs.py')}
    changes=[];sources=[]
    for old in oldsources:
        current=ref(old['path'])
        if current!=old:
            assert old['path'] in permitted,old['path']
            changes.append(dict(old=old,new=current,reason='additive offline mapper tests after native stop'))
        sources.append(current)
    freeze=json.loads(checked(previous['source_freeze']).read_text())
    for row in freeze['files']:
        checked(row['live']);checked(row['snapshot'])
    remote=RemoteOwned(checked(previous['reservation']))
    status=remote.rpc('status',record=False)
    assert status['pg_status']==3 and status['pid'] is None and not status['pidfile_exists']
    capacity=remote.capacity()
    out=args.output.resolve(); base=Path('/run/user')/str(os.getuid())
    assert out.parent==base and not out.exists()
    ram=base/'ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-complete-count-keycloak-entries-v2'
    assert not ram.exists()
    resources=dict(previous['resources'])
    disk=shutil.disk_usage(ROOT).free;tmp=shutil.disk_usage(base).free
    mem=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
    assert disk>resources['disk_floor']+resources['source_proof_workspace_cap']
    assert tmp>resources['tmpfs_file_cap']+resources['tmpfs_free_headroom']
    assert mem>resources['tmpfs_file_cap']+resources['process_rss_reserve']+resources['helper_rss_reserve']+resources['memavailable_headroom']
    assert capacity['free_bytes']>resources['remote_free_floor']+resources['remote_PG_delta_cap']+resources['remote_archive_cap']
    newpaths=[Path(__file__),args.observer,HERE/'observer.py',
              HERE/'observer_bind_entries_v4.py',HERE/'server_capture_bind_entries_v4.py',
              HERE/'serve_count_bind_entries_v4.py',HERE/'test_observer_bind_entries_v4.py']
    sources.extend(ref(p) for p in newpaths)
    sources.extend([ref(args.parent),ref(args.stopped)])
    sources.extend([ref(failed_path),failed['index'],failed_index['plan'],failed_plan['sources']])
    sources=list({r['path']:r for r in sources}.values())
    out.mkdir(mode=0o700)
    sp=out/'sources.json';sp.write_text(json.dumps(dict(files=sources),indent=2)+'\n')
    plan=dict(previous)
    case='keycloak-attribute-inheritance/larger'
    plan.update(stage='keycloak-logical-entries',namespace_version='entries-v2',RAM_root=str(ram),
        sources=ref(sp),plan_metadata_dir=str(out),carry_rows=[],carry_refs=[],continuation_case_ids=[],
        continuation_index=None,cases=[case],count_observer_source=ref(args.observer),
        service_entrypoint=ref(HERE/'serve_count_bind_entries_v4.py'),
        cells=[dict(cell_id=f'formal-cell-dec7-missing-count-keycloak-entries-v2-{mode}',
                    case_id=case,policy_mode=mode,mode=mode,index=i) for i,mode in enumerate(('off','base'))],
        parent_count_plan=ref(args.parent),parent_count_stopped=ref(args.stopped),
        excluded_failed_capture=ref(failed_path),failed_capture_pooled=False,
        source_delta=changes,logical_entry_recorder=dict(
            policy_registry_unchanged=True,attempt_alone_is_not_demand=True,
            native_demand_and_certificate_join_required=True,performance_claim=False))
    plan['declared']=dict(previous['declared'],cells=2,cases=1,new_cells=2,native_deadline_seconds=900)
    plan['environment']=dict(previous['environment'],TTG_RUNTIME_CACHE=str(ram/'cache/runtime'),
        TTG_CACHE_DIR=str(ram/'cache/compiler'),TMPDIR=str(ram/'tmp'))
    plan['actual_capacity']=dict(disk_free=disk,tmpfs_free=tmp,MemAvailable=mem,
        remote=capacity,owned_status=status,workspace_cushion=disk-resources['disk_floor']-resources['source_proof_workspace_cap'])
    pp=out/'plan.json';pp.write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps(dict(passed=True,plan=ref(pp),sources=ref(sp),cells=2,capacity=plan['actual_capacity'])))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--parent',type=Path,required=True)
    p.add_argument('--stopped',type=Path,required=True);p.add_argument('--observer',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);main(p.parse_args())
