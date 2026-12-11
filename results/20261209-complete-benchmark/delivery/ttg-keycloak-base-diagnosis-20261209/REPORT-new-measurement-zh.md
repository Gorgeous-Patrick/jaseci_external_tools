# Keycloak Base 退化：新一轮实测确认

退化已在固定提交 `55e707b25` 上重现。Keycloak larger 五操作完整 workflow 的 Off / Base / Adaptive 分别为 **3483.01 / 15974.71 / 1574.71 ms**。Base 是 Off 的 **4.59 倍**；Adaptive 比 Off 快 **54.79%**。这是新的已完成数据，不是沿用旧表。

clarity1 为数据库机器，本机运行 runtime。每模式3个独立进程，每进程1 cold、2 warmup、3 evaluation workflow。先对每进程3个evaluation求均值，再等权平均3个进程；冷启动和预热另存。没有新增等待点或修改生产模型。

## 新证据：大量小任务没有替代前台读取

下表每项均为每进程3个evaluation请求的均值，再对3进程等权平均；单位为每次该操作请求。SENT是发送的SQL语句数，不能直接称网络RTT。

| 操作 | HTTP Off / Base / Adaptive（ms） | 前台 SENT Off / Base / Adaptive | Base / Adaptive 后台任务 | Base / Adaptive 后台 SENT |
|---|---:|---:|---:|---:|
| local | 12.09 / 17.96 / 12.04 | 14 / 14 / 14 | 0 / 0 | 0 / 0 |
| near | 17.39 / 57.23 / 20.19 | 20 / 21 / 21 | 2 / 2 | 17 / 18 |
| distant | 222.02 / 1310.87 / 68.27 | 161 / 162 / 28.67 | 26.11 / 2 | 210.33 / 18 |
| absent | 1575.99 / 7317.28 / 779.44 | 1161 / 1162 / 383.22 | 129.89 / 7 | 1040.11 / 63 |
| aggregate | 1655.53 / 7271.38 / 694.78 | 1171 / 1172 / 387.67 | 130.33 / 7 | 1047.33 / 63 |

例如 absent：Base每请求约 **129.89个后台任务、1040.11条后台SQL**，前台仍发送1162条SQL，Off为1161条；Adaptive仅7个后台任务，前台降至383.22条。aggregate也出现同样模式。Base没有用大量后台工作换来前台查询数量的减少。

除local外，这些操作的snapshot导出计数都是每请求1次，**不是每个job重新导出一次**。local没有后台任务，Base仍较慢，但该小操作的差异不能仅凭本实验归因于模型CPU。完整逐阶段时钟和固定动作开销对照尚未完成。

## 源码原因与修复办法

普通递归helper在第一条原生读取紧前方尝试提交任务。Base关闭跨条件父组链扩展，只读取当前helper确定的范围；前台随即发起同一层读取，然后由业务条件决定是否访问父组。到新origin后又可提交一个小任务。绑定、证明、owner drain、任务构造、校验和发布都增加工作，而读取提前量很短。

1. **先避免无收益的小型提交**：仅当编译器证明该模式下完整有效范围只剩一个立即执行的读取、没有其它确定后续成员时，在昂贵的任务准备之前保守走原生路径。SQLBlock仍存在且正常计数。不能用大block的第一个Access提前量否决整个大block，也不能按Keycloak名字硬编码。目标是Base接近Off，尚未实测，不能承诺5%以内。
2. **能证明的条件直接下推**：本端口的属性为空可对应相同权限和过滤条件下的NOT EXISTS，结合 `aggregate` 与 `parent_key` 有机会形成确定性父组递归SQL。必须证明父键约束、原生异常、权限、顺序和缓存语义；当前普通递归helper还没有自动获得这项融合。
3. **模型与整体策略分别验证**：Adaptive提速不是模型准确性的证明；Base/Adaptive时间差也不是模型CPU耗时。三应用的预测/原生标签专项及固定动作开销对照独立安排。

上述修复尚未进入当前测量版本。本轮没有为了获得好看的数字而更改Base、增加等待或删除不利样本。更完整的源码路径、限制和旧数据见[原诊断报告](REPORT-zh.md)。

## 本阶段其它应用

| 应用 | Off（ms/workflow） | Base（ms） | Adaptive（ms） | Base / Adaptive 相对Off |
|---|---:|---:|---:|---:|
| JDrive 255 | 429.52 | 156.68 | 130.24 | -63.52% / -69.68% |
| DayTrader 100持仓/50报价 | 250.15 | 103.64 | 103.47 | -58.57% / -58.64% |
| OpenMRS larger | 4312.95 | 5767.16 | 973.14 | +33.72% / -77.44% |

OpenMRS Base也有退化，保留为独立诊断对象；不能未经对应证据就直接套用Keycloak全部解释。

## 完成情况与证据

本阶段36/36单元、540次业务HTTP通过业务oracle、完整物理状态及模式/机制检查。控制器会话76708实际exit0；源码前后相同，531个owned子进程均退出0，clarity1 owned PostgreSQL为status3/noPID，tunnel退出0，cleanup_errors为空。此前归档目录前缀错误的首次尝试单独保留，0单元接纳，未混入结果。

本报告是完整实验中的已完成主性能阶段；预测专项、固定动作开销及计数复用审核不能因此宣称完成。

- [完整性能CSV](new-measurement-v1/performance.csv)
- [Keycloak分操作CSV](new-measurement-v1/operations.csv)
- [全部进程向量与性能摘要](new-measurement-v1/summary.json)
- [机制计数与原始摘要引用](new-measurement-v1/evidence.json)
- [计划、停止索引与文件SHA](new-measurement-v1/manifest.json)
