"""Disclosed batch-only sidecars; existing single-run records stay untouched."""
import atexit,copy,json,os,sys,sysconfig,threading,time
from pathlib import Path

def gil_off():
    try:
        assert sys.flags.optimize==0 and sysconfig.get_config_var('Py_GIL_DISABLED')==1
        assert sys._is_gil_enabled()is False
    except BaseException:
        os.write(2,b'FATAL: batch SQL boundary requires actual GIL off\n');os._exit(86)
    return dict(gil_enabled=False,Py_GIL_DISABLED=1,native_thread_id=threading.get_native_id())

class Collector:
    def __init__(self,sink,directory,gil_check=gil_off):
        self.sink=sink;self.directory=Path(directory);self.gil_check=gil_check
        self.lock=threading.RLock();self.pending={};self.records=[];self.errors=[]
        self.pid=os.getpid();self.prefix=f"server-{sink.BASE['TTG_PERF_SERVER_GENERATION']}-process-{self.pid}"

    def _identity(self):
        origin=self.sink.binding()
        return dict(self.sink._identity(origin),thread_id=threading.get_ident())

    def event(self,event):
        try:self._event(event)
        except Exception as error:
            failure=dict(error=type(error).__name__+': '+str(error),phase=event.get('phase'),batch_id=event.get('batch_id'))
            with self.lock:self.errors.append(failure)
            self.sink.event('batch_observer_error',**failure)

    def _event(self,event):
        phase=event['phase'];key=(event['connection_id'],event['batch_id'])
        if phase=='send':
            g=self.gil_check();identity=self._identity()
            metadata=self.sink.CONNECTIONS.get(event['connection_id'])
            assert metadata is not None,'Batch lacks actual BackendKeyData connection evidence'
            backend,database,label=metadata
            statements=copy.deepcopy(event['statements'])
            assert statements and [s['index']for s in statements]==list(range(len(statements)))
            assert all(s['elapsed_ns']is None for s in statements)
            with self.lock:
                assert key not in self.pending,'Duplicate in-flight batch ID'
                self.pending[key]=dict(identity=identity,backend_pid=backend,database=database,
                    application_name=label,send_event_ns=event['ns'],statements=statements,
                    send_GIL=g,error_events=[],completion_events=[])
            return
        with self.lock:
            state=self.pending[key]
            assert self._identity()==state['identity'],'Batch worker/request binding changed'
            if phase=='statement_complete':
                state['completion_events'].append(copy.deepcopy(event));return
            if phase=='error':
                state['error_events'].append(copy.deepcopy(event));return
            assert phase=='ready','Unknown batch phase'
            g=self.gil_check();send=event['send_ns'];ready=event['ready_ns']
            assert type(send)is int and type(ready)is int and state['send_event_ns']<=send<=ready
            assert event['ns']==ready
            final=copy.deepcopy(event['statements']);declared=state['statements']
            assert len(final)==len(declared) and [s['index']for s in final]==list(range(len(final)))
            assert all(s['elapsed_ns']is None for s in final),'Per-statement shared-Z duration must stay unknown'
            statuses=[s['status']for s in final]
            assert all(s in ('completed','empty','error','skipped')for s in statuses)
            assert event['sendall_count']==1 and event['sync_count']==1 and event['ready_count']==1
            batch=dict(**state['identity'],connection=key[0],batch_id=key[1],backend_pid=state['backend_pid'],
                database=state['database'],application_name=state['application_name'],
                send_event_ns=state['send_event_ns'],send_ns=send,ready_ns=ready,
                sendall_calls=event['sendall_count'],sync_messages=event['sync_count'],ready_messages=event['ready_count'],
                wait_cycles=event['ready_count'],transaction_status=event['transaction_status'],
                statements_sent=len(final),statements_completed=statuses.count('completed')+statuses.count('empty'),
                statements_error=statuses.count('error'),statements_skipped=statuses.count('skipped'),
                send_GIL=state['send_GIL'],ready_GIL=g,protocol_complete=True,
                protocol_mode='extended_statement_batch',measurement='one_actual_send_to_shared_Z_interval',
                error_events=state['error_events'])
            children=[]
            for before,s in zip(declared,final):
                assert before['index']==s['index'] and before['sql']==s['sql'] and before['pos_sql']==s['pos_sql']
                children.append(dict(**state['identity'],connection=key[0],batch_id=key[1],backend_pid=state['backend_pid'],
                    database=state['database'],application_name=state['application_name'],statement_index=s['index'],
                    sql=s['pos_sql'],original_sql=s['sql'],parameter_names=s['param_names'],parameter_count=s['parameter_count'],
                    parameter_types=None,
                    status=s['status'],sent=True,returned_rows=s['row_count'],duration_ns=None,
                    timing='Unavailable per statement: shared ReadyForQuery boundary; join batch_id for actual group interval.'))
            assert batch['statements_completed']+batch['statements_error']+batch['statements_skipped']==len(children)
            self.records.append((batch,children));del self.pending[key]

    def flush(self,final=False):
        with self.lock:
            records=self.records;self.records=[];errors=self.errors;self.errors=[]
            pending=[]
            if final:
                pending=[dict(batch_id=k[1],connection=k[0],send_event_ns=v['send_event_ns'],
                    identity=v['identity'],statements=v['statements'],protocol_complete=False,
                    completion_events=v['completion_events'],error_events=v['error_events'],
                    send_ns=None,ready_ns=None,error='No observed ReadyForQuery; actual interval unavailable')for k,v in self.pending.items()]
        if records or errors or pending:
            self.directory.mkdir(parents=True,exist_ok=True)
            with (self.directory/(self.prefix+'.batches.jsonl')).open('a')as batches:
                for b,_ in records:batches.write(json.dumps(b,separators=(',',':'))+'\n')
                for p in pending:batches.write(json.dumps(p,separators=(',',':'))+'\n')
            with (self.directory/(self.prefix+'.batch-statements.jsonl')).open('a')as statements:
                for _,ss in records:
                    for s in ss:statements.write(json.dumps(s,separators=(',',':'))+'\n')
            if errors:
                with (self.directory/(self.prefix+'.batch-errors.jsonl')).open('a')as f:
                    for error in errors:f.write(json.dumps(error,separators=(',',':'))+'\n')
        return dict(batches=len(records),statements=sum(len(s)for _,s in records),pending=len(self.pending),errors=len(errors))

def install(module=None,sink=None):
    if sink is None:import continuation_probe as sink
    if not sink.ENABLED:return None
    if module is None:
        from jaclang.data import pgwire as module
    if not callable(getattr(module,'pgwire_batch_event',None)):
        sink.event('batch_observer_state',available=False,reason='Frozen before-batching driver has no batch API')
        return None
    observer=Collector(sink,os.environ['TTG_PERF_DIR']);old=module.pgwire_batch_event
    def event(value):
        result=old(value);observer.event(value);return result
    module.pgwire_batch_event=event
    fn=module.PgWireConnection.run_batch
    # Exact Jac detached execution-global alias only; no other call rewritten.
    if fn.__globals__.get('pgwire_batch_event')is old:fn.__globals__['pgwire_batch_event']=event
    assert module.pgwire_batch_event is event
    old_flush=sink.flush
    def flush():
        result=old_flush();result['batch_flush']=observer.flush();return result
    sink.flush=flush;atexit.register(lambda:observer.flush(final=True))
    sink.event('batch_observer_state',available=True,format='pgwire-real-batch-v1')
    return observer
