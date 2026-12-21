from pathlib import Path
from collections import Counter
import csv,statistics,hashlib,json
from analyze_time import APPS,MODES,dump
h=Path(__file__).resolve().parents[2]/'project-notes/measurements'/Path(__file__).resolve().parent.name
z=h/'results'
def read(n):
 with (z/(n+'.csv')).open() as f:return list(csv.DictReader(f))
summary=read('summary')
requests=read('requests')
modes=['Sequelize','Reformulator','Jac Off','VW Base','VW Adaptive','VW Assume One']
appnames=dict(zip(APPS,['TYPO3','Contao']))
grp={'unnamed':'不复用','named':'命名复用'}
def avg(rr,k):return statistics.mean(float(x[k])for x in rr)
def fmt(v):return f'{v:.2f}'
s={(q['app'],q['mode'],q['arm']):q for q in summary}
assert len(s)==24 and len(requests)==2160
ops=[]
for a in APPS:
 for arm in grp:
  for m in MODES:
   sel=[r for r in requests if r['app']==a and r['mode']==m and r['arm']==arm and int(r['w'])>=3]
   assert len(sel)==45
   for name in dict.fromkeys(r['operation']for r in sel):
    own=[r for r in sel if r['operation']==name];assert len(own)==9
    ops.append(dict(app=a,mode=m,arm=arm,op=name,**{k:avg(own,k)for k in ['protocol_ms','pg_ms','exchanges','sql','worker_completed','worker_cte_ms','stat_rows','calls','plans','plan_ms','target_parse','reused_target','worker_rows','worker_received','js_reuse','bg_reuse','reuse']}))
if (z/'per-operation.csv').exists():
 assert read('per-operation')==[{k:str(v)for k,v in r.items()} for r in ops]
else:dump(z,'per-operation.csv',ops)
out=['# TYPO3 与 Contao 双机大库短测','',
'2026-12-21。应用在 clarity3，直连 clarity1 上的 PostgreSQL 18.6 专用副本。沿用 12 月 20 日四层菜单，每个应用选中 781 页、781 条边，两库分别为 6.499 和 6.499 GB。全库 anchors 表分别有 7,897,843 与 7,480,522 行。使用本轮合并关系与对象、延迟邻边加载的实验原型。原生查询缓存开，特殊 origin 缓存关。Prefetch 容量 16,384，单 worker，优化模式开启等待。','',
'先完成不复用的 36 个进程，再完成命名复用的 36 个进程。每阶段依次测 TYPO3 和 Contao，每库启动一次专用实例，未清空操作系统文件缓存。每种模式 3 个独立进程，轮换顺序。每进程 1 次冷启动、2 次预热、3 次评价。每工作流 5 个业务请求，逐请求校验结果。每个应用的两种 JS 代码经哈希核对一致，Reformulator 正常产出但未改写。二者独立测量，差值不代表优化效果。','',
'主指标为 Client Protocol Time。每个请求取各连接从协议发送到 ReadyForQuery 的区间并集，工作流内相加。PostgreSQL 时间累计 Parse、Bind、Execute 和简单语句时长，已含在协议区间内，不与主指标相加。SSH 日志回读在业务计时之外。客户端解码、传输、调度等也可能影响主指标。计量不包括应用输出构造的全部时间，不是 HTTP E2E。','',
'比较对象为保持参数化、每次 Parse 的匿名模式，与同连接复用相同模板的命名模式。覆盖 Jac 前台一跳与支持的后台查询及 JS 视图读取，同一系统两组保留同样的目标 SQL 模板和控制语句。两种 JS 运行均用测量驱动把 UUID 参数化，均不代表开箱配置。Jac 前台请求结束执行 DISCARD ALL，下次请求重新准备。后台使用单独的只读连接，事务回滚后 RESET ALL。JS 的同进程连接跨请求复用。命名不保证 PostgreSQL 采用通用计划。两个阶段顺序固定，跨阶段差值可能受缓存和时段影响。','']
for key,title in [('protocol_ms','客户端协议时间，ms/工作流'),('pg_ms','PostgreSQL 日志累计，ms/工作流'),('exchanges','协议交换/工作流'),('sql','SQL 执行/工作流'),('plans','目标 SQL 规划次数/工作流'),('worker_completed','完成的后台任务/工作流')]:
 out+=['## '+title,'','| 应用 | 设置 | '+' | '.join(modes)+' |','|---|---|'+'---:|'*6]
 for arm in grp:
  for a in APPS:out+=['| '+appnames[a]+' | '+grp[arm]+' | '+' | '.join(fmt(float(s[a,m,arm][key])) for m in MODES)+' |']
 out+=['']
out+=['## 三进程协议时间范围，ms/工作流','','| 应用 | 模式 | 不复用 | 复用 | 复用后均值变化 |','|---|---|---:|---:|---:|']
for a in APPS:
 for m,mode in zip(MODES,modes):
  rows=[s[a,m,k]for k in grp]
  delta=float(rows[1]['protocol_ms'])/float(rows[0]['protocol_ms'])-1
  out.append('| '+appnames[a]+' | '+mode+' | '+' | '.join(fmt(float(x['low']))+'–'+fmt(float(x['high']))for x in rows)+f' | {delta:+.1%} |')
out+=['','## 命名复用实际发生在哪里','','目标 SQL 每工作流均值。用客户端 Bind 帧和数据库日志逐请求核验，执行次数等于 Parse 次数加复用次数。规划次数来自 pg_stat_statements 的 plans 增量，命中预备语句仍可能产生新规划。下表包含前后台目标读取，控制、会话初始化等其他 SQL 仍计入总协议时间。','',
'| 应用 | 模式 | 目标执行 | Parse | 复用 | 规划 | 规划耗时 ms |','|---|---|---:|---:|---:|---:|---:|']
for a in APPS:
 for m,mode in zip(MODES,modes):
  out.append('| '+appnames[a]+' | '+mode+' | '+' | '.join(fmt(float(s[a,m,'named'][k]))for k in ['calls','target_parse','reused_target','plans','plan_ms'])+' |')
out+=['','## Adaptive 和 Assume One 的后台成本','','后台返回行数取目标 CTE 的 pg_stat_statements.rows 增量，可能包含关系行、空标记和重复出现的节点。接收字节包含整个后台批次 PostgreSQL 消息头和控制消息。两者都不能直接当作独立对象数或浪费量。后台 CTE 耗时为数据库日志中的 Parse、Bind 和 Execute 之和。','',
'| 应用 | 设置 | 模式 | 后台返回行 | 后台接收 MB | 后台 CTE ms | 其中 Execute ms |','|---|---|---|---:|---:|---:|---:|']
for a in APPS:
 for arm in grp:
  for m,mode in zip(MODES[-2:],modes[-2:]):
   r=s[a,m,arm]
   out.append('| '+appnames[a]+' | '+grp[arm]+' | '+mode+' | '+' | '.join(fmt(float(r[k])/(1e6 if k=='worker_received' else 1))for k in ['worker_rows','worker_received','worker_cte_ms','worker_cte_execute_ms'])+' |')
out+=['','## 校验与证据','',
'72 个独立进程，432 个工作流，2,160 个请求。主结果取 216 个评价工作流，1,080 个请求。对每个进程的三次评价取均值，再对三进程等权平均，范围为进程均值最小和最大值。先导样本不计入结果。逐请求核对业务输出、数据库日志、后端 PID、执行次数、预备语句策略和后台任务闭合。每进程前后对照所选 781 页和根对象快照。未做全库逐字节比较。按应用、模式、进程序号、工作流和操作配对检查两阶段 1,080 对请求的目标 SQL 日志摘要、执行数、交换数、目标总行数、后台批次数和前台单起点处理。','',
'[结果](summary.csv) · [逐请求类型](per-operation.csv) · [进程](process.csv) · [逐工作流](workflows.csv) · [全部请求](requests.csv) · [开关比较](effects.csv) · [运行日志](../run.log) · [专用实例生命周期](../lifecycle.jsonl)']
(z/'REPORT-zh.md').write_text('\n'.join(out)+'\n')
