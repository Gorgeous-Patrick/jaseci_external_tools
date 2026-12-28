"""Reopen verified archives after capture. No query, timing, or model changes."""
from layout import *
import sys,shlex,subprocess,gzip,math
from collections import Counter
sys.path.insert(0,str(F))
import supp_results as prev
sys.path.insert(0,str(R/'visitweave-large-db-fig7-20261216'))
import classify
sys.path.insert(0,str(R/'visitweave-supplemental-recovery-20261217'))
from rw_shapes import RW
remote=prev.REMOTE.replace("    out['pid']=",r"""    import re,collections
    shapes=collections.Counter()
    for w in v['workflows']:
     if w['phase']!='evaluation':continue
     for q in w['business_requests']:
      assert q['post_response_drain']['pending']==0 and q['server_record']['passed']
      for e in q['server_record']['protocol_exchanges']:
       sql,=e['sqls']
       shapes[re.sub(r'\s+',' ',re.sub(r"'(?:''|[^'])*'","'?'",sql)).strip()]+=1
    out['shapes']=dict(shapes)
    out['pid']=""")
def proof(directory,app):
    v=js(directory/'measurement.json')
    assert v['stage']=='main'
    ar=directory/'archive'
    receipt=js(ar/'saved-closed.json')
    q=get_request(receipt['summary'],ref(ar/'verified.json'))
    return v,q
def get_request(summary,archive):
    a=prev.get(archive);m=prev.get(a['restore_map'])
    assert a['passed'] and a['verified_members']==len(m['files']) and a['restore_map']['sha256']==a['map_sha256']
    win,=[z for z in m['files'] if z['relative'].endswith('/workflows.jsonl.gz')]
    sm,=[z for z in m['files'] if z['path']==summary['path']]
    assert sm['sha256']==summary['sha256']
    return dict(path=a['path'],archive_sha=a['sha256'],wanted={sm['relative']:['summary',sm['sha256']],win['relative']:['windows',win['sha256']]})
def fetch(tasks):
    dst=Y/'check';dst.mkdir(exist_ok=True)
    missing=[q for q in tasks if not (dst/(q['archive_sha']+'.json.gz')).exists()]
    for i in range(0,len(missing),6):
        group=missing[i:i+6]
        res=subprocess.run(prev.ssh()+[shlex.join(['python3','-c',remote])],input=json.dumps(group),text=True,stdout=subprocess.PIPE,timeout=900,check=True)
        for q,ln in zip(group,res.stdout.splitlines(),strict=True):
            v=json.loads(ln);assert v['archive_sha']==q['archive_sha']
            with gzip.open(dst/(q['archive_sha']+'.json.gz'),'xb') as f:f.write(ln.encode())
        print('archives verified',i+len(group),len(missing),flush=True)
def readback(q):
    v=json.load(gzip.open(Y/'check'/(q['archive_sha']+'.json.gz')))
    assert v['archive_sha']==q['archive_sha']
    return v
def main_inputs():
    for p in sorted((Y/'jobs').glob('*/done.json')):
        d=js(p);v=prev.get(d['measurement'])
        assert prev.get(d['verified'])['passed']
        if v['stage']=='main':yield proof(p.parent,v['app'])
def supp_inputs():
    for p in sorted((Y/'supplement/closed').glob('*-main-*.json')):
        v=js(p)
        yield v,prev.request(v)
def validate(q,ev,n):
    v=readback(q); ws=v['windows']
    assert [w['phase']for w in ws]==['cold','warmup','warmup']+['evaluation']*n
    for k,t in ev['totals'].items():
        if t is not None:assert math.isclose(sum(w[k]for w in ws[3:]),t,rel_tol=1e-8,abs_tol=1e-7)
    assert sum(v['shapes'].values())==ev['totals']['exchanges']
    return v
def shape(app,sql,legacy,views):
    key=hashlib.sha256(json.dumps([sql]).encode()).hexdigest()
    if app.endswith('_rw') and key in RW:return RW[key][:2]
    if 'LEFT JOIN LATERAL' in sql:
        src=(X/'ports'/app/'business.js').read_text()
        expr=' '.join(src.split('query(`')[1].split('`')[0].split())
        assert sql==expr.replace(':origin',"'?'").replace(':actor',"'?'"),(app,sql)
        return 'combined','Frozen correlated query returns relation and target fields'
    import re
    view=re.search(r' FROM "(vw_ext_[a-z0-9_]+)"',sql)
    if view and view[1].startswith('vw_ext_'+app+'_') and sql.startswith('SELECT '):
        ddl=(R/'visitweave-manual-20261222/views'/(app+'.sql')).read_text()
        assert 'CREATE VIEW '+view[1]+' AS' in ddl and 'JOIN anchors n ON n.id=e.dst' in ddl
        return 'combined',view[1]
    if app in ('typo3_menu','contao_navigation'):
        views=js(D/'menus/capture'/('typo3_menu' if app=='typo3_menu' else 'departments')/'views.json')['views']
        if sql.startswith('SELECT DISTINCT("parent_id") AS "parent_id" FROM "vw_menu_child" AS "Child" WHERE '):
            assert views['vw_menu_child']['category']=='combined' and "->>'parent_id'" in views['vw_menu_page']['definition']
            assert 'JOIN vw_menu_page p ON p.id=e.dst' in views['vw_menu_child']['definition']
            assert sql.endswith('"Child"."enabled" = true;' if app=='typo3_menu' else '"Child"."published" = true AND "Child"."hidden" IS NOT true;')
            return 'combined','Child relationship + projected business parent_id property, not an anchor ID'
    cat,reason=legacy([sql],views)
    return cat,str(reason)
def audit():
    legacy=classify.classifiers();views=js(classify.SCALE/'fig7-view-registry-v1.json')['views']
    shapes={}
    for v,q in list(main_inputs())+list(supp_inputs()):
        main='app' in v
        app=v['app'] if main else v['cell']['app']
        r=validate(q,(v['phases'] if main else v['metric'])['evaluation'],8 if main else 3)
        for sql in r['shapes']:
            if (app,sql) in shapes:continue
            try:shapes[app,sql]=shape(app,sql,legacy,views)
            except Exception as err:print(app,sql[:120],str(err)[:95]);shapes[app,sql]=('unknown','')
    print(Counter(x[0]for x in shapes.values()))
    assert not any(x[0]=='unknown'for x in shapes.values())
    return shapes
if __name__=='__main__':
    if 'fetch' in sys.argv:fetch([q for v,q in list(main_inputs())+list(supp_inputs())])
    audit()
