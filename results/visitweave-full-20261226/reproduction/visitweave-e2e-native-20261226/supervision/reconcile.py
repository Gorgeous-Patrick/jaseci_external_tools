"""Read-only check of archived cell receipts and independent E2E arithmetic."""
import csv, hashlib, json, math, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
if not __debug__:
    raise RuntimeError("assertions required")
src = Path(__file__).resolve().parents[1]
root = src.parents[1]/'project-notes'/'measurements'/src.name

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def load(path):
    return json.loads(Path(path).read_bytes())

def verify(ref):
    assert digest(ref['path']) == ref['sha256'], ref['path']
    return Path(ref['path'])

def audit():
    planfile = root/'plan-menus-first.json'
    seq = load(planfile)
    assert digest(planfile)==load(root/'n26a-start.json')['plan_sha256']
    arms = ['off','base','adaptive','adaptive-one']
    counts = Counter()
    archived = set()
    stats = defaultdict(dict)
    usage = Counter()
    shortcut = Counter()
    for idx in seq['order']:
        item = seq['items'][idx]
        key, app, phase = (item[k] for k in ('key','app','stage'))
        mode = item['cell']['mode']
        f = root/'accepted'/(key+'.json')
        if not f.exists():
            break
        r = load(f)
        assert r['item']==item and r['passed']
        a = load(verify(r['archive']))
        assert a['passed'] and a['sha256'] not in archived
        archived.add(a['sha256'])
        files = load(verify(a['restore_map']))['files']
        assert len(files)==a['verified_members'],key
        assert any(x['path']==r['summary']['path'] and x['sha256']==r['summary']['sha256'] for x in files),key
        assert sum(x['path'].endswith('/skip-proof.json') for x in files) == int(mode=='base'),key
        if mode=='base':
            assert r['shortcut']['sha']==digest(src/'native_checkpoint.py')
            if phase=='main':
                shortcut[app]+=sum(r['shortcut'][k] for k in ('entry','resume','after'))
        else:
            assert r['shortcut'] is None
        events = [json.loads(s) for s in verify(r['log']).read_text().splitlines()]
        assert [e['code'] for e in events if e['event']=='exit']==[0]
        assert events[-1]['event']=='verified' and events[-1]['sha']==a['sha256']
        counts[phase]+=1
        ws = r['workflows']
        expected = ['cold','evaluation'] if phase=='pilot' else ['cold']+['warmup']*2+['evaluation']*8
        assert [w['phase'] for w in ws]==expected,key
        for w in ws:
            ops = w['operations']
            assert ops and all(math.isfinite(o['http_ms']) and o['http_ms']>0 for o in ops)
            assert math.isclose(w['http_ms'],sum(o['http_ms'] for o in ops),abs_tol=1e-6)
            assert mode!='off' or all(not o['bg'] for o in ops)
            usage[phase+'_http']+=len(ops)
            if phase=='main' and w['phase']=='evaluation':
                usage['included_http']+=len(ops)
        if phase=='main':
            proc = stats[app,mode]
            rep = item['cell']['repeat']
            assert rep not in proc
            proc[rep] = st.mean(sum(op['http_ms'] for op in w['operations']) for w in ws[3:])
    complete = len(archived)==336
    print(json.dumps(dict(accepted=len(archived),**counts,**usage,all_cells=complete),sort_keys=True))
    if not complete:
        assert '--final' not in sys.argv
        return
    final = load(root/'complete.json')
    assert final['passed'] and verify(final['plan'])==planfile
    assert archived==set(final['archive_shas']) and counts=={'pilot':84,'main':252}
    for entry in final['files']:
        verify(entry)
    with (root/'results/e2e.csv').open() as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==len(stats)==84 and set(stats)=={(r['app'],r['mode']) for r in rows}
    for r in rows:
        v=stats[r['app'],r['mode']]
        assert set(v)=={0,1,2}
        for name,func in [('e2e_ms',st.mean),('min_ms',min),('max_ms',max)]:
            assert math.isclose(func(v.values()),float(r[name]),abs_tol=1e-7)
    print('Verified 84 process means and ranges; Base hook bypasses across main processes:',dict(shortcut))

if __name__ == '__main__':
    audit()
