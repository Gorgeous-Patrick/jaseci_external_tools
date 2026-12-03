"""Stopped-only arithmetic on the 27 saved summaries; no runtime/raw imports."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import fmean


def ref(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def load_bound(item):
    path = Path(item['path'])
    assert ref(path)['sha256'] == item['sha256']
    return json.loads(path.read_text())


def analyze(index_path, output):
    index_path, output = Path(index_path).resolve(), Path(output).resolve()
    assert not output.exists() and output.is_relative_to('/dev/shm')
    index = json.loads(index_path.read_text())
    assert index['passed'] and index['source_after_passed']
    assert not index['cleanup_errors'] and not index['guard_error']
    assert index['tunnel_exit'] == 0
    after = index['stopped']['after']
    assert after['pg_status'] == 3 and not after['pidfile_exists']
    assert all(p['exit_code'] == 0 for p in index['owned_processes'])
    assert len(index['rows']) == 27
    plan = load_bound(index['plan'])
    rows = [load_bound(r['summary']) for r in index['rows']]
    assert len({r['cell']['cell_id'] for r in rows}) == 27
    assert {r['cell']['cell_id'] for r in rows} == {c['cell_id'] for c in plan['cells']}
    by_key = {(r['cell']['case_id'], r['cell']['repeat'], r['cell']['arm']): r for r in rows}
    modes = [('Off', 'off'), ('Stub', 'stub'), ('Shadow', 'shadow')]

    def signatures(r):
        return [(x['SQL_observed_sent'], x['actual_Ready_cycles'])
                for x in r['business_request_metrics']]

    def equal(a, b):
        return a['FG_fingerprints'] == b['FG_fingerprints'] and signatures(a) == signatures(b)

    apps, coverage = [], []
    for case in plan['cases']:
        arms, phases = {}, {}
        for display, mode in modes:
            selected = [by_key[(case, repeat, mode)] for repeat in range(3)]
            phase_values = {phase: [] for phase in ('cold', 'training', 'evaluation')}
            controls = []
            for row in selected:
                assert row['passed'] and row['control']['passed']
                z = row['zero_BG_evidence']
                assert z['actual_Futures_zero'] and z['actual_wire_BG_zero']
                assert all(x in (None, 0) for x in z['native_enqueue_counters'])
                assert len(row['workflows']) == 17
                for phase, n in [('cold', 1), ('training', 8), ('evaluation', 8)]:
                    vector = [w['total_http_ms'] for w in row['workflows'] if w['phase'] == phase]
                    assert len(vector) == n
                    phase_values[phase].append(vector)
                controls.append(row['control'])
            phases[display] = phase_values
            points = [fmean(v) for v in phase_values['evaluation']]
            arms[display] = dict(process_means_ms=points, mean_ms=fmean(points),
                                 minimum_ms=min(points), maximum_ms=max(points))
            coverage.append(dict(app=case, arm=display, controls=controls,
                                 process_metadata=[r['optional_process_metadata'] for r in selected]))
        delta_integration = [s-o for s, o in zip(arms['Stub']['process_means_ms'], arms['Off']['process_means_ms'])]
        delta_model = [s-n for s, n in zip(arms['Shadow']['process_means_ms'], arms['Stub']['process_means_ms'])]
        fg = dict(stub_vs_off=[equal(by_key[(case, i, 'stub')], by_key[(case, i, 'off')]) for i in range(3)],
                  shadow_vs_stub=[equal(by_key[(case, i, 'shadow')], by_key[(case, i, 'stub')]) for i in range(3)])
        apps.append(dict(app=case, arms=arms,
                         stub_minus_off_ms=fmean(delta_integration),
                         shadow_minus_stub_ms=fmean(delta_model),
                         stub_minus_off_percent=100*(arms['Stub']['mean_ms']/arms['Off']['mean_ms']-1),
                         shadow_minus_stub_percent=100*(arms['Shadow']['mean_ms']/arms['Stub']['mean_ms']-1),
                         paired_stub_minus_off_ms=delta_integration,
                         paired_shadow_minus_stub_ms=delta_model,
                         FG_equality=fg, phase_workflow_vectors_ms=phases))
    output.mkdir()
    summary = dict(passed=True, stopped=True, index=ref(index_path), plan=index['plan'],
                   source=ref(__file__), input_summaries=[r['summary'] for r in index['rows']],
                   cells=27, apps=apps, coverage=coverage,
                   foreground_all_contrasts_equal=all(all(v) for a in apps for v in a['FG_equality'].values()),
                   zero_BG_all_cells=True,
                   estimand='Mean of 8 complete evaluation workflow HTTP sums per process, then equal mean of 3 fresh processes.',
                   limits=['Conditional fixed-skip contrast; not universal CPU cost or full-policy causal attribution.',
                           'No executed background worker/service histories or warm-admit branches.',
                           'Same fixed fixtures; 3 process repetitions are descriptive, no claimed confidence interval.',
                           'Signed paired differences retained, including negative values.'],
                   raw_or_ledger_reads=0)
    path = output/'summary.json'
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    print(json.dumps(dict(summary=ref(path), apps=[{k:v for k,v in a.items() if k != 'phase_workflow_vectors_ms'} for a in apps]), ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--index', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    analyze(a.index, a.output)
