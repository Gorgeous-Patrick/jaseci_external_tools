## 复核入口与剩余风险

从 W 工作目录执行以下命令。脚本只重写独立审查目录内的派生文件。依赖原工作区保留的本轮清单、夹具、协议分类与论文交付表，无需数据库、应用服务或网络。搬离原工作区时可直接查阅审查目录内冻结代码和 CSV，重建依赖原路径。不要重跑用于首次定位的 map.py。上游源文件为本地研究摘录，原许可及版权各归其项目。

~~~bash
cd workload-fidelity-audit
python3 -B tools/sources.py
python3 -B tools/check.py
python3 -B tools/protocol.py
python3 -B upstream/ERP/audit_arithmetic.py | diff -u upstream/ERP/arithmetic.json -
python3 -B ../reproduction/ttg-replacement-visit-20261207/test_visit_semantics.py -v
python3 -B tools/assemble.py
python3 -B tools/verify.py
~~~

**限制。** 核对历史派生轨迹与协议分类，没有从全部网络字节重新解析，也没有验证每个已加载对象的命中来源。上游固定源码能证实分支、字段和接口，不能证实部署时的 SQL 计划。没有真实用户流量、并发写入、权限矩阵、完整上游数据集或物理部署。这些空白均未按零处理。最终推荐针对论文论据的适用范围，不判断项目本身的性能或工程质量。
