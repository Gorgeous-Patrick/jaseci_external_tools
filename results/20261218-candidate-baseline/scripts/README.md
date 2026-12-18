# 四个条件访问候选应用 · 2026-12-18

测量目录在 `project-notes/measurements/visitweave-candidate-perf-20261218`。仅包含 Jac 四种模式，应用是 `jaseci_external_tools/conditional_candidate_ports` 中的固定业务子集。主实验清单和论文数据没有加入这些候选。上游子集、数据生成、选择条件和外部有效性边界见[移植说明](../../jaseci_external_tools/conditional_candidate_ports/README.md)。

## 数据库与模式

clarity3 直接通过 TCP 55436 连接 clarity1 的专用 PostgreSQL 18.6 实例，SSH 做管理和取回日志。每个应用独立数据库和账号，moderate、seed 42，同一个应用各组使用同一份选中图。没有额外复制背景数据。每轮工作流按 case.json 的完整 operations 顺序发业务请求。每次请求计至完整 HTTP 响应到达，JSON 解析、逐项业务校验和等待排空在计时外。前后验证用独立进程，比较物理节点、字段、所有者、边及方向。保留 worker 失败和原始时序。

配置沿用大库评估的 Jac 运行时快照、容量 16384、一个后台 worker 和数据库池设置。Off 不预取。Base、Adaptive learned、Adaptive constant-one 都开等待点。每项 4 应用 × 4 模式 × 3 次独立业务进程，模式按应用编号和重复次数循环轮转。各进程冷启动一次、预热两次、正式评估八次。按完整工作流的 HTTP 总和先取进程内均值，再等权平均三个进程。每次先在 Off 下登录、检查数据库和 ANALYZE，关闭应用及本任务的 PostgreSQL 后恢复，再用新业务进程。没有清空系统页缓存。

两个阶段都装载相同的客户端观察器。主 E2E 关闭 PG duration，DBtime 另跑一次打开 duration，逐连接按语句顺序匹配 parse / bind / execute 或简单语句处理时间。服务端处理为累计墙钟时间，可能有并行；客户端以 socket.sendall 到 ReadyForQuery 取请求内区间并集，然后沿工作流求和。二者都计后台。两者与主 E2E 不可直接相加减。交换按 ReadyForQuery 边界计，单批可含多条 SQL。

## 尝试记录

- 旧先导入口为 pilot_source.py 和 pilot2_source.py，实际命令名保存在 events.jsonl。先导每应用 Adaptive 一次冷启动和一次评估。WooCommerce 第一次先导校验通过业务后，旧统计器拒绝 failed 的后台任务。其失败目录保留。随后仅对此应用再做一次先导。所有先导均排除。
- diagnostic.py 在离线统计阶段逐个校验 WooCommerce 的失败任务。必须匹配第 28 行有限 block、Unresolved、无 imported 或 completed、对应的 error_returned、错误文本和计数、无 SQL 错误及完整结束。只接受这一类有证据的诊断测量。原始失败保留，mechanism.passed 为 false。不能把该组结果当成纯成功预取。
- plan.json 记录四个可分析先导、阈值来源、配置和 2370 个源引用。请求超时取先导最慢请求的 20 倍向上取整、下限 15 秒。单进程外层时限取先导最长单元耗时的 12 倍向上取整、下限 120 秒。控制进程日志和只读资源监控为 events.jsonl 和 monitor-*.jsonl。各单元的 summary.json、requests.json、block-evidence.json、*.events.jsonl、pg.log.gz 和 analysis/ 均留在原处。原始日志及凭据只限本机用户访问。

## 复核

在 jaseci 工作区使用 Python 3.12.11。以下离线复核会沿用已校验的分析文件，新输出使用此前不存在的目录。

```bash
T=reproduction/visitweave-candidate-perf-20261218
E=project-notes/measurements/visitweave-candidate-perf-20261218
python3 -B "$T/fold.py" review-2
python3 -B "$T/attribution.py" review-2
python3 -B "$T/sites.py" review-2
python3 -B "$T/verify_review.py" review-2
MPLCONFIGDIR=/tmp/vw-candidate-plot-cache python3 -B "$T/plot.py" "$E/review-2"
```

原始执行顺序如下。只在具有相同依赖、网络和独立磁盘空间的隔离工作目录中使用，先准备空的证据目录，不能指向已有数据。首次执行初始化时需确保专用端口空闲和远端独立 owner 存储可用。远端脚本沿用 full-direct 的私有实例管理，加入独立任务命名空间、按单元的 PG 日志和只读取回。

```bash
umask 077
mkdir "$E"
python3 -B "$T/study.py" init
python3 -B "$T/study.py" remote
python3 -B "$T/study.py" setup 0 1 2 3
python3 -B "$T/study.py" pilot 0 1
python3 -B "$T/study.py" pilot 3
python3 -B "$T/perform.py" pilot2 2
python3 -B "$T/plan.py"
python3 -B "$T/perform.py" main 0 1 2 3
```

最后一条命令串行执行 96 个单元。可在另一终端用 `python3 -B "$T/watch.py" 控制器PID` 做只读监控。重放无需复刻旧统计器拒绝的首次 WooCommerce 先导。正式运行两阶段均使用 dbtime.json 中的观察器配置，开关由 remote_agent.py 控制，init 产生的 e2e.json 未用于正式运行。

本次控制器 612147 在第 77 个单元完成业务采集后被原 SQL 状态断言中止。仅针对这次已保存的现场执行过 `python3 -B "$T/resume.py" recover` 和 `python3 -B "$T/resume.py" suffix 2 3`。恢复脚本核对原始证据后接受已取消的过期快照导入，沿用 29 个 DBtime 单元，控制器 673340 跑完余下 19 个。两个命令绑定这一次的 PID 和前缀，不能对其他失败盲目执行。若另一次重放遇到同类错误，须以新的原始证据复核。两次快照取消的执行时长缺失，完整三进程 PG 汇总保留为空。

[中文结果与原因](../../project-notes/measurements/visitweave-candidate-perf-20261218/review-1/报告.md)中列出了每个应用的口径、覆盖范围和限制。`site-jobs.csv` 的 no_completion 表示存在 started 和 finished 但未见 completed、failed 或 cancelled 事件，不代表有未排空的任务。`checkpoint` 是本地执行点编号，与 SQLRegion 的 ID 不同。每张分操作表中 ALL 为整工作流汇总，不能加到各操作之和上。
