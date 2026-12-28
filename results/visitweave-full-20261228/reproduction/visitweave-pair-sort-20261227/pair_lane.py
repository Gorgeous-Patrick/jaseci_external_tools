"""Private read-worker lane for the combined-query prototype. No pool handback."""
import struct,threading,time,os,re
from jaclang.data import pgpool
from jaclang.runtime.ttg_ordered_pair import PREFIX
from project_pair import PREFIX as DIRECT
lane=threading.local()
ENABLED=True
assert os.environ['TREAT'] in ('named','unnamed')
MAX=32
def close_idle():
    old=getattr(lane,'idle',None)
    if old:
        lane.idle=None
        old[1].close()

def finish(reader, stmts, job):
    # Only the generated one-shot path. Unsupported paths keep the stock reset.
    if not ENABLED or not reader.use_pool or not pgpool.pool_enabled():
        return reader._finish_read_batch(stmts)
    sql=[s for s,_ in stmts]
    if not (len(sql) in (5,6) and sql[0].startswith('BEGIN ') and
      sql[1]=="SET LOCAL lock_timeout = '10s'" and
      (sql[2:-3]==['SET TRANSACTION READ ONLY'] or
       (not sql[2:-3] and 'READ ONLY' in sql[0])) and
      re.fullmatch("SET TRANSACTION SNAPSHOT '[0-9A-Fa-f]+-[0-9A-Fa-f]+-[0-9]+'",sql[-3]) and
      sql[-2]=='SELECT pg_backend_pid()' and sql[-1].startswith(('WITH vw_paths AS MATERIALIZED', PREFIX, DIRECT)) and
      reader._conn is None and not reader._in_txn):
        return reader._finish_read_batch(stmts)
    key=(pgpool.pool_key(reader.conninfo),job.get('actor'),job.get('root'),job['isolation'])
    reader._ensure_ready()
    # No reuse outside this worker, db, actor and root. Never feed an
    # incompletely scrubbed connection to the general pool.
    reader.use_pool=False
    old=getattr(lane,'idle',None)
    lane.idle=None
    if old:
        k,conn,parked=old
        if k!=key or time.monotonic()-parked>pgpool._idle_ttl() or pgpool._sock_gone(conn):
            conn.close()
        else:reader._conn=conn
    conn=reader._main()
    before=conn._batch_sequence
    try:
        lane.active=True
        rows=reader.rows_batch(stmts+[('ROLLBACK',{}),('RESET ALL',{})])
        if (len(rows)!=len(stmts)+2 or conn._batch_ready_sequence<=before or
            reader._in_txn or conn._batch_status!='I' or reader._conn is not conn):
            raise RuntimeError('worker did not acknowledge clean rollback')
        reader._conn=None
        lane.idle=(key,conn,time.monotonic())
        return rows
    except BaseException:
        reader._conn=None
        reader._in_txn=False
        conn.close()
        raise
    finally:lane.active=False

def frame(tag,payload):
    return tag+struct.pack('!I',4+len(payload))+payload

def prepare(sock,data,item):
    # PgWireConnection.run_batch encodes adjacent Parse,Bind,Describe,Execute.
    if not getattr(lane,'active',False):return data
    assert item['batch'] and item['sqls'][-2:]==['ROLLBACK','RESET ALL']
    i=0
    for n in range(len(item['sqls'])-2):
        for tag in b'PBDE':
            assert data[i]==tag
            j=i+1+int.from_bytes(data[i+1:i+5],'big')
            if tag==80:
                start=i; body=data[i+5:j]
            if tag==66:
                bind=data[i+5:j];end=j
            i=j
    assert body.startswith((b'\x00WITH vw_paths AS MATERIALIZED', b'\x00'+PREFIX.encode(), b'\x00'+DIRECT.encode())) and bind[:2]==b'\0\0'
    if os.environ['TREAT']=='unnamed':
        item['bg_state']='unnamed'
        return data
    names=vars(sock).setdefault('worker_names',{})
    key=body[1:] # exact positional SQL + parameter type vector, never values
    fresh=key not in names
    if fresh and len(names)>=MAX:
        item['bg_state']='cap'
        return data
    name=names.setdefault(key,b'vw_read_'+str(len(names)).encode())
    item['bg_state']='parse' if fresh else 'reuse'
    item['bg_name']=name.decode()
    parse=frame(b'P',name+body) if fresh else b''
    return data[:start]+parse+frame(b'B',b'\x00'+name+bind[1:])+data[end:]

