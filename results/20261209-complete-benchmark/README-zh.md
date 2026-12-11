# Dec9 完整实验与模型诊断

[中文报告](delivery/ttg-complete-benchmark-20261209/REPORT-zh.md) · [方法](delivery/ttg-keycloak-base-diagnosis-20261209/METHODS-zh.md)

16case主性能144进程（含明确兼容性证明的历史复用）、动态workflow计数、三应用9进程次数预测与27进程固定skip开销均已完成。clarity1数据库，本机runtime；生产提交55e707b25。保留Base退化、全部重复和失败尝试。

本包补充此前20261208-visit-region-sanity，不重复宣称所有case新跑。SQLBlock计数是动态的，SQLRegion提交另计；严格intra基线保留单例回退。论文当前图使用TTG-VLDB已恢复的原样式，本包的研究报告图仅作原始分析交付，不替换论文版式。

reproduction是原workspace对应目录的源文件快照；脚本引用已存在的Dec3/Dec7/Dec8 harness、runtime启动器和远程owner配置。应按copy-manifest恢复到workspace原相对路径并使用原有依赖，不能声称此目录可独立启动远程实验。没有复制私有凭据；数据恢复SHA/归档引用保留于记录。原始数据库和大observer/SQL数据由原归档保存，本包是源码、报告、摘要、向量和计数证明。

没有在此版本实现报告建议的Base提交策略修复。
