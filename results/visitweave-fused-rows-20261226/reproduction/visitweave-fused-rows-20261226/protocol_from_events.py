"""Offline extraction from the ready/sent observer. Do not retain SQL, payloads or bind data."""
from pathlib import Path
import sys,csv,hashlib,json,gzip
from collections import Counter,defaultdict
from compare import H,read,digest
def union(pairs):
    end=elapsed=0
    for a,b in sorted(pairs):
        assert 0<a<=b
        elapsed+=max(0,b-max(end,a))
        end=max(end,b)
    return elapsed/1e6
def analyze(receipt):
    cap=read(receipt)
    idx=Path(cap['index']['path'])
    assert digest(idx)==cap['index']['sha256'] and read(idx)['passed']
    files=list(idx.parent.rglob('server-2-process-*.events.jsonl'))
    if files:
        src,=files
        source_digest=digest(src)
        stream=src.open()
    else:
        archive=H/'private-raw'
        record,=[r for r in map(json.loads,(archive/'archive.jsonl').open())
                 if Path(r['file']).parent.parent==idx.parent and Path(r['file']).name.startswith('server-2-process-')]
        src=archive/record['gz']
        source_digest=record['sha256']
        assert digest(src)==record['gz_sha256']
        with gzip.open(src) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==source_digest
        stream=gzip.open(src,'rt')
    rec=cap['point']
    ops={o['rid']:(k,w['phase'],o) for k,w in enumerate(cap['workflows']) for o in w['operations']}
    totals=defaultdict(Counter)
    intervals=defaultdict(list)
    specs={}
    for line in stream:
        v=json.loads(line)
        rid=v.get('origin_request_id')
        if rid not in ops or v['kind']!='db_protocol_exchange' or v['send_ns'] is None:continue
        assert v['status']=='returned' and v['send_ns']<v['ready_ns']
        role={'foreground':'fg','background_prefetch':'bg'}[v['role']]
        t=totals[rid]
        t[role]+=1
        t['out_bytes']+=v['sent_bytes']
        t['statements']+=v['statement_count']
        intervals[rid].append((v['send_ns'],v['ready_ns']))
        for sql in v['sqls']:
            if role=='bg' and sql.startswith('WITH vw_paths'):
                t['direct' if 'm.fingerprint,m.root_id' in sql else 'legacy']+=1
            key=hashlib.sha256(sql.encode()).hexdigest()
            specs.setdefault(key,len(sql))
    stream.close()
    rows=[]
    with gzip.open(H/'wires'/(receipt.stem+'.json.gz'),'xt') as f:
        json.dump(dict(source=source_digest,templates=specs,intervals=intervals),f)
    for rid,(idx,phase,op) in ops.items():
        v=totals[rid]
        assert [v['fg'],v['bg'],v['statements']]==[op['fg'],op['bg'],op['sent']],(rid,v,op['fg'],op['bg'],op['sent'])
        rows.append(dict(process=receipt.stem,app=rec['app'],mode=rec['mode'],wf=idx,phase=phase,request=rid,op=op['operation'],
            http=op['http_ms'],cpt=union(intervals[rid]),**{k:v[k] for k in ['fg','bg','statements','out_bytes','direct','legacy']}))
    return rows
def export(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':
    (H/'wires').mkdir(exist_ok=True)
    rows=[];points=[]
    for receipt in sorted((H/'accepted').glob('*.json')):
        if not receipt.name.startswith(('fast-','stock-')):continue
        if sys.argv[1:] and not any(p in receipt.name for p in sys.argv[1:]):continue
        rs=analyze(receipt);rows+=rs
        ds=[v for v in rs if v['phase']=='evaluation']
        point=dict(process=receipt.stem,**{k:sum(r[k] for r in ds)/8 for k in ['http','cpt','fg','bg','statements','out_bytes','direct','legacy']})
        print(receipt.stem,*[round(v,2) for v in list(point.values())[1:]],flush=True)
        points.append(point)
    if len(sys.argv)==1:
        assert len(points)==23
        export(H/'protocol-requests.csv',rows);export(H/'protocol-summary.csv',points)
