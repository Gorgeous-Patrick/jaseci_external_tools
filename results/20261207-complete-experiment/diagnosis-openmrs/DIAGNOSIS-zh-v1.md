# 条件预取性能诊断（2026-12-07）

## 结论范围

这里的性能对比是固定 fixture 上每种模式 3 个新启动的 runtime/model 进程；主统计按每进程 3 个 evaluation workflow 求均值，再对 3 个进程取算术均值。下表只说明本批固定 workload 的结果，不是总体性能保证。操作级任务与协议计数来自各 workload 的 r0 性能单元，每个操作合计 3 个 evaluation 请求；不能把它们当作 3 次重复的均值，也不能把 `SENT/Ready` 当成耗时。

| Workload | Off ms | Base ms | Adaptive ms | Base/Off | Adaptive/Off |
|---|---:|---:|---:|---:|---:|
| OpenMRS concept set（larger） | 4381.080 | 5412.814 | 989.613 | 1.235 | 0.226 |
| Keycloak attribute inheritance（moderate） | 690.527 | 3942.399 | 457.740 | 5.709 | 0.663 |

数值为三个 process-level 点的平均；三点向量见已冻结的 `performance-analysis-v1`。前一份摘要中的 OpenMRS moderate 结果另列，不混入本次性能阶段的逐操作计数。

## OpenMRS：Base 的每次递归调用产生很多小任务

以下为选定的 r0 性能单元，格式为“HTTP 毫秒 / 前台路径与 payload 查询 SENT”；Base 和 Adaptive 后列出“后台 job/完成；后台 SENT/Ready；发布路径/payload”。

| 操作 | Off | Base | Adaptive |
|---|---:|---:|---:|
| `expand_root` | 2930.666 / 3069,3072 | 3680.039 / 2571,2577；475/472，4272/950，1917/2884 | 668.350 / 330,342；3/3，27/6，3069/4596 |
| `expand_shared` | 1430.062 / 1521,1533 | 1993.808 / 1325,1337；253/250，2277/506，946/1392 | 319.123 / 126,138；3/3，27/6，1521/2280 |
| `expand_leaf` | 10.337 / 3,12 | 25.865 / 3,12；3/0，0/0，0/0 | 10.741 / 3,12；3/0，0/0，0/0 |

三个 `expand_root` 与三个 `expand_shared` 请求中，Base 共提交 728 个 job、完成 722 个，发送 6,549 条后台协议语句、产生 1,456 个 Ready 周期。Adaptive 对应共 6 个 job，前台路径/payload 查询数大幅下降并发布了更大的完整路径前沿。源码显示 Base 每个已到达 helper origin 会独立入队，递归 SQL 不跨越带 `is_set` 的后继边；Adaptive 才能扩展有界前沿。因此，可操作的优化方向是把同一请求内已满足原有资格条件的 origin 合并成有界批次，同时保留逐 origin 完整性和原生 visited 语义。不能为降低 Base 耗时而开放条件后继边。计数说明任务颗粒度差异；没有按 job 的 SQL、解码或发布耗时，不能将耗时变化分摊给其中任一阶段。

## Keycloak 属性继承：Base 的慢点集中在远端/缺失/聚合操作

同一 r0 口径：

| 操作 | Off ms / FG path,payload | Base ms / FG path,payload；jobs/completed；BG SENT/Ready | Adaptive ms / FG path,payload；jobs/completed；BG SENT/Ready |
|---|---:|---:|---:|
| local | 11.247 / 3,15 | 25.694 / 3,15；0/0；0/0 | 11.489 / 3,15；0/0；0/0 |
| near | 30.284 / 15,21 | 60.909 / 15,21；6/3；51/12 | 19.838 / 15,21；6/3；54/12 |
| distant | 73.152 / 105,66 | 434.605 / 105,66；30/27；246/60 | 45.600 / 26,24；6/6；54/12 |
| absent | 265.623 / 393,198 | 1699.033 / 393,198；101/99；811/202 | 214.232 / 78,49；15/15；135/30 |
| aggregate | 308.572 / 393,216 | 1687.923 / 393,216；101/100；820/202 | 141.314 / 70,59；15/15；135/30 |

Base 的 `distant`、`absent` 和 `aggregate` 操作耗时增加最大；这些行前台查询数与 Off 基本相同，却分别增加 30、101、101 个后台 job。Adaptive 显著减少前台查询数。当前机制支持“Base 每个 helper 调用单独做 worker/query/payload 工作”的解释，但不提供独立的 SQL 运行时间。保持 Base 不跨越可选 ParentGroup 转换；可评估在原有 actor、epoch 与完整性约束内批量处理多个已到达属性 origin，或减少缺少及时服务价值的 Base job。

## 证据边界

- 六个精确 r0 summary 文件合并为 `host-six-summaries-v1.json`（SHA-256 `2b989d7845b26a29fc6fbbbddf632ad83cd6dd7f4604641221cb5b268af1df8f6`，809,022 bytes）；本次没有读取 raw SQL/event stream。
- 逐操作完整计数在 `performance-operation-counters-v1.csv` 与 `.json`。这些计数包括 cold、warmup、evaluation 分期；上表仅列 evaluation。
- 没有 exact native cache-hit IDs、返回 row/byte 数、SQL elapsed time 或非重叠 worker 阶段耗时。因此 `published paths/payloads` 不等同于 cache hit，后台协议语句也不能直接换算为耗时。
- 用户指定 OpenMRS concept set 与 Keycloak attribute inheritance 作为继续完善的两个目标；这不是一般生产适用性结论。其余候选仍为 `UNKNOWN`。

## 36-cell 计划的窄源审查

审阅了 `/run/user/1007/ttg-complete-missing36-plan-20261207-source-v3/plan.json` 及当前 `plan_root.py`、`run.py`、`catalog.py`、`mechanism.py`、`suite_adapters.py`、`archive_current.py` 与 `release_cell.py`。36 个新单元对应四个更大 conditional case、Off/Base/Adaptive、每 case/mode 三个 process；旧 117 单元不重跑。计划仍为 `ready=false`，尚未启动应用、数据库或捕获。

资源配额相加正确：128+256+512+512+32+608 MiB = 2 GiB；已记录容量也满足该计划的 disk、staging tmpfs、MemAvailable、远端 PG/archive/free-space 条件。先前 `/dev/shm` 方案失败被保留；当前计划将 staging、运行时容量检查及 archive 路径统一到当前用户的 `/run/user/1007`，没有降低容量门槛。

一个小的 provenance 建议留给最终 plan binder：`plan.json` 绑定 `runtime-source.json` 的 SHA，但该 manifest 文件本身不在 `sources.json` 中，runner 目前逐文件验证 runtime snapshot 副本而未验证 manifest 文件引用。实际 runtime 文件副本仍逐个哈希绑定；这是 manifest lineage 的检查缺口，不是运行时代码未绑定或性能结果问题。最终绑定中可将 manifest 纳入 source list 或显式验证其 ref。

本次审查未运行测试、编译器、服务或数据库，也未改动 runtime、benchmark 或应用源文件；审查结束后保持 QUIET。
