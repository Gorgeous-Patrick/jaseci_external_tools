"""Chinese delivery from the complete fixed-statistics short test; no raw DB reads."""
import hashlib,json,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'project-notes/measurements/visitweave-region-wait-fix-20261216'
def main():
 out=E/'delivery-analyzed-v1';rows=json.loads((out/'summary.json').read_text())
 idx=json.loads((E/'analyzed-final1/index.json').read_text())
 assert idx['passed'] and idx['source_after_passed'] and len(idx['cells'])==72 and idx['status']['pg_status']==3 and not idx['cleanup_errors']
 names={'jdrive':'JDrive（255 folders）','jdrive_rw':'JDrive RW（255 folders）','openfga_rw':'OpenFGA RW（moderate）','watershed_larger':'Watershed Deep（larger，1,023 nodes）'}
 lines=['# VisitWeave 条件 SQLRegion 等待点修复与四应用短测','',
 '运行时 bug 已修复，40 项定向测试通过。最终统计以 `analyzed-final1` 为准：72/72 个独立应用进程、360/360 个 workflow 完成，完整业务输出和数据库状态检查通过，源码前后哈希一致，专用 PostgreSQL 已停止且无 PID。GB 实验始终暂停。','',
 '## 性能结果','',
 '单位为 ms/完整原生 workflow，**不是 HTTP 延迟**。每组先计算每进程 3 次 eval 的均值，再对 3 个进程取算术平均。变化为修复后/修复前−1；负数表示更快。所有重复、冷启动和预热数据均保留。','',
 '| 应用 | 模式 | 修复前 | 修复后 | 变化 |','|---|---|---:|---:|---:|']
 for r in rows:lines.append(f"| {names[r['app']]} | {r['mode'].capitalize()} | {r['before_ms']:.2f} | {r['after_ms']:.2f} | {r['change_percent']:+.2f}% |")
 regressions=[r for r in rows if r['mode']!='off' and not r['within_5_percent']]
 lines+=['',('按预先采用的 5% 工程回退线，Base/Adaptive 全部通过。' if not regressions else '以下组超过 5% 工程回退线，不能宣称所有性能保持不变：'+ '；'.join(names[r['app']]+' '+r['mode']+f" {r['change_percent']:+.2f}%" for r in regressions)+'。'),
 '这只是每组 3 个独立进程的短测，不是严格统计等价证明；进程向量、范围与配对比值见 `summary.json` 和 `processes.csv`。没有删除长尾或不利样本。','',
 '| 应用 | 修复后 Off | Base 相对 Off | Adaptive 相对 Off |','|---|---:|---:|---:|']
 for app in names:
  group={r['mode']:r for r in rows if r['app']==app};off=group['off']['after_ms']
  lines.append(f"| {names[app]} | {off:.2f} | {100*(group['base']['after_ms']/off-1):+.2f}% | {100*(group['adaptive']['after_ms']/off-1):+.2f}% |")
 lines+=['','## 两个 RW 的性能指标为何尚未通过','',
 'JDrive RW Adaptive 的最大修复后 eval 为 1481.94 ms，当次显式后台等待仅 20.69 ms；同一进程的 PostgreSQL 日志存在 1281.660 ms、1327.716 ms 的 COMMIT。OpenFGA RW 对应最长 eval 为 789.45 ms，显式等待 31.07 ms；同一进程日志出现 428.077 ms 等长 COMMIT。详见 `../final-long-sql.json`。日志对齐到进程，不声称已经精确分摊每一个 workflow 的所有提交。',
 '这说明不能把这些长尾全部解释成等待点自身耗时；数据库提交长尾是已确认的干扰因素。但所有长尾仍计入主均值，不能删掉它们宣布通过。当前只能确认修复功能正确，两个 RW Adaptive 的平均性能不回退尚未获得证据。下一步应优先核查 clarity1 该实例的 WAL/提交 I/O 稳定性，再复核两个 RW；不应依据这批受长尾影响的数据调预测阈值。',
 '表中变快的组同样可能受到原版本长尾影响，不把全部差异归因于补丁。最终 OpenFGA 原版本虽未显式等待，后台仍能及时完成并发布；修复证明的是等待机制接入，不能把本批描述为首次避免 stale 或必然提速。',
 '', '## 修复内容与边界','',
 '条件 visit SQLRegion 可以由多个 block 组成，因此任务没有单个 `bound_block`。旧实现只有 `bound_block` 存在时才注册等待键；节点读取的原生 SQL 等待入口又仅允许 edges-only 查询。先前观测到 OpenFGA RW 已提交后台任务，但前台不等待，随后写入使任务失效。最终 ANALYZE 完备批次中，旧版任务可以在原生读取期间自行完成并发布，但等待计数仍为 0；新版等待计数为 1。这些情况都如实保留。',
 '补丁仅改两份生产文件：`ttg_access_plan.py` 注册经证书确认的条件 Region 入口等待键，并按实际 SQL、参数、actor 与 origin 绑定；`query_planner.impl.jac` 允许完整、无 residual 的节点 SQL 查询进行同样的精确匹配。预测模型、SQL 展开、容量、业务逻辑均未改。epoch、取消、ACL、完整性检查及原生回退全部保留。',
 '等待只针对已提交且精确匹配的入口任务；不猜测后代 origin。预加载 topology 路径仍沿用旧 compiled-alias 机制，未改成整区域强制等待。关闭等待开关的行为也保留。','',
 '## 机制与正确性（以下机制统计为 Adaptive）','']
 mechanism=[]
 for app in names:
  for version in ['before','after']:
   selected=[c for c in idx['cells'] if c['app']==app and c['version']==version and c['mode']=='adaptive']
   counters=[]
   for c in selected:
    v=json.loads(Path(c['result']).read_text())
    for wf in v['results']:
     if wf['phase']!='eval':continue
     assert wf['business_passed'] and wf['physical_passed']
     for op in wf['operations']:
      b=op['prefetch']['fusion']['background_sql'];counters.append({k:b[k] for k in ['enqueued','block_wait_count','stale','published_paths','published_payloads','worker_errors']})
   ranges={k:[min(c[k] for c in counters),max(c[k] for c in counters)] for k in counters[0]}
   mechanism.append(dict(app=app,version=version,mode='adaptive',eval_operations=len(counters),ranges=ranges))
   lines.append(f"- {names[app]} / {version}：{len(counters)} 个 eval 操作；等待次数范围 {ranges['block_wait_count']}，失效任务 {ranges['stale']}，发布关系键 {ranges['published_paths']}，对象 {ranges['published_payloads']}，worker errors {ranges['worker_errors']}。")
 lines+=['',
 '关系键/对象发布数是缓存机制计数，**不是 SQL 数或网络 RTT**。本次没有计数协议交换。',
 'JDrive RW 在同一个原生 workflow 内先读、修改 `trashed`、再读，可见目录 193→97；OpenFGA RW 先读、将目标 grant 的 expires 从 200 改为 50、再读，授权 true→false。每次修改后检查所有业务节点字段、边方向与重数、owner 和 root 集合；原只读应用未被改写。Watershed 每个 workflow 执行三个原定阈值操作，最终 Base/Adaptive 强制要求实际 enqueue、等待、发布且无 stale，不能以原生回退冒充优化成功。','',
 '## 环境和最终协议','',
 '- DB 在 clarity1，PostgreSQL 18.6；runtime 在本机，直连 TCP 55436。SSH 仅用于本任务专用 PG 生命周期控制。既有集群与暂停的 GB 实验均未修改。',
 '- 修复前后使用相同冻结运行时及容量设置；after 只应用 `production.patch`。绑定见 `../runtime-binding.json`，before commit 为 3dceeed7f3b6be94f941a51d017447ab95cce758。测试不改变统计阈值、索引、等待设置或预测参数。',
 '- 四个新数据库，每应用一个固定 fixture；每单元新应用进程、模型和连接池。Off/Base/Adaptive 顺序及 before/after 顺序轮换。Base 和 Adaptive 在前后两版本均启用等待，worker 数为 1。',
 '- 每进程 1 cold + 1 warmup + 3 eval；cold 仅表示新应用进程首次 workflow，数据库/OS 缓存没有人为清空。完整状态校验会预热数据。RW 每个 workflow 前用原生写复位。',
 '- 每进程计时前执行 ANALYZE，记录实际表统计且校验 anchors 行数与完整 fixture 相等。建库、导入、ANALYZE、状态校验和复位均在计时外。',
 '- 计时包括 context、root/start lookup、业务代码、预取结束/drain、最终 commit 和 close。业务中也可能发生提交；末尾 commit_ms 不能代表全部数据库提交时间。各段包含关系明确，不把等待时间再加到 workflow 时间上。',
 '- Watershed workflow 是三个操作耗时之和；其余三个 app 每 workflow 一个原生入口。总计 540 次原生操作，eval 统计 216 个 workflow/324 次操作。','',
 '## 前期异常与结果保留','',
 '1. 原 `pilot-v1`、`main-v1` 因 /proc RSS 在进程退出瞬间消失而被监控误报；新监控重新检查退出状态，并对持续缺失设上限。原日志和失败目录保留，未混入统计。',
 '2. `main-v2` 的 72 个单元业务均通过，但反复建库出现严重存储长尾。原生 PostgreSQL 日志中 JDrive RW 最慢 COMMIT 为 5944.845 ms；checkpoint 曾耗时 346.428 s，其中 sync 222.192 s/4472 files。原 60 秒停机超时保持原样，后续单独状态确认 PG3/noPID，见 `../main-v2-completion.json`。不把延迟全归因于 runtime。',
 '3. 最初原生短测入口保留了旧 walker 类引用。Watershed 证明实际报 Effect graph dispatch differs：证书与当前模块的 Reach 类型身份不同。改为从同源当前已加载模块取得 walker 后，原有证明成功。仅修正 harness，不放松 dispatch 检查；旧 Deep 结果仅代表原生回退，不代表优化性能。',
 '4. `validation-final1` 已复用固定 fixture，但没有手动 ANALYZE。实际 pg_stat_user_tables 表明首次 autoanalyze 在 RW、OpenFGA、Watershed 测量中途发生。时间对齐见 `../validation-statistics-alignment.json`。因此补齐标准统计信息准备后执行当前 `analyzed-final1`，两批不合并。',
 '5. 四进程 GC 诊断没有在测量窗口观察到 GC，也未复现原 JDrive 等待尖峰；这不能排除早先尖峰与 GC 有关，更不能证明其原因。诊断带有探针，不作主性能数据。',
 '6. fixture 复用预检一次因自定义 pgwire 不接受 psycopg 占位符而在存在性检查失败，未执行业务；已修正查询并保存原失败。没有修正后偷偷保留旧样本。','',
 '## 复现与证据','',
 '```bash',
 'python3 -B reproduction/visitweave-region-wait-analyzed-20261216/run.py --stage pilot --attempt newpilot',
 'python3 -B reproduction/visitweave-region-wait-analyzed-20261216/run.py --stage main --attempt newmain',
 '# analyze.py 当前绑定本次 analyzed-final1；另一次运行应显式改输入与新输出目录。',
 'python3 -B reproduction/visitweave-region-wait-analyzed-20261216/analyze.py',
 '```','',
 '输出目录必须是新的。各单元的 started.json/stopped.json/native.log/result.json 记录命令、PID、超时、退出状态、原始逐次时延和机制数据；statistics-before.json 记录计时前统计准备。index.json/source-before.json/source/ 绑定协议、代码、源码末尾验证及专用 PG 生命周期。私有连接凭据保持 0600，不是公开交付文件。',
 '最终性能文件：`summary.csv/json`、`processes.csv/json`、`requests.csv/json`；机制：`mechanism.json`、`mechanism-check.json`。更完整复现背景见 `../REPRODUCE.md`，旧阶段报告与数据全部保留。','']
 (out/'REPORT-zh.md').write_text('\n'.join(lines))
 (out/'mechanism-check.json').write_text(json.dumps(mechanism,indent=2))
 (E/'README-zh.md').write_text('# 本次交付\n\n最新报告：[等待点修复与四应用短测](delivery-analyzed-v1/REPORT-zh.md)。\n\n以 analyzed-final1 为主统计，原 main-v2、validation-final1、所有失败和诊断均保留、不混合。GB 实验未恢复。\n')
 files=[p for p in out.iterdir() if p.is_file() and p.name!='manifest.json']
 manifest=dict(primary_index=str(E/'analyzed-final1/index.json'),primary_index_sha256=hashlib.sha256((E/'analyzed-final1/index.json').read_bytes()).hexdigest(),files=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p in sorted(files)])
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
 print(json.dumps(dict(report=str(out/'REPORT-zh.md'),regressions=[dict(app=r['app'],mode=r['mode'],change_percent=r['change_percent']) for r in regressions]),indent=2))
if __name__=='__main__':main()
