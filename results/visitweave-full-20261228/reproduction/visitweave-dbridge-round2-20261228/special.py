"""Menu and Deep adapters. Keep post4 timing, native oracle and PG duration join."""
from layout import *
import sys,types,os,signal
import binding,phases_s2 as ph,batch_v3 as bat
from __main__ import isolate,patch_serial
def specialized(i,work,extra,arm):
    if i.get('menu'):
        ph.add(ph.T)
        import measure as m
        isolate(m.dr,work)
        patch_serial(m.driver,i['app'],arm=='db25')
        ph.H=H
        rec,im=ph.menus(i,work,extra)
        rec['diagnostic']=rec['analysis']
        return rec,im
    ph.add(ph.F)
    import routes,deep_original_v3 as ds
    ph.add(L)
    import external_dispatch_v3
    bridge=external_dispatch_v3.bootstrap()
    import duration_remote as dr,diagnostic_version as dv,run_cell as rc,node_closure
    isolate(dr,work); ph.duration(dr,i,work)
    app=i['app'];rep=i['cell']['repeat']
    b=routes.original_route(app)
    im=ph.check(i['parent'])['image']
    pfile,=ph.S.glob(app+'-main-*/plan.json')
    p=js(pfile);assert p['image']['owner']==im['owner']
    seed=Path(im['seed']);db=im['database']
    rm=dr.DurationRemote(im['owner'])
    status=rm.rpc('status');assert status['pg_status']==3 and not status['pidfile_exists']
    orig=js(seed/'version.json');parent=ph.write(work/'parent-version.json',ph.adapt(orig))
    vref=dv.prepare(parent,work/'version.json',bat.H/'external')
    v=ph.check(vref);dv.validate(v)
    cell=dict(app=app,case_id=b['case_id'],repeat=rep,arm='jac-adaptive-wait' if arm=='adaptive' else 'sequelize_original',
              cell_id='formal-cell-deep-'+str(rep)+'-'+arm,mode='adaptive',ordinal=0)
    sample=work/cell['cell_id']
    src=ph.rebind(p['sources'],orig['environment']['TTG_RUNTIME_SOURCE'],extra+[parent,vref])
    src+=b['sources']+[ref(ph.F/'deep_control_preload.js'),ref(bridge.SCALE/'server.js'),ref(bridge.SCALE/'protocol_observer.js')]
    src+=rc.dependency_versions()['files']
    src=list({r['path']:r for r in src}.values());ph.verify(src)
    p.update(sources=src,version=vref,cells=[cell],output=str(work),counts=ph.REPEAT,request_timeout_s=300)
    ph.write(work/'deep-plan.json',p)
    if arm=='adaptive':
        ph.runner.RestoredRemote=dr.DurationRemote
        rec=ph.runner.run_cell(work/'deep-plan.json',0)
        s=ph.check(rec['summary'])
        assert s['mode']=='adaptive' and s['estimator']=='learned'
        assert (sample/'protocol-runtime.json').exists() or list(sample.glob('protocol-runtime*'))
    else:
        rec=javascript(rm,work,sample,im,b,v,vref,cell,arm,ds)
        rec['loaded']=node_closure.verify_loaded(sample,src)
    log=dr.capture(rm,sample/'server-log')
    ana=ph.module(bridge.SCALE/'analyze_cell.py','db25_deep_diagnostic')
    ph.combined_shapes.attach(ana)
    result=ana.analyze_cell(sample/'summary.json',log['local_path'],sample/'analysis')
    assert result['passed'] and result['server_processing_complete']
    rec['diagnostic']=ref(sample/'analysis/summary.json')
    ph.verify(src)
    return rec,im

def javascript(remote,work,sample,im,b,v,vref,cell,arm,ds):
    import routes
    from verify_selected import load_prepared,SelectedState
    seed=Path(im['seed']);db=im['database']
    pr,jac=load_prepared(seed)
    assert pr.case['case_id']==b['case_id']
    ident=js(seed/'private/seed-binding.json')
    auth=ph.check(ident['auth'])
    ctx=ph.check(ident['context'])
    ph.verify(list(ident['configs'].values())+[ident['selected_snapshot']])
    state=SelectedState(seed,lambda sql,params:remote.query(db,sql,params))
    checks=[]
    def verify(client,context,phase):
        r=state.verify(phase);checks.append(r);return r
    pr.verify=verify
    sys.modules['jac_side']=jac
    driver=routes.load('_db25_deep_js',L/'serial_driver.py')
    patch_serial(driver,cell['app'],arm=='db25')
    oracle=routes.load('_db25_deep_oracle',routes.SUITE/'ports/deep/bridge.py')
    def request(case,op,context):
        assert case==b['case_id'] and context==ctx
        return oracle.request_body(op,context)
    def compare(case,envelope,op,context):
        assert case==b['case_id'] and context==ctx
        return oracle.compare(cell['app'],envelope,op,context)
    sys.modules['suite_bridge']=types.SimpleNamespace(request_body=request,compare=compare)
    original_server=jac.make_server
    client=routes.load('_db25_deep_client',R/'visitweave-gb-scaling-20261215/measurement_client.py')
    def server(*a,**kw):
        s=original_server(*a,**kw)
        s.client=client.Client(s.sample,s.client.port,s.client.control,request_timeout=300,setup_timeout=1800,drain_timeout=300)
        return s
    def admin(action,database,path):
        assert action=='analyze' and database==db
        save(path,dict(action='reuse_image_statistics',seed=str(seed)))
    def interrupt(*_):raise TimeoutError('supervisor')
    signal.signal(signal.SIGTERM,interrupt);jac.make_server=server
    children=[]
    try:
        remote.rpc('start')
        state.verify('before_views')
        from view_install import install
        install(remote,db,ref(b['views_path']),work)
        state.verify('after_views')
        remote.rpc('stop')
        s=driver.run_one_cell(remote,v,pr,sample,db,arm='sequelize_original',
            route=dict(local_port=remote.reservation['port']),children=children,version_plan_ref=vref,
            configs={k:x['path'] for k,x in ident['configs'].items()},auth=auth['auth'],context=ctx,admin=admin,
            app_directory=b['original_directory'],workload=b['case_id'],jwt_secret=auth['jwt_secret'],
            counts=ph.REPEAT,cell=cell,server_source=R/'visitweave-scale-db-20261215/server.js',request_timeout=300,
            environment=ds.inject_environment(dict(NODE_PATH=str(R/'visitweave-reformulator-20261211/js/node_modules'))))
    finally:
        remote.rpc('stop'); status=remote.rpc('status')
    assert len(checks)==2 and all(r['passed'] for r in checks)
    return dict(passed=s['passed'],children=[dict(pid=p.pid,exit_code=p.poll()) for p in children],
                verification=checks,status=status,summary=ref(sample/'summary.json'))
