"""Post-stop dynamic count table; static catalogs retained separately."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from performance import read,ref

def run(index_path,output):
    index=json.loads(Path(index_path).read_text())
    assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors']
    assert index['final_status']['pg_status']==3 and not index['final_status']['pidfile_exists']
    assert index['tunnel_exit']==0 and len(index['rows'])==6
    rows=[];vectors={}
    for cell in index['rows']:
        summary=read(cell['summary']);assert summary['passed'] and summary['workflow']['complete']
        count=summary['visit_count_proof'];mode=cell['policy_mode'];case=cell['case_id']
        raw=read(summary['workflow']['raw_capture_ref']);assert raw['dropped']==0 and raw['bind_attempt_capture_passed']
        wid=summary['workflow']['workflow_id']
        events=[e for e in raw['events'] if e.get('workflow_id')==wid]
        by_op=Counter(e['operation_id'] for e in events if e['kind']=='native_access')
        jobs=Counter(e['operation_id'] for e in events if e['kind']=='visit_job_submitted')
        regions=Counter(e['operation_id'] for e in events if e['kind']=='visit_job_submitted' and e['job'].get('sql_region_instance_id'))
        expected=summary['workflow']['expected_operation_ids']
        assert set(by_op)==set(expected)
        if mode!='off' and (case.startswith('erpnext') or mode=='adaptive'):
            assert all(jobs[op]==1 for op in expected)
        if case.startswith('openfga') and mode=='adaptive':
            assert all(regions[op]==1 for op in expected)
        if mode=='off' or (case.startswith('openfga') and mode=='base'):assert not jobs
        vectors.setdefault(case,{})[mode]=summary['native_access_vector_sha256']
        rows.append(dict(case=case,mode=mode,operations=len(expected),
            native_accesses=count['native_accesses'],dynamic_sqlblocks=(count['dynamic_effective_sqlblocks'] if mode!='off' else None),
            dynamic_certified_groups=(count['dynamic_certified_group_count'] if mode!='off' else None),
            singleton_blocks=(len(count['singleton_dynamic_blocks']) if mode!='off' else None),unknown_accesses=len(count['unknown_access_ids']),
            submitted_sqlregions=count['actual_submitted_sqlregions'],submitted_jobs=count['actual_submitted_jobs'],
            native_accesses_by_operation=dict(by_op),submitted_jobs_by_operation=dict(jobs),
            submitted_regions_by_operation=dict(regions),summary=cell['summary']))
    assert all(set(v)=={'off','base','adaptive'} and len(set(v.values()))==1 for v in vectors.values()),vectors
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    (out/'counts.json').write_text(json.dumps(dict(passed=True,index=ref(index_path),rows=rows,
        all_three_native_access_sequences_equal=True,
        definition='Dynamic complete-workflow units: demand-linked bound whole-tree instances plus actual conditional singleton read executions. Off has no block registry, so its block partition stays null. SQLRegions are actual submitted distinct region instances, not templates or successful-hit counts. Count-only captures do not supply timing comparisons.'),indent=2)+'\n')
    fields=['case','mode','operations','native_accesses','dynamic_sqlblocks','dynamic_certified_groups','singleton_blocks','unknown_accesses','submitted_sqlregions','submitted_jobs']
    with (out/'counts.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    (out/'manifest.json').write_text(json.dumps(dict(source=ref(__file__),files=[ref(p)for p in out.iterdir()]),indent=2)+'\n')
    print((out/'counts.csv').read_text())
if __name__=='__main__':run(*sys.argv[1:])
