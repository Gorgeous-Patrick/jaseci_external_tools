"""Offline byte integrity and all 27 process-summary arithmetic checks."""
import hashlib
import json
from math import isclose
from pathlib import Path
from statistics import fmean
import zipfile


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root/'package-manifest.json').read_text())
    for item in manifest['files']:
        path = root/item['path']
        assert path.resolve().is_relative_to(root)
        data = path.read_bytes()
        assert len(data) == item['bytes'], item['path']
        assert hashlib.sha256(data).hexdigest() == item['sha256'], item['path']
    export = json.loads((root/'input/accuracy-table-export.json').read_text())
    inventory = export['tables']['inventory_rows']
    assert len(inventory) == 47
    assert sum(r['n_accepted_cells'] for r in inventory) == 317
    assert sum(r['n_accepted_cells'] == 15 for r in inventory) == 21
    index = json.loads((root/'input/overhead-summary-index.json').read_text())
    assert len(index['rows']) == 27
    rows = {}
    for item in index['rows']:
        data = (root/item['path']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item['sha256']
        r = json.loads(data)
        assert r['passed'] and r['control']['passed']
        c = r['cell']; rows[c['case_id'], c['repeat'], c['arm']] = r
    assert len(rows) == 27
    result = json.loads((root/'overhead-summary.json').read_text())
    assert result['cells'] == 27 and result['foreground_all_contrasts_equal']
    for app in result['apps']:
        for display, mode in [('Off', 'off'), ('Stub', 'stub'), ('Shadow', 'shadow')]:
            means = []
            for repeat in range(3):
                r = rows[app['app'], repeat, mode]
                for phase, count in [('cold', 1), ('training', 8), ('evaluation', 8)]:
                    v = [w['total_http_ms'] for w in r['workflows'] if w['phase'] == phase]
                    assert len(v) == count
                    assert v == app['phase_workflow_vectors_ms'][display][phase][repeat]
                means.append(fmean(v))
            assert means == app['arms'][display]['process_means_ms']
            assert isclose(fmean(means), app['arms'][display]['mean_ms'], abs_tol=1e-10)
        for left, right, key in [('Stub', 'Off', 'stub_minus_off'), ('Shadow', 'Stub', 'shadow_minus_stub')]:
            a, b = app['arms'][left], app['arms'][right]
            diffs = [x-y for x, y in zip(a['process_means_ms'], b['process_means_ms'])]
            assert diffs == app['paired_'+key+'_ms']
            assert isclose(fmean(diffs), app[key+'_ms'], abs_tol=1e-10)
        for repeat in range(3):
            selected = [rows[app['app'], repeat, mode] for mode in ('off', 'stub', 'shadow')]
            signatures = lambda r: [(x['SQL_observed_sent'], x['actual_Ready_cycles']) for x in r['business_request_metrics']]
            assert all(r['FG_fingerprints'] == selected[0]['FG_fingerprints'] for r in selected)
            assert all(signatures(r) == signatures(selected[0]) for r in selected)
    with zipfile.ZipFile(root/'all-derived-tables.zip') as archive:
        assert archive.testzip() is None
    print(f"PASS: {len(manifest['files'])} files; 317 formal cells; 27 diagnostic summaries; all means and paired contrasts")


if __name__ == '__main__':
    main()
