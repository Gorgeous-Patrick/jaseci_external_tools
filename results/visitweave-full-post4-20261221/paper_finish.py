"""Prepare paper archive after running original figure commands."""
import csv,json,shutil,hashlib,sys,subprocess,re,os,statistics,collections,tempfile
from pathlib import Path
Z=Path(__file__).resolve().parent;H=Z.parents[1]/'project-notes/measurements/visitweave-full-post4-20261221'
P=Path('/home/baichuan/TTG-VLDB');A=Path(sys.argv[1]).resolve()
E=A/'evidence';L=E/'current-large-db';F=A/'figures'
def emit(p,t):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t)
def js(p,x):emit(p,json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
def read(p):return json.loads(p.read_bytes())
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cp(p,q):
    q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
mf=E/'current-four-figures-manifest.json';old=P/mf.relative_to(A);prev=read(old)
for f in prev['files']:assert sha(P/f['path'])==f['sha256']
for f in (H/'charts-v1/figures').glob('database-server-and-protocol.*'):cp(f,F/f.name)
for f in (H/'charts-v1/figures/all21').glob('*'):cp(f,L/'charts/all21'/f.name)
for f in F.glob('*'):
    cp(f,L/'charts'/f.name)
    alias={'e2e-workflows':'e2e/e2e-four-mode','access-fusion':'counts/access-fusion','recursive-call-prediction':'prediction/access-count-prediction','database-exchanges':'exchanges/database-exchanges','database-server-and-protocol':'dbtime/database-server-and-protocol'}.get(f.stem)
    if alias:cp(f,L/'charts'/(alias+f.suffix))
for f in Z.glob('style/*.py'):cp(f,L/'reproduction/full21/style'/f.name)
for f in H.glob('deep-exchanges-s*.log'):cp(f,L/'audit'/f.name)
cp(H/'results-s4/complete.json',L/'audit/complete.json')
for x in ['menu-20261218/evidence.json']:cp(P/'evidence/current-large-db'/x,L/x)
for f in ('workload-sizes/verify.py','graph-counts/replay.py'):
    subprocess.run([sys.executable,'-B',L/f]+([L/'graph-counts'] if 'graph' in f else []),check=True)
report=(H/'report-v2/REPORT-zh.md').read_text()
for x,y in [('](workload-summary.csv)','](results/workload-summary.csv)'),('](workflows.csv)','](results/workflows.csv)'),('../workloads.csv','workload-sizes/workloads.csv'),('../audit-checked.csv','audit.csv'),('../../../../reproduction/visitweave-full-post4-20261221/README.md','replay.md'),('../charts-v1/figures/','charts/'),('../results-s4/graph/','graph-counts/'),('../results-s4/','results/'),('../charts-v1/evidence/','../')]:
    report=report.replace(x,y)
emit(L/'报告.md',report)
emit(E/'README.md','''# VisitWeave 大库实验 · 2026-12-22

[六项实验与口径](current-large-db/README.md) · [中文报告](current-large-db/报告.md) · [合并总表](current-large-db/combined/results.csv) · [复核步骤](current-large-db/replay.md)

[应用来源](../writing/visitweave-workloads-2026-12-18.md) · [全库和业务子图的节点、边数](current-large-db/workload-sizes/workloads.csv) · [扩展依赖图计数](current-large-db/graph-counts/README.md) · [后台启动](current-large-db/regions/README.md)

[本轮清单](current-four-figures-manifest.json)确定主实验的数据版本。清单以外的旧结果、日期目录和可选命中诊断图不纳入本轮。[RTT 与扩展性补充实验](current-large-db/supplemental/报告.md)覆盖同轮的三个应用，五种模式。主指标为客户端协议时间。
''')
emit(L/'README.md','''# 2026-12-22 大号完整实验

[中文报告](报告.md) · [21 行摘要](results/workload-summary.csv) · [126 行总表](combined/results.csv) · [审计索引](audit.csv) · [复核](replay.md)

同一工作负载在总表中占六行。E2E 只比较 Jac Off、Base、Adaptive 和 Adaptive constant-one。JS 两臂只参加协议交换与规定范围内的 DB time 比较。21 个工作负载共用 [19 个物理库](workload-sizes/workloads.csv)，两个 RW 变体各自复用母库。菜单应用已纳入同轮主测。

| 实验 | 主数据 | 解释 |
|---|---|---|
| HTTP E2E | [84 个位置](results/e2e.csv) · [逐工作流](results/workflows.csv) · [论文表](../../sections/e2e-workflows-table.tex) | 252 个进程。每个进程先冷启动 1 次、预热 2 次，再对 8 个完整工作流取均值。三次进程等权，保留范围 |
| 动态分组 | [分组规则](graph-counts/README.md) | 合并表的 graph_accesses、graph_within_call、graph_sqlblocks、graph_sqlregions 按 case_id 只取一行。单块区域计入。[启动数](regions/README.md)另列 |
| Access-count prediction accuracy | [逐进程](results/prediction-process.csv) · [汇总](../current-count-prediction-summary.csv) | 5 个条件应用，同一组可评分的激活比较 learned 与 1。未知单列 |
| 协议交换 | [21 项](charts/all21/database-exchanges.pdf) · [逐进程](results/exchanges-process.csv) | 116 个实测位置。10 个 Deep 的 Reformulator 语义失败位置记 semantic_invalid，留空。协议消息与 SQL 分列 |
| DB time | [11 × 6](results/dbtime.csv) · [逐进程](results/dbtime-process.csv) | 66 个位置均有三次完整结果。服务端累计与客户端协议区间并集分别报告 |
| 预取利用率 | [逐工作流](results/usage-eval-workflows.csv) · [各阶段](../current-prefetch-utilization.csv) | 关系和对象分开。交集除以预取量、交集除以需求量、实供除以需求量分别表示准确率、覆盖率和实际利用率。过取量等于预取量减实供。零分母留空 |

统计与复查以[清单](../current-four-figures-manifest.json)为准。先导样本列入审计。JDrive RW 的 16 个利用率单元采用修正观察器后的完整重测。所有速度数据保持原始采集。历史补测目录的镜像记录只用于核验库规模。旧版可选命中分组没有重测。[补充实验](supplemental/报告.md)使用同轮数据，复用点截取首三次评价。

## 给论文作者的更新提示

[五组敏感性图](../../figures/sensitivity-combined.pdf)覆盖 Off、Adaptive、Assume One、Sequelize 与 Reformulator。此轮补充实验没有 Base，也没有单独 HTTP 层。请同步更新论文中旧三组的图注、无障碍描述、正文数字和实验规格。E2E 主表使用 8 次评价，补充实验各点使用 3 次。[本轮方法与重试](methods.md)记录了原型和观察器的变化。
''')
emit(L/'regions/README.md' ,'''# 结构分组与执行次数

[本轮主要计数](../graph-counts/graph-counts.csv)依据配对的动态读取轨迹。一个没有后继的 SQLBlock 也构成一个 SQLRegion。独立单读隐式块计入总数。

[每个工作流](starts-by-workflow.csv)和[各模式均值](region-counts.csv)记录实际预取任务启动。inclusive_region_starts 是 tagged_region_starts 与 block_only_starts 之和。Off 的启动数为零，其工作流仍有结构分组。取消、跳过或缓存命中都可能使启动数与结构计数不同。

本轮未额外采集旧版命中诊断，dynamic_regions 等相关字段留空。请使用合并表的 graph_sqlregions 作为主计数。dynamic_sqlblocks 已含隐式单读块，兼容列 dynamic_singleton_accesses 仅表示分组外剩余单读数。
''')
q=L/'graph-counts/README.md'
emit(q,(P/q.relative_to(A)).read_text().split('本轮输入来自')[0]+'''本轮输入来自 2026-12-22 的 42 个配对采集单元。使用上述 replay 命令即可离线复核。采集端导出过程见 [results_checked.py](../reproduction/full21/results_checked.py)。

[运行时启动诊断](../regions/README.md)独立报告。合并表的 graph_* 四列按工作负载重复，汇总时每个 case_id 只取一行。
''')
old_note='Contao 的 182 次批量读取和 5 次遍历得到 187 个 Region。'
new_note='Contao 的 182 次当前页读取中，有 181 次发生批量子节点探测。181 个单独计数的探测加上 5 次菜单遍历共 186 个 Region。两种菜单均保留原四层五请求。'
emit(q,q.read_text().replace(old_note,new_note))
test=q.parent/'test_replay.py'
emit(test,test.read_text().replace('(182,187)','(181,186)'))
subprocess.run([sys.executable,'-B','-m','unittest','-q','test_replay'],cwd=q.parent,check=True)
rt=read(H/'e2e17-v4.json')['snapshot']
assert sha(Path(rt['path']))==rt['sha256']
cp(Path(rt['path']),L/'runtime-files.json')
for file in [*Z.glob('*.py'),Z/'supervise.sh']:cp(file,L/'reproduction/full21'/file.name)
pt=Z.parent/'visitweave-postwrite-20261221'
for file in [pt/'profile_vw.py',pt/'runtime_check.py',*pt.glob('prototype/*.py'),pt/'provenance/results.sha256']:
    cp(file,L/'reproduction/postwrite'/file.relative_to(pt))
methods='''# post4 · 2026-12-21 至 22

[主实验](报告.md) · [补充实验](supplemental/报告.md) · [21 项合并表](combined/results.csv) · [数据库规模](workload-sizes/workloads.csv)

'''+(H/'OVERVIEW-zh.md').read_text().split('## 如何解读')[1].split('## 文件')[0]+'''
## 版本与采集

运行时以 dd5985001e852ffa4cb39d0e43b1916ba4f5be2f 为基础，容量 16384，叠加 post4 原型。四种 Jac 模式保留原生缓存，特殊按起点缓存和命名预备语句复用关闭。符合条件的写后读取可在写事务内同步融合。同步路径不产生新的预取任务。具体来源见 [运行时清单](runtime-files.json)、[原型](reproduction/postwrite/profile_vw.py)、[绑定](reproduction/full21/binding.py) 和 [脚本校验清单](audit/source-p3.sha256)。

原工作区目录为 reproduction/visitweave-full-post4-20261221 与同名 project-notes/measurements 子目录。主实验采集入口 chain.py，最终复核以 audit_checked.py、replay_protocol.py、results_checked.py 和 report_checked.py 为准。补充实验使用 supp_results.py 和 finish_supplement.py。导出脚本 paper_export.py、paper_supplement.py 与 paper_finish.py 仅离线转换。审计表中的绝对路径指原始环境。
'''
emit(L/'methods.md',methods+'\n[离线复核与命令记录](replay.md) · [审计表](audit.csv)\n')
emit(L/'replay.md','''# 数据复核

在论文仓库根目录运行以下命令，复算 21 个动态图分组、核验 19 个库的规模并逐字节对比 126 行总表。需要 Python 3，不连接数据库。

~~~bash
set -eu
d=evidence/current-large-db
tmp=$(mktemp -d)
python3 -B "$d/graph-counts/replay.py" "$d/graph-counts"
python3 -B "$d/workload-sizes/verify.py"
python3 -B "$d/combined/combine.py" evidence "$tmp/results.csv"
cmp "$d/combined/results.csv" "$tmp/results.csv"
~~~

以下命令按原绘图样式重新生成论文图与表。需要原论文的 Matplotlib 环境。生成后 PDF 时间戳和 SVG 标识可能变化，应在单独的工作副本进行。

~~~bash
for name in plot_current_results plot_estimator_ablation plot_prefetch_utilization plot_large_db_time plot_database_exchanges plot_large_db_sensitivity generate_e2e_table
do
  python3 -B "scripts/$name.py"
done
~~~

以下为 jaseci 实验仓库内的原始执行记录。[采集端代码快照](reproduction/full21/)依赖该仓库的其他工具、留存的采集记录和专用环境。原始归档位置和哈希见 [audit.csv](audit.csv)。无需为复核合并表重跑实验。

'''+methods)
for f in [E/'README.md',L/'报告.md',L/'README.md',L/'methods.md',L/'replay.md',L/'regions/README.md',q]:
    for x in re.findall(r'\]\(([^)]+)\)',f.read_text()):
        if x.startswith('http'):continue
        assert (f.parent/x).exists() or (P/f.relative_to(A).parent/x).exists(),(f,x)
# Regenerate common aliases, including all three workflow phases.
for oldname,newname in [('external/process-points.csv','current-database-time.csv'),('utilization/utilization-report.csv','current-prefetch-utilization.csv'),('prediction/count-prediction-summary.csv','current-count-prediction-summary.csv'),('prediction/count-prediction-processes.csv','current-count-prediction-processes.csv'),('fig7/exchanges.csv','current-database-exchanges.csv'),('counts/graph-counts.csv','current-large-db/graph-counts/graph-counts.csv')]:
    if not oldname.startswith('external'):cp(E/newname,L/oldname)
cp(L/'results/dbtime-process.csv',L/'external/process-points.csv')
ph=rows(E/'current-process-phases.csv')
dbs=read(E/'current-e2e-performance.json')
points=[]
for t in dbs:
    a=t['app'];m=t['mode']
    for p in ('cold','warmup','evaluation'):
        def v(mode):
            vv=[w for w in ph if (w['app'],w['mode'],w['phase'])==(a,mode,p)]
            assert [w['repeat'] for w in vv]==['0','1','2']
            return [float(w['process_mean_http_ms']) for w in vv]
        x=v(m);b=v('off');z=statistics.mean(x);base=statistics.mean(b)
        if p=='evaluation':assert abs(t['mean_ms']-z)<1e-7
        points.append(dict(app=a,mode=m,phase=p,processes=3,database_bytes=t['database_bytes'],mean_http_ms=z,min_process_ms=min(x),max_process_ms=max(x),process_means_ms=json.dumps(x),ratio_to_off=z/base,speedup=base/z,paired_ratios=json.dumps([i/j for i,j in zip(x,b)]),mother={'jdrive_rw':'jdrive','openfga_rw':'openfga_check'}.get(a,a),source=json.dumps(t['source'])))
def csvout(fn,rr):
    fn.parent.mkdir(parents=True,exist_ok=True)
    with fn.open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
csvout(L/'e2e/all-phase-aggregates.csv',points)
for a in set(r['app'] for r in points):
    csvout(L/'e2e'/a/'e2e.csv',[r for r in points if r['app']==a])
    js(L/'e2e'/a/'summary.json',[r for r in dbs if r['app']==a])
gg=rows(L/'graph-counts/graph-counts.csv')
graph={k:sum(int(r[k]) for r in gg) for k in ['accesses','within_call','sqlblocks','sqlregions','one_block_regions']}
assert list(graph.values())==[22784,19124,8488,414,381]
audit=rows(L/'audit.csv');assert len(audit)==len(set(x['key'] for x in audit))==1025
assert sum(r['stage']=='main' for r in audit)==789
assert all(x['pg_status']=='3' and x['pidfile_exists']=='False' for x in audit)
c=rows(L/'combined/results.csv')
assert len(c)==126 and sum(x['dbtime_status']=='complete' for x in c)==66
assert sum(bool(r['e2e_ms']) for r in c)==84 and sum(x['exchange_status']=='measured' for x in c)==116
for r in c:
    assert r['graph_sqlregions']==next(x['sqlregions'] for x in gg if x['app']==r['app'])
for a in rows(L/'results/usage.csv'):
    r,=[x for x in c if x['app']==a['app'] and x['arm']==a['arm']]
    for k,b in [('accuracy','prefetch_accuracy'),('coverage','prefetch_coverage'),('effective','effective_utilization'),('P_minus_U','overfetch')]:
        u=r[a['unit']+'_'+b]
        assert (not u and not a[k]) or abs(float(u)-float(a[k]))<1e-7,(a,k,u)
cov=dict(e2e_processes=252,e2e_points=84,count_captures=42,count_chart_rows=21,region_positions=84,prediction_processes=15,prediction_apps=5,external_main_processes=198,external_pilot_processes=66,deep_original_captured_processes=30,utilization_processes=252,main=789,pilot=236,evaluation_http=5952,dbtime_complete=66)
status=dict(schema='visitweave-full21-post4-20261222',full_study_complete=True,data_delivery_passed=True,workloads=21,mothers=19,coverage=cov,fig7=prev['fig7'],graph_counts=graph,supplemental=dict(points=36,pilot_points=9,fresh_main_points=24,reused_main_points=3,pilot_cells=45,fresh_main_cells=360,reused_main_cells=45,main_cells=405,arms=5,eval_workflows_per_process=3,independent_http_layer=False),supplemental_remeasured=True,supplemental_na_fields=[],primary_metric_gaps=[],reformulator_semantic_invalid=10,metric_NA_preserved=True,wrapper_nonzero_rechecked=[x['key'] for x in audit if int(x['wrapper_exit'])],optional_demand_hits_measured=False,prior_manifest_sha256=sha(old),commit=read(E/'current-e2e-verification.json')['commit'])
assert len(status['wrapper_nonzero_rechecked'])==0
status.update(runtime='dd5985001 + post4, capacity 16384, see methods.md',supplemental_batch='same round, 3 evaluation workflows',superseded_utilization=16,prepared_statement_reuse=False,recovery='methods.md')
js(L/'coverage.json',cov);js(L/'delivery-status.json',status);js(E/'current-four-figures-review.json',status)
js(L/'layout.json',dict(e2e='results/e2e.csv',counts='graph-counts/graph-counts.csv',prediction='results/prediction.csv',exchange='results/exchanges.csv',dbtime='results/dbtime.csv',utilization='results/usage.csv',report='报告.md',combined='combined/results.csv',supplemental='supplemental/报告.md',sensitivity='charts/sensitivity-combined.pdf'))
js(L/'source-index.json',dict(receipts='audit.csv',input_index='audit/complete.json',root=str(H),checksums={str(f.relative_to(Z.parents[1])):sha(f)for top in (Z,H/'report-v2',H/'results-s4')for f in top.rglob('*')if f.is_file() and '__pycache__' not in f.parts},commit=status['commit']))
for x in (P/'evidence/current-large-db/fig7').glob('*/reformulator-semantic-selection.json'):
    assert read(x)['original_semantics_passed'] and not read(x)['generated_semantics_passed']
    cp(x,A/x.relative_to(P))
assert len(list((L/'fig7').glob('*/reformulator-semantic-selection.json')))==10
emit(L/'fig7/README.md','本轮[协议交换](../results/exchanges.csv)来自本轮实测。十个 Deep 应用保留既有生成代码的语义校验凭据，标记为 semantic_invalid，未重测这些无效转换的性能。每项核验见对应应用目录的 reformulator-semantic-selection.json。\n')
for path,sec in [('prediction/RESULTS-zh.md','3'),('utilization/报告.md','6')]:
    emit(L/path,'# 2026-12-22 完整实验\n\n[完整报告](../报告.md) · [总表](../combined/results.csv)\n\n'+report.split('## '+sec+'　')[1].split('\n## ')[0].replace('](charts/','](../charts/').replace('](results/','](../results/').replace('](../current-','](../../current-'))
for app in set(r['app'] for r in rows(L/'results/dbtime.csv')):
    csvout(L/'external'/app/'summary.csv',[r for r in rows(L/'results/dbtime.csv') if r['app']==app])
    js(L/'external'/app/'summary.json',[r for r in read(E/'current-database-time.json')['rows'] if r['app']==app])
def info(f):return dict(path=f.relative_to(A).as_posix(),bytes=f.stat().st_size,sha256=sha(f))
cm=L/'combined/manifest.json'
files=[info(f) for f in sorted(E.rglob('*')) if f.is_file() and f not in (mf,cm)]
js(mf,dict(status,files=files,bytes=sum(x['bytes'] for x in files),source_index='evidence/current-large-db/source-index.json',reproducer='evidence/current-large-db/replay.md'))
with tempfile.TemporaryDirectory() as td:
    check=Path(td)/'check.csv'
    subprocess.run([sys.executable,'-B',L/'combined/combine.py',E,check],check=True)
    assert sha(check)==sha(L/'combined/results.csv')
js(cm,dict(combined_rows=126,sha256={str(f.relative_to(A)):sha(f) for f in [mf,L/'combined/results.csv',L/'combined/combine.py',A/'scripts/plot_large_db_sensitivity.py',A/'sections/e2e-workflows-table.tex',*sorted(F.glob('*'))]}))
# Include only refreshed measurement outputs and the optional plot's missing-data check.
changed=[];retire=[]
for root in (E,F,A/'sections',A/'scripts'):
    for f in sorted(root.rglob('*')):
        if not f.is_file():continue
        assert not f.is_symlink()
        d=P/f.relative_to(A);h=sha(d) if d.is_file() else None
        if sha(f)==h:continue
        if root==A/'scripts':assert f.name=='plot_large_db_sensitivity.py'
        if root==A/'sections':assert f.name=='e2e-workflows-table.tex'
        changed.append(dict(info(f),old=h))
for f in prev['files']:
    path=f['path']
    if path.startswith('evidence/current-large-db/') and path.startswith('evidence/current-large-db/charts/supplemental/') and not (A/path).exists() and not path.endswith('.py'):
        retire.append(f)
js(H/'paper-targets.json',dict(stage=str(A),changes=changed,archive_previous_outputs=retire))
print('staging validated',len(files),len(changed),len(retire),collections.Counter(x['path'].split('/')[2] for x in retire))
