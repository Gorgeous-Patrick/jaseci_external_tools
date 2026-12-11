"""Stopped-only fixed-action contrasts; preserve unmatched SQL and all phases."""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys


def ref(p):
    p = Path(p)
    return dict(path=str(p.resolve()), sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def read(r):
    assert ref(r['path'])['sha256'] == r['sha256']
    return json.loads(Path(r['path']).read_text())


def run(index_path, output):
    index = json.loads(Path(index_path).read_text())
    assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors']
    assert index['guard_error'] is None and index['stopped']['after']['pg_status'] == 3
    assert not index['stopped']['after']['pidfile_exists']
    assert all(p['exit_code'] is not None for p in index['owned_processes'])
    plan = read(index['plan'])
    assert len(plan['cells']) == len(index['rows']) == 27
    processes, pairs, cases = [], [], []
    by_key = {}
    for item in index['rows']:
        s = read(item['summary']); c = s['cell']; control = read(s['fixed_skip_control'])
        assert s['passed'] and s['native_and_physical_oracles_passed'] and control['passed']
        ev = [w['total_http_ms'] for w in s['workflows'] if w['phase'] == 'evaluation']
        assert len(ev) == 3
        row = dict(case=c['case_id'], arm=c['mode'], repeat=c['repeat'], evaluation_ms=statistics.mean(ev),
                   evaluation_vector_ms=ev, workflows=s['workflows'], control=control, summary=item['summary'])
        processes.append(row)
        key = (c['case_id'], c['repeat'], c['mode']); assert key not in by_key
        by_key[key] = s
    for case in plan['cases']:
        for rep in range(3):
            for left, right in [('off', 'stub'), ('stub', 'shadow')]:
                a, b = by_key[case,rep,left], by_key[case,rep,right]
                mismatches = []
                assert len(a['workflows']) == len(b['workflows']) == 6
                for wa, wb in zip(a['workflows'], b['workflows']):
                    assert (wa['index'],wa['phase']) == (wb['index'],wb['phase'])
                    assert len(wa['business_requests']) == len(wb['business_requests'])
                    for ra, rb in zip(wa['business_requests'],wb['business_requests']):
                        assert ra['operation_id'] == rb['operation_id']
                        pa, pb = a['foreground_proof'][ra['request_id']], b['foreground_proof'][rb['request_id']]
                        if any(pa[k] != pb[k] for k in ('ordered_sql_text_sha256','SENT','Ready')):
                            mismatches.append(dict(workflow=wa['index'],phase=wa['phase'],operation=ra['operation_id'],left=pa,right=pb))
                ma, mb = [statistics.mean(w['total_http_ms'] for w in s['workflows'] if w['phase']=='evaluation') for s in (a,b)]
                pairs.append(dict(case=case, repeat=rep, contrast=right+'-'+left, delta_ms=mb-ma,
                                  delta_pct=100*(mb/ma-1), foreground_matched=not mismatches, mismatches=mismatches))
        means = {arm:statistics.mean(p['evaluation_ms'] for p in processes if p['case']==case and p['arm']==arm)
                 for arm in ('off','stub','shadow')}
        cases.append(dict(case=case, **{arm+'_ms':v for arm,v in means.items()},
                          stub_minus_off_ms=means['stub']-means['off'], shadow_minus_stub_ms=means['shadow']-means['stub'],
                          shadow_minus_stub_pct=100*(means['shadow']/means['stub']-1),
                          shadow_stub_all_foreground_matched=all(p['foreground_matched'] for p in pairs if p['case']==case and p['contrast']=='shadow-stub')))
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    (output/'summary.json').write_text(json.dumps(dict(index=ref(index_path),cases=cases,processes=processes,pairs=pairs,
        scope='Fixed-skip short-history conditional HTTP increment, not CPU time or normal full Adaptive overhead; SQL text/parameter names and protocol matched separately from full oracle; n=3 processes.'),indent=2))
    with (output/'overhead.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(cases[0]));writer.writeheader();writer.writerows(cases)
    (output/'manifest.json').write_text(json.dumps(dict(source=ref(__file__),files=[ref(p) for p in sorted(output.iterdir())]),indent=2))
    print(json.dumps(dict(passed=True,cases=cases)))


if __name__=='__main__':run(*sys.argv[1:])
