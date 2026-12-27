"""Reconstruct a disjoint partition of foreground Future waits from passive timestamps."""
from collections import Counter,defaultdict
from pathlib import Path
import json,statistics,gzip,csv,sys
X=Path(__file__).resolve().parent
out=X.parents[1]/'project-notes/measurements'/X.name/sys.argv[1]
def read(p):return json.loads(p.read_bytes())
def dur(a,b):return (b-a)/1e6
def save(name,rows):
    with (out/name).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=sorted(set().union(*(set(r)for r in rows))),restval=0)
        w.writeheader();w.writerows(rows)
def analyze(arm):
    d=out/arm
    by=defaultdict(lambda:defaultdict(list))
    with gzip.open(d/'trace.jsonl.gz') as f:
        for row in f:
            rid,kind,*v=json.loads(row)
            by[rid][kind].append(v)
    results=[]
    for i,w in enumerate(read(d/'wf.json')):
        if w['phase']!='evaluation':continue
        for q in w['operations']:
            a=by[q['rid']]
            o=Counter()
            waits=sorted(a['db_wait_prefetch'])
            joins=sorted(a['db_wait_join_scope'])
            pg=sorted((b,e) for _,b,e in a['pg'])
            bg=sorted((b,e) for role,b,e in a['pg'] if role=='background_prefetch')
            assert len(pg)==q['fg']+q['bg'] and len(bg)==q['bg']
            assert all(e<=b for (_,e),(b,_) in zip(pg,pg[1:]))
            assert len(waits)==len(bg)==len(joins)==len(a['worker'])==len(a['publish'])==q['counts']['block_wait_ready']
            assert q['counts']['block_wait_count']==len(waits) and not q['counts'].get('block_wait_fallback')
            assert all(e<=b for (_,e),(b,_) in zip(joins,joins[1:]))
            o.update(http=q['http_ms'],jobs=len(waits),enqueue_calls=len(a['enqueue']),protocol=sum(dur(*p)for p in pg))
            for be,en in a['enqueue']:
                o['enqueue_ms']+=dur(be,en)
                o['enqueue_nonpg']+=dur(be,en)-sum(max(0,dur(max(be,b),min(en,e))) for b,e in pg)
            for name in ['_bind_sql_block','_background_wait_keys','_snapshot']:
                o['owner'+name]=sum(dur(be,en) for be,en in a[name])
                o['calls'+name]=len(a[name])
            o['snapshots']=q['counts'].get('snapshot_exports',0)
            o['published_payloads']=q['counts'].get('published_payloads',0)
            o['published_paths']=q['counts'].get('published_paths',0)
            for (lo,hi),(j,k),(b,e),(submit,t),(pub0,pub1) in zip(waits,joins,bg,sorted(a['worker']),sorted(a['publish']),strict=True):
                byname={x[0]:x for x in t}
                def stamp(name):return byname[name][1]
                assert j<=lo<=hi<=pub0<=pub1<=k
                assert submit<=lo and submit<=stamp('start')<=b<=e<=stamp('end')<=hi
                assert any(m<=submit<=n for m,n in a['enqueue'])
                assert sum(1 for s,u in pg if u>j and s<k)==1
                o['lead']+=dur(submit,lo)
                o['lead_queue']+=dur(submit,stamp('start'))
                o['worker_cpu']+=(t[-1][2]-t[0][2])/1e6
                o['wait']+=dur(lo,hi);o['pre_send']+=max(0,dur(lo,b))
                o['post_ready']+=dur(max(lo,e),hi)
                o['publish']+=dur(pub0,pub1);o['join_tail']+=dur(hi,k)
                o['worker_started_before_wait']+=stamp('start')<lo
                o['sent_before_wait']+=b<lo
                o['paths']+=byname['make_keys'][3]
                o['sources']+=byname['make_keys'][4]
                o['source_x_group']+=byname['make_keys'][3]*byname['make_keys'][4]
                o['rows']+=byname['post_unpack'][3]
                o['payloads']+=byname['post_unpack'][4]
                o['wanted']+=byname['cleanup'][3] if len(byname['cleanup'])>3 else byname['post_paths'][4]
                # Each interval receives the name of its left endpoint.
                cuts=[(submit,'queue')]
                def cut(k,label=None):
                    if k in byname:cuts.append((stamp(k),label or k))
                for key in ('start','sql','post_sql','type_project','post_type_project','project','project_done','setup','wire_call','send_event','send_event_end'):cut(key)
                cuts.extend([(b,'pg'),(e,'wire_tail')])
                for key in ('ready_event','ready_event_end','after_wire_event','after_protocol_log','post_wire','post_finish',
                            'unpack','post_unpack','pre_validate','validate_rows','rows','arity_probe','source_rules','reachability',
                            'make_keys','post_paths','select_raw','cleanup','end'):cut(key)
                cuts.append((hi,'stop'))
                total=0
                for (l,label),(r,_) in zip(cuts,cuts[1:]):
                    assert r>=l,(label,t)
                    span=max(0,min(r,hi)-max(l,lo))
                    total+=span
                    o['wait_'+label]+=span/1e6
                assert total==hi-lo
                for x,y in zip(t,t[1:]):
                    o['cpu_'+x[0]]+=(y[2]-x[2])/1e6
            assert abs(o['pre_send']+o['wait_pg']+o['post_ready']-o['wait'])<1e-5
            results.append(dict(arm=arm,wf=i,op=q['operation'],**o))
    assert len(results)==24
    return results
allrows=[]
for arm in ('base','adaptive'):
    if (out/arm/'trace.jsonl.gz').exists():allrows+=analyze(arm)
groups=[]
for arm in ('base','adaptive'):
    rr=[r for r in allrows if r['arm']==arm]
    if not rr:continue
    for name in ('all',*dict.fromkeys(r['op'] for r in rr)):
        q=Counter()
        for r in rr:
            if name=='all' or r['op']==name:q.update({k:v/8 for k,v in r.items() if k not in ('arm','wf','op')})
        groups.append(dict(arm=arm,op=name,**q))
        if name=='all':print(arm,{k:round(v,3) for k,v in q.items() if not k.startswith('cpu_')})
if len(allrows)==48 and not (out/'breakdown.csv').exists():
    save('requests.csv',allrows);save('breakdown.csv',groups)
