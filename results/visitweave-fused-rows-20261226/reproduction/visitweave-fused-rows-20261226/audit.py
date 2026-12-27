"""Compare request-by-request with repeat zero in the unmodified native E2E round."""
import csv
from compare import H,Y,names,read,digest,D
from pathlib import Path
from collections import Counter
def check():
    schedule={ (row['app'],row['mode'],row['rid']):row for row in csv.DictReader((Y/'results/operations.csv').open())
               if row['app'] in names and row['repeat']=='0'}
    fields='fg bg sent tagged block_only cancelled enqueued completed published_paths published_payloads snapshot_exports worker_errors tree_proofs tree_publications tree_declines queue_full stale block_wait_count block_wait_ready block_wait_fallback'.split()
    diffs=Counter()
    totals=Counter()
    for f in sorted((H/'accepted').glob('*.json')):
        if not f.name.startswith(('stock-','fast-')):continue
        r=read(f)
        assert r['passed'] and all(digest(Path(src['path']))==src['sha256'] for src in r['sources'])
        pt=r['point']
        assert len(r['workflows'])==11 and pt['repeat']==0
        for w in r['workflows']:
            for o in w['operations']:
                k=pt['app'],pt['mode'],o['rid']
                old=schedule[k]
                assert (o['operation'],w['phase'])==(old['operation'],old['phase'])
                totals['requests']+=1
                totals['evaluation']+=int(w['phase']=='evaluation')
                for field in fields:
                    actual=o.get(field,o['counts'].get(field,0))
                    if actual!=float(old[field] or 0):
                        diffs[f.name,field]+=1
                    if field in ('worker_errors','queue_full','stale','cancelled','tree_declines','block_wait_fallback'):
                        totals[field]+=actual
        totals['processes']+=1
        totals['workflows']+=len(r['workflows'])
    print('counts',dict(totals))
    print('mismatches',dict(diffs))
    return totals,diffs
if __name__=='__main__':check()
