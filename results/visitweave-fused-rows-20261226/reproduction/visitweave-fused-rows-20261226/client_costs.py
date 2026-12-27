"""Interval and byte counters only. No change of execution policy, SQL or data."""
import os,json,atexit,functools,threading
from time import perf_counter_ns as now
from pathlib import Path

def install():
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':return
    import continuation_probe as sink,probe123 as pp
    from jaclang.data import pgwire,query_planner as qp
    from jaclang.runtime import ttg_access_plan as ap,ttg_recursive_call_rows as rr
    C=pgwire.PgWireConnection
    logs=[]
    curr=threading.local()
    def observe(obj,name,label,condition=None):
        orig=getattr(obj,name)
        @functools.wraps(orig)
        def watch(*a,**kw):
            if condition and not condition(*a,**kw):return orig(*a,**kw)
            t=now()
            try:return orig(*a,**kw)
            finally:
                end=now()
                rid,role,_=sink.binding()
                logs.append((rid,role,label,t,end))
        setattr(obj,name,watch)
    assert 'client_fast' not in __import__('sys').modules
    observe(ap.BackgroundSQLRun,'enqueue','enqueue',lambda *a,**k:k.get('recursive') is not None)
    ap.enqueue=ap.BackgroundSQLRun.enqueue
    observe(ap.BackgroundSQLRun,'wait_for_query','wait')
    observe(pp.PgStore,'rows','native_store',lambda self,sql,*a,**k:sql.startswith('SELECT n1.id, e1.id FROM '))
    observe(qp,'_sql_pairs','sql_pairs')
    observe(pgwire,'_named_to_positional','scan')
    observe(ap,'_background_work_impl','worker')
    observe(pp,'unpack','unpack')
    observe(ap,'_background_tree_paths','proof_keys')
    observe(rr,'validate_recursive_rows','validate')
    observe(pp,'decode_native','native_decode')
    orig_connect=C._connect_socket
    class Socket:
        def __init__(self,s):self.socket=s
        def __getattr__(self,name):return getattr(self.socket,name)
        def sendall(self,data,*a,**kw):
            st=getattr(curr,'state',None)
            if st is not None and data[:1] in (b'P',b'Q'):
                st['tx']=len(data);st['s']=now()
            return self.socket.sendall(data,*a,**kw)
    def connect(self,*a,**kw):
        result=orig_connect(self,*a,**kw)
        self._sock=Socket(self._sock)
        return result
    C._connect_socket=connect
    orig_read=C._read_message
    def read(self,*a,**kw):
        k,v=orig_read(self,*a,**kw)
        st=getattr(curr,'state',None)
        if st is not None and st.get('s'):
            if k=='Z':st['e']=now()
            st['rx']+=len(v)+5
            if k=='D' and st['i']==st['data']:
                st['d']+=len(v)+5
                st['rows']+=1
            if k=='C':st['i']+=1
        return k,v
    C._read_message=read
    def api(fn,batch):
        @functools.wraps(fn)
        def run(self,sql,*a,**kw):
            data=(5 if len(sql)==8 and sql[5][0].startswith('WITH vw_paths') else -1) if batch else (0 if sql.startswith('SELECT n1.id, e1.id, n1.kind') else -1)
            curr.state=st=dict(data=data,i=0,rx=0,d=0,rows=0)
            start=now()
            try:return fn(self,sql,*a,**kw)
            finally:
                end=now()
                curr.state=None
                rid,role,_=sink.binding()
                if 'e'in st:logs.append((rid,role,'api',start,end,st))
        return run
    C.run=api(C.run,False)
    C.run_batch=api(C.run_batch,True)
    @atexit.register
    def done():
        with (cfg.parent/'cpu.jsonl').open('x') as f:
            for line in logs:print(json.dumps(line,separators=(',',':')),file=f)
