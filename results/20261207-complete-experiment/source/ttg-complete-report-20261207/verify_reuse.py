"""Bind stopped36 and exact selected historical source/method equivalence.

Reads plans, source manifests, accepted indexes, and source text only. No
summary values, SQL, metrics, archives, database or credential contents.
"""
import ast
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'reproduction/ttg-complete-experiment-20261207'))
from carry117 import PARENTS, load_ref, ref, runtime_map

OUT = ROOT / 'project-notes/measurements/ttg-complete-experiment-20261207'
NEW = Path('/run/user/1007/ttg-complete-missing36-plan-20261207-ready-v4/plan.json')


def read(path):
    return json.loads(Path(path).read_text())


def sources(plan):
    return {r['path']: r['sha256'] for r in load_ref(plan['sources'])['files']}


def loop(path):
    tree = ast.parse(Path(path).read_text())
    found = [n for n in ast.walk(tree) if isinstance(n, ast.For)
             and isinstance(n.target, ast.Name) and n.target.id == 'wi']
    assert len(found) == 1
    return ast.dump(found[0], include_attributes=False)


def main():
    new = read(NEW)
    idxpath = Path(new['RAM_root']) / 'index-final.json'
    idx = read(idxpath)
    assert idx['plan'] == ref(NEW)
    assert idx['passed'] and idx['source_after_passed']
    assert not idx['cleanup_errors'] and not idx['source_mismatches'] and idx['guard_error'] is None
    assert idx['tunnel_exit'] == 0 and idx['stopped']['passed']
    assert idx['stopped']['after']['pg_status'] == 3 and not idx['stopped']['after']['pidfile_exists']
    assert len(idx['rows']) == 36 and all(r['passed'] for r in idx['rows'])
    children = {}
    for row in idx['owned_processes']:
        assert row['exit_code'] == 0
        assert children.get(row['pid'], 0) == row['exit_code']
        children[row['pid']] = row['exit_code']
    stop = dict(passed=True, controller='t9y', controller_exit_code=0,
                controller_exit_basis='Root inspected hc get t9y: finished/exited/exit_code 0',
                plan=ref(NEW), index=ref(idxpath), rows=36, source_after_passed=True,
                stopped=idx['stopped'], tunnel_exit=0, cleanup_errors=[],
                unique_owned_children=len(children), all_owned_children_exit_zero=True,
                all_originals_retained=idx['all_originals_retained'],
                all_evidence_preserved_losslessly=idx['all_evidence_preserved_losslessly'])
    stopfile = OUT / 'stopped36-root-v1.json'
    with stopfile.open('x') as f:
        json.dump(stop, f, indent=2); f.write('\n')
    v1path = OUT / 'carry117-v1.json'
    v1 = read(v1path)
    assert v1['passed'] and v1['reused_cells'] == 117
    new_sources = sources(new)
    current_dir = ROOT / 'reproduction/ttg-complete-experiment-20261207'
    old_dirs = ['ttg-openmrs-predictive-20261206', 'ttg-recursive-deep-sanity-20261206',
                'ttg-recursive-extra-sanity-20261206']
    selected_prefixes = [
        ['jaseci_external_tools/conditional_business_suite/openmrs_concept_set/'],
        ['jaseci_external_tools/deep_visit_suite/'],
        ['jaseci_external_tools/daytrader_visit_suite/',
         'reproduction/ttg-app-performance/suite-final-20261030-v1/originals/jdrive/']]
    shared = ['reproduction/ttg-cost-model-accuracy-20261203/execution/adapters.py',
              'reproduction/ttg-cost-model-accuracy-20261203/execution/client.py',
              'reproduction/ttg-cost-model-accuracy-20261203/execution/formal_server.py',
              'reproduction/ttg-deep-remote-20261202/client_v2.py']
    parent_checks = []
    new_loop = loop(current_dir / 'run.py')
    for parent, directory, prefixes in zip(PARENTS, old_dirs, selected_prefixes):
        plan = read(parent['plan']); old = sources(plan)
        assert runtime_map(plan) == runtime_map(new)
        assert plan['reservation'] == new['reservation']
        assert plan['modes'] == new['modes'] == ['off', 'base', 'adaptive']
        for key in ('cold', 'warmup', 'evaluation', 'workflows_per_process'):
            assert plan['declared'][key] == new['declared'][key]
        assert plan.get('fixture_seed', 42) == new['fixture_seed'] == 42
        assert plan['no_wait_injection'] == new['no_wait_injection'] is True
        paths = [p for p in old if any(p.startswith(str(ROOT / prefix) + '/') for prefix in prefixes)]
        assert paths, parent['name']
        paths += [str(ROOT / p) for p in shared]
        if parent['name'] == 'jdrive-daytrader':
            paths.append(str(ROOT / 'reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py'))
        matches = []
        for p in sorted(set(paths)):
            assert p in old and p in new_sources, p
            assert old[p] == new_sources[p] == ref(p)['sha256'], p
            matches.append(ref(p))
        seams = []
        olddir = ROOT / 'reproduction' / directory
        for name in ('modes.py', 'serve.py', 'observer.py'):
            a, b = olddir / name, current_dir / name
            assert old[str(a)] == new_sources[str(b)] == ref(a)['sha256'] == ref(b)['sha256']
            seams.append(dict(parent=ref(a), current=ref(b), exact_bytes=True))
        a, b = olddir / 'run.py', current_dir / 'run.py'
        assert old[str(a)] == ref(a)['sha256'] and new_sources[str(b)] == ref(b)['sha256']
        assert loop(a) == new_loop
        parent_checks.append(dict(parent=parent['name'], plan=ref(parent['plan']),
            sources=plan['sources'], selected_cases=list(parent['cases']),
            app_fixture_oracle_and_shared_files=matches, exact_mode_server_observer_seams=seams,
            runner_parent=ref(a), runner_current=ref(b), workflow_loop_AST_identical=True,
            workflow_loop_AST_sha256=hashlib.sha256(new_loop.encode()).hexdigest(),
            source_level_runner_delta_review='Changes outside HTTP loop: prospective resource paths/guards, archive namespace, case selection, catalog/acceptance checks and post-response evidence projection. Same fresh-process reset and pre/post verification sequence; no added handler waits or timing subtraction.'))
    result = dict(passed=True, kind='source-and-method-qualified-historical-reuse',
                  old_selection=ref(v1path), fresh_stop=ref(stopfile),
                  historical_cells=117, fresh_cells=36, total_unique_cells=153,
                  workloads=17, runtime_byte_maps_equal=True,
                  parent_checks=parent_checks, source=ref(Path(__file__)),
                  storage_disclosure='Old cells used /dev/shm; fresh36 use separate /run/user/1007 tmpfs. Same fixture seed and protocol; no claim of contemporaneous independent fixture draws or identical host noise.',
                  limitations='Reuse is across recorded sessions; no inference of causal timing stability across dates. Preserve all repeats and per-source provenance.')
    path = OUT / 'acceptance-reuse153-v1.json'
    with path.open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(dict(passed=True, stopped=ref(stopfile), acceptance=ref(path))))


if __name__ == '__main__':
    main()
