# TTG external research tools

Updated: 2026-12-15.

## 当前新增要求（2026-12-15）

完整实验新增外部系统数据库时间对照：所有原版 Reformulator 成功生成、可运行且通过等价校验的 app 都纳入，代码未改写也纳入。五组为 Sequelize、Reformulator、Jac Off、VisitWeave Base-wait、Adaptive-wait；同时测 PostgreSQL 端累计处理与客户端协议区间，并保留 HTTP、实际等待/重复读取、SQL/交换及后台成本。详见[完整实验定义](ttg-complete-experiment-20261207.md)文末。当前定义已登记，Dec15 JDrive/ERPNext 短测不是新增全范围正式完成证明。

另建立平行的[扩展性实验记录](visitweave-scalability-experiment.md)，仅部分应用；用户将继续提供具体设计，目前不预设矩阵、不启动。可提交定义副本位于 `jaseci_external_tools/results/20261215-experiment-definition/`；不修改 paper repo。

## 当前新增要求（2026-12-09）

ERPNext operating-cost rollup 与 OpenFGA fixed-model Check 已由用户确认为适合应用，保留旧失败及 Base 退化，不自动替换已有应用。完整定义新增 **OpenMRS concept-set / Keycloak attribute inheritance / OpenFGA** 的 Adaptive cost model 专项：实际反馈前的期望 visit/call 次数与原生观测配对、单页三应用预测图、独立固定动作模型开销对照。次数误差与概率校准严格分开；这不是旧 admission 模型的准确率实验。

要求和完成条件见[完整实验定义文末](ttg-complete-experiment-20261207.md#adaptive-cost-model-专项实验2026-12-09新增必需项)。当前仅更新定义，未启动新采集；原两张全应用主图继续保留。版本管理副本为 `jaseci_external_tools/results/20261209-experiment-definition/`，不编辑 paper repo。

## 当前研究记录与完整实验定义（2026-12-07）

用户指定本 `project-notes/` 为研究记录点；不要管理 paper repo 中其他人的正文、图表或提交。版本管理副本位于 `jaseci_external_tools/results/20261207-experiment-definition/`。

[完整实验定义与两图](ttg-complete-experiment-20261207.md)：clarity1 DB、本机 runtime、所有适合 app 的 Off/Base/Adaptive；第一图是同 workload 的原生逻辑 Access / 严格过程内组 / 跨过程 SQLBlock 动态组数，第二图是 HTTP E2E。已完成153个性能单元与34个独立计数workflow；最终交付见 `measurements/ttg-complete-experiment-20261207/delivery-v1/README-zh.md`。JDrive 为用户自编；OpenMRS concept-set 与 Keycloak attributes 标为适合，不扩展到 composite roles。保留失败/未测/变慢结果。

本轮记录提交并推送为 `4f35f7a2`（2026-12-07），远端 `origin/feat/ttg-sqlregion-visit-expectation` 推送成功。范围仅实验定义及两项适合应用标记/README；paper repo 未提交或推送。

当前实验仓库工作分支为 `feat/ttg-sqlregion-visit-expectation`。下文旧日期的 HEAD、active/pending 状态均是历史记录，不能替代当前 git 或实验收据。

## 2026-12-07 完整结果提交

Runtime `jac-ttg` 提交 `f95b54626`：递归 helper 证书、原生调用预测与完整行验证；本次5+14+7项测试通过。External tools 提交 `aa371781`：`results/20261207-complete-experiment/` 保存153性能单元、34个选定计数workflow的两图/CSV/证明包、方法与OFBiz/Odoo源码计数诊断。两个提交均推送到 `origin/feat/ttg-sqlregion-visit-expectation`。paper repo未改；原有remote_downloads、sweep_tool、LittleX未提交改动保留。

## Latest RecipePantry experiment checkpoint (2026-12-02)

Committed locally on `new-main`: `2113dff4`, "Record RecipePantry prefetch
overhead and setup-removal experiments". Subsequently pushed at the user's
request; `origin/new-main` and local HEAD both match
`2113dff4358899adfce68fa2862f820e95beac11`.
Package: `jaseci_external_tools/results/20261202-recipe-prefetch-overhead/`.
It preserves three separate studies, 44 accepted 19-request workflows, selected
sealed SQL/HTTP evidence, source scripts, runtime patches and full result vectors.
Package verifier passed 157 files and 1,360 archive members. Metadata copies were
losslessly compressed; original workspace evidence remains intact.

Fresh same-window n=5 HTTP medians: Off 203.270427 ms, current Conservative
214.232947 ms, four-command removal 215.421847 ms. SQL SENT 364/828/618;
send-to-Ready exchanges 364/485/478. Off range 190.665808–282.479322 ms retained.
The earlier two-way and observation-cost rounds remain separate, not pooled.
Removal retains BEGIN but omits lock timeout, explicit READ ONLY, snapshot import
and PID SELECT; it does not preserve the foreground snapshot under concurrent
writes. Production `jac-ttg` remains clean at `f4d819c52500ddae4df853d97c948bb0b048a178`.
No database, server or benchmark jobs remain. Existing remote_downloads,
sweep_tool and LittleX script changes were excluded from the commit.

## Active application-suite expansion (2026-10-29)

The independent Herdr `ttg-app-suite` Codex agent is adapting the original four
before adding 26 distinct complete applications. Target: 30 entries, comprising
one LinkedList microbenchmark and 29 full applications. Detailed candidate
coverage, acceptance gates, English-only artifact requirements and stage evidence
are maintained in [ttg-app-suite.md](ttg-app-suite.md). New code belongs under
`app_suite/` on `new-main`. Final correctness acceptance is **30/30: one microbenchmark and 29 full
applications**. All60 none+ttg cases passed native/browser/restart gates with
current backend/UI/oracle/English evidence and pinned-runtime integrity;58 real
browser workflows had zero page errors. Sources are frozen, owned services
stopped, and the quiet window is open for main-authorized120 four-policy
correctness preflight. Formal performance timing remains unreleased. The
performance worker owns instrumentation/runtime5f94eb62d and final source freeze.
Detailed sources, coverage, evidence and limits:
[ttg-app-suite.md](ttg-app-suite.md). The36 logical datasets remain a separate
native seed/scale replay obligation. No external-tools push was made.
Durable evidence: [suite checkpoint](measurements/ttg-app-suite-20261029/SUITE-STATUS.md),
[original-four report](measurements/ttg-app-suite-20261029/REPORT.md).

## Repository

- Location: `/home/baichuan/jaseci/jaseci_external_tools`.
- Origin: `git@github.com:Gorgeous-Patrick/jaseci_external_tools.git`.
- Default branch: `master`; active working branch: `new-main` (tracking origin/new-main).
- Current HEAD: `2113dff4` — `Record RecipePantry prefetch overhead and setup-removal experiments` (2026-12-02).
- Initial master clone checkpoint: `5fe7045c` — `new image` (2026-05-10).
- Cloned with Git LFS checkout; working tree clean at inspection.
- User identifies this repository as external code used for TTG research.
- Companion implementation checkout: `../jac-ttg`, summarized in [jac-ttg.md](jac-ttg.md).

## User-confirmed four-app suite

The user explicitly confirmed the suite as **LinkedList, LittleX, Jacord, JDrive**.
This supersedes the earlier inference that the fourth app was JSearch.

- LinkedList: external-tools `linked_list/`.
- LittleX: newer runner uses `littlex5/`; master has earlier littlex1–4 variants.
- Jacord: `git@github.com:Gorgeous-Patrick/Jacord.git`, cloned at
  `/home/baichuan/jaseci/Jacord`; see [jacord.md](jacord.md).
- JDrive: `git@github.com:Gorgeous-Patrick/JDrive.git`, cloned at
  `/home/baichuan/jaseci/JDrive`; see [jdrive.md](jdrive.md).

External-tools `origin/new-main` is checkpoint `d2139812` (2026-09-10).
Its sweep_tool includes manifests/adapters for JDrive as well as JSearch and other
apps. Its README's Python-runner list mentions JSearch; that list does not define
the user's selected four-app evaluation suite. Master fraud_detect is another
older workload. The external-tools checkout is now on new-main for the session-script task.

## Initial source inventory

| Location | Observed contents |
|---|---|
| `linked_list/` | Item/Next graph; Traverse, Sum and Find walkers; sweep and profiling scripts/results. |
| `littlex1/` | Profile/Follow workload; visits immediate followed profiles. |
| `littlex2/` | Profile/Tweet workload; own posts and Follow→Post visits; graph-generation parameters. |
| `littlex3/` | Similar feed workload with edge-list input. |
| `littlex4/` | Repeated Follow/Post traversal with a visited-node budget; sweeps and profiling artifacts. |
| `fraud_detect/` | Account/Transaction graph with FraudDetector walker and setup helper. |
| `scripts/` | CLI/HTTP sweeps, Redis/MongoDB launch scripts and per-request server-restart stress runs, saved results. |
| `new/`, `old/` | Historical cache statistics, walker trace and timer JSON files. Labels alone do not establish revisions. |
| Root plotting scripts | Cache, timing, visit and TTG visualizations with existing images and JSON data. |
| `jactastic/` | Tracked `.jac` generated/cache artifacts; no application source outside `.jac` found in initial inspection. |

No README or AGENTS.md was found in the tracked files. The initial inspection read
source and script excerpts only; applications and historical benchmark scripts
have not been run. Some scripts restart services and expect environment variables
such as JAC_NODE_NUM/JAC_EDGE_NUM/JAC_PREFETCH. Check script setup and runtime
compatibility with the current Jac/TTG checkout before reproduction. Existing
results must be tied to their original configuration and revisions before use.

## User-session simulation and profiling proposal

User asked how to simulate normal LittleX use and profile workflows. Inspected
new-main littlex5/frontend.impl.jac, server.jac, ai_bootstrap/api_client.py and
user_sim.py, plus sweep_tool prefetch_exp adapter/runner. Frontend loadData calls
setup_profile→load_feed→get_profile→get_all_profiles→get_trending. Like refreshes
feed/profile; follow refreshes profile/feed; create_tweet refreshes feed/profile/
trending. Existing LittleX adapter targets a single load_feed request. _run_trial
clears runtime cache, starts server, posts one request, then stops server.

Proposed next step (not implemented): trace-driven HTTP session replay matching
frontend action/request chains; resolve tweet/profile IDs from earlier responses;
retain server/session caches throughout each session; restore initial DB snapshot
at session boundary for none/TTG comparisons, including identical writes. Start
with a deterministic single-user scenario, then varied users/concurrency. Without
production traces, label chosen behavior mix as synthetic. Generate content before
timing; existing AI bootstrap is for seeded content rather than timed inference.

Correlate session_id/action_id/request_id across HTTP, walker, TTG background work
and DB calls. Existing JAC_PROFILE_DIR/JAC_PROFILE_CSV/access_log can be reused.
Per-request DB-call time requires precise driver-boundary instrumentation; record
query counts, demand/prefetch classification, completion times, returned rows and
cache/late-unused prefetch counts. Profiled stages overlap; use a timeline and
critical-path wall time, not a sum of parallel durations. Separate low-overhead
latency runs from detailed function profiling. No workflow experiment has been run.

## Prepared LittleX session runner (2026-10-26)

Implemented on new-main (uncommitted):
- scripts/littlex_session.py: Python3.10+ stdlib-only HTTP client; one persistent
  connection, existing-account login, home→toggle_like→search→follow→post→refresh.
  Seven actions/18 requests match the no-channel frontend path. Response IDs
  select targets deterministically; selection.json can be reused after restoring
  the same starting snapshot. Checks refreshed like/follow/post state and fails
  early on invalid data or server errors. Think time is separately recorded.
- scripts/README_littlex_session.md: prerequisites, commands, metrics boundaries,
  policy-label semantics, whole-session snapshot reset, existing profiler options.
- scripts/tests/test_littlex_session.py:10 passing stdlib unittest HTTP fixture
  integration cases covering sequence/connection/IDs/writes/errors/redaction and
  raw server-file capture. Dry-run/help and py_compile also passed.
- sweep_tool/README.md links the standalone runner.

Outputs default to unique /tmp/littlex-sessions folders: manifest, requests/actions
JSONL, summary, selection. Password/token fields are redacted. Client HTTP timing
ends after full response read and before JSON decoding; action timing includes
validation/recording; session timing includes think time. DB-call duration/count
are explicitly null pending server driver instrumentation. IDs are sent in HTTP
headers; runtime/worker propagation requires server support. Optional profile CSV
and access-log paths capture appended bytes with file offsets/snapshot times in
.delta files. Files missing/rotated are reported; overlapping background/user
activity and post-window completion limit attribution. No actual LittleX backend
was started and no real application timing claims were made.

Branch switch used GIT_LFS_SKIP_SMUDGE=1 to avoid fetching historical datasets.
Checkout itself reported four existing malformed-LFS/nonpointer archive files
under remote_downloads/clarity1_selep_20260904 as modified: contents.txt and three
selep_sidecar ready files under jacord/linked_list/littlex5 logs. They were not
edited; exclude them from future staging. No benchmark data/archives were changed.


## 2026-10-26 real LittleX session measurement

Completed eight alternating TTG/no-TTG pairs on an isolated 3-user, 4-post snapshot. Median cumulative HTTP time: 372.518 ms disabled, 555.153 ms enabled (+49.03%). All 18-request sessions passed. Separate SQL diagnostic: 302 calls/144.630 ms disabled, 301 calls/294.138 ms enabled. Fixed an empty TTG visit-plan failure; changes remain local. Evidence and full scope: [report](measurements/littlex-session-smoke-20261026/REPORT.md).

## 2026-10-29 four-application workload corpus

User confirmed dataset means fixed-seed graphs, ordered user actions, logical
correctness expectations and profiling experiment configuration; cover LinkedList,
LittleX, Jacord and JDrive first, then extend.

Implemented under `jaseci_external_tools/datasets/ttg/`: stdlib generator, reference
interpreter, integrity validator, eight tests, protocol config and README.
Checked-in-sized smoke data lives in `data/smoke`. Three scales and seeds 42/43/44
produce 36 application datasets under `reproduction/ttg-datasets/`; `index.json`
records exact paths and counts. All 36 passed logical replay. Every manifest
includes generator/source hashes, source commits/dirty status and artifact hashes.

Per-session operation counts: LinkedList 6, LittleX 8, Jacord 4, JDrive 7.
This is a synthetic logical corpus. Native authenticated application import,
walker replay and profiling are pending; manifests explicitly record both native
stages as pending. No performance data was produced by this corpus-generation
step. File nodes carry logical blob keys; native importer must provision storage.

Candidate additions: existing fraud-detection app for alternating types and early
termination; approval workflow for cross-ability computed branch decisions; issue
tracker for shared targets and permissions. Detailed contracts and measurement
boundaries are documented in `datasets/ttg/README.md`. Changes remain local.

## 2026-10-29 Herdr full-stack application expansion

User requested expansion to 30 total workloads, including the original four;
new applications must have complete frontend/backend flows like LittleX/Jacord.
Delegated to independent Herdr Codex agent `ttg-app-suite`, pane `w8:p6`
(current main pane `w8:p1`; inherited `w7:p1` is stale). Internal collaboration
agent was interrupted after user clarified Herdr. Detailed ongoing progress
is assigned to `project-notes/ttg-app-suite.md`. Native execution validation,
seeded workflows and frontend interaction evidence are required per app;
LinkedList remains explicitly categorized as a microbenchmark. No new apps
are claimed complete at delegation.

### Language and intended audience

All application UI, seeded/demo content, code comments, documentation and
validation reports must be in English, suitable for advisor review. This applies
to the new applications and the integration artifacts for the original suite.
User confirmed this requirement on 2026-10-29; sent to Herdr agent ttg-app-suite.
