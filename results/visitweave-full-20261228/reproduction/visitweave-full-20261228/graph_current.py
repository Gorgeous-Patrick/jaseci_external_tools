"""Project paired workflow evidence onto compiler sites, without job or cache data."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

W=Path(__file__).resolve().parents[2]
T=W/'project-notes/measurements/visitweave-menu-large-20261218/run1'
E=Path('/home/baichuan/TTG-VLDB/evidence')
if not __debug__:
    raise RuntimeError("verification requires assertions")

def read(p):
    return json.loads(Path(p).read_bytes())

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def checked(ref):
    p=Path(ref['path'])
    assert digest(p)==ref['sha256'],p
    return p

def ordinary(ref, baseline):
    rc=read(checked(ref))
    s=read(checked(rc['summary']))
    assert rc['passed'] and rc['source_after_passed'] and s['passed'] and s['native_and_physical_oracles_passed']
    assert s['native_access_vector_sha256']==baseline['native_access_vector_sha256']
    raw=read(checked(s['refs']['raw']))
    assert raw['dropped']==0
    seq=[]
    scopes=0
    frames={}
    ids=[x['operation_id'] for x in s['operation_receipts']]
    assert len(ids)==len(set(ids))
    for x in raw['events']:
        if x['kind']=='sql_block_snapshot':
            assert x['snapshot_status']=='captured'
            scopes+=1
            continue
        assert x['kind']=='native_access' and x['status']=='returned' and x['frame_status']=='tracked'
        f=x['invocation_id']
        assert f
        seq.append([ids.index(x['operation_id']),scopes,frames.setdefault(f,len(frames)+1),
                    x['function'].split('.')[-1],x['source_line']])
    assert len(seq)==int(baseline['native_accesses'])
    return seq,s['refs']['catalog'],dict(receipt=ref['sha256'],summary=rc['summary']['sha256'],trace=s['refs']['raw']['sha256'])

def menu(name,mode):
    p,=T.glob('*/formal-cell-count-main-'+name+'-0-'+mode)
    proof=read(p.parent/'receipt.json')
    assert proof['passed'] and checked(proof['summary'])==p/'summary.json'
    s=read(p/'summary.json')
    assert s['mode']==mode and s['passed'] and s['native_and_physical_oracles_passed']
    w,=s['workflows']
    ids=[q['request_id'] for q in w['business_requests']]
    seq=[]
    with checked(proof['probe']).open() as f:
        for e in map(json.loads,f):
            assert e['pid']==s['business_pid']
            op=ids.index(e['request'])
            # No frame ID in this observer. The only emitted rule is single-member.
            seq.append([op,op,None,*e['site'][1:],e['seam'],e['origin_ids']])
    return seq,s['catalog'],dict(receipt=digest(p.parent/'receipt.json'),summary=proof['summary']['sha256'],trace=proof['probe']['sha256'])

def compile_sites(cat,seq):
    assert cat['passed']
    files=[checked(f) for f in cat['source_refs']] if 'source_refs' in cat else [Path(cat['source'])]
    lines={p.name:p.read_text().splitlines() for p in files}
    assert len(lines)==len(files)
    methods={(x[3],x[4]) for x in seq}
    plans=[]
    for w in cat['walkers']:
        blocks=[]
        for b in w['blocks']:
            d=b['descriptor']
            sites=[]
            for m in d['members']:
                maps=[z for z in b.get('member_source_map',[]) if z['member_id']==m['member_id']]
                if maps:
                    z,=maps
                    assert z['block_id']==b['block_id'] and digest(z['source_file'])==z['source_sha256']
                    method=z['ability']
                    line=z['line']
                    if m.get('line'):assert m['line']==line
                else:
                    method=m.get('ability',d.get('ability'))
                    line=m.get('line')
                sites.append([method,line])
            blocks.append(dict(id=b['block_id'],kind=d['kind'],sites=sites))
        if any(tuple(x) in methods for b in blocks for x in b['sites']):
            plans.append((w,blocks))
    (w,blocks),=plans
    assert len(w.get('regions',{}))<=1
    region=next(iter(w['regions'].values()),None)
    declared={tuple(x) for b in blocks for x in b['sites']}
    assert len(declared)==sum(len(b['sites']) for b in blocks)
    assert declared<=methods,(w['walker'],declared,methods)
    text='\n'.join('\n'.join(x) for x in lines.values())
    # Scope of this replay: recognize only the audited bodies. Never silently
    # turn an unknown or ambiguous source site into a singleton.
    extra=sorted(methods-declared)
    fallbacks=[]
    for method,line in extra:
        source=lines['server.jac'][line-1].strip()
        if method=='read' and 'HasAttribute' in source and 'attribute_name' in source:
            reason='user_attribute'
        elif method=='read' and source=='parents = [page <-:NavChild:<-[?:NavPage]];':
            reason='inherited_protection_ancestor'
        elif method=='read' and '<-:MenuChild:' in source:
            reason='rootline'
        elif method=='display' and ('[children ->:MenuChild:' in source or '[pages ->:NavChild:' in source):
            reason='native_frontier_batch'
        else:
            raise AssertionError((method,line,source))
        fallbacks.append([method,line,reason])
    detail={}
    if region and region['kind']=='recursive_calls':
        helper=region['helper']
        cert=w['recursive_calls'][helper]
        rules=cert['rules']
        assert len(rules)==2 and [r['rule_id'] for r in rules]==[0,1]
        if region['forecast_target']=='activation':
            assert text.count('self.'+helper+'(')==2 and 'self.expand(here);' in text
            assert 'for member in members' in text and 'if child.is_set { self.expand(child); }' in text
            assert rules[1]['origin_rule']==0 and not rules[1]['conditional_transition']
        else:
            assert region['forecast_target']=='continuation' and rules[1]['conditional_transition']
            assert text.count('self.'+helper+'(')==2 and 'self.group_values(group)' in text
            assert 'values.update(self.group_values(parents[0]));' in text
            assert 'if len(parents) != 1' in text
        detail=dict(helper=helper,forecast=region['forecast_target'],rules=rules)
    if region and region['kind']=='conditional_visit_graph':
        assert region['transitions'] and all(t['possible'] for t in region['transitions'])
        detail=dict(transitions=region['transitions'])
        if fallbacks:
            assert text.count('menu spawn ')==1
    return dict(walker=w['walker'],blocks=blocks,region=None if not region else
          dict(kind=region['kind'],id=region['region_id'],entry=region['entry_block'],ids=region['block_ids'],**detail),
          fallbacks=fallbacks,files={p.name:digest(p) for p in files})

def project():
    refs={(r['app'],r['mode']):r['receipt'] for r in read(E/'current-large-db/counts/inputs.json')['captures']}
    with (E/'current-access-fusion.csv').open() as f:
        baselines={r['case']:r for r in csv.DictReader(f)}
    for r in read(E/'current-e2e-performance.json'):
        if r['mode']!='off':continue
        app=r['app']
        b=baselines[r['case_id']]
        if (app,'base') in refs:
            x,c,xt=ordinary(refs[app,'base'],b)
            y,_,yt=ordinary(refs[app,'off'],b)
            assert [[*z[:1],*z[2:]] for z in x]==[[*z[:1],*z[2:]] for z in y],app
        else:
            n=r['case_id'].split('/')[-1] if app=='contao_navigation' else app
            x,c,xt=menu(n,'base')
            y,_,yt=menu(n,'off')
            assert x==y
            x=[z[:5] for z in x]
        assert len(x)==int(b['native_accesses'])
        cat=read(checked(c))
        plan=compile_sites(cat,x)
        if app.endswith('_rw'):
            source=next(checked(f) for f in cat['source_refs'] if f['path'].endswith('/server.jac')).read_text()
            assert source.index('before spawn here;')<source.index('mark_dirty(')<source.index('after spawn here;')
            assert len(set(z[1]for z in x))==2
        print(app,len(x),plan['walker'],plan['fallbacks'])
        yield dict(app=app,label=r['label'],case_id=r['case_id'],off=yt,base=xt,catalog=c['sha256'],plan=plan,events=x)

if __name__=='__main__':
    data=list(project())
    assert len(data)==21
    with gzip.open(sys.argv[1],'xt') as f:
        for row in data:
            print(json.dumps(row,separators=(',',':')),file=f)
