"""Prepare the handoff text. All links in the exported rule digest are local or public."""
from layout import *
import re,shutil
out=Y/'deliverable'
p=out/'RULES-zh.md'
rules=(W/'VisitWeave/experiments/dbridge/frozen-v1/RULES-zh.md').read_text()
p.write_text('> 规则正文来自 VisitWeave/experiments/dbridge/frozen-v1。下文中的源码路径均相对该目录，详见本交付的 programs.json 与 sites.csv。\n\n'+re.sub(r'\[([^\]]+)\]\(((?!https?://)[^)]+)\)',r'\1 (`\2`)',rules))
def rows(path):
    with path.open()as f:return list(csv.DictReader(f))
main=rows(out/'main-7.csv')
groups={}
for r in main:
    groups.setdefault(r['app'],{})[r['arm']]=r
assert len(groups)==21
body="""# DBridge reproduction · 大库重测 2026-12-28

仅增加数据库指标。主实验见 [main-7.csv](main-7.csv)，扩展实验见 [supplemental-6.csv](supplemental-6.csv)。两张表分别合并本轮第七组与 [本轮六组](../../visitweave-full-20261228/all21/results.csv)，不改变此前的论文数据。本次 DBridge 仅测量数据库指标。其余组的 E2E、动态图分组、预测准确性和利用率见本轮主测。DBridge 与六组分阶段测量。

## 如何复查

在本目录运行 `python3 -B combine.py`。标准库即可。脚本先核对 [parents.json](parents.json) 指向的三份原始数据文件哈希，再校验 441 个主实验和 486 个扩展实验的进程级表项，并对比汇总表。扩展实验包含下述别名与复用，表项数不能解读为独立进程数。

主实验的 [dbtime-process.csv](dbtime-process.csv)、[exchanges-process.csv](exchanges-process.csv)、[workflows.csv](workflows.csv) 只含本次新测的 DBridge。每个应用使用对应约 6.5 GB 的正式镜像。每组 3 个独立应用进程，各含 1 次冷启动、2 次预热、8 次评估 workflow。先在进程内取评估均值，再对三个进程等权平均。11 个非 Deep 应用另有各 1 个 pilot，不纳入。通过业务 oracle、数据库状态、SQL 错误与缺失时长检查，并从校验过的归档回读逐工作流时间。读写使用新恢复的数据库副本。协议时间按客户端从发送至 ReadyForQuery 的区间取并集，包括业务请求事务控制，排除初始连接 Ready、准备与验证。PostgreSQL 时间为服务端处理时间之和，两者不可相加。交换数按协议边界统计，不按 ORM 调用次数推断。

[shapes.json](shapes.json) 记录按应用归一化的 SQL 和人工复核分类。相关联合返回关系和目标字段，计 combined。Deep 的关系视图读取按原实验分类。菜单 DISTINCT 的 parent_id 是子页面的业务属性，查询经过关系并读取该属性，按原视图分类计 combined。写入保留 write 分项。分类仅用于解释构成，总数独立来自实际协议记录。

[扩展进程表](supplemental-process.csv) 每点取三个进程，每进程只取前三次评估。OpenMRS 新测 8 点共 24 个正式进程及 3 个不纳入统计的 pilot。6.5 GB 点复用本次主测，标记 main_first_three_evaluations。RTT 表示注入量，见 [前后探测](probes.csv)。JDrive、OpenFGA 保持原版，各自的 27 个表项引用本轮补充实验 Sequelize 数据，标记 alias_unchanged_sequelize。别名之间没有独立速度差的证据。补充实验原计划有五组，不含 Base。

## 适用范围

图例建议使用 **DBridge reproduction**。该组在同一 Sequelize 输入上手工应用选定的已发表规则，未运行官方编译器或异步执行系统。Deep10 与 Reformulator 使用相同的 helper 输入。只处理经审核的局部查询，不跨递归层、动态队列或尚未求值的条件推断后续访问。不能据此推断完整 DBridge 的性能上限。参见 [规则](RULES-zh.md)、[122 个静态位置](sites.csv)、[程序哈希](programs.json)、[归档索引](audit.csv)。

## 主实验概览

时间单位为 ms/workflow。前三列时间分别为 Sequelize、Reformulator 和 DBridge，后列为 VW Adaptive。不同轮次之间的微小差距不宜作优劣结论。

|应用|规则|Seq|Reformulator|DBridge|VW Adaptive|DBridge 交换|
|---|---|---:|---:|---:|---:|---:|
"""
for a,r in groups.items():
    keys=['sequelize_helper','reformulator_helper'] if 'sequelize_helper'in r else ['sequelize_original','reformulator']
    keys+=['dbridge_manual_reproduction','jac-adaptive-wait']
    body+='|'+a+'|'+lock[a]['decision']+'|'+'|'.join('%.2f'%float(r[k]['protocol_union_ms'])for k in keys)+'|'+r[keys[2]]['ready_messages']+'|\n'
(out/'README.md').write_text(body)
for f in out.iterdir():
    if f.name!='SHA256SUMS':assert b'/home/baichuan' not in f.read_bytes(),f
(out/'SHA256SUMS').write_text(''.join(ref(f)['sha256']+'  '+f.name+'\n'for f in sorted(out.iterdir())if f.name!='SHA256SUMS'))
