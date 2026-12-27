# 两项 SQL 投影优化对四种模式排序的影响

7 个应用 × 2 项指标的 14 个排名中，11 个保持不变。相对原生 Off 的胜负方向全部不变。实际换位仅出现在 OpenMRS、ERPNext 的几个 VW 模式间。此次短测不足以宣称换位稳定。

- **OpenMRS** 的 Client Protocol Time 由 Adaptive 第一变为 Assume One 第一。两者都比原版更快，分别减少 2.56 和 13.21 ms。两版两种模式都为 42 次交换；新版 Assume One 在 8 对同序号 workflow 中有 7 对协议时间更低。E2E 两版均为 Assume One 最低。Base 的协议时间低于 Off，E2E 仍高于 Off。
- **ERPNext** 的协议时间第一仍是 Assume One，Adaptive 和 Base 互换顺序。新版三个 VW 模式采用相同的后台业务 SQL 模板（哈希前缀 8f0617d0），各为 42 次交换。E2E 第一变为 Adaptive，均值领先 Assume One 仅 1.00 ms，且 8 对中有 6 对的 Assume One 更快。建议描述为接近，不据此声称预测器收益。
- **Contao、TYPO3、Keycloak** 的两项指标均仍为 Adaptive 第一。Contao 新版 Assume One 和 Off 的 E2E 只差 2.4 ms。TYPO3 Adaptive 的 E2E 增加 9.04 ms，协议时间减少 6.46 ms，名次没变。
- **OpenFGA 和 OpenFGA RW** 的两项指标仍由 Assume One 领先。OpenFGA 新版 Adaptive 的协议时间增加 4.66 ms。本次没有测出全部配置都变快。OpenFGA 的 Off 与 Base 协议时间差不到 1 ms，均为 2,745 次交换。

## 范围与口径

原版为 12 月 26 日冻结 E2E 入口，候选仅添加 [inline_rows.py](../../../reproduction/visitweave-fused-rows-20261226/inline_rows.py) 的目标投影与单次解码。两项同时开启。应用主库、业务序列、等待点、未命名语句等沿用原计划。OpenFGA 从同一大库镜像另行恢复至专用副本，先运行只读母应用，再运行 RW。RW 重置与状态校验不计入业务 HTTP。未恢复正式实验或修改论文。

共 44 个实测进程。复用上一轮三个应用的 19 个进程，四个应用新增 25 个。28 个应用模式组合中 16 个命中新投影并分别实测原版和候选。其余 12 个（含全部 Off）没有使用新路径，每个只测一次并作为两版共用对照，因此无法评价这些路径上的微小额外开销。每个进程 1 个冷启动、2 个预热、8 个评估 workflow，取 8 次均值。协议时间取每个业务请求全部前后台 send 至 Ready 区间并集，按 workflow 求和。E2E 取业务 HTTP 时间之和。两者来自同一次短测，非独立正式 DBTime 轮次。排序依据均值，未剔除任何慢样本，未作显著性判断。

1,782 个业务请求中 1,296 个用于计时。业务、数据库状态及进程退出检查通过。与冻结入口 repeat 0 逐请求对照，前后台交换数、SQL 发送计数、任务数、路径和对象发布数及等待行为均相符。工作线程错误、取消和等待回退均为零。全部 6 个 RW 进程的 66 个业务请求都验证了写入及 COMMIT Ready 先于 HTTP 响应体读取结束。

## 模式排序

从快到慢。O 为 Jac Off，B 为 Base，A 为 Adaptive，1 为 Assume One。每项按未舍入的均值排序。

|应用|协议时间原版|协议时间新版|E2E 原版|E2E 新版|
|---|---|---|---|---|
|OpenMRS|A → 1 → B → O|**1 → A → B → O**|1 → A → O → B|1 → A → O → B|
|Contao|A → 1 → O → B|A → 1 → O → B|A → O → 1 → B|A → O → 1 → B|
|TYPO3|A → 1 → O → B|A → 1 → O → B|A → O → B → 1|A → O → B → 1|
|ERPNext|1 → B → A → O|**1 → A → B → O**|1 → A → B → O|**A → 1 → B → O**|
|Keycloak|A → 1 → O → B|A → 1 → O → B|A → 1 → O → B|A → 1 → O → B|
|OpenFGA|1 → A → B → O|1 → A → B → O|1 → A → O → B|1 → A → O → B|
|OpenFGA RW|1 → A → O → B|1 → A → O → B|1 → A → O → B|1 → A → O → B|

## 逐模式数值

每格按原版 → 新版列出 ms/workflow。单值为共用对照。交换数为每个评估 workflow 的均值。

|应用|模式|协议时间|E2E|交换数|新版使用新投影的查询数|
|---|---|---:|---:|---:|---:|
|OpenMRS|Off|1040.45|1960.27|1570.0|0.0|
|OpenMRS|Base|958.50 → 868.46|2285.91 → 2181.59|423.0|384.0|
|OpenMRS|Adaptive|136.50 → 133.94|1028.04 → 1018.76|42.0|3.0|
|OpenMRS|One|140.39 → 127.18|1016.90 → 995.55|42.0|3.0|
|Contao|Off|306.76|673.98|428.0|0.0|
|Contao|Base|320.54|717.53|428.0|0.0|
|Contao|Adaptive|144.85 → 141.76|550.30 → 529.80|140.875|5.0|
|Contao|One|227.55 → 201.29|697.89 → 676.38|70.0|5.0|
|TYPO3|Off|241.50|505.62|352.0|0.0|
|TYPO3|Base|248.49|531.70|352.0|0.0|
|TYPO3|Adaptive|92.90 → 86.43|376.05 → 385.09|92.875|5.0|
|TYPO3|One|208.45 → 172.23|550.82 → 538.28|86.0|5.0|
|ERPNext|Off|742.94|1321.73|1146.0|0.0|
|ERPNext|Base|88.69 → 87.46|666.06 → 656.98|42.0|3.0|
|ERPNext|Adaptive|93.98 → 86.20|651.61 → 654.07|42.0|3.0|
|ERPNext|One|87.81 → 85.83|646.88 → 655.07|42.0|3.0|
|Keycloak|Off|1096.91|1731.94|1712.0|0.0|
|Keycloak|Base|1131.42|1874.38|1712.0|0.0|
|Keycloak|Adaptive|401.30 → 385.01|1011.34 → 1002.09|480.0|14.0|
|Keycloak|One|409.26 → 396.20|1028.97 → 1027.08|480.0|14.0|
|OpenFGA|Off|1845.84|3160.43|2745.0|0.0|
|OpenFGA|Base|1844.86|3217.43|2745.0|0.0|
|OpenFGA|Adaptive|432.98 → 437.64|1714.03 → 1707.62|457.0|4.0|
|OpenFGA|One|170.72 → 169.54|1340.53 → 1342.76|56.0|4.0|
|OpenFGA RW|Off|1175.69|1892.64|1811.0|0.0|
|OpenFGA RW|Base|1209.89|1976.84|1811.0|0.0|
|OpenFGA RW|Adaptive|283.38 → 277.44|1017.77 → 997.78|287.0|1.0|
|OpenFGA RW|One|125.52 → 107.23|770.93 → 758.89|19.0|1.0|

## 发生反转的成对比较

差值为左侧模式减右侧模式，单位 ms。负数表示前者更快。“左侧胜出”仅描述 8 个相同序号的评估 workflow，不把它们当成独立进程。

|应用|指标|左侧 − 右侧|原均值差|新均值差|原左侧胜出|新左侧胜出|
|---|---|---|---:|---:|---:|---:|
|OpenMRS|CPT|Adaptive − One|-3.89|+6.77|8/8|1/8|
|ERPNext|CPT|Base − Adaptive|-5.29|+1.26|8/8|3/8|
|ERPNext|E2E|One − Adaptive|-4.73|+1.00|7/8|6/8|

## 复核资料

[进程明细](results.csv) ｜ [模式排序](orders.csv) ｜ [逐 workflow](workflows.csv) ｜ [反转对](crossings.csv) ｜ [审计](audit.json) ｜ [调度日志](r1.log) ｜ [上次短测](../visitweave-fused-rows-20261226/REPORT-zh.md)

在工作区根目录运行以下命令，离线复核数值。分析使用两轮短测留存的请求记录和逐进程凭据，不需要启动数据库。

```sh
D=reproduction/visitweave-rank-20261226
python3 -B "$D/rankings.py"
python3 -B "$D/tables.py"
```
