# OpenFGA：请求内关系查询缓存对齐与实测 sanity check

## 结论

**完成，关系 SQL 协议交换数的 sanity check 通过。** Sequelize 原版、原工具生成的 Reformulator 版本、Jac Off，在 3 个新进程重复 × 8 evaluation workflows × 4 操作的 **96 个配对操作点上全部一致**。不是只让均值或总数碰巧相等。

| 每个 workflow 的操作 | Sequelize | Reformulator | Jac Off |
|---|---:|---:|---:|
| direct | 1 | 1 | 1 |
| deep | 896 | 896 | 896 |
| deny | 898 | 898 | 898 |
| expired | 898 | 898 | 898 |
| 合计 | **2693** | **2693** | **2693** |

旧版本 Sequelize 每 workflow 有 3453 次关系查询，新增缓存消除了其中 760 次重复 tuple→target 查询。旧数据没有覆盖或纳入新统计；这里只对照确定的查询计数，不用跨批延迟差估计缓存因果收益。

## 代码改动与语义

新源码：`reproduction/visitweave-openfga-cache-matched-20261212/ports/openfga_check/business.js`。补丁见 [application-cache.diff](../../../reproduction/visitweave-openfga-cache-matched-20261212/application-cache.diff)。

- 保留原有 grantCache、tupleCache；新增函数调用内创建的 `targetCache`，以 tuple UUID 为键。
- 同一次业务请求内 actor、事务、关系类型、目标类型、过滤和排序固定，因此这张专用 Map 只需以 origin tuple UUID 区分。同名缓存不能推广到参数可变的其他查询。
- 每次 HTTP 请求调用 workflow 时都创建新的 Map；不会跨用户、请求或事务复用。
- 缓存完整有序查询结果，不缓存授权结论、visited path 或 depth。不改变 `targets.length !== 1` 异常、时间有效性检查、前插 DFS 顺序、路径环检测或输出。
- JS 所用 views、models、fixture、schema/索引没有变化；VisitWeave 编译器、运行时和 mode 配置也未改变。
- 本轮对齐的是已验证 workload 的请求内关系查询复用，**不是声称实现了 Jac 的整套对象缓存、拓扑索引、失效或驱逐机制**。其他数据形态需要重新检查。

原版 Reformulator 实际重新执行了 CodeQL database-create、query-run、transform，全部 exit 0；此次 `generated.diff` 为空。生成 business.js 与新原版字节相同，未人工改写生成程序。不能将缓存带来的减少算作 Reformulator 的融合收益。

原版与生成版各通过 13 项无数据库语义检查（3 个规模 × 4 操作及 depth-zero），并检查三类关系查询每个 origin 只调用一次。随后所有实测单元均通过业务 oracle 与前后数据库完整状态验证。[改动审计](change-audit.json) · [原版校验](original-semantics.json) · [生成版校验](generated-semantics.json) · [原工具日志与 diff](tool-v1/manifest.json)。

## 实测交换数

单位为每个完整 workflow（4 个 HTTP）的 PostgreSQL **ReadyForQuery 协议完成周期**；不是 TCP 抓包测得的物理 RTT，也不是 SQL 语句数。批处理中多个 SQL 共用一个完成周期时只计一次。包含归属于请求的前台及响应后 drain 完成前的后台交换。

| 系统 | ID/关系 | 关系+属性 | 独立 payload | 独立控制 | 总交换 |
|---|---:|---:|---:|---:|---:|
| Sequelize（请求内缓存对齐） | 0 | 2693 | 4 | 8 | 2705 |
| Reformulator（实际生成、未改写） | 0 | 2693 | 4 | 8 | 2705 |
| Jac Off | 2693 | 0 | 1557 | 32 | 4282 |
| VisitWeave Adaptive（wait on） | 504.792 | 3.833 | 100.583 | 36.833 | 646.042 |

Sanity 比较 `ID/关系 + 关系/属性联合读取`。Sequelize 在关系查询中已经返回属性，Jac Off 则另外物化对象，因此 **总交换数不要求相等**。没有向 JS 添加人为的认证/事务/空 SQL 来补齐总数。Base 本轮未测，不填零、不混入其他批次。

原始 SQL 自动分类未知数为 0；实际协议记录与逐请求 metrics 的 Ready 和 SQL sent 独立交叉核对通过。Adaptive 组 evaluation 保留 **20 条 error、40 条 skipped SQL**，其他组均为 0；这些交换没有剔除，也没有标为成功 SQL。业务请求和数据库状态校验均通过。本次缓存对齐报告不额外推断这些后台 SQL 状态的原因。[全部状态计数](sql-status-totals.json)。

## 同批 HTTP 端到端结果

先将每个 workflow 的 4 次 HTTP 完整响应体时间相加，再取每进程 8 次 evaluation 均值，最后对三个进程均值等权平均。范围是三进程均值的 min/max，不是置信区间。cold/warmup 不混入主结果，原记录保留。

| 系统 | 平均 ms/workflow | 三进程均值范围 ms | 各自原版/本组 |
|---|---:|---:|---:|
| Sequelize（请求内缓存对齐） | 2085.644 | 2067.598–2111.206 | 1.000× |
| Reformulator（实际生成、未改写） | 2081.332 | 2057.156–2106.807 | 1.002× |
| Jac Off | 6099.531 | 6017.151–6160.123 | 1.000× |
| VisitWeave Adaptive（wait on） | 1987.855 | 1983.121–1992.698 | 3.068× |

Reformulator 与 Sequelize 的代码完全相同，1.002× 差异只能视作本次运行波动，不能宣称工具优化。Adaptive 相对同批 Jac Off 为 3.068×；跨语言绝对差异仍包含运行时、对象物化和控制协议，不能全部归因于融合分析。

HTTP 计时在完整响应体到达时结束；后续控制接口与 oracle 不计入 HTTP。`sanity-v1/summary.json` 保留逐进程 `drain_control_ms`：JS 约 1024–1028 ms/workflow，但这是读取累计 `/metrics` 的控制时间，**不是 JS 后台 worker 时间**；JS 无后台任务且 response 前已 await 全部 SQL。Jac 的相应控制耗时约 42 ms（Off）与 28 ms（Adaptive）。这些控制成本没有被隐藏或当作业务 HTTP。实际 worker/SQL 原始证据完整归档，本次不将控制接口耗时等同于 worker CPU 时间。

## 环境、完整性和停止状态

- DB：clarity1，本任务新建专用 PostgreSQL 18.6；应用：本机。没有重启共享或旧实验集群。
- larger、fixture seed 42；与上一批相同的 4 个请求输入、anchors 数据模型、普通非物化 views 与索引。预取连接/worker 预算、对象缓存及等待开关沿用冻结协议。
- 模式：Sequelize、Reformulator、Jac Off、Adaptive wait。每个单元新应用进程/模型/连接池；同一任务 fixture DB，pre-verify/ANALYZE 后停止 setup 应用、重启专用 PG，再启动业务进程；不声称清空 OS cache。
- 正式 12 个进程，1 cold + 2 warmup + 8 evaluation；按 repeat 轮换组顺序。pilot 为每组 1 个进程、1 cold + 1 warmup + 2 evaluation；正式单元 timeout 由实际 pilot 最慢单元推导。
- 实际完成 4 pilot + 12 main，592 次业务 HTTP；其中正式 evaluation 384 次。0 失败单元、0 重试、0 选择性排除。
- 49 个本任务子进程 exit 0，专用 PG 状态 3/no PID，SSH tunnel 已退出；4878 个冻结源码文件不变。
- 16 个完整无损归档、总 77,322,080 bytes；逐成员 SHA、远端完整回读及独立整包读回 SHA 通过。原始 SQL、输出、时钟和状态记录均可恢复。只按原协议释放新成功单元的冗余公开本地副本；旧实验、失败数据及私有凭据未动。
- VisitWeave HEAD：`55e707b25de468329ed1a96618bed33056432915`，须结合冻结 runtime 差异与文件 SHA；Reformulator artifact：`edf4bb3d88e6cac2acb133266667a5d5c067bd68`，沿用已记录的 TypeScript 构建兼容配置，未改分析或重写规则。

[结束核验](verification-v1.json) · [冻结计划](run-v1/plan.json) · [源码绑定](run-v1/source-manifest.json) · [数据库 schema/索引](run-v1/native/openfga_check/database-schema.json) · [完整单元/归档索引](completed-cell-index.json)。

## 结果与复现入口

- [逐操作一致性表](sanity-v1/relation-parity.csv)：全部 96 个配对点。
- [交换分解 CSV](classified-v1/stacks.csv)、[逐请求 CSV](classified-v1/requests.csv)、[逐 workflow CSV](classified-v1/workflows.csv)。
- [E2E 三进程向量与 sanity 结论](sanity-v1/summary.json)。
- [SQL 分类审计](classified-v1/classification-audit.json)、[已校验 SQL 形状与计数](exchanges-v1/exchanges.jsonl)。
- 原始远端包的 owner、路径、整包和成员 SHA 位于 `completed-cell-index.json`，不用原本已释放的 summary 本地路径猜测数据丢失。

从仓库根目录执行；**以下是本轮实际命令，原输出存在时不要覆盖**。重新测量需使用新 namespace、重新绑定计划和资源。

```bash
python3 -B reproduction/visitweave-reformulator-20261211/toolchain/analyze_transform.py \
  --source reproduction/visitweave-openfga-cache-matched-20261212/ports/openfga_check \
  --output project-notes/measurements/visitweave-openfga-cache-matched-20261212/tool-v1
python3 -B reproduction/visitweave-openfga-cache-matched-20261212/prepare_plan.py
# 精确启动 argv 亦保留在 run-v1/launch.json
python3 -B reproduction/visitweave-openfga-cache-matched-20261212/run_suite.py \
  --output project-notes/measurements/visitweave-openfga-cache-matched-20261212/run-v1/native \
  --plan project-notes/measurements/visitweave-reformulator-suite-20261211/run-v1/source/plan.json \
  --app openfga_check
```

纯分析不启动数据库：`postprocess/verify_completed.py` 核验结束证据；`postprocess/extract.py --output <NEW>` 只读远端包；`postprocess/plot_database_exchanges.py --input <exchanges.jsonl> --registry postprocess/view-semantics.json --output <NEW>` 分类并按原样式绘图；`postprocess/check_cache_sanity.py --classified <classified-dir> --output <NEW>` 检查一致性与 HTTP 均值。可直接使用已交付 exchanges.jsonl 离线分析，不必重新读取数据库或远端包。

本轮结果独立保存；未覆盖 paper repo 的旧数据或修改已有图的样式。后续 OpenFGA 缓存对齐比较应使用本轮 `selections/openfga_check.json`，不要误用旧版无 targetCache 的程序。
