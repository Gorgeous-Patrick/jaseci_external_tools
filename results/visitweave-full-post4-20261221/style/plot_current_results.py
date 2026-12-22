"""Update data using the paper's existing plot functions and visual styles."""
import argparse,csv,hashlib,importlib.util,json,math,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'evidence/2026-12-09-complete-benchmark'
MAIN=DATA/'ttg-complete-benchmark-20261209'
DIAG=DATA/'ttg-keycloak-base-diagnosis-20261209'
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def plot_current_e2e(e2e, labels, output):
    modes = [*e2e.MODES, ("adaptive-one", "Always Predict 1", "#8872a8")]
    rows = json.loads((ROOT / "evidence/current-e2e-performance.json").read_text())
    by_case_mode = {(row["case_id"], row["mode"]): row for row in rows}
    expected = {(case, mode) for case in labels for mode, _, _ in modes}
    if len(by_case_mode) != len(rows) or set(by_case_mode) != expected:
        raise ValueError("Expected one measured E2E result per workload and mode")

    records = []
    for case, label in labels.items():
        for mode, name, _ in modes:
            row = by_case_mode[case, mode]
            if (row["stage"], row["phase"], row["n_processes"]) != ("main", "evaluation", 3):
                raise ValueError(f"Unexpected measurement cohort for {case}, {mode}")
            records.append(dict(case_id=case, application=label, mode=name,
                                mean_ms=row["mean_ms"],
                                min_process_mean_ms=row["min_process_ms"],
                                max_process_mean_ms=row["max_process_ms"]))
    for ext in ("pdf", "png", "svg"):
        e2e.plot(records, output / f"e2e-workflows.{ext}", modes=modes)


def plot_count_error(output):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FormatStrFormatter

    names = {'openmrs_concept_set': 'OpenMRS', 'keycloak_attribute_inheritance': 'Keycloak',
             'openfga_check': 'OpenFGA', 'typo3_menu': 'TYPO3', 'contao_navigation': 'Contao'}
    with (ROOT / 'evidence/current-count-prediction-summary.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(names) or {r['app'] for r in rows} != set(names):
        raise ValueError('Expected one prediction summary per workload')
    series = [('count_mse', 'Adaptive', '#275a82'),
              ('constant1_mse', 'Assume One Execution per Call', '#9ba7af')]
    values = [float(r[key]) for r in rows for key, _, _ in series]
    if not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError('A logarithmic MSE axis requires positive, finite scores')
    low = 10 ** math.floor(math.log10(min(values)))
    high = 10 ** math.ceil(math.log10(max(values)))
    with plt.rc_context({'font.size': 7, 'pdf.fonttype': 42, 'svg.fonttype': 'none'}):
        fig, ax = plt.subplots(figsize=(3.35, 1.65), layout='constrained')
        for offset, (key, label, color) in zip((-.18, .18), series):
            ax.bar([i + offset for i in range(len(rows))], [float(r[key]) - low for r in rows],
                   width=.34, bottom=low, color=color, label=label)
        ax.set_yscale('log')
        ax.set_ylim(low, high)
        ax.yaxis.set_major_formatter(FormatStrFormatter('%g'))
        ax.set_ylabel('Count MSE (log scale)')
        ax.set_xticks(range(len(rows)), [names[r['app']] for r in rows])
        ax.tick_params(axis='x', length=0)
        ax.set_axisbelow(True)
        ax.grid(axis='y', linewidth=.5, color='#d9dfe2')
        ax.spines[['top', 'right']].set_visible(False)
        ax.legend(loc='lower left', bbox_to_anchor=(0, 1), ncol=2, frameon=False,
                  fontsize=7, columnspacing=1, borderaxespad=0)
        for ext in ('pdf', 'svg', 'png'):
            fig.savefig(output / f'recursive-call-prediction.{ext}', dpi=200)
        plt.close(fig)


def main(output, e2e_only=False):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 e2e=load('paper_original_e2e',ROOT/'scripts/plot_e2e.py')
 output.mkdir(parents=True,exist_ok=True)
 labels={}
 rows=json.loads((ROOT/'evidence/current-e2e-performance.json').read_text())
 for row in rows:
  labels.setdefault(row['case_id'], row['label'])
 labels.update({r['case_id']: 'OpenMRS' for r in rows if r['app']=='openmrs_concept_set'})
 plot_current_e2e(e2e, labels, output)
 if e2e_only:
  print(json.dumps(dict(passed=True,cases=len(labels),scope='E2E only; existing paper style',output=str(output))))
  return
 grouping=load('paper_read_grouping',ROOT/'scripts/plot_read_grouping.py')
 grouping.plot(ROOT/'evidence',output)
 grouping.plot(ROOT/'evidence',output,demand=True)
 grouping.plot(ROOT/'evidence',output,starts=True)
 plot_count_error(output)
 print(json.dumps(dict(passed=True,cases=len(labels),style='original paper plot functions; data/metric labels only',output=str(output))))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,default=ROOT/'figures');p.add_argument('--e2e-only',action='store_true');args=p.parse_args();main(args.output_dir,args.e2e_only)
