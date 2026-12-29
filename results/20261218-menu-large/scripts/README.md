# VisitWeave 菜单应用大库增补

本目录是 2026-12-16 固定请求大库协议的独立增补。已选形态来自 `jaseci_external_tools/conditional_candidate_ports/selection.json`。两组各五个顺序 HTTP，所有请求均在一个固定站点。Contao 使用已在小库对比过的部门权限场景，不能视作盲选线上样本。

## 存储和准备

本机 clarity3 运行原 Jac 和 Node.js。clarity1 的任务专有 PostgreSQL 18.6 使用直连 TCP 55436。只有管理操作用 SSH。两个实例在 SSD 上串行使用同一端口，冷备归档在 HDD。每个应用独立生成约 6.5 十进制 GB，须在 5–10 GB 内。认证配置、原 actor 映射和源码不随压缩镜像公开分发。保留原有数据。

- 原生 Jac SuiteImport 和 SuiteInspect 确认小 seed。保留站点 781 页、780 条树边、一个入口边和一个 actor 根，实际 1,563 个锚点。原站点外的系统记录不纳入复制。选定请求与小库比较版相同，JS 前后源由原 Reformulator 的 manifest 绑定，两应用均为无改写输出。
- 按 12 月 16 日协议映射每个完整组件的 UUID、root、边及序列化引用，不为每站创建登录凭据。独立 Python 和 SQL 映射先对比一份完整副本。最终核验实际总行数、ID、归属、端点以及选定组件完全不变。库用普通视图映射到 Sequelize，同基表同索引。使用最终 ANALYZE 统计，逐文件验证停库镜像和恢复副本。
- 每过程使用相同的初始配置、清空应用模型的新进程、专属 PG 重启，未清 OS 页缓存。先登录并校验原站全体记录和跨站边，业务 HTTP 后再校验。所有请求独立核对预期业务报表及顺序。应用响应后的 drain 独立记录。等待点对三个优化组开启，线程 worker 1。容量沿用菜单当前快照。

## 各项测量

|阶段|两个应用合计主单元|口径|
|---|---:|---|
|E2E|24|四种 Jac 模式。按完整响应体读取计时，包含前台等待，排除客户端解析、oracle 和响应后 drain。|
|动态计数|4|Off 和 Base 各一次完整 workflow，对齐业务源码位置、按序 origin UUID 列表、方向和类型。唯一成员点每次实际需求为一个有限块实例，其他位置逐条保留。Base 条件路径可直接原生执行，需求块并不等价于后台启动。动态 SQLRegion 取 E2E 真实 started 事件。|
|Access-count prediction accuracy|6|被动记录 Adaptive 的实际模型返回，沿用 normalize.py，按同请求、模型和键对齐严格早于原生入口的预测。标签为本次源激活实际触发相应 visit 站点的次数。相同有效样本对比 learned 和恒 1，晚到、冷和删失单列。|
|协议交换和 DB time|36|独立开启 PG duration，四种 Jac 加 Sequelize 原版和原工具生成版。五个请求的协议时间并集分别计算再求和，PG 后端语句处理时间累计。匹配业务 PID 和 SQL，按 ID、payload、关系与属性同取、控制拆分。|
|预取利用率|24|四组独立观测，分关系和 payload。请求内去重，再按完整 workflow 求和。P 为已取回，D 为实际需要，U 为有来源证明的实际预取服务。依次报告交集/P、交集/D、U/D 和 P−U 数量，分母为零时不定义。|

除动态计数，每种组合先独立 1 冷 + 1 评估验证，不计入正式。正式三次独立进程，轮换组序，每进程 1 冷 + 2 预热 + 8 评估 workflow。每进程求均值后进程等权，报告范围。计数、预测和利用率各自单独测量，不混入计时。共 30 验证和 94 正式进程，5,270 条业务 HTTP。

## 工作区复现

需要原实验环境、同主机访问权限和已安装的工具链。脚本快照应放在工作区的 `reproduction/visitweave-menu-large-20261218`。保留 12 月 18 日 menu-sanity 的 trial2 源码快照、menu-reformulator 的 capture 参考文件和原工具 analysis/v1，以及 12 月 16 日大库工具和依赖。脚本检查父版本和应用源码 SHA。以下为本次流程，重建时只在证据目录为空的新工作区执行，确认没有其他实例使用 55436。修正批次会引用 run1，需保留对应的批次名称。已有镜像可依据两个 `image/receipt.json` 定位，恢复前另行核对专属实例归属和完整性。

```sh
umask 077
T=reproduction/visitweave-menu-large-20261218
E=project-notes/measurements/visitweave-menu-large-20261218
python3 -B "$T/db.py" fresh
python3 -B "$T/db.py" 01 init seed snapshot pilot full image verify
python3 -B "$T/series.py" run1
python3 -B "$T/test_alias.py"
python3 -B "$T/series_alias.py" alias1
python3 -B "$T/merge.py" run1 alias1 verified
python3 -B "$T/fold.py" verified tables3
python3 -B "$T/relation.py" verified relations2
MPLCONFIGDIR="$(mktemp -d)" python3 -B "$T/chart.py" "$E/tables3"
```

修正批次只覆盖首轮无法证明批量关系来源的 16 个利用率单元。合并时校验其余 108 个不变。关系数以 relations2/normalized.csv 为准，payload 以 tables3/util.csv 的 payload 行为准。只需重绘时，将结果包里的 tables3 复制到新目录，在脚本目录执行 `python3 -B chart.py 新目录路径`，需要 matplotlib 及 Noto Sans CJK 字体。

所有运行的原始记录位于 `project-notes/measurements/visitweave-menu-large-20261218`，大文件用无损 gzip 保存。每个过程的 storage.json 绑定原路径、原文 SHA 和压缩后引用。fold.py 按 SHA 读回。数据库日志仅在校验完整本地副本且任务专用实例已停止时确认收讫。series.py 每进程记录启动命令、PID、退出状态、监控、超时及验证凭据。中断后以新批次名和前一批次名作为两个参数接续，只承接连续完整单元，保留失败目录。
