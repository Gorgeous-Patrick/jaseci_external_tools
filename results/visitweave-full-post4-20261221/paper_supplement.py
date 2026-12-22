"""Offline post4 supplement export for the current paper data layout."""
import csv,hashlib,json,math,sys,shutil,subprocess
from pathlib import Path
from collections import defaultdict
from statistics import mean
Z=Path(__file__).resolve().parent
H=Z.parents[1]/'project-notes/measurements'/Z.name
A=H/'paper-stage1'
P=Path('/home/baichuan/TTG-VLDB')
F=H/'supp-fold-1'
T=H/'supp-report-v1'
S=A/'evidence/current-large-db/supplemental'
S.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(p,o):p.write_text(json.dumps(o,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
def table(name,rows,fields=None):
    with (S/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fields or list(rows[0]));w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
d=read(F/'complete.json')
assert d['passed'] and all(sha(F/f)==s for f,s in d['files'].items())
for f in [*F.glob('*'),T/'protocol.csv',T/'ratios.csv']:shutil.copyfile(f,S/f.name)
a={x['sha256']:x for x in load(S/'audit.csv')}
assert len(a)==450
procs=load(S/'process.csv')
groups=defaultdict(list);points=defaultdict(list);ps=[];http=[];full=[]
keys=['app','dimension','point','layer','arm']
metrics=['all_protocol_union_ms','server_processing_sum_ms','foreground_protocol_ms','background_protocol_ms','protocol_overlap_ms','exchanges','foreground_exchanges','background_exchanges','sql_sent','sql_completed','sql_error','sql_skipped','prefetch_wait_ms','drain_control_ms','protocol_after_response_ms','http_ms']
for p in procs:
    arc=p['archive_sha256'];j=read(H/'supplement/crosscheck'/(arc+'.json'))
    used=bool(int(p['reused']));r=a[arc];assert (r['stage']=='reused')==used
    assert j['archive_sha']==arc and int(j['pid'])==int(p['business_pid'])
    assert len(j['windows'])==(11 if used else 6)
    fields={k:p[k] for k in keys};key=tuple(fields.values())
    points[key[:3]].append(arc)
    for phase,s in [('cold',slice(0,1)),('warmup',slice(1,3)),('evaluation',slice(3,6))]:
        w=j['windows'][s]
        for x in w:
            assert x['phase']==phase and x['process_id']==j['pid'] and x['arm']==p['arm'] and not x['server_missing_execute_durations']
            assert math.isclose(x['http_ms'],j['workflow_http'][x['workflow_index']],abs_tol=1e-6)
            u=dict(**fields,repeat=p['repeat'],phase=phase,workflow_index=x['workflow_index'],http_ms=x['http_ms'],archive_sha256=arc)
            http.append(u);full.append({**u,**{k:x[k] for k in metrics}})
        m={k:mean(x[k] for x in w) for k in metrics}
        if phase=='evaluation':
            for k,t in [('all_protocol_union_ms','protocol_union_ms'),('server_processing_sum_ms','server_ms'),('exchanges','exchanges')]:
                assert math.isclose(m[k],float(p[t]),abs_tol=1e-8)
        entry=dict(validation_extension=None,**fields,phase=phase,repeat=p['repeat'],process_id=j['pid'],workflows=len(w),values=m,source=arc,receipt=r,reused_main_cell=used,actual_database_bytes=int(p['actual_bytes']))
        ps.append(entry);groups[key+(phase,)].append(entry)
assert len(ps)==1215 and len(full)==2430 and len(points)==27
proofs={}
for key,arcs in points.items():
    assert len(set(arcs))==len(arcs)==15
    proofs[key]=dict(id=hashlib.sha256(json.dumps(sorted(arcs)).encode()).hexdigest(),app=key[0],dimension=key[1],point=int(key[2]),archive_sha256=sorted(arcs),reused=key[1]=='database_total' and int(key[2])==6500000000)
long=[];sweep=[];speed=[];rtt=defaultdict(dict)
for key,items in sorted(groups.items()):
    g=sorted(items,key=lambda r:int(r['repeat']))
    assert len(g)==3 and len({r['process_id'] for r in g})==3
    app,dim,pt,layer,arm,phase=key;b=g[0]['actual_database_bytes']
    base=dict(app=app,dimension=dim,point=int(pt),actual_x=b/1e9 if dim=='database_total' else int(pt),x_unit={'database_total':'actual total database GB (10^9 bytes)','rtt':'added RTT ms','request_scale':'candidate component size'}[dim],actual_database_bytes=b,layer=layer,phase=phase,arm=arm)
    vals={}
    for m in metrics:
        v=[r['values'][m] for r in g]
        vals[m]=dict(process_points=v,available_processes=3,mean=mean(v),min=min(v),max=max(v),process_values=v,observed_processes=3)
        long.append(dict(**base,metric=m,**vals[m],reused_main_cells=g[0]['reused_main_cell'],point_proof_id=proofs[key[:3]]['id']))
    sweep.append(dict(**base,metrics=vals,point_proof_id=proofs[key[:3]]['id'],reused_main_cells=g[0]['reused_main_cell']))
    if dim=='rtt' and phase=='evaluation':rtt[app,pt][arm]=vals['all_protocol_union_ms']
for (app,pt),m in sorted(rtt.items()):
    assert len(m)==5
    for n,dn in [('jac-off','jac-adaptive-wait'),('jac-off','jac-adaptive-one-wait'),('jac-adaptive-wait','jac-adaptive-one-wait'),('sequelize_original','reformulator')]:
        speed.append(dict(app=app,added_rtt_ms=pt,comparison=n+' / '+dn,numerator_arm=n,denominator_arm=dn,ratio=m[n]['mean']/m[dn]['mean'],numerator_process_values=m[n]['process_points'],denominator_process_values=m[dn]['process_points'],formula='ratio of equal-process client protocol means'))
table('metrics-all-phases.csv',long);table('process-means-all-phases.csv',ps)
table('workflow-http.csv',http);table('workflows.csv',full);table('rtt-speedups.csv',speed)
table('metric-na.csv',[],'app dimension point cell phase metric value reason missing_execute_statements fold'.split())
write(S/'point-proofs.json',list(proofs.values()))
write(S/'supplemental-inputs.json',dict(schema='post4-five-arm-protocol',rows=sweep,metric='all_protocol_union_ms',phase_counts=[1,2,3],independent_http_layer=False))
plot=Path('scripts/plot_large_db_sensitivity.py')
script=(P/plot).read_text().replace("('jac-base-wait', 's', '--'), ","").replace("('jac-adaptive-wait', '^', '-')]","('jac-adaptive-wait', '^', '-'), ('jac-adaptive-one-wait', 'D', '--'), ('sequelize_original', 's', ':'), ('reformulator', 'v', '-.')]").replace('ncol=3','ncol=5').replace("arm == 'jac-base-wait'","arm in ('jac-adaptive-one-wait', 'reformulator')")
assert 'jac-base-wait' not in script
(A/plot).write_text(script)
subprocess.run([sys.executable,'-B',A/plot],check=True,cwd=A)
for f in (A/'figures').glob('sensitivity-combined.*'):shutil.copyfile(f,S/('sensitivity'+f.suffix))
(S/'报告.md').write_text((T/'REPORT-zh.md').read_text().replace('../supp-fold-1/','')+'\n\n[分阶段指标](metrics-all-phases.csv) · [逐工作流](workflows.csv) · [归档](audit.csv) · [测点凭据](point-proofs.json)\n\nHTTP 为带数据库诊断的同层附带记录，不作为独立 E2E 结果。补充实验不提供按语句类型分类的交换数。\n')
write(S/'manifest.json',dict(passed=True,pilots=45,main_new=360,main_reused=45,processes=405,points=27,series=135,probe_receipts=135,files={f.name:sha(f) for f in sorted(S.glob('*')) if f.name!='manifest.json'}))
print('supplement verified',len(procs),len(sweep),len(long))
