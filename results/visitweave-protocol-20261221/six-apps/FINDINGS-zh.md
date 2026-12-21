# clarity3 直连 clarity1 的预备语句配对短测

2026-12-21 美东时间 02:11:24 至 02:32:42。控制器 PID 2630278，退出 0。应用与数据库已停止。主指标为每个完整工作流的 Client Protocol Time，计时区间和三进程向量见[完整结果](REPORT-zh.md)与[汇总表](summary.csv)。

- Adaptive 的协议时间均值在两种设置下均有 4/6 低于 Reformulator，5/6 低于 Sequelize。相应三进程范围均不相交。每组仅三次独立进程，RW 与母应用相关，不能推断总体胜率。
- 相对 Reformulator，Adaptive 在 JDrive、OpenMRS、OpenFGA、JDrive RW 上均值更低。DayTrader 在命名复用下分别为 10.28 和 3.10 ms，OpenFGA RW 为 107.66 和 89.76 ms。Reformulator 只在 DayTrader、OpenMRS 上实际改写业务代码。其余是工具原样输出的独立测量。
- 开启命名复用后，JDrive 的 Reformulator 从 102.72 降至 38.61 ms，Adaptive 从 14.55 变为 15.11 ms。JDrive RW 两者分别为 61.53 和 58.09 ms。复用明显缩小了这些差距。开关保持业务请求的 SQL 和交换计数一致。这里对比参数化后每次匿名解析与同连接命名复用，不能外推给所有默认驱动配置。
- [按请求复核](../trace-audit.json)对齐了 clarity2 同机和本轮的 2,376 次请求。已核字段包括目标 SQL 日志摘要、目标查询调用和返回行数、总 SQL 和交换数、后台完成数等。均一致。两个环境同时改变了主机、存储和通信路径，不能把耗时差额全归因于网络。详见[环境比较](../host-comparison.csv)。
- [交换数分解](../exchange-breakdown.csv)显示 Jac Off 和 Sequelize 每个请求的关系查询交换数相同。按分析器口径，Jac Off 有 8 个控制交换和 3 个根对象读取，Sequelize 有 2 个控制交换。RW 的起点和写入分类之间还有一项相互抵消。总差值为每个请求 9 次，OpenMRS 和 OpenFGA 分别有 3、4 个请求，差值为每个工作流 27、36 次。
- 所有 4,356 次后台任务均完成。未排除慢样本。评价期未出现超过或等于 50 ms 的单次交换。

## 环境和归档

沿用 clarity2 的 ps_matched1 原型、排程、应用与 PostgreSQL 18.6 停机副本。6 个 pm1_ 数据库随实例一起复制，继承了旧库的物理状态和版本历史。应用在 clarity3，实例在 clarity1 独立目录 /data/fast/baichuan/visitweave/active/vw-c1-ps-1221a/db。试连原端口 58397 超时，改用空闲的 55436。专用实例只允许 clarity3 来源、测试角色与 SCRAM 认证。业务直接连 PostgreSQL，SSH 只在计时区间外分段取日志。首次 JDrive 校验缺少旧相对路径映射，补齐并逐字节核对后重试通过。试跑未纳入统计。

[排程](../schedule.json)、[日志](../progress.jsonl)、[三进程比较](comparisons.csv)、[逐次请求](requests.csv)、[复核程序](../compare_hosts.py)。原始归档在 clarity1 的上述 db 同级 clarity3.tar.gz，摘要和逐文件回读凭据见 ../evidence。此归档用于复核，未打包凭据。分析复算需将归档解到原始路径 /dev/shm/vw-c3-ps-1221a 或在隔离环境中映射同一路径，另放回本地保存的 progress.jsonl。无需启动数据库。请勿覆盖已有目录。
