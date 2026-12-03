"""Freeze isolated27-cell diagnostic sources/counts and NEW resource contract."""
import argparse,ast,json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXEC=HERE.parent/'ttg-cost-model-accuracy-20261203/execution';sys.path.insert(0,str(EXEC))
from remote import RemoteOwned,ref,EVIDENCE

CASES=('near256','deep/assembly_bom/moderate','jdrive255')
ARMS=('off','stub','shadow')

def build(output,ready=False):
    output=Path(output);assert not output.exists() and output.parent==Path('/dev/shm')
    base=EVIDENCE/'formal-plan-v4/plan.json';parent=json.loads(base.read_text())
    old=json.loads(Path(parent['sources']['path']).read_text())['files'];files=set()
    for row in old:
        p=Path(row['path'])
        if p.is_relative_to('/dev/shm') or p.is_relative_to(EVIDENCE) or p.is_relative_to(EXEC):continue
        if 'ttg-cost-model-accuracy-20261203' in p.parts:continue
        assert p.is_file();files.add(p)
    borrowed=('run.py','client.py','admin.py','adapters.py','remote.py','remote_agent.py',
              'archive_transfer.py','storage.py','formal_server.py','formal_support.py')
    files.update(EXEC/n for n in borrowed)
    files.update(HERE/n for n in ('plan.py','run.py','serve.py','seams.py'))
    for p in files:
        if p.is_relative_to(HERE):ast.parse(p.read_text())
    remote=RemoteOwned(parent['reservation']['path']);status=remote.rpc('status',record=False)
    assert status['pg_status']==3 and not status['pidfile_exists']
    capacity=remote.capacity();RAM=shutil.disk_usage('/dev/shm').free
    available=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
    disk=shutil.disk_usage(HERE).free
    assert disk>128*1024**2+4*1024**2 and min(RAM,available)>8*1024**3
    assert capacity['free_bytes']>10*1024**3+512*1024**2
    root='/dev/shm/ttg-cost-model-accuracy-20261203-'+remote.reservation['owner'][:8]+'-formal-overhead-v1'
    assert not Path(root).exists()
    cells=[]
    for ci,case in enumerate(CASES):
        for repeat in range(3):
            rotation=(ci+repeat)%3
            for arm in ARMS[rotation:]+ARMS[:rotation]:
                cells.append(dict(cell_id=f'formal-cell-overhead-{len(cells):02d}-{ci}-r{repeat}-{arm}',
                    case_id=case,repeat=repeat,arm=arm,model_seed=42+repeat))
    assert len(cells)==27
    output.mkdir();(output/'source').mkdir()
    for name in ('plan.py','run.py','serve.py','seams.py'):shutil.copyfile(HERE/name,output/'source'/name)
    sources=output/'sources.json';sources.write_text(json.dumps(dict(files=[ref(p) for p in sorted(files)]),indent=2)+'\n')
    env=dict(parent['environment'],TTG_RUNTIME_CACHE=root+'/cache/runtime',TTG_CACHE_DIR=root+'/cache/compiler',
        PYTHONDONTWRITEBYTECODE='1',TMPDIR=root+'/tmp')
    plan={k:parent[k] for k in ('reservation','launch_argv','python_paths','observer_installers','control_module','metrics_source','model_parameters')}
    plan.update(ready=ready,environment=env,RAM_root=root,sources=ref(sources),cases=CASES,arms=ARMS,cells=cells,
        service_entrypoint=ref(HERE/'serve.py'),declared=dict(process_cells=27,workflows_per_process=17,
            cold=1,training=8,evaluation=8,max_business_HTTP=765,whole_native_window_seconds=1200),
        resources=dict(RAM_files_cap=2*1024**3,cache_cap=512*1024**2,remote_PG_delta_cap=512*1024**2,
            source_proof_workspace_cap=4*1024**2,NEW_diagnostic_disk_floor=128*1024**2,
            process_memory_planning_allowance=4*1024**3,host_free_floor=2*1024**3),
        actual_capacity=dict(disk_free=disk,RAM_free=RAM,MemAvailable=available,remote=capacity,owned_status=status),
        foreground_equality_required_for_pure_model_claim=True,actual_existing_off_config=True,
        primary='mean8completeevaluationWFs perprocess thenequalmean3processes;Deep3HTTPsummed;all3vectors',
        scope='Conditional fixedSKIP/noBG. DoesNOTcoverrealworker/service histories,warmadmit/contention or explainproductionexplorationloss. No accuracyobserver/modelregistryserialization/hotCPUtimers.',
        disclosure='NEWsmallRAMdiagnostic only; failedlarge-study2GiBguard remainsfailed/notresumed;no oldevidence cleanup orproduction edits.')
    target=output/'plan.json';target.write_text(json.dumps(plan,indent=2)+'\n')
    (output/'manifest.json').write_text(json.dumps(dict(passed=True,source_only=True,native_launched=False,
        plan=ref(target),sources=ref(sources),source_files=len(files),ready=ready,cells=27,core_user_pinned='efbe00884'),indent=2)+'\n')
    print(json.dumps(dict(passed=True,plan=ref(target),sources=ref(sources),native_launched=False,ready=ready)),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--ready',action='store_true')
    a=p.parse_args();build(a.output,a.ready)
