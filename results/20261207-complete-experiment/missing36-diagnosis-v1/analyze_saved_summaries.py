"""Derive per-operation performance counters from the 36 bound cell summaries.

Reads only the exact summary.json files referenced by missing36-analysis-v1;
does not dereference metrics.json, block-evidence.json, raw SQL, or event logs.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT = HERE.parent / 'missing36-analysis-v1' / 'summary.json'
INPUT_SHA256 = 'cc16f8836629db89cbb2fe59d0eb5f8b58bde103183e77a325a7b5d6327df7c2'
OUTPUT_JSON = HERE / 'per-operation-counters-v1.json'
OUTPUT_CSV = HERE / 'per-operation-counters-v1.csv'


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    assert sha(INPUT) == INPUT_SHA256
    index = json.loads(INPUT.read_text())
    refs = [row['summary'] for row in index['processes']]
    assert len(refs) == 36
    total_bytes = sum(Path(ref['path']).stat().st_size for ref in refs)
    assert total_bytes <= 128 * 1024 * 1024

    cells = []
    for ref in refs:
        path = Path(ref['path'])
        assert sha(path) == ref['sha256'], str(path)
        cell = json.loads(path.read_text())
        assert cell['passed'] and cell['native_and_physical_oracles_passed']
        assert cell['cell']['case_id'] in {
            'keycloak-attribute-inheritance/larger',
            'conditional-business/keycloak_composite_roles/larger',
            'conditional-business/ofbiz_manufacturing_bom/larger',
            'conditional-business/odoo_phantom_bom/larger',
        }
        cells.append(cell)

    def by_request(rows):
        return {str(row['request_id']): row for row in rows}

    process_rows = []
    for cell in cells:
        case = cell['cell']['case_id']
        mode = cell['cell']['mode']
        repeat = cell['cell']['repeat']
        requests = {}
        for workflow in cell['workflows']:
            for receipt in workflow['business_requests']:
                requests[str(receipt['request_id'])] = dict(
                    phase=workflow['phase'], operation=receipt['operation_id'],
                    http_ms=receipt['http_ms'])
        scope_rows = by_request(cell['mechanism']['scopes'])
        role_rows = {(str(row['request_id']), row['role']): row['counts']
                     for row in cell['request_role_counts']}
        operations = sorted({row['operation'] for row in requests.values()})
        for operation in operations:
            selected = [rid for rid, row in requests.items()
                        if row['operation'] == operation and row['phase'] == 'evaluation']
            assert len(selected) == 3, (case, mode, repeat, operation, selected)
            counts = {
                'fg_path_sent': 0, 'fg_payload_sent': 0,
                'fg_sent': 0, 'fg_ready': 0,
                'bg_jobs_enqueued': 0, 'bg_jobs_completed': 0,
                'bg_duplicate_skips': 0, 'bg_stale': 0,
                'bg_sent': 0, 'bg_ready': 0,
                'bg_purpose_other_data_sent': 0,
                'bg_purpose_payload_sent': 0,
                'published_paths': 0, 'published_payloads': 0,
                'snapshot_exports': 0, 'native_declines': 0,
            }
            http = []
            for rid in selected:
                http.append(requests[rid]['http_ms'])
                fg = role_rows.get((rid, 'foreground'), {})
                bg = role_rows.get((rid, 'background_prefetch'), {})
                counts['fg_path_sent'] += fg.get('purpose:ordinary_path', 0)
                counts['fg_payload_sent'] += fg.get('purpose:payload', 0)
                counts['fg_sent'] += fg.get('SENT', 0)
                counts['fg_ready'] += fg.get('Ready', 0)
                counts['bg_sent'] += bg.get('SENT', 0)
                counts['bg_ready'] += bg.get('Ready', 0)
                counts['bg_purpose_other_data_sent'] += bg.get('purpose:other_data', 0)
                counts['bg_purpose_payload_sent'] += bg.get('purpose:payload', 0)
                scope = scope_rows.get(rid, {}).get('counts', {})
                for out, source in (
                    ('bg_jobs_enqueued', 'enqueued'),
                    ('bg_jobs_completed', 'completed'),
                    ('bg_duplicate_skips', 'duplicate_skips'),
                    ('bg_stale', 'stale'),
                    ('published_paths', 'published_paths'),
                    ('published_payloads', 'published_payloads'),
                    ('snapshot_exports', 'snapshot_exports'),
                    ('native_declines', 'native_declines'),
                ):
                    counts[out] += scope.get(source, 0)
            process_rows.append(dict(case=case, operation=operation, mode=mode,
                repeat=repeat, request_count=len(selected),
                evaluation_http_ms=round(sum(http) / len(http), 6),
                evaluation_http_vector_ms=[round(x, 6) for x in http],
                counts=counts, summary_path=cell['cell']['cell_id'],
                summary_sha256=next(r['sha256'] for r in refs
                                    if r['path'].endswith('/' + cell['cell']['cell_id'] + '/summary.json'))))

    aggregate = {}
    for row in process_rows:
        key = (row['case'], row['operation'], row['mode'])
        aggregate.setdefault(key, []).append(row)
    output_rows = []
    count_names = list(process_rows[0]['counts'])
    for key, values in sorted(aggregate.items()):
        values.sort(key=lambda row: row['repeat'])
        assert [row['repeat'] for row in values] == [0, 1, 2]
        means = [row['evaluation_http_ms'] for row in values]
        counter_vectors = {name: [row['counts'][name] for row in values]
                           for name in count_names}
        output_rows.append(dict(case=key[0], operation=key[1], mode=key[2],
            process_evaluation_http_ms=means,
            mean_of_three_process_means_ms=round(sum(means) / 3, 6),
            process_counter_vectors=counter_vectors,
            mean_process_counters={name: round(sum(vector) / 3, 3)
                                   for name, vector in counter_vectors.items()},
            process_summary_bindings=[dict(repeat=row['repeat'], cell_id=row['summary_path'],
                summary_sha256=row['summary_sha256']) for row in values]))

    result = dict(passed=True, input=dict(path=str(INPUT), sha256=INPUT_SHA256,
        exact_cell_summaries=36, summary_bytes=total_bytes,
        raw_sql_read=False, event_logs_read=False, metrics_json_dereferenced=False,
        block_evidence_dereferenced=False),
        estimand='For each operation: mean of its three evaluation request HTTP times within each process, then arithmetic mean across three process repeats. Counter vectors are per-process totals over those same three evaluation requests.',
        rows=output_rows)
    with OUTPUT_JSON.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    fields = ['case', 'operation', 'mode', 'process_evaluation_http_ms',
              'mean_of_three_process_means_ms'] + count_names
    with OUTPUT_CSV.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in output_rows:
            writer.writerow(dict(case=row['case'], operation=row['operation'], mode=row['mode'],
                process_evaluation_http_ms=json.dumps(row['process_evaluation_http_ms']),
                mean_of_three_process_means_ms=row['mean_of_three_process_means_ms'],
                **{name: json.dumps(row['process_counter_vectors'][name]) for name in count_names}))
    print(json.dumps(dict(passed=True, cells=36, operation_mode_rows=len(output_rows),
        exact_summary_bytes=total_bytes, json=str(OUTPUT_JSON), csv=str(OUTPUT_CSV))))


if __name__ == '__main__':
    main()
