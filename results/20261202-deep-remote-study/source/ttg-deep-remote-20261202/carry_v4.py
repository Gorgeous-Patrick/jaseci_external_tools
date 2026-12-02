"""Carry only whole completed correctness groups after exact indexed replay; Q5 excluded."""
import argparse,gzip,hashlib,json
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def run(output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists()
    prior_path=E/'plan-v3/plan.json';prior=read(prior_path);sweep_path=E/'sweep-v3/index.json';sweep=read(sweep_path)
    assert not any(s['stage']=='primary'for s in sweep['stages']),'No primary has started'
    assert read(E/'controlled-stop-v1/source-after.json')['passed']
    assert read(E/'controlled-stop-v1/parent-disposal-v1.json')['passed']
    replay_paths=[E/'accounting-replay-v2/summary.json',E/'accounting-replay-carry-v3/summary.json'];replayed={}
    for p in replay_paths:
        r=read(p);assert r['passed']
        for row in r['rows']:
            if row['carry_eligible']:replayed[row['case'],row['variant']]=row
    indexes={key:value['index']for key,value in prior['correctness_carry'].items()}
    for stage in sweep['stages']:
        if stage['stage']=='correctness'and stage.get('exit_code')==0:indexes[stage['case']]=stage['index']
    assert 'tpch-Q5-sf001'not in indexes
    result={};checks=[]
    for key,index_ref in indexes.items():
        index=read(checked(index_ref));assert index['status']=='complete'and index['passed']and index['source_after_passed']and len(index['rows'])==3
        assert {r['variant']for r in index['rows']}=={'off','conservative','four_removed'}
        for row in index['rows']:
            assert row['passed']and row['status']=='accepted';s=read(checked(row['summary']));assert s['case']['key']==key
            assert s['runtime']==prior['runtimes'][row['variant']]and all(p['exit_code']==0 for p in s['local_services'])
            assert s['prestate_passed']and s['poststate_passed']and s['persistence_passed']and s['stopped']['after']['pg_status']==3 and not s['stopped']['after']['pidfile_exists']
            assert s['restart_stop']['before']['pid']!=s['restart_start']['after']['pid']
            rp=replayed[key,row['variant']];assert rp['passed']and rp['expected_metrics']==row['metrics']and rp['comparison']=='FULLdict equality'
            checked(row['metrics']);checked(rp['indexed_metrics'])
            with gzip.open(Path(row['summary']['path']).parent/'requests.json.gz','rt')as f:requests=json.load(f)
            assert all(r['http_status']in(200,201)and r['post_response_drain']['pending']==0 for r in requests)
            checks.append(dict(case=key,variant=row['variant'],summary=row['summary'],metrics=row['metrics'],replay=rp['indexed_metrics']))
        result[key]=dict(index=index_ref,kind='Whole completed correctness ONLY; indexed parser equality; no timing carry',samples=3,prior_plan=index['plan'])
    assert len(result)==25 and len(checks)==75
    for name,digest in prior['files'].items():assert ref(name)['sha256']==digest,'Frozen original changed: '+name
    value=dict(passed=True,timing_carry=False,correctness_carry=result,checks=checks,prior_plan=ref(prior_path),prior_sweep=ref(sweep_path),
        accounting_replays=[ref(p)for p in replay_paths],inherited_templates=ref(E/'template-registry-v3.json'),
        accounting_aborted_Q5=ref(E/'controlled-stop-v1/Q5-final-disposition-v2.json'),partial_Q5=ref(E/'correctness-v3/tpch-Q5-sf001/index.json'),
        controlled_source_proof=ref(E/'controlled-stop-v1/source-after.json'),parent_disposal=ref(E/'controlled-stop-v1/parent-disposal-v1.json'),fresh_remaining_correctness=51)
    output.write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(dict(passed=True,carry=ref(output),whole_groups=len(result),rows=len(checks),fresh_Q5=True)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.output)
