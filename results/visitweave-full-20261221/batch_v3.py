"""One serial controller. Only sealed, hash-verified new cells are released."""
import csv,json,os,signal,sys,shutil,time,subprocess,statistics,fcntl,traceback
from pathlib import Path
from collections import Counter
Z=Path(__file__).resolve().parent
W=Z.parents[1]; M=W/'project-notes/measurements'; H=M/Z.name
B=Z.parent/'visitweave-large-db-study-20261216'; S=M/B.name
D=Z.parent/'visitweave-singleton-regions-20261218'; RT=H/'snapshot'
sys.path[:0]=[str(Z),str(B),str(D),str(Z.parent/'visitweave-db-volume-images-20261216')]
from seed_case_v2 import ref,write,MOTHERS
from fresh import CleanRemote, NAME
import observe_readonly as runner,roll,extract_jobs
REV='dd5985001e852ffa4cb39d0e43b1916ba4f5be2f'
if not __debug__:raise RuntimeError('Requires assertions')
def read(p):return json.loads(Path(p).read_bytes())
def check(r):
    assert ref(r['path'])==r,r['path']
    return read(r['path'])
def freeze():
    assert subprocess.check_output(['git','-C',str(W/'jac-ttg'),'rev-parse','HEAD'],text=True).strip()==REV
    srcs=read(RT/'files.json')
    for f in srcs:
        p=Path(f['path']);rel=p.relative_to(RT/'jac')
        data=(W/'jac-ttg/jac'/rel).read_bytes()
        for name,edits in [('ttg_access_plan.py',[('limit = min(2048, self.state.max_length','limit = min(16384, self.state.max_length')]),('ttg_recursive_call_sql.py',[('candidate LIMIT 2049','candidate LIMIT 16385'),('cardinality(next.ids)<=2048','cardinality(next.ids)<=16384')])]:
            if p.name==name:
                for a,b in edits:
                    assert data.count(a.encode())==1
                    data=data.replace(a.encode(),b.encode())
        assert data==p.read_bytes() and ref(p)==f,p
    assert len(srcs)==2306
    sizes=list(csv.DictReader(open(H/'workloads.csv')))
    assert len(sizes)==21 and len({r['database_id'] for r in sizes})==19
    assert all(5e9<=int(r['database_bytes'])<=10e9 for r in sizes)
    items=[]
    for app in MOTHERS:
        for stage in ['pilot','main']:
            parent,=S.glob(f'{app}-{stage}-*/plan.json')
            if app=='erpnext_cost_rollup':parent=H/'erp'/(stage+'.json')
            plan=read(parent);im=plan['image']
            assert im['app']==app and int(im['restored_bytes'])==int(next(r['database_bytes'] for r in sizes if r['app']==app))
            assert len(plan['cells'])==(4 if stage=='pilot' else 12)
            items.extend(dict(key=f'{app}-{stage}-{r["ordinal"]:02}',app=app,parent=ref(parent),cell=r,stage=stage) for r in plan['cells'])
    return dict(commit=REV,snapshot=ref(RT/'files.json'),workloads=ref(H/'workloads.csv'),items=items,
        sources=[ref(x) for x in [Z/'runtime_check.py',Z/'probe_abl.py',Z/'bg_prepared.py',Z/'fresh.py',Z/'roll.py',D/'extract_jobs.py',D/'observe_readonly.py',Path(__file__)]])
def adapt(v):
    v['environment'].update(JAC_QUERY_CACHE='1',JAC_QUERY_CACHE_BY_ORIGIN='0',TREAT='unnamed',VW_DIAG='both',EXCLUSION='local')
    for k,path in [('TMPDIR',H/'cache-tmp'),('TTG_RUNTIME_SOURCE',RT),('TTG_RUNTIME_CACHE',H/'cache-runtime'),('TTG_CACHE_DIR',H/'cache-compiler')]:
        v['environment'][k]=str(path)
    v.update(runtime_source_commit='dd5985001e852ffa4cb39d0e43b1916ba4f5be2f',runtime_worktree='unnamed protocol prototype and capacity 16384, exact files in source_freeze',visitweave_commit=REV,source_freeze=ref(RT/'files.json'))
    v['python_paths']=[str(Z),*[p for p in v['python_paths']if p!=str(Z)]];v['observer_installers'].append(dict(module='runtime_check'))
    return v
def record(sample,s):
    assert s['passed'] and s['native_and_physical_oracles_passed'] and not s['cleanup_errors'] and s['mechanism']['passed']
    assert read(sample/'loaded-runtime.json')=={str(p):ref(p)['sha256'] for p in (RT/'jac/jaclang/runtime'/n for n in ['ttg_access_plan.py','ttg_recursive_call_runtime.py'])}
    metric={r['request']:r for r in s['business_request_metrics']}
    evidence=s['block_evidence'];assert ref(evidence['path'])==evidence
    ev=extract_jobs.project(Path(evidence['path']).read_bytes())
    out=[]
    for w in s['workflows']:
        ops=[]
        for q in w['business_requests']:
            assert q['business_oracle_passed'] and q['post_response_drain']['pending']==0
            rid=q['request_id'];m=metric[rid];roles=[r for r in s['request_role_counts'] if r['request_id']==rid]
            fg,bg=[sum(r['counts']['Ready'] for r in roles if r['role']==k) for k in ('foreground','background_prefetch')]
            assert fg+bg==m['actual_Ready_cycles']
            scopes=[r['counts'] for r in s['mechanism']['scopes'] if r['request_id']==rid]
            if s['runtime_policy_mode']!='off':assert all(c['block_wait_enabled'] for c in scopes)
            else: assert bg==0
            counts=Counter()
            for c in scopes:counts.update({k:v for k,v in c.items() if isinstance(v,(float,int))})
            jobs=Counter((e[3],e[5]) for e in ev if e[0]==rid)
            ops.append(dict(rid=rid,operation=q['operation_id'],http_ms=q['http_ms'],drain_ms=q['post_response_drain_wall_ms'],
                fg=fg,bg=bg,sent=m['SQL_observed_sent'],roles=roles,counts=counts,tagged=jobs['started',True],
                block_only=sum(e[0]==rid and e[3]=='started' and e[4] and not e[5] for e in ev),cancelled=jobs['cancelled',True]+jobs['cancelled',False]))
        assert abs(sum(r['http_ms'] for r in ops)-w['total_http_ms'])<1e-6
        out.append(dict(phase=w['phase'],http_ms=w['total_http_ms'],operations=ops))
    return out
def alarm(*_): raise TimeoutError('cell watchdog')
def cell(seq,idx,work):
    row=seq['items'][idx];app=row['app'];c=row['cell']
    plan=check(row['parent']);seed=Path(plan['image']['seed'])
    ver=read(seed/'version.json');orig=ver['environment']['TTG_RUNTIME_SOURCE']
    plan.update(output=str(work),parent_plan=row['parent'],version=write(work/'version.json',adapt(ver)),runtime_binding=seq['snapshot'],
        local_free_floor_bytes=300*1024**2,cell_evidence_cap_bytes=900*1024**2,batch_evidence_cap_bytes=900*1024**2)
    plan['sources']=[s for s in plan['sources'] if not s['path'].startswith(orig+'/')]+check(seq['snapshot'])+[plan['version']]+seq['sources']
    if row['stage']=='main':
        pilots=[read(H/'accepted'/f'{app}-pilot-{i:02}.json') for i in range(4)]
        assert all(p['passed'] for p in pilots)
        plan['pilot']=[ref(H/'accepted'/f'{app}-pilot-{i:02}.json') for i in range(4)]
        plan['cell_timeout_s']=max(600,int(4*max(p['seconds'] for p in pilots)))
        plan['request_timeout_s']=plan['cell_timeout_s']//4
    if app in ('openfga_check','jdrive'):
        runner.RestoredRemote=CleanRemote
        plan['clean_restore']=NAME
        assert json.loads((H/f'restore-{app}.log').read_text().splitlines()[-1])['passed']
    remote=runner.RestoredRemote(plan['image']['owner'])
    st=remote.rpc('status',record=False)
    assert st['pg_status']==3 and not st['pidfile_exists']
    write(work/'initial-status.json',st)
    planref=write(work/'plan.json',plan)
    signal.signal(signal.SIGALRM,alarm);signal.alarm(plan['cell_timeout_s'])
    rec=runner.run_cell(work/'plan.json',c['ordinal'])
    signal.alarm(0)
    assert rec['passed']
    sample=work/c['cell_id']
    s=check(rec['summary']);assert Counter(w['phase'] for w in s['workflows'])==Counter(plan['counts'])
    assert s['mode']==c['mode']
    assert s['runtime_policy_mode']==('adaptive' if c['mode']=='adaptive-one' else c['mode'])
    assert s['estimator']==('constant_one' if c['mode']=='adaptive-one' else 'learned')
    data=record(sample,s)
    for f in plan['sources']:assert f==ref(f['path']),f['path']
    write(work/'index-final.json',dict(passed=True,app=app,plan=planref,source_after_passed=True,stopped=rec['status'],
            completed=[dict(cell=c,receipt=ref(sample/'cell-receipt.json'),summary=rec['summary'])]))
    write(work/'metrics.json',dict(item=row,workflows=data,seconds=rec['finished']-rec['started'],summary=rec['summary']))
def disk():
    return shutil.disk_usage(H).free
def stamp(d,event,**args):
    with (d/'events.jsonl').open('a') as f:
        print(json.dumps(dict(ts=time.time(),event=event,**args)),file=f,flush=True);os.fsync(f.fileno())
def supervise(d,cmd,work):
    from readonly_batch import process_memory
    assert disk()>1150*2**20 and process_memory(os.getpid())['mem_available_bytes']>7*2**30
    with (d/'cell.log').open('xb') as log:
        p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        stamp(d,'started',command=cmd,pid=p.pid)
        t=time.monotonic();error=None
        while p.poll() is None:
            try:
                root=process_memory(p.pid)
                family=root['processes']
                rss=root['sum_rss_bytes']
                used=sum(z.stat().st_size for z in work.rglob('*') if z.is_file())
                free=disk();mem=root['mem_available_bytes']
                stamp(d,'sample',rss=rss,used=used,free=free,mem=mem,pids=[x['pid'] for x in family],cpu=int(Path(f'/proc/{p.pid}/stat').read_text().split()[13]))
                if used>900*2**20 or free<300*2**20 or mem<2*2**30 or rss>5*2**30 or time.monotonic()-t>1800:
                    error='capacity or watchdog';p.terminate();break
            except (ProcessLookupError,FileNotFoundError):pass
            try:p.wait(timeout=2)
            except subprocess.TimeoutExpired:pass
        code=p.wait(timeout=240)
        stamp(d,'exit',code=code,error=error)
        assert code==0 and not error,(code,error,d)
def run(seq,slug,limit):
    lock=(H/'controller.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for name in ['scratch','accepted','jobs']:(H/name).mkdir(exist_ok=True)
    for i,row in enumerate(seq['items'][:limit]):
        key=row['key'];end=H/'accepted'/(key+'.json')
        if end.exists():
            prev=read(end);assert prev['passed'] and prev['item']==row and check(prev['archive'])['passed']
            continue
        step=key+'-'+slug
        d=H/'jobs'/step;work=H/'scratch'/step;d.mkdir();work.mkdir()
        print(time.ctime(),'begin',i,key,flush=True)
        cmd=[sys.executable,'-B',__file__,'cell',str(i),str(work)]
        supervise(d,cmd,work)
        compact=read(work/'metrics.json')
        proof=roll.archive(work/'index-final.json',d/'archive',release=True)
        stamp(d,'verified',sha=proof['sha256'])
        write(end,dict(**compact,passed=True,archive=ref(d/'archive/verified.json'),command=cmd,log=ref(d/'events.jsonl')))
        print(time.ctime(),'accepted',i+1,key,'free',disk(),flush=True)
    print('stage completed',limit,flush=True)
if __name__=='__main__':
    os.umask(0o077)
    path=H/'e2e17-v4.json'
    if sys.argv[1]=='plan':
        print(write(path,freeze()))
    else:
        seq=read(path)
        for f in seq['sources']:assert ref(f['path'])==f
        if sys.argv[1]=='cell':cell(seq,int(sys.argv[2]),Path(sys.argv[3]))
        elif sys.argv[1]=='run':run(seq,sys.argv[2],int(sys.argv[3]))
