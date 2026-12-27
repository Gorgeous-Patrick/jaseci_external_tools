from compare import H,read,digest,collect
from audit import check
import csv,json,sys
from collections import Counter
from pathlib import Path
def main():
    counts,diffs=check()
    assert counts['processes']==23 and not diffs
    assert not any(counts[x] for x in ('cancelled','worker_errors','queue_full','tree_declines','stale','block_wait_fallback'))
    summary=list(csv.DictReader((H/'protocol-summary.csv').open()))
    assert len(summary)==23
    lookup={r['process']:r for r in summary}
    for r in summary:
        name=r['process']
        data=read(H/'accepted'/(name+'.json'))
        pt=data['point']
        assert abs(pt['e2e_ms']-float(r['http']))<1e-5
        for k in ('fg','bg'):assert float(r[k])==pt[k]
        assert float(r['statements'])==pt['sent']
        if name.startswith('stock'):
            n=lookup[name.replace('stock','fast',1)]
            print(name,'CPT',float(r['cpt']),float(n['cpt']),'residual',float(r['http'])-float(r['cpt']),float(n['http'])-float(n['cpt']))
        if data['fast']:
            stats=data['fast'][0]['layout']
            print(name,'projected',stats['direct'],'of',stats['direct']+stats['legacy'])
        job=H/'jobs'/Path(data['index']['path']).parent.name
        end=list(map(json.loads,(job/'events.jsonl').open()))[-1]
        assert end['event']=='exit' and end['code']==0 and not end['error']
    for r in collect():
        for k in ('ready','sent','block_only','tagged','inclusive_starts'):assert abs(r[k]-r['old_'+k])<1e-6
    print('All completed short checks validated.')
if __name__=='__main__':main()
