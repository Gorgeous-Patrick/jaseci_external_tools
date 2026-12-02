"""Bounded validation of six already-accepted correctness rows; no timing carry/raw SQL scan."""
import argparse,gzip,hashlib,json
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
def ref(p):p=Path(p);return dict(path=str(p.resolve()),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def read(p):return json.loads(Path(p).read_text())
def build(output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists()
    plan_path=E/'plan-v2/plan.json';old=read(plan_path);rows={};checks=[]
    for key in('watershed_reaches-moderate','tpch-Q17-sf001'):
        path=E/'correctness-v1'/key/'index.json';index=read(path)
        assert index['passed']and index['source_after_passed']and index['status']=='complete'and index['plan']==ref(plan_path)
        assert len(index['rows'])==3 and{r['variant']for r in index['rows']}=={'off','conservative','four_removed'}
        for row in index['rows']:
            assert row['status']=='accepted'and row['passed'];summary=read(row['summary']['path']);assert ref(row['summary']['path'])==row['summary']
            assert all(s['exit_code']==0 for s in summary['local_services'])and not summary['forced_owned_server_abort']
            assert summary['runtime']==old['runtimes'][row['variant']]and summary['plan']==ref(plan_path)
            assert summary['prestate_passed']and summary['poststate_passed']and summary['persistence_passed']
            assert summary['stopped']['after']['pg_status']==3 and not summary['stopped']['after']['pidfile_exists']
            assert summary['restart_stop']['before']['pid']!=summary['restart_start']['after']['pid']
            directory=Path(row['summary']['path']).parent
            with gzip.open(directory/'requests.json.gz','rt')as f:requests=json.load(f)
            for request in requests:
                assert request['http_status']in(200,201)and request['end_ns']>=request['start_ns']and request['post_response_drain']['pending']==0
                assert request['post_response_drain']['flush'].get('batch_flush',{}).get('errors',0)==0
            metrics=read(row['metrics']['path']);assert ref(row['metrics']['path'])==row['metrics']and metrics['GIL']['passed']
            assert len([r for r in requests if r['phase']=='workflow'])==(3 if key.startswith('watershed')else 1)
            checks.append(dict(case=key,variant=row['variant'],summary=row['summary'],metrics=row['metrics'],actual_all_server_exit0=True,all_HTTP_response_and_drain_normal=True))
        rows[key]=dict(index=ref(path),kind='Correctness_ONLY_before_R1R2R3;actual_exit0/normal_drain_verified',samples=3,prior_plan=ref(plan_path))
    # All immutable app/runtime/dependency inputs must still match; only new controller/client/plan are mutable changes.
    permitted={str(OWN/name)for name in('runner.py','client_v2.py','plan.py')}
    for name,digest in old['files'].items():
        if name in permitted:continue
        assert ref(name)['sha256']==digest,'Non-controller frozen source changed: '+name
    result=dict(passed=True,correctness_carry=rows,checks=checks,prior_plan=ref(plan_path),timing_carry=False,
        allowed_changed_sources=sorted(permitted),inherited_templates=ref(E/'template-registry-v1.json'))
    output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,carry=ref(output),samples=len(checks))))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();build(a.output)
