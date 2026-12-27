"""Break out nested, non-additive Base intervals including actual named-parameter conversion."""
from pathlib import Path
import csv,gzip,json,sys,statistics
from collections import Counter,defaultdict
X=Path(__file__).resolve().parent
p=X.parents[1]/'project-notes/measurements'/X.name/sys.argv[1]/'base'
ev=defaultdict(lambda:defaultdict(list))
for line in gzip.open(p/'trace.jsonl.gz'):
    rid,k,*e=json.loads(line)
    ev[rid][k].append(e)
records=[]
forms=Counter()
for n,w in enumerate(json.loads((p/'wf.json').read_text())):
    if w['phase']!='evaluation':continue
    for op in w['operations']:
        v=ev[op['rid']]
        z=Counter()
        def ms(start,end):assert end>=start;return (end-start)/1e6
        for (a,),(b,) in zip(v['owner_copy'],v['owner_copy_end'],strict=True):
            assert any(h<=a<=b<=k for h,k in v['enqueue'])
            z['owner_ms']+=ms(a,b)
        bg=sorted((s,e) for role,s,e in v['pg'] if role=='background_prefetch')
        assert len(bg)==op['bg']==op['counts']['block_wait_ready']==len(v['owner_copy'])
        for (submit,t),(a,b),(s,e) in zip(sorted(v['worker']),sorted(v['db_wait_prefetch']),bg,strict=True):
            u={k:ts for k,ts,*_ in t}
            z['jobs']+=1
            assert submit<=a and e<=u['outer_seen']<=u['inner_seen_end']<=b
            for k in ('outer_seen','inner_seen'):
                z[k+'_ms']+=ms(u[k],u[k+'_end'])
            z['wait_to_send_ms']+=max(0,(s-a)/1e6)
            z['driver_to_event_ms']+=max(0,(u['send_event']-max(a,u['wire_call']))/1e6)
            z['wait_after_ready_ms']+=ms(max(e,a),b)
            scans=[row[3:] for row in t if row[0]=='scan']
            assert len(scans)==8 and sum(bool(r[3]) for r in scans)==1
            for lo,hi,size,sha,keys in scans:
                assert u['wire_call']<=lo<=hi<=u['send_event']<=s
                z['named_scan_ms']+=ms(lo,hi)
                z['wait_scan_ms']+=max(0,(hi-max(lo,a))/1e6)
                if sha:
                    forms[(sha,tuple(keys),size)]+=1
                    z['data_scan_ms']+=ms(lo,hi)
                    z['data_sql_chars']+=size
        records.append(dict(wf=n,op=op['operation'],**z))
assert len(records)==24 and sum(r['jobs'] for r in records)==8*384
for op in ['all']+list(dict.fromkeys(r['op']for r in records)):
    v={k:sum(r[k] for r in records if op in ('all',r['op']))/8 for k in records[0] if k not in ('wf','op')}
    print(op,{k:round(z,3) for k,z in v.items()})
print('identities',len(forms),'frequency',[(s,c)for (_,_,s),c in forms.most_common(5)])
if not (p/'detail.csv').exists():
    with (p/'detail.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
    with (p/'statement-forms.json').open('x') as f:
        json.dump([dict(sha256=sha,parameter_names=keys,length=size,executions=c)for (sha,keys,size),c in forms.items()],f,indent=2)
