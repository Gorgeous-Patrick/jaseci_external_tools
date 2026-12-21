"""Check smoke records and print a deterministic, compact audit receipt."""
import argparse
import hashlib
import json
from pathlib import Path

from prepare import APPS, SUITE


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text())


def inspect(case, db=False):
    prepared = case / 'jac'
    fixture = read(prepared / 'dataset/fixture.json')
    expected = read(prepared / 'expected.json')
    ops = [o['op_id'] for o in read(case / 'operations.json')]
    trace = [json.loads(x) for x in (case / 'access.jsonl').read_text().splitlines()]
    assert [x['op'] for x in trace] == ops
    log = (case / ('walkers.log' if db else 'memory.log')).read_text().splitlines()
    assert [x.split()[1] for x in log if x.startswith('Jac ') and x.endswith(' OK')] == ops
    summary = dict(scale=fixture['metadata']['scale'], nodes=len(fixture['nodes']),
                   edges=len(fixture['edges']), fixture_sha256=digest(prepared / 'dataset/fixture.json'),
                   expected_sha256=digest(prepared / 'expected.json'),
                   server_sha256=digest(prepared / 'server.jac'),
                   access_sha256=digest(case / 'access.jsonl'), operations={})
    if db:
        proof = 'Graph verified {} {}'.format(summary['nodes'], summary['edges'])
        assert proof in log and proof in (case / 'verify.log').read_text().splitlines()
        assert 'server stopped' in (case / 'stop.log').read_text()
        js = (case / 'sequelize.log').read_text().splitlines()
        summary.update(graph_before_after=True, stopped=True, sequelize_matched=True)
    for row in trace:
        name = row['op']
        batches = row['batches']
        if db:
            assert f'Sequelize {name} output and logical batches OK {len(batches)}' in js
        value = expected[name]
        summary['operations'][name] = dict(
            relationship_batches=len(batches), origins=sum(len(g[2]) for g in batches),
            reverse_batches=sum(g[1] == 'in' for g in batches),
            **({'menu_rows': len(value['rows'])} if 'rows' in value else value))
    return summary


def summarize(memory, postgres):
    apps = list(APPS)
    menus = [app for app in apps if app != 'erpnext_cost_rollup']
    cases = apps + [app + '_extra' for app in menus]
    db = {app: inspect(postgres / app, True) for app in cases}
    mem = {app: inspect(memory / app) for app in cases + [m + '_audit' for m in menus]}
    changes = {}
    for app in apps:
        old = memory / (app + '_audit') / 'jac' if app in menus else (
            SUITE / 'results/20261219-workload-fidelity-audit/evidence/ERP')
        now = memory / app / 'jac'
        if app in menus:
            for name in ('dataset/fixture.json', '../operations.json'):
                assert digest(old / name) == digest(now / name)
        before, after = [read(p / 'expected.json') for p in (old, now)]
        delta = {}
        for op, data in after.items():
            prior = before['leaf' if op == 'bom_6' else op]
            if app not in menus:
                assert prior == data
                continue
            field = 'protected' if app == 'contao_navigation' else 'active'
            count = 0
            for a, b in zip(prior['rows'], data['rows'], strict=True):
                if a != b:
                    assert a[field] is False and b[field] is True and dict(a, **{field: True}) == b
                    count += 1
            delta[op] = {field + '_false_to_true': count}
        changes[app] = delta if app in menus else dict(operating_cost_equal=True)
    return dict(unit='Jac refs on workload edges, one batch per call, including empty results',
                memory=mem, postgres=db, output_delta=changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('memory', type=Path)
    parser.add_argument('postgres', type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.memory, args.postgres), indent=2, sort_keys=True))
