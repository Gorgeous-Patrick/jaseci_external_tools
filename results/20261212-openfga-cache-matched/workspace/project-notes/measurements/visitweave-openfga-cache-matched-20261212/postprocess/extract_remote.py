"""Read immutable owned archives; emit compact, lossless counts by SQL shape/exchange."""
import collections,hashlib,json,os,re,sys,tarfile,uuid
from pathlib import Path

def canonical(sql):
    # Values are irrelevant to operation classification; preserve identifiers/operators.
    sql=re.sub(r"'(?:''|[^'])*'", "'?'", sql)
    return re.sub(r'\s+', ' ', sql).strip()

for row in json.load(sys.stdin):
    s=row['summary_archive'];a=s['archive'];owner=a['owner'];assert str(uuid.UUID(owner))==owner
    root=Path.home()/'.local/share'/('visitweave-openfga-cache-matched-20261212-'+owner[:8])
    meta=json.loads((root/'owner.json').read_text());assert (meta['owner'],meta['root'],meta['uid'])==(owner,str(root),os.getuid())
    p=Path(a['remote_path']);assert p.parent==root/'archives' and not p.is_symlink() and p.stat().st_size==a['bytes']
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    assert h.hexdigest()==a['sha256']
    refs=[];shapes={};counts=collections.Counter();examples={}
    with tarfile.open(p,'r:gz') as t:
        def member(ref):
            m=t.getmember(ref['member']);assert m.isfile() and m.size==ref['bytes'] and m.size<512*1024**2
            raw=t.extractfile(m).read();assert hashlib.sha256(raw).hexdigest()==ref['sha256'];refs.append(ref)
            return raw
        v=json.loads(member(s));assert v['passed'] and v['native_and_physical_oracles_passed'] and v['cell']==row['cell']
        requests={}
        for w in v['workflows']:
            if w['phase']!='evaluation':continue
            for q in w['business_requests']:
                assert q['business_oracle_passed'] and q['post_response_drain']['pending']==0
                requests[q['request_id']]=dict(phase=w['phase'],workflow=w['index'],operation_id=q['operation_id'],http_ms=q['http_ms'],drain_control_ms=q['post_response_drain_wall_ms'])
        def add(rid,role,sqls,errors,skips,where):
            ss=[canonical(x) for x in sqls];sid=hashlib.sha256(json.dumps(ss).encode()).hexdigest()
            shapes[sid]=ss;counts[(rid,role,sid,errors,skips)]+=1;examples.setdefault(sid,where)
        jac=row['cell']['arm'].startswith('jac-')
        if not jac:
            for w in v['workflows']:
                if w['phase']!='evaluation':continue
                for q in w['business_requests']:
                    rec=q['server_record'];assert rec['passed'] and rec['pending_queries']==0 and len(rec['queries'])==rec['ready_for_query']
                    for i,x in enumerate(rec['queries']):
                        assert not x['error'] and len(x['results'])==1
                        add(q['request_id'],'foreground',[x['sql']],0,0,dict(member=s['member'],request=q['request_id'],query_index=i,sql_sha256=hashlib.sha256(x['sql'].encode()).hexdigest()))
        else:
            batches=collections.defaultdict(list)
            for ref in row['wire_members']:
                raw=member(ref)
                for lineno,line in enumerate(raw.splitlines(),1):
                    x=json.loads(line)
                    if ref['member'].endswith('.api.jsonl'):
                        rid=x.get('origin_request_id')
                        if str(x['server_generation'])!='2' or rid not in requests:continue
                        assert x['ready_messages']==1 and x['command_complete']+x['error_messages']+x['empty_messages']==1
                        add(rid,x['role'],[x['sql']],x['error_messages'],0,dict(member=ref['member'],line=lineno))
                    else:
                        ident=x['identity'];e=x['event'];rid=ident.get('origin_request_id')
                        if str(ident['server_generation'])!='2' or rid not in requests:continue
                        batches[(ident['client_process_pid'],e['connection_id'],e['batch_id'])].append((x,ref['member'],lineno))
                del raw
            for entries in batches.values():
                send=[x for x,m,l in entries if x['event']['phase']=='send'];ready=[(x,m,l) for x,m,l in entries if x['event']['phase']=='ready'];assert len(send)==len(ready)==1
                x,m,l=ready[0];e=x['event'];ident=x['identity'];assert send[0]['identity']==ident
                assert e['sendall_count']==e['sync_count']==e['ready_count']==1
                ss=e['statements'];add(ident['origin_request_id'],ident['role'],[q['pos_sql']for q in ss],sum(q['status']=='error'for q in ss),sum(q['status']=='skipped'for q in ss),dict(member=m,line=l,batch_id=e['batch_id']))
            metrics={m['request']:m for m in v['business_request_metrics']}
            for rid in requests:
                rows=[(key,n) for key,n in counts.items() if key[0]==rid]
                assert sum(n for k,n in rows)==metrics[rid]['actual_Ready_cycles']
                assert sum(n*len(shapes[k[2]])for k,n in rows)==metrics[rid]['SQL_observed_sent']
    print(json.dumps(dict(app=row['app'],cell=row['cell'],archive=a,verified_members=refs,requests=requests,shapes=shapes,examples=examples,counts=[dict(request_id=k[0],role=k[1],shape=k[2],error_statements=k[3],skipped_statements=k[4],exchanges=n)for k,n in counts.items()])),flush=True)
    del v,shapes,counts,requests
