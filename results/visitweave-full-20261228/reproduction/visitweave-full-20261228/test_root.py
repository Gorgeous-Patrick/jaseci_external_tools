"""Real Jac protocol/state machines with a scripted socket. No server or data."""
import unittest,struct,asyncio
from unittest.mock import patch,MagicMock
from uuid import UUID
from collections import Counter
from types import SimpleNamespace
import jaclang.runtime.ttg_access_plan
from jaclang.data.pgwire import PgWireConnection as Wire
from jaclang.data.store import PgStore,ConnInfo,TxnIsolation
from jaclang.runtime.context import ExecutionContext as C
from jaclang.scale.memory.context import JScaleExecutionContext as Parent
from jaclang.runtime.archetype import NodeAnchor,EdgeAnchor,Root
from jaclang.compiler.frontend.constant import Constants
from jaclang.runtime.runtime import JacRuntimeInterface as J,JacAccessValidation as A
from jaclang.runtime import graph_walk as walk
from jaclang.data import query_planner as qp
import root_txn as lab
import sys,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'visitweave-atlas-post4-20261222/prototype'))
os.environ.update(SHAPE='1m',EXCLUSION='local',VW_DIAG='both')

system=UUID(Constants.SUPER_ROOT_UUID)
user=UUID(int=18086)
other=UUID(int=11442)
iso=TxnIsolation.SERIALIZABLE
done=[('C',b'ROLLBACK\0'),('Z',b'I')]
def data(*values):
    return ('D',struct.pack('!h',len(values))+b''.join(
        struct.pack('!i',-1) if v is None else struct.pack('!i',len(v))+v for v in values))
def pair(*ids):
    return [('C',b'BEGIN\0'),('C',b'SET\0')]+[
        data(str(i).encode(),b'NodeAnchor',b'Root',b'builtin',b'f',None,None,None,None,b'{}',b'1',None)
        for i in ids
    ]+[('C',b'SELECT 2\0'),data(b'[["Parent","Child"]]'),('C',b'SELECT 1\0'),('Z',b'T')]

def anchor(cls,i,owner):
    a=cls.__new__(cls)
    a.id=i
    a.archetype=SimpleNamespace()
    a.persistent=True
    a.root=owner
    a.hash=42
    return a

class Transactions(unittest.TestCase):
    def setUp(self):
        release.reset_mock()
        with patch.object(Wire,'_connect_socket'),patch.object(Wire,'_startup'):
            self.w=Wire(user='fake')
        self.w._sock=MagicMock()
        self.db=PgStore(conninfo=ConnInfo())
        self.db._ready=True
        self.db._conn=self.w
        self.mem=MagicMock(store=self.db)
    def test_batch(self):
        with patch.object(Wire,'_read_message',side_effect=pair(user,system)):
            self.assertTrue(lab.start(self.mem,iso,system,user))
            self.assertFalse(lab.start(self.mem,iso,system,user))
        self.w._sock.sendall.assert_called_once()
        buf=self.w._sock.sendall.call_args.args[0]
        self.assertIn(b'BEGIN ISOLATION LEVEL SERIALIZABLE',buf)
        self.assertIn(b"SET LOCAL lock_timeout = '10s'",buf)
        pos=0; tags=''
        while pos<len(buf):
            tags+=chr(buf[pos])
            pos+=1+struct.unpack_from('!i',buf,pos+1)[0]
        self.assertEqual(tags,'PBDE'*4+'S')
        self.assertIs(self.db.txn_isolation(),iso)
        self.assertEqual(self.mem.store_raw.call_count,2)
        self.assertEqual(self.db._type_snapshot,(self.w,{'Parent':('Child',)}))
    def test_bad_pair_rolled_back(self):
        for ids in [(),(system,),(user,),(user,user),(system,other)]:
            with patch.object(Wire,'_read_message',side_effect=pair(*ids)+done):
                self.assertFalse(lab.start(self.mem,iso,system,user))
                self.assertFalse(self.db.in_txn())
                self.assertIn(b'ROLLBACK',self.w._sock.sendall.call_args.args[0])
    def test_superuser_no_fast_path(self):
        self.assertFalse(lab.start(self.mem,iso,system,system))
        self.w._sock.sendall.assert_not_called()
    def test_error_then_ready(self):
        with patch.object(Wire,'_read_message',side_effect=[
           ('C',b'BEGIN\0'),('E',b'C22023\0Mbad setting\0\0'),('Z',b'E')]+done):
            with self.assertRaises(RuntimeError):lab.start(self.mem,iso,system,user)
        self.assertFalse(self.db.in_txn())
        self.assertIn(b'ROLLBACK',self.w._sock.sendall.call_args.args[0])
    def test_disconnect(self):
        with patch.object(Wire,'_read_message',side_effect=EOFError()):
            with self.assertRaises(RuntimeError):lab.start(self.mem,iso,system,user)
        self.assertIsNone(self.db._conn)
        self.assertFalse(self.db.in_txn())
    def test_missing_user_uses_native_error(self):
        from jaclang.runtime.exceptions import MissingAnchorError
        from unittest.mock import AsyncMock
        p=Parent.__new__(Parent)
        m=p.mem=MagicMock()
        m.store=self.db
        m._read_scopes=1
        m._active_units=0
        m._dirty=m._deleted=set()
        m.__mem__=m.__raw_mem__={}
        m.get.return_value=anchor(NodeAnchor,system,system)
        m.aget=AsyncMock(return_value=None)
        p._system_root=p._parent=None
        with patch.object(Wire,'_read_message',side_effect=pair(system)+done):
            with self.assertRaises(MissingAnchorError):asyncio.run(p.aset_user_root(user.hex))
        self.assertIsNone(getattr(p,'_vw_actor',None))
        m.aget.assert_awaited_once_with(user)
    def opened(self):
        with patch.object(Wire,'_read_message',side_effect=pair(user,system)):
            self.assertTrue(lab.start(self.mem,iso,system,user))
    def test_clean_release(self):
        self.opened()
        response=[('C',b'COMMIT\0'),('C',b'DISCARD ALL\0'),('Z',b'I')]
        with patch.object(Wire,'_read_message',side_effect=response):
            self.db.commit()
            self.db.commit()
            release.assert_called_once_with(self.db.conninfo,self.w)
        self.assertEqual(self.w._sock.sendall.call_count,2)
        self.assertIsNone(self.db._conn)
        self.assertFalse(self.db.in_txn())
    def test_reset_failure_is_never_pooled(self):
        for reply in [
            [('C',b'COMMIT\0'),('E',b'C22023\0Mreset failed\0\0'),('Z',b'I')],
            [('C',b'COMMIT\0'),('C',b'DISCARD ALL\0'),('Z',b'T')],
            [('C',b'COMMIT\0'),EOFError()],
        ]:
            self.setUp()
            self.opened()
            with patch.object(Wire,'_read_message',side_effect=reply):
                with self.assertRaises(Exception):self.db.commit()
                release.assert_not_called()
            self.assertIsNone(self.db._conn)
            self.assertFalse(self.db.in_txn())
    def test_abort_clears_tag(self):
        self.opened()
        with patch.object(Wire,'_read_message',side_effect=done):
            self.db.rollback()
        self.assertIsNone(self.db._vw_request_conn)
        self.assertFalse(self.db.in_txn())
    def test_identity_and_access_hooks_unchanged(self):
        self.assertIs(A.check_access_level,native_level)
        self.assertIs(walk.access_gated,native_gate)
        self.assertIs(qp._acl_pushdown_root,native_push)
        self.assertIs(C._resolve_roots,native_resolve)
    def test_no_pool_uses_native_commit(self):
        self.opened()
        with patch.dict(os.environ,{'JAC_DB_POOL':'0'}),patch.object(Wire,'_read_message',side_effect=[('C',b'COMMIT\0'),('Z',b'I')]):
            self.db.commit()
        self.assertIs(self.db._conn,self.w)
        self.assertNotIn(b'DISCARD',self.w._sock.sendall.call_args.args[0])
        self.assertFalse(self.db.in_txn())
    def test_nonempty_session_uses_native_resolution(self):
        from unittest.mock import AsyncMock
        p=Parent.__new__(Parent)
        m=p.mem=self.mem
        m._read_scopes=1
        m._active_units=0
        m._dirty=m._deleted=set()
        m.__mem__={other:anchor(NodeAnchor,other,other)}
        m.__raw_mem__={}
        m.get.return_value=anchor(NodeAnchor,system,system)
        m.aget=AsyncMock(return_value=anchor(NodeAnchor,user,user))
        p._system_root=p._parent=None
        asyncio.run(p.aset_user_root(user.hex))
        self.assertEqual(p.user_root.id,user)
        self.w._sock.sendall.assert_not_called()
        m.invalidate_query_cache.assert_not_called()
    def test_commit_failure_no_release(self):
        self.opened()
        reply=[('E',b'C40001\0Mserialization failure\0\0'),('Z',b'I')]
        with patch.object(Wire,'_read_message',side_effect=reply):
            with self.assertRaises(Exception):self.db.commit()
            release.assert_not_called()
        self.assertIsNone(self.db._conn)
if __name__=='__main__':
    native_level=A.check_access_level
    native_gate=walk.access_gated
    native_push=qp._acl_pushdown_root
    native_resolve=C._resolve_roots
    # attach captures this callable when installing the transaction hook.
    with patch('jaclang.data.pgpool.release') as release:
        lab.attach(Counter())
    unittest.main(verbosity=2)
