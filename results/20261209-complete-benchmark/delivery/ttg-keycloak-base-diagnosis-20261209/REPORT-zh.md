# Keycloak Base 为什么慢，以及如何修复

## 结论

已测的 Keycloak attribute inheritance 中，Base 把原生递归过程切成大量几乎立即需要结果的小型后台任务。它没有跨条件父组链扩展，前台继续同步读取；已有记录显示，长路径操作的前台查询数与 Off 相同，却增加了大量后台 SQL 和 owner 处理。这里的问题首先是**任务粒度与提交位置不合适**，不能笼统归因于“后台与前台抢资源”。

本文为源码和既有已停止实验的诊断，不是一次新的性能测量。Dec7 larger 的完整五操作 workflow：Off **3697.24 ms**、Base **16143.44 ms**、Adaptive **1543.75 ms**；Base 为 Off 的 **4.37 倍**。论文当前 moderate 版本分别为690.53/3942.40/457.74 ms，Base 为Off的5.71倍。两种规模不能混合平均。

## 业务路径与具体提交位置

`conditional_business_suite/keycloak_attribute_inheritance/app/server.jac` 中的真实路径为：

```text
group_values(group):
    attributes = read group.HasAttribute filtered by attribute_name
    values = set(attribute.value for attribute in attributes)
    if (values is empty OR aggregate) AND group.parent_key != null:
        parent = read group.ParentGroup
        validate exactly one parent and matching foreign key
        values |= group_values(parent)
    return values
```

读取该组属性后，才知道非aggregate请求是否还要读取父组。`group_values` 是普通递归helper；不是新OpenFGA的visit依赖执行器。

当前 `ttg_recursive_call_runtime.recursive_checkpoint` 在 `phase == 'read'`（第一条原生lookup紧前方）调用 `run.enqueue`。源码注释明确允许前台lookup与worker竞争，不添加等待。`ttg_recursive_call_sql.compile_call_templates` 则将跨父组扩展和conditional_transition规则放在 `adaptive` 条件下：Base只预取当前helper的确定读取，Adaptive才能向后续父组扩展。

因此这条已知路径在 Base 中表现为：

```text
前台抵达组G -> 为G的属性读取尝试提交后台任务
             -> 前台立即读取G的属性
             -> 原生条件决定是否读父组P并调用group_values(P)
             -> 为P再次尝试提交任务……
```

不是每一次尝试都真的提交：worker槽、重复/覆盖检查仍会拒绝部分尝试。但不同origin可在前一个任务完成后继续形成新job。`enqueue` 在早期调用owner侧 `drain()`，随后还需要绑定/证明、槽检查、snapshot检查、构造任务、执行worker、校验和发布。snapshot可复用，不能把每个job都当成一次新snapshot导出；duplicate_skips也不能当成已执行重复SQL。

## 现有实测证据

以下是 Dec7 larger 已验收摘要。每请求指标由原报告每进程三个evaluation请求合计再等权汇总得到；小数来自多个进程平均。

| 操作 | HTTP Off / Base / Adaptive（ms/请求） | Base jobs/请求 | Adaptive jobs/请求 | FG path/payload：Off=Base → Adaptive（每进程3请求合计） |
|---|---:|---:|---:|---|
| distant | 233.06 / 1316.82 / 70.18 | 约26.1 | 2 | 297/162 → 33/28 |
| absent | 1676.39 / 7377.38 / 762.58 | 约129.6 | 7 | 2313/1146 → 745.3/375.3 |
| aggregate | 1757.28 / 7396.90 / 679.94 | 约130.7 | 7 | 2313/1176 → 734.3/397.7 |

例如absent：Base额外产生每进程3请求合计约3112.3条后台SENT、777.3次Ready，而其前台path/payload计数没有减少。Adaptive将任务合成跨组读取，把同一口径的后台工作降为189条SENT、42次Ready，同时减少前台查询。SENT是协议语句计数，Ready是协议完成计数；两者都不能直接等同于独立网络RTT或数据库耗时。

这些证据足以说明“额外小任务没有带来前台查询数量的减少”。尚不足以精确分摊每一毫秒来自哪个阶段，或证明每个发布结果都未被命中；旧摘要没有完整逐job阶段时钟与exact-key消费关联。报告不会用这些计数伪造CPU归因。

## 修复顺序

### 1. 先避免启动整个有效范围只有当前紧邻读取的任务

对Base先计算**该模式下完整的可执行预取范围**。如果编译器证明关闭条件扩展后仅剩一个立即执行的读取、没有其它已证明的后续可服务读取，则保留这个SQLBlock的语义和动态计数，但让此次读取走原生路径，不启动后台job。判定应在昂贵的绑定、snapshot、任务构造之前完成；仍须处理已有任务的正常drain生命周期。

这不是用一个大block的第一个Access提前量否决整块。限定条件是整个有效block确实只有这个紧邻读取；有后续确定成员的ERPNext/Deep大block不能套用。不能按Keycloak名字硬编码，也不能通过伪造SQLBlock数量隐藏原生读取。

此方案预期使Base接近Off，而不是使它获得跨父组链的Adaptive收益。尚未实测，不能承诺5%以内。独立验证应检查：这类小job确实归零，原生Access/业务状态保持相同，公共TTG hook的残余开销是多少。

### 2. 可以下推的条件做确定性融合，而非硬保留为预测

本端口属性值是str，所有匹配属性都会被加入集合，集合是否为空等价于匹配属性查询是否返回行。因此该helper的条件可研究为：

```sql
parent_key IS NOT NULL
AND (:aggregate OR NOT EXISTS (本组、相同权限和attribute_name的属性读取))
```

如果编译器能证明这个关系、父组外键约束、输入与访问控制一致，就有机会在一条递归SQL中按真实条件扩展，改善Base，而不是每层提交小任务。已有异构visit的NOT EXISTS支持提供可复用基础，但当前普通递归helper认证器并没有因此自动获得这项能力。

需要保留首个匹配组停止、aggregate、用户属性LIST顺序及重复、组顺序、父组异常和原生权限判定。不能偷偷把条件改成无条件递归，不能仅把整个程序改写成无语义证明的SQL。若这项修复使某路径完全确定，它就不再是预测准确性样本；实验分类应随实际能力更新。

### 3. 批量化只处理已经知道的frontier，不许诺消除未知父链

可把已经到达的兼容origins并入一个有界任务，减少任务管理次数。但长父链的后继origin往往要等前一层读取与原生条件才能确定；仅批量化当前已知origin不能保证消除这种顺序依赖。它是辅助措施，不是本例完整答案。

不重新引入用户已撤回的“第一个Access前等待整个后台block”设计；不删除应用缓存，不加人工延迟，不把Base改名后暗中启用Adaptive。

## 接下来实验如何验证

新完整实验先冻结当前已提交runtime `55e707b25` 的Off/Base/Adaptive定义，保留原Base不利结果，不在采集中途修改规则。三应用模型诊断与主E2E分开；Keycloak按local/near/distant/absent/aggregate保留全部输入。

固定动作/模型开销对照只用于隔离额外执行成本，不能直接替代上述生产Base修复。若实现第1或第2项，将另存候选源码与结果，在相同fixture/模式/计时协议下比较，并重新检查ERPNext、OpenFGA与Deep机制；不能把修复前后时长拼成同一冻结实验。

验收需要同时查看：业务/物理状态、动态block/region、后台实际job与ID/payload阶段、前台path/payload、提交/发布/实际消费的关联、HTTP进程向量。预测误差与E2E提升分别报告。没有逐阶段计时的CPU归因保持未知。

## 来源

- 既有实测及统计口径：[missing36 findings v2](../ttg-complete-experiment-20261207/missing36-diagnosis-v1/findings-zh-v2.md)。
- [完整实验 Dec7 报告](../ttg-complete-experiment-20261207/delivery-v1/README-zh.md)。
- 业务代码：`jaseci_external_tools/conditional_business_suite/keycloak_attribute_inheritance/app/server.jac`。
- 当前实现：`jac-ttg/jac/jaclang/runtime/ttg_recursive_call_runtime.py`、`ttg_recursive_call_sql.py`、`ttg_access_plan.py`，源码及诊断文件SHA见同目录manifest。
