from delivery_detail import H,sha
import csv,gzip,json,sys,re,math,shutil
from pathlib import Path
base=H/'delivery-primary-final'; raw=H/'detail-extract'
out=H/'measurements';out.mkdir(exist_ok=True)
keys=['all_protocol_union_ms','server_processing_sum_ms','exchanges','sql_sent']
def read(path):
 with path.open() as f:return list(csv.DictReader(f))
def write(name,rows):
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
  w.writeheader();w.writerows(rows)
def dump(stream,row):
 s=json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False)
 assert not re.search(r'/home/|/run/user/|/tmp/|/dev/shm|clarity[1-3]|BEGIN [A-Z ]*PRIVATE KEY|password|token=|postgres(?:ql)?://',s)
 stream.write(s.encode()+b'\n')
def load(f):return json.load(gzip.open(H/'other-v2'/(f.name+'.json.gz')))
def wf(app,arm,repeat,v,src):
 return dict(app=app,arm=arm,repeat=repeat,phase=v['phase'],workflow_index=v['workflow_index'],cpt_ms=v[keys[0]],pg_ms=v[keys[1]],exchanges=v['exchanges'],sql=v['sql_sent'],archive_sha256=src)
index={r['key']:r['archive_sha']for r in read(base/'audit.csv')}
if 'predict' in sys.argv:
 with gzip.GzipFile(out/'prediction-events.jsonl.gz','wb',compresslevel=5,mtime=0)as sink:
  n=0
  for f in sorted(raw.glob('prediction-*')):
   v=json.load((f/'prediction-normalized.json').open());assert v['passed']
   for r in v['observations']:
    assert r['app']==v['cell']['app']
    dump(sink,dict(repeat=v['cell']['repeat'],**r)); n+=1
 print('prediction rows',n)
if 'protocol' in sys.argv:
 flows=[];sources=[]
 for file in sorted(raw.glob('*/*')):
  sources.append(dict(key=file.parent.name,archive_sha256=index[file.parent.name],member=file.name,sha256=sha(file.read_bytes())))
 assert len(sources)==411
 write('sources.csv',sources)
 for name in ('workflows','requests'):
  with gzip.GzipFile(out/('external-'+name+'.jsonl.gz'),'wb',compresslevel=5,mtime=0)as sink:
   for f in sorted(raw.glob('external-*')):
    a=load(f)['item']['app']
    for v in map(json.loads,gzip.open(f/(name+'.jsonl.gz'))):
     if name=='workflows' and v['phase']!='reset':flows.append(wf(a,v['arm'],v['repeat'],v,index[f.name]))
     keep={k:x for k,x in v.items() if not k.startswith('fig7_') and (x is None or isinstance(x,(int,float,str)) or k in ['operation_ids','request_ids'])}
     dump(sink,dict(app=a,**keep))
 print('external',len(flows))
 assert len(flows)==198*11
 aliases=dict(off='jac-off',base='jac-base-wait',adaptive='jac-adaptive-wait',helper='sequelize_original',reformulator='reformulator')
 aliases['adaptive-one']='jac-adaptive-one-wait'
 tags={r['tag']:r['sha256'] for r in read(base/'deep/archives.csv')}
 sources={(r['app'],r['arm'],r['rep']):tags[r['tag']]for r in read(base/'deep/processes.csv')}
 for r in read(base/'deep/workflows.csv'):
  r['sql_sent']=r['sql_executions']
  flows.append(wf(r['app'],aliases[r['arm']],r['rep'],r,sources[r['app'],r['arm'],r['rep']]))
 sources={(r['app'],r['repeat']):r['archive_sha256']for r in read(base/'dbridge/audit.csv')}
 for r in read(base/'dbridge/workflows.csv'):
  r.update(workflow_index=r['ordinal'],all_protocol_union_ms=r['protocol_union_ms'],server_processing_sum_ms=r['server_ms'])
  flows.append(wf(r['app'],'dbridge',r['repeat'],r,sources[r['app'],r['repeat']]))
 write('protocol-workflows.csv',sorted(flows,key=lambda r:(r['app'],r['arm'],int(r['repeat']),int(r['workflow_index']))))
 print('protocol',len(flows))
if 'usage' in sys.argv:
 modes=dict(off='jac-off',base='jac-base-wait',adaptive='jac-adaptive-wait')
 modes['adaptive-one']='jac-adaptive-one-wait'
 detail=[]
 for p in sorted((H/'other-v2').glob('util-*-main-*.json.gz')):
  v=json.load(gzip.open(p));job=v['item']
  for unit in ('relationship','payload'):
   group=[q for q in v['usage'] if q['unit']==unit]
   assert [q['phase']for q in group]==['cold']+['warmup']*2+['evaluation']*8
   for i,q in enumerate(group):
    detail.append(dict(app=job['app'],arm=modes[job['mode']],unit=unit,repeat=job['cell']['repeat'],phase=q['phase'],workflow_index=i,complete=int(q['complete']),**q['observed_counts']))
 assert len(detail)==5544
 write('usage-workflows.csv',detail)
