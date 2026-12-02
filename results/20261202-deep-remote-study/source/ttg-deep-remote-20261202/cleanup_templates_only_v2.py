"""Additive final cleanup ONLY: exact successful v5 registry, never samples/old TPCH."""
import argparse,hashlib,json,re
from pathlib import Path
from smoke import E,OWN,admin,rpc,ref,write
PLAN=E/'plan-v5/plan.json';REGISTRY=E/'template-registry-v5.json';PRIOR=E/'template-cleanup-v1.json';OUT=E/'template-cleanup-only-v2'
def read(p):return json.loads(Path(p).read_text())
def checked(r):assert ref(Path(r['path']))==r;return Path(r['path'])
def entries():
    plan=read(PLAN);registry=read(REGISTRY);prior=read(PRIOR);already={d['database']for d in prior['dropped']};result=[]
    assert len(registry)==21 and len(already)==20 and prior['stopped']['after']['pg_status']==3 and not prior['stopped']['after']['pidfile_exists']
    old_tpch=read(E/'template-registry-v4.json')['tpch-sf001']['database']
    for key,t in registry.items():
        assert t['passed']and(t['plan']==ref(PLAN)or t.get('carry_to_plan')==ref(PLAN))
        root=E/('templates-v5'if key=='tpch-sf001'else'templates-v1')
        path=checked(t['receipt']);assert path.resolve()==(root/key/'template.json').resolve()and path.is_relative_to(root)
        receipt=read(path);assert receipt['passed']and receipt['state_verified']and receipt['database']==t['database']and receipt['fixture_key']==key
        assert re.fullmatch(r'ttg_tpl_[0-9a-f]{12}',t['database'])and t['database']!=old_tpch
        if t['database']in already:
            match=next(d for d in prior['dropped']if d['database']==t['database']);assert match['active0']['rows']==[[0]]and match['drop']['ok']
        result.append(dict(key=key,database=t['database'],receipt=t['receipt'],allowed_root=str(root),action='verify_absent_only'if t['database']in already else'active0_ownercheck_then_drop'))
    assert [r['key']for r in result if r['action']=='active0_ownercheck_then_drop']==['tpch-sf001']
    return plan,result,old_tpch
def prepare():
    assert not OUT.exists();OUT.mkdir();plan,rows,protected=entries()
    value=dict(passed=True,source=ref(Path(__file__)),plan=ref(PLAN),registry=ref(REGISTRY),original_failed_cleanup=ref(PRIOR),remote_owner=plan['remote_owner'],entries=rows,
        protected_old_TPCH_template=protected,failed_or_unlisted_databases='NEVER queried for drop; all untouched',private_contexts='Contents never read/hashed/deleted',
        mutations=1,already_completed_no_repeat_drop=20)
    write(OUT/'allowlist.json',value);print(json.dumps(dict(prepared=True,allowlist=ref(OUT/'allowlist.json'),source=value['source'],pending_drop=rows[-1]['database'])),flush=True)
def execute():
    allow=read(OUT/'allowlist.json');assert ref(Path(__file__))==allow['source'];checked(allow['plan']);checked(allow['registry']);checked(allow['original_failed_cleanup'])
    plan,rows,protected=entries();assert rows==allow['entries']and protected==allow['protected_old_TPCH_template']
    for name,digest in plan['files'].items():assert ref(Path(name))['sha256']==digest
    owner=plan['remote_owner'];result=dict(passed=False,allowlist=ref(OUT/'allowlist.json'),verified_absent=[],dropped=[],protected_failed_and_unlisted=True)
    try:
        before=rpc('status',owner);assert before['pg_status']==3 and not before['pidfile_exists'];result['before']=before;result['start']=rpc('start',owner)
        user=admin('SELECT current_user')['rows'][0][0]
        for row in rows:
            name=row['database'];observed=admin("SELECT datname, datdba::regrole::text FROM pg_database WHERE datname='"+name+"'")
            if row['action']=='verify_absent_only':assert observed['rows']==[];result['verified_absent'].append(name);continue
            assert observed['rows']==[[name,user]],'Pending template missing/ownership differs; no deletion'
            active=admin("SELECT count(*) FROM pg_stat_activity WHERE datname='"+name+"'");assert active['rows']==[[0]]
            dropped=admin('DROP DATABASE '+name);result['dropped'].append(dict(database=name,owner=user,active0=active,drop=dropped));write(OUT/'execution.json',result)
        assert len(result['dropped'])==1 and len(result['verified_absent'])==20;result['passed']=True
    finally:
        result['stopped']=rpc('stop',owner);write(OUT/'execution.json',result)
    print(json.dumps(dict(passed=True,result=ref(OUT/'execution.json'),dropped=1,already_absent=20)),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');a=p.parse_args();execute()if a.execute else prepare()
