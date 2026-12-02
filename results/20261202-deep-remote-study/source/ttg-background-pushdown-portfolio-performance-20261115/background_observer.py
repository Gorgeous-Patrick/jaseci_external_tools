"""Disclosed Nov15 observer: primitive job binding and POST-response Future drain.
No ability wrapper, SQL timer replacement, native join or pool-thread registration.
"""
from concurrent.futures import CancelledError
import threading,time
import continuation_probe as probe

class JobObserver:
 def __init__(self,module,sink):
  self.module,self.sink=module,sink;self.lock=threading.RLock()
  self.bindings={};self.futures={};self.tokens={}
 def event(self,event,original):
  phase=event['phase'];thread=threading.get_ident()
  if phase=='export_failed':
   # Export happens on the owner BEFORE a job exists. Observe, never disrupt
   # the native fallback or invent a worker/job identity.
   result=original(event)
   self.sink.event('background_sql_export_failure',native_request_id=event['request_id'],
    observed_thread_id=thread,native_event=dict(event))
   return result
  job=event['job_id']
  if phase=='submitting':
   binding=self.sink.binding();assert binding[1]=='foreground','Background submission lacks native foreground owner'
   with self.lock:
    assert job not in self.bindings,'Duplicate native job identity'
    self.bindings[job]=(binding[0],'background_prefetch','thread')
  if phase=='started':
   with self.lock:
    binding=self.bindings[job];assert (job,thread) not in self.tokens
    self.tokens[job,thread]=self.sink.REQUEST.set(binding)
  try:
   result=original(event)
   self.sink.event('background_sql_job',phase=phase,job_id=job,native_request_id=event['request_id'],
    observed_thread_id=thread,native_event=dict(event))
   return result
  finally:
   if phase=='finished':
    with self.lock:token=self.tokens.pop((job,thread))
    self.sink.REQUEST.reset(token)
 def submitted(self,future,event,original):
  with self.lock:
   assert event['job_id'] in self.bindings,'Future lacks pre-submit origin binding'
   self.futures[event['job_id']]=(self.bindings[event['job_id']][0],future)
  return original(future,event)
 def drain(self,origin,original,timeout_seconds=30):
  # Native HTTP/close has ALREADY returned. Futures finish after private DB close.
  started=time.perf_counter_ns();deadline=time.monotonic()+timeout_seconds
  with self.lock:selected=[(job,f) for job,(request,f) in self.futures.items() if request==origin]
  statuses=[]
  for job,future in selected:
   try:
    result=future.result(timeout=max(0,deadline-time.monotonic()))
    status=('error_returned' if isinstance(result,dict) and result.get('error') else
     'native_cancelled_result' if isinstance(result,dict) and result.get('cancelled') is True else 'finished')
   except CancelledError:status='cancelled_before_start'
   statuses.append(dict(job_id=job,status=status))
  with self.sink.request_scope(origin):
   self.sink.event('background_sql_future_drain',jobs=statuses,boundary='explicit_after_HTTP')
  result=original(origin,timeout_seconds=max(0,deadline-time.monotonic()))
  # Retain old end-before-serialization boundary; extend start to include Futures.
  result.update(start_ns=started,observed_pool_futures=len(selected),pool_jobs=statuses)
  with self.lock:
   for job,_ in selected:
    assert not any(key[0]==job for key in self.tokens),'Future completed before worker-finished binding reset'
    self.futures.pop(job);self.bindings.pop(job)
  return result

def install(module=None,serving_app=None,sink=probe):
 if module is None:
  from jaclang.runtime import ttg_access_plan as module
 if serving_app is None:
  from jaclang.server.serving.app import ServingApp as serving_app
 for name in ('background_job_event','background_job_submitted','background_pool_state'):
  assert callable(getattr(module,name,None)),'Final runtime lacks Nov15 observer seam '+name
 observer=JobObserver(module,sink)
 old_event=module.background_job_event;old_submitted=module.background_job_submitted;old_drain=sink.drain_after_response
 module.background_job_event=lambda event:observer.event(event,old_event)
 module.background_job_submitted=lambda future,event:observer.submitted(future,event,old_submitted)
 sink.drain_after_response=lambda origin,timeout_seconds=30:observer.drain(origin,old_drain,timeout_seconds)
 old_dispatch=serving_app.dispatch
 async def dispatch(self,request):
  origin=request.headers.get('X-TTG-Perf-Request')
  if not origin:return await old_dispatch(self,request)
  with sink.request_scope(origin):
   if request.headers.get('X-TTG-Perf-Reset-Profile')=='1':
    sink.event('background_sql_pool_state',boundary='before_first_business',state=module.background_pool_state())
   try:return await old_dispatch(self,request)
   finally:sink.event('background_sql_pool_state',boundary='native_dispatch_return',state=module.background_pool_state())
 serving_app.dispatch=dispatch
 return observer
