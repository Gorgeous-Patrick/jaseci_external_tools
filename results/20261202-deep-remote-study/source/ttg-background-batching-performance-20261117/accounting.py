"""Statement counts and actual protocol units are deliberately separate."""
from collections import Counter
import re
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ttg-continuation-performance'))
from sql_reconciliation import sql_kind,fingerprint
from intervals import union_ns

def purpose(sql):
    """Reviewed Nov15 statement taxonomy; BEGIN/ROLLBACK shown separately."""
    t=sql.lstrip();n=' '.join(t.strip().removesuffix(';').split()).upper()
    if n=='SELECT PG_EXPORT_SNAPSHOT()':return 'snapshot_export'
    if n=='SELECT PG_BACKEND_PID()':return 'worker_identity'
    if n.startswith("SET TRANSACTION SNAPSHOT '"):return 'snapshot_import'
    if n.startswith('BEGIN'):return 'transaction_begin'
    if n=='ROLLBACK':return 'transaction_rollback'
    if sql_kind(sql)=='control':return 'other_control'
    if t.startswith('SELECT DISTINCT') and '"arch_type"'in t and '"arch_module"'in t:return 'catalog'
    if '"slot"'in t and '"arity"'in t and 'LEFT JOIN LATERAL'in t:
        return 'emitted_recursive_path'if 'WITH RECURSIVE'in t else'emitted_batch_path'
    if re.match(r'SELECT n[0-9]+\.id, e[0-9]+\.id',t):return 'ordinary_path'
    if re.match(r'SELECT a\.id, a\.kind, a\.arch_type',t):return 'payload'
    if re.search(r'\bidentity_(?:users|lookups|identities)\b',t):return 'identity'
    if re.match(r'(?:INSERT|UPDATE|DELETE|MERGE)\b',t,re.I):return 'mutation'
    return 'other_data'if sql_kind(sql)=='data'else'other'

def batch_key(row):
    return (row['client_process_pid'],str(row['server_generation']),row['connection'],row['batch_id'],row['backend_pid'])

def validate_batches(batches,statements):
    groups={}
    for b in batches:
        assert b.get('protocol_complete')is True,'Incomplete batch interval/status; preserve case'
        k=batch_key(b);assert k not in groups,'Duplicate actual batch ID'
        assert b['send_event_ns']<=b['send_ns']<=b['ready_ns']
        assert b['sendall_calls']==b['sync_messages']==b['ready_messages']==b['wait_cycles']==1
        for g in (b['send_GIL'],b['ready_GIL']):assert g['gil_enabled']is False and g['Py_GIL_DISABLED']==1
        groups[k]=[]
    for s in statements:
        assert batch_key(s)in groups and s['duration_ns']is None
        assert 'send_ns'not in s and 'ready_ns'not in s,'Statement sidecar must not own shared interval'
        groups[batch_key(s)].append(s)
    for b in batches:
        ss=sorted(groups[batch_key(b)],key=lambda s:s['statement_index'])
        assert len(ss)==b['statements_sent'] and [s['statement_index']for s in ss]==list(range(len(ss)))
        assert all(s['sent']is True for s in ss)
        states=Counter(s['status']for s in ss)
        assert set(states)<= {'completed','empty','error','skipped'}
        assert states['completed']+states['empty']==b['statements_completed']
        assert states['error']==b['statements_error'] and states['skipped']==b['statements_skipped']
        assert sum(states.values())==b['statements_completed']+b['statements_error']+b['statements_skipped']
        for s in ss:
            for name in ('origin_request_id','role','actual_executor','thread_id','database','application_name'):
                assert s[name]==b[name],'Statement/batch attribution mismatch'
    return groups

def totals(single,batches,statements):
    """One actual interval per single run or batch, never per sidecar."""
    sent=[s for s in single if s['send_ns']is not None]
    assert all(s['sendall_returned'] and s['ready_messages']==1 for s in sent)
    spans=[(s['send_ns'],s['ready_ns'])for s in sent]+[(b['send_ns'],b['ready_ns'])for b in batches]
    counts=Counter(sql_kind(s['sql'])for s in sent+statements)
    states=Counter(s['status']for s in statements)
    result=dict(sql_statements_sent=len(sent)+len(statements),sql_data=counts['data'],sql_control=counts['control'],sql_other=counts['other'],
        statements_completed=sum(s['command_complete']for s in sent)+states['completed']+states['empty'],
        statements_error=sum(s['error_messages']for s in sent)+states['error'],statements_skipped=states['skipped'],
        empty_statement_slots=states['empty'],legacy_single_exchanges=len(sent),batch_API_exchanges=len(batches),
        multi_statement_batches=sum(b['statements_sent']>1 for b in batches),
        single_statement_batch_API_exchanges=sum(b['statements_sent']==1 for b in batches),
        wire_sendall_calls=sum(int(s['sendall_returned'])for s in sent)+sum(b['sendall_calls']for b in batches),
        wire_sync_messages=sum(s['frontend']['sync_messages']for s in sent)+sum(b['sync_messages']for b in batches),
        wire_ready_messages=sum(s['ready_messages']for s in sent)+sum(b['ready_messages']for b in batches),
        wait_cycles=sum(s['ready_messages']for s in sent)+sum(b['wait_cycles']for b in batches),
        protocol_sum_ns=sum(z-a for a,z in spans),protocol_union_ns=union_ns(spans),
        unsent_legacy_driver_errors=sum(s['send_ns']is None for s in single),
        per_batched_statement_protocol_duration_ns=None,TCP_packet_count=None)
    assert result['sql_data']+result['sql_control']+result['sql_other']==result['sql_statements_sent']
    assert result['statements_completed']+result['statements_error']+result['statements_skipped']==result['sql_statements_sent']
    result['purpose_statement_counts']=dict(Counter(purpose(s['sql'])for s in sent+statements))
    result['roles']={}
    for role in ('foreground','background_prefetch','background_continuation'):
        ss=[s for s in sent if s['role']==role];bb=[b for b in batches if b['role']==role];st=[s for s in statements if s['role']==role]
        rr=[(s['send_ns'],s['ready_ns'])for s in ss]+[(b['send_ns'],b['ready_ns'])for b in bb]
        result['roles'][role]=dict(sql_statements_sent=len(ss)+len(st),legacy_single_exchanges=len(ss),batch_API_exchanges=len(bb),
            multi_statement_batches=sum(b['statements_sent']>1 for b in bb),
            wire_sendall_calls=sum(int(s['sendall_returned'])for s in ss)+sum(b['sendall_calls']for b in bb),
            wait_cycles=sum(s['ready_messages']for s in ss)+sum(b['wait_cycles']for b in bb),
            protocol_sum_ns=sum(z-a for a,z in rr),protocol_union_ns=union_ns(rr),
            purpose_statement_counts=dict(Counter(purpose(s['sql'])for s in ss+st)))
    return result
