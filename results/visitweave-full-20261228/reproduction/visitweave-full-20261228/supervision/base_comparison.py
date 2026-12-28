from pathlib import Path
import csv,statistics as s
D=Path(__file__).resolve().parents[1]
H=D.parents[1]/'project-notes/measurements'/D.name/'primary-summary'
def rows(file):return {r['app']:r for r in csv.DictReader((H/file).open())}
t=rows('protocol-ms.csv')
n=rows('ready.csv')
data=[]
for app in t:
 r=t[app];seq,base=float(r['Seq']),float(r['Base'])
 data.append([app,r['label'],seq,base,seq/base,100*(base/seq-1),float(n[app]['Seq']),float(n[app]['Base'])])
assert len(data)==21
with (H/'base-vs-sequelize.csv').open('x') as f:
 w=csv.writer(f);w.writerow(['app','label','sequelize_ms','base_ms','speedup','base_change_pct','sequelize_exchanges','base_exchanges']);w.writerows(data)
with (H/'SUMMARY-zh.md').open('a') as f:
 print('\n## Base 与 Sequelize\n',file=f)
 print(f'按应用等权，协议时间加速比的几何平均为 {s.geometric_mean(r[4] for r in data):.3f}×。Base 的协议时间和交换数同时更低的有 {sum(r[4]>1 and r[6]>r[7] for r in data)}/21 个应用。参见 [逐项比较](base-vs-sequelize.csv)。\n',file=f)
 print('|应用|Seq ms|Base ms|相对变化|Seq 交换|Base 交换|\n|---|---:|---:|---:|---:|---:|',file=f)
 for _,label,seq,base,_,pct,a,b in data:print(f'|{label}|{seq:.2f}|{base:.2f}|{pct:+.1f}%|{a:g}|{b:g}|',file=f)
