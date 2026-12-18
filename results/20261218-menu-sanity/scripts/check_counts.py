"""Run a fresh, unscored workflow with a resolver observer on the dedicated instance."""
import study as s
import os
import signal
import sys


def capture(stage, i, tag):
    p = s.D/tag/s.apps[i]
    private = s.D/s.apps[i]
    pr = s.bind(i, tag)
    version = s.read(p.parent/'version.json')
    version['python_paths'].append(str(s.W))
    version['observer_installers'].append(dict(module='demand_probe'))
    version['diagnostic'] = s.j.ref(s.W/'demand_probe.py')
    vr = s.write(p/(stage+'-plan.json'),version)
    mode='adaptive'
    children=[]
    name = f'formal-cell-{stage}-{i}'
    sample=p/name
    assert not sample.exists()
    cell=dict(arm='jac-adaptive-wait',app=s.apps[i],case_id=s.cases[i]['case_id'],repeat=0,cell_id=name)
    s.log(count_start=name,tag=tag)
    signal.alarm(300)
    result=s.j.run_one_cell(s.remote,version,pr,sample,'vwref_cand_menu_'+str(i),
        mode=mode,context=s.read(private/'context.json'),catalog_ref=s.j.ref(p/'catalog.json'),
        cell=cell,counts=dict(cold=0,warmup=0,evaluation=1),version_plan_ref=vr,
        route={'local_port':55436},children=children,configs={x:private/(x+'.toml')for x in s.modes},
        auth=s.read(private/'auth.json'),admin=s.admin,check=s.check)
    assert result['passed'] and not result['cleanup_errors'] and all(q.poll()==0 for q in children)
    signal.alarm(0)
    assert (sample/'demands.jsonl').stat().st_size
    s.log(count_accepted=name,tag=tag,summary=s.j.ref(sample/'summary.json'),
          probe=s.j.ref(sample/'demands.jsonl'),children=[(q.pid,q.poll())for q in children])


if __name__=='__main__':
    os.umask(0o077)
    def interrupt(*a):
        raise TimeoutError('diagnostic timeout')
    signal.signal(signal.SIGALRM,interrupt)
    signal.signal(signal.SIGTERM,interrupt)
    stage=sys.argv[1]
    assert stage.isalnum()
    s.log(launch=sys.argv,source=s.j.ref(__file__))
    s.remote=s.ro.Remote(s.D/'remote')
    try:
        for tag in ('before','trial2'):
            s.validate(tag)
        for item in sys.argv[2:]:
            i=int(item[-1])
            capture(stage,i,item[:-1])
        for tag in ('before','trial2'):
            s.validate(tag)
        s.log(stopped=s.remote.rpc('status'),finished=True)
    except BaseException as exc:
        signal.alarm(0)
        s.log(error=str(exc)[:240],stopped=s.remote.rpc('stop'))
        raise
