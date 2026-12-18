"""Cross-check resolver events against exact workflow, catalog and native worker evidence."""
from collections import Counter, defaultdict
from report import D, business, fetch, dump, json, Path, hashlib
import sys

def rows(event):
    summary = fetch(event['summary'])
    app = summary['cell']['app']
    assert summary['passed'] and summary['native_and_physical_oracles_passed']
    assert all(rc==0 for _,rc in event['children'])
    assert len(summary['workflows'])==1
    evidence = fetch(summary['block_evidence'])
    catalog = fetch(summary['catalog'])
    desc = [b['descriptor'] for w in catalog['walkers'] if w['walker'] in business[app] for b in w['blocks']]
    lines = {m['line'] for block in desc for m in block['members']}
    other = {'typo3_menu':{29,46}, 'contao_navigation':{37}}.get(app,set())
    assert not lines & other
    assert lines and {b['kind']for b in desc} in ({'output_tree'},{'finite'})
    tree = desc[0]['kind']=='output_tree'
    if tree: assert len(desc)==1
    data = Path(event['probe']['path']).read_bytes()
    assert hashlib.sha256(data).hexdigest()==event['probe']['sha256']
    logical=defaultdict(Counter)
    for raw in data.splitlines():
        x=json.loads(raw)
        assert x['pid']==summary['business_pid']
        assert x['site'] is not None, x
        site=x['site'][2]
        assert site in lines|other, x
        logical[x['request']][site]+=1
    reqs=summary['workflows'][0]['business_requests']
    assert set(logical)=={q['request_id']for q in reqs}
    for q in reqs:
        k=q['request_id']
        jobs=[j['native_event'] for j in evidence['job_events'] if j['phase']=='started' and j['origin_request_id']==k]
        ids=[j.get('sql_region_instance_id') for j in jobs if j.get('sql_region_instance_id')]
        blocks=[j.get('sql_block_instance_id') for j in jobs if j.get('sql_block_instance_id')]
        assert len(set(ids))==len(ids)
        counts=logical[k]
        covered=sum(counts[line]for line in lines)
        if tree:
            assert covered and len(jobs)==1 and not ids
            dynamic=1
        else:
            dynamic=covered
            assert len(ids)==1
        if app in ('typo3_menu','contao_navigation'):
            traces=[t for s in summary['mechanism']['scopes'] if s['request_id']==k for t in s['region_traces']]
            assert len(traces)==1 and not traces[0]['censored']
            assert dynamic==traces[0]['native_site_executions']
        yield dict(version=event['tag'],app=app,operation=q['operation_id'],accesses=sum(counts.values()),
                   sqlblock_templates=len(desc),dynamic_blocks=dynamic,outside=sum(counts.values())-covered,
                   regions=len(ids),tree_jobs=len(jobs) if tree else 0,source_line_counts=json.dumps(counts,sort_keys=True),
                   probe_sha256=event['probe']['sha256'],catalog_sha256=summary['catalog']['sha256'])

if __name__=='__main__':
    events=[json.loads(l) for l in (D/'events.jsonl').read_text().splitlines()]
    results=[r for e in events if e.get('count_accepted','').split('-')[2:3]==[sys.argv[1]] for r in rows(e)]
    assert len(results)==26
    stats={}
    for ver,app in sorted({(r['version'],r['app'])for r in results}):
        part=[r for r in results if (r['version'],r['app'])==(ver,app)]
        vec=[sum(r[k]for r in part)for k in ('accesses','dynamic_blocks','outside','regions','tree_jobs')]
        print(ver,app,vec)
        stats[ver,app]=vec
    for a in ['jdrive','watershed','openfga_check']:
        assert stats['before',a]==stats['trial2',a]
    dump(D/sys.argv[2]/'counts.csv',results)
