# 固定动作开销：源设计，尚未运行

当前 SQLRegion 模型与 Dec3 Beta admission API 不同，不能直接复用旧seams并宣称测到了新模型。

拟使用 Off / Stub / Shadow 三个对照，均固定不提交后台预取；Stub与Shadow执行相同原生TTG检查和反馈入口，只有实际 VisitCountModel estimate/observe 的计算与历史维护不同。Shadow真实计算后丢弃返回，双方暴露相同neutral返回与相同skip动作。完整准确率observer关闭。

必须明确：现有estimate在snapshot/pool之后，简单拦截submit会引入额外前台snapshot SQL，破坏固定动作对照。不能伪造snapshot成功或Future来蒙混匹配。可行的benchmark-only办法是从冻结生产enqueue AST抽取完全相同的前半段与三个estimate分支，在pool/snapshot前结束；这是**外部固定skip执行位置适配**，必须绑定实际AST/源SHA，并声明不等同完整原生调度开销。NativeCallTrace/VisitRegionTrace反馈继续用原始finish；三种模式必须通过逐操作前台SQL指纹、SENT/Ready、零后台SQL/Future与业务/状态一致性检查，缺失或不同不得解释为模型增量。

Shadow-Stub只能解释本固定skip历史下模型计算和状态维护的HTTP增量；Stub-Off包含编译器/运行时hook、binding和证明等共同框架成本。不可称纯CPU，不可外推成warm-admit、worker或锁竞争的成本。

本设计还没有被实现/测试/冻结，不是已开始实验，也不是Keycloak修复结果。主E2E测量不受影响。
