"""Read JS protocol rows directly. Keep startup Ready separate as in scale analyze_cell."""
from collections import Counter
import hashlib,json
from pathlib import Path

def reduce_js(summary,source):
    from extract_phases_v3 import canonical
    assert summary['passed'] and summary['native_and_physical_oracles_passed']
    ws=summary['workflows']
    assert [w['phase'] for w in ws]==['cold','warmup','warmup']+['evaluation']*8
    assert len({w['index'] for w in ws})==11
    seen=set(); seq=[]; requests={}; shapes={}; counts=Counter(); previous={}
    for w in ws:
        for q in w['business_requests']:
            rid=q['request_id']
            assert rid not in requests and q['business_oracle_passed'] and q['post_response_drain']['pending']==0
            record=q['server_record']
            assert record['passed'] and record['pending_queries']==0
            events=record['protocol_exchanges']
            pids={e['backend_pid'] for e in events}
            surplus=record['ready_for_query']-len(events)
            assert 0<=surplus<=len(pids-seen)
            seen.update(pids)
            requests[rid]=dict(phase=w['phase'],workflow=w['index'],operation_id=q['operation_id'],
                               startup_ready_excluded=surplus,raw_ready=record['ready_for_query'])
            for e,query in zip(events,record['queries'],strict=True):
                assert not query['error'] and query['results']
                assert e['statement_count']==1 and e['sqls']==[query['sql']]
                assert len(query['results'])==1 or (query['sql']=="SET client_min_messages TO warning;SET TIME ZONE INTERVAL '+00:00' HOUR TO MINUTE;" and [r['command'] for r in query['results']]==['SET','SET'])
                pid=e['backend_pid'];seq.append(e['sequence'])
                assert pid>0 and previous.get(pid,0)<=int(e['send_ns'])<=int(e['ready_ns'])
                previous[pid]=int(e['ready_ns'])
                sqls=[canonical(query['sql'])]
                key=hashlib.sha256(json.dumps(sqls).encode()).hexdigest()
                shapes[key]=sqls;counts[rid,key]+=1
    assert seq and sorted(seq)==list(range(len(seq)))
    return dict(cell=summary['cell'],source=source,requests=requests,shapes=shapes,
         counts=[dict(request_id=rid,role='foreground',shape=k,error_statements=0,skipped_statements=0,exchanges=n)
                 for (rid,k),n in counts.items()])
