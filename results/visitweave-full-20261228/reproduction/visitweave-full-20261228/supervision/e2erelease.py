from pathlib import Path
import sys,hashlib,math,csv,shutil,statistics
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import results as r
h=r.H
assert any('"stage": "http-complete"' in s for s in (h/'round.jsonl').read_text().splitlines())
items=[]
for f in sorted((h/'accepted').glob('*.json'))+sorted((h/'other-v2').glob('e2e-*.json.gz')):
 v=r.load(f);a=r.check(v['archive'])
 assert v['passed'] and a['passed'] and a['verified_members']>0
 assert a['map_sha256']==a['restore_map']['sha256'] and r.ref(a['restore_map']['path'])==a['restore_map']
 items.append(v)
assert len(items)==len({v['item']['key']for v in items})==336
e,proc,ops=r.e2e([x for x in items if x['item']['stage']=='main'])
assert len(e)==84 and len(proc)==252
times=defaultdict(float)
for row in ops:
 if row['phase']=='evaluation': times[row['app'],row['arm'],row['repeat'],row['wf']]+=row['http_ms']
assert len(times)==2016
for row in proc:
 values=[v for k,v in times.items() if k[:3]==(row['app'],row['arm'],row['repeat'])]
 assert len(values)==8 and math.isclose(statistics.mean(values),row['e2e_ms'],abs_tol=1e-8)
out=h/'http-release'
shutil.copytree(h/'protocol-release',out)
d=out/'results';d.mkdir()
for name,rows in [('e2e',e),('e2e-process',proc),('operations',ops)]:r.csvfile(d/(name+'.csv'),rows)
with (out/'summary/e2e-ms.csv').open('x',newline='')as f:
 w=csv.writer(f);w.writerow(['app','label','Off','Base','Adaptive','One'])
 for app in r.labels:
  vals=[next(a['e2e_ms']for a in e if a['app']==app and a['mode']==m) for m in r.MODES]
  print(app,*[round(x,2) for x in vals])
  w.writerow([app,r.labels[app]]+vals)
print('adaptive vs off',sum(a['speedup']>1 for a in e if a['mode']=='adaptive'),statistics.geometric_mean(a['speedup']for a in e if a['mode']=='adaptive'))
note=out/'README.md'
s=note.read_text().splitlines()
s[2]='本轮协议与独立 HTTP E2E 阶段均已完成。动态分组、预测、预取利用率与逐类回放待补。本目录不切换论文数据入口。'
s.insert(6,'- [E2E 时间](summary/e2e-ms.csv) · [逐进程](results/e2e-process.csv) · [逐请求](results/operations.csv)。336 个单元中 84 个预跑，252 个正式进程含 2,016 個评估 workflow。每个 workflow 取业务请求 HTTP 时间之和。JDrive RW 有一次预校验启动端口冲突，零业务请求，保留失败凭据并在原配置下重试成功。'.replace('個','个'))
note.write_text('\n'.join(s)+'\n')
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  ./'+str(f.relative_to(out))+'\n' for f in sorted(out.rglob('*')) if f.is_file() and f.name!='SHA256SUMS'))
