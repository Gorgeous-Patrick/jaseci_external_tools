"""Small functional checks only. Does not use the shared performance database."""
import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

from smoke import DEFAULT_BIN, HERE, WORKSPACE, smoke
from test_fidelity import contao_edges
from test_contao_entry import inheritance_cases


def run_case(args, name, scale, configure, postgres):
    dest = args.output / name
    smoke('contao_navigation', scale, dest, args.pg_bin if postgres else None, configure)
    ops = json.loads((dest/'operations.json').read_text())
    expected = json.loads((dest/'jac/expected.json').read_text())
    traces = list(map(json.loads, (dest/'access.jsonl').read_text().splitlines()))
    command = [args.php]
    if args.sqlite:
        command.extend(['-n', '-d', f'extension={args.sqlite}'])
    command.extend([str(HERE/'contao_upstream.php'), str(args.upstream), str(dest)])
    with (dest/'upstream.jsonl').open('x') as output:
        subprocess.run(command, check=True, timeout=30, stdout=output)
    actual = list(map(json.loads, (dest/'upstream.jsonl').read_text().splitlines()))
    if postgres:
        assert (dest/'sequelize.log').read_text().count('output and logical batches OK') == len(ops)
        assert 'Graph verified' in (dest/'verify.log').read_text()
    summary = []
    for op, trace, php in zip(ops, traces, actual, strict=True):
        key = op['op_id']
        assert php['op'] == trace['op'] == key
        assert php['rows'] == expected[key]['rows'], (name, key)
        parents = [ids[0] for role, direction, ids in trace['batches']
                   if role == 'NavChild' and direction == 'out']
        assert parents == php['parents'], (name, key, parents, php['parents'])
        entries = trace['entries']
        shown = {page['page'] for page in php['rows']}
        denied = set(entries[1:]) - shown
        assert not denied.intersection(parents) and entries[0] == op['target_key']
        assert len(entries) == 1 + len(shown) + len(denied)
        summary.append(dict(operation=key, rows=len(shown), denied=len(denied),
                            entries=len(entries), expansions=len(parents),
                            has_subpages_probes=sum(role == 'NavChild.exists' for role, _, _ in trace['batches']),
                            ancestor_reads=sum(direction == 'in' for _, direction, _ in trace['batches'])))
    digest = lambda path: hashlib.sha256((dest/path).read_bytes()).hexdigest()
    return dict(name=name, scale=scale, postgres_sequelize=postgres, passed=True,
                sha256={p:digest(p) for p in ['jac/server.jac', 'jac/dataset/fixture.json',
                        'operations.json', 'jac/expected.json', 'js/business.js', 'access.jsonl',
                        'upstream.jsonl']}, checks=summary)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use assertions for differential tests')
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--upstream', type=Path, default=WORKSPACE/'workload-fidelity-audit/upstream/CT')
    parser.add_argument('--php', default='php')
    parser.add_argument('--sqlite', type=Path, help='explicit sqlite3 extension for a standalone PHP CLI')
    parser.add_argument('--pg-bin', type=Path, default=DEFAULT_BIN)
    parser.add_argument('--memory', action='store_true', help='skip PostgreSQL and Sequelize')
    args = parser.parse_args()
    os.umask(0o077)
    args.output = args.output.resolve()
    args.output.mkdir()
    results = []
    for case, scale, configure, pg in [
        ('small', 'small', None, False),
        ('moderate', 'moderate', None, False),
        ('larger', 'larger', None, False),
        ('open', 'open', None, False),
        ('departments', 'departments', None, True),
        ('custom', 'moderate', contao_edges, True),
        ('inheritance', 'moderate', inheritance_cases, True),
    ]:
        result = run_case(args, case, scale, configure, pg and not args.memory)
        (args.output/case/'verified.json').write_text(json.dumps(result, indent=2)+'\n')
        results.append(result)
        print(case, len(result['checks']), 'OK', flush=True)
    (args.output/'verified.json').write_text(json.dumps(results, indent=2)+'\n')
