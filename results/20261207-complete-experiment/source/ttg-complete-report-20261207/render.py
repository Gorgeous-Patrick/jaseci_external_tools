"""Render the two requested figures from explicitly selected, verified exports.

No raw SQL or runtime imports. A manifest selects each case exactly once;
carried measurements require a separately verified carry receipt. This renderer
does not establish experiment equivalence. Missing measurements stay missing.
"""
import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

MODES = ('off', 'base', 'adaptive')
LABELS = ('Off', 'TTG Base', 'TTG Adaptive')
COLORS = ('#808b96', '#247ba0', '#d17827')


def checked(ref):
    data = Path(ref['path']).read_bytes()
    if hashlib.sha256(data).hexdigest() != ref['sha256']:
        raise ValueError('Source SHA mismatch: ' + ref['path'])
    return json.loads(data)


def file_ref(path):
    return {'path': str(path.resolve()),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def write_csv(path, rows, fields):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)


def performance(manifest):
    exports = {key: checked(ref) for key, ref in manifest['performance_exports'].items()}
    receipt = checked(manifest['acceptance_and_reuse_receipt'])
    if receipt.get('passed') is not True:
        raise ValueError('Acceptance/reuse receipt did not pass')
    rows, vectors = [], []
    identities = set()
    for case in manifest['cases']:
        if case['case_id'] in identities:
            raise ValueError('Duplicate selected case')
        identities.add(case['case_id'])
        source = exports[case['export']]
        selected = [r for r in source['processes'] if r['case'] == case['source_case']]
        values = {}
        for mode in MODES:
            processes = sorted((r for r in selected if r['mode'] == mode), key=lambda r: r['repeat'])
            if [r['repeat'] for r in processes] != manifest['expected_repeat_ids']:
                raise ValueError(f"Incomplete or duplicate repeats: {case['case_id']} / {mode}")
            means = []
            for process in processes:
                evaluation = process['evaluation_vector_ms']
                if len(evaluation) != manifest['evaluation_workflows_per_process']:
                    raise ValueError('Evaluation workflow count differs from frozen method')
                if not all(math.isfinite(x) and x > 0 for x in evaluation):
                    raise ValueError('Invalid HTTP measurement')
                mean = statistics.mean(evaluation)
                if not math.isclose(mean, process['evaluation_ms'], rel_tol=1e-12):
                    raise ValueError('Saved process mean inconsistent with vector')
                means.append(mean)
                for phase, samples in [('cold', process['cold_ms']),
                                       ('warmup', process['warmup_ms']),
                                       ('evaluation', evaluation)]:
                    for ordinal, value in enumerate(samples):
                        vectors.append(dict(case_id=case['case_id'], mode=mode,
                                            repeat=process['repeat'], phase=phase,
                                            workflow_ordinal=ordinal, http_ms=value,
                                            summary_sha256=process['summary']['sha256']))
            values[mode] = means
        off = statistics.mean(values['off'])
        for mode in MODES:
            means = values[mode]
            rows.append(dict(case_id=case['case_id'], label=case['label'],
                             category=case['category'], mode=mode,
                             mean_ms=statistics.mean(means), min_process_ms=min(means),
                             max_process_ms=max(means), n_processes=len(means),
                             ratio_to_off=statistics.mean(means) / off,
                             change_vs_off_pct=100 * (statistics.mean(means) / off - 1),
                             process_means_ms=json.dumps(means),
                             paired_ratios_to_off=json.dumps([a / b for a, b in zip(means, values['off'])])))
    return rows, vectors


def draw_http(rows, cases, output, plt):
    fig, ax = plt.subplots(figsize=(10.8, max(4, len(cases) * .38 + 1.4)))
    for index, case in enumerate(cases):
        selected = {r['mode']: r for r in rows if r['case_id'] == case['case_id']}
        off = selected['off']['mean_ms']
        for offset, mode in enumerate(MODES):
            row = selected[mode]
            y = index + (offset - 1) * .22
            ax.barh(y, row['ratio_to_off'], height=.2, color=COLORS[offset],
                    label=LABELS[offset] if index == 0 else None)
            # Dots show individual process means relative to the Off grand mean;
            # they are descriptive repeats, not confidence intervals.
            ax.scatter([v / off for v in json.loads(row['process_means_ms'])],
                       [y] * row['n_processes'], s=9, color='#202830', zorder=3)
        ax.text(1.015, index, f"Off {off:,.1f} ms", transform=ax.get_yaxis_transform(),
                va='center', fontsize=7)
    ax.set_yticks(range(len(cases)), [c['label'] + (' [candidate]' if c['category'] == 'candidate' else '') for c in cases])
    ax.invert_yaxis()
    ax.axvline(1, color='#343434', linewidth=.7, linestyle='--')
    ax.set_xlabel('HTTP E2E / Off (lower is better); dots: fresh process means')
    ax.set_title('Same complete workflow: Off / TTG Base / TTG Adaptive')
    ax.legend(loc='upper center', bbox_to_anchor=(.5, 1.09), ncol=3, frameon=False)
    ax.spines[['top', 'right']].set_visible(False)
    fig.subplots_adjust(left=.28, right=.85, bottom=.13, top=.88)
    for ext in ('pdf', 'svg', 'png'):
        fig.savefig(output / ('http-e2e.' + ext), dpi=180)
    plt.close(fig)


def draw_counts(manifest, cases, output, plt):
    if not manifest.get('count_export'):
        return {'status': 'not_measured', 'reason': 'No validated count export supplied'}
    data = checked(manifest['count_export'])
    rows = data['rows']
    selected = []
    for case in cases:
        matches = [r for r in rows if r['case_id'] == case['case_id'] and r['complete']]
        if len(matches) != 1:
            raise ValueError('Counts need one explicitly selected complete diagnostic workflow per case')
        row = matches[0]
        selected.append(row)
    fields = ['native_accesses', 'intra_groups', 'inter_groups']
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(figsize=(10.8, max(4, len(cases) * .4 + 1.4)))
    for i, row in enumerate(selected):
        for j, field in enumerate(fields):
            value = row[field]
            remaining = 0 if j == 0 else row[['', 'intra_native_remaining', 'inter_native_remaining'][j]]
            y = i + (j - 1) * .22
            if value is None or remaining is None:
                ax.text(1, y, 'unknown', va='center', fontsize=6)
            elif value + remaining == 0:
                ax.text(1, y, '0', va='center', fontsize=7, color=COLORS[j])
            else:
                ax.barh(y, value, height=.2, color=COLORS[j],
                        label=['Native Access', 'Strict intra groups', 'Inter SQLBlock groups'][j] if i == 0 else None)
                if remaining:
                    ax.barh(y, remaining, left=value, height=.2, facecolor='white',
                            edgecolor=COLORS[j], hatch='///', linewidth=.5)
                label = f'{value}+{remaining}' if remaining else str(value)
                ax.text((value + remaining) * 1.05, y, label, va='center', fontsize=6)
    ax.set_xscale('log')
    ax.set_yticks(range(len(cases)), [c['label'] for c in cases])
    ax.invert_yaxis()
    ax.set_xlabel('Count per complete workflow (log scale); Access is not SQL or RTT')
    ax.set_title('Native reads and groups + uncovered reads; evidence methods in accompanying data')
    handles = [Patch(color=COLORS[j], label=label) for j, label in enumerate(
        ['Native Access', 'Strict intra groups', 'Inter SQLBlock groups'])]
    handles.append(Patch(facecolor='white', edgecolor='#555555', hatch='///', label='Uncovered reads'))
    ax.legend(handles=handles, loc='upper center', bbox_to_anchor=(.5, 1.09), ncol=4, frameon=False)
    ax.spines[['top', 'right']].set_visible(False)
    fig.subplots_adjust(left=.28, right=.97, bottom=.13, top=.88)
    for ext in ('pdf', 'svg', 'png'):
        fig.savefig(output / ('access-groups.' + ext), dpi=180)
    plt.close(fig)
    (output / 'count-rows.json').write_text(json.dumps(selected, indent=2) + '\n')
    return {'status': 'rendered', 'rows': len(selected), 'source': manifest['count_export']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    rows, vectors = performance(manifest)
    args.output.mkdir(parents=True, exist_ok=False)
    write_csv(args.output / 'performance.csv', rows, list(rows[0]))
    write_csv(args.output / 'all-workflows.csv', vectors, list(vectors[0]))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 8, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})
    draw_http(rows, manifest['cases'], args.output, plt)
    count_status = draw_counts(manifest, manifest['cases'], args.output, plt)
    outputs = [file_ref(p) for p in sorted(args.output.iterdir()) if p.is_file()]
    (args.output / 'manifest.json').write_text(json.dumps(dict(
        source=file_ref(Path(__file__)), selection=file_ref(args.manifest),
        count_status=count_status, files=outputs,
        interpretation='Arithmetic mean of evaluation workflow sums within each process; equal mean of processes. Repeats descriptive, no significance or overhead attribution.'
    ), indent=2) + '\n')


if __name__ == '__main__':
    main()
