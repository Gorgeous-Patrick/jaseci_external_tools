"""Plot three-process client protocol timings from the large-database delivery."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ARMS = {
    'sequelize_original': ('Sequelize', '#8a929a'),
    'reformulator': ('Reformulator', '#845f95'),
    'jac-off': ('Off', '#48677e'),
    'jac-base-wait': ('Base', '#c26b36'),
    'jac-adaptive-wait': ('Adaptive', '#518879'),
    'jac-adaptive-one-wait': ('Assume One Execution per Call', '#8872a8'),
}
APPS = {
    'daytrader': 'DT', 'jdrive': 'JD', 'erpnext_cost_rollup': 'ERP',
    'openmrs_concept_set': 'MRS', 'keycloak_attribute_inheritance': 'KC',
    'openfga_check': 'FGA', 'atlas_lineage': 'ATL',
    'jdrive_rw': 'JD-RW', 'openfga_rw': 'FGA-RW',
    'typo3_menu': 'T3', 'contao_navigation': 'CT',
}
METRIC = 'all_protocol_union_ms'


def plot(table, output):
    with table.open(newline='') as source:
        rows = [r for r in csv.DictReader(source) if r['phase'] == 'evaluation' and r['metric'] == METRIC]
    cells = {(r['app'], r['arm']): r for r in rows}
    expected = {(app, arm) for app in APPS for arm in ARMS}
    if set(cells) != expected or len(cells) != len(rows):
        raise ValueError('Missing, extra or duplicated evaluation cell')
    plt.rcParams.update({'font.size': 9, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})
    fig, ax = plt.subplots(figsize=(10, 2.6), layout='constrained')
    spacing = .85 / len(ARMS)
    for j, (arm, (label, color)) in enumerate(ARMS.items()):
        for i, app in enumerate(APPS):
            row = cells[app, arm]
            points = json.loads(row['process_points'])
            available = sum(x is not None for x in points)
            if len(points) != 3 or available != int(row['available_processes']):
                raise ValueError(f'Invalid process coverage for {app}, {arm}, {METRIC}')
            x = i + (j - (len(ARMS)-1)/2) * spacing
            if available < 3:
                if row['mean']:
                    raise ValueError('Incomplete metric has an aggregate')
                ax.text(x, .015, 'N/A', transform=ax.get_xaxis_transform(), rotation=90,
                        ha='center', va='bottom', fontsize=7)
                continue
            avg, low, high = (float(row[k]) for k in ('mean', 'min', 'max'))
            if not all(math.isclose(a, b, abs_tol=1e-8) for a, b in
                       zip((avg, low, high), (mean(points), min(points), max(points)))):
                raise ValueError(f'Process range mismatch for {app}, {arm}, {METRIC}')
            ax.bar(x, avg, spacing*.92, color=color, label=label if i == 0 else None,
                   yerr=[[avg-low], [high-avg]], error_kw={'elinewidth': .7, 'capsize': 1.5})
    ax.set_xticks(range(len(APPS)), APPS.values())
    ax.set_ylabel('Client protocol time (ms / workflow)')
    ax.grid(axis='y', linewidth=.5, color='#d6dce0')
    ax.set_axisbelow(True)
    ax.spines[['top','right']].set_visible(False)
    ax.legend(loc='lower center', bbox_to_anchor=(.5,1.12), ncol=6, frameon=False)
    output.mkdir(parents=True, exist_ok=True)
    for ext in ('pdf', 'svg', 'png'):
        fig.savefig(output / f'client-protocol-time.{ext}', dpi=180)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'figures')
    args = parser.parse_args()
    plot(ROOT/'evidence/current-database-time.csv', args.output)
