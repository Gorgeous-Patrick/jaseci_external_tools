"""Partition the 21 audited workflows by compiled structure, without runtime scheduling."""
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run without -O")

def replay(record):
    plan=record['plan']
    templates={x['id']:x for x in plan['blocks']}
    region=plan['region']
    declared={tuple(s):b['id'] for b in templates.values() for s in b['sites']}
    fallback={(m,line):why for m,line,why in plan['fallbacks']}
    assert len(declared)==sum(len(b['sites']) for b in templates.values())
    assert set(declared).isdisjoint(fallback)
    if region:
        assert set(region['ids'])<=templates.keys() and region['entry'] in region['ids']
        if region['kind']=='conditional_visit_graph':
            reachable={region['entry']}
            for _ in region['ids']:
                reachable.update(t['target'] for t in region['transitions'] if t['source'] in reachable)
            assert reachable==set(region['ids'])
        else:
            assert region['kind']=='recursive_calls'
    else:
        assert len(templates)==1 and next(iter(templates.values()))['kind']=='output_tree'
    block_ids,region_ids={},{}
    assignments=[]
    within_ids={}
    unframed=set()
    active={}
    roots=set()
    frames={}
    resumed={}
    in_regions=set()
    for i,(op,scope,frame,method,line) in enumerate(record['events']):
        site=(method,line)
        bid=declared.get(site)
        part=(op,scope)
        assert bid or site in fallback,site
        if frame is not None:
            assert frames.setdefault(frame,(part,method))==(part,method)
        if bid is None or region and bid not in region['ids']:
            # A noncatalogued read or an independent nonrecursive read.
            if bid is not None:
                assert templates[bid]['kind']=='finite' and len(templates[bid]['sites'])==1
            block=('one',i)
            group=('single',block)
        elif not region:
            # One output-tree entry per nonempty traversal, including each side of a write.
            block=('tree',part,bid)
            group=('single',block)
        elif region['kind']=='conditional_visit_graph':
            assert len(templates[bid]['sites'])==1
            if part not in in_regions:
                assert bid==region['entry']
                in_regions.add(part)
            block=('member',i)
            group=('visit',part,region['id'])
        elif region['forecast']=='activation':
            # A recursive call frame can resume after descendants. Its child
            # lookups all belong to that same frame's membership read.
            assert frame is not None and region['ids']==[bid]
            root,child=templates[bid]['sites']
            assert region['rules'][1]['origin_rule']==0
            block=('frame',part,bid,frame)
            if list(site)==root:
                assert block not in roots
                roots.add(block)
            else:
                assert list(site)==child and block in roots
            group=('outer-call',part,region['id'])
        else:
            # Each parent lookup calls the helper exactly once on parents[0].
            # First attribute read without such an incoming edge starts a new chain.
            assert region['forecast']=='continuation' and frame is not None
            assert len(region['ids'])==2 and region['rules'][1]['conditional_transition']
            block=('call-site',part,bid,frame)
            assert block not in block_ids
            if bid==region['entry']:
                group=resumed.pop(part,('root-call',part,frame))
                active[part]=(frame,group)
            else:
                assert part not in resumed and active[part][0]==frame
                group=active[part][1]
                resumed[part]=group
        b=block_ids.setdefault(block,len(block_ids)+1)
        r=region_ids.setdefault(group,len(region_ids)+1)
        # Restrict the dynamic block to one invocation, even across nested calls.
        # A missing frame is unambiguous only for a single-read block.
        if frame is None:
            unframed.add(b)
        key=(part,frame,b)
        within=within_ids.setdefault(key,len(within_ids)+1)
        assignments.append([within,b,r])
    assert not resumed
    assert set(declared)|set(fallback)=={(e[3],e[4]) for e in record['events']}
    # Each read maps to exactly one block, and each block to one region.
    parent={}
    for _,b,r in assignments:
        assert parent.setdefault(b,r)==r
    bv=Counter(x[1] for x in assignments)
    rv=Counter(parent.values())
    assert all(bv[b]==1 for b in unframed), "missing invocation in multi-read block"
    intra=len(within_ids)
    n=len(assignments)
    assert n>=intra>=len(bv)>=len(rv)>0
    assert len(bv)==sum(rv.values())
    counts=dict(app=record['app'],case_id=record['case_id'],label=record['label'],
                accesses=n,within_call=intra,sqlblocks=len(bv),sqlregions=len(rv),
                one_read_blocks=sum(v==1 for v in bv.values()),
                implicit_singleton_blocks=sum((m,l) in fallback for _,_,_,m,l in record['events']),
                one_block_regions=sum(v==1 for v in rv.values()),
                multi_block_regions=sum(v>1 for v in rv.values()))
    return counts,assignments

def write(folder,rows):
    with (folder/'graph-counts.csv').open('x',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)

def main(folder,save):
    with gzip.open(folder/'input.jsonl.gz','rt') as f:
        data=list(map(json.loads,f))
    assert len({v['app'] for v in data})==len(data)==21
    results=[replay(v) for v in data]
    rows=[v[0] for v in results]
    path=folder/'assignments.jsonl.gz'
    assignments=[{'app':row['app'],'groups':groups} for row,groups in results]
    if save:
        write(folder,rows)
        with path.open('xb') as stream, gzip.GzipFile(fileobj=stream, mode='wb', filename='', mtime=0) as f:
            for x in assignments:
                f.write((json.dumps(x,separators=(',',':'))+'\n').encode())
    else:
        with (folder/'graph-counts.csv').open(newline='') as f:
            assert list(csv.DictReader(f))==[{k:str(v) for k,v in row.items()} for row in rows]
        with gzip.open(path,'rt') as f:
            assert list(map(json.loads,f))==assignments
    print('Verified',len(rows),'workflows,',sum(r['accesses']for r in rows),'reads')

if __name__=='__main__':
    main(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent,'--write' in sys.argv)
