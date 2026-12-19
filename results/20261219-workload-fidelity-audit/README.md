# VisitWeave 工作负载移植保真度审查 · Full19

[中文报告](REPORT-zh.md) · [重要发现](FINDINGS.md) · [逐项 CSV](FIDELITY_MATRIX.csv) · [上游代码与提交](SOURCE_MAP-GitHub.md) · [英文建议](PAPER-TEXT.md) · [核查清单](CHECKLIST.md)

本目录保存 2026-12-19 审查快照，包括 8 项应用的 94 份逐项判定、部署代码、冻结期望值、离线测试和已归档测量的派生记录。未变更实验输入、运行时或论文。没有部署八个上游服务。文中上游数据库物理行为的未决项保留为未知。

运行 `sha256sum -c SHA256SUMS` 可离线核对本目录。六个原交付文件与 evidence/verification.json 中的哈希一致。SOURCE_MAP.md 保留原工作区相对路径，网页阅读请使用 [GitHub 链接版](SOURCE_MAP-GitHub.md)。

## 原工作区复核

在保留原实验记录的工作区根目录 W 下，把此目录复制为一个新的 W/workload-fidelity-audit 目录。不要覆盖已有原件。tools 中的分析程序按这个层次定位 W/jaseci_external_tools、W/project-notes 和相邻的 TTG-VLDB。仅有本仓库时可阅读报告、逐项映射和证据，不能重建全部宿主机历史数据。

为避免重复分发上游源码，保留 evidence/source-files.csv 中的固定 GitHub 路径、SHA256 以及精简到所用文件的 Git 树条目。需要本地源码时，在审查副本中执行 `python3 -B tools/fetch_sources.py`，只下载缺失的官方固定版本文件并校验。随后可按主报告末尾的复核命令执行。仅对原数据做离线核对，无需启动数据库。首次定位脚本 map.py 不需要重跑。
