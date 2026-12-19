## OpenFGA · 固定模型下的单次权限检查

**建议 D。** 请求的核心问题是真实的，但程序把 OpenFGA 中常可并行的判断串行化，并把已随元组返回的目标键变成单独的图查询。不能用这项结果推断运行 OpenFGA 所需的数据库往返。

### 从 Check 到存储

**Source-confirmed。** 以 openfga/openfga@d6e52d4f6b0fa0626bb479ed1ed38e6fdfac65d1 的 Go v1 resolver 和 PostgreSQL 适配器为参照。pkg/server/check.go:37–79,164–202 的 Server.Check 校验请求及 API 访问权，解析授权模型，配置读取并发和缓存。还存在按 store 特性开关选择的 weighted graph v2，失败可按错误类型回退，本节不将两种实现混合。pkg/server/commands/check_command.go:102–150 校验元组、上下文与一致性，安装请求存储包装器，调 ResolveCheck。pkg/storage/storagewrappers/request.go:46–92 和 combinedtuplereader.go:71–110,140–165 表明上下文关系可能补充或直接回答查询。

internal/graph/check.go:413–485,1042–1074 检查深度、路径、关系和类型可达性，再解释授权模型的 rewrite。对于本例声明的 OR 模型，用户直接命中、用户集成员以及 parent 上的 viewer 是不同候选。对象、关系、请求用户和模型足够决定可启动的查找，未必先要知道直接查询失败。checkDirect:800–837 与 union:160–217 允许多个 handler 在限界池中执行，成功即返回并取消；错误有机会被其他成功分支覆盖。checkTTU:881–917 查当前对象的 tupleset，应用合法性和条件过滤。普通路径 default_resolver.go:96–127,159–190 解析元组内的目标和计算关系后再分派，目标自身的授权事实仍需进一步解析。

assets/migrations/postgres/001_initialize_schema.sql:2–16 的 tuple 按 store、对象类型和 ID、关系、_user 组成主键，分建用户及用户集部分索引。pkg/storage/postgres/postgres.go:658–722 用 QueryRow 精确查直接元组，:369–408,726–781 的关系和用户集读取已投影 _user 和条件。pkg/storage/sqlcommon/sqlcommon.go:510–557,674–686 中迭代器首次需要行时才取缓冲，后续可扫描已有结果。查询次数不能等同于 dispatch 数或 Next 次数。check.go:676–789,919–970 有按类型判定和规划选择，weight_two_resolver.go:51–117,263–280 与 recursive_resolver.go:82–136,286–331 包含反向集合求交或分层并行。postgres.go:785–829 可按一组用户和候选对象过滤。没有核实具体 DSL、成本状态和后端，不能断言本例必选快速路径。

pkg/server/config/config.go:25–26,43–48,93,869–871,944–958 默认深度 25、宽度 10，Check 结果缓存、迭代器缓存、共享迭代器均默认关闭。internal/graph/cached_resolver.go:143–206 存在高一致性跳过读缓存、环结果不保存等逻辑。不能把这些可选缓存写成生产环境必定命中，也不能宣称本移植删去了默认启用的三级缓存。

### Jac Off 与可核查的偏差

**Source-confirmed。** fixtures.py:4–26 构造 255 个层级对象、两个组、三个直接授权、384 个元组。树由文档指向两个父文件夹，沿 parent 方向二叉展开；128 个末端都指向一个共享组，两个组互指。主体、当前时间 100、深度 32 固定。对象种类和 member/parent 在 oracle.py:4–20 做夹具约束。PermissionCheck 启动 PermissionVisit，入口处弹出匹配的路径上下文。按对象缓存包含空列表在内的 grant 和 tuple 查询，时间条件通过且授权即 disengage；否则按 position 排序、队首插入 visit。元组时间有效再单查 TupleTarget，要求恰好一个目标。未缓存每个对象的授权判决。固定用户、每类对象只有一条有效计算关系时，按对象查路径足够；换多关系模型则不成立。prepare.py:22–36 对比的是 oracle.py:22–32 的有效授权最小不动点，检查允许位及类型。该 oracle 不验证错误优先级、取消或查询轨迹，也未与上游服务器逐请求对跑。

**Dynamically verified（对已存轨迹复核）。** Full19 的 results-s4/graph/input.jsonl.gz 选 app=openfga_check，按 events 的操作序号与末列源码行分组。逻辑读取与 app/server.jac 第 28、40、56 行的对应为

| 请求顺序及预期 allowed | HasGrant | HasUserset | TupleTarget |
|---|---:|---:|---:|
| direct 真 | 1 | 0 | 0 |
| deep 真 | 257 | 256 | 635 |
| deny 假 | 257 | 257 | 638 |
| expired 假 | 257 | 257 | 638 |

**Inferred。** 1911 / 3453 = 55.34% 的逻辑读取是把已有关联的元组再解引用到对象。它们仍可命中缓存，不能换算成 1911 条额外 SQL。共享组反复进入时两个查询列表可复用，但缓存元组的下游路径仍被执行。Go 可从元组构造下个 key，原本真正的跨层依赖与 Jac 新增的一层关系应分开报告。固定排序把深层成功置于最右叶，另两次为拒绝和过期，三次都接近遍历全体。该分布会改变展开机会、估计和预取浪费；缺少生产授权分布及保留原执行计划的对照，无法量化相对加速偏差。

| 维度 | 评级 | 证据 |
|---|---|---|
| Business logic fidelity | Moderate | 固定 OR 闭包与允许位可复核，模型解释及一般条件被收窄 |
| Control-flow fidelity | Low | 并发 OR 变固定 DFS，错误与取消不同 |
| Data-dependency fidelity | Low | 父关系保留，新增逐元组目标关系和先查失败门控 |
| Database access fidelity | Low | 元组行中的目的键改成额外关系读取，查找与缓存粒度不同 |
| Optimization opportunity fidelity | Low | 单独目标跳和串行顺序增加可跨越的边，省略可选反向求交 |

**核查清单。** 已查入口、条件、终止、元组投影、缓存默认值、可选计划、夹具及逻辑轨迹。Unknown 为是否有等价的已部署授权模型、实际 resolver、实际 SQL 与缓存命中。若要保留“忠实复刻上游读取”的主张，先让元组携带可直接 dispatch 的目标键，保留到下一授权事实的真实依赖；在同一模型和用户上比较结果与访问分解，另设直接、早中晚成功和拒绝混合，按受影响指标重测该项。
