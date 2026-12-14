"""Actual executed learned-versus-one ablation using the unchanged E2E plot body.

Off remains a reference bar; no offline prediction score is a timing estimate.
"""
import argparse
import importlib.util
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument('--performance', type=Path, default=root/'evidence/current-e2e-performance.json')
    parser.add_argument('--output', type=Path, default=root/'figures')
    args = parser.parse_args()
    source = root/'scripts/plot_e2e.py'
    spec = importlib.util.spec_from_file_location('_accepted_e2e_ablation_style', source)
    style = importlib.util.module_from_spec(spec); spec.loader.exec_module(style)
    # Same original geometry, colors, axes, range bars and label placement.
    style.MODES = [('off', 'Off', style.MODES[0][2]),
                   ('adaptive', 'Adaptive learned + wait', style.MODES[1][2]),
                   ('adaptive-one', 'Adaptive constant one + wait', style.MODES[2][2])]
    modes = {mode: label for mode, label, _ in style.MODES}
    performance = json.loads(args.performance.read_text())
    apps = list(dict.fromkeys(row['app'] for row in performance))
    assert len(performance) == 4*len(apps)
    records = []
    for row in performance:
        if row['mode'] not in modes: continue
        assert row['n_processes'] == 3 and row['phase'] == 'evaluation' and row['stage'] == 'main'
        records.append(dict(case_id=row['case_id'], application=row['label'], mode=modes[row['mode']],
            mean_ms=row['mean_ms'], min_process_mean_ms=row['min_process_ms'],
            max_process_mean_ms=row['max_process_ms']))
    assert len(records) == 3*len(apps)
    args.output.mkdir(parents=True, exist_ok=True)
    for ext in ('png', 'pdf', 'svg'):
        style.plot(records, args.output/('estimator-ablation.'+ext))


if __name__ == '__main__':
    main()
