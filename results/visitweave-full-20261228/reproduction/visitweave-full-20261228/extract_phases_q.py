"""Post-capture v3 adaptation. Validate Simple Query and Extended separately.

Reduction follows cyclic-figures/exchanges/extract_remote.py; only archive
authority/layout is adapted. No DB, native service, archive extraction or writes
outside the explicitly new compact output. Do not call during a timed cell.
"""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
import tarfile
from routes import ROOT,ref

LINEAGE=ROOT/'reproduction/visitweave-cyclic-figures-20261213/exchanges/extract_remote.py'


def canonical(sql):
    return re.sub(r'\s+',' ',re.sub(r"'(?:''|[^'])*'","'?'",sql)).strip()


def reduce_cell(summary, wire_members, *, source):
    assert summary['passed'] and summary['native_and_physical_oracles_passed']
    cell=dict(summary['cell']);cell['arm']={'sequelize_original':'sequelize'}.get(cell['arm'],cell['arm'])
    requests={};shapes={};counts=Counter();examples={}
    for workflow in summary['workflows']:
        for row in workflow['business_requests']:
            assert row['business_oracle_passed'] and row['post_response_drain']['pending']==0
            assert row['request_id'] not in requests
            requests[row['request_id']]=dict(phase=workflow['phase'],workflow=workflow['index'],operation_id=row['operation_id'])
    assert [w['phase'] for w in summary['workflows']]==['cold']+['warmup']*2+['evaluation']*8, 'Complete 1/2/8 workflow phase sequence required'
    assert len({r['workflow'] for r in requests.values()})==11, 'Complete full workflows required'
    def add(rid,role,sqls,errors,skips,where):
        sqls=[canonical(s) for s in sqls];shape=hashlib.sha256(json.dumps(sqls).encode()).hexdigest()
        shapes[shape]=sqls;examples.setdefault(shape,where);counts[(rid,role,shape,errors,skips)]+=1
    if cell['arm'].startswith('jac-'):
        batches=defaultdict(list)
        for name,read in wire_members:
            for lineno,line in enumerate(read().splitlines(),1):
                row=json.loads(line)
                if name.endswith('.api.jsonl'):
                    rid=row.get('origin_request_id')
                    if str(row['server_generation'])!='2' or rid not in requests:continue
                    assert row['ready_messages']==1
                    assert row['command_complete']+row['error_messages']+row['empty_messages']==1
                    add(rid,row['role'],[row['sql']],row['error_messages'],0,dict(member=name,line=lineno))
                else:
                    identity,event=row['identity'],row['event'];rid=identity.get('origin_request_id')
                    if str(identity['server_generation'])!='2' or rid not in requests:continue
                    batches[(identity['client_process_pid'],event['connection_id'],event['batch_id'])].append((row,name,lineno))
        for entries in batches.values():
            sends=[x for x,n,l in entries if x['event']['phase']=='send']
            ready=[(x,n,l) for x,n,l in entries if x['event']['phase']=='ready']
            assert len(sends)==len(ready)==1
            row,name,line=ready[0];identity,event=row['identity'],row['event']
            assert sends[0]['identity']==identity
            start=sends[0]['event']
            assert start.get('simple_query',False)==event.get('simple_query',False)
            assert start['sendall_count']==event['sendall_count']==event['ready_count']==1
            assert event['send_ns']<=event['ready_ns']
            if event.get('simple_query') is True:
                one,=event['statements']
                initial,=start['statements']
                assert cell['arm']=='jac-base-wait' and identity['role']=='background_prefetch'
                assert start['sync_count']==event['sync_count']==0 and event['transaction_status']=='T'
                assert one['status']=='completed' and one['command']==f"SELECT {one['row_count']}"
                assert initial['sql']==one['sql']==one['pos_sql'] and one['parameter_count']==0
                assert one['sql'].startswith('SELECT a.*,b.* FROM (SELECT n.id AS target_id,')
                assert 'LEFT JOIN LATERAL' in one['sql'] and not any(tok in one['sql'] for tok in (';','--','/*'))
            else:
                assert event['sync_count']==1
            statements=event['statements']
            add(identity['origin_request_id'],identity['role'],[s['pos_sql'] for s in statements],
                sum(s['status']=='error' for s in statements),sum(s['status']=='skipped' for s in statements),
                dict(member=name,line=line,batch_id=event['batch_id']))
        metrics={r['request']:r for r in summary['business_request_metrics']}
        for rid in requests:
            rows=[(key,n) for key,n in counts.items() if key[0]==rid]
            assert sum(n for k,n in rows)==metrics[rid]['actual_Ready_cycles']
            assert sum(n*len(shapes[k[2]]) for k,n in rows)==metrics[rid]['SQL_observed_sent']
    else:
        for workflow in summary['workflows']:
            for row in workflow['business_requests']:
                record=row['server_record'];assert record['passed'] and record['pending_queries']==0
                assert len(record['queries'])==record['ready_for_query']
                for i,query in enumerate(record['queries']):
                    assert not query['error'] and len(query['results'])==1
                    add(row['request_id'],'foreground',[query['sql']],0,0,dict(summary=source,query_index=i,request=row['request_id']))
    return dict(passed=True,cell=cell,requests=requests,shapes=shapes,examples=examples,
        counts=[dict(request_id=k[0],role=k[1],shape=k[2],error_statements=k[3],skipped_statements=k[4],exchanges=n) for k,n in counts.items()],
        source=source,reducer_lineage=ref(LINEAGE),reducer_source=ref(__file__),logical_accesses=None,
        unit='Protocol ReadyForQuery exchanges; SQL sent is separate; no logical Access inference',
        phase_scope=['cold','warmup','evaluation'],phase_adapter_parent=ref(Path(__file__).resolve().parents[1]/'visitweave-large-db-fig7-20261216/extract_phases_v3.py'))

