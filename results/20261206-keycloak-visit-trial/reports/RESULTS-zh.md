# Keycloak AttributeRead / visit trial：停止后摘要分析

按显式停止index的18个summary和其canonical catalog引用分析；2个variant × 3个mode × 3个独立进程重复。每进程6个workflow、每workflow5个operation；主指标先在进程内对3个evaluation workflow求均值，再对3个进程求均值。每个operation也先在进程内对3个evaluation出现值求均值。

## 结果

- original workflow mean：Off/Base/Adaptive 669.518/717.394/760.612 ms；Base/Off 1.0715，Adaptive/Off 1.1361。
- visit workflow mean：Off/Base/Adaptive 667.506/6622.933/6618.742 ms；Base/Off 9.9219，Adaptive/Off 9.9156。

Off下visit/original是代码改写成本比较；各operation和配对重复保留在rewrite-cost-off.csv。适用语义只限固定fixture；original oracle逐字段核对report和诊断trace，state acceptance按cell保存。

## 目录与实际运行计数

- original catalog：AttributeRead SQLBlock=1 / SQLRegion=0
  - off: scopes=0，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。
  - base: scopes=90，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。
  - adaptive: scopes=90，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。
- visit catalog：AttributeRead SQLBlock=1 / SQLRegion=0；_GroupValues SQLBlock=1 / SQLRegion=0
  - off: scopes=0，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。
  - base: scopes=270，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。
  - adaptive: scopes=270，region traces=0，activations=0，insertions=0，trained=0，censored=0，observed insertions/activation=None。

scope数按实际scope记录统计，嵌套walker可使每请求多个scope。job/completion/publication原始计数与region trace、静态catalog、SQL SENT/Ready分开保存在summary.json。无region执行不推断语义无效或模型不准确；无准确率与因果效应结论。
