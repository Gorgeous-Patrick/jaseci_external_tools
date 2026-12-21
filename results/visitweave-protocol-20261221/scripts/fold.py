from analyze_time import overlap, cat, cats, dump, APPS, MODES, sqltoken
import re
def checkpg(f,r):
 st,en=r['offsets']
 f.seek(st);b=f.read(en-st)
 rows=re.findall(rb'^@@(\d+):LOG:\s+duration:\s+([\d.]+) ms\s+(parse [^:]+:|bind [^:]+:|execute [^:]+:|statement:)\s*(\w+)',b,re.M)
 assert abs(sum(float(z[1]) for z in rows)-sum(r['pg'].values()))<.0001
 issued=re.findall(rb'^@@\d+:LOG:\s+duration:\s+[\d.]+ ms\s+execute ([^:]+): (WITH vw_paths AS MATERIALIZED [^\n]*|SELECT n1\.id, e1\.id FROM [^\n]*|SELECT [^\n]*?FROM "vw_[^\n]*)',b,re.M)
 assert all((n!=b'<unnamed>')==(arm=='named') for n,q in issued), (tag,len(issued))
 r['emitted_count']=len(issued)
 r['target_parse']=len(re.findall(rb'^@@\d+:LOG:\s+duration:\s+[\d.]+ ms\s+parse [^:]+: (?:WITH vw_paths AS MATERIALIZED |SELECT n1\.id, e1\.id FROM |SELECT [^\n]*?FROM "vw_)',b,re.M))
 r['sql_digest']=hashlib.sha256(b'\0'.join(q for n,q in issued)).hexdigest()
 logs=collections.defaultdict(collections.deque)
 for pid,ms,typ,verb in rows:
  logs[int(pid)].append((typ.decode().split()[0],float(ms),verb.decode().upper()))
 for e in r['events']:
  L=logs[e['backend_pid']]
  e['pg']=0
  e['cte']=0
  e['cte_bind']=0
  e['cte_parse']=0
  e['cte_execute']=0
  for s in e['sqls']:
   while True:
    k,v,u=L.popleft()
    assert u==sqltoken(s),(u,s)
    e['pg']+=v
    if u=='WITH':
     e['cte']+=v
     if k=='bind':e['cte_bind']+=v
     if k=='parse':e['cte_parse']+=v
     if k=='execute':e['cte_execute']+=v
    if k in ('execute','statement:'):break
 assert not any(logs.values())
from pathlib import Path
import sys, json, statistics, os, hashlib, collections
D=Path(os.environ['D'])
schedule=json.loads((D/'schedule.json').read_text())
for rec in schedule:
 rec['operations']=json.loads((D/'ops.json').read_text())[rec['app']]
mean=statistics.mean
out=D/sys.argv[1]
progress=list(map(json.loads,(D/'progress.jsonl').read_text().splitlines()))
final=len(sys.argv)==2
if final:
 assert progress[-1]['event']=='complete' and progress[-1]['total']==72
 assert collections.Counter(z['event'] for z in progress)==dict(accepted=72,start=72,complete=1)
 assert len(set(r['tag'] for r in schedule))==len(list(D.glob('*.done')))==72
 for k,v in json.load(open(D/'manifest.json'))['source'].items():
  src=Path(k)
  tmp=Path('/dev/shm/vw-c3-menus-1221a')
  if src.is_relative_to(tmp):src=D.parent/src.relative_to(tmp)
  assert hashlib.sha256(src.read_bytes()).hexdigest()==v,k
sums={r['tag']:r['sha'] for r in progress if r['event']=='accepted'}
def dur(e):
 return (int(e['ready_ns'])-int(e['send_ns']))/1e6
requests=[];samples=[];process=[];summary=[];effects=[];details=[];long=[]
with open(D/'pgtime','rb') as f:
 for rec in schedule:
  tag=rec['tag']
  if not final and tag not in sys.argv[2:]:continue
  body=(D/(tag+'.done')).read_bytes()
  assert hashlib.sha256(body).hexdigest()==sums[tag]
  x=json.loads(body)
  a,m,arm=rec['app'],rec['mode'],rec['arm']
  js=m in ('seq','ref')
  assert x['ok'] and all(x[k]==rec[k] for k in ['app','mode','run'])
  ops=[op['op_id'] for op in rec['operations']]
  assert [(r['w'],r['op']) for r in x['rows']]==[(w,o)for w in range(6) for o in ops]
  base=dict(app=a,mode=m,arm=arm)
  info=dict(**base,rep=rec['rep'],pid=x['pid'],tag=tag,snapshot=x['snapshot'])
  for w in range(6):
   for r in [r for r in x['rows'] if r['w']==w]:
    checkpg(f,r)
    assert abs(sum(e['pg'] for e in r['events'])-sum(r['pg'].values()))<.0001
    roles=collections.defaultdict(list)
    n=[0]
    for e in r['events']:
     roles[cat(e,js,a,n)].append(e)
    if not js:assert len(roles['root'])==3 and len(roles['control'])==8,(tag,r['op'],n)
    ev=r['events']
    elig=[e for e in ev if not js and len(e['sqls'])==1 and e['sqls'][0].startswith(('WITH vw_paths AS MATERIALIZED (SELECT n1.id','SELECT n1.id, e1.id FROM unnest('))]
    named=[e for e in ev if 'first' in e]
    assert named==(elig if arm=='named' else [])
    aux=collections.Counter(h['phase'] for h in r['aux'] if h['kind']=='worker')
    details.append(dict(**info,w=w,op=r['op'],phases=json.dumps(dict(aux),sort_keys=True)))
    stats=list(r['stats'].values())
    calls=sum(v[2] for v in stats)
    bgs=[s for s in stats if s[0].startswith('WITH vw_paths AS MATERIALIZED (SELECT r.')]
    bge=[e for e in ev if e['statement_count']>1 and any(q.startswith('WITH vw_paths AS MATERIALIZED')for q in e['sqls'])]
    if not js:
     assert not(set(e['backend_pid'] for e in bge) & set(e['backend_pid'] for e in ev if e['statement_count']==1))
     assert calls==len(elig)+len(bge),(tag,w,r['op'],calls,len(elig),len(bge))
     assert sum(s[2] for s in bgs)==len(bge)
     assert aux['completed']==aux['submitted']==aux['finished']==len(bge),(tag,w,aux,len(bge))
     if arm=='named':
      assert all(e['bg_state'] in ('reuse','parse') and e['sqls'][-2:]==['ROLLBACK','RESET ALL'] for e in bge)
     else:assert all(e.get('bg_state')=='unnamed' and e['sqls'][-1]=='RESET ALL' for e in bge)
    else:
     assert calls>0
     if arm=='named' and w>=3:assert sum(e.get('js_reused',0) for e in ev)==calls,(tag,w,calls)
     assert not bge
    assert calls==r['emitted_count'],(tag,r['op'],calls,r['emitted_count'])
    if arm=='unnamed':assert not any(e.get('js_reused') or 'first' in e for e in ev)
    assert len(ev)==r['ex'] and sum(e['statement_count'] for e in ev)==r['sql']
    reuse_count=sum((not e['first']) if 'first' in e else bool(e.get('js_reused') or e.get('bg_state')=='reuse') for e in ev)
    assert calls-reuse_count==r['target_parse'], (tag,r['op'],calls,reuse_count,r['target_parse'])
    v=dict(target_parse=r['target_parse'],reused_target=reuse_count,discard=sum('DISCARD ALL' in e['sqls']for e in ev),
      worker_rows=sum(z[5]for z in bgs),worker_received=sum(e['received_bytes']for e in bge),
      without_commit_ms=overlap([(int(e['send_ns']),int(e['ready_ns'])) for e in ev if not e['sqls'][0].strip().startswith('COMMIT')]),protocol_ms=overlap([(int(e['send_ns']),int(e['ready_ns'])) for e in ev]),
      pg_ms=sum(r['pg'].values()),exchanges=r['ex'],sql=r['sql'],sent_bytes=sum(e['sent_bytes'] for e in ev),
      bind_ms=r['pg']['bind'],parse_ms=r['pg']['parse'],execute_ms=r['pg']['execute'],simple_ms=r['pg']['statement:'],
      eligible=len(elig),first=sum(e['first'] for e in named),reuse=sum(not e['first'] for e in named),singleton=sum(e.get('singleton',False)for e in ev),
      js_reuse=sum(e.get('js_reused',False) for e in ev),bg_reuse=sum(e.get('bg_state')=='reuse' for e in ev),
      bg_plans=sum(s[1]for s in bgs),bg_plan_ms=sum(s[3]for s in bgs),bg_pgss_exec_ms=sum(s[4]for s in bgs),bg_calls=sum(s[2]for s in bgs),
      stat_rows=sum(s[5]for s in stats),calls=calls,plans=sum(s[1] for s in stats),plan_ms=sum(s[3]for s in stats),pgss_exec_ms=sum(s[4] for s in stats),
      worker_submitted=aux['submitted'],worker_completed=aux['completed'],worker_finished=aux['finished'],
      worker_cte_parse_ms=sum(e['cte_parse']for e in bge),worker_cte_execute_ms=sum(e['cte_execute']for e in bge),
      worker_cte_ms=sum(e['cte'] for e in roles['worker']),worker_cte_bind_ms=sum(e['cte_bind'] for e in roles['worker']),
      worker_other_ms=sum(e['pg']-e['cte'] for e in roles['worker']),worker_sql=sum(e['statement_count']for e in roles['worker']),
      commit_ms=sum(dur(e) for e in ev if e['sqls'][0].strip().startswith('COMMIT')))
    for k in cats:
     v[k+'_count']=len(roles[k])
     v[k+'_ms']=sum(dur(e) for e in roles[k])
     v[k+'_pg_ms']=sum(e['pg'] for e in roles[k])
    for e in ev:
     if dur(e)>=50:
      long.append(dict(**info,w=w,op=r['op'],backend=e['backend_pid'],first_verb=sqltoken(e['sqls'][0]),statements=e['statement_count'],ms=dur(e),pg_ms=e['pg'],start=r['offsets'][0],end=r['offsets'][1]))
    requests.append(dict(**info,w=w,operation=r['op'],digest=r['sql_digest'],**v))
   samples.append(dict(**info,w=w,**{k:sum(i[k]for i in requests[-len(ops):]) for k in v}))
  process.append(dict(**info,**{k:mean(i[k] for i in samples[-3:]) for k in v}))
if not final:
 for i in process:print(i['tag'],*[round(i[k],2)for k in ['protocol_ms','pg_ms','exchanges','plans','plan_ms','pgss_exec_ms','bg_reuse','js_reuse']])
 print('verified',len(process),len(requests));sys.exit()
assert len(set(r['pid']for r in process))==72
assert (len(process),len(samples),len(requests))==(72,432,2160)
keys={(r['app'],r['mode'],r['rep'],r['w'],r['operation'],r['arm']):r for r in requests}
assert len(keys)==2160
for app in APPS:assert len({r['snapshot']for r in process if r['app']==app})==1
for k,r in keys.items():
 if k[-1]=='named':continue
 z=keys[(*k[:-1],'named')]
 for field in ['exchanges','sql','calls','stat_rows','digest','worker_count','singleton','eligible']:
  assert z[field]==r[field],(k,field,z[field],r[field])
for a in APPS:
 for m in MODES:
  for k in ['unnamed','named']:
   ps=[p for p in process if (p['app'],p['mode'],p['arm'])==(a,m,k)]
   assert [p['rep'] for p in ps]==[0,1,2]
   pts=[p['protocol_ms'] for p in ps]
   summary.append(dict(app=a,mode=m,arm=k,n=3,low=min(pts),high=max(pts),p0=pts[0],p1=pts[1],p2=pts[2],**{k:mean(p[k] for p in ps) for k in v}))
  plain,auto=summary[-2:]
  effects.append(dict(app=a,mode=m,cpt_before=plain['protocol_ms'],cpt_after=auto['protocol_ms'],pct=100*(auto['protocol_ms']/plain['protocol_ms']-1),matched_lower=sum(auto['p'+str(i)]<plain['p'+str(i)] for i in range(3)),**{'delta_'+r:auto[r]-plain[r] for r in v}))
out.mkdir()
if long:dump(out,'long-exchanges.csv',long)
for name,rows in zip(['requests','workflows','process','summary','effects','phases'],[requests,samples,process,summary,effects,details]):dump(out,name+'.csv',rows)
print('verified',len(process),len(samples),len(requests),len(summary),len(effects),sum(r['worker_completed']for r in requests))

