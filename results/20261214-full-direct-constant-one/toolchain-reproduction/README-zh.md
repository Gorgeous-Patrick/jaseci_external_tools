# 原版 Reformulator 工具链

本目录记录 2026-12-11 的实际安装。没有修改静态分析查询或重写算法。

- artifact：`edf4bb3d88e6cac2acb133266667a5d5c067bd68`
- orm-refactoring：`3b3e0985879072e6f9b9d15ab542d6dc030b677e`
- reformulator-analysis：`0814180fc00794495f4027d2dd569cb199d9e28c`
- CodeQL CLI：2.3.4（官方 artifact 固定版本）
- CodeQL 查询库：v1.26.0，`a165d2e559d4dc6431da0546bda0ace9f16b5840`
- Node：18.20.8，npm：10.8.2

原 artifact 通过全局安装未固定版本的 TypeScript 构建。这里使用本地 TypeScript 4.7.4；`build-tool-only.patch` 只修改开发依赖。原始源码归档、最终依赖锁及构建日志均已保存。当前 Node 版本与 artifact 的安装脚本环境不完全相同，属于环境差异，不宣称逐字节重建原 Docker 镜像。转换器构建和 `--help` 实际 exit 0。

`manifest.json` 含所有版本、归档、SHA256 和固定 zip 校验值。CodeQL 源码仅稀疏检出 JavaScript 和 legacy-support；没有修改文件。老版 CLI 的查询库搜索路径必须直接指向 `javascript/ql/src` 和 `misc/legacy-support/javascript`，仅指定仓库根目录未解析出所需包，这次安装已核对实际解析结果。

## 复现

安装目录参数不得指向已有研究数据。下面的命令可在新目录运行；第三方下载需要网络。

```sh
bash install.sh /new/empty/tool-root
python3 -B analyze_transform.py --source /absolute/workload/source --output /new/analysis-output
```

`analyze_transform.py` 当前默认实际安装位置 `/run/user/1007/visitweave-reformulator-20261211`，可通过 `REFORMULATOR_TOOL_ROOT` 设置新位置。脚本先复制 before 和 generated，再执行原版 CodeQL 数据库提取、原查询、CSV 解码、原转换器。每阶段 argv、PID、UTC 起止、退出码、日志均记录；静态工具单阶段上限 900 秒只是挂起保护，不作为业务性能边界。失败目录保留，不会自动重试。

转换成功只说明工具执行成功；业务语义和数据库状态必须由独立 native 实验验证。`generated.diff` 记录生成代码，不由本脚本补写批量查询。
