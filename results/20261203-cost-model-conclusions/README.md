# Cost model：预测、探索与自身开销

[四页中文结论图](prediction-policy-overhead-conclusions-zh.pdf) · [开销对照图](fixedskip-overhead-page-zh.png) · [准确性完整表格](all-derived-tables.zip) · [27 个进程点](fixedskip-process-points.csv)

本包补充[此前的部分性能报告](../20261203-cost-model-partial-study/README.md)。原正式实验仍只接受 317/705 个进程单元；准确性分析现已完成其中 127 个观察/随机化进程。没有恢复大实验，没有把 discovery、失败尝试或未执行的 TPC-H 正式数据混入。

## 可以得出的结论

- 16 个完整 Deep 配置的观察轨道评估期，每配置 36 个有效及时服务标签均为零，另有 36 个删失；模型预测接近零，但同 cohort 常数零基线更好。每配置原始决策为 36 skip + 36 explore。**本实验探索间隔为 2，默认配置是 32**；50% 不是通用生产默认。决策数量不等于实际后台作业数量。
- DecayReview 的原生首链深度需求预测 Brier 为约 0.312528，差于固定预测 0.5 的 0.25。这只有两个提供有效评分的进程、64 个深度、320 个相关标签；其他 20 个完整配置没有该需求指标，不能写成零误差。
- 新增固定 skip 对照中，Assembly 与 JDrive 的接入增量三次重复均为正。真实模型计算相对空模型的配对差值，在三个应用中都存在正负波动；没有观察到稳定的大幅计算增量。这不证明开销为零，也不能把此前完整策略的退化完全归因于某一部分。

| 应用 | Off | Stub | Shadow | Stub−Off | Shadow−Stub |
|---|---:|---:|---:|---:|---:|
| NearOnly | 59.766 | 62.702 | 60.193 | +2.936 | −2.508 |
| Assembly moderate | 449.458 | 473.388 | 477.679 | +23.930 | +4.292 |
| JDrive | 465.665 | 501.480 | 500.611 | +35.815 | −0.869 |

单位为 ms/完整工作流。Off 使用实际关闭 TTG 的配置；Stub 保留接入和原生反馈逻辑，但模型返回固定中性值、不更新模型；Shadow 实际执行预测和更新，向调用方返回与 Stub 相同的中性值。三组都强制跳过预取。

## 新对照的范围

本机 runtime、clarity1 PostgreSQL。3 应用 × 3 模式 × 3 次新进程重复，共 27 单元；每进程 1 次冷启动、8 次训练、8 次评估，模式顺序轮换。主统计量为每进程 8 个完整评估工作流 HTTP 总耗时的均值，再对 3 个进程均值等权平均。Assembly 一个工作流包含三个 HTTP 调用。

全部 27 单元通过业务输出和完整状态检查；实际后台任务为零。两个对比各 9 组、共 18 组前台 SQL 指纹/数量/Ready 配对核验均相同。Off 实际模型调用为零，Stub/Shadow 的真实接入调用非零，Shadow 的真实模型更新及保留历史非零。最终源文件检查通过，所有子进程退出，数据库和隧道停止；没有额外调参或重跑。完整向量、冷/训练阶段和所有有利/不利差值见 `overhead-summary.json`。

这是**固定 skip 条件下的工作流 HTTP 增量**，不是通用 CPU 时间，也不覆盖真实后台任务、成功服务历史、warm-admit 或资源竞争的全部开销。三次进程重复是描述性证据，未声称统计显著性或 95% 置信区间。负差值不是“模型计算产生负成本”。

四页 PDF 的前三页保留了开销对照完成前的准确性分析快照，其“待测量”状态由第四页补充的条件开销实测更新；完整策略的因果归因仍未完成。旧报告和旧图文件均保留。

## 离线校验与源码

```sh
python3 -B verify.py
python3 -B source/plot_conclusions.py \
  --input input/accuracy-table-export.json \
  --output /dev/shm/ttg-conclusions-rebuild
```

绘图需要 Python、Matplotlib 和 `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc`。输出目录须不存在。第四页的 `source/fixedskip_fourth_page.py::render_fourth_page` 接受 `overhead-summary.json` 的 `apps`、短核验说明、该摘要的 SHA 引用和新 RAM 输出目录；合并 PDF 使用 `pdfunite`。不需要启动数据库来阅读、核对或重画这些派生图表。

- `input/accuracy-table-export.json`：冻结准确性派生表，SHA `a457d3b00b6b03bf5562efcd8bc5c0048bc57b1cf85e8aa5f629353f59e06aab`。
- `input/overhead-summaries/`：27 份逐字保存的进程摘要。离线校验器重算全部阶段向量、均值和两个配对差值。
- `source/overhead/`：实际执行计划冻结的四个对照脚本；`source/accuracy/`：准确性分析源码副本。它们仍依赖原工作区的 runtime、采集/恢复工具、fixture 和环境，**不是独立 fresh-clone 基准启动器**。不要对已经完成的命名空间重新执行原始采集命令。
- runtime 实现：`Gorgeous-Patrick/jaseci`，分支 `feat/ttg-profile-cost-model`，提交 `efbe00884a65bac9e5b476ee423323bfd4427991`；本次诊断未修改生产模型。
- `provenance/` 保留原计划、停止回执、摘要引用和来源清单；其中绝对路径是历史来源，不是可用凭据或可移植恢复入口。

包内没有密码、JWT、SSH 私钥、数据库目录、原始 SQL/observer 账本或执行缓存。`package-manifest.json` 校验本包文件；不声称仅凭这些派生表可以重新审计所有底层原始事件。
