"""Verify actual one-ID/one-payload transport on completed two-app jobs."""
import json
import sys
from pathlib import Path
from performance import read,ref

def run(index_path,output):
    index=json.loads(Path(index_path).read_text())
    assert index['passed'] and index['source_after_passed'] and index['stopped']['after']['pg_status']==3
    rows=[]
    for row in index['rows']:
        s=read(row['summary']);evidence=read(s['block_evidence'])
        jobs=[e for e in evidence['job_events'] if e['phase']=='completed']
        checked=0;empty_payload=0
        for event in jobs:
            job=event['native_event']
            batches=[b for b in evidence['background_batches'] if b['request_id']==event['origin_request_id'] and b['backend_pid']==job['backend_pid']]
            ids=[b for b in batches if any(st['sql'].lstrip().upper().startswith('WITH RECURSIVE') for st in b['statements'])]
            assert len(ids)==1,(s['cell'],job,batches)
            assert sum(st['sql'].lstrip().upper().startswith('WITH RECURSIVE') for st in ids[0]['statements'])==1
            assert ids[0]['sendall_count']==1
            if job['payloads']:
                payloads=[b for b in batches if b not in ids]
                assert len(payloads)==1,(s['cell'],job,len(payloads))
                assert payloads[0]['sendall_count']==1
                sql=[st['sql'].strip().upper() for st in payloads[0]['statements']]
                assert sql[-2:]==['ROLLBACK','DISCARD ALL'],sql[-2:]
                checked+=1
            else:empty_payload+=1
        rows.append(dict(cell=s['cell'],completed_jobs=len(jobs),verified_two_batches=checked,
                         completed_without_payload=empty_payload,evidence=s['block_evidence']))
    result=dict(passed=True,index=ref(index_path),rows=rows,
        meaning='Actual private worker run_batch sendall counts. ID batch contains setup+ONE recursive ID statement; payload batch ends ROLLBACK/DISCARD ALL. Connection setup/authentication and owner snapshot export are not counted as the two data stages; cancelled/declined jobs not promoted to completed proofs.')
    Path(output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,cells=len(rows),completed_jobs=sum(r['completed_jobs'] for r in rows),verified_two_batches=sum(r['verified_two_batches'] for r in rows))))
if __name__=='__main__':run(*sys.argv[1:])
