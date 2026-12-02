"""Deep60-only carry across exactly two declared TPCH VARCHAR source changes."""
import argparse,gzip,hashlib,json
from pathlib import Path
OWN=Path(__file__).resolve().parent;ROOT=OWN.parents[1];E=ROOT/'project-notes/measurements/ttg-deep-remote-20261202'
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):assert ref(r['path'])==r;return Path(r['path'])
def run(output):
    output=Path(output).resolve();assert output.is_relative_to(E)and not output.exists();prior_path=E/'plan-v4/plan.json';prior=read(prior_path)
    pre_edit=E/'pause-for-varchar-v1/source-after.json';assert read(pre_edit)['passed']
    checkpoint=ROOT/'project-notes/measurements/ttg-deep-tpch-20261202/source-checkpoint-v3/manifest.json';new=read(checkpoint)
    assert ref(checkpoint)['sha256']=='57de1a3d549ff2f8fb92b1c0febb590d4c0975ea31242f04ee9d625c5af2b82a'
    allowed={str(ROOT/'jaseci_external_tools/deep_visit_tpch'/n)for n in('app/fixture_loader.py','state_oracle.py')};changes=[]
    for name,digest in prior['files'].items():
        actual=ref(name)['sha256']
        if name in allowed:
            relative=str(Path(name).relative_to(new['root']));assert actual==new['files'][relative]and actual!=digest
            changes.append(dict(path=name,before=digest,after=actual))
        else:assert actual==digest,'Unexpected old closure change: '+name
    assert len(changes)==2
    carry={};checks=[]
    for key,binding in prior['correctness_carry'].items():
        case=next(c for c in prior['cases']if c['key']==key)
        if case['family']!='deep':continue
        index=read(checked(binding['index']));assert index['passed']and index['status']=='complete'and index['source_after_passed']and len(index['rows'])==3
        for row in index['rows']:
            assert row['status']=='accepted'and row['passed'];s=read(checked(row['summary']));assert s['case']['family']=='deep'and s['case']['key']==key
            assert s['runtime']==prior['runtimes'][row['variant']]and all(p['exit_code']==0 for p in s['local_services'])
            assert s['prestate_passed']and s['poststate_passed']and s['persistence_passed']and s['stopped']['after']['pg_status']==3 and not s['stopped']['after']['pidfile_exists']
            with gzip.open(Path(row['summary']['path']).parent/'requests.json.gz','rt')as f:requests=json.load(f)
            assert all(r['http_status']in(200,201)and r['post_response_drain']['pending']==0 for r in requests)
            checked(row['metrics']);checks.append(dict(case=key,variant=row['variant'],summary=row['summary'],metrics=row['metrics']))
        carry[key]=dict(binding,kind='UNCHANGED DEEP correctness ONLY; no TPCH or timing carry')
    assert len(carry)==20 and len(checks)==60
    registry=read(E/'template-registry-v4.json');deep={k:v for k,v in registry.items()if k in carry}
    assert len(deep)==20 and 'tpch-sf001'not in deep
    registry_path=E/'deep-template-carry-v5.json';assert not registry_path.exists();registry_path.write_text(json.dumps(deep,indent=2)+'\n')
    value=dict(passed=True,timing_carry=False,correctness_carry=carry,checks=checks,prior_plan=ref(prior_path),pre_edit_source_proof=ref(pre_edit),
        permitted_TPCH_changes=changes,new_TPCH_checkpoint=ref(checkpoint),all_other_old_closure_files_exact=True,
        inherited_templates=ref(registry_path),prior_TPCH_template_EXCLUDED_PRESERVED=dict(database=registry['tpch-sf001']['database'],receipt=registry['tpch-sf001']['receipt'],private_context_CONTENTS_NOT_hashed=True),
        all_prior_TPCH_acceptance_excluded=True,fresh_TPCH_correctness=66,deep_carry=60,new_TPCH_template_required=True,
        accounting_replay=ref(E/'gil-accounting-replay-v3/summary.json'),old_projection_receipt=ref(E/'correctness75-carry-v4.json'))
    output.write_text(json.dumps(value,indent=2)+'\n');print(json.dumps(dict(passed=True,carry=ref(output),deep_rows=60,fresh_TPCH=66,old_TPCH_template_excluded=True)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.output)
