"""Package only public experiment artifacts; never copy private configs/tokens."""
import hashlib,json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def ref(p):
 p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def write(p,d):
 Path(p).write_text(json.dumps(d,indent=2)+'\n')
def package(perfdir,countdir,destination):
 perfdir,countdir,dst=map(Path,(perfdir,countdir,destination));assert not dst.exists()
 perf=json.loads((perfdir/'summary.json').read_text());counts=json.loads((countdir/'counts.json').read_text());assert counts['passed']
 dst.mkdir(parents=True);shutil.copytree(perfdir,dst/'performance');shutil.copytree(countdir,dst/'counts')
 shutil.copyfile(HERE/'METHOD-zh.md',dst/'METHOD-zh.md')
 methods=dst/'reproduction';methods.mkdir()
 for dirname in ['ttg-replacement-visit-20261207','ttg-replacement-visit-resume-20261207','ttg-replacement-visit-counts-20261207','ttg-replacement-visit-analysis-20261207']:
  target=methods/dirname;target.mkdir()
  for p in (ROOT/'reproduction'/dirname).glob('*.py'):shutil.copyfile(p,target/p.name)
 for app in ['erpnext_cost_rollup','openfga_check']:
  shutil.copytree(ROOT/'jaseci_external_tools/conditional_business_suite'/app,dst/'app-source'/app,ignore=shutil.ignore_patterns('__pycache__','.jac'))
 plan=json.loads((perfdir/'plan.json').read_text());runroot=Path(plan['RAM_root']);fixtures=dst/'fixtures';fixtures.mkdir()
 for ci,case in enumerate(plan['cases']):
  chosen=next(x for x in reversed(perf['processes']) if x['case']==case)
  original=json.loads(Path(chosen['summary']['path']).read_text())
  src=Path(original['source']['source_dir']);target=fixtures/case.replace('/','-');target.mkdir()
  for name in ['server.jac','assemble.py','native_suite.py','expected.json','catalog-candidate.json']:
   if (src/name).is_file():shutil.copyfile(src/name,target/name)
  shutil.copytree(src/'dataset',target/'dataset')
 provenance=dst/'provenance';provenance.mkdir()
 for name,r in [('runtime-source.json',plan['source_freeze']),('performance-sources.json',plan['sources'])]:
  assert ref(r['path'])==r;shutil.copyfile(r['path'],provenance/name)
 if 'continuation' in plan:
  parent=plan['continuation']['parent_index'];assert ref(parent['path'])==parent
  shutil.copyfile(parent['path'],provenance/'continuation-parent-index.json')
  parentplan=json.loads(Path(parent['path']).read_text())['plan'];assert ref(parentplan['path'])==parentplan
  shutil.copyfile(parentplan['path'],provenance/'continuation-parent-plan.json')
 countidx=json.loads(Path(counts['index']['path']).read_text());cplan=json.loads(Path(countidx['plan']['path']).read_text())
 for name,p in [('count-index-final.json',counts['index']['path']),('count-plan.json',countidx['plan']['path']),('count-sources.json',cplan['sources']['path']),('count-source-reuse.json',cplan['source_reuse_receipt_ref']['path'])]:shutil.copyfile(p,provenance/name)
 # Public per-process summary is retained locally by the capture lifecycle.
 ss=dst/'process-summaries';ss.mkdir()
 for item in perf['processes']:
  r=item['summary'];assert ref(r['path'])==r;shutil.copyfile(r['path'],ss/(Path(r['path']).parent.name+'.json'))
 cr={r['case']:r for r in counts['rows']};lines=['# ERPNext / OpenFGA：visit 改写实验','',
 '结论：visit 改写保持了本轮声明子集的业务结果，但没有获得整块融合和性能优势。TTG Base/Adaptive 显著变慢；这两个版本目前不适合替代已有加速证据的基准。生产编译器/运行时没有改动，旧递归版本和旧实验单独保留。','',
 '续跑说明：原计划在证据累计留存 512 MiB 上限处停止。保留 12 个完整接纳单元；边界单元不纳入主结果，6 个未接纳单元在独立范围重新执行。OpenFGA r0 与 r1/r2 分别来自两个物理数据库，使用字节相同的 fixture；每个 repeat 内三模式配对，均为新业务进程。旧失败和已完成但未接纳数据不删、不混合。','',
 '## HTTP E2E','',
 '| App (larger) | Off ms/工作流 | TTG Base | TTG Adaptive | Base vs Off | Adaptive vs Off |',
 '|---|---:|---:|---:|---:|---:|']
 for d in perf['rows']:
  lines.append('| '+d['case']+' | '+' | '.join(f"{d['modes'][m]['mean_ms']:.2f}" for m in ['off','base','adaptive'])+f" | {d['base_vs_off_pct']:+.2f}% | {d['adaptive_vs_off_pct']:+.2f}% |")
 lines+=['','负数代表较快。柱子为三个进程均值的算术平均；黑点为全部三个进程值。样本数少，只作描述性比较。','', '![HTTP E2E](performance/e2e.png)','',
 '## 动态读取分组','',
 '| App | Off Access | Base Access | 严格过程内有效单元 | 动态 SQLBlock | 未覆盖 singleton | 跨过程有效单元 |',
 '|---|---:|---:|---:|---:|---:|---:|']
 for case,c in cr.items():lines.append('| '+case+' | '+' | '.join(str(c[k]) for k in ['off_native_accesses','base_native_accesses','intra_effective_units','dynamic_sqlblocks','uncovered_accesses','inter_effective_units'])+' |')
 lines+=['','![动态计数](counts/dynamic-counts.png)','',
 '有效单元 = 已证明的组/块 + 未覆盖读取的逐个 singleton。不是静态模板数量，也不把未覆盖读取隐去。严格过程内分组是保守离线分区，不是另行实现并计时的 SQL 执行器。完整计数及 unknown 原因见 counts/counts.json。','',
 '## 当前融合能力','']
 for d in perf['rows']:
  c=d['business_catalog'];lines.append(f"- {d['case']}：业务入口及实际 helper 共 {c['static_templates']} 个静态 SQLBlock 模板，{c['static_regions']} 个静态 SQLRegion；动态执行数见上表，不能用模板数替代。")
 requests=json.loads((perfdir/'requests.json').read_text());jobs=sum((r['observed_pool_futures'] or 0) for r in requests)
 lines+=['',f'所有 378 个业务 HTTP 的 post-response drain 记录合计 observed_pool_futures={jobs}（这是实际 Future 数，不是命中数）。完整模式与机制记录见 performance/mechanisms.json。','',
 '## 变慢的具体证据','',
 '| App / 模式 | 后台任务/工作流 | 前台路径 SQL | 前台 payload SQL | 后台 SENT | 后台 Ready |',
 '|---|---:|---:|---:|---:|---:|']
 wire=json.loads((perfdir/'wire-accounting.json').read_text())
 for row in wire['rows']:
  m=row['means'];values=[m.get(k,0) for k in ['observed_futures','foreground:purpose:ordinary_path','foreground:purpose:payload','background_prefetch:SENT','background_prefetch:Ready']]
  lines.append('| '+row['case']+' / '+row['mode']+' | '+' | '.join(f'{v:.2f}' for v in values)+' |')
 lines+=['',
 '这不是笼统的“前后台抢资源”：当前没有整图/区域融合，却产生了大量局部小预取任务；前台路径与 payload SQL 几乎没有减少，额外增加了后台路径、payload、snapshot import、事务开始/回滚、worker identity 等 SQL。SENT 是协议语句数，Ready 是协议完成周期，两者不与逻辑 Access 或纯网络耗时混用。全部三进程和工作流向量见 wire-accounting.json。',
 '这些证据证明了预取工作量放大及几乎没有前台替代收益，但没有将总延迟定量拆成前台 CPU、后台 CPU、锁等待和网络等待。不能把 5–6 倍慢化直接称为 cost model 的纯 CPU 开销。','',
 '## 编译器拒绝的具体位置','',
 '- ERPNext：实际 CostCollect 的 effect-graph 诊断为 `Not a direct graph path`。当前通用证明器要求 visit target 本身是图表达式，不能在这里把 `visit items` / `visit children` 连接回已执行查询的局部结果变量。',
 '- OpenFGA：实际 PermissionVisit 的诊断为 `Conditional/reordered visit`。队首插入 visit 是为了保持原串行 DFS/短路工作顺序，当前通用 effect-graph 证明器明确拒绝它。',
 '- 另一条 access-dependency 证明器要求 Root handler，并且只证明无环、每 handler 至多一次的路径；本轮两个 helper 从实际业务节点进入，返回未认证。完整实际诊断见 performance/catalog-diagnostics.json。这里只定位当前首先触发的拒绝，不声称改掉这一行就能自动证明后面的 visited/memo、分支与类型约束。',
 '- 两者 SQLRegion 都为 0；Adaptive 开关开启也没有获得跨块融合机会。本轮不能作为 Adaptive 期望访问次数模型预测准确性的证据。','',
 '## 具体改进方案（尚未实施，不能当成新性能结论）','',
 '1. **阻止无收益的细粒度回退提交**：对没有已证明提前执行机会、且只有一个紧邻 Access 的局部 fallback，不要导出 snapshot/申请后台 worker。应在昂贵提交之前走原生读取路径。这个规则不应拿“第一个 Access 提前量小”去否决后续包含大量访问的完整 SQLBlock。',
 '2. **补通用 query-result → visit 数据依赖**：把局部变量的唯一定义、缓存/别名、实际 origin 和类型连接到 visit，不要求应用把已经缓存的 query 再写一遍。ERPNext 还需要对请求内 visited/memo、共享 DAG 和纯数值输出给出保守证明；assembly 已不依赖数据库，可继续留在前台 HTTP 内。',
 '3. **保留 OpenFGA 的真实控制语义**：显式处理 DFS 队列顺序、直接授权优先、分支局部环检查与短路。可编译的条件才下推 SQL；不能确定全部必访的读取应进入有资格证明的条件 region，而不是伪装成确定性 block。不要删除缓存/短路、扩大 Off 读取量来制造加速。',
 '4. 完成通用编译器/回退调度修复后，再按同一 fixture/三模式/动态计数规格复测；当前记录不承诺修复后的加速幅度。','',
 '## 完整性与文件','',
 '18/18 性能单元，108 工作流，378 HTTP；4/4 独立 count-only 单元，14 HTTP。全部业务结果和完整物理状态核验通过。源码开始/结束一致；owned PG 已停止，隧道和所有子进程结束。所有变慢结果保留。','',
 '- 方法、数据库构建与统计口径：[METHOD-zh.md](METHOD-zh.md)。',
 '- 主性能表：[performance/performance.csv](performance/performance.csv)，全部进程：[performance/processes.csv](performance/processes.csv)。',
 '- 动态计数：[counts/counts.csv](counts/counts.csv)，逐成员证据与未覆盖列表在 counts/。',
 '- fixture 与生成的 Jac：fixtures/；移植与上游出处/许可证：app-source/。',
 '- 当前完整公共原始日志无损归档与 SHA 引用：performance/summary.json 和 provenance/count-index-final.json；私有认证信息不进入报告。',
 '- 重现脚本：reproduction/；生命周期、源码闭包及模式绑定：provenance/。','']
 (dst/'REPORT-zh.md').write_text('\n'.join(lines))
 write(dst/'manifest.json',dict(passed=True,performance_input=ref(perfdir/'manifest.json'),count_input=ref(countdir/'manifest.json'),files=[ref(p) for p in sorted(dst.rglob('*')) if p.is_file()]))
 print(json.dumps(dict(delivery=str(dst),bytes=sum(p.stat().st_size for p in dst.rglob('*') if p.is_file()),manifest=ref(dst/'manifest.json'))))
if __name__=='__main__':package(*sys.argv[1:])
