# SQLBlock 概率模型：部分性能报告（2026-12-03）

[中文 slides（40 页）](ttg-cost-model-partial-zh.pdf) · [完整表格](tables.zip) · [性能 CSV](whole_policy_rows.csv) · [覆盖范围](inventory_rows.csv)

本报告只发布已接受的部分正式实验数据。705 个计划进程单元中接受了 317 个：21 个配置完整完成各 5 个实验轨道、各 3 次进程重复；energy_distribution/moderate 另有两个不同轨道的单元。后者不是同一策略的两次重复，不能合并。全部 47 个计划配置的完成状态均保留。TPC-H 的正式数据尚未完成，未将 discovery 或旧实验结果混入。

## 当前结论

21 个完整配置中，Probability 相对 Off 更快 4 项、更慢 17 项；相对 Always 更快 16 项、更慢 5 项。JDrive 相对 Off 耗时降低约 71.03%。已完成的 16 个 Deep 配置均仍慢于 Off；Assembly moderate 的退化最大，约 26.90%。这些是描述性比较，不是显著性或总体推断。

本包使用 190 个 whole-policy 进程的已保存摘要。另有 127 个准确性采集进程，但**需求/服务概率校准、成本预测误差和随机实验分析尚未完成**，本报告不据性能变化推断模型准确性。

## 统计口径与限制

- Jac runtime 在本机，PostgreSQL 在 clarity1；同一配置采用固定 fixture，独立重启 runtime/model 进程。三次进程重复不是三次独立数据集抽样。
- 每个进程先计算 8 个完整评估工作流的 HTTP 总耗时均值，再对三个进程均值取算术平均。Deep 工作流包含三个 HTTP 调用，先求和。
- 冷启动、训练、评估分开；重复向量和不利结果均保留。未完成的末尾配置仅作描述，主统计量和比较百分比为空。
- 实验因存储资源保护停止，样本按执行顺序不完整。失败和被替代的数据未混入；没有为本报告重新运行实验。
- 测量包含观测开销；不声称 CPU、网络或单次 prefetch 的因果收益。旧本地数据库实验的中位数口径未与本次数据混合。

## 代码与离线重建

SQLBlock 实现在 `Gorgeous-Patrick/jaseci` 的 `feat/ttg-profile-cost-model` 分支，提交 `efbe00884a65bac9e5b476ee423323bfd4427991`。该提交将 Mixed 的三个确定性访问作为一个 finite block，保留 JDrive 的跨递归激活 tree block，并包含相关回归测试。

`input/table-export.json` 是冻结的衍生数据，`input/independent-performance-arithmetic.json` 是独立算术复核。63 个主统计点一致。`source/` 保存实际报告生成源码；从本目录运行：

```sh
python3 verify.py
python3 source/build_partial_report.py \
  --export input/table-export.json \
  --export-sha bfb41195806da35f9839a8efa684e94f9d98175d80c08201312b5deb88d8a724 \
  --independent input/independent-performance-arithmetic.json \
  --output /dev/shm/ttg-partial-report-rebuild
```

输出目录必须不存在。重建需要 Python、Matplotlib、Pillow 和 `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc`；这里只重建展示，不启动数据库或基准。`partial_performance_export.py` 是原始工作区摘要导出器，需要未随包分发的原始摘要，不是独立基准启动器。

`package-manifest.json` 校验包内静态文件；原始 delivery/review 清单保持不变，其中绝对路径仅作来源记录。原始 SQL/observer 账本、数据库、凭据、SSH 私钥和运行缓存均不在此包内。无法仅凭本包重做原始采集或声称已复核全部底层证据。
