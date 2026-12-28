"""Read completed results only. DBridge includes verified done receipts, main only."""
from pathlib import Path
import json,csv,hashlib,sys,statistics as st,collections,datetime
F=Path(__file__).resolve().parents[1]
M=F.parents[1]/'project-notes/measurements'
H=M/F.name
B=M/'visitweave-dbridge-round2-20261228'
def read(p):return json.loads(p.read_bytes())
def check(r):
 p=Path(r['path']);assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
 return read(p)
def csvrows(p):return list(csv.DictReader((H/p).open()))
data=csvrows('all21/results.csv')
names={k:v for k,v in zip(('sequelize','reformulator','dbridge','jac-off','jac-base-wait','jac-adaptive-wait','jac-adaptive-one-wait'),('Seq','Reform','DBridge','Off','Base','Adaptive','One'))}
apps={v['app']:v['label'] for v in data}
assert len(apps)==21 and len(data)==126
cols=list(names.values())
cpt={};ready={};http={};pg={};sql={}
for v in data:
 k=v['app'],names[v['family']]
 assert v['processes']=='3' and k not in cpt
 for dst,name in [(cpt,'all_protocol_union_ms'),(ready,'ready_messages'),(pg,'server_processing_sum_ms'),(sql,'sql_statements_sent')]:dst[k]=float(v[name])
for v in csvrows('results-s4/e2e.csv'):
 k=v['app'],names[v['arm']]
 assert k not in http
 http[k]=float(v['e2e_ms'])
assert len(http)==84
points=collections.defaultdict(dict)
for p in sorted((B/'jobs').glob('*/done.json')):
 d=read(p)
 assert check(d['verified'])['passed']
 v=check(d['measurement'])
 if v['stage']!='main':continue
 a=v['app'];i=int(v['rep']);assert i not in points[a] and i in range(3)
 points[a][i]=v['phases']['evaluation']['mean_per_workflow']
for a in apps:
 if len(points[a])==3:
  for dst,name in [(cpt,'all_protocol_union_ms'),(ready,'exchanges'),(pg,'server_processing_sum_ms'),(sql,'sql_executions')]:
   dst[a,'DBridge']=st.mean(x[name] for x in points[a].values())
t=H/sys.argv[1];t.mkdir()
def display(v):return '待齐' if v is None else f'{v:.2f}'
def render(d,cs,suffix):
 with (t/(suffix+'.csv')).open('x') as f:
  w=csv.writer(f);w.writerow(['app','label']+cs)
  for a in apps:w.writerow([a,apps[a]]+[d.get((a,k)) for k in cs])
 return '\n'.join(['|应用|'+'|'.join(cs)+'|','|---|'+'---:|'*len(cs)]+['|'+apps[a]+'|'+'|'.join(display(d.get((a,k))) for k in cs)+'|' for a in apps])
lines=['# 21 个应用的主实验快照',str(datetime.datetime.now().astimezone()),'三独立进程等权，每个进程仅取 8 个评估 workflow 的均值。时间均为 ms/workflow。DBridge 指论文规则复现，按已通过回读和校验的独立进程统计，未满三次留空。Deep10 使用辅助函数重构的 Sequelize 和 Reformulator 配对。One 表示 Assume One。以下胜负比较只按点估计，不代表统计显著性。']
for d,title,suffix in [(cpt,'Client Protocol Time','protocol-ms'),(ready,'协议交换次数','ready'),(http,'独立 HTTP E2E','e2e-ms'),(pg,'PostgreSQL 日志时间之和','pg-ms'),(sql,'发送的 SQL 数','sql')]:
 cs=cols[3:] if d is http else cols
 table=render(d,cs,suffix);lines+=['## '+title,table]
 if d is cpt:print(table)
 if d in (http,cpt):
  for k in cs:
   if k=='Adaptive':continue
   ratios={a:d[a,k]/d[a,'Adaptive'] for a in apps if (a,k) in d}
   msg=f"Adaptive 比 {k} 快 {sum(x>1 for x in ratios.values())}/{len(ratios)}，几何平均加速 {st.geometric_mean(ratios.values()):.3f}×。"
   lines.append(msg);print(suffix,msg,[a for a,x in ratios.items() if x<=1][:6])
lines+=['## 读取分组与预测','[动态计数](../graph-counts/graph-counts.csv) · [预测误差](../results-s4/prediction.csv) · [预取利用率](../results-s4/usage.csv) · [三进程 E2E](../results-s4/e2e-process.csv) · [协议结果](../all21/results.csv) · [DBridge 进程记录](../../visitweave-dbridge-round2-20261228/jobs/)']
(t/'SUMMARY-zh.md').write_text('\n\n'.join(lines)+'\n')
