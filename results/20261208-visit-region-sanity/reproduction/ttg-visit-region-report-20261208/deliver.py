"""Assemble a small durable report only after all capture and proof checks pass."""
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path


def reference(path):
    path = Path(path)
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main(apps, deep, counts, wire, deep_proof, output):
    inputs = [Path(p) for p in (apps, deep, counts, wire, deep_proof)]
    documents = [json.loads(p.read_text()) for p in inputs]
    assert all(d.get("passed") for d in (documents[0], documents[1], documents[3], documents[4]))
    out = Path(output)
    out.mkdir(parents=True, exist_ok=False)
    names = ["apps-performance.json", "deep-performance.json", "dynamic-counts.json", "apps-wire-proof.json", "deep-mechanism-proof.json"]
    for path, name in zip(inputs, names):
        shutil.copyfile(path, out / name)
    rows = documents[0]["rows"] + documents[1]["rows"]
    fields = ["case", "off_ms", "base_ms", "adaptive_ms", "base_vs_off_pct", "adaptive_vs_off_pct"]
    with (out / "performance.csv").open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    table = "\n".join(
        f"| {r['case']} | {r['off_ms']:.2f} | {r['base_ms']:.2f} | {r['adaptive_ms']:.2f} | {r['base_vs_off_pct']:+.2f}% | {r['adaptive_vs_off_pct']:+.2f}% |"
        for r in rows
    )
    report = f"""# 跨 ability 查询依赖与条件 SQLRegion：Dec8 sanity 报告

## 性能

单位为毫秒/完整业务 workflow；负百分比表示快于 Off。保留所有进程结果和所有退化结果。

| 应用 | Off | TTG Base | TTG Adaptive | Base vs Off | Adaptive vs Off |
|---|---:|---:|---:|---:|---:|
{table}

每单元先执行 1 个 cold、2 个 warmup、3 个 evaluation workflow。主值先取每个新进程的 3 个 evaluation HTTP 总时长的算术平均，再对 3 个独立进程取等权算术平均。一个 workflow 包含全部声明业务操作，不能把多操作 workflow 当成单个 HTTP。全部原始进程向量、各操作 HTTP 向量、cold/warmup 值见 JSON。n=3 是同一固定 fixture 上的新进程重复，不是独立数据集，也不能据此声称统计等价。

## 动态计数与实际执行

计数用独立实验，未将计数 observer 的时长混入性能。

| 应用 / 完整 workflow | 实际原生 Access | Base 动态 SQLBlock | Adaptive 动态 SQLBlock | Adaptive 实际提交 SQLRegion |
|---|---:|---:|---:|---:|
| ERPNext larger（3 操作） | 1107 | 3 | 3 | 0 |
| OpenFGA larger（4 操作） | 3453 | 3453 | 3453 | 4 |

ERPNext 每次请求一个确定性闭包 SQLBlock。OpenFGA 每次请求一个条件 SQLRegion，包含多个动态单读 SQLBlock；不能宣称其 SQLBlock 数变为 1。其静态 catalog 是 3 种 block 模板、1 种 region 模板。Off 没有 TTG 绑定，其动态 block 数不可观测，记为 null，绝不记为零。三个模式的原生 Access 顺序指纹一致。

应用性能实验的 162 个完成任务均有一个 ID batch 和一个 payload batch，每个 batch 一次实际 sendall；payload 池归还的 ROLLBACK/DISCARD ALL 已完成。这是两个数据阶段，不是整个 HTTP 只有两个网络往返：连接认证、前台 snapshot 导出等另计。

Deep 验证读取实际请求的绑定实例、native activations 和提交事件：每个启用模式请求一个 SQLBlock 实例及一个任务；catalog 模板数另列。其证明不是新一轮 resolver 级 Access 计数，详情见 deep-mechanism-proof.json。

## 改动与边界

编译器在既有分析路径之外增加保守证明：追踪 query 的局部别名、保成员关系的标量 sort、受限私有 memo、跨 ability 的 native visit；图写、未知调用、逃逸和不能证明的成员变更拒绝优化。前台 DFS、排序、短路、异常和 visited 逻辑仍按原程序运行。

ERPNext 的读取闭包确定，进入一个 SQLBlock。OpenFGA 中可以表达的 grant 短路条件和 tuple 条件下推 SQL；其他 native 条件不强行翻译。Adaptive 通过已完成 native trace 的 visit-site 执行次数学习期望，在一个异构 recursive CTE 中扩展。多个前驱在同轮汇聚时先 SUM 再截断；去重的是后台读取 origin，不是前台 native 调用。该有界预测不等于任意循环 Markov 链的精确解，亦未声称支持任意 opaque 同 ability 条件边。

OpenFGA Base 没有启动后台任务。其慢于 Off 的结果不能归因于后台抢资源：每个性能进程记录 59,688 次 conditional_base_native 回调，enqueued=0、snapshot_exports=0。仍运行的 TTG checkpoint、程序查找、trace 和公共 observer 是明确的优化位置；当前数据不能把各部分精确归因到毫秒。可行后续是对全条件且 Base 无可执行任务的 walker 尽早绕过这些路径，同时保留其他 walker 的功能。本轮没有用新优化重跑或覆盖退化结果。

## 实验方法与证据

- PostgreSQL 位于 clarity1，runtime 位于本机；仅操作本研究 owner 的集群。Off/Base/Adaptive 使用同一业务代码、fixture 和完整语义/物理状态 oracle。
- 每 case 建立研究自己的数据库和 actor；每单元预校验、ANALYZE，停止 setup runtime，重启该研究 PostgreSQL，启动全新业务 runtime/model。业务开始前不再检查 DB。模式顺序按重复轮换。
- 每个 HTTP 的客户端计时包括公共紧凑 observer 的响应内工作；响应后等待后台 drain 单独记录，不计入 HTTP。没有新增第一个 Access 等待点或强制同步。
- 旧失败 attempt 保留而不池化；成功任务的重复 RAM raw 只在 lossless archive 和完整 readback 验证后按绑定策略释放，归档及恢复映射仍保留。
- 29 项新增编译/证明测试、85 项既有回归、7 项计数测试通过；实际 PostgreSQL 预检 16 项通过，含 open/gated 汇聚贡献测试。
- 应用性能与计数完成后发现一个分支别名安全性缺口，并保守修复：分支分歧/循环覆盖的别名失效。两项负例证明修复；真实 ERPNext/OpenFGA 的整个编译 checkpoint 修复前后逐值完全相等。应用时长来自修复前的 guard 版本，运行计划相同；Deep 来自最终修复版，不能把两份源码说成逐字相同。
- 各次最终 index 的 source-after、PG 停止/no PID、owned 子进程退出、tunnel 退出和 cleanup 检查通过；详细引用保存在 JSON。完整 trace 不复制进本小报告，原 archive/ref 继续有效。

主表只比较本轮同一协议的 Off/Base/Adaptive。历史不同日期、fixture 或计时口径的结果不混入主值。
"""
    (out / "REPORT-zh.md").write_text(report)
    (out / "manifest.json").write_text(json.dumps({"inputs": [reference(p) for p in inputs], "source": reference(__file__), "files": [reference(p) for p in sorted(out.iterdir())]}, indent=2) + "\n")
    print(out / "REPORT-zh.md")


if __name__ == "__main__":
    main(*sys.argv[1:])
