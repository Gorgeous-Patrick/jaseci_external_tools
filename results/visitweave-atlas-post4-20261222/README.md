# Atlas 联合读取补测

[中文报告](REPORT-zh.md) · [前后对照与进程向量](comparison.csv) · [逐请求交换复核](requests.csv) · [相对 post4 的改动](merged.patch)

本目录保存 2026-12-22 的实验原型及工具。edge21 子目录的早期同机验证只用于追溯实现。主测采用 clarity3 与 clarity1 的 6.5 GB 数据库。所有 Atlas 组别均已重测。其余 967 份归档保持不变。

与同级 visitweave-full-post4-20261221、visitweave-postwrite-20261221 一起放回原工作区 reproduction 下，保留目录名。采集依赖历史输入、数据库、专用机器及运行时快照。source-e1.sha256 中的两个计划使用采集机的绝对路径。仅复核程序文件可在本目录执行以下命令，无需访问数据库。

~~~sh
awk '$2 !~ /^\// {print}' source-e1.sha256 | sha256sum -c -
~~~

论文仓库 evidence/current-large-db 包含主测、补充实验、审计清单和离线重建命令。offline 中的数据发布程序绑定原工作区和特定的论文交付版本，仅作过程留档。
