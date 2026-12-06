"""Independent Deep90 stage. Source freeze/read-only capacity; never starts PG."""
import argparse
import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXEC = ROOT / 'reproduction/ttg-cost-model-accuracy-20261203/execution'
sys.path.insert(0, str(EXEC))
from remote import RemoteOwned
from adapters import ref
sys.path.insert(0, str(HERE))
from suite_adapters import registry
from modes import MODES, LABELS


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def build(output, ready=False):
    output = Path(output).resolve()
    assert output.parent == Path('/dev/shm') and not output.exists()
    parent_path = Path('/dev/shm/ttg-daytrader-sqlregion-plan-20261205-v1/plan.json')
    parent = json.loads(parent_path.read_text())
    remote = RemoteOwned(parent['reservation']['path'])
    status = remote.rpc('status', record=False)
    assert status['pg_status'] == 3 and not status['pidfile_exists']
    capacity = remote.capacity()
    disk = shutil.disk_usage(HERE).free
    ram = shutil.disk_usage('/dev/shm').free
    available = int(next(row.split()[1] for row in Path('/proc/meminfo').read_text().splitlines()
                         if row.startswith('MemAvailable:'))) * 1024
    resources = dict(disk_floor=128*1024**2, source_proof_workspace_cap=8*1024**2,
                     tmpfs_file_cap=2*1024**3, per_cell_raw_cap=128*1024**2,
                     per_cell_archive_cap=16*1024**2, retained_status_maps_cap=512*1024**2,
                     runtime_snapshot_cap=256*1024**2, cache_cap=256*1024**2,
                     tmpfs_free_headroom=1024**3, process_rss_reserve=4*1024**3,
                     helper_rss_reserve=1024**3, memavailable_headroom=1024**3,
                     remote_PG_delta_cap=1024**3, remote_archive_cap=4*1024**3,
                     remote_free_floor=10*1024**3)
    assert disk > resources['disk_floor'] + resources['source_proof_workspace_cap']
    assert ram > resources['tmpfs_file_cap'] + resources['tmpfs_free_headroom']
    assert available > resources['tmpfs_file_cap'] + resources['process_rss_reserve'] + resources['helper_rss_reserve'] + resources['memavailable_headroom']
    assert capacity['free_bytes'] > (resources['remote_free_floor'] + resources['remote_PG_delta_cap']
                                     + resources['remote_archive_cap'])
    root = '/dev/shm/ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-' + output.name.rsplit('-', 1)[-1]
    assert not Path(root).exists()
    output.mkdir(mode=0o700)
    snapshot = output / 'runtime'
    source = ROOT / 'jac-ttg/jac'
    for item in source.rglob('*'):
        relative = item.relative_to(source)
        if any(p in ('__pycache__', '.jac', 'tests', 'examples') for p in relative.parts):
            continue
        if not (relative.parts[0] == 'jaclang' or len(relative.parts) == 1 and item.suffix == '.py'):
            continue
        if item.is_file():
            destination = snapshot / 'jac' / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, destination)
    snapshot_files = [p for p in snapshot.rglob('*') if p.is_file()]
    snapshot_bytes = sum(p.stat().st_size for p in snapshot_files)
    assert snapshot_bytes <= resources['runtime_snapshot_cap']
    files = set(snapshot_files)
    # Retain the accepted effective toolchain/helper closure, replacing all old
    # runtime snapshots and study controllers with the actual imports below.
    old_runtime = Path(parent['environment']['TTG_RUNTIME_SOURCE']).resolve()
    for row in json.loads(Path(parent['sources']['path']).read_text())['files']:
        path = Path(row['path']).resolve()
        if path.is_relative_to('/dev/shm') or path.is_relative_to(old_runtime):
            continue
        if path.is_relative_to(ROOT / 'jac-ttg'):
            continue
        if path.is_relative_to(ROOT / 'reproduction'):
            # Bind helpers below and preserve common wire/accounting dependencies.
            if path.parent == EXEC or 'ttg-cost-model-accuracy-20261203' in path.parts:
                continue
            if path.parent.name.startswith(('ttg-daytrader', 'ttg-sqlregion')):
                continue
        assert path.is_file(), str(path)
        files.add(path)
    for name in ('run.py', 'client.py', 'admin.py', 'adapters.py', 'remote.py',
                 'remote_agent.py', 'archive_transfer.py', 'storage.py',
                 'formal_server.py', 'formal_support.py','formal_archive.py'):
        files.add(EXEC / name)
    files.update(HERE / name for name in ('plan.py', 'run.py', 'suite_adapters.py',
                                         'modes.py', 'serve.py', 'observer.py', 'catalog.py','release_cell.py'))
    deep = ROOT / 'jaseci_external_tools/deep_visit_suite'
    files.update(p for p in deep.rglob('*') if p.is_file() and p.suffix in ('.py', '.jac')
                 and '__pycache__' not in p.parts and not p.name.startswith('test'))
    # New port source is intentionally absent: it is not loaded by this stage.
    assert not any('conditional_business_suite' in p.parts for p in files)
    for path in HERE.glob('*.py'):
        ast.parse(path.read_text())
    write(output / 'sources.json', dict(files=[ref(p) for p in sorted(files)]))
    write(output / 'runtime-source.json', dict(live_source=str(source),
        snapshot_bytes=snapshot_bytes, files=[dict(live=ref(source / p.relative_to(snapshot / 'jac')),
                                                 snapshot=ref(p)) for p in snapshot_files]))
    cases = registry()
    cells = []
    for ci, case in enumerate(cases):
        for repeat in range(3):
            offset = (ci + repeat) % 3
            for mode in MODES[offset:] + MODES[:offset]:
                cells.append(dict(cell_id=f'formal-cell-dec6-deep-{len(cells):03d}-{ci}-r{repeat}-{mode}',
                                  case_id=case, repeat=repeat, mode=mode, version='candidate',
                                  arm=mode, label=LABELS[mode]))
    assert len(cells) == 90
    plan = {key: parent[key] for key in ('reservation', 'launch_argv', 'python_paths',
                                        'observer_installers', 'control_module', 'metrics_source')}
    env = dict(parent['environment'], TTG_RUNTIME_SOURCE=str(snapshot),
               TTG_RUNTIME_CACHE=root+'/cache/runtime', TTG_CACHE_DIR=root+'/cache/compiler',
               TMPDIR=root+'/tmp', PYTHONDONTWRITEBYTECODE='1')
    plan.update(ready=ready, RAM_root=root, environment=env, sources=ref(output/'sources.json'),
        source_freeze=ref(output/'runtime-source.json'), runtime_snapshot_bytes=snapshot_bytes,
        cases=cases, cells=cells,
        stage='Deep10 larger independent native sanity', modes=MODES, arms=MODES,
        resources=resources, service_entrypoint=ref(HERE/'serve.py'), SQL_semantic_helper=None,
        declared=dict(process_cells=90, cold=1, warmup=2, evaluation=3,
                      workflows_per_process=6, max_business_HTTP=1620, native_deadline_seconds=7200),
        primary='Mean three evaluation workflow HTTP sums per process, then arithmetic mean of three independent processes per mode; each Deep workflow is three HTTP operations.',
        regression_threshold=1.05,
        interpretation='Base/Adaptive <=1.05 engineering check with all paired repeat vectors; not an equivalence proof. Historical Always remains separate.',
        exact_catalog_blocks_per_business_walker=1, fixture_seed=42,
        forecast= json.loads((HERE/'deep-budget-v1.json').read_text()),
        actual_capacity=dict(disk_free=disk, RAM_free=ram, MemAvailable=available,
                             remote=capacity, owned_status=status),
        no_DROP=True, all_originals_retained=False, all_evidence_preserved_losslessly=True,
        release_verified_new_duplicates=True, no_wait_injection=True,
        old_failed_study_guards_unchanged=True)
    write(output/'candidate-plan.json', plan)
    plan['versions'] = dict(candidate=dict(plan=ref(output/'candidate-plan.json'),
                                         source=ref(output/'runtime-source.json')))
    write(output/'plan.json', plan)
    write(output/'manifest.json', dict(passed=True, source_only=True, native_launched=False,
        plan=ref(output/'plan.json'), sources=ref(output/'sources.json'),
        snapshot_bytes=snapshot_bytes, process_cells=90, ready=ready))
    print(json.dumps(dict(passed=True, plan=ref(output/'plan.json'),
                         sources=ref(output/'sources.json'), ready=ready, apps_launched=False)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--ready', action='store_true')
    args = parser.parse_args()
    build(args.output, args.ready)
