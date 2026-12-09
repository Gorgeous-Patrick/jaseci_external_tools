# 跨 ability 查询结果依赖与异构 SQLRegion

用户授权：先提交并 push 修改前基线，再修改编译器，以 ERPNext/OpenFGA 完成动态 SQLBlock/SQLRegion、真实 ID+payload、业务状态和性能 sanity；Deep10 larger 保持已有性能。DB clarity1，runtime 本地。Off/Base/Adaptive，固定 fixture；不修改 paper repo。

基线：external tools `8c5efdfc` 已推送 `Gorgeous-Patrick/jaseci_external_tools:feat/ttg-sqlregion-visit-expectation`，runtime原始HEAD `f95b546260329237f1a8ddd94a3f5b0b15931d1c`。自动审批首次拒绝远程资料传输后，用户明确确认确切仓库/分支/内容，重新推送成功。

当前实现：独立 visit_dependencies 分析，旧 effect_graph/access_dependencies 先尝试且保持路径；query aliases/标量字段sort/受限当前origin查询memo，跨不同handler/types生成读worklist。ERPNext争取一个确定性闭包block；OpenFGA保留多block和条件region，前台顺序/短路/异常不变。禁止未知调用、graph mutation、查询列表成员修改等；runtime确切类型/ACL/私有ownership验证，row完整性/可达性验证，再原子发布。缺失分支不当空。

验证已完成：初始新测试21项通过；原85项effect/graph/worker/region/recursive测试GIL-off通过。首次普通Python跑旧worker测试因需要GIL-off而失败，原日志保留；按要求FT重跑通过。

第一次6单元正确性计划 `7de4785e`：首Off业务和状态通过，但归档器拒绝新命名空间前缀，0接纳；source_after PASS、PG3/noPID、tunnel0、cleanup=[]。目录 `/run/user/1007/ttg-cost-model-accuracy-20261203-visit-region-correct-ttg-visit-region-correct-dec8-plan-v1`，失败资料不删。修正为归档器既有允许前缀+全新plan名，不改旧证据。

后续：补私有memo escape负例；OpenFGA改为tmp直接接query后写cache，命中分支仍复用缓存；全新正确性plan成功后才能性能。所有数量和提升以实测为准，静态模板不能冒充动态块/region。

## Dec8 后续实际验证

最新正确性计划 `/run/user/1007/ttg-visit-region-correct-dec8-plan-v5/plan.json`（cf3821fd）全部6单元通过；每单元1 cold+1 warm，42业务HTTP，完整业务/物理状态oracle、源码闭合、PG3/noPID、全部子进程exit0、tunnel0、cleanup空。OpenFGA Adaptive 8个请求对应8个实际region任务；所有native visit trace非censored且训练成功，warm请求实际使用了已有样本的估计。ERPNext Base/Adaptive各6请求对应6个完整任务。此处是正确性/机制证据，不是性能均值。

新定向测试27通过，原effect/graph/worker/recursive/region回归85通过。后续修正汇聚节点期望：同一轮来自不同前驱的贡献先SUM再阈值截断，不再MAX或逐边先剪枝。原native插入次数与visit site执行次数分别记录；SQL每个候选使用site执行次数期望，因此空叶不会稀释本应确定执行的访问。跨轮已fetch节点仍去重，是有界读取预测，不声称精确求解任意循环Markov过程。

性能计划18单元（两app×三模式×三进程）固定1cold+2warm+3eval。首attempt仅SQL preflight测试自身向open模板传入了gated额外参数，业务0，失败资料/源码/PG停止证据全部保留。新plan-v2 `639cc353`修正仅helper参数投影；实际16项PG SQL检查通过后开始业务。源码在capture期间冻结。计数将在独立进程测，绝不把静态模板数、任务数和动态SQLBlock数混称。

实现边界：SQL可表达的grant短路条件使用NOT EXISTS，tuple标量条件下推。私有path/visited/depth等仍由原生控制，跨visit预测扩展；尚未声称任意opaque同ability A→B都有独立预测器。OpenFGA保留3种有限block模板和1种异构region模板，Base不启动这些条件region的细粒度旧fallback任务。ERPNext为一个确定性闭包模板。所有旧失败试验不纳入新性能结果。

## 最终交付

报告与全部进程向量：`project-notes/measurements/ttg-visit-region-20261208/delivery-v1/REPORT-zh.md`；同目录 `performance.csv`、`dynamic-counts.csv`、JSON 证明和 `evidence/` 的原始计划/最终 index/测试日志。小交付约3.5MB，完整原始数据仍按既有 archive/ref 保存，没有复制到 paper repo。

应用性能18/18通过，session54046 exit0。ERPNext larger Off/Base/Adaptive 为2822.58/704.71/710.71 ms/workflow，Base -75.03%、Adaptive -74.82%；OpenFGA larger为6280.06/6611.76/1967.36，Base +5.28%、Adaptive -68.67%。三个新进程的完整向量、每操作时长、cold/warmup另存。162实际完成任务均为一个ID数据batch+一个payload数据batch；不把连接/认证/前台snapshot导出算作不存在。

动态计数6/6通过，session6059 exit0。ERPNext完整3操作workflow的1107次原生Access归入3动态SQLBlock（每请求1）；OpenFGA完整4操作workflow为3453原生Access、3453单读动态SQLBlock，Adaptive实际提交4个SQLRegion（每请求1），Base没有后台任务。所有模式原生Access顺序指纹一致。OpenFGA的3个block模板不是3个动态block，更不能称为1个block。

应用测量后保守修复分支/循环覆盖别名的flow merge：分歧别名失效，不能沿用旧query来源。两项真实负例确认旧证明会接受、新证明拒绝；真实ERPNext/OpenFGA完整checkpoint前后逐值相等。最终新测试29通过、原85回归通过、计数测试7通过。应用性能来自旧guard源码、相同编译计划；Deep使用最终源码，报告明确区分。

Deep10 larger计划6f5bb77e共90单元、1620业务HTTP，session75138实际exit0；全部source-after/业务/状态/PG3-noPID/1328子进程exit0/tunnel0/cleanup空通过。Base比Off低61.07%–79.71%，Adaptive低62.15%–79.86%，10应用均保留明显优势。1080启用模式请求逐一验证：每请求1实际绑定SQLBlock、1提交任务、0额外SQLRegion；静态catalog也均为1block。n=3只给描述性结果，不声称统计等价或与不同日期旧测量精确不变。

OpenFGA Base +5.28%不归因于后台竞争：实际0任务/0snapshot导出，每进程仍有59688次conditional_base_native回调。后续优化位置是全条件且Base无任务walker的早期绕过；本轮没有用未测实现覆盖此退化。新功能并未实现所有opaque同ability条件边的独立预测器。
