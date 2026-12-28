"""Fresh supplemental observations on sealed inputs. One cell at a time; preserve whole captures."""
from pathlib import Path
import json,time,os,sys,shutil,subprocess,signal,fcntl,gzip,hashlib
from binding import RT,SOURCES,bind
from survey import s,get,sha
Z=Path(__file__).resolve().parent
R=Z.parents[1]
H=R/'project-notes/measurements'/Z.name
O=H/'supplement'
V=Z.parent/'visitweave-large-db-supplemental-20261216'
RAM=Path('/dev/shm/visitweave-full-20261228-supp')
sys.path.insert(0,str(V))
from support import ref,write,load,dependencies,unchanged
def read(p):return json.loads(Path(p).read_bytes())
def status(**kw):
    entry=dict(wall=time.time(),controller=os.getpid(),**kw)
    with (O/'supervision.jsonl').open('a')as f:
        print(json.dumps(entry),file=f,flush=True);os.fsync(f.fileno())
    if 'sample' not in kw: print(time.ctime(),kw,flush=True)
def slim(v):
    from collections import Counter
    selected=[dict(c) for c in v['cells'] if c['layer']=='two_dbtime_log_on' and c['arm']!='jac-base-wait']
    reps=1 if v['stage']=='pilot' else 3
    arms=['sequelize_original','reformulator','jac-off','jac-adaptive-wait','jac-adaptive-one-wait']
    assert Counter((c['repeat'],c['arm']) for c in selected)==Counter((r,a) for r in range(reps) for a in arms)
    for i,c in enumerate(selected):c.update(ordinal=i)
    v.update(cells=selected,expected_cells=len(selected))
    if reps==3:v['counts']=dict(cold=1,warmup=2,evaluation=3)
    return v
def plan():
    assert s['passed'] and s['source_after_passed']
    O.mkdir()
    (O/'closed').mkdir();(O/'jobs').mkdir()
    rows=[]
    programs=[Z/f for f in ('supp.py','survey.py','supp_roll.py','supp_fresh.py','combined_shapes.py')]
    sources=[ref(p)for p in programs+SOURCES]+[ref(RT/'files.json')]
    for i,c in enumerate(s['completed'][:33]):
        ix=get(c['index']);v=get(ix['plan']);a=c['entry']
        assert ix['passed'] and not v.get('reuse_required')
        assert v['expected_cells']==len(v['cells'])==a['expected_cells']
        assert all(v[k]==a[k] for k in ('app','stage','dimension','point'))
        assert all(sha(f['path'])==f['sha256']for f in v['sources'])
        assert v['counts']==(dict(cold=1,warmup=0,evaluation=1)if i<9 else dict(cold=1,warmup=2,evaluation=8))
        assert all(not x.get('outcome')for x in v['cells'])
        v=slim(v)
        rows.append(dict(ordinal=i,key=a['key'],parent=ix['plan'],cells=len(v['cells']),stage=v['stage']))
    assert sum(x['cells']for x in rows[:9])==45 and sum(x['cells']for x in rows[9:])==360
    write(O/'schedule-v2.json',dict(points=rows,sources=sources,reference_only=[x['entry']['key']for x in s['completed'][33:]]))
    print('source-plan',len(rows))
def adapt(v,cache):
    return bind(v,cache)
def bind_point(row):
    import measurement_bridge as b
    v=slim(get(row['parent']));p=O/row['key'];p.mkdir(exist_ok=True);assert not (p/'binding.json').exists()
    binding=b.bind(v['image'],v['seed'],v['app'],p/'binding')
    assert binding['proof']==get(v['context_proof']) and binding['prepared'].public_metadata()==get(v['prepared'])
    v['context_proof']=ref(p/'binding/context-proof.json')
    old=get(v['versions']['two_dbtime_log_on'])['environment']['TTG_RUNTIME_SOURCE']
    parent=adapt(read(Path(v['seed'])/'version.json'),O/'cache')
    src=write(p/'parent.json',parent)
    for layer in v['versions']:
        if layer=='two_dbtime_log_on':
            dv=load('_supplemental_diagnostic_version',b.EXT/'diagnostic_version.py')
            r=dv.prepare(src,p/'dbtime.json',O/'diagnostic-cache')
            dv.validate(get(r));v['versions'][layer]=r
        else:v['versions'][layer]=src
    v['catalog']=binding['jac'].compile_catalog(binding['prepared'],parent,p/'catalog.json',timeout=600)
    assert get(v['catalog'])['passed']
    v['sources']=[r for r in v['sources'] if not r['path'].startswith(old+'/')]+read(RT/'files.json')+read(O/'schedule-v2.json')['sources']+[v['catalog'],src,v['context_proof'],*v['versions'].values()]
    assert unchanged(v['sources'])
    v.update(previous_image_provenance=ref(Path(v['image']['image'])),reexecution_input=row['parent'],output=None,pilot=None)
    if v['stage']=='main':
        pilot=next(x for x in read(O/'schedule-v2.json')['points'][:9] if x['key'].startswith(v['app']+'-'+v['dimension']+'-'))
        receipt=O/'closed'/(pilot['key']+'.json')
        pilot_ms=read(receipt)
        assert pilot_ms['passed'] and len(pilot_ms['cells'])==pilot['cells']
        v['pilot']=ref(receipt)
        v['cell_timeout_s']=max(v['cell_timeout_s'],int(max(x['elapsed'] for x in pilot_ms['cells'])*4))
        v['request_timeout_s']=max(v['request_timeout_s'],v['cell_timeout_s']//4)
    write(p/'binding.json',v)
def cell(row,i,work):
    import measurement_run as runner
    b=runner.b
    import combined_shapes
    combined_shapes.attach_external(b.external())
    d=dependencies()
    dr=load('_supplemental_duration',b.EXT/'duration_remote.py')
    v=read(O/row['key']/'binding.json')
    real=v['dimension']=='rtt' and v['app'] in ('jdrive','openfga_check')
    src=dr.agent_source()
    if real:
        import supp_fresh
        assert json.loads((H/('supp-restore-'+v['app']+'.log')).read_text().splitlines()[-1])['passed']
        d['image'].RestoredRemote=supp_fresh.CleanRemote
        src=src.replace("'restore-data-v1'",repr(supp_fresh.NAME))
    log='dec28a-'+work.name+'.log'
    assert log.replace('-','').replace('.','').replace('_','').isalnum()
    assert "'startup.log'" in src
    src=src.replace("'startup.log'",repr(log))
    dr.agent_source=lambda:src
    v.update(output=str(work),logfile=log,logagent=hashlib.sha256(src.encode()).hexdigest())
    argv=sys.argv
    v['cells'][i]['argv']=argv
    vr=write(work/'plan.json',v)
    rec=runner.one_cell(work/'plan.json',i)
    c=v['cells'][i]
    assert rec['passed'] and rec['source_after_passed'] and all(x['exit_code']==0 for x in rec['children'])
    summary=get(rec['summary']);assert summary['passed'] and not summary['cleanup_errors']
    assert rec['status']['pg_status']==3 and not rec['status']['pidfile_exists']
    sample=work/c['cell_id']
    if c['arm'].startswith('jac-'):
        from binding import verify_business
        verify_business(sample,c['arm'])
        loaded=read(sample/'loaded-runtime.json')
        assert len(loaded)==2 and all(Path(k).is_relative_to(RT) and sha(k)==digest for k,digest in loaded.items())
    if v['dimension']=='rtt':assert rec['rtt_route']['passed']
    ws=summary['workflows']
    assert [w['phase']for w in ws]==[a for a in ('cold','warmup','evaluation')for _ in range(v['counts'][a])]
    assert all(q['business_oracle_passed'] and not q['post_response_drain']['pending']for w in ws for q in w['business_requests'])
    stats=dict(cell=c,summary=rec['summary'],metric=None,route=rec.get('rtt_route'),workflow_http=[w['total_http_ms']for w in ws])
    if c['layer']=='two_dbtime_log_on':
        diag=get(rec['diagnostic']);assert rec['diagnostic_join_passed'] and diag['passed']
        stats['metric']=diag['business_phases']
    write(work/'stats.json',stats)
    # Link the closed receipt to this one-cell archive. The owner comes from the original image.
    ar=write(work/'sealed.json',dict(image=dict(v['image'],app=v['app']),output=str(work),version_plan=vr))
    write(work/'index-final.json',dict(passed=True,app=v['app'],source_after_passed=True,stopped=rec['status'],plan=ar,
        completed=[dict(receipt=ref(sample/'cell-receipt.json'),summary=rec['summary'])]))
def launch(cmd,job,seconds,work=None):
    from readonly_batch import process_memory
    assert shutil.disk_usage(H).free>350*2**20 and process_memory(os.getpid())['mem_available_bytes']>7*2**30
    if work:assert shutil.disk_usage(RAM).free>int(4.25*2**30)
    with (job/'cell.log').open('xb') as stream:
        p=subprocess.Popen(cmd,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        started=time.time()
        status(command=cmd,job=str(job),pid=p.pid)
        error=None
        while p.poll() is None:
            try:
                sysinfo=process_memory(p.pid)
                used=sum(x.stat().st_size for x in work.rglob('*') if x.is_file()) if work else 0
                status(sample=p.pid,rss=sysinfo['sum_rss_bytes'],free=shutil.disk_usage(RAM).free,used=used,mem=sysinfo['mem_available_bytes'],cpu=Path(f'/proc/{p.pid}/stat').read_text().split()[13])
                if used>2*2**30 or sysinfo['mem_available_bytes']<2*2**30 or sysinfo['sum_rss_bytes']>6*2**30 or time.time()-started>seconds:
                    error='capacity or timeout';p.terminate();break
            except (FileNotFoundError,ProcessLookupError):pass
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:pass
        code=p.wait(timeout=240)
        status(pid=p.pid,exit=code,error=error)
    assert code==0 and not error
    return time.time()-started
def run(tag):
    assert read(H/'results-s4/complete.json')['passed']
    lock=(H/'controller.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    dependencies()
    import supp_roll
    schedule=read(O/'schedule-v2.json');assert unchanged(schedule['sources'])
    RAM.mkdir(exist_ok=True,mode=0o700)
    assert RAM.resolve()==RAM and RAM.stat().st_uid==os.getuid() and RAM.stat().st_mode&0o077==0
    for row in schedule['points']:
        key=row['key'];p=O/key;end=O/'closed'/(key+'.json')
        if end.exists():
            assert read(end)['passed'] and len(read(end)['cells'])==row['cells'];continue
        if not (p/'binding.json').exists():
            job=O/'jobs'/(key+'-bind-'+tag);job.mkdir()
            launch([sys.executable,'-B',__file__,'bind',str(row['ordinal'])],job,900)
        vv=read(p/'binding.json')
        done=[]
        for i in range(row['cells']):
            receipt=p/f'closed-{i:02}.json'
            if receipt.exists():
                r=read(receipt);assert get(r['archive'])['passed'];done.append(r);continue
            job=O/'jobs'/f"{key}-{i:02}-{tag}";job.mkdir()
            work=RAM/job.name;work.mkdir()
            elapsed=launch([sys.executable,'-B',__file__,'cell',str(row['ordinal']),str(i),str(work)],job,vv['cell_timeout_s'],work)
            stats=read(work/'stats.json')
            archive=supp_roll.archive(work/'index-final.json',job/'archive',release=True)
            assert archive['passed']
            item=dict(**stats,elapsed=elapsed,archive=ref(job/'archive/verified.json'))
            write(receipt,item);done.append(item)
            status(accepted=key,completed=i+1,total=row['cells'])
        write(end,dict(passed=True,cells=done))
    status(supplemental_complete=True)
if __name__=='__main__':
    assert __debug__
    os.umask(0o077)
    if sys.argv[1]=='plan':plan()
    elif sys.argv[1]=='run':run(sys.argv[2])
    else:
        row=read(O/'schedule-v2.json')['points'][int(sys.argv[2])]
        if sys.argv[1]=='bind':bind_point(row)
        elif sys.argv[1]=='cell':cell(row,int(sys.argv[3]),Path(sys.argv[4]))
