"""Untimed ordered SQL-text/protocol fingerprints, no parameter-value claim."""
from collections import defaultdict
import hashlib
import json


def capture(sample,request_ids):
    ids=set(request_ids);queries=defaultdict(list);ready=defaultdict(int)
    for path in sample.glob('live-wire-*.api.jsonl'):
        for line in path.open():
            e=json.loads(line);rid=e.get('origin_request_id')
            if str(e['server_generation'])!='2' or rid not in ids or e['role']!='foreground':continue
            assert e['status']=='returned' and e['error_messages']==0
            queries[rid].append((e['api_start_ns'],0,(' '.join(e['sql'].split()),tuple(e['parameter_names']))))
            ready[rid]+=e['ready_messages']
    for path in sample.glob('live-wire-*.batch.jsonl'):
        for line in path.open():
            row=json.loads(line);e=row['event'];identity=row['identity'];rid=identity.get('origin_request_id')
            if str(identity['server_generation'])!='2' or rid not in ids or identity['role']!='foreground' or e['phase']!='ready':continue
            for i,stmt in enumerate(e['statements']):
                queries[rid].append((e['send_ns'],i,(' '.join(stmt['pos_sql'].split()),'batch')))
            ready[rid]+=e['ready_count']
    assert set(queries)==ids, 'No missing foreground protocol proof'
    return {rid:dict(ordered_sql_text_sha256=hashlib.sha256(json.dumps([r[2] for r in sorted(q)],separators=(',',':')).encode()).hexdigest(),
        SENT=len(q),Ready=ready[rid],scope='ordered statement text plus parameter names, not bound parameter values; same case/input and full native oracles separately enforced') for rid,q in queries.items()}
