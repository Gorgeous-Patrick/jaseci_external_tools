"""One fresh JS application process, using the real Atlas/post4 cell boundary."""
import os,sys,hashlib,time,gzip
from layout import *
import fresh
sys.path.insert(0,str(F))
import binding
assert Path(binding.__file__).resolve()==F/'binding.py'
import batch_v3 as bat,phases_s2 as ph, fresh
clean=fresh.NAME
assert bat.bind is binding.bind and ph.adapt is bat.adapt
def setup(work):
    binding.STAGE=bat.STAGE=STAGE
    bat.H=ph.H=STAGE/'scratch'
    for name in ('cache-runtime','cache-compiler','external'):
        (bat.H/name).mkdir(parents=True,exist_ok=True)
    fresh.Y=work
    ph.NAME=clean
    ph.corrected.ER=H/'erp'
    ph.menu_current.H=H
def patch_serial(m,app,manual):
    run=m.run_one_cell
    def launch(*args,**kw):
        assert manual
        portfiles(app)
        kw['app_directory']=X/'ports'/app
        kw['server_source']=X/'server.js'
        return run(*args,**kw)
    m.run_one_cell=launch
def isolate(dr,work):
    rpc=dr.DurationRemote.rpc
    def tracked(self,action,record=True,expected_sha256=None):
        v=rpc(self,action,False,expected_sha256)
        with (work/'lifecycle.jsonl').open('a') as f:
            print(json.dumps(dict(t=time.time(),action=action,result={k:v[k] for k in ['pg_status','pidfile_exists','free_bytes'] if k in v})),file=f)
        return v
    dr.DurationRemote.rpc=tracked
def external(i,work,extra,manual):
    ph.add(L)
    import external_dispatch_v3
    bridge=external_dispatch_v3.bootstrap()
    import duration_remote as dr
    isolate(dr,work)
    driver=bridge.driver
    def patched(b):
        run=driver(b)
        patch_serial(sys.modules['_large_external_parity_driver'],i['app'],manual)
        return run
    bridge.driver=patched
    if ph.RWAPPS.get(i['app'],i['app']) in ('openfga_check','jdrive'):
        assert json.loads((Y/('restore-'+ph.RWAPPS.get(i['app'],i['app'])+'.log')).read_text().splitlines()[-1])['passed']
    return ph.external(i,work,extra)
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def reduce_js(s,app):
    assert s['passed'] and s['native_and_physical_oracles_passed']
    out=[]
    for w in s['workflows']:
        for q in w['business_requests']:
            r=q['server_record'];ev=r['protocol_exchanges']
            assert q['business_oracle_passed'] and r['passed'] and not r['pending_queries']
            assert len(ev)==len(r['queries']) and ev
            prev=0;ns=0
            for e,sql in zip(ev,r['queries']):
                start,end=int(e['send_ns']),int(e['ready_ns'])
                assert e['sqls']==[sql['sql']] and not sql['error'] and prev<=start<=end
                prev=end;ns+=end-start
            data=ph.check(q['raw_response'] if len(q['raw_response'])==2 else {k:q['raw_response'][k] for k in ['path','sha256']})
            raw=digest(data)
            if app=='daytrader':data['reports'][0]['rows'].sort(key=lambda a:a['holding_id'])
            out.append(dict(phase=w['phase'],idx=w['index'],op=q['operation_id'],raw=raw,canonical=digest(data),
                protocol_ms=ns/1e6,exchanges=len(ev),sent=sum(e['sent_bytes'] for e in ev),received=r['database_received_bytes'],http_ms=q['http_ms']))
    return out
def run(app,arm,rep,tag):
    work=STAGE/tag;job=Y/'jobs'/tag;setup(work)
    i=target(app,int(rep),arm)
    assert arm in ('main','pilot')
    n=8 if arm=='main' else 1
    trusted=js(D/'remaining-v5.json')['sources']
    files=[*binding.SOURCES,*[X/f for f in ['lock.json','layout.py','cell.py','server.js','fresh.py','special.py']],*portfiles(app)]
    extra=trusted+[ref(f) for f in files]
    ph.verify(extra)
    save(work/'origin.json',dict(binding=ref(A/'binding.py'),app=app,experiment_arm='DBridge',transport_slot=i['mode'],inputs=extra,flags=binding.entry.profile.FLAGS,decision=lock[app]["decision"],stage=arm))
    if i.get('menu') or i['kind']=='deep-js':
        from special import specialized
        rec,im=specialized(i,work,extra,'db25')
    else:rec,im=external(i,work,extra,True)
    assert rec['passed'] and all(c['exit_code']==0 for c in rec['children'])
    assert rec['status']['pg_status']==3 and not rec['status']['pidfile_exists']
    ph.verify(extra)
    assert int(sizes[app]['database_bytes'])==int(im['restored_bytes'])
    if arm!='adaptive':
        s=ph.check(rec['summary'])
        assert (Path(s['app_directory'])==X/'ports'/app)
        rows=reduce_js(s,app)
        pid=s['business_pid']
    else:rows=[];pid=None
    d=ph.check(rec['diagnostic'])
    diag=d.get('business_phases',d.get('phases',d.get('business')))
    if diag is None:raise ValueError(list(d))
    ev=diag['evaluation']; means=ev['mean_per_workflow']
    assert ev['workflows']==n and ev['server_processing_complete'] and means['sql_error']==means['sql_skipped']==0
    if rows:assert abs(means['all_protocol_union_ms']-sum(q['protocol_ms'] for q in rows if q['phase']=='evaluation')/n)<1e-5
    rec.update(experiment_arm='DBridge',source_after_passed=True)
    proof=ph.write(work/'closed.json',rec)
    plan=ph.write(work/'archive-plan.json',dict(image=im,output=str(work),item=i,arm=arm))
    ph.write(work/'index-final.json',dict(passed=True,source_after_passed=True,app=im['app'],plan=plan,stopped=rec['status'],completed=[dict(receipt=proof)]))
    save(job/'measurement.json',dict(app=app,arm='DBridge',stage=arm,decision=lock[app]['decision'],rep=int(rep),tag=tag,pid=pid,version=ref(A/'binding.py'),inputs=[ref(f) for f in files],rows=rows,phases=diag,db_bytes=im['restored_bytes']))
    print('checked',app,arm,means['all_protocol_union_ms'],flush=True)
if __name__=='__main__':run(*sys.argv[1:])
