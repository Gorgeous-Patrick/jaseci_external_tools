"""Derive a portable packet, never touching a controller or previous submission."""
from pathlib import Path
from collections import Counter
import re,sys,csv,hashlib,shutil,json,subprocess,gzip
F=Path(__file__).resolve().parents[1]
W=F.parents[1];M=W/'project-notes/measurements'
H=M/F.name
old=Path(sys.argv[2]).resolve()/'evidence/2026-12-27-full'
deep=M/'visitweave-full-deep-20261228'
db=F.parent/'visitweave-dbridge-round2-20261228'
Y=M/db.name
assert sys.argv[1].startswith('primary') and '/' not in sys.argv[1]
dst=H/('delivery-'+sys.argv[1])
dst.mkdir()
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(f):return json.loads(f.read_bytes())
def cp(src,rel):
 p=dst/rel;p.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(src,p)
 assert sha(src)==sha(p)
def table(src,rel):
 fields=next(csv.reader((old/rel).open()))
 items=list(csv.DictReader(src.open()))
 with (dst/rel).open('x',newline='') as f:
  w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader();w.writerows(items)
def put(rel,s):
 with (dst/rel).open('x') as f:f.write(s)
def sums():
 p=dst/'SHA256SUMS'
 put('SHA256SUMS',''.join(sha(f)+'  '+str(f.relative_to(dst))+'\n' for f in sorted(dst.rglob('*')) if f.is_file() and f!=p))
def run(name):
 subprocess.run([sys.executable,'-B',str(dst/name)],check=True)
assert read(H/'results-s4/complete.json')['passed']
for r in read(H/'results-s4/complete.json')['results']:assert sha(Path(r['path']))==r['sha256']
table(H/sys.argv[3],'audit.csv')
cp(H/'workloads.csv','workloads.csv')
cp(old/'.gitattributes','.gitattributes')
for p in (H/'graph-counts').iterdir():cp(p,'graph-counts/'+p.name)
note=dst/'graph-counts/additional-probes.json'
info=read(note)
for v in info.values():
 for rec in v['archives']:
  path=Path(rec.pop('path'));assert sha(path)==rec['sha256']
note.write_text(json.dumps(info,indent=2)+'\n')
cp(F/'final/replay.py','graph-counts/replay.py')
for n in ('processes.csv','workflows.csv'):cp(deep/n,'deep/'+n)
table(deep/'archives.csv','deep/archives.csv')
for suffix in ['all21','results-s4']:
 for f in (H/suffix).glob('*.csv'):
  if not (dst/'results'/f.name).exists():cp(f,'results/'+f.name)
for p in (H/'primary-summary').glob('*.csv'):cp(p,'summary/'+p.name)
def primary():
 sys.path.insert(0,str(db))
 import emit
 import review
 emit.out=dst/'dbridge';emit.out.mkdir()
 assert not list(review.supp_inputs())
 cat=review.audit()
 dt=[];ex=[];au=[];wf=[];jobs=[]
 for v,q in review.main_inputs():
  app=v['app'];key=emit.meta(app,v['rep'])
  r=review.readback(q)
  assert r['pid']==v['pid']
  e=v['phases']['evaluation'];z=e['mean_per_workflow']
  assert e['workflows']==8 and e['server_processing_complete'] and not any(z[k] for k in ('sql_error','sql_skipped','server_missing_execute_durations'))
  c=Counter()
  for sql,n in r['shapes'].items():c[cat[app,sql][0]]+=n
  assert sum(c.values())==8*z['exchanges']==8*z['sql_completed']
  dt.append(dict(key,protocol_union_ms=z['all_protocol_union_ms'],server_ms=z['server_processing_sum_ms'],missing_durations=0,after_ms=z['protocol_after_response_ms'],**{k:z[k]for k in ('foreground_exchanges','background_exchanges','protocol_overlap_ms','prefetch_wait_ms','drain_control_ms','sql_completed','sql_error','sql_skipped')}))
  ex.append(dict(key,**{k:c[k]/8 for k in 'id payload combined control write'.split()},ready_messages=z['exchanges'],sql_statements_sent=z['sql_sent'],sql_error=0,sql_skipped=0,write_update_statements=c['write']/8,write_insert_statements=0,write_delete_statements=0))
  au.append(dict(key,decision=v['decision'],observations=8,pid=v['pid'],db_bytes=v['db_bytes'],program=review.lock[app]['files']['business.js'],binding_sha256=v['version']['sha256'],archive_sha256=q['archive_sha'],tag=v['tag']))
  for j,w in enumerate(r['windows']):wf.append(dict(key,ordinal=j,phase=w['phase'],protocol_union_ms=w['all_protocol_union_ms'],server_ms=w['server_processing_sum_ms'],exchanges=w['exchanges'],sql_sent=w['sql_sent']))
 for p in sorted((Y/'jobs').glob('*/done.json')):
  d=read(p);v=review.prev.get(d['measurement']);r=review.prev.get(d['verified'])
  assert r['passed']
  jobs.append(dict(suite='main',app=v['app'],stage=v['stage'],repeat=v['rep'],pid=v['pid'],verified_members=r['verified_members'],sha256=r['sha256']))
 assert len(jobs)==74 and len(dt)==len(ex)==len(au)==63 and len(wf)==693
 for n,rows in [('receipts',jobs),('audit',au),('workflows',wf),('dbtime-process',dt),('exchanges-process',ex)]:emit.dump(n+'.csv',rows)
 put('dbridge/shapes.json',json.dumps([dict(app=a,sql=s,category=c,rule=why)for (a,s),(c,why) in sorted(cat.items())],indent=2)+'\n')
 put('dbridge/parents.json',json.dumps({'results/'+n:sha(dst/'results'/n) for n in ('dbtime-process.csv','exchanges-process.csv')},indent=2)+'\n')
 cp(db/'lock.json','dbridge/programs.json')
 rules=W/'VisitWeave/experiments/dbridge/frozen-v1'
 cp(rules/'sites.csv','dbridge/sites.csv')
 put('dbridge/RULES-zh.md','> Source paths refer to VisitWeave/experiments/dbridge/frozen-v1.\n\n'+re.sub(r'\[([^\]]+)\]\(((?!https?://)[^)]+)\)',r'\1 (`\2`)',(rules/'RULES-zh.md').read_text()))
primary()
for name in ('dbridge/combine.py','plot.py','rebuild.py','verify.py'):
 cp(old/name,name)
run('dbridge/combine.py')
p=H/'protocol-release'
for source in (p/'protocol').iterdir():cp(source,'protocol/'+source.name)
import math
for name in ['protocol-ms','pg-ms','sql','ready','e2e-ms']:
 rel='summary/'+name+'.csv'
 source=H/'http-release'/rel
 known=list(csv.DictReader(source.open()))
 actual=list(csv.DictReader((dst/rel).open()))
 check={v['app']:v for v in actual}
 assert len(known)==len(actual)==len(check)==21
 for v in known:
  for field in set(v)-{'app','label'}:assert math.isclose(float(check[v['app']][field]),float(v[field]),abs_tol=1e-8)
 cp(source,rel)
for n in ('operations','e2e','e2e-process'):
 rel='results/'+n+'.csv'
 assert sha(dst/rel)==sha(H/'http-release'/rel)
with (dst/'verify.py').open('a') as out:
 out.write("""
subprocess.run([sys.executable,'-B',root/'protocol/verify_protocol.py'],check=True)
raw={(r['app'],r['arm'],int(r['rep'])):r for r in rows('protocol/protocol-process.csv')}
aliases=dict(sequelize_helper='sequelize_original',reformulator_helper='reformulator',dbridge_manual_reproduction='dbridge')
for data,metrics in [
 ('dbtime',dict(cpt='protocol_union_ms',pg='server_ms',fg='foreground_exchanges',bg='background_exchanges')),
 ('exchanges',dict(sql='sql_statements_sent',exchanges='ready_messages'))]:
    records=rows('results/'+data+'-process.csv')+rows('dbridge/'+data+'-process.csv')
    pending=set(raw)
    for row in records:
        k=row['app'],aliases.get(row['arm'],row['arm']),int(row['repeat'])
        pending.remove(k)
        for metric,field in metrics.items():
            assert math.isclose(float(row[field]),float(raw[k][metric]),abs_tol=1e-8),(k,field)
    assert not pending
print('All process records match the initial protocol release.')
""")
plot=dst/'plot.py'
plot.write_text(plot.read_text().replace('import plot_large_db_sensitivity as sensitivity\n',''))
r=dst/'rebuild.py'
r.write_text(r.read_text().replace("    # The delivery's plotter binds both protocol figures and the sensitivity\n    # figure to this round, including its DBridge process records.\n",''))
intro=(p/'README.md').read_text().splitlines()
lines=[intro[0]+" / c28 / d28",'主实验已完成。只包含本轮测量，本目录不涉及补充实验，不改动论文默认取数路径。',
'1,279 份独立归档，含预跑 247 份。剩余 1,032 份包括协议主测 441、Deep 原始 JS 交叉核对 30、独立 HTTP 252、动态计数 42、预测 15 和利用率 252 份。',*intro[4:6],*intro[8:]]
lines.extend(['[独立 E2E](summary/e2e-ms.csv) · [七组协议分类](dbridge/main-7.csv) · [Base 与 Sequelize](summary/base-vs-sequelize.csv) · [动态分组](graph-counts/graph-counts.csv) · [预测](results/prediction.csv) · [预取](results/usage.csv) · [DBridge 规则](dbridge/RULES-zh.md)',
'本目录运行 `python3 -B verify.py` 检查归档摘要、协议阶段一致性、HTTP 计时、动态分组重放和进程均值。使用论文绘图环境运行 `python3 -B rebuild.py NEW_OUTPUT_DIR` 可在新目录生成主实验图表。JDrive RW 的一次预校验因本机端口占用退出，业务请求数为零。确认数据库已停后按相同配置从该单元重试。归档数仅计成功单元。时间均为 ms/workflow。点估计不代表统计显著性。'])
lines.append('只读 JDrive 计数首次预校验遇到已用于 RW 的副本，未进入业务测量。续跑将 JDrive、OpenFGA 的只读诊断与 RW 隔离，按原镜像恢复独立副本，重做该失败单元。协议与 E2E 测量值未变。')
lines.extend(['## 统计口径与复核',
'协议、E2E 与利用率取自各自的独立采集。协议图用 protocol/ 下的七组数据。E2E 只包含四种 Jac 模式。动态计数使用同一工作流的 Off 与 Base 逻辑事件，保留未合并的单次读取，单个 SQLBlock 也可以自成 SQLRegion。后台启动次数和协议交换数单独统计。',
'预测表只含五个条件应用。在同一可评分集合比较访问次数估计与常数 1 的均方误差，未评分记录单列。利用率按关系和对象分开，P 为预取，D 为需求，U 为实际使用。accuracy = intersection/P，coverage = intersection/D，effective = U/D，overfetch_fraction = (P − U)/P。分母为零的比率留空。按 workflow 复核请使用 [逐工作流数据](results/usage-eval-workflows.csv)。',
'七组协议的比较以各应用的三进程均值为单位。加速比为对照时间除以 Adaptive 时间，各应用等权取几何平均。比值小于 1 表示 Adaptive 较慢。'])
for title in ['Client Protocol Time','协议交换次数','独立 HTTP E2E']:
 s=(H/'primary-summary/SUMMARY-zh.md').read_text().split('## '+title+'\n')[1].split('## ')[0]
 s=re.sub(r'Adaptive 比 (\S+) 快 (\d+/\d+)，几何平均加速 ',r'相对 \1，Adaptive 均值较低的应用占 \2，几何平均加速比为 ',s)
 lines.append('## '+title+'\n\n'+s.strip())
if (H/'openmrs-foreground.csv').exists():
 with (dst/'verify.py').open('a') as out:
  out.write('''
detail = rows('summary/openmrs-foreground.csv')
assert len(detail)==18
for arm in ('jac-off','sequelize_original'):
    for rep in range(3):
        group=[r for r in detail if r['arm']==arm and int(r['repeat'])==rep]
        assert {r['category'] for r in group}=={'control','combined','payload'}
        original=raw['openmrs_concept_set',arm,rep]
        for field,aggregate in [('protocol_ms','cpt'),('server_ms','pg'),('exchanges','exchanges'),('sql','sql')]:
            assert math.isclose(sum(float(x[field]) for x in group),float(original[aggregate]),abs_tol=1e-7)
        for x in group:
            assert math.isclose(float(x['protocol_ms'])-float(x['server_ms']),float(x['remainder_ms']),abs_tol=1e-7)
print('OpenMRS breakdown verified against all six foreground protocol records.')
''')
 cp(H/'openmrs-foreground.csv','summary/openmrs-foreground.csv')
 lines.append('[OpenMRS 前台拆分](summary/openmrs-foreground.csv) · 按模式、进程、类型归并 8 个评估 workflow，单位为每 workflow。两组均无后台与重叠。remainder_ms 是客户端协议时间减服务端日志时间，不等于网络耗时。sent_bytes 仅计发送。')
 lines.append('OpenMRS 的 1,540 次交换中，1,531 次业务读取的客户端协议时间为 Sequelize 743.32 ms、Jac Off 766.94 ms。其余 9 次为 3 次入口加载和 6 次事务控制。业务读取解释了总差距 25.22 ms 中的 23.62 ms。业务读取的服务端日志耗时却是 Jac Off 较短，现有埋点无法继续分解客户端协议时间中余下的驱动、传输及调度成本。')
put('README.md','\n\n'.join(x for x in lines if x)+'\n')
for f in dst.rglob('*'):
 if not f.is_file():continue
 raw=gzip.decompress(f.read_bytes()) if f.suffix=='.gz' else f.read_bytes()
 assert not re.search(rb'/home/|/dev/shm|/run/user/|clarity[123]|postgres(?:ql)?://[^/\s]+@|BEGIN [A-Z ]*PRIVATE KEY',raw),f
sums()
run('verify.py')
