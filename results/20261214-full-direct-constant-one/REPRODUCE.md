# 复现说明

仓库的JSON文件遵循已有Git LFS规则。克隆后先在仓库根运行 `git lfs install` 和 `git lfs pull --include="results/20261214-full-direct-constant-one/**"`，不要把LFS指针当JSON数据。

本目录是已完成实验的公共交付，先读 [中文报告](REPORT-zh.md) 和 [最终校验](FINAL-VALIDATION.json)。原始唯一归档保留在实验机，不包含在此 Git 交付；`RAW-ARCHIVE-INDEX.json` 给出全部372份的路径、大小、SHA和summary member。总计约1.204GB。凭据不包含在任何公共包中。

## 只重建图（不需要 Jac、DB、Reformulator）

需要 Python、matplotlib 和其标准依赖。2026-12-14原绘图函数保留；数据来自当前目录，不依赖旧 paper repo。

```bash
cd <本交付目录>
MPLCONFIGDIR=/tmp/visitweave-paper-mpl python3 -B scripts/rebuild_current_four_figures.py
# 可另外从SQL形状重新自动分类；输出必须选一个新目录。
MPLCONFIGDIR=/tmp/visitweave-paper-mpl python3 -B scripts/plot_database_exchanges.py \
  --input evidence/current-database-exchanges.jsonl.gz --output reclassified-new
```

原生逻辑 Access、dynamic block、SQL SENT 和 PostgreSQL协议交换分别记录，不互相替代。交换图的10个Deep Reformulator N/A由语义失败证据决定；图中没有这些组的0值。历史JS计数的每柱批次保留，未混入当前Jac延迟。

## 保存的源码

`reproduction-source.tar.gz` 经全成员独立SHA读回，内容以 jaseci workspace 为相对根，见 `reproduction-source-manifest.json`。包含本次冻结源码、必要历史 harness/mapper、所有本次新工具及版本化失败实现；它不会执行任何文件。先解到新的空目录审阅，不覆盖现有仓库。

额外目录 `external-tool-sources/` 是在 `/run/user/1007/...` 使用的原Reformulator QL/TypeScript/编译JS的精确副本；其原路径在manifest中。外部工具的安装脚本、源archive及lockfiles见 `toolchain-reproduction/`。只有固定下载的Bun二进制未重复打包（两个99MB副本的SHA/大小单独列出）；按原依赖安装过程取得，不能用不同二进制冒充源冻结一致。

`verification-metadata.tar.gz` 保存冻结计划、停止/退出证据、全cell索引、archive成员清单/journal及计数修复证明；同样以本轮 evidence 根为相对路径。图的portable输入都在 `evidence/`。历史JS兼容性引用与当前原始归档尚依赖原机器路径，不能声称只有一个CSV就完成全部原始实验复核。

运行时commit `3dceeed7f3b6be94f941a51d017447ab95cce758`（jac-ttg，branch `feat/ttg-sqlregion-visit-expectation`）。JDrive commit `5a1280d`。DSpace来源/迁移函数/限制/许可证在新app的 `README.md`、`provenance.json`、`upstream/`。

## 原生阶段命令（历史执行记录，不要覆盖运行）

以下是本轮执行入口。**现有计划包含已存在的专用owner、端口、数据库和输出；不要直接对它们重新运行采集。** 复现实验必须新namespace/new owner、独立容量检查、重新冻结绝对路径，保留相同代码、fixture、模式和计数。不要重启共享/旧owner的数据库。

```bash
# 在 /home/baichuan/jaseci 执行时使用的变量
E=project-notes/measurements/visitweave-full-direct-20261214
F=reproduction/visitweave-full-figures-20261214
H=reproduction/visitweave-full-direct-20261214
X=reproduction/visitweave-dspace-external-20261214
G=reproduction/visitweave-full-diagnosis-20261214

# 主E2E（实际288cells，控制器68108，exit0）
python3 -B "$H/run_suite.py" --plan "$E/plan-v1/plan.json"
# 独立counts/prediction（实际60cells，session40932，exit0）
python3 -B "$F/run.py" --plan "$E/supplement-plan-v1/plan.json"
# DSpace焦点协议及实际入口/argv见dspace-focus-session-v1、focus.py与冻结focus plan
# DSpace新外部组（实际8cells，session92902，exit0）
python3 -B "$X/run_external.py" --plan "$E/external-dspace-v1/plan.json"
```

本轮E2E和诊断没有重叠采集。full18主模型每进程warmup2，预测诊断和独立mostly_local焦点warmup16；不能把两类进程混作同一模型状态。新的native run不应直接复用旧派生SHA或接受证明。

## 已停止数据的分析命令

源码和对应plan包含全部受检输入引用。以下输出也必须为新目录；旧失败产物已保留。

```bash
# 总体独立校验和E2E提取/统计接口见 F/analysis/run.py --help
# 补充停止证明
python3 -B "$F/analysis/verify_supplement.py" \
  --plan "$E/supplement-plan-v1/plan.json" \
  --full-verification "$E/full-results-v1/verification.json" --output <NEW_VERIFY>
# 当前所有四Jac臂main的SQL形状与协议边界
python3 -B "$G/postprocess_v2.py" "$F/exchanges/extract.py" \
  --plan "$E/supplement-plan-v1/plan.json" --output <NEW_EXTRACT>
python3 -B "$G/postprocess_v2.py" "$F/exchanges/compose_v2.py" \
  --plan "$E/supplement-plan-v1/plan.json" --jac <NEW_EXTRACT> --output <NEW_COMPOSE>
# count：先用counts/postcapture/restore.py验证并恢复必要成员；
# ERPNext/Atlas用repair_tree_frames_v3.py；单成员memory路径用repair.py。
# Exact原输入仍是同一次捕获，无新的native执行。
python3 -B "$G/postprocess_v2.py" "$F/delivery/build_v2.py" \
  --plan "$E/supplement-plan-v1/plan.json" \
  --count-overrides "$E/count-overrides-final-v1.json" \
  --exchanges <NEW_COMPOSE> --output <NEW_DELIVERY>
```

`postprocess_v2.py` 只修改本轮停止后的派生输出预算，不修改冻结native代码；原128MiB触顶失败和新的512MiB预算都有记录。`compose_v2` 修复同一exclusive CSV重复写入，`export_observations_v2` 修复可选bytes引用检查，`verify_external_v2`只修复冷启动两次多SET调用的SQL计数验证。所有原版、失败、生成diff都保留。

## 环境实测与限制

- clarity3应用 / clarity1 PostgreSQL，直连55436；没有DB SSH隧道。
- Python3.14.6 free-threading build；Node18.20.8；Sequelize6.37.7；pg8.16.3；pg-protocol1.16.1。
- PostgreSQL专用binary路径 `~/.cache/jac/pg/dist/linux-amd64-18.6.0/bin`。固定shared_buffers64MB、max_connections30。
- VisitWeave一个prefetch worker；JS pool max2。并发一条业务HTTP，正常语言内部机制保留，不宣称每一瞬间语言连接数完全相等。
- C3为三次全新应用/model进程，固定fixture/seed，不是三份独立生产数据集；只报告描述性范围，不给伪精确置信区间。

本次打包第一次因原Reformulator工具源位于workspace之外而拒绝，未损坏输入；v2仅将已绑定的13个外部工具源放入明确的external-tool-sources前缀并重验SHA，失败tar留在原证据根。不是算法、数据或测量条件变更。
