"""Verify all dependencies offline and exercise the real free-threaded runtime, no DB."""
import csv, json, sys, os, subprocess, shutil
from collections import Counter
from pathlib import Path
from profile_vw import ROOT, HERE, OLD, RUNTIME, VERSION, FLAGS, verify, adapt, ref, sha


def load(p):
    return json.loads(Path(p).read_bytes())


def preflight(scratch):
    os.umask(0o077)
    sources = verify()
    previous=OLD.parent/'visitweave-full-20261220/snapshot/files.json'
    assert sha(previous)=='187325565ca8f569140ff0cfce28cf0543ed1b713cd094d572ec93a58986454c'
    src = RUNTIME/'files.json'
    def inventory(p):
        return {str(Path(x['path']).relative_to(p.parent)):x['sha256'] for x in load(p)}
    index = inventory(src)
    assert len(index)==2306 and index==inventory(previous)
    assert all(sha(RUNTIME/k)==v for k,v in index.items())
    manifest=HERE/'provenance'
    local = {n:h for h,n in [s.split(None,1) for s in (manifest/'results.sha256').read_text().splitlines()]}
    for n in ['schedule.json','REPORT-zh.md','summary.csv','jd-diag.csv']:
        assert sha(manifest/n)==local[n], n
    assert sha(manifest/'control-sources.json')=='9fdf735388036a0fe63f6666c33de5c703f0446f89b91bf41ab1ac07873bec87'
    inputs=[OLD/n for n in ['e2e17-v4.json','remaining-v5.json','supplement/schedule-v2.json']]
    a,b,c=map(load,inputs)
    assert a['commit']==b['commit']==VERSION and a['snapshot']==ref(src)
    assert ref(OLD/'workloads.csv')==a['workloads']==b['workloads']
    cases=list(csv.DictReader((OLD/'workloads.csv').open()))
    assert len(cases)==21 and len({i['database_id'] for i in cases})==19
    assert all(5e9<=int(i['database_bytes'])<=10e9 for i in cases)
    jobs=a['items']+b['items']
    assert len({x['key'] for x in jobs})==1025
    assert {x['app'] for x in jobs}=={x['app'] for x in cases}
    counts=Counter(x['stage'] for x in jobs)
    assert counts=={'pilot':236,'main':789}
    parents={(x['parent']['path'],x['parent']['sha256']) for x in jobs+c['points']}
    for path,h in sorted(parents):
        assert sha(path)==h,path
    sub={s:sum(x['cells'] for x in c['points'] if x['stage']==s) for s in ['pilot','main']}
    assert sub==dict(pilot=66,main=540) and len(c['reference_only'])==3
    v=adapt(load(Path(load(a['items'][0]['parent']['path'])['image']['seed'])/'version.json'),scratch)
    assert ref(v['service_entrypoint']['path'])==v['service_entrypoint']
    (scratch/'version.json').write_text(json.dumps(v,indent=2))
    cfg=scratch/'service-config-2.json'
    cfg.write_text(json.dumps(dict(plan=ref(scratch/'version.json'))))
    env={**os.environ,**v['environment'],'TTG_ACCURACY_SERVICE_CONFIG':str(cfg)}
    env.update(TTG_PERF_CELL_ID='offline',TTG_PERF_TRIAL_ID='offline',TTG_PERF_SERVER_GENERATION='2',TTG_PERF_CLOCK_DOMAIN='offline',TTG_PERF_POSTGRES_INSTANCE_ID='no-db',TTG_PERF_DIR=str(scratch/'events'))
    subprocess.run([*v['launch_argv'],'-B',str(HERE/'smoke.py')],cwd=HERE,env=env,check=True,timeout=120)
    assert ref(src)==a['snapshot'] and verify()==sources
    assert all(sha(RUNTIME/k)==v for k,v in index.items())
    evidence=dict(offline=True,started_cells=0,db_connections=0,commit=VERSION,
          runtime=ref(src),runtime_files=len(index),modules=sources,profile=FLAGS,
          adapters=[ref(p) for p in sorted(HERE.glob('*.py'))],inputs=list(map(ref,inputs)),
          parent_files=len(parents),case_table=ref(OLD/'workloads.csv'),apps=len(cases),databases=19,
          scope_only=dict(main_suite=counts,supplement=sub,reuse_points=3),
          disk_free_bytes=shutil.disk_usage(HERE).free,smoke=load(scratch/'smoke.json'),
          installer=load(scratch/'protocol-runtime.json'))
    with (scratch/'preflight.json').open('x') as f:json.dump(evidence,f,indent=2)
    print('PASS',scratch/'preflight.json')


if __name__=='__main__':
    preflight(Path(sys.argv[1]).resolve())
