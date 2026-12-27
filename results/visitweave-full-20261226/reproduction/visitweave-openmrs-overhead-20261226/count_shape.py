from pathlib import Path
from collections import defaultdict,Counter
import sys,json,tarfile,gzip,csv,hashlib
x=Path(__file__).resolve().parent
o=x.parents[1]/'project-notes/measurements'/x.name
summary=[]
for arm in ('off','base-wait'):
 with tarfile.open(o/'private-logs'/(arm+'-shape.tar.gz')) as t:
    def records(k):return map(json.loads,gzip.GzipFile(fileobj=t.extractfile(k)))
    req={q['request_id']:q['operation_id'] for q in records('requests') if q['phase']=='evaluation'}
    assert len(req)==24
    wire=[r for r in records('exchanges') if r['request_id'] in req]
    data=defaultdict(Counter);sqls=set()
    for l in t.extractfile(next(i for i in t.getnames() if i.startswith('live-wire'))):
        v=json.loads(l)
        rid=v.get('identity',v)['origin_request_id']
        if rid not in req:continue
        if arm=='off':
            sql=v['sql']
            if not sql.startswith('SELECT n1.id, e1.id, n1.kind'):continue
            assert 'n1.props, n1.version, NULL::text FROM' in sql
            n=v['returned_rows']
        else:
            e=v['event']
            if e['phase']!='ready':continue
            stmt=e['statements'][5]
            sql=stmt['sql']
            assert len(e['statements'])==8 and sql.startswith('WITH vw_paths') and 's.props AS source_props,m.target_props' in sql and 'a.props, a.version' in sql
            n=stmt['row_count']
        sqls.add(hashlib.sha256(sql.encode()).hexdigest())
        c=data[req[rid]];c['data_statements']+=1;c['result_rows']+=n;c['zero_row_calls']+=n==0
    for v in wire:
        c=data[req[v['request_id']]]
        c['all_exchanges']+=1;c['all_sent_bytes']+=v['sent_bytes'];c['statements']+=v['statement_count']
        if (v['role']=='background_prefetch') if arm!='off' else (v['sql_sha256'][0] in sqls):
            c['business_exchanges']+=1;c['business_sent_bytes']+=v['sent_bytes']
    data['all']=sum(data.values(),Counter())
    for vals in data.values():vals.setdefault('zero_row_calls',0)
    for op,c in data.items():
        print(arm,op,{k:v/8 for k,v in c.items()})
        summary.append(dict(mode=arm,op=op,columns=13 if arm=='off' else 25,**{k:v/8 for k,v in c.items()}))
    assert data['all']['data_statements']==data['all']['business_exchanges']==(1531 if arm=='off' else 384)*8
d=o/'timing1/base'
ids={a['rid'] for wf in json.load(open(d/'wf.json')) if wf['phase']=='evaluation' for a in wf['operations']}
z=Counter()
for l in gzip.open(d/'trace.jsonl.gz'):
 v=json.loads(l)
 if v[0] in ids and v[1]=='worker':
  t={k[0]:k[3:]for k in v[3]}
  z[t['make_keys'][0],t['post_unpack'][0]]+=1
print('Per workflow (read keys,rows), jobs',[(k,v/8) for k,v in sorted(z.items())])
assert sum(z.values())==384*8 and sum(k[0]*v for k,v in z.items())==1531*8
if not (o/'shape.csv').exists():
 with (o/'shape.csv').open('x',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
