"""Saved accepted metric/HTTP export, grouped by variant AND runtime identity."""
import argparse,csv,hashlib,json,statistics
from pathlib import Path
def read(p):return json.loads(Path(p).read_text())
def ref(p):p=Path(p).resolve();return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
def checked(r):p=Path(r['path']);assert ref(p)==r;return p
def stats(v):return dict(n=len(v),values=v,median=statistics.median(v),min=min(v),max=max(v))
def export(plan_path,index_path,output):
 plan_path=Path(plan_path).resolve();index_path=Path(index_path).resolve();output=Path(output);assert not output.exists()
 p=read(plan_path);i=read(index_path)
 assert i['passed'] and i['status']=='complete' and i['source_after_passed'] and i['stage']=='primary' and i['plan']==ref(plan_path)
 assert len(i['rows'])==18 and len(p['schedules']['primary'])==18
 samples=[]
 for row,wanted in zip(i['rows'],p['schedules']['primary']):
  assert all(row[k]==v for k,v in wanted.items()) and row['passed']
  selected=p['runtimes'][row['variant']];assert row['runtime']==selected
  m=read(checked(row['result']['metrics']));a=read(checked(row['result']['acceptance']));proof=read(checked(row['result']['proof']))
  assert m['passed'] and a['passed'] and proof['passed'] and a['semantic']['passed'] and a['database_state']['matches_sealed_final_graph']
  assert proof['runtime']==selected['clean'] and proof['overlay']==selected['overlay'] and m['metric_format']=='real-sql-batch-v1'
  raw=checked(row['result']['raw']);seal=read(raw);rp=raw.parent/'requests.json';assert ref(rp)['sha256']==seal['files']['requests.json']
  requests=[r for r in read(rp)if r['phase']=='workflow'];assert len(requests)==19
  q=m['primary'];bg=q['roles']['background_prefetch'];pur=bg['purpose_statement_counts']
  request_metrics={(str(r['server_generation']),r['request']):r for r in m['request_metrics']}
  rpcs=[dict(request=r['request'],generation=r['server_generation'],path=r['path'],start_ns=r['start_ns'],end_ns=r['end_ns'],
   HTTP_response_ms=(r['end_ns']-r['start_ns'])/1e6,post_response_drain=r['post_response_drain'],
   metrics=request_metrics[str(r['server_generation']),r['request']])for r in requests]
  sample=dict(variant=row['variant'],label=row['label'],trial_id=row['trial_id'],phase=row['phase'],repeat=row['repeat'],runtime=selected,references=row['result'],GIL_proof=row['gil_proof'],
   business_HTTP=19,HTTP_sum_response_ms=sum(r['HTTP_response_ms']for r in rpcs),DB_sum_ms=q['protocol_sum_ns']/1e6,DB_union_ms=q['protocol_union_ns']/1e6,
   data_SQL_per_HTTP=q['sql_data']/19,data_SQL_SENT=q['sql_data'],control_SQL_SENT=q['sql_control'],SQL_SENT=q['sql_statements_sent'],statements_completed=q['statements_completed'],statements_error=q['statements_error'],statements_skipped=q['statements_skipped'],
   sendall_calls=q['wire_sendall_calls'],Sync_messages=q['wire_sync_messages'],Ready_wait_cycles=q['wait_cycles'],batch_API_exchanges=q['batch_API_exchanges'],multi_statement_batches=q['multi_statement_batches'],
   BG_SQL_SENT=bg['sql_statements_sent'],BG_sendall_calls=bg['wire_sendall_calls'],BG_wait_cycles=bg['wait_cycles'],BG_batch_API_exchanges=bg['batch_API_exchanges'],
   BG_setup_SQL=sum(pur.get(k,0)for k in('transaction_begin','snapshot_import','worker_identity')),BG_path_SQL=sum(pur.get(k,0)for k in('ordinary_path','emitted_batch_path','emitted_recursive_path')),
   BG_payload_SQL=pur.get('payload',0),BG_rollback_SQL=pur.get('transaction_rollback',0),BG_purposes=pur,RPCs=rpcs,SQL_fingerprints=m['SQL_fingerprints'],batch_job_links=m['batch_job_links'])
  samples.append(sample)
 rows=[]
 for variant in ('off','before','fixed'):
  ss=sorted((s for s in samples if s['variant']==variant and s['phase']=='measured'),key=lambda x:x['repeat'])
  assert [s['repeat']for s in ss]==list(range(5)) and all(s['runtime']==p['runtimes'][variant]for s in ss)
  fields=[k for k,v in ss[0].items()if type(v)in(int,float)and k!='repeat']
  rows.append(dict(variant=variant,label=ss[0]['label'],runtime=p['runtimes'][variant],n=5,**{k:stats([s[k]for s in ss])for k in fields}))
 assert len(samples)==18 and sum(s['phase']=='excluded_warmup'for s in samples)==3
 output.mkdir(parents=True)
 value=dict(passed=True,plan=ref(plan_path),index=ref(index_path),source=ref(Path(__file__)),rows=rows,samples=samples,
  counts=dict(primary=18,excluded_warmups=3,measured=15,cells=3,n=5),
  definitions=dict(HTTP='Instrumented client response-body wall summed over19businessHTTP; post-origin drain separate.',
   SQL='Literal SQL statements SENT, not executed; completed/error/skipped explicit, snapshot/setup included allroles.',
   batch='Actual run_batch API exchanges may contain1statement; true multi-statement batches separate.',
   DB='Client actual send->Z including decode/in-loop callbacks; one interval perlegacy run or batch. No batchdurationduplicated perstatement.',
   transport='Actual SQLsendall/Sync/Ready waitcycle counts, notTCPpacketcount; connection/authhandshakes separate.',
   scope='Four-command removal experiment ONLY. Same algorithm/cache/config, but fixed has NO imported foreground snapshot and no explicit SERIALIZABLE READ ONLY/lock_timeout/PID SELECT. Independent snapshot may change concurrency correctness. Fresh n5 only; no timing pooling.'))
 (output/'results.json').write_text(json.dumps(value,indent=2)+'\n')
 fields=('label','n','business_HTTP','HTTP_sum_response_ms','data_SQL_SENT','data_SQL_per_HTTP','control_SQL_SENT','SQL_SENT','statements_completed','statements_error','statements_skipped','sendall_calls','Ready_wait_cycles','BG_batch_API_exchanges')
 with(output/'table.csv').open('w')as f:
  w=csv.writer(f);w.writerow(fields)
  for r in rows:w.writerow([r['label'],5]+[json.dumps(r[k])for k in fields[2:]])
 (output/'artifacts.json').write_text(json.dumps(dict(passed=True,source=ref(Path(__file__)),plan=ref(plan_path),index=ref(index_path),outputs=[ref(output/'results.json'),ref(output/'table.csv')]),indent=2)+'\n')
 print(json.dumps(dict(passed=True,results=ref(output/'results.json'),CSV=ref(output/'table.csv'),counts=value['counts'])),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for k in('plan','index','output'):p.add_argument('--'+k,type=Path,required=True)
 a=p.parse_args();export(a.plan,a.index,a.output)
