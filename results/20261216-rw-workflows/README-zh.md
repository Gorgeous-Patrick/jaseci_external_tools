# 独立 R/W 变体短测（2026-12-16）

原 JDrive/OpenFGA、生产编译器及运行时未修改。新增应用在仓库 `rw_workflow_suite/`，暂用名 jdrive_rw / openfga_rw。

- [中文结果报告](evidence/delivery-v1/REPORT-zh.md)
- [汇总 CSV](evidence/delivery-v1/summary.csv)、[逐进程](evidence/delivery-v1/processes.csv)、[全部逐次结果](evidence/delivery-v1/requests.csv)
- [OpenFGA 等待点诊断](evidence/diagnosis-openfga-v1/REPORT-zh.md)：发现条件 SQLRegion 未登记等待点的接入缺口；本提交只有诊断，没有修复或策略更改。
- [原始主实验索引](evidence/main-v1/index.json)：18进程、90workflow全部业务/物理校验通过、源码一致、专用PG停止。
- 两轮6单元pilot保留，不混入主结果。未删除不利样本。

主计时为完整原生 read→write→read→drain→commit→close，**没有HTTP层**。clarity3运行、clarity1专用PostgreSQL18.6直连55436，Base/Adaptive等待开关启用。每配置3进程，每进程1cold+1warm+3eval；均值先按进程求再等权平均。OpenFGA波动大，不能将均值差当作固定策略惩罚。

## 包含与未包含

本包保留全部公开result.json/native.log/started.json/stopped.json、实际app/bench源码、每阶段source-before及源码副本、派生表、分析脚本和源码绑定。`PACKAGING-MANIFEST.json`为原工作区路径到包内路径和SHA映射，历史JSON内绝对路径原样保留，不伪装成可移植相对路径。

不含数据库密码、private-connection.json、owner credentials、生成的编译缓存或数据库物理目录。没有改动/恢复已暂停的GB实验，也没有修改paper repo。

## 复现方式

代码按现有workspace布局运行：将harness复制到workspace的reproduction/visitweave-rw-small-20261216，保留本仓库在workspace/jaseci_external_tools。原始fixture helper副本在evidence/main-v1/source/reproduction/ttg-sqlblock-performance-20261203/jdrive_fixture.py，需恢复该路径。

运行时基线是Gorgeous-Patrick/jaseci的commit `3dceeed7f3b6be94f941a51d017447ab95cce758`；实际运行使用runtime-binding中计划、capacity-only.patch和2305文件SHA绑定的runtime-large快照。复现前需按目标机器路径准备该快照、Python3.14 free-threaded launcher及独立PostgreSQL18.6，不应仅凭当前branch推断运行时一致。

现有受控环境命令：

```bash
python3 -B reproduction/visitweave-rw-small-20261216/run.py --stage pilot --attempt NEW_ID
python3 -B reproduction/visitweave-rw-small-20261216/run.py --stage main --attempt NEW_ID
```

需要自己的SSH pinned host key与新数据库凭据；脚本创建专用owner和新DB，不使用共享/GB数据库。分析analyze.py/explain.py当前明确绑定main-v1和delivery-v1；离线复算时将包内evidence恢复到原测量目录或显式修改路径，并使用新输出目录，不能覆盖历史结果。源代码、全部输入和统计公式均保留。该包不声称在任意新机器上无需配置即可运行。
