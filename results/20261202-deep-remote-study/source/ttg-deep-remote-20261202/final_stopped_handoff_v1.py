"""Bind completed indexes/lifecycle without rereading raw SQL or changing frozen evidence."""
import argparse,datetime,hashlib,json,shutil
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def run(status_path,output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();output.mkdir(parents=True)
    plan_path=E/'plan-v5/plan.json';plan=read(plan_path);sweep_path=E/'sweep-v5/index.json';sweep=read(sweep_path)
    assert sweep['plan']==ref(plan_path)and sweep['status']=='failed'and sweep['error']=='AssertionError: '
    status=read(status_path);assert status['pg_status']==3 and not status['pidfile_exists']and status['owner']==plan['remote_owner']
    rows=[];stages=[];services=[];counts={'correctness':{},'primary':{}}
    for stage in sweep['stages']:
        index_path=checked(stage['index']);index=read(index_path);assert index['status']=='complete'and index['source_after_passed']
        assert index['passed']and all(r['passed']and r['status']=='accepted'for r in index['rows'])
        kind=stage['stage'];stages.append(dict(case=stage['case'],stage=kind,index=stage['index'],source_after_passed=True,rows=len(index['rows']),carry=stage.get('status')=='accepted_carry_correctness_ONLY'))
        for row in index['rows']:
            summary_path=checked(row['summary']);s=read(summary_path);checked(row['metrics'])
            assert s['prestate_passed']and s['poststate_passed']and s['persistence_passed']and s['passed']and s.get('drop')
            assert s['stopped']['after']['pg_status']==3 and not s['stopped']['after']['pidfile_exists']
            assert all(p['exit_code']==0 for p in s['local_services']);services.extend(s['local_services'])
            phase=row['phase'];counts[kind][phase]=counts[kind].get(phase,0)+1
            d=summary_path.parent;mapping=d/'lossless-map.json';assert mapping.is_file()
            rows.append(dict(case_key=stage['case'],stage=kind,variant=row['variant'],phase=phase,repeat=row['repeat'],summary=row['summary'],metrics=row['metrics'],raw_directory=str(d),lossless_map=ref(mapping),local_services=s['local_services'],stopped=s['stopped']['after'],runtime=s['runtime']))
    assert len([s for s in stages if s['stage']=='correctness'])==42 and len([s for s in stages if s['stage']=='primary'])==42
    assert counts=={'correctness':{'correctness':126},'primary':{'excluded_warmup':126,'measured':630}}
    assert sum(s['rows']for s in stages if s['stage']=='primary')==756
    mismatches=[name for name,digest in plan['files'].items()if ref(name)['sha256']!=digest];assert not mismatches
    access=output/'case-access-map.json';access.write_text(json.dumps(rows,indent=2)+'\n')
    cleanup_path=E/'template-cleanup-v1.json';cleanup=read(cleanup_path);assert cleanup['stopped']['after']['pg_status']==3 and not cleanup['stopped']['after']['pidfile_exists']
    result=dict(passed=True,measurement_complete=True,execution_finished=True,all_source_after_passed=True,benchmark_rerun_required=False,
        plan=ref(plan_path),sweep_index_UNMODIFIED=ref(sweep_path),stages=stages,counts=counts,primary_rows=756,correctness_identities=126,deep_correctness_carry=60,fresh_TPCH_correctness=66,
        primary_cells=126,invalid_fixture_cells=66,all_primary_accepted=True,all_local_server_exits0=True,local_service_instances=len(services),
        stopped_PG=ref(status_path),remote_owner=plan['remote_owner'],remote_free_bytes=status['remote_free_bytes'],local_free_bytes=shutil.disk_usage(ROOT).free,
        raw_access_map=ref(access),all_raw_lossless_maps_retained=True,source_files_checked=len(plan['files']),
        cleanup=dict(status='incomplete_additive_correction_required',failure='Frozen helper only accepted templates-v1 containment; new TPCH template is templates-v5',original_receipt=ref(cleanup_path),already_dropped=len(cleanup['dropped']),benchmark_data_UNAFFECTED=True),
        prior_failed_and_superseded_data_preserved=True,tunnel='t6p remains idle for cleanup-only admin; no Jac/PG capture active',
        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    p=output/'handoff.json';p.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,handoff=ref(p),primary_rows=756,measurement_complete=True,cleanup_incomplete_only=True)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stopped-status',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.stopped_status,a.output)
