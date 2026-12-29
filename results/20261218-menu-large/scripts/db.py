"""Two independent menu images. Reuse existing helpers, never mutate study sources."""
import os, sys, time, json, secrets
from pathlib import Path
T=Path(__file__).resolve().parent
R=T.parents[1]
E=R/'project-notes/measurements'/T.name
N=T.parent/'visitweave-menu-reformulator-20261218'
H=E.parent/N.name
S=T.parent/'visitweave-large-db-study-20261216'
V=T.parent/'visitweave-db-volume-images-20261216'
M=T.parent/'visitweave-menu-sanity-20261218'
L=T.parent/'visitweave-large-db-external-20261216'
sys.path[:0]=list(map(str,[V,M,R/'jaseci_external_tools',N,S]))
import remote_owned, study as s, install_helpers, image, run_bulk, clone_layout, verify_selected
assert Path(s.ro.__file__).parent==V
j=s.j
read,write,log=s.read,s.write,s.log
s.D=E
cap=E/'capture'
names=s.apps=['typo3_menu','departments']
modes=s.modes
s.cases=[dict(case_id=a+'/'+b,app=a,scale=b,adapter_module=c)for a,b,c in [
    ('typo3_menu','moderate','conditional_candidate_ports.typo3_menu.prepare'),
    ('contao_navigation','departments','shapes')]]
j.set_case_registry(s.cases)
def fresh():
    cap.mkdir()
    v=read(H/'capture/version.json')
    for k in ['TTG_CACHE_DIR','TTG_RUNTIME_CACHE','TMPDIR']:
        v['environment'][k]=str(cap/k)
        (cap/k).mkdir()
    write(cap/'version.json',v)
    s.validate('capture')
    sources=[Path(__file__),N/'shapes.py',cap/'version.json',Path(j.__file__),Path(s.__file__),*V.glob('*.py'),V/'query.js']
    for i,a in enumerate(names):
        app=s.cases[i]['app']
        rf=N/'analysis/v1'/app
        manifest=read(rf/'manifest.json')
        assert manifest['passed'] and not manifest['changed']
        assert len((rf/'flows.csv').read_text().splitlines())==1
        for ref in manifest['files']:
            path=rf/ref['path']
            assert j.ref(path)['sha256']==ref['sha256']
            assert path.read_bytes()==(N/'ports'/app/Path(*Path(ref['path']).parts[1:])).read_bytes()
            sources.append(path)
        p=cap/a;p.mkdir()
        prepared=j.prepare_case(s.cases[i]['case_id'],p/'formal-fixture-app')
        info=prepared.public_metadata()
        write(p/'case.json',info)
        prior=H/'capture'/a
        assert info['operations']==read(prior/'case.json')['operations'] and len(info['operations'])==5
        for f in ['server.jac','native_suite.py','expected.json','dataset/fixture.json']:
            assert (prepared.source_dir/f).read_bytes()==(prior/'formal-fixture-app'/f).read_bytes()
            sources.append(prepared.source_dir/f)
        sql=N/'ports'/app/'views.sql'
        views={line.split()[2]:dict(category='payload' if line.split()[2]=='vw_menu_page' else 'combined',definition=line.split(' AS ',1)[1].rstrip(';')) for line in sql.read_text().splitlines()}
        write(p/'views.json',dict(views=views))
        sources.extend([sql,rf/'manifest.json',rf/'flows.csv',p/'case.json',p/'views.json'])
        sources.extend(Path(info['fixture_metadata'][k]['path']) for k in ['oracle','importer','adapter','business_source'])
        priv=E/a/'private';priv.mkdir(parents=True)
        jwt=secrets.token_hex(32)
        for m in modes:j.write_mode_config(priv/(m+'.toml'),m if m=='off' else m+'-wait',jwt)
        write(priv/'auth.json',dict(username='menu'+secrets.token_hex(5),password=secrets.token_hex(16)))
        j.activate_config(prepared.source_dir,priv/'off.toml',[priv/(m+'.toml') for m in modes])
        s.setup(i,'capture')
        sources.append(p/'catalog.json')
    write(E/'binding.json',dict(cases=s.cases,sources=[j.ref(f)for f in sorted(set(sources))],target=6500000000))
def check():
    s.validate('capture')
    for x in read(E/'binding.json')['sources']:assert j.ref(x['path'])==x,x['path']
    s.check()
def stopped(r):
    status=r.rpc('status')
    assert status['pg_status']==3 and not status['pidfile_exists']
    return status
def build(i,stage):
    name=names[i];app=s.cases[i]['app'];folder=E/name
    priv=folder/'private';owner=folder/'owner';p=cap/name
    db='vwvol_'+app+'_menu18'
    check()
    if stage=='init':
        rm=remote_owned.Remote.initialize(owner)
        install_helpers.install(rm)
        stopped(rm)
    elif stage=='seed':
        rm=remote_owned.Remote(owner);rm.database=db;stopped(rm)
        def admin(action,database,path):
            assert action=='create' and database==db
            assert not rm.query('postgres','SELECT datname FROM pg_database WHERE datname=$1',[db])['rows']
            rm.query('postgres','CREATE DATABASE "'+db+'"')
            write(path,dict(passed=True,action=action,database=db))
        kids=[]
        ctx=j.provision(rm,read(cap/'version.json'),s.bind(i,'capture'),priv/'formal-provision-seed',db,
            route={'local_port':55436},children=kids,version_plan_ref=j.ref(cap/'version.json'),
            configs={m:priv/(m+'.toml') for m in modes},auth=read(priv/'auth.json'),admin=admin,check=s.check)
        assert all(q.poll()==0 for q in kids)
        write(priv/'context.json',{k:v for k,v in ctx.items() if k!='token'})
        log(seed=name,children=[(q.pid,q.poll()) for q in kids])
        stopped(rm)
    elif stage=='snapshot':
        rm=remote_owned.Remote(owner);rm.database=db;stopped(rm)
        ctx=read(priv/'context.json')
        rm.rpc('start')
        try:
            for line in (N/'ports'/app/'views.sql').read_text().splitlines():rm.query(db,line)
            assert int(rm.query(db,'select count(*) as n from vw_menu_page')['rows'][0]['n'])==781
            grab=lambda:[r['anchor'] for r in rm.query(db,'SELECT to_jsonb(a) AS anchor FROM anchors a ORDER BY id')['rows']]
            rows=grab()
            assert rows==grab()
            selected=clone_layout.layout(rows,ctx['root'],app)
            assert len(selected)==1563,len(selected)
            snap=write(priv/'selected-all-anchors.json',rows)
            write(folder/'seed-result.json',dict(database=db,passed=True,selected_snapshot=snap,selected=len(selected),seed_rows=len(rows)))
        finally:rm.rpc('stop')
        stopped(rm)
    elif stage in ['pilot','full']:
        run_bulk.E=E
        sys.argv=['run_bulk','--app',app,'--seed',str(folder),'--attempt',app.replace('_','-')+'-menu18-'+stage,'--owner',str(owner)]+(['--pilot']if stage=='pilot' else [])
        run_bulk.main()
    elif stage=='image':
        assert read(E/'builds'/(app.replace('_','-')+'-menu18-full')/'index.json')['passed']
        image.capture(remote_owned.Remote(owner),folder/'image')
    elif stage=='verify':
        rm=image.RestoredRemote(owner);rm.database=db+'_build'
        stopped(rm);rm.rpc('start')
        try:
            query=lambda sql,params=None:rm.query(rm.database,sql,params)
            state=verify_selected.SelectedState(folder,query).verify('restored')
            q=query('select pg_database_size(current_database()) as bytes, version() as version,(select count(*) from anchors) as rows')['rows'][0]
            assert 5*10**9<=int(q['bytes'])<=10**10
            write(folder/'verified.json',dict(database=rm.database,db=q,state=state,receipt=j.ref(folder/'image/receipt.json')))
            log(verified=name,db=q,state=state)
        finally:rm.rpc('stop')
        stopped(rm)
    else:raise ValueError(stage)
    check()
if __name__=='__main__':
    os.umask(0o077)
    E.mkdir(exist_ok=True)
    args=sys.argv[1:]
    log(launch=sys.argv)
    if args[0]=='fresh':fresh()
    else:
        for i in map(int,args[0]):
            for stage in args[1:]:
                log(start=stage,app=names[i])
                build(i,stage)
                log(done=stage,app=names[i])
