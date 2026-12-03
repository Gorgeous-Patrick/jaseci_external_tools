"""Thin frozen-table adapter; no model, raw-ledger, SQL or plotting imports.

Run only after the producer's stopped/quiet handoff. Inputs are already derived
tables, not events. Renaming fields does not change estimands or weights.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


TABLES = ('inventory_rows', 'cohort_rows', 'calibration_rows', 'reliability_bins',
          'error_rows', 'itt_rows', 'score_strata_rows', 'learning_rows',
          'whole_policy_rows', 'evidence_rows', 'probability_reference_rows')
ALIASES = {'n_clusters': 'n_processes', 'expected_saving_ms': 'gross_saving_ms',
           'expected_benefit_ms': 'net_benefit_ms'}
STAGES = {'pilot', 'discovery', 'formal'}
TRACKS = {'observational', 'randomized', 'whole_policy'}
PHASES = {'cold', 'training', 'evaluation'}


def partial_takeaways(rows):
    """Descriptive21-case counts from frozen primary points; no data reweighting."""
    cases = {}
    for row in rows:
        if row.get('phase') == 'evaluation':
            key = (row['case_id'], row['policy'])
            if key in cases:
                raise ValueError('Duplicate primary case/policy row')
            cases[key] = row
    complete = []
    for case in sorted({k[0] for k in cases}):
        values = [cases.get((case, policy)) for policy in ('off', 'always', 'probability')]
        if all(r and r.get('n_processes') == 3 and r.get('comparison_eligible') is True
               and type(r.get('estimate')) in (int, float) for r in values):
            complete.append((case, values))
    if not complete:
        return []
    if len(complete) != 21:
        raise ValueError('Complete-case headline cohort must retain all21 configurations')
    refs = [dict(row_id=r['row_id'], source_refs=r['source_refs'])
            for _, values in complete for r in values]
    result = []
    for reference, pos in [('Off', 0), ('Always', 1)]:
        wins = sum(v[2]['estimate'] < v[pos]['estimate'] for _, v in complete)
        losses = sum(v[2]['estimate'] > v[pos]['estimate'] for _, v in complete)
        ties = len(complete) - wins - losses
        result.append(dict(text=f'21个完整配置、每策略C3：Probability相对{reference}更快{wins}项、更慢{losses}项、相同{ties}项。配置数仅为描述，不是显著性检验。',
            source_refs=refs, counts=dict(reference=reference, cases=21, faster=wins, slower=losses, equal=ties),
            basis='One equally counted complete configuration; compares unrounded declared mean3-process primary HTTP points.'))
    ratios = [(v[2]['estimate'] / v[0]['estimate'], case, v)
              for case, v in complete if v[0]['estimate'] > 0]
    if len(ratios) != 21:
        raise ValueError('Positive Off point required for headline ratio extrema')
    low, high = min(ratios, key=lambda x:(x[0], x[1])), max(ratios, key=lambda x:(x[0], x[1]))
    result.append(dict(text='相对Off比值最低：'+low[1].removeprefix('deep/')+f'（{100*(low[0]-1):+.2f}%）；最高：'+high[1].removeprefix('deep/')+f'（{100*(high[0]-1):+.2f}%）。两端均展示，全部配置与不利结果保留。',
        source_refs=refs, minimum=dict(case_id=low[1], ratio=low[0]), maximum=dict(case_id=high[1], ratio=high[0]),
        basis='Minimum and maximum Probability/Off ratios over all21 complete configurations, no pooled/geometric mean.'))
    return result


def reference(path):
    path = Path(path).resolve()
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def write_new(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
    return reference(path)


def _finite_tree(value):
    if type(value) is float and not math.isfinite(value):
        raise ValueError('Nonfinite input; retain a null with its reason instead')
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() in {'password', 'authorization', 'dsn', 'jwt', 'secret', 'token'}:
                raise ValueError('Private runtime material is not report input')
            _finite_tree(item)
    elif isinstance(value, list):
        for item in value:
            _finite_tree(item)


def normalize(export, export_ref):
    if export.get('schema') != 'ttg-accuracy-report-table-export-v1':
        raise ValueError('Expected the explicit derived-table export schema')
    if not all(export.get(k) is True for k in ('accepted', 'frozen', 'quiet')):
        raise ValueError('Report input needs its accepted/frozen/quiet handoff')
    _finite_tree(export)
    study = export['study']
    if study.get('partial') is not True:
        raise ValueError('Explicit partial-study flag required')
    if (study.get('planned_cases'), study.get('planned_cells'), study.get('accepted_cells')) != (47, 705, 317):
        raise ValueError('Partial317 scope must match frozen accepted inventory')
    if study.get('study_stage') != 'formal':
        raise ValueError('This renderer makes a formal report; pilot/discovery remain context evidence')
    if not all(study.get(k) for k in ('recorded_date', 'topology', 'formal_scope')):
        raise ValueError('Explicit study date, topology and scope required')
    supplied = export.get('tables', {})
    if set(supplied) - set(TABLES):
        raise ValueError('Unknown table names; update the explicit contract first')
    tables, ids = {}, set()
    for name in TABLES:
        rows = supplied.get(name, [])
        if type(rows) is not list:
            raise TypeError('Tables must be lists of actual derived rows')
        tables[name] = []
        for i, original in enumerate(rows):
            row = dict(original)
            for source, target in ALIASES.items():
                if source in row:
                    if target in row and row[target] != row[source]:
                        raise ValueError('Conflicting field alias: ' + target)
                    row[target] = row[source]
            row_id = row.setdefault('row_id', name + ':' + str(i))
            if type(row_id) is not str or row_id in ids:
                raise ValueError('Explicit unique report row IDs required')
            ids.add(row_id)
            for key, allowed in (('study_stage', STAGES), ('track', TRACKS), ('phase', PHASES)):
                if (row.get(key) is not None and row[key] not in allowed
                    and not (key == 'phase' and row[key] == 'all_declared_phases'
                             and name == 'cohort_rows' and row.get('metric') == 'accepted_process_cells')):
                    raise ValueError('Unknown ' + key)
            if row.get('study_stage', 'formal') != 'formal':
                raise ValueError('Pilot/discovery numeric rows cannot be pooled into formal tables')
            row.setdefault('study_stage', 'formal')
            for key in ('n_design', 'n_reached', 'n_forecast', 'n_label', 'n_censored', 'n_processes'):
                if row.get(key) is not None and (type(row[key]) is not int or row[key] < 0):
                    raise ValueError('Actual nonnegative count required: ' + key)
            # Preserve explicit source rows and every null/status. This is not
            # a recomputation, evidence decoder or completion repair.
            row.setdefault('source_refs', [])
            row['source_refs'] = list(row['source_refs']) + [dict(export_ref, table=name, row_index=i)]
            tables[name].append(row)
    if not tables['inventory_rows']:
        raise ValueError('Retain the declared inventory including unsupported configurations')
    if len({r['case_id'] for r in tables['inventory_rows']}) != 47:
        raise ValueError('Retain all47 configuration statuses')
    appendix = export.get('pdf_appendix_tables', [])
    if not isinstance(appendix, list) or any(n not in TABLES for n in appendix):
        raise ValueError('PDF appendix tables must name declared tables')
    result = dict(schema='ttg-accuracy-report-inputs-v1', accepted=True, frozen=True, quiet=True,
        study=dict(study), tables=tables, section_notes=dict(export.get('section_notes', {})),
        findings=list(export.get('findings', [])), pdf_appendix_tables=appendix,
        evidence=list(export.get('evidence', [])), export_ref=export_ref,
        adapter_scope='Metadata aliases and row provenance only; no reweighting, pooling or prediction recomputation')
    result['findings'] = partial_takeaways(tables['whole_policy_rows']) + result['findings']
    result['adapter_scope'] += '; headline counts/extrema are explicit descriptive arithmetic on all21 complete-case primary points'
    return result


def prepare(export_path, output):
    export_path, output = Path(export_path).resolve(), Path(output).resolve()
    original = export_path.read_bytes()
    export_ref = {'path': str(export_path), 'sha256': hashlib.sha256(original).hexdigest()}
    data = normalize(json.loads(original), export_ref)
    output.mkdir(parents=True, exist_ok=False)
    refs = [write_new(output / 'report-inputs.json', data)]
    full = output / 'full-tables'
    full.mkdir()
    for name, rows in data['tables'].items():
        refs.append(write_new(full / (name + '.json'), rows))
        columns = sorted({k for row in rows for k in row})
        csv_path = full / (name + '.csv')
        with csv_path.open('x', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: json.dumps(v, ensure_ascii=False, allow_nan=False)
                    if isinstance(v, (dict, list)) else v for k, v in row.items()})
        refs.append(reference(csv_path))
    return write_new(output / 'adapter-manifest.json', dict(
        schema='ttg-accuracy-report-adapter-manifest-v1', source=reference(__file__),
        export=export_ref, outputs=refs, table_rows={k: len(v) for k, v in data['tables'].items()},
        scope='Full derived tables preserved, no raw/observer/runtime/SQL reads'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.export, args.output), ensure_ascii=False))
