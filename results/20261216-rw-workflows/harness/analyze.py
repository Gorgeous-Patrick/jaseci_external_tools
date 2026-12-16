"""Saved accepted samples only; exact workflow means, no pooled-request CI."""
import csv,hashlib,json,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
E=ROOT/'project-notes/measurements'/HERE.name
index=json.loads((E/'main-v1/index.json').read_text())
assert index['passed'] and index['source_after_passed'] and not index['cleanup_errors']
assert index['status']['pg_status']==3 and not index['status']['pidfile_exists']
assert len(index['cells'])==18
out=E/'delivery-v1';out.mkdir()
rows=[];processes=[];refs=[]
for cell in index['cells']:
 p=Path(cell['result']);v=json.loads(p.read_text());assert v['passed'] and len(v['results'])==5
 refs.append(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
 ev=[x for x in v['results'] if x['phase']=='eval'];assert len(ev)==3
 for r in v['results']:
  bg=r['prefetch'].get('fusion',{}).get('background_sql',{})
  rows.append(dict(app=cell['app'],mode=cell['mode'],repeat=cell['repeat'],pid=v['pid'],phase=r['phase'],request=r['index'],workflow_ms=r['workflow_ms'],drain_ms=r['drain_ms'],commit_ms=r['commit_ms'],enqueued=bg.get('enqueued',0),stale=bg.get('stale',0),published_paths=bg.get('published_paths',0),published_payloads=bg.get('published_payloads',0),worker_errors=bg.get('worker_errors',0),block_wait_count=bg.get('block_wait_count',0),block_wait_ms=bg.get('block_wait_ns',0)/1e6,conditional_base_native=bg.get('conditional_base_native',0),business_passed=r['oracle_passed'],physical_passed=r['physical_passed']))
 processes.append(dict(app=cell['app'],mode=cell['mode'],repeat=cell['repeat'],pid=v['pid'],mean_ms=statistics.mean(x['workflow_ms'] for x in ev),min_ms=min(x['workflow_ms'] for x in ev),max_ms=max(x['workflow_ms'] for x in ev)))
points=[]
for app in ('jdrive_rw','openfga_rw'):
 off=statistics.mean(x['mean_ms'] for x in processes if x['app']==app and x['mode']=='off')
 for mode in ('off','base','adaptive'):
  p=sorted([x for x in processes if x['app']==app and x['mode']==mode],key=lambda x:x['repeat']);assert len(p)==3
  means=[x['mean_ms'] for x in p];point=statistics.mean(means)
  points.append(dict(app=app,mode=mode,mean_ms=point,process_means_ms=means,min_process_ms=min(means),max_process_ms=max(means),percent_vs_off=100*(point/off-1),speedup=off/point))
for name,data in [('requests.csv',rows),('processes.csv',processes),('summary.csv',points)]:
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
summary=dict(passed=True,apps=2,processes=18,workflows=90,evaluation_workflows=54,points=points,input_refs=refs)
(out/'summary.json').write_text(json.dumps(summary,indent=2))
lines=['# JDrive / OpenFGA 独立 R/W 变体小测试','',
'已完成两个新变体，原 app、编译器和运行时未修改；GB 实验保持暂停。当前名称为 jdrive_rw / openfga_rw，后续可改名。','',
'## 实际性能','',
'单位 ms / 完整原生业务 workflow。先对每个进程的 3 次 eval 求均值，再对 3 个独立进程等权平均；括号为 3 个进程均值范围。没有把 9 次请求当作 9 个独立实验。','',
'| 应用 | 模式 | 均值 ms | 进程均值范围 ms | 相对 Off |','|---|---|---:|---:|---:|']
for x in points:lines.append(f"| {x['app']} | {x['mode']} | {x['mean_ms']:.2f} | {x['min_process_ms']:.2f}–{x['max_process_ms']:.2f} | {x['percent_vs_off']:+.2f}% |")
lines += ['', '## workload 与正确性','',
'- JDrive：255 Folder / 255 Contains，保留原字段与两个 trashed 子树；完整可见目录读取 → 将 folder:1.trashed 置 true → 重新读取。完整 UUID/name/depth/path 逐项比对独立边遍历 oracle，193 个可见节点变为 97。',
'- OpenFGA：63 个主对象 + 共享/循环组，共 164 业务节点、196 边；bob 授权检查 → 唯一有效授权 expires 从 200 改为 50（now=100）→ 新 PermissionVisit 检查；结果 True→False。保留共享、循环路径判断及提前终止。这是授权有效期更新，不是关系删除。',
'- 18 个正式单元、90 个 workflow 全部返回值正确；写前/提交后在新 Session 从数据库检查全部业务字段、节点类型、完整边多重集、有向性、所有权以及稳定 Root 清单。每个 workflow 前原生恢复目标字段，恢复耗时单独保存且不进入主时间。',
'- 不手动清缓存，不替换查询结果，不关闭 seen/提前终止；优化模式验证 actual ttg_mode、region_prediction_enabled、block_wait_enabled、worker_errors=0 和全部 pending jobs 已清空。',
'- 原 app 源码 lineage 保存在 jaseci_external_tools/rw_workflow_suite/*/source-lineage.json。',
'', '## 协议与范围','',
'- clarity3 运行本地 Jac，clarity1 PostgreSQL 18.6 专用新 owner，直连 TCP 55436；没有 DB 数据经 SSH 转发。旧 GB owners 和镜像未启动、未修改。',
'- 使用与暂停 GB 实验一致的冻结 runtime-large 快照；全源 SHA 在运行前后核实。Base/Adaptive 开等待点，后台 1 worker，Adaptive 使用 learned region estimator。',
'- 每 app×mode 3 个独立进程，每进程 1 cold + 1 warmup + 3 eval。按重复轮换 Off/Base/Adaptive 顺序。短测有意只用 1 次 warmup，不等于完整实验的协议。冷启动、warmup、所有进程向量均保留。',
'- 每个进程新建独立数据库和相同 fixture；创建和验证不计入主时间。DB/OS 缓存未强制冷却，不声称冷盘性能。模型在新进程重新开始，同进程学习状态保留。',
'- 主计时为 Context 创建、root/start 查找、两次业务读取与写入、后台 drain、提交和 Context.close 的总时间。没有 HTTP 层，不可直接当作此前 HTTP E2E；原生 JDrive report 的输出工作仍包含其中。drain/commit 是主时间内的分段，不能再次相加。',
'- 这不是 SQL/RTT 计数实验，也未添加 JavaScript/Reformulator 对照。共享主机负载和仅 C=3 的短测限制了细小差异的解释。',
'', '## 写入后的机制边界','',
'冻结实现中 Session.mark_dirty 调用 invalidate_query_cache（server/impl/session.impl.jac:552、831）；后台 invalidate 取消旧任务、清理旧覆盖和快照（runtime/ttg_access_plan.py:1813）。_snapshot 与 enqueue 在 dirty/deleted/txn_changed 非空时拒绝导出/使用新后台图快照（:1831、1996、2027）。所以这次不强行跨写合并，写后读取走现有原生路径。返回值与独立落库检查通过支持本次两个具体场景的正确性，不证明多客户端并发写、任意关系更新或完整 OpenFGA 服务语义。',
'', '## 证据与复现','',
'源码：reproduction/visitweave-rw-small-20261216/；两个 app：jaseci_external_tools/rw_workflow_suite/。',
'运行：python3 -B reproduction/visitweave-rw-small-20261216/run.py --stage pilot --attempt <新编号>，随后 --stage main --attempt <新编号>。分析脚本目前明确绑定 main-v1；复跑需改为所选新结果路径，不能覆盖本结果。',
'pilot-v1 为初始兼容检查；pilot-v2 加强完整物理/worker/源校验，两轮各 6 个 workflow 全通过，均不纳入正式统计。未改变业务、优化策略或运行时算法。首次编译缓存成本在启动阶段，不在主结果。pilot-v2 专用 PG 停止时出现较慢 shutdown checkpoint，最终停止成功；这不是业务 workflow 时间。',
'主结果 main-v1/index.json：18/18、exit 0、source_after_passed、PG status3/noPID、cleanup_errors=[]。每个单元 started.json/stopped.json/native.log/result.json 保存命令、PID、数据库名、日志、结果和峰值 RSS。未删除任何不利样本。私有连接凭据为0600，不在公开报告。',
'机器可读输出：summary.json、summary.csv、processes.csv、requests.csv（包括所有 90 次请求的分段及实际后台计数）。']
(out/'REPORT-zh.md').write_text('\n'.join(lines)+'\n')
files=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p in out.iterdir() if p.is_file()]
(out/'manifest.json').write_text(json.dumps(dict(files=files,index=dict(path=str(E/'main-v1/index.json'),sha256=hashlib.sha256((E/'main-v1/index.json').read_bytes()).hexdigest())),indent=2))
print(json.dumps(points,indent=2))
