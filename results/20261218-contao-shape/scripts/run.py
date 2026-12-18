"""Five predeclared data sets. Serial, direct PostgreSQL; measurements never retried silently."""
from pathlib import Path
import os, sys, signal, secrets, json, subprocess, copy
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE=HERE.parent/'visitweave-menu-sanity-20261218'
sys.path.extend([str(BASE),str(ROOT/'jaseci_external_tools')])
import study as s
import shapes
assert Path(s.ro.__file__).parent==HERE
D=s.D=ROOT/'project-notes/measurements'/HERE.name
tag='capture'
out=D/tag
parent=D.parent/BASE.name/'trial2'
s.apps=shapes.scales
s.modes=['off','adaptive','adaptive-one']
s.cases=[dict(case_id='contao_navigation/'+a,app='contao_navigation',scale=a,adapter_module='shapes') for a in s.apps]
s.j.set_case_registry(s.cases)
def check_sources():
    s.validate(tag)
    for x in s.read(D/'plan.json')['files']:
        assert s.j.ref(x['path'])==x,x['path']
def init():
    out.mkdir()
    version=s.read(parent/'version.json')
    version.update(parent=s.j.ref(parent/'version.json'),visitweave_commit='df1c1e3f7d7fc693d0cc8687edc64861337b440f',
                   ports_commit='57c5b577fed2bcd5ac43b5e9c6719222d6219a26',
                   capacity_overlay_note='Unmodified menu trial2 frozen snapshot with capacity 16384 / 32768.')
    for repo,key in [('jac-ttg','visitweave_commit'),('jaseci_external_tools','ports_commit')]:
        assert subprocess.check_output(['git','-C',str(ROOT/repo),'rev-parse','HEAD'],text=True).strip()==version[key]
    for name in ['TTG_CACHE_DIR','TTG_RUNTIME_CACHE','TMPDIR']:
        (out/name).mkdir()
        version['environment'][name]=str(out/name)
    s.write(out/'version.json',version)
    sources=[HERE/k for k in ['run.py','shapes.py','remote_agent.py','remote_owned.py']]
    sources.extend([BASE/'study.py',BASE/'report.py',Path(s.j.__file__),Path(s.mc.__file__),out/'version.json'])
    original=parent/'contao_navigation/formal-fixture-app'
    forms={}
    for i,a in enumerate(s.apps):
        p=out/a
        p.mkdir()
        prepared=s.j.prepare_case(s.cases[i]['case_id'],p/'formal-fixture-app')
        assert prepared.operations==s.read(parent/'contao_navigation/case.json')['operations']
        for ext in ['server.jac','native_suite.py']:
            assert (prepared.source_dir/ext).read_bytes()==(original/ext).read_bytes()
        info=prepared.public_metadata()
        s.write(p/'case.json',info)
        for k in ('business_source','adapter','oracle','importer'):
            sources.append(Path(info['fixture_metadata'][k]['path']))
        sources.extend([p/'case.json',prepared.source_dir/'server.jac',prepared.source_dir/'native_suite.py',
                        prepared.source_dir/'dataset/fixture.json',prepared.source_dir/'expected.json'])
        forms[a]=s.read(prepared.source_dir/'dataset/fixture.json')
        private=D/a
        private.mkdir()
        jwt=secrets.token_hex(32)
        for m in s.modes:
            s.j.write_mode_config(private/(m+'.toml'),m+('-wait' if m!='off' else ''),jwt)
        s.write(private/'auth.json',dict(username='shape'+secrets.token_hex(5),password=secrets.token_hex(16)))
        s.j.activate_config(prepared.source_dir,private/'off.toml',[private/(m+'.toml') for m in s.modes])
        s.log(shape=a,pages=len(forms[a]['nodes']),outputs={k:len(v['rows'])for k,v in s.read(prepared.source_dir/'expected.json').items()})
    assert forms['moderate']==s.read(original/'dataset/fixture.json')
    assert forms['open']['edges']==forms['departments']['edges']==forms['larger']['edges']
    pair=copy.deepcopy(forms['departments']['nodes'])
    assert sum(n['fields']['restricted']for n in pair)==24
    for node in pair:node['fields']['restricted']=False
    assert pair==forms['open']['nodes']
    schedule=[dict(i=i,shape=a,rep=r,mode=s.modes[(r+i+k)%3])
        for r in range(3) for i,a in enumerate(s.apps) for k in range(3)]
    assert len(schedule)==45
    s.write(D/'plan.json',dict(schedule=schedule,counts=dict(cold=1,warmup=2,evaluation=3),operations=prepared.operations,
        primary='5 HTTP sum per workflow, mean 3 evaluation workflows then equal mean of 3 processes per mode',files=[s.j.ref(p)for p in sorted(set(sources))]))
    check_sources()

def execute(cmd):
    if cmd=='init':
        init()
        return
    check_sources()
    if cmd=='catalog':
        for i in range(5):
            s.setup(i,tag)
            catalog=s.read(out/s.apps[i]/'catalog.json')
            entries=[w for w in catalog['walkers'] if w['walker']=='NavigationVisit']
            assert len(entries)==1 and len(entries[0]['blocks'])==len(entries[0]['regions'])==1
        return
    assert cmd in ('provision','measure')
    s.check()
    s.remote=s.ro.Remote.initialize(D/'remote') if cmd=='provision' else s.ro.Remote(D/'remote')
    status=s.remote.rpc('status')
    assert status['pg_status']==3 and not status['pidfile_exists']
    s.log(status=status,plan=s.j.ref(D/'plan.json'))
    if cmd=='provision':
        for i in range(5):
            s.arm(i,None,None,tag,'setup')
    else:
        for row in s.read(D/'plan.json')['schedule']:
            s.arm(row['i'],row['mode'],row['rep'],tag,'test')
    check_sources()
    stopped=s.remote.rpc('status')
    assert stopped['pg_status']==3 and not stopped['pidfile_exists']
    s.log(stopped=stopped,capacity=s.remote.rpc('capacity'))
if __name__=='__main__':
    os.umask(0o077)
    def expired(*args):raise TimeoutError('cell exceeded 300s')
    signal.signal(signal.SIGALRM,expired)
    signal.signal(signal.SIGTERM,expired)
    if sys.argv[1]=='init':D.mkdir()
    s.log(launch=sys.argv,source=s.j.ref(__file__))
    try:execute(sys.argv[1])
    except BaseException as e:
        signal.alarm(0)
        s.log(error=type(e).__name__,message=str(e)[:200])
        if hasattr(s,'remote'):s.log(stopped=s.remote.rpc('stop'))
        raise
    s.log(finished=True)
