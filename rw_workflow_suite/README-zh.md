# 独立 R/W workflow 变体（暂用名称）

这里的 `jdrive_rw` 和 `openfga_rw` 是两个新应用，不覆盖、不更名原只读应用。正式名称待后续决定。源代码引用和哈希位于各自的 `source-lineage.json`。

## JDrive RW

`FolderTrashWorkflow(target_id, new_trashed)` 执行完整可见目录遍历 → 通过原生 Jac 对象赋值修改目标 Folder.trashed → 用新的 VisibleFolderTree walker 再次遍历。保留完整 name/id/depth/path 输出，并保留原 reader 的 report 行为。驱动比较 wrapper 的 `result`，不依赖 HTTP report 的条数。

采用已有固定 255 Folder 二叉树，保留原本的两个 trashed 根和字段大小。第一次读有193个可见目录；将 folder:1 标记为 trashed 后必须连同其可见后代一起消失。原读取声明与方法逐段原样复制自当前 JDrive 源码，仅省略与本变体无关的文件上传等端点。没有修改原 app。

## OpenFGA RW

`GrantValidityWorkflow(target_id, new_expires, user="bob", now=100, max_depth=32)` 执行原授权检查 → 修改一个 DirectGrant.expires → 用新的 PermissionVisit 再检查。新 walker 使用新的请求级 grant/tuple caches；原始共享结构、循环路径检查、条件判断、串行 DFS 和提前终止保持不变。

采用已有 moderate 63-object 主结构及共享/循环组。唯一有效 bob 授权在 obj:62，expires 从200改为50，固定 now=100，因此结果从允许变为拒绝。这是**授权有效期更新**，不是删除授权边；不声称已测试关系删除、多路径有效授权撤销、跨客户端并发更新或完整 Go OpenFGA executor。

## 小测试约定

- 一个 timed workflow 包含读取、写入、再次读取和最终提交；具体驱动计时边界在实验报告说明。
- 每次测量前使用独立 context 恢复初始字段，恢复操作在主时间之外且单独记录。
- 写后读取在同一 Session 中必须看到自己的写入，不手动清缓存，不改生产预取策略；原生写入触发运行时现有失效机制。
- 独立 Python oracle：JDrive 由边构建 FIFO 路径并排序；OpenFGA 用固定点授权计算。`expected_nodes` 用于比对提交后的所有对象字段；驱动还应校验全部边和所有权。
- 3个纯 oracle 测试通过不等于 native 或性能通过。实际运行证据由新的独立实验目录保存。

API：`fixtures.specification(app)`、`fixtures.expected(spec,mapping)`、`fixtures.expected_nodes(spec,after=True/False)`。只有两个新 app，不修改旧 GB 实验暂停状态。

纯测试：

```bash
python3 -B -m unittest discover -s jaseci_external_tools/rw_workflow_suite -p test_fixtures.py -v
```
