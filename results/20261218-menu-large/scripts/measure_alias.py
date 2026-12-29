"""Serial large-menu cell. All clocks and observers come from the original harness."""
from db import *
import signal, math, tomllib, types, gzip, hashlib
from uuid import UUID
from collections import Counter
U=T.parent/'visitweave-large-db-utilization-20261216'
A=T.parent/'visitweave-cyclic-figures-20261213/prediction'
sys.path[:0]=list(map(str,[U,A,L]))
import duration_remote as dr
G=s.G
driver=j._module('_menu_serial',L/'serial_driver.py')
ana=j._module('_menu_account',G/'analyze_cell.py')
ut=j._module('_menu_util',U/'driver.py')
pred=j._module('_menu_pred',A/'adapter.py')
full=dict(cold=1,warmup=2,evaluation=8)
pilot=dict(cold=1,warmup=0,evaluation=1)
arms={m:'jac-'+m+('-wait' if m!='off' else '') for m in modes}
extra=['sequelize_original','reformulator']
schemes=dict(e2e=modes,external=extra+modes,count=['off','base'],prediction=['adaptive'],util=modes)
def schedule():
    out=[]
    for kind,options in schemes.items():
        for stage in (['main'] if kind=='count' else ['pilot','main']):
            for r in range(1 if kind=='count' or stage=='pilot' else 3):
                for i,a in enumerate(names):
                    for k in range(len(options)):
                        mode=options[(r+i+k)%len(options)]
                        out.append(dict(name=f'formal-cell-{kind}-{stage}-{a}-{r}-{mode}',
                            i=i,mode=mode,repeat=r,kind=kind,stage=stage,
                            counts=(dict(cold=0,warmup=0,evaluation=1) if kind=='count' else pilot if stage=='pilot' else full)))
    return out
def checked(ref):
    assert j.ref(ref['path'])==ref
    return read(ref['path'])
def freeze():
    check()
    sources=[Path(__file__),T/'series.py',E/'binding.json',T/'menu_probe.py',G/'server.js',
             G/'protocol_observer.js',G/'classification_extension.py',Path(ana.__file__),
             Path(driver.__file__),Path(dr.__file__),Path(s.mc.__file__),S/'verify_selected.py',
             T.parent/'visitweave-large-db-diagnostics-20261216/adapter.py',*A.glob('*.py'),*U.glob('*.py'),
             R/'jaseci_external_tools/conditional_candidate_ports/selection.json']
    selected=read(sources[-1])['suitable_conditional']
    images=[]
    for i,a in enumerate(names):
        case=s.cases[i];app=case['app']
        assert case['case_id']==selected[app]['case']
        seed=E/a; priv=seed/'private'; v=read(seed/'verified.json')
        base=E/'builds'/(app.replace('_','-')+'-menu18-full')
        assert v['state']['passed'] and v['state']['selected_exact'] and checked(v['receipt'])['passed']
        assert read(base/'index.json')['passed'] and read(base/'remote-result.json')['passed']
        assert read(seed/'image/receipt.json')['passed']
        b=priv/'seed-binding.json'
        if not b.exists():
            auth=write(priv/'bound-auth.json',dict(auth=read(priv/'auth.json')))
            write(b,dict(auth=auth,context=j.ref(priv/'context.json'),
                configs={m+('-wait' if m!='off' else ''):j.ref(priv/(m+'.toml')) for m in modes},
                selected_snapshot=read(seed/'seed-result.json')['selected_snapshot']))
        verified=seed/'restored-state.json'
        if not verified.exists():write(verified,dict(passed=True,verified=j.ref(seed/'verified.json')))
        assert checked(read(verified)['verified'])==v
        images.append(dict(owner=str(seed/'owner'),seed=str(seed),database=v['database'],restored_bytes=int(v['db']['bytes']),
            build=str(base/'index.json'),image=str(seed/'image/receipt.json'),restore=str(verified)))
        sources.extend([b,priv/'auth.json',priv/'context.json',*priv.glob('*.toml'),verified,seed/'owner/reservation.json',
                        seed/'verified.json',base/'index.json',base/'remote-result.json',seed/'image/receipt.json'])
    sources.extend([T/'menu_alias_observer.py',T/'series_alias.py',T/'measure.py'])
    parent=read(E/'run1/final.json')
    assert parent['passed'] and checked(parent['plan'])['images']==images
    missing=[]
    for idx,r in enumerate(schedule()):
        x=checked(parent['accepted'][idx]['receipt'])
        assert x['row']==r
        if r['kind']=='util':
            if r['mode'] in ('adaptive','adaptive-one'):
                missing.append(r)
            else:assert x['complete']
    assert len(missing)==16
    return dict(images=images,sources=[j.ref(p)for p in sources],schedule=missing,parent=j.ref(E/'run1/final.json'))
def validate(plan):
    check()
    for x in plan['sources']: assert j.ref(x['path'])==x,x['path']
def version(kind,loc):
    parent=j.ref(cap/'version.json')
    v=checked(parent)
    if kind=='count':
        v['python_paths'].append(str(T))
        v['observer_installers'].append(dict(module='menu_probe'))
    elif kind=='prediction':
        v['python_paths'].insert(0,str(A))
        v['observer_installers'].append(dict(module='current_prediction_installer'))
    elif kind=='util':
        d=loc/'dispatch';d.mkdir()
        v['python_paths'][:0]=[str(T),str(U)]
        v['observer_installers'].append(dict(module='menu_alias_observer'))
        v['environment'].update(VW_UTILIZATION_DIAGNOSTIC='1',VW_UTIL_DISPATCH_DIR=str(d))
    v['menu_parent']=parent
    return write(loc/'version.json',v)
def compact_prediction(sample,summary):
    from normalize import normalize
    ref=j.ref(sample/'region-predictions.json')
    ledger=checked(ref)
    assert ledger['integrity']['passed'] and ledger['pid']==summary['business_pid']
    metadata={r['request_id']:dict(phase=w['phase'],operation=r['operation_id'])for w in summary['workflows']for r in w['business_requests']}
    cell=summary['cell']
    rows=normalize(ledger,metadata,ref['sha256'],cell['app'],cell['case_id'])
    sel=[row for row in rows if row['phase']=='evaluation']
    valid=[r for r in sel if r['prediction'] is not None and r['actual'] is not None]
    assert rows and valid
    assert all(r['forecast_event']<r['native_entry_sequence'] and r['metric']=='native_site_executions' for r in valid)
    coverage=dict(requests=len(metadata),native_rows=len(rows),evaluation_rows=len(sel),valid_evaluation_rows=len(valid),
        unknown_evaluation_rows=len(sel)-len(valid),unknown_reasons=dict(Counter(r['unknown_reason']for r in sel if r['unknown_reason'])))
    data=dict(passed=True,cell=cell,business_pid=ledger['pid'],capture=ref,summary=j.ref(sample/'summary.json'),observations=rows,coverage=coverage)
    norm=sample/'prediction-normalized.json'
    pred.write_new(norm,data)
    return pred.compact_cell(j.ref(norm))
def execute(plan,row,loc):
    validate(plan)
    kind=row['kind'];i=row['i'];name=row['name'];mode=row['mode'];counts=row['counts']
    a=names[i];app=s.cases[i]['app'];p=cap/a;seed=E/a;priv=seed/'private'
    binding=plan['images'][i];db=binding['database']
    rm=(dr.DurationRemote if kind=='external' else image.RestoredRemote)(seed/'owner')
    rm.database=db
    vr=version(kind,loc);v=checked(vr)
    ctx=read(priv/'context.json')
    pr=s.bind(i,'capture')
    cell=dict(arm=arms.get(mode,mode),app=app,case_id=pr.case['case_id'],repeat=row['repeat'],cell_id=name)
    state=verify_selected.SelectedState(seed,lambda sql,params:rm.query(db,sql,params))
    sample=loc/name
    assert not sample.exists()
    verify=[]
    def selected(client,context,phase):
        assert context['root']==ctx['root']
        result=state.verify(phase)
        verify.append(result)
        return result
    pr.verify=selected
    def admin(action,database,path):
        assert action=='analyze' and database==db
        if kind=='e2e' and mode=='off' and row['stage']=='pilot':
            size=rm.query(db,"""SELECT pg_database_size(current_database()) AS database_bytes,
                pg_total_relation_size(oid) AS anchors_total,pg_table_size(oid) AS table_including_toast,
                pg_indexes_size(oid) AS index_bytes,
                CASE WHEN reltoastrelid<>0 THEN pg_total_relation_size(reltoastrelid) ELSE 0 END AS toast_including_its_index
                FROM pg_class WHERE oid='anchors'::regclass""")['rows'][0]
            assert 5*10**9<=int(size['database_bytes'])<=10**10
            write(loc/'size.json',size)
        write(path,dict(action='reuse_image_statistics',image=binding))
    kids=[]
    common=dict(route={'local_port':55436},children=kids,version_plan_ref=vr,configs={m:priv/(m+'.toml')for m in modes},
                auth=read(priv/'auth.json'),context=ctx,admin=admin,counts=counts,cell=cell,check=s.check)
    extra_info={}
    if kind=='util':
        # Only the menu fixture registry is newer than the old 17-mother adapter.
        ut.helpers().selected().load_prepared=lambda folder:(pr,j)
        closure=write(loc/'closure.json',dict(version=vr,files=plan['sources']))
        u=ut.run_cell(rm,seed,vr,sample,db,mode=mode,catalog_ref=j.ref(p/'catalog.json'),source_closure_ref=closure,
            image_reference=binding,counts=counts,cell=cell,request_timeout=120,check=s.check)
        assert u['passed'] and u['cleanup_passed'] and u['complete'], 'Menu copy attribution incomplete'
        extra_info.update(utilization=u['utilization'],complete=u['complete'])
        summary=read(sample/'summary.json')
        verify=u['selected_state'];children=[(c['pid'],c['exit_code'])for c in u['children']]
    else:
        if mode in modes:
            summary=j.run_one_cell(rm,v,pr,sample,db,mode=mode,catalog_ref=j.ref(p/'catalog.json'),**common)
        else:
            directory=N/'analysis/v1'/app/('before' if mode=='sequelize_original' else 'generated')
            expected=read(pr.source_dir/'expected.json')
            def request_body(case,op,context):
                assert case==cell['case_id'] and context==ctx
                return dict(op['body'],target_id=str(UUID(ctx['mapping'][op['target_key']])))
            def compare(case,envelope,op,context):
                assert case==cell['case_id'] and context==ctx
                assert json.dumps(envelope,sort_keys=True)==json.dumps({'reports':[expected[op['op_id']]]},sort_keys=True),op['op_id']
            sys.modules['suite_bridge']=types.SimpleNamespace(request_body=request_body,compare=compare)
            secret=tomllib.loads((priv/'off.toml').read_text())['scale']['jwt']['secret']
            summary=driver.run_one_cell(rm,v,pr,sample,db,arm=mode,app_directory=directory,
                workload=cell['case_id'],jwt_secret=secret,request_timeout=120,server_source=G/'server.js',
                environment={'NODE_PATH':str(T.parent/'visitweave-reformulator-20261211/js/node_modules')},**common)
        children=[(q.pid,q.poll()) for q in kids]
    assert len(children)==3 and all(code==0 for pid,code in children)
    assert len(verify)==2 and all(q['passed'] for q in verify)
    assert summary['passed'] and summary['native_and_physical_oracles_passed'] and not summary['cleanup_errors']
    assert Counter(w['phase']for w in summary['workflows'])==Counter(counts)
    for w in summary['workflows']:
        assert [q['operation_id'] for q in w['business_requests']]==[op['op_id']for op in pr.operations]
        assert all(q['business_oracle_passed'] for q in w['business_requests'])
    if kind=='external':
        transfer=dr.capture(rm,sample/'server-log')
        write(sample/'accounting.json',dict(summary,fig7_view_registry=j.ref(p/'views.json')))
        x=ana.analyze_cell(sample/'accounting.json',transfer['local_path'],sample/'analysis')
        assert x['passed'] and x['server_processing_complete'] and not x['sql_error'] and not x['sql_skipped']
        extra_info['analysis']=j.ref(sample/'analysis/summary.json')
        ack=rm.rpc('ack_duration',expected_sha256=transfer['sha256'])
        assert ack['passed']
        extra_info['transferred']=ack
    if kind=='prediction':
        extra_info['prediction']=compact_prediction(sample,summary)
    if kind=='count':
        extra_info['probe']=j.ref(sample/'demands.jsonl')
        assert (sample/'demands.jsonl').stat().st_size>0
    validate(plan)
    return dict(passed=True,row=row,summary=j.ref(sample/'summary.json'),status=stopped(rm),children=children,verification=verify,**extra_info)
def alarm(*args):raise TimeoutError('Cell watchdog')
if __name__=='__main__':
    os.umask(0o077)
    planfile,index,loc,timeout=sys.argv[1:]
    signal.signal(signal.SIGTERM,alarm);signal.signal(signal.SIGALRM,alarm)
    signal.alarm(int(timeout))
    plan=read(planfile);row=plan['schedule'][int(index)]
    try:
        result=execute(plan,row,Path(loc))
        signal.alarm(0)
        write(Path(loc)/'receipt.json',result)
    except BaseException:
        signal.alarm(0)
        rm=image.RestoredRemote(E/names[row['i']]/'owner')
        write(Path(loc)/'cleanup.json',rm.rpc('stop'))
        raise
