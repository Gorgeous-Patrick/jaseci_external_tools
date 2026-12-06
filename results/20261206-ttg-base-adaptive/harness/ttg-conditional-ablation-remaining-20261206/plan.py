"""Bind remaining apps to the accepted Deep toolchain; metadata only, no PG start."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0, str(EXEC))
from remote import RemoteOwned
from adapters import ref
sys.path.insert(0, str(HERE))
from suite_adapters import registry, linked_list_registry
from modes import MODES, LABELS


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def checked(reference):
    path = Path(reference['path'])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == reference['sha256'], str(path)
    return path


def build(output, ready=False, linked=False):
    output = Path(output).resolve()
    assert output.parent == Path('/dev/shm') and not output.exists()
    stop = ROOT / 'project-notes/measurements/ttg-conditional-ablation-20261206/deep-stopped-v1.json'
    stopped = json.loads(stop.read_text())
    assert stopped['passed'] and stopped['controller_exit_code'] == 0
    parent = json.loads(checked(stopped['plan']).read_text())
    checked(parent['source_freeze'])
    files = {checked(row) for row in json.loads(checked(parent['sources']).read_text())['files']}
    remote = RemoteOwned(parent['reservation']['path'])
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    capacity = remote.capacity()
    resources = dict(parent['resources'])
    disk = shutil.disk_usage(HERE).free
    ram = shutil.disk_usage('/dev/shm').free
    available = int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines()
                         if x.startswith('MemAvailable:'))) * 1024
    assert disk > resources['disk_floor'] + resources['source_proof_workspace_cap']
    assert ram > resources['tmpfs_file_cap'] + resources['tmpfs_free_headroom']
    assert available > (resources['tmpfs_file_cap'] + resources['process_rss_reserve']
                        + resources['helper_rss_reserve'] + resources['memavailable_headroom'])
    assert capacity['free_bytes'] > (resources['remote_free_floor'] + resources['remote_PG_delta_cap']
                                     + resources['remote_archive_cap'])
    stage = 'linked' if linked else 'remaining'
    # Storage helper namespace remains unchanged; case inventory names the stage.
    ramroot = '/dev/shm/ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-' + stage + '-' + output.name.rsplit('-', 1)[-1]
    assert not Path(ramroot).exists()
    cases = linked_list_registry() if linked else registry()
    assert len(cases) == len(set(cases)) == (2 if linked else 7)
    cells = []
    for ci, case in enumerate(cases):
        for repeat in range(3):
            offset = (ci + repeat) % 3
            for mode in MODES[offset:] + MODES[:offset]:
                cells.append(dict(cell_id=f'formal-cell-dec6-{stage}-{len(cells):03d}-{ci}-r{repeat}-{mode}',
                    case_id=case, repeat=repeat, mode=mode, version='candidate', arm=mode, label=LABELS[mode]))
    files.update(HERE / name for name in ('plan.py', 'run.py', 'suite_adapters.py', 'modes.py',
                                        'serve.py', 'observer.py', 'catalog.py', 'release_cell.py'))
    external = ROOT / 'jaseci_external_tools'
    packages = [external / 'daytrader_visit_suite', external / 'conditional_list_suite',
                external / 'conditional_business_suite', external / 'conditional_app_candidates']
    for package in packages:
        files.update(p for p in package.rglob('*') if p.is_file() and p.suffix in ('.py', '.jac', '.json')
                     and not any(part == '__pycache__' or part == 'checks' or part.startswith('checkpoint')
                                 for part in p.relative_to(package).parts))
    files.add(external / 'deep_visit_tpch/queries.json')
    for folder, names in (
        ('ttg-probability-bench-20261202', ('fixtures_v2.py', 'oracle.py', 'app/native_seed.py')),
        ('ttg-sqlblock-performance-20261203', ('jdrive_fixture.py',)),
        ('ttg-sqlblock-regression-20261203', ('fixtures.py', 'prepare.py')),
        ('ttg-app-performance/suite-final-20261030-v1/originals/jdrive', ('server.jac', 'server.impl.jac')),
    ):
        files.update(ROOT / 'reproduction' / folder / name for name in names)
    for p in HERE.glob('*.py'):
        ast.parse(p.read_text())
    output.mkdir(mode=0o700)
    write(output/'sources.json', dict(files=[ref(p) for p in sorted(files)]))
    plan = dict(parent)
    plan.pop('exact_catalog_blocks_per_business_walker', None)
    plan.update(ready=ready, RAM_root=ramroot, binding_directory=str(output), cases=cases, cells=cells, resources=resources,
        sources=ref(output/'sources.json'), stage='Conditional-list diagnostics' if linked else 'Remaining seven app ablation',
        environment=dict(parent['environment'], TTG_RUNTIME_CACHE=ramroot+'/cache/runtime',
                         TTG_CACHE_DIR=ramroot+'/cache/compiler', TMPDIR=ramroot+'/tmp'),
        service_entrypoint=ref(HERE/'serve.py'),
        declared=dict(process_cells=len(cells), cold=1, warmup=2, evaluation=3,
                      workflows_per_process=6, max_business_HTTP=432 if linked else 1080,
                      native_deadline_seconds=7200),
        primary='Mean three complete evaluation workflow HTTP sums per process, then arithmetic mean of three processes per mode; operation count is app-specific.',
        expected_catalog_blocks={} if linked else {'jdrive255': 1, 'daytrader/holdings100': 1},
        actual_capacity=dict(disk_free=disk, RAM_free=ram, MemAvailable=available, remote=capacity, owned_status=status),
        stopped_deep=ref(stop), runtime_snapshot_reused_from=stopped['plan'],
        support_policy='New app compiler support and actual execution are measured, not assumed; zero activation and slower results retained.')
    plan.pop('versions', None)
    write(output/'candidate-plan.json', plan)
    plan['versions'] = dict(candidate=dict(plan=ref(output/'candidate-plan.json'), source=plan['source_freeze']))
    write(output/'plan.json', plan)
    write(output/'manifest.json', dict(passed=True, source_only=True, native_launched=False,
        ready=ready, plan=ref(output/'plan.json'), sources=plan['sources'], cells=len(cells)))
    print(json.dumps(dict(passed=True, ready=ready, native_launched=False, plan=ref(output/'plan.json'), cells=len(cells))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--ready', action='store_true')
    parser.add_argument('--linked', action='store_true')
    args = parser.parse_args()
    build(args.output, args.ready, args.linked)
