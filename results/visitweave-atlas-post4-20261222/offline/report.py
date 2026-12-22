"""Render the Atlas comparison from the separately checked full-study aggregates."""
from compare import *
from merge import json,sha
label=dict(zip(ARM,['Sequelize','Reformulator','Jac Off','VW Base','Adaptive','Assume One']))
def pretty(x):
    if x=='':return '—'
    return f'{float(x):.2f}'
def pct(x):
    return '—' if x=='' else f'{float(x)*100:.2f}%'
def render():
    r=rows(NEW/'comparison.csv')
    d={(v['version'],v['arm']):v for v in r}
    def one(a):return d['post4+edge21',a]
    def old(a):return d['post4',a]
    def table(title,rr):
        nonlocal body
        body+='\n| '+' | '.join(title)+' |\n|:---|'+'---:|'*(len(title)-1)+'\n'
        for row in rr:
            assert len(title)==len(row)
            body+='| '+' | '.join(map(str,row))+' |\n'
        body+='\n'
    def delta(a):
        return float(one(a)['protocol_ms'])/float(old(a)['protocol_ms'])-1
    body="""# Apache Atlas 血缘查询补测 · 2026-12-22

## 结论

上轮 post4 遗漏了在 clarity2 单独验证的显式边联合读取分支。此次将该分支并入实验原型，在与上轮相同的大库上重新测量 Atlas 的全部组别。三个请求依次为 cyclic_root、alternate_scc 和 isolated，以下均以一个完整工作流为单位。

"""
    def interval(a):
        v=json.loads(one(a)['protocol_process_ms'])
        return f'{min(v):.2f}–{max(v):.2f}'
    table(['组','原协议 ms','新协议 ms','新进程均值范围','协议变化','新 PG ms','原 → 新交换','新 SQL 语句','原 → 新 E2E ms'],
        [[label[a],pretty(old(a)['protocol_ms']),pretty(one(a)['protocol_ms']),interval(a),f'{100*delta(a):+.1f}%',pretty(one(a)['pg_ms']),
          f'{float(old(a)["ready_messages"]):g} → {float(one(a)["ready_messages"]):g}',int(float(one(a)['sql_statements_sent'])),
          pretty(old(a)['e2e_ms'])+' → '+pretty(one(a)['e2e_ms']) if a.startswith('jac-') else '—'] for a in ARM])
    body+='Client Protocol Time 是主指标，按请求合并前后台发送到 ReadyForQuery 的时间区间，包含响应后完成的工作。PG 为服务端语句计时之和。HTTP 端到端时间来自独立测量层，本轮没有 JS 的独立 HTTP 层。这些时间不可相加。交换以 ReadyForQuery 计，一个交换可含多条 SQL。\n\n'
    for k in [old,one]:
        off,ad,js=[float(k(ARM[j])['protocol_ms']) for j in [2,4,1]]
        body+=('原 post4' if k is old else '补测')+f'中，Adaptive 相对 Jac Off 的协议时间加速为 {off/ad:.2f}×，相对 Reformulator 为 {js/ad:.2f}×。'
    body+="""前后两轮的执行时间不同，未交错随机化，差值不能独立归因于 SQL 改写。后台联合读取还沿用了专用 worker 连接及同批回滚和清理，不能分离连接管理收益。\n\n## 如何解读

本次最明显的改善出现在 Jac Off。193 次只取 ID 的交换全部改为联合读取，独立的 payload 交换从 394 降至 12。与 Sequelize 相比，Jac Off 多出的 30 次交换来自 9 次独立对象读取和 21 次控制交换。三种 VW 的前台各有 39 次交换，后台由 6 次降至 3 次，执行的 SQL 由 65 条降至 63 条。孤立点原来没有第二条对象数据查询，但仍需另一个交换结束后台事务。

Adaptive 的协议时间均值下降 4.7%，E2E 均值却从 216.52 ms 升至 222.66 ms。相对 Off 的 E2E 加速由 2.04× 变为 1.48×，21 个工作负载的 E2E 几何平均加速由 1.78× 变为 1.75×。三种 VW 的协议时间范围重叠，不能据此断言哪种策略更快。

## SQL 与交换证据\n"""
    table(['组','仅关系 ID','仅 payload','联合读取','控制','前台','后台'],
        [[label[a]]+[int(float(one(a)[f])) for f in ('id','payload','combined','control','foreground','background')] for a in ARM])
    ops=rows(NEW/'requests.csv')
    def rq(v,a,op):
        q,=[x for x in ops if x['version']==v and x['arm']==a and x['operation']==op and x['layer']=='e2e']
        return q
    def line(a,op):
        o,n=(rq(v,a,op) for v in ['post4','post4+edge21'])
        return [label[a]+' / '+op,o['ready_messages'],n['ready_messages'],n['native_edge_join'],n['worker_edge_join'],n['payload'],n['control']]
    table(['请求','原交换','新交换','前台联合边投影','后台联合边投影','独立 payload','控制'],[line(a,op) for a in ARM[2:] for op in OP])
    body+="""表中每项复核 3 个进程各 8 次评价。另对独立 DBTime 层做了相同复核，详见 [requests.csv](requests.csv)。初始分类器未识别的每工作流 3 次交换与规范化类型映射语句逐条匹配，每个业务请求 1 次，已纳入控制类。旧版后台路径已返回部分属性，因此旧分类本来就可能是 combined。此次另查 SQL 投影及同批语句，避免仅凭图例认定融合成功。

- Jac Off 保留逐次访问。干净的一跳显式边 visit 在原有连接中同时投影 n1 和 e1 的对象内容，保留逐边路径和顺序，已驻留对象不被覆盖。
- VW 在全部规则均为显式边访问时，使用 vw_paths 和 picked_edges 一并返回路径、目标节点和边的内容。每个请求只需一个后台交换。前台仍有独立的对象与控制请求。带 edge_probe、混合规则等不适用情况保留原回退。
- 计数轨迹与上一轮的顺序、计划和读取向量一致，194 次 Access、194 组过程内读取、3 个动态 SQLBlock、3 个单块 SQLRegion。逻辑分组未变。Atlas 不能据此比较两种跨块预测策略。

## 预取利用率

"""
    def usage(a,unit):
        t=[]
        for root in (OLD,TARGET):
            rec,=[u for u in get(root,'usage') if u['arm']==a and u['unit']==unit]
            t.append(rec)
        v=t[1]
        return [label[a]+' / '+unit]+[' → '.join(f'{float(x[k])/8:g}'for x in t) for k in ('P','U','P_minus_U')]+[pct(v[k]) for k in ('accuracy','coverage','effective')]
    table(['模式与对象','预取 旧 → 新','实际使用 旧 → 新','未用 旧 → 新','新准确率','新覆盖率','新有效利用率'],[usage(a,u) for a in ARM[3:] for u in ('relationship','payload')])
    body+="""三种 VW 每个工作流的对象需求均为 418 个。新路径带回 417 个，其中 415 个用于满足需求，另 2 个虽在需求集合内却没有使用预取副本。新增覆盖没有增加实际满足的需求数。

数量为每工作流均值，来自独立利用率观察器。准确率、覆盖率和有效利用率分别用交集除以预取量、交集除以需求量、实际满足量除以需求量。物理返回的预取副本与实际使用分开计数，按进程等权。

## 实验范围和复核

clarity3 应用直连 clarity1 专用 PostgreSQL SSD。恢复相同的 6,499,735,231 字节镜像，选中子图 161 节点、194 边。运行时基线 dd5985001，post4 加 edge21 仅在本补测原型中启用。四种 Jac 模式保留原生缓存，关闭特殊 origin 缓存和命名预备语句复用，VW 等待点开启，容量 16384。JS 工作负载和输入沿用原版本。每个计时条件 3 个新应用进程，每个进程 1 冷、2 预热、8 评价，按进程均值等权汇总。

本次 58 个单元全部通过，其中 E2E 16、计数 2、六组协议 24、利用率 16。14 个先导不计入正式统计。核验业务输出、数据库状态、进程退出和归档，24 份 Jac 正式协议记录逐请求复核。仅替换 Atlas 的 58 份归档，其他 967 份主实验归档和全部补充实验保持不变。旧 Atlas 数据保留在原始测量目录。

[进程向量](comparison.csv) · [逐请求证据](requests.csv) · [原型差异](merged.patch) · [脚本校验值](source-e1.sha256) · [调度日志](progress.jsonl)

源码在 jaseci 仓库 reproduction/visitweave-atlas-post4-20261222。关键路径为 prototype/probe123.py 的 native_edges、unpack_edges、pairs 和 batch，prototype/bg_prepared.py 的 finish，util_joined.py 的 inspect_batch 和 combined_shapes.py。测量保存在 project-notes/measurements 下同名目录。复核已有归档时，offline/merge.py 的 join:e1、audit、replay、fold、charts 分步构建新目录，offline/compare.py 与 offline/report.py 生成本报告和向量。原始归档复核需要原机器及只读归档访问权限。
"""
    dest=NEW/'REPORT-zh.md'
    if dest.exists():assert dest.read_text()==body
    else:dest.write_text(body)
if __name__=='__main__':render()
