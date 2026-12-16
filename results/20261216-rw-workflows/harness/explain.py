"""Compact observed mechanisms; no runtime or DB calls."""
import collections,hashlib,json,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];E=ROOT/'project-notes/measurements/visitweave-rw-small-20261216';D=E/'delivery-v1'
index=json.loads((E/'main-v1/index.json').read_text());assert index['passed'] and index['source_after_passed']
points=[]
for app in ('jdrive_rw','openfga_rw'):
 for mode in ('off','base','adaptive'):
  rows=[r for c in index['cells'] if c['app']==app and c['mode']==mode for r in json.loads(Path(c['result']).read_text())['results'] if r['phase']=='eval']
  bgs=[r['prefetch'].get('fusion',{}).get('background_sql',{}) for r in rows]
  points.append(dict(app=app,mode=mode,n_processes=3,n_eval_workflows=len(rows),phase_means_ms={k:statistics.mean(x[k] for x in rows) for k in ('workflow_ms','business_through_readwrite_ms','drain_ms','commit_ms','close_ms')},counter_histograms={k:dict(collections.Counter(bg.get(k,0) for bg in bgs)) for k in ('enqueued','stale','completed','published_paths','published_payloads','worker_errors','block_wait_count','conditional_base_native')}))
(D/'mechanism.json').write_text(json.dumps(points,indent=2))
p=D/'REPORT-zh.md';s=p.read_text();mark='## workload 与正确性'
text='''## 结果解释：明确事实与限制

- **JDrive RW 有明显的短测收益**：Base 1.70×、Adaptive 1.61×。两个优化模式各9个eval均 enqueued=1、published_paths=193、published_payloads=192、block_wait_count=1、worker_errors=0。优化覆盖写前读取；写后的正确结果是97个节点。两者的进程均值范围都低于 Off，本次证据一致。
- **OpenFGA RW 未显示可靠收益**：Base 均值低9.7%，但9个eval均未提交后台任务（conditional_base_native=1634）；不能将这个差异称为融合收益。Adaptive 均值高24.4%，9个eval均 enqueued=1、stale=1、published_paths/payloads=0、block_wait_count=0。即使开关为enabled，也只有匹配的可等待任务才触发实际等待；本场景未触发。后台工作未能发布供前台复用，写入又使旧任务失效，是明确的无收益工作。
- OpenFGA 三个进程均值波动很大：Off 897–1458ms，Base 911–1582ms，Adaptive 1129–2430ms。不能从此短测断言固定24.4%的策略惩罚，更不能把所有差异归给后台抢资源。主差异落在读写业务段；平均最终commit约4.8–5.4ms，平均外层drain为Off约0、Base0.23、Adaptive2.66ms，无法解释数百毫秒差距。业务段内各项CPU/SQL等待没有进一步隔离。
- 当前没有为这些结果修改策略或参数。若后续优化OpenFGA，应先检查该条件region为什么未形成可等待/可复用的具体需求绑定，以及写边界前是否能及时使用已取结果；不能绕过epoch失效或让写后读取使用旧快照。
- 本次主阶段总墙钟336.27秒，包括18个新DB/fixture、90次workflow、独立核验及收尾；这不是单次workflow延迟。所有不利结果保留。

'''
assert text not in s
p.write_text(s.replace(mark,text+mark))
lineages=[]
for p in (ROOT/'jaseci_external_tools/rw_workflow_suite').glob('*/source-lineage.json'):
 v=json.loads(p.read_text())
 for r in v['originals']+[v['variant']]:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256']
 lineages.append(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
manifest=json.loads((D/'manifest.json').read_text());manifest['files']=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p in D.iterdir() if p.is_file() and p.name!='manifest.json'];manifest['analysis_sources']=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in Path(__file__).parent.glob('*.py')];manifest['originals_and_variants_unchanged']=lineages
(D/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(dict(mechanism_rows=len(points),originals_unchanged=True)))
