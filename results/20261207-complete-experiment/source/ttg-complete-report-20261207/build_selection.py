"""Select the exact 17-case union, excluding superseded scales and duplicate runs."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / 'project-notes/measurements'


def ref(path):
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--acceptance', type=Path, required=True)
    parser.add_argument('--counts', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    acceptance = json.loads(args.acceptance.read_text())
    assert acceptance['passed'] is True
    old = NOTES / 'ttg-openmrs-predictive-20261206'
    paths = {k: old / f'{v}-analysis-v1/summary.json' for k, v in
             [('calls', 'performance'), ('deep', 'deep'), ('extra', 'extra')]}
    paths['fresh'] = NOTES / 'ttg-complete-experiment-20261207/missing36-analysis-v1/summary.json'
    cases = []
    for key in ('deep', 'extra', 'calls', 'fresh'):
        data = json.loads(paths[key].read_text())
        for row in data['rows']:
            name = row['case']
            if key == 'calls' and name != 'openmrs-concept-set/larger':
                continue
            label = name.replace('deep/', '').replace('conditional-business/', '').replace('/larger', ' (L)').replace('_', ' ')
            cases.append(dict(case_id=name, source_case=name, export=key,
                              label=label, category='candidate' if name.startswith('conditional-business/') else 'suitable'))
    assert len(cases) == len({c['case_id'] for c in cases}) == 17
    manifest = dict(cases=cases, expected_repeat_ids=[0, 1, 2],
                    evaluation_workflows_per_process=3,
                    performance_exports={k: ref(p) for k, p in paths.items()},
                    acceptance_and_reuse_receipt=ref(args.acceptance),
                    count_export=ref(args.counts) if args.counts else None,
                    method='clarity1 PostgreSQL, local runtime; 1 cold + 2 warmup + 3 evaluation complete workflows per fresh process; three repeats per mode; separate diagnostic counts, no pooling across scales.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as stream:
        json.dump(manifest, stream, indent=2)
        stream.write('\n')
    print(json.dumps(ref(args.output)))


if __name__ == '__main__':
    main()
