"""Saved-evidence BOM diagnosis; no Jac, database, or timing run."""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import tarfile


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'project-notes/measurements/ttg-complete-experiment-20261207'
OUT = BASE / 'bom-diagnosis-v1'
APPS = ('ofbiz_manufacturing_bom', 'odoo_phantom_bom')


def ref(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    OUT.mkdir(exist_ok=False)
    counts = BASE / 'missing36-diagnosis-v1/per-operation-counters-v1.csv'
    ops = []
    for row in csv.DictReader(counts.open()):
        if not any(app in row['case'] for app in APPS):
            continue
        result = {key: row[key] for key in ('case', 'operation', 'mode')}
        result['http_process_means_ms'] = json.loads(row['process_evaluation_http_ms'])
        result['http_mean_ms'] = float(row['mean_of_three_process_means_ms'])
        # Source counters are sums over three evaluation requests per process.
        for key in ('fg_path_sent', 'fg_payload_sent', 'fg_sent', 'fg_ready',
                    'bg_jobs_enqueued', 'bg_jobs_completed', 'bg_sent', 'bg_ready',
                    'snapshot_exports', 'published_paths', 'published_payloads'):
            vector = json.loads(row[key])
            assert len(vector) == 3
            result[key + '_per_request'] = statistics.mean(vector) / 3
        ops.append(result)
    assert len(ops) == 18
    mapping = json.loads((BASE / 'count-delivery-v1/count-proof-restoration-map.json').read_text())
    index = json.loads((BASE / 'count-delivery-v1/evidence-index.json').read_text())
    archive = BASE / 'count-delivery-v1/count-proof-bundle.tar.gz'
    assert ref(archive)['sha256'] == mapping['archive']['sha256']
    catalogs = []
    with tarfile.open(archive) as tar:
        for row in index['rows']:
            if not any(app in row['case_id'] for app in APPS):
                continue
            original = row['refs']['catalog']
            item = next(x for x in mapping['refs'] if x['original_ref'] == original)
            raw = tar.extractfile(item['member']).read()
            assert hashlib.sha256(raw).hexdigest() == original['sha256']
            catalog = json.loads(raw)
            app = next(a for a in APPS if a in row['case_id'])
            source = ROOT / 'jaseci_external_tools/conditional_business_suite' / app / 'server.jac'
            assert ref(source)['sha256'] == catalog['source_sha256']
            business = next(w for w in catalog['walkers'] if w['walker_role'] == 'business_entry')
            catalogs.append({'case': row['case_id'], 'catalog_ref': original,
                             'current_source_ref': ref(source),
                             'business_catalog': business,
                             'native_accesses_per_workflow': row['native_accesses']})
    source_paths = [ROOT / 'jac-ttg/jac/jaclang/runtime' / x for x in
                    ('ttg_access_plan.py', 'ttg_access_dependencies.py', 'ttg_recursive_calls.py')]
    result = {'scope': 'saved evidence and source inspection; no new performance samples',
              'inputs': [ref(counts), ref(archive), *map(ref, source_paths)],
              'operations': ops, 'catalogs': catalogs,
              'limits': ['SENT counts are statements, not RTTs',
                         'Published rows are not native cache-hit proof',
                         'No nonoverlapping CPU/SQL timing or fixed-action causal comparison']}
    (OUT / 'evidence.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'passed': True, 'operation_rows': len(ops),
                      'catalogs': len(catalogs), 'output': ref(OUT / 'evidence.json')}))


if __name__ == '__main__':
    main()
