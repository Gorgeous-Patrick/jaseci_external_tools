# SQLRegion 次数模型开销：固定动作对照

27/27单元完成，控制器exit0，源码前后相同；399个子进程均退出0，clarity1所属PostgreSQL已停止且无PID，隧道退出0，资源与清理检查无错误。全部Shadow/Stub以及Stub/Off的前台有序SQL文本、参数名、SENT和Ready指纹均匹配，业务结果和完整状态检查通过。

| 应用 | Off | Stub | Shadow | Shadow−Stub | 相对Stub |
|---|---:|---:|---:|---:|---:|
| openmrs_concept_set/larger | 4202.56 | 4349.29 | 4327.74 | -21.55 | -0.50% |
| keycloak_attribute_inheritance/larger | 3458.40 | 3719.64 | 3766.48 | +46.83 | +1.26% |
| openfga_check/larger | 5978.33 | 6228.40 | 6265.65 | +37.25 | +0.60% |

单位为ms/完整工作流。每进程3个evaluation工作流均值，再等权平均3个新进程。Stub和Shadow都固定跳过预取；只有Shadow执行真实模型estimate/observe和历史维护；Off为真实关闭TTG。各组后台任务、后台SQL、snapshot/submit尝试均为零。

**当前证据没有显示倍数级模型计算增量。** Keycloak均值增量为46.83ms（+1.26%），与主性能中Base达到Off的4.59倍不是同一量级。结合主性能中前台SQL几乎不减少、后台小任务大量增加的证据，应优先修复无收益的小型提交，而非把退化笼统归咎于预测公式。

但这不是统计显著性或纯CPU结论。仅有3个独立进程；Keycloak逐重复Shadow−Stub为−91.35、+92.78、+139.07ms，OpenMRS均值甚至为负，说明这些小增量受运行波动影响。不能把负值解释为模型计算有负成本，也不能精确分解普通Base耗时。固定skip的调用频率和历史不同于实际提交后台任务的策略，本实验不覆盖warm-admit、worker竞争或任意并发负载。

![开销对照](fixed-skip-overhead-zh.png)

[PDF](fixed-skip-overhead-zh.pdf) · [汇总CSV](overhead.csv) · [全部进程、配对差值和SQL匹配证据](summary.json) · [详细方法](../METHODS-zh.md)
