"""Verify the published menu DBtime measurements offline, using only Python."""
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(folder, plan_name):
    for line in (folder / 'SHA256SUMS').read_text().splitlines():
        sha, path = line.split('  ', 1)
        assert digest(folder / path) == sha, path
    plan = json.loads((folder / plan_name).read_text())
    assert digest(folder / Path(plan['driver']['path']).name) == plan['driver']['sha256']
    transform = folder / 'transform'
    manifest = json.loads((transform / 'manifest.json').read_text())
    assert manifest['passed'] and not manifest['changed']
    for ref in manifest['files']:
        assert digest(transform / ref['path']) == ref['sha256']
    for f in (transform / 'before').rglob('*'):
        if f.is_file():
            assert f.read_bytes() == (transform / 'generated' / f.relative_to(transform / 'before')).read_bytes()

    def table(name):
        with (folder / (name + '.csv')).open(newline='') as f:
            return list(csv.DictReader(f))

    requests = table('requests')
    processes = table('processes')
    means = table('means')
    assert len(requests) == 360 and len(processes) == 12 and len(means) == 4
    assert len({r['pid'] for r in processes}) == 12
    assert [(r['arm'], int(r['repeat'])) for r in processes] == [(r['arm'], r['r']) for r in plan['schedule']]
    for row in processes:
        own = [r for r in requests if r['pid'] == row['pid']]
        assert len(own) == 30 and all(r['arm'] == row['arm'] and r['repeat'] == row['repeat'] for r in own)
        for w, phase in enumerate(['cold', 'warmup', 'warmup'] + ['evaluation'] * 3):
            ops = [r['operation'] for r in own if int(r['workflow']) == w and r['phase'] == phase]
            assert len(set(ops)) == len(ops) == 5
        for field in means[0].keys() - {'arm'}:
            total = sum(float(r[field]) for r in own if r['phase'] == 'evaluation')
            assert math.isclose(total / 3, float(row[field]), abs_tol=1e-8), field
    for row in means:
        group = [r for r in processes if r['arm'] == row['arm']]
        assert len(group) == 3
        for field in row.keys() - {'arm'}:
            value = statistics.mean(float(r[field]) for r in group)
            assert math.isclose(value, float(row[field]), abs_tol=1e-8), field
    print(folder.name, 'OK', len(processes), 'processes,', len(requests), 'requests')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    base = Path(__file__).resolve().parent
    verify(base / 'contao', 'department-plan.json')
    verify(base / 'typo3', 'typo3-plan.json')
