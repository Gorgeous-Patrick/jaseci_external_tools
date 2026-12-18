"""Measure the actual no-change tool outputs, Jac Off and Jac Adaptive."""
import sys, os, json, signal, time, gzip, base64, hashlib, secrets, types, tomllib
from pathlib import Path
from uuid import UUID
here=Path(__file__).resolve().parent
root=here.parents[1]
sys.path.extend([str(here.parent/'visitweave-menu-sanity-20261218'),str(root/'jaseci_external_tools')])
import study as s
assert Path(s.ro.__file__).parent==here
j=s.j
read,write,log=s.read,s.write,s.log
D=s.D=root/'project-notes/measurements'/here.name
cap=D/'capture'
G=s.G
driver=j._module('_menu_serial',here.parent/'visitweave-large-db-external-20261216/serial_driver.py')
ana=j._module('_menu_account',G/'analyze_cell.py')
parent=D.parent/'visitweave-menu-sanity-20261218/trial2'
names=s.apps=['typo3_menu','contao_navigation','departments']
modes=s.modes=['off','adaptive','adaptive-one']
arms=['reformulator','jac-off','jac-adaptive-wait']
s.cases=[dict(case_id=a+'/'+b,app=a,scale=b,adapter_module=c)for a,b,c in [
    ('typo3_menu','moderate','conditional_candidate_ports.typo3_menu.prepare'),
    ('contao_navigation','moderate','conditional_candidate_ports.contao_navigation.prepare'),
    ('contao_navigation','departments','shapes')]]
j.set_case_registry(s.cases)
def check():
    s.validate('capture')
    for x in read(D/'plan.json')['sources']:assert j.ref(x['path'])==x,x['path']
    s.check()
def run(i,r,arm,stage):
    a=names[i];app=s.cases[i]['app'];p=cap/a;priv=D/a
    ctx=read(priv/'context.json');v=cap/'version.json'
    pr=s.bind(i,'capture')
    name=f'formal-cell-{stage}-{i}-{r}-{arm}'
    sample=p/name;assert not sample.exists()
    rm=s.remote;rm.cell=name;rm.stage='dbtime'
    kids=[]
    counts=read(D/'plan.json')['counts'] if stage.startswith('main') else dict(cold=1,warmup=0,evaluation=1)
    cell=dict(arm=arm,app=a,case_id=pr.case['case_id'],repeat=r,cell_id=name)
    common=dict(route={'local_port':55436},children=kids,version_plan_ref=j.ref(v),configs={m:priv/(m+'.toml')for m in modes},
                auth=read(priv/'auth.json'),context=ctx,admin=s.admin,counts=counts,cell=cell,check=s.check)
    log(start=name);start=time.monotonic()
    signal.alarm(300)
    db='vwref_cand_menu_'+str(i)
    if arm.startswith('jac-'):
        summary=j.run_one_cell(rm,read(v),pr,sample,db,mode='off' if arm=='jac-off' else ('adaptive-one' if arm=='jac-adaptive-one-wait' else 'adaptive'),catalog_ref=j.ref(p/'catalog.json'),**common)
    else:
        directory=here/'analysis/v1'/app/('before' if arm=='sequelize_original' else 'generated')
        expected=read(pr.source_dir/'expected.json')
        def request_body(case,op,context):
            assert case==cell['case_id'] and context==ctx
            return dict(op['body'],target_id=str(UUID(ctx['mapping'][op['target_key']])))
        def compare(case,envelope,op,context):
            assert case==cell['case_id'] and context==ctx
            assert json.dumps(envelope,sort_keys=True)==json.dumps({'reports':[expected[op['op_id']]]},sort_keys=True),op['op_id']
        sys.modules['suite_bridge']=types.SimpleNamespace(request_body=request_body,compare=compare)
        secret=tomllib.loads((priv/'off.toml').read_text())['scale']['jwt']['secret']
        summary=driver.run_one_cell(rm,read(v),pr,sample,db,arm=arm,app_directory=directory,
            workload=cell['case_id'],jwt_secret=secret,request_timeout=120,server_source=G/'server.js',
            environment={'NODE_PATH':str(here.parent/'visitweave-reformulator-20261211/js/node_modules')},**common)
    assert summary['passed'] and summary['native_and_physical_oracles_passed'] and not summary['cleanup_errors']
    assert len(kids)==3 and all(q.poll()==0 for q in kids)
    rr=rm.rpc('readlog',record=False)
    payload=base64.b64decode(rr['content'])
    assert hashlib.sha256(gzip.decompress(payload)).hexdigest()==rr['sha']
    with (sample/'pg.log.gz').open('xb') as f:f.write(payload)
    augmented=write(sample/'accounting.json',dict(summary,fig7_view_registry=j.ref(p/'views.json')))
    result=ana.analyze_cell(sample/'accounting.json',sample/'pg.log.gz',sample/'analysis')
    assert result['server_processing_complete'] and not result['sql_error'] and not result['sql_skipped']
    signal.alarm(0)
    log(accepted=name,seconds=round(time.monotonic()-start,2),children=[(q.pid,q.poll()) for q in kids],
        summary=j.ref(sample/'summary.json'),analysis=j.ref(sample/'analysis/summary.json'))
if __name__=='__main__':
    os.umask(0o077)
    def expired(*args):raise TimeoutError('300s watchdog')
    signal.signal(signal.SIGALRM,expired);signal.signal(signal.SIGTERM,expired)
    log(launch=sys.argv)
    check()
    assert sys.argv[1]=='main-dept1'
    priv=D/'departments'
    jwt=tomllib.loads((priv/'off.toml').read_text())['scale']['jwt']['secret']
    j.write_mode_config(priv/'adaptive-one.toml','adaptive-one-wait',jwt)
    arms.append('jac-adaptive-one-wait')
    schedule=[dict(i=2,r=r,arm=arms[(k+r)%4]) for r in range(3) for k in range(4)]
    plan=dict(parent=j.ref(D/'plan.json'),selection='Contao 781 departments only',driver=j.ref(__file__),
              counts=read(D/'plan.json')['counts'],schedule=schedule)
    write(D/'department-plan.json',plan)
    s.remote=s.ro.Remote(D/'remote')
    try:
        for row in schedule:run(**row,stage=sys.argv[1])
        check()
        assert plan['driver']==j.ref(__file__) and plan['parent']==j.ref(D/'plan.json')
        status=s.remote.rpc('status')
        assert status['pg_status']==3 and not status['pidfile_exists']
        log(stopped=status,capacity=s.remote.rpc('capacity'))
    except BaseException as e:
        signal.alarm(0)
        log(error=str(e)[:240])
        log(stopped=s.remote.rpc('stop'))
        raise
    log(finished=True)
