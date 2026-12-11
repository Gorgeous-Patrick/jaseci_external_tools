# 三应用 SQLRegion 模型专项：预声明 v1

范围：OpenMRS larger、原始 Keycloak attribute inheritance larger、OpenFGA larger；clarity1 数据库、本机 runtime，固定生产提交 55e707b25。不修改业务条件、模型阈值、窗口或运行时，不混入主 E2E 数据。

每应用3个新进程，仅 Adaptive：1 cold + 16 warmup + 8 evaluation 完整 workflow。选择16个 warmup 是为了覆盖当前 min_samples=16 下每 workflow 仅一个原生机会的上下文；不是根据准确率或速度选择训练终点。无激活/标签的上下文仍保留未知，不延长训练。共9进程、225 workflow、900业务HTTP（3/5/4 operations）。顺序、输入、seed42固定。主 E2E 当前测量结束并确认停止后才运行。

被动拦截实际 VisitCountModel.estimate 的原始返回；不额外调用模型。保存 model/key/request/sequence/样本数/实际mean/反馈revision。NativeCallTrace 与 VisitRegionTrace 的真实 enter/entry 记录逐行身份、origin及顺序；finish 前复制原生标签，finish 后只接受完整且未被censor的结果。原始业务控制流不替换，执行SQL的预测参数仍由既有 job observer 保存。

主配对严格要求 forecast sequence < native entry sequence < complete finish。首个原生 activation 如果先于预测，保留但不评分；不能拿已发生的 root read 证明预测正确。每个后续原生 activation 使用同一 request/model/key 下的第一个此前实际预测，后续预测另存不混成独立样本。每个原生观测的最终身份是 process/request/trace/row/key，不按文件顺序猜跨请求身份。不完整trace、冷启动、反馈revision不明确、缺少预测一律null并给原因。

OpenMRS activation 是0/1原生guard后读取；Keycloak continuation 是每原生调用产生的递归调用次数；OpenFGA execution key 是每源activation发生的原生visit-site执行次数。主图均以次数MAE/MSE/bias和预测/观测均值报告。只有实际二元目标另列同cohort Brier参考，不把多后继插入数硬叫概率。原生插入数单列，不能替代当前SQL使用的execution系数。

这能检验生产模型的逐site系数预测；SQL最终每个frontier节点的累计期望尚无直接逐行快照，若未新增被动证据，报告必须标记未测，不能用最终rows反造或套用 mu^depth。SQL的SUM/去重/guard/cutoff语义由当前实际SQL与既有16项语义测试绑定，不能声称逐节点准确性已测。

统计先对每进程有效标签求均值，再对3进程等权汇总。cold/warmup/evaluation分开，保留全部有效/未知计数及process数，无总体显著性或95%CI声称。诊断observer开销不得用于主性能或模型纯CPU归因。

固定动作开销实验另行绑定；必须同时证明原生SQL和动作一致，Off/Stub/Shadow才能解释条件性的HTTP增量。普通Off/Base/Adaptive差值不构成模型CPU时间。

存储预声明：主性能停止后 /run/user/1007 仅剩3,030,335,488B，低于新stage的2GiB文件+1GiB余量要求。专项改用NEW owned /dev/shm/ttg-dec9-model-staging，仍使用相同2GiB总文件/512MiB单cell/32MiB归档和1GiB剩余预算，workspace128MiB地板及MemAvailable8GiB门槛不变；不删除或修改旧阶段数据。

容量修正（旧提案保留、0启动）：host的/dev/shm实际仅1,360,109,568B，与sandbox挂载不同，先前新RAM目录方案未通过。九单元专项改用/run/user，预声明1.5GiB文件总cap：snapshot128+cache256+completed512+active raw512+archive32+misc96 MiB；保持1GiB余量、128MiB工作盘地板与原单cell上限。当前3,030,249,472B空闲对应345,894,912B前瞻余量，最终绑定再次实测。没有清理旧数据或更改旧预算。
