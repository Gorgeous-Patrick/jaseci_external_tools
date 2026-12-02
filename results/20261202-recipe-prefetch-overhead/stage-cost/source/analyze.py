"""Analyze completed accepted diagnostic spans and sealed HTTP records only."""
import collections,hashlib,json,statistics
from pathlib import Path
ROOT=Path('/home/baichuan/jaseci');OWN=Path(__file__).resolve().parent;E=ROOT/'project-notes/measurements'/OWN.name
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def checked(r):assert ref(r['path'])['sha256']==r['sha256'];return Path(r['path'])
def ms(n):return n/1e6
def stats(xs):return {'values':xs,'median':statistics.median(xs),'min':min(xs),'max':max(xs)} if xs else None
idx=read(E/'diagnostic-v1/index.json');life=read(E/'diagnostic-v1/lifecycle.json')
assert idx['passed']and idx['source_after_passed']and len(idx['rows'])==9
assert life['services_stopped']and life['pg_status']==3 and not life['postmaster_pid_exists']and not life['retained_databases']
trials=[];all_details=[]
for trial in idx['rows']:
 seal=read(checked(trial['result']['raw']));case=Path(trial['result']['raw']['path']).parent
 assert ref(case/'requests.json')['sha256']==seal['files']['requests.json']
 requests=[x for x in read(case/'requests.json')if x['phase']=='workflow'];assert len(requests)==19
 reqs={x['request']:x for x in requests};metrics=read(checked(trial['result']['metrics']))
 HTTP=sum(x['end_ns']-x['start_ns']for x in requests);primary=metrics['primary']
 rows=[]
 for r in trial['stage_traces']:
  p=checked(r);assert seal['files'][p.name]==r['sha256']
  rows += [json.loads(l)for l in p.open()]
 rows=[x for x in rows if (x.get('binding')or[None])[0]in reqs]
 jobs=collections.defaultdict(list)
 for x in rows:
  assert x['end_ns']>=x['start_ns']and x['thread_cpu_ns']>=0
  if x['job_id']:jobs[x['pid'],x['job_id']].append(x)
 details=[]
 for (pid,jid),events in jobs.items():
  def spans(kind):return sorted([e for e in events if e['kind']==kind],key=lambda e:e['start_ns'])
  submitting=[e for e in spans('observer.job_event')if e['phase']=='submitting']
  worker=spans('worker.outer')
  if not worker:continue # Cancelled before worker start; retained in raw common job evidence.
  assert len(worker)==1 and len(submitting)==1
  worker=worker[0];start=submitting[0]['start_ns'];origin=worker['binding'][0]
  exchange=spans('wire.exchange');wire=spans('wire.run_batch');prep=spans('wire.prepare');loads=spans('store.load_full');pub=spans('publication.put');bind=spans('_background_batch_demands');connect=spans('store._connect');checkout=spans('pool.checkout')
  detail={'trial':trial['trial_id'],'regime':trial['probe_mode'],'repeat':trial['repeat'],'pid':pid,'job':jid,'request':origin,'walker':reqs[origin]['path'],'start_ns':start,
   'submit_to_worker_ms':ms(worker['start_ns']-start),'worker_wall_ms':ms(worker['end_ns']-worker['start_ns']),'worker_thread_cpu_ms':ms(worker['thread_cpu_ns']),
   'binding_ms':sum(ms(e['end_ns']-e['start_ns'])for e in bind),'binding_thread_cpu_ms':sum(ms(e['thread_cpu_ns'])for e in bind),
   'connect_ms':sum(ms(e['end_ns']-e['start_ns'])for e in connect),'pool_reused':[e['reused']for e in checkout],
   'socket_connects':len(spans('wire._connect_socket')),'socket_connect_ms':sum(ms(e['end_ns']-e['start_ns'])for e in spans('wire._connect_socket')),
   'startup_ms':sum(ms(e['end_ns']-e['start_ns'])for e in spans('wire._startup')),
   'protocol_prepare_ms':[ms(e['end_ns']-e['start_ns'])for e in prep],
   'protocol_prepare_thread_cpu_ms':[ms(e['thread_cpu_ns'])for e in prep],
   'exchange_ms':[ms(e['end_ns']-e['start_ns'])for e in exchange],
   'statement_counts':[e['statement_count']for e in exchange], 'statement_rows':[e['rows']for e in exchange],
   'batch_statuses':[e['statuses']for e in exchange],
   'batch_collector_wall_ms':sum(ms(e['end_ns']-e['start_ns'])for e in spans('observer.batch_event')),
   'submit_to_publication_ms':ms(pub[0]['end_ns']-start)if pub else None,
   'worker_end_to_publication_ms':ms(pub[0]['end_ns']-worker['end_ns'])if pub else None,
   'publication_count':len(pub),'timeline':[]}
  if exchange and loads:
   detail['first_ready_to_payload_start_ms']=ms(loads[0]['start_ns']-exchange[0]['end_ns'])
  if len(exchange)>=2 and pub:detail['last_ready_to_publication_ms']=ms(pub[0]['end_ns']-exchange[-1]['end_ns'])
  for name,selected in [('submit',submitting),('worker', [worker]),('binding',bind),('connection',connect),('protocol_preparation',prep),('database_exchange',exchange),('payload_load',loads),('publication',pub)]:
   for n,e in enumerate(selected):detail['timeline'].append({'stage':name,'n':n,'start_ms':ms(e['start_ns']-start),'end_ms':ms(e['end_ns']-start),'thread_cpu_ms':None if name=='database_exchange'else ms(e['thread_cpu_ns'])})
  details.append(detail)
 first_request=next(r for r in requests if r['path']=='/walker/PantryBoard')['request']
 first_candidates=sorted([d for d in details if d['request']==first_request],key=lambda x:x['start_ns'])
 first=first_candidates[0]if first_candidates else None
 if first:
  first['foreground_queries']=[dict(kind=r['category'],target=r['target'],start_ms=ms(r['start_ns']-first['start_ns']),end_ms=ms(r['end_ns']-first['start_ns']))for r in rows if r['kind']=='foreground.sql'and r['binding'][0]==first_request and r['start_ns']>=first['start_ns']]
  meal=next((x for x in first['foreground_queries']if x['target']=='Meal'),None)
  first['foreground_Meal_SQL_start_ms']=meal['start_ms']if meal else None
  first['publication_after_Meal_SQL_ms']=first['submit_to_publication_ms']-meal['start_ms']if meal and first['submit_to_publication_ms']is not None else None
  assert first['statement_counts']==[8,3]
 item={'trial':trial['trial_id'],'regime':trial['probe_mode'],'repeat':trial['repeat'],'HTTP_ms':ms(HTTP),'SQL_SENT':primary['sql_statements_sent'],'wire_exchanges':primary['wait_cycles'],
   'first_PantryBoard_job':first,'all_business_jobs':len(details),'connection_reuses':sum(sum(d['pool_reused'])for d in details),'connection_checkouts':sum(len(d['pool_reused'])for d in details),'new_socket_connects':sum(d['socket_connects']for d in details),
   'nested_stage_wall_ms':{k:stats([ms(r['end_ns']-r['start_ns'])for r in rows if r['kind']==k])for k in ['_background_batch_demands','store._connect','wire.prepare','wire.exchange']},
   'evidence':{'raw':trial['result']['raw'],'metrics':trial['result']['metrics'],'stage_traces':trial['stage_traces']}}
 trials.append(item);all_details.extend(details)
summary={'passed':True,'index':ref(E/'diagnostic-v1/index.json'),'lifecycle':ref(E/'diagnostic-v1/lifecycle.json'),'plan':ref(E/'plan.json'),'source':ref(__file__),'trials':trials,'regimes':{}}
for mode in ['control','stages','heavy']:
 selected=[t for t in trials if t['regime']==mode];assert len(selected)==3
 first=[t['first_PantryBoard_job']for t in selected if t['first_PantryBoard_job']]
 summary['regimes'][mode]={'HTTP_ms':stats([t['HTTP_ms']for t in selected]),'SQL_SENT':stats([t['SQL_SENT']for t in selected]),'wire_exchanges':stats([t['wire_exchanges']for t in selected]),'first_job':{}}
 if first:
  for name in ['submit_to_worker_ms','binding_ms','binding_thread_cpu_ms','connect_ms','worker_wall_ms','worker_thread_cpu_ms','submit_to_publication_ms','worker_end_to_publication_ms','first_ready_to_payload_start_ms','last_ready_to_publication_ms','batch_collector_wall_ms','foreground_Meal_SQL_start_ms','publication_after_Meal_SQL_ms']:
   summary['regimes'][mode]['first_job'][name]=stats([f[name]for f in first if f.get(name)is not None])
  for name in ['protocol_prepare_ms','exchange_ms']:
   summary['regimes'][mode]['first_job'][name]=[stats([f[name][i]for f in first])for i in (0,1)]
summary['limitations']=['Three diagnostic workflows per regime, not new primary n5 benchmark. All retain common SQL/GIL/semantic instrumentation; control is NOT wholly uninstrumented.',
 'Heavy adds historical full timeliness to stage observation. Regime differences may include changed scheduling/query counts; not a pure fixed-work per-hook overhead estimate.',
 'Thread CPU is measured only on each span current thread. Nested spans overlap and cannot be summed. Exchange thread CPU unavailable, not zero.',
 'Wire preparation includes statement parameter encoding, positional SQL conversion, framing and bookkeeping; not just value binding. Exchange includes client decode/observer callbacks, not pure network RTT/server CPU.',
 'Queue/start interval begins at native submitting callback; not exact executor enqueue. Publication timestamps are native cache put return boundaries, no expensive key serialization.']
out=E/'analysis-v1';out.mkdir(exist_ok=False);(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');(out/'jobs.json').write_text(json.dumps(all_details,indent=2)+'\n')
print(json.dumps(summary['regimes'],indent=2))
