"""Bind the two December 20 menu workloads to the existing verified horizontal images."""
from pathlib import Path
import sys,shutil,os,json
Z=Path(__file__).resolve().parent
R=Z.parents[1]
H=R/'project-notes/measurements'/Z.name
T=Z.parent/'visitweave-menu-large-20261218'
old=H.parent/T.name
short=['visitweave-typo3-short-20261220','visitweave-contao-node-20261220']
apps=['typo3_menu','contao_navigation']
scales=['moderate','departments']
def bind(m):
    m.s.D=H/'menus'
    m.cap=m.s.D/'capture'
    m.N=m.s.D
    for i,app in enumerate(apps):
        m.s.cases[i].update(case_id=app+'/'+scales[i],app=app,scale=scales[i],
                            adapter_module='conditional_candidate_ports.'+app+'.prepare')
    m.j.set_case_registry(m.s.cases)
def prepare():
    from binding import RT
    sys.path.insert(0,str(T))
    import measure as m
    bind(m)
    m.cap.mkdir(parents=True)
    files=[]
    v=m.read(old/'capture/version.json')
    v['environment'].update(TTG_RUNTIME_SOURCE=str(RT),TTG_CACHE_DIR=str(H/'cache-compiler'),TTG_RUNTIME_CACHE=str(H/'cache-runtime'),JAC_QUERY_CACHE='1',JAC_QUERY_CACHE_BY_ORIGIN='0')
    v['source_freeze']=m.j.ref(RT/'files.json')
    v['python_paths'].insert(0,str(Z))
    m.write(m.cap/'version.json',v)
    files.append(m.cap/'version.json')
    for i,app in enumerate(apps):
        a=m.names[i]
        p=m.cap/a
        p.mkdir()
        ref=Path('/tmp')/short[i]/'short/after'/app
        base=m.R/'jaseci_external_tools/conditional_candidate_ports'/app
        files.extend(base.glob('*.py'))
        files.extend((base/'app').glob('*.jac'))
        pr=m.j.prepare_case(m.s.cases[i]['case_id'],p/'formal-fixture-app')
        m.write(p/'case.json',pr.public_metadata())
        for fn in ('server.jac','native_suite.py','dataset/fixture.json','expected.json'):
            f=pr.source_dir/fn
            assert f.read_bytes()==(ref/'formal-fixture-app'/fn).read_bytes(),f
            files.append(f)
        assert len(pr.operations)==5 and pr.operations==m.read(ref/'case.json')['operations']
        cfg=[old/a/'private'/(mode+'.toml') for mode in m.modes]
        m.j.activate_config(pr.source_dir,cfg[0],cfg)
        m.j.compile_catalog(pr,v,p/'catalog.json',timeout=240)
        w=next(w for w in m.read(p/'catalog.json')['walkers'] if w['walker'] in ('TypoMenuVisit','NavigationVisit'))
        assert len(w['blocks'])==len(w['regions'])==1
        print(a,w['walker'],w['catalog_sha256'],[op['op_id'] for op in pr.operations],flush=True)
        shutil.copyfile(old/'capture'/a/'views.json',p/'views.json')
        tool=Path('/tmp')/short[i]/'analysis'
        dest=m.N/'analysis/v1'/app
        meta=m.read(tool/'manifest.json')
        assert meta['passed'] and not meta['changed']
        for name in ('before','generated'):
            shutil.copytree(tool/name,dest/name)
        for name in ('manifest.json','flows.csv','generated.diff'):
            shutil.copyfile(tool/name,dest/name)
        for x in meta['files']:
            f=dest/x['path']
            if f.is_file():assert m.j.ref(f)['sha256']==x['sha256']
        files.extend(f for f in dest.rglob('*') if f.is_file())
        files.extend([p/'catalog.json',p/'case.json',p/'views.json'])
    plan=m.read(old/'run1/plan.json')
    assert plan['schedule']==m.schedule()
    for item in plan["sources"]:assert m.j.ref(item["path"])==item,item["path"]
    plan['sources'] += [m.j.ref(f) for f in files]
    m.write(m.s.D/'plan.json',plan)
if __name__=='__main__':
    os.umask(0o077)
    prepare()

old_bind=bind
def bind(m):
    old_bind(m)
    root=H/'field_set/capture'
    original=m.s.bind
    def fixture(i,tag):
        pr=original(i,tag)
        base=root/m.names[i]/'formal-fixture-app'
        for name in ('native_suite.py','expected.json','dataset/fixture.json'):
            assert (base/name).read_bytes()==(pr.source_dir/name).read_bytes()
        assert (base/'server.jac').read_text().count('field_set(')==1
        pr.source_dir=base
        pr.environment=dict(pr.environment,TTG_DATASET=str(base/'dataset'))
        pr.fixture_metadata=dict(pr.fixture_metadata,declaration=m.j.ref(base/'server.jac'))
        return pr
    m.s.bind=fixture
    m.cap=root
