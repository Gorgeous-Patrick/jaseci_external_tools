# VisitWeave 大号完整实验与扩展实验 · 12 月 21 日

这是新一轮运行定义，完成状态须查本轮归档。实验脚本放回原 jaseci 工作区的 reproduction/visitweave-full-20261221 使用。依赖本地历史输入清单、环境、专属归档和数据库镜像，不包含认证文件。运行时 dd5985001 加 16384 容量配置。原型见实验仓库 a1eeeb59 的 probe_abl、bg_prepared。单起点 SQL 等价替换放在 PgStore 层，以便记录实际 SQL。前后台不复用命名预备语句。JS 沿用完整实验的无命名复用驱动，和短测额外参数化 UUID 的设置有区别。原生查询缓存开，特殊按起点缓存关。优化组开等待。

主实验 21 个工作负载，共用 19 个约 6.5 GB 数据库，业务子图不放大。先只读后 RW。1025 单元含 236 先导，789 正式。主实验包括 E2E、动态访问分组、访问次数预测误差、协议交换、DB time、预取准确率与覆盖率及实际利用率。JS 对照只采用通过语义检验的实现。正式计时组每条件 3 个进程，每进程 1 冷、2 预热、8 评价。独立采集动态计数。

补充实验为 JDrive、OpenMRS、OpenFGA 的总库大小、选中组件大小和附加 RTT 0/1/3 ms。主指标 Client Protocol Time，E2E 和数据库处理时间作辅助。66 个先导和 540 个正式新测，精确复用本轮主实验 54 个相同的数据库总量中点，不从以往轮次复用任何计时结果。

使用独立新目录与临时恢复副本，在完整工作区中先用 prepare_runtime.py 核验 2306 项源码，fresh.py 分别恢复 jdrive、openfga_check，复制上一轮固定 workload 输入清单并重建 corrected.py、menu_current.py 的编译目录。batch_v3.py plan、phases_s2.py plan、supp.py plan 分别冻结调度。chain.py 接受新的标签串行执行；按单元监测，校验返回值、状态、归档与退出码。失败时保留失败目录，禁止覆盖、挑样和放宽业务校验。原始归档只在完整回读验证后释放本机的重复副本。汇总与图表需通过全量核对后方可发布。

第二次启动使用 e2e17-v4、remaining-v4 和 supplement/schedule-v2。首轮 Atlas Base 先导在边对象完整性校验处失败。带 edge_visit 或 edge_probe 的证书需要实体边，目标节点合并查询无法供给，因此这些后台读取仍用同一快照上的原生两阶段路径。此前 16 个应用均没有边遍历，保留其 256 个单元及 Atlas Off 先导。原调度、日志和代码 SHA 在实验目录 r1-recovery 中。
