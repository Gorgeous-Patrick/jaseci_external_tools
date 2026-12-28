"""Build the full round from closed inputs only. Invoke with paper worktree and new local folder."""
from pathlib import Path
import csv,json,sys,shutil,hashlib,subprocess,statistics,math
from collections import defaultdict
Z=Path(__file__).resolve().parents[1]
H=Z.parents[1]/'project-notes/measurements'/Z.name
X=H.parent/'visitweave-dbridge-round2-20261228'/'deliverable'
S=H/'supp-fold-1'
paper=Path(sys.argv[1]).resolve()
prev=paper/'evidence/2026-12-25-full-round2'
base=paper/'evidence/2026-12-28-full'
dst=H/sys.argv[2]
assert dst.parent==H and not dst.exists() and __debug__
def rows(path):
    with path.open()as f:return list(csv.DictReader(f))
def emit(path,items):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,list(items[0]),lineterminator='\n');w.writeheader();w.writerows(items)
def read(path):return json.loads(path.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(p):
    for line in (p/'SHA256SUMS').read_text().splitlines():
        d,file=line.split('  ',1);assert sha(p/file)==d,file
check(base);check(X)
s=read(S/'complete.json');assert s['passed']
for k,v in s['files'].items():assert sha(S/k)==v
shutil.copytree(base,dst)
t=dst/'supplemental';t.mkdir()
for name in ('probes.csv','process.csv','aggregate.csv'):shutil.copyfile(S/name,t/name)
emit(t/'audit.csv',[{k:v for k,v in r.items() if k!='archive'}for r in rows(S/'audit.csv')])
flows=[]
for r in rows(t/'process.csv'):
    if int(r['reused']):continue
    q=read(H/'supplement/crosscheck'/(r['archive_sha256']+'.json'))
    assert q['archive_sha']==r['archive_sha256'] and len(q['windows'])==6
    for w in q['windows']:
        flows.append({k:r[k] for k in ['app','dimension','point','arm','repeat','archive_sha256']}|
            dict(ordinal=w['workflow_index'],phase=w['phase'],protocol_union_ms=w['all_protocol_union_ms'],
                 server_ms=w['server_processing_sum_ms'],exchanges=w['exchanges'],sql_sent=w['sql_sent'],
                 fg=w['foreground_exchanges'],bg=w['background_exchanges']))
assert len(flows)==2160
emit(t/'workflows.csv',flows)
db=dst/'dbridge'
for name in ['dbtime-process.csv','exchanges-process.csv','main-7.csv','audit.csv','workflows.csv','programs.json','sites.csv']:
    assert sha(db/name)==sha(X/name),name
for name in ['probes.csv','supplemental-6.csv','supplemental-process.csv','supplemental-workflows.csv','parents.json','receipts.csv']:
    shutil.copyfile(X/name,db/name)
text=(X/'combine.py').read_text().replace("here.parents[1]/'visitweave-full-20261228/checked-inputs'","here.parent")
(db/'combine.py').write_text(text)
for rel,digest in read(db/'parents.json').items():assert sha(dst/rel)==digest,rel
shutil.copyfile(Z/'supervision/verify_supplement.py',t/'verify.py')
pv=(prev/'verify.py').read_text(); old=(base/'verify.py').read_text()
assert '# Sum individual HTTP' in old
new=pv.split('# Sum individual HTTP')[0]+old[old.index('# Sum individual HTTP'):]
new=new.replace('Verified 1279 unique receipts','Verified 1711 unique receipts')
(dst/'verify.py').write_text(new+"\nsubprocess.run([sys.executable, '-B', root / 'supplemental/verify.py'], check=True)\n")
shutil.copyfile(prev/'plot.py',dst/'plot.py')
a=(dst/'README.md').read_text().splitlines()
a[0]='# VisitWeave · 2026-12-28 · 主实验与扩展实验'
a[2]='本轮共 1,711 份独立归档。主实验与扩展实验使用相同的运行时快照。未混入其他轮次的观测。'
idx=next(i for i,x in enumerate(a) if x.startswith('**补充实验单独取数'))
a[idx]='**[扩展实验方法和结果](supplemental/README.md)** · [六组对照](dbridge/supplemental-6.csv) · [逐进程](supplemental/process.csv) · [DBridge 来源](dbridge/supplemental-process.csv) · [RTT 探针](supplemental/probes.csv)'
a[idx+2]='主实验含 '+a[idx+2]
(dst/'README.md').write_text('\n'.join(a)+'\n')
labels={'jdrive':'JDrive','openmrs_concept_set':'OpenMRS','openfga_check':'OpenFGA'}
cases=rows(db/'supplemental-6.csv')
modes=['sequelize_original','reformulator','dbridge_manual_reproduction','jac-off','jac-adaptive-wait','jac-adaptive-one-wait']
sections=['# 12 月 28 日扩展实验','主指标是 Client Protocol Time（ms/workflow），取客户端发送至 PostgreSQL ReadyForQuery 之间的前后台区间并集。服务端处理时间之和和协议交换次数单列，未独立测 HTTP E2E。本表没有 Base。使用和本轮主实验相同的固定身份、单事务只读配置和运行时，关闭命名预备语句与按起点缓存，保留原生缓存，开启等待点，容量 16384。',
'三项各 3 个应用、3 个点和 6 个系列。每个新测点每组 3 个独立进程，进程内在本点配置下执行 1 次冷启动、2 次预热、3 次评估。先求评估均值，再对进程等权平均。使用 [六组汇总](../dbridge/supplemental-6.csv) 中的 min_ms 和 max_ms 查看进程波动。表中不据微小差异推断统计显著性。',
'新测 432 个单元，其中预跑 48、正式 384。486 条进程级表项中，45 条复用主实验五组 6.5 GB 数据，另有 3 条复用 OpenMRS DBridge 主测，均只取最先 3 次评估。JDrive、OpenFGA 的 DBridge 复现保留 Sequelize 代码，54 条对应记录直接引用同一测量，不是独立重复。OpenMRS 另跑 24 个正式 DBridge 进程。身份与映射见 [DBridge 明细](../dbridge/supplemental-process.csv)。',
'[前五组进程](process.csv) · [工作流](workflows.csv) · [DBridge 新测工作流](../dbridge/supplemental-workflows.csv) · [复用工作流](../measurements/protocol-workflows.csv) · [五组 RTT 探针](probes.csv) · [DBridge 探针](../dbridge/probes.csv) · [归档索引](audit.csv) · [DBridge 归档](../dbridge/receipts.csv)',
'在上一级运行 `python3 -B verify.py`。在论文绘图环境运行 `python3 -B rebuild.py NEW_OUTPUT_DIR`，扩展图为 sensitivity-combined。']
sections += [
    '## 结果解读',
    '固定请求扩大数据库时，三个应用的 Adaptive 均值在各自三档间的最大值与最小值之比均小于 1.08。这个范围只描述本次取样，不能外推到任意数据库大小。扩大请求时，最大一档的 Adaptive 相对 Off 加速分别为 JDrive 9.41 倍、OpenMRS 5.38 倍、OpenFGA 3.89 倍。',
    'RTT 实验中，OpenFGA 的 Adaptive 和 Assume One 每个工作流分别有 421 和 20 次交换。额外注入 0、1、3 ms 时，两者协议时间之比分别为 2.79、5.02、8.19。该差距与额外串行通信的代价一致，无法仅由总次数拆出因果贡献。换到请求规模 1023，两组均为 1,573 次交换，协议时间的进程范围重叠。JDrive 和 OpenMRS 在额外 3 ms 下，两种预取策略的交换数分别同为 5 和 15，进程范围也各有重叠。']
for dim,title in [('database_total','总库大小，实际 GB（十进制），请求范围固定'),('request_scale','选定组件的输入规模，总库约 6.5 GB。规模参数不等于实访节点数'),('rtt','额外注入的 RTT（ms），0 仍包含真实链路延迟')]:
    sections.append('## '+title)
    header=['|应用|参数|Seq|Reform|DBridge|Off|Adaptive|One|','|---|---:|---:|---:|---:|---:|---:|---:|']
    for app,label in labels.items():
        group=[r for r in cases if r['app']==app and r['dimension']==dim]
        assert len(group)==18
        for point in sorted({int(r['point']) for r in group}):
            data={r['arm']:r for r in group if int(r['point'])==point}
            x=f"{int(data[modes[0]]['actual_bytes'])/1e9:.3f}" if dim=='database_total' else str(point)
            header.append('|'+label+'|'+x+'|'+'|'.join(f"{float(data[m]['protocol_union_ms']):.2f}" for m in modes)+'|')
    sections.append('\n'.join(header))
probes=rows(t/'probes.csv')+rows(db/'probes.csv')
sections.append('同路数据库探针的观测值如下。每个进程分别取运行前后探针的中位值，再在该档所有前后记录中取中位数。')
for pt in (0,1,3):
    times=[float(r[k])for r in probes if int(r['point'])==pt for k in ['before_ms','after_ms']]
    sections.append(f'- 额外 {pt} ms 档的实测中位值为 {statistics.median(times):.3f} ms。')
(t/'README.md').write_text('\n\n'.join(sections)+'\n')
for p in list(t.iterdir())+list(db.iterdir()):
    if p.is_file():assert all(x not in p.read_bytes()for x in (b'/home/',b'clarity1',b'/dev/shm',b'PRIVATE KEY')),p
(dst/'SHA256SUMS').write_text(''.join(sha(f)+'  '+str(f.relative_to(dst))+'\n'for f in sorted(dst.rglob('*')) if f.is_file() and f.name!='SHA256SUMS'))
subprocess.run([sys.executable,'-B',str(dst/'verify.py')],check=True)
