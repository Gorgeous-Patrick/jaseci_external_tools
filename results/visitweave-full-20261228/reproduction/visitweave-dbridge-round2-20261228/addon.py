"""Additional OpenMRS DBridge cells on sealed supplemental bindings."""
from layout import *
import sys,os,contextlib,fcntl
sys.path.insert(0,str(F))
import binding,supp as s
s.dependencies()
from survey import get
APP='openmrs_concept_set'
ARCHIVED=D/'supplement'
s.O=Y/'supplement';s.H=Y;s.RAM=STAGE
binding.STAGE=STAGE
def attempt(row,i,work):
    import measurement_run as runner
    v=js(ARCHIVED/row['key']/'binding.json')
    assert v['app']==APP and v['cells'][i]['arm']=='sequelize_original'
    from cell import patch_serial,isolate
    isolate(s.load('_supplemental_duration',runner.b.EXT/'duration_remote.py'),work)
    orig=runner.b.js_driver
    @contextlib.contextmanager
    def wrapper(bound):
        with orig(bound) as driver:
            patch_serial(driver,APP,True)
            yield driver
    runner.b.js_driver=wrapper
    src=[ref(f) for f in [X/'server.js',X/'cell.py',X/'layout.py',X/'lock.json',Path(__file__).resolve(),*portfiles(APP)]]
    assert s.unchanged(v['sources'])
    v['sources'].extend(src)
    v.update(experiment_arm='DBridge',frozen_parent=ref(ARCHIVED/row['key']/'binding.json'))
    save(work/'input'/row['key']/'binding.json',v)
    s.O=work/'input'
    s.cell(row,i,work)
    q=js(work/'stats.json')
    assert Path(get(q['summary'])['app_directory'])==X/'ports'/APP
    assert s.unchanged(src)
def go(tag):
    import roll
    guard=(Y/'serial.lock').open('a')
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert len(list((Y/'jobs').glob('*/done.json')))==74
    for p in [s.O,s.O/'jobs',s.O/'closed']:p.mkdir(exist_ok=True)
    for row in schedule:
        k=row['key']
        if not k.startswith(APP+'-'):continue
        v=js(ARCHIVED/k/'binding.json')
        assert s.unchanged(v['sources'])
        for i,c in enumerate(v['cells']):
            if c['arm']!='sequelize_original':continue
            end=s.O/'closed'/f'{k}-{i:02}.json'
            if end.exists():
                assert get(js(end)['archive'])['passed'];continue
            job=s.O/'jobs'/f'db25b-{k}-{i:02}-{tag}';job.mkdir()
            work=STAGE/job.name;work.mkdir()
            elapsed=s.launch([sys.executable,'-Bu',__file__,'run',str(row['ordinal']),str(i),str(work)],job,v['cell_timeout_s'],work)
            stats=js(work/'stats.json')
            proof=roll.archive(work/'index-final.json',job/'archive',release=True)
            assert proof['passed']
            save(end,dict(**stats,arm='DBridge',elapsed=elapsed,archive=ref(job/'archive/verified.json')))
            s.status(accepted=k,completed=len(list(end.parent.glob('*.json'))),total=27)
    assert len(list((s.O/'closed').glob('*.json')))==27
    s.status(supplemental_complete=True)
schedule=js(ARCHIVED/'schedule-v2.json')['points']
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='run':attempt(schedule[int(sys.argv[2])],int(sys.argv[3]),Path(sys.argv[4]))
    elif sys.argv[1]=='go':go(sys.argv[2])
    else:
        for j,row in enumerate(schedule):
            if row['key'].startswith(APP+'-'):
                assert j==row['ordinal']
                v=js(ARCHIVED/row['key']/'binding.json')
                print(row['key'],s.unchanged(v['sources']))
