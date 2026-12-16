# OpenFGA RW：只读诊断

没有重跑、没有修改代码或策略。依据 main-v1 18单元中的OpenFGA保存结果及实际冻结运行时源码。

## 已确认的接入缺口

1. `ttg_visit_region_runtime.py:191–219`：条件 visit certificate 分成多个 finite SQLBlocks 和一个 SQLRegion；certificate 本身只有 region_id，不设置统一 sql_block_id。非条件分支才将 sql_block_id 放到certificate/program上。这种区分本身不等于错误，不能为等待而把多个条件块假冒成一个确定性block。
2. `ttg_access_plan.py:1944` 将 tree certificate 传给 `_bind_sql_block`；`:2205–2207` 对缺 sql_block_id 返回 None。enqueue仍允许这种条件region任务。
3. `:2194–2195` **仅 block_wait 且 bound_block 非空才登记wait_keys**。因此该region任务未登记可等待的需求。`:2241` 的等待匹配随后无法命中。
4. 已保存9个Adaptive eval全部：enqueued=1、block_wait_count=0、published_paths=published_payloads=0、stale=1、worker_errors=0；runtime block templates/instances均为空，truncated=false且dropped_bindings=0。与以上路径一致，不是计数被截断。
5. 前台继续原生读取，随后执行 grant.expires=50。Session.mark_dirty/invalidate_query_cache触发后台invalidate（session.impl.jac:552、831；ttg_access_plan.py:1813）；旧任务不得继续发布。dirty/deleted/txn_changed又阻止写后导出新快照（:1831、1996）。返回和落库均正确，但后台工作没有供前台复用。

## 可以与不能归因的部分

Adaptive均值1572ms，Off1264ms，均值差约308ms；平均外层drain2.66ms、最终commit4.81ms，因此不是“提交写入/末尾等待多了300ms”。差异落在读写业务段；该段包含原生读取、后台并行工作、预测与运行时检查，但没有分项CPU/SQL等待测量，不能把308ms全部归因于某一项。

三个独立进程均值波动明显：Off897/1458/1436ms，Adaptive1129/1158/2430ms；第二轮Adaptive反而更快。不能将24.4%当成稳定策略惩罚。

Base9个eval都没有后台任务；其均值低9.7%不是融合提速证据。JDrive的对照机制则清晰：它能绑定确定性block，每次实际等待1次并发布193条路径。

## 修改方向（未实施）

应研究给条件SQLRegion的已知入口需求建立精确的等待绑定，保留native query形状、origin、actor、epoch、完整性/条件剪枝校验，不能要求任意后继一定出现。先用小例子确认等待实际触发且写前读可使用后台结果，再复测本R/W变体。不要直接取消epoch失效，不要让写后读用旧快照，也不要凭这次结果调整预测阈值。

目前能确认的是条件region与等待点的接入缺口、后台工作无复用；尚不能保证补上等待就一定更快。后台查询成本仍可能高于原生读取。
