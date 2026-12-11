# 固定skip模型开销：预声明（尚未运行）

三应用OpenMRS/Keycloak attributes/OpenFGA larger × Off/Stub/Shadow ×3新进程 =27 cells。每进程1cold、2warm、3eval完整workflow，共162WF/648HTTP；模式顺序循环轮换，clarity1 DB、本机runtime、同case固定fixture和输入。保留所有慢结果。

当前生产版本55e707b25。使用benchmark-only AST适配：保留原enqueue在pool之前的全部语句与原有3个estimate分支；移至pool/snapshot前执行，然后固定返回skip。生产源码本身不编辑。不创建假snapshot、Future、worker结果或缓存命中。记录原enqueue、prefix、estimate AST SHA，grammar变化立即失败。

Stub/Shadow实际动作及暴露给运行时的模型结果相同（neutral cold）。Shadow额外运行真实VisitCountModel.estimate/observe并丢弃返回；Stub不维护模型历史。原生NativeCallTrace/VisitRegionTrace照常记录并调用反馈，严格业务/状态oracle不变。Off是真实禁用TTG的模式。

每个已完成业务请求必须0后台Future、0后台SQL、0snapshot/submit尝试；非Off必须确实到达estimate、observe与完整prefix；Shadow实际调用数必须一致并有非空真实历史。完整预测observer关闭，模型控制计数只在response后和进程退出读取，没有hot CPU timers。

额外保存按实际时间排序的前台SQL文本/参数名指纹以及SENT/Ready；它不等于捕获全部绑定参数值。相同case/输入/完整native oracle分别保证语义，三arm每repeat/phase/operation/ordinal逐一对照。没有匹配的比较不得作为模型增量证据，原始HTTP仍保留。

主值每进程3个eval workflow均值，再平均3进程；保留全部进程/配对差值。Shadow-Stub仅表示本固定skip与短history条件下的模型计算和状态维护HTTP增量，不是纯CPU，也不是完整Adaptive执行成本。Stub-Off包含其余TTG hook、binding、proof等框架工作，不等于模型开销。不能外推到warm-admit或worker竞争。

source-only准备。资源预算/测试/具体计划必须在当前预测专项停止后独立绑定；不与任何native测量同时运行。
