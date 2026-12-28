"""New serial diagnostics and RW plans. Use the same immutable images and workload inputs."""
from batch_v3 import *
import corrected,menu_current,combined_shapes
import gzip,importlib.util,types
from seed_case_v2 import DEEP
DIA=Z.parent/'visitweave-large-db-diagnostics-20261216'
U=Z.parent/'visitweave-large-db-utilization-20261216'
RC=Z.parent/'visitweave-large-db-rw-counts-20261216'
RW=Z.parent/'visitweave-large-db-rw-20261216'
L=Z.parent/'visitweave-large-db-external-20261216'
F=Z.parent/'visitweave-large-db-fig7-20261216'
T=Z.parent/'visitweave-menu-large-20261218'
G=Z.parent/'visitweave-graph-counts-20261218'
RWAPPS={'jdrive_rw':'jdrive','openfga_rw':'openfga_check'}
REPEAT=dict(cold=1,warmup=2,evaluation=8)
def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def add(path):sys.path.insert(0,str(path))
def schedule():
    jobs=[]
    def put(kind,app,stage,row,parent,**more):
        m=row.get('mode',row.get('arm'))
        key=f'{kind}-{app}-{stage}-{row["repeat"]}-{m}'
        jobs.append(dict(key=key,app=app,kind=kind,stage=stage,mode=m,cell=row,parent=ref(parent),**more))
    for n,kind in [('counts-final17-carry-v1','counts'),('prediction-final9-v2','prediction'),('utilization-readonly204-rolling-v1','util'),('rw-current-session-20261218/counts','counts'),('utilization-rw-current-v1','util')]:
        p=S/n/'plan.json';plan=read(p)
        for c in plan['cells']:
            if c['app'].endswith('_rw')!=('rw-' in n):continue
            row=dict(c)
            if kind=='counts':row.update(ready=True,status='ready',reason=None)
            b=plan['bindings'][c['cell_id'] if kind=='util' else c['binding']]
            if c['app']==corrected.APP:b=corrected.update_bindings(b,kind)
            if kind=='util' and c['repeat']==0:put(kind,c['app'],'pilot',row,p,binding=b)
            put(kind,c['app'],'main',row,p,binding=b)
    for app in RWAPPS:
        for stage in ['pilot','main']:
            p=S/f'rw-current-session-20261218/{app}-{stage}/plan.json'
            for c in read(p)['cells']:put('e2e',app,stage,c,p)
    for app in [*MOTHERS,*RWAPPS]:
        if app in DEEP:
            p=M/'visitweave-large-db-fig7-20261216/deep-original30-v5/apps'/app/'plan.json'
            for rep in range(3):put('deep-js',app,'main',dict(app=app,repeat=rep,arm='sequelize_original'),p)
            continue
        for stage in ['pilot','main']:
            if app=='jdrive' and stage=='pilot':p=M/L.name/'jdrive-pilot-v2/plan.json'
            else:p,=(M/L.name).glob(f'*/{app}-{stage}/plan.json')
            for c in read(p)['cells']:put('external',app,stage,c,p)
    p=H/'menus/plan.json'
    for c in read(p)['schedule']:
        app=['typo3_menu','contao_navigation'][c['i']]
        assert ('typo3_menu' if c['i']==0 else 'departments') in c['name']
        put('counts' if c['kind']=='count' else c['kind'],app,c['stage'],c,p,menu=True)
    # No read-only phase on either mother after any RW task.
    order=['e2e','counts','prediction','external','deep-js','util']
    jobs.sort(key=lambda x:(x['app'] in RWAPPS,order.index(x['kind']),x['app'],x['stage']=='main'))
    assert len({x['key'] for x in jobs})==len(jobs)
    counts=Counter(x['kind'] for x in jobs if x['stage']=='main')
    assert counts==dict(e2e=48,counts=42,prediction=15,external=198,**{'deep-js':30},util=252),counts
    return jobs
def mount(app,image):
    if app in ('jdrive','openfga_check'):
        import diagnostic_fresh as diag
        receipt=json.loads((H/f'diagnostic-restore-{app}.log').read_text().splitlines()[-1])
        assert receipt['passed'] and Path(receipt['destination']).name==diag.NAME
        assert receipt['archive']==read(image['image'])['archive']
        return diag.CleanRemote(image['owner'])
    return (CleanRemote if RWAPPS.get(app,app) in ['jdrive','openfga_check'] else runner.RestoredRemote)(image['owner'])
def rebind(files,old,extra):
    return corrected.replace_refs([f for f in files if not f['path'].startswith(old+'/')])+read(RT/'files.json')+extra
def verify(files):
    for f in files:assert ref(f['path'])==f,f['path']
def diagnostics(item,work,extra):
    c=item['cell'];app=item['app'];k=item['kind'];b=item['binding'];util=k=='util'
    image=b['image'];rm=mount(app,image);sample=work/c['cell_id']
    ver=check(b['version_reference'] if util else b['version'])
    old=ver['environment']['TTG_RUNTIME_SOURCE']
    if util:
        add(U)
        drv=module(U/'driver.py','util_full')
        dispatch=work/'dispatch';dispatch.mkdir()
        ver['environment']['VW_UTIL_DISPATCH_DIR']=str(dispatch)
    else:
        drv=module((RC if app in RWAPPS else DIA)/'adapter.py','diag_full')
    ver=adapt(ver,item["mode"])
    if util:
        # Observe the final worker functions, including combined transport and lazy loads.
        ins=ver['observer_installers']
        assert [r['module'] for r in ins].count('http_install')==1
        http=ins.pop(next(i for i,r in enumerate(ins) if r['module']=='http_install'))
        ins.extend([dict(module='util_joined'),http])
        if app=='jdrive_rw':
            ver['python_paths'].insert(0,str(Z))
            ins[-1]=dict(module='inline_demands')
    vr=write(work/'version.json',ver)
    closure=check(b['source_closure_ref'] if util else b['source_closure'])
    closure.update(version=vr,files=rebind(closure['files'],old,extra+[vr]),runtime_binding=ref(RT/'files.json'))
    cr=write(work/'closure.json',closure)
    cat=b['catalog_ref'] if util else b['catalog'];check(cat)
    kwargs=dict(mode=c['mode'],catalog_ref=cat,source_closure_ref=cr,cell=c,request_timeout=300)
    if util:
        counts=REPEAT if item['stage']=='main' else dict(cold=1,warmup=0,evaluation=1)
        rec=drv.run_cell(rm,image['seed'],vr,sample,image['database'],image_reference=image,counts=counts,
            prepared_ref=b.get('prepared_ref'),app=app,**kwargs)
    elif app in RWAPPS:
        rec=drv.run_cell(rm,image,app,b['prepared'],vr,sample,source_reuse_receipt_ref=b['source_reuse'],**kwargs)
    else:
        rec=drv.run_cell(rm,image['seed'],vr,sample,image['database'],image_reference=image,kind=k,
                         source_reuse_receipt_ref=b['source_reuse'],**kwargs)
    if util:rec['summary']=ref(sample/'summary.json')
    verify(closure['files'])
    rec['source_after_passed']=True
    return rec,image
def rw(item,work,extra):
    add(RW)
    drv=module(RW/'measure_readonly.py','full_rw')
    drv.RestoredRemote=CleanRemote
    p=check(item['parent']);v=check(p['version']);old=v['environment']['TTG_RUNTIME_SOURCE']
    p['version']=write(work/'version.json',adapt(v,item['mode']))
    p.update(output=str(work),sources=rebind(p['sources'],old,extra+[p['version']]),runtime_binding=ref(RT/'files.json'))
    pr=write(work/'rw-plan.json',p)
    rec=drv.run_cell(pr['path'],item['cell']['ordinal'])
    assert rec['commit_boundary_verified'] and rec['performance_eligible']
    return rec,p['image']
def duration(dr,item,work):
    """Only this invocation writes its own PG log. Never clear the shared startup log."""
    code=dr.agent_source()
    assert code.count("'restore-data-v1'")==1 and "'startup.log'" in code
    if RWAPPS.get(item['app'],item['app']) in ['openfga_check','jdrive']:
        code=code.replace("'restore-data-v1'",repr(NAME))
    logfile='duration-dec28a-'+work.name+'.log'
    assert logfile.replace('.','').replace('-','').replace('_','').isalnum()
    code=code.replace("'startup.log'",repr(logfile))
    write(work/'duration.json',dict(source=ref(dr.__file__),sha256=__import__('hashlib').sha256(code.encode()).hexdigest(),log=logfile))
    dr.agent_source=lambda:code
def external(item,work,extra):
    add(L)
    import external_dispatch_v3
    bridge=external_dispatch_v3.bootstrap()
    combined_shapes.attach_external(bridge)
    import duration_remote as dr,diagnostic_version as dv,six_measure as sm
    duration(dr,item,work)
    p=check(item['parent']);v=check(p['version'])
    if item['app']==corrected.APP:p=corrected.refresh(p,item['stage'])
    parent=check(v['external_dbtime_diagnostic']['parent'])
    old=parent['environment']['TTG_RUNTIME_SOURCE']
    assert v['environment']['TTG_RUNTIME_SOURCE']==old
    vr=write(work/'parent-version.json',adapt(parent,item["mode"]))
    ver=dv.prepare(vr,work/'instrumented.json',H/'external')
    v=check(ver);v['environment'].update(TTG_RUNTIME_CACHE=str(H/'cache-runtime'),TTG_CACHE_DIR=str(H/'cache-compiler'))
    ver=write(work/'version.json',v);dv.validate(v)
    p.update(output=str(work),version=ver,sources=rebind(p['sources'],old,extra+[vr,ver]))
    pr=write(work/'instrumented-plan.json',p)
    rec=sm.run(pr['path'],item['cell']['ordinal'])
    from diagnostic_gate import require_join
    assert require_join(rec)
    assert rec['passed'] and rec['diagnostic_join_passed']
    rec['status']=dr.DurationRemote(p['image']['owner']).rpc('status',record=False)
    return rec,p['image']
def deep(item,work):
    add(F)
    import deep_original_v3 as drv
    app=item['app'];op=next(S.glob(app+'-main-*/plan.json'));im=read(op)['image']
    args=types.SimpleNamespace(app=app,repeat=item['cell']['repeat'],seed=im['seed'],owner=im['owner'],database=im['database'],
          timeout=300,execute=True,output=str(work/'deep'))
    result=drv.run(args)
    assert result['passed'] and result['node_source_after_passed']
    return result,im
def menus(item,work,extra):
    add(T)
    c=item['cell'];kind=c['kind'];plan=check(item['parent'])
    if kind=='util' and c['mode'] in ('adaptive','adaptive-one'):
        import measure_alias as m
        assert c in m.schedule()
        assert c in plan['schedule']
    else:
        import measure as m
    menu_current.bind(m)
    def validate_frozen(tag):
        # The Dec20 snapshot stores the list directly, not under a files key.
        assert tag=='capture'
        manifest=adapt(read(m.s.D/tag/'version.json'),item['mode'])['source_freeze']
        assert manifest==ref(RT/'files.json')
        files=check(manifest)
        if isinstance(files,dict):files=files['files']
        assert len(files)==2307
        verify(files)
    m.s.validate=validate_frozen
    def check_menu():
        validate_frozen('capture')
        dbsrc=read(H/'menus/large-binding.json')
        check(dbsrc['original'])
        verify(dbsrc['sources'])
        m.s.check()
    m.check=check_menu
    # Single-cell rolling storage replaces the earlier all-cells-at-once staging.
    def floor():
        assert disk()>300*2**20
    m.s.check=floor
    if kind=='external':
        combined_shapes.attach(m.ana)
        duration(m.dr,item,work)
    def version(k,loc):
        vr=ref(m.cap/'version.json')
        v=adapt(check(vr),item["mode"])
        if k=='count':
            v['python_paths'].append(str(T));v['observer_installers'].append(dict(module='menu_projection_probe'))
        elif k=='prediction':
            v['python_paths'].insert(0,str(m.A));v['observer_installers'].append(dict(module='current_prediction_installer'))
        elif k=='util':
            d=loc/'dispatch';d.mkdir()
            v['observer_installers'].append(dict(module='terminal_observer'))
            alias=c['mode'] in ('adaptive','adaptive-one')
            v['python_paths'][:0]=[str(T),str(U)] if alias else [str(U)]
            v['observer_installers'].append(dict(module='util_joined'))
            v['observer_installers'].append(dict(module='menu_alias_observer' if alias else 'http_install'))
            v['environment'].update(VW_UTILIZATION_DIAGNOSTIC='1',VW_UTIL_DISPATCH_DIR=str(d))
        v['menu_parent']=vr
        return write(loc/'version.json',v)
    m.version=version
    plan['sources']+=extra
    rec=m.execute(plan,c,work)
    rec['children']=[dict(pid=pid,exit_code=code) for pid,code in rec['children']]
    return rec,dict(plan['images'][c['i']],app=item['app'])
def project_count(item,rec,s,work):
    add(G)
    import graph_current as graph
    if item.get('menu'):
        w,=s['workflows']; ids=[q['request_id'] for q in w['business_requests']]
        p=graph.checked(rec['probe']);seq=[]
        for event in map(json.loads,p.open()):
            assert event['pid']==s['business_pid']
            i=ids.index(event['request'])
            seq.append([i,i,None,*event['site'][1:],event['seam'],event['origin_ids']])
        cat=s['catalog'];source=dict(summary=rec['summary']['sha256'],trace=rec['probe']['sha256'])
        vector=None
    else:
        link=write(work/'graph-ref.json',dict(passed=True,summary=rec['summary'],source_after_passed=rec['source_after_passed']))
        seq,cat,source=graph.ordinary(link,s);vector=s['native_access_vector_sha256']
    return dict(seq=seq,vector=vector,source=source,catalog=cat['sha256'],plan=graph.compile_sites(check(cat),seq))
def compact(item,rec,work):
    kind=item['kind'];out=dict(item={k:v for k,v in item.items() if k!='binding'},summary=rec['summary'])
    s=check(rec['summary']);assert s['passed'] and s['native_and_physical_oracles_passed']
    sample=Path(rec['summary']['path']).parent
    if kind=='e2e':out['workflows']=record(sample,s)
    elif kind=='counts':out['graph']=project_count(item,rec,s,work)
    elif kind=='prediction':out['prediction']=rec['prediction']
    elif kind=='util':
        u=check(rec['utilization'])
        assert not any('observer_error' in row['unknown_reasons'] for row in u['business_workflows']), 'Observer error'
        if item.get('menu'):
            path=sample/'terminal-reads.jsonl'
            probes=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
            ids={q['request_id']:w['phase'] for w in s['workflows'] for q in w['business_requests']}
            assert all(x['request'] in ids for x in probes)
            out['terminal_sets']=[dict(phase=ids[x['request']],**x) for x in probes]
        out.update(complete=rec['complete'],usage=u['business_workflows'])
    elif kind=='external':
        a=check(rec.get('analysis') or rec['diagnostic'])
        out['times']=a.get('business_phases') or a['phases']
        out['classified']=a['fig7_complete']
        ev=out['times']['evaluation']
        assert ev['server_processing_complete']
        t=ev['totals']
        assert not t['sql_error'] and not t['sql_skipped'] and t['sql_sent']==t['sql_completed']
    elif kind=='deep-js':
        import extract_phases_v3 as reduce,classify
        import js_wire;rows=js_wire.reduce_js(s,rec["summary"])
        out['exchanges']=classify.classify(rows,read(classify.SCALE/'fig7-view-registry-v1.json')['views'])
        assert out['exchanges']['passed']
    return out
def capture(seq,i,work):
    item=seq['items'][i];k=item['kind'];app=item['app'];extra=seq['sources']
    if app in RWAPPS:os.environ['VW28_RW']='1'
    else:assert 'VW28_RW' not in os.environ
    if k=='external' and RWAPPS.get(app,app) in ('jdrive','openfga_check'):
        global NAME
        from protocol_fresh import NAME
        a=RWAPPS.get(app,app)
        r=json.loads((H/f'protocol-restore-{a}.log').read_text().splitlines()[-1])
        assert r['passed'] and Path(r['destination']).name==NAME
    verify(extra+[item['parent']])
    os.umask(0o077)
    signal.signal(signal.SIGALRM,alarm);signal.alarm(1200)
    if item.get('menu'):rec,im=menus(item,work,extra)
    elif k in ('counts','prediction','util'):rec,im=diagnostics(item,work,extra)
    elif k=='e2e':rec,im=rw(item,work,extra)
    elif k=='external':rec,im=external(item,work,extra)
    elif k=='deep-js':rec,im=deep(item,work)
    else:raise ValueError(item)
    signal.alarm(0)
    # The original logical-counts server selects only background_observer and
    # server_capture, ignoring all timing installers. It never yields latency data.
    logical_only=k=='counts' and not item.get('menu')
    if not logical_only and item['mode'] not in ('sequelize_original','reformulator'):
        from binding import verify_business
        verify_business(work,item['mode'])
        overlay,=work.rglob('e2e-overlay.json')
        meta=read(overlay)
        assert meta['keys'] and not meta['shape'] and meta['hashes']=={m:ref(Z/(m+'.py'))['sha256'] for m in ('key_shape','reuse_rows')}
        proofs=list(work.rglob('skip-proof.json'))
        assert len(proofs)==int(item['mode'] in ('base','jac-base-wait'))
        if proofs:assert read(proofs[0])['sha']==ref(Z/'native_checkpoint.py')['sha256']
    assert rec['passed'] and all(c['exit_code']==0 for c in rec['children'])
    assert rec['status']['pg_status']==3 and not rec['status']['pidfile_exists']
    verify(extra)
    proof=write(work/'closed.json',rec)
    plan=write(work/'archive-plan.json',dict(image=im,output=str(work),item=item))
    write(work/'index-final.json',dict(passed=True,source_after_passed=True,app=im['app'],plan=plan,stopped=rec['status'],completed=[dict(receipt=proof)]))
    write(work/'compact.json',compact(item,rec,work))
def build():
    items=schedule()
    srcs=[Path(__file__),Z/'util_joined.py',Z/'inline_demands.py',Z/'combined_shapes.py',H/'menus/large-binding.json',Z/'corrected.py',Z/'menu_current.py',Z/'graph_current.py',Z/'js_wire.py',Z/'batch_v3.py',Z/'roll.py',*SOURCES,Z/'fresh.py',*G.glob('*.py'),*T.glob('*.py'),*U.glob('*.py'),*L.glob('*.py'),*RW.glob('*.py'),*RC.glob('*.py'),*DIA.glob('*.py'),*F.glob('*.py')]
    return dict(commit=REV,items=items,sources=[ref(p) for p in sorted(set(srcs))],workloads=ref(H/'workloads.csv'),runtime=ref(RT/'files.json'))
def run_next(schedule_path,slug,limit):
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    jobs=(['external','deep-js'],['e2e'],['counts','prediction','util'])[int(sys.argv[5])]
    if 'counts' in jobs:assert len(list((H/'accepted').glob('*.json')))==272
    STAGE.mkdir(exist_ok=True,mode=0o700)
    seq=read(schedule_path);verify(seq['sources'])
    out=H/'other-v2';out.mkdir(exist_ok=True)
    for i,item in enumerate(seq['items'][:limit]):
        if item['kind'] not in jobs:continue
        key=item['key'];target=out/(key+'.json.gz')
        if target.exists():
            prev=json.loads(gzip.decompress(target.read_bytes()))
            assert prev['item']=={k:v for k,v in item.items() if k!='binding'} and check(prev['archive'])['passed']
            continue

        d=H/'jobs'/(key+'-'+slug);d.mkdir()
        work=STAGE/d.name;work.mkdir()
        print(time.ctime(),'begin',i,key,flush=True)
        cmd=[sys.executable,'-B',__file__,'cell',str(schedule_path),str(i),str(work)]
        supervise(d,cmd,work)
        compact_row=read(work/'compact.json')
        proof=roll.archive(work/'index-final.json',d/'archive',release=True)
        stamp(d,'verified',sha=proof['sha256'])
        with gzip.open(target,'xb',compresslevel=3) as f:
            f.write(json.dumps(dict(**compact_row,passed=True,archive=ref(d/'archive/verified.json'),command=cmd,log=ref(d/'events.jsonl')),allow_nan=False,separators=(',',':')).encode())
        print(time.ctime(),'accepted',i+1,key,'free',disk(),flush=True)
    print('stage completed',jobs,flush=True)
if __name__=='__main__':
    os.umask(0o077)
    cmd,src=sys.argv[1:3];path=Path(src)
    assert path==H/'remaining-v5.json'
    binding=read(H/'diagnostic-bind.json')
    verify(binding['sources'])
    if cmd=='cell':
        plan=read(path)
        assert plan['items'][int(sys.argv[3])]['kind'] in ('counts','prediction','util')
        plan['sources']=plan['sources']+binding['sources']
        capture(plan,int(sys.argv[3]),Path(sys.argv[4]))
    elif cmd=='run':run_next(path,sys.argv[3],int(sys.argv[4]))

