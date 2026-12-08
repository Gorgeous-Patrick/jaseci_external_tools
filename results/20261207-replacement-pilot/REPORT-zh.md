# ERPNext / OpenFGA 首轮移植与三模式实验

**结论：两个端口正确运行，但目前都没有被编译器融合，不能作为替换 Assembly BOM/JDrive 的已提速证据。** 这不是条件预测失准：没有生成可供预测扩展的业务 SQLRegion。保留两个候选，暂不自动升级为“适合且已优化”。原应用及旧结果没有删除。

## 实际结果

单位：毫秒/完整workflow；ERPNext每workflow3次HTTP，OpenFGA4次HTTP，两个workflow大小不可直接比较。

| 应用 | Off | TTG Base | TTG Adaptive | Base / Off变化 | Adaptive / Off变化 |
|---|---:|---:|---:|---:|---:|
| ERPNext 成本汇总 | 2667.499 | 2642.004 | 2650.749 | -0.96% | -0.63% |
| OpenFGA 固定模型子集 | 6316.820 | 6308.686 | 6241.981 | -0.13% | -1.18% |

[紧凑E2E图](e2e.pdf) · [PNG](e2e.png) · [主表CSV](performance.csv) · [全部进程向量](processes.csv) · [各操作与阶段](operation-performance.csv)

黑点是全部3个进程均值，柱是它们的算术均值；不画未经证明的95%CI，不把约1%的均值差解释为优化效果或性能等价证明。所有变快和变慢的单操作/重复都保留。

## 验证与机制

- 18/18单元、108完整workflow、378业务HTTP全部业务oracle和前后全物理状态检查通过。
- 实际控制器session83398退出0；267条owned子进程记录全部退出，PG status3/noPID，隧道退出0；cleanup_errors为空，guard_error为空，source-after通过。没有遗留实验进程。
- 两个业务walker实际catalog均为**0个静态SQLBlock模板、0个SQLRegion、0个recursive certificate**。setup SuiteImport模板不算业务。静态模板数不是用户要求的动态SQLBlock计数；本轮没有装动态计数observer，不能报告动态Access为0。
- 378个请求均观察到0后台Future；三模式的evaluation每操作前台SENT/Ready与各SQL用途计数逐项一致，完整证明见[wire-equality.json](wire-equality.json)。不是单凭job缺失推断无融合。
- ERPNext每个请求原生路径SQL：root635、subassembly317、bom:6子装配155；对应全部前台SENT为1028/519/260。
- OpenFGA direct/deep/deny/expired分别有1/896/898/898条路径SQL；全部前台SENT为14/1421/1423/1424。
- 上述是**物理SQL计数**，含用途区分；不等同逻辑Access、RTT或动态SQLBlock。各模式路径SQL和payload均未减少。
- Base/Adaptive在每个业务HTTP有一次native decline，ERPNext每进程18次、OpenFGA24次；Off没有TTG scope。没有让Adaptive的模型真的评估或合并这些递归调用，故本轮不能衡量其预测准确率。

## 为什么没融合，应该修什么

生产源码`jac-ttg/jac/jaclang/runtime/ttg_recursive_calls.py`当前声明为“两种封闭递归helper grammar”。具体检查先要求恰好一个参数（约第51行）和恰好六个顶层语句（约第64行），再核验visited-membership或attribute-set两种完整body形状。它不是通用跨函数副作用/数据依赖分析。

- ERPNext的helper返回浮点成本，包含memo读取/写回、quantity回退和递归返回值加权。其body不匹配六语句结构；即使放宽长度，现有两种grammar也没有表达数值返回及dict memo的规则。
- OpenFGA helper传入current、branch-local path和depth三个参数，首先就不满足单参数规则；还包含字典tuple缓存、路径集合复制和bool短路返回。

**不能只删除上述断言。** 应增加可组合的函数摘要：区分只读数据库依赖、局部私有容器状态、返回值依赖和会影响后续读取的控制条件，再对实际查询子图发证书。ERPNext可先支持私有数值memo和标量递归聚合；OpenFGA随后支持多参数只读上下文与分支局部visited状态，将无法确定的继续访问保留原生判定/预测扩展。不能为这两app再硬编码两份固定body模板。本轮未修改runtime/compiler来制造支持。

因此目前不建议把它们替换进“已获融合提速”的主图；可列为新覆盖缺口/未来能力候选。这也不是“访问太少”：上面的实际路径SQL显示读取量充足，但没有任何后台计划被执行。

## 移植范围与来源

ERPNext固定version-15 commit `377d04a36ce3e5f779d32641b709ebefe7a4ddc0`，`get_op_cost_from_sub_assemblies/_get_unit_operating_cost`，有Stock Entry实际调用。只读数值合法DAG子函数；保留quantity零值回退、draft过滤、stock_qty权重和request-local memo。255 BOM、634 BOMItem，共889业务节点。独立oracle用逆拓扑求值。操作ID `leaf`沿用生成脚本命名，在larger数据上实际指bom:6子装配，**不是叶节点**；报告按其真实含义解释。初始操作值、子图与所有字段保留在fixture和operations中。

OpenFGA固定commit `d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1`，Check递归/union/condition/cycle语义。固定folder/document viewer与group member模型；255层级object加2个组，固定请求direct/deep/deny/expired。最小不动点oracle与原生递归不同，含共享/环/时间边界测试。

**OpenFGA是串行固定模型语义子集，不是完整上游Go服务性能移植。** 未复制上游并发cancel/error reducer、planner/fast paths及跨请求结果缓存。有效固定schema内保留权限布尔结果、原生短路、branch-local环检测和请求tuple正负缓存；不覆盖一般CEL、intersection/exclusion/wildcard/异常上下文。不能从本结果推出对完整OpenFGA有收益。ERPNext也不是完整Frappe/Redis部署对照。

两者以Jac实体/关系表示持久化行：BOMItem→BOM、UsersetTuple→PermissionObject有明确图Access。此表示可能不同于上游ORM或tuple存储直接持有外键字符串的物理SQL成本；仅对同一端口的Off/Base/Adaptive做ablation，不把移植后的SQL次数标为上游服务的SQL次数。上游来源、许可证和完整副本见app目录provenance.json/README/ LICENSE.upstream。

## 方法、保留与重生成

runtime在本机、SQL数据库在clarity1。每app新DB/actor/fixture；同场景9单元复用已验证只读fixture，每单元新runtime/model进程。Off预验证+ANALYZE后停止进程并重启ownedPG，随后业务启动；重启不清空OS页缓存。模式顺序按repeat轮换；fixture seed42固定，larger是构造压力规模而非官方规模。

每进程1cold+2warmup+3evaluation完整workflow。先求同workflow各HTTP之和，再平均3个evaluation，再平均3个进程；cold/warmup单列。HTTP包含共同wire/job observer开销，postresponse drain、setup/postverify、归档在HTTP外；没有前台等待点。

源版本：生产runtime git `f95b546260329237f1a8ddd94a3f5b0b15931d1c`，本轮生产工作树无修改，完整实际文件hash见source-freeze/sources。脚本位于`reproduction/ttg-replacement-pilot-20261207`，分析位于`reproduction/ttg-replacement-analysis-20261207/analyze.py`。

所有18个成功cell均先远端归档、SHA和全成员readback通过，再释放重复本地大文件/本地tar；摘要/机制/恢复映射及失败证据保留。远端原始归档引用在summary.json/archives；两个新DB保留、没有DROP。纯测试7/7、两app实际Jac编译通过；早期检查脚本参数错误和未执行v1计划保留，不池化为有效结果。

重生成：`python3 -B reproduction/ttg-replacement-analysis-20261207/analyze.py <原始index-final.json> <新的输出目录>`，脚本校验所有summary/catalog SHA及最终停止状态。性能主表可从已交付summary.json中的全部process向量独立复核。原始/恢复/fixture路径与哈希在plan/index/manifest中。源码及两个fixture的公开快照随本交付保存；凭据/private context不打包。
