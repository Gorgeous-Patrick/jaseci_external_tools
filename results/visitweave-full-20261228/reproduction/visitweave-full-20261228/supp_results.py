"""Fold only this run. Rehydrate the two RTT probes and business PIDs from verified archives."""
import csv,gzip,json,sys,shlex,hashlib,os,subprocess
from pathlib import Path
from statistics import mean,median
from collections import defaultdict,Counter
Z=Path(__file__).resolve().parent;H=Z.parents[1]/'project-notes/measurements'/Z.name;O=H/'supplement'
sys.path.insert(0,str(Z.parent/'visitweave-db-volume-images-20261216'))
from remote_owned import ssh
from survey import get,read,sha
A=('jdrive','openmrs_concept_set','openfga_check')
ARM=('jac-off','jac-adaptive-wait','jac-adaptive-one-wait','sequelize_original','reformulator')
REMOTE="""
import json,hashlib,tarfile,sys,os,gzip
from pathlib import Path
root=Path('/home/baichuan/data/visitweave/cold-storage/db-images')
for r in json.load(sys.stdin):
 p=Path(r['path']); assert p.resolve()==p and p.is_relative_to(root) and p.parent.name=='measurements' and p.name.startswith('batch-')
 proof=json.loads(p.with_suffix(p.suffix+'.verified.json').read_bytes())
 assert proof['passed'] and proof['sha256']==r['archive_sha'] and p.stat().st_size==proof['bytes']
 left=r['wanted'].copy();out={'archive_sha':r['archive_sha']}
 with tarfile.open(p,'r|gz') as a:
  for t in a:
   if t.name not in left:continue
   assert t.isfile()
   field,digest=left.pop(t.name);d=a.extractfile(t).read()
   assert hashlib.sha256(d).hexdigest()==digest
   if field=='windows':
    out[field]=[json.loads(line) for line in gzip.decompress(d).splitlines()]
    continue
   v=json.loads(d)
   if field=='summary':
    assert v['passed'] and not v['cleanup_errors'] and all(q['business_oracle_passed']for w in v['workflows']for q in w['business_requests'])
    out['pid']=v['business_pid'];out['workflow_http']=[w['total_http_ms']for w in v['workflows']]
   else:
    assert v['passed']
    out[field]=v['ms']
   if not left:break
 assert not left
 print(json.dumps(out),flush=True)
"""
def save(path,rows):
    with path.open('x',newline='')as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
def load(path):
    with path.open()as f:return list(csv.DictReader(f))
def request(r):
    arc=get(r['archive']);mp=get(arc['restore_map'])
    assert arc['passed'] and len(mp['files'])==arc['verified_members'] and arc['map_sha256']==arc['restore_map']['sha256']
    files={x['path']:x for x in mp['files']}
    refs={'summary':r['summary']}
    if r.get('route'):
        assert r['route']['passed'] and r['route']['added_rtt_ms']==r['cell']['point']
        refs.update(r['route']['probes'])
        assert set(refs)=={'summary','before','after'}
    wanted={}
    for key,ref in refs.items():
        item=files[ref['path']];assert item['sha256']==ref['sha256']
        wanted[item['relative']]=[key,ref['sha256']]
    wf,=[m for m in mp['files'] if m['relative'].endswith('/derived-diagnostic/workflows.jsonl.gz')]
    wanted[wf['relative']]=['windows',wf['sha256']]
    return dict(path=arc['path'],archive_sha=arc['sha256'],wanted=wanted)
def collect(strict=True):
    checks=[];data=[];sched=read(O/'schedule-v2.json')
    for point in sched['points']:
        key=point['key'];f=O/'closed'/(key+'.json')
        if not strict and not f.exists():continue
        v=read(O/key/'binding.json');record=read(f)
        assert record['passed'] and len(record['cells'])==point['cells']==len(v['cells'])
        for i,r in enumerate(record['cells']):
            c=r['cell'];assert all(c[k]==val for k,val in v['cells'][i].items()if k!='argv')
            assert read(O/key/f'closed-{i:02}.json')==r
            assert bool(r['route'])==(c['dimension']=='rtt')
            req=request(r)
            checks.append(dict(key=key,i=i,stage=c['stage'],source=sha(f),archive=req['path'],sha256=req['archive_sha'],elapsed=r['elapsed']))
            if c['stage']=='main':
                data.append((r,req,int(v['image']['restored_bytes']),False))
    if strict:
        assert len(checks)==405 and len(data)==360
    sizes={x['app']:int(x['database_bytes']) for x in load(H/'workloads.csv')}
    for app in A:
        assert f'{app}-database_total-6500000000-reuse' in sched['reference_only']
        for f in sorted((H/'other-v2').glob('external-'+app+'-main-*.json.gz')):
            src=json.loads(gzip.decompress(f.read_bytes()));assert src['passed']
            item=src['item']
            if item['mode']=='jac-base-wait':continue
            c=dict(app=app,arm=item['mode'],repeat=item['cell']['repeat'],dimension='database_total',point=6500000000,layer='two_dbtime_log_on')
            r=dict(cell=c,metric=src['times'],summary=src['summary'],archive=src['archive'])
            req=request(r)
            data.append((r,req,sizes[app],True))
            checks.append(dict(key=item['key'],stage='reused',i=c['repeat'],source=sha(f),archive=req['path'],sha256=req['archive_sha']))
    assert len({x['sha256']for x in checks})==len(checks)
    if strict:assert len(data)==405
    return checks,data
def verify(data):
    store=O/'crosscheck';store.mkdir(exist_ok=True)
    pending=[q for r,q,s,b in data if not (store/(q['archive_sha']+'.json')).exists()]
    for i in range(0,len(pending),15):
        group=pending[i:i+15]
        result=subprocess.run(ssh()+[shlex.join(['python3','-c',REMOTE])],input=json.dumps(group),text=True,stdout=subprocess.PIPE,timeout=900,check=True)
        for q,ln in zip(group,result.stdout.splitlines(),strict=True):
            v=json.loads(ln);assert q['archive_sha']==v['archive_sha']
            with (store/(q['archive_sha']+'.json')).open('x') as f:f.write(ln+'\n')
        print('validated',min(i+15,len(pending)),len(pending),flush=True)
def fold(data):
    rows=[];groups=defaultdict(list);probe=[]
    for r,q,size,reuse in data:
        c=r['cell']
        key=tuple(c[k]for k in ('app','dimension','point','layer','arm'))
        st=read(O/'crosscheck'/(q['archive_sha']+'.json'))
        assert st['archive_sha']==q['archive_sha'] and len(st['workflow_http'])==(11 if reuse else 6)
        assert reuse or st['workflow_http']==r['workflow_http']
        a=dict(zip(('app','dimension','point','layer','arm'),key))
        assert c['arm'] in ARM and c['layer']=='two_dbtime_log_on'
        assert (c['layer']=='two_dbtime_log_on')==bool(r['metric'])
        a.update(actual_bytes=size,repeat=c['repeat'],business_pid=st['pid'],reused=int(reuse),archive_sha256=q['archive_sha'])
        if r.get('route'):
            route=r['route'];roles=route['roles']
            assert roles['foreground']>0
            probe.append(dict(a,before_ms=median(st['before']),after_ms=median(st['after']),foreground=roles['foreground'],background=roles.get('background_prefetch',0)))
        if r['metric']:
            ev=r['metric']['evaluation'];assert ev['workflows']==(8 if reuse else 3)
            w=st['windows']
            assert [x['phase'] for x in w]==['cold','warmup','warmup']+['evaluation']*ev['workflows']
            assert len(set(x['workflow_index'] for x in w[3:]))==ev['workflows']
            import math
            t={}
            for name,orig in ev['totals'].items():
                vals=[x[name] for x in w[3:]]
                if orig is not None:
                    assert math.isclose(sum(vals),orig,rel_tol=1e-8,abs_tol=1e-7)
                t[name]=sum(vals[:3]) if None not in vals[:3] else None
            a.update(evaluation_count=3,available_evaluation_count=ev['workflows'])
            a.update(protocol_union_ms=t['all_protocol_union_ms']/3,server_ms=t['server_processing_sum_ms']/3 if t['server_missing_execute_durations']==0 else None,
                missing_durations=t['server_missing_execute_durations'],handled_snapshot_cancellations=t.get('handled_snapshot_cancellations',0),
                **{k:t[k]/3 for k in ['exchanges','foreground_exchanges','background_exchanges','sql_sent','sql_completed','sql_error','sql_skipped','protocol_after_response_ms','prefetch_wait_ms','drain_control_ms']})
            assert abs(a['exchanges']-a['foreground_exchanges']-a['background_exchanges'])<1e-8
        else:
            a.update(e2e_ms=mean(st['workflow_http'][3:]))
        rows.append(a);groups[key].append(a)
    result=[]
    for key,g in sorted(groups.items()):
        assert sorted(x['repeat']for x in g)==[0,1,2]and len({x['business_pid']for x in g})==3
        assert len({x['actual_bytes']for x in g})==1
        res={k:g[0][k]for k in ['app','dimension','point','layer','arm','actual_bytes','reused']}
        for k in g[0]:
            if k in res or k in ('repeat','business_pid','archive_sha256'):continue
            values=[x[k]for x in g];known=all(v!=None for v in values)
            res[k]=mean(values)if known else None
            if k in ('server_ms','e2e_ms','protocol_union_ms'):
                res[k+'_min']=min(values)if known else None
                res[k+'_max']=max(values)if known else None
        result.append(res)
    return rows,result,probe
if __name__=='__main__':
    os.umask(0o077);assert __debug__
    strict=sys.argv[1]!='check'
    checks,data=collect(strict)
    if strict:
        verify(data)
        rows,table,probe=fold(data)
        assert len(probe)==135 and len(rows)==405 and len(table)==135
        for app in A:
            assert Counter(x['dimension']for x in table if x['app']==app)==dict(database_total=15,request_scale=15,rtt=15)
        out=Path(sys.argv[1]);out.mkdir()
        for f,v in [('audit',checks),('process',rows),('aggregate',table),('probes',probe)]:save(out/(f+'.csv'),v)
        with (out/'complete.json').open('x')as f:json.dump(dict(passed=True,pilots=45,main=360,reused=45,files={x.name:sha(x)for x in out.glob('*.csv')}),f,indent=2)
    print(len(checks),len(data))
