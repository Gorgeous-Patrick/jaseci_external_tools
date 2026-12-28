"""Additional process tables, intentionally separate from historical baseline series."""
from fold import *
labels={**arms,'helper':'sequelize_helper','reformulator':'reformulator_helper'}
times=[];exchanges=[]
for p in csv.DictReader((E/'processes.csv').open()):
    assert not p['mismatch'] and float(p['unresolved'])==0
    m=read(E/p['tag']/'measurement.json')['phases']['evaluation']['mean_per_workflow']
    keys=dict(app=p['app'],arm=labels[p['arm']],repeat=p['rep'])
    times.append(dict(**keys,protocol_union_ms=m['all_protocol_union_ms'],server_ms=m['server_processing_sum_ms'],
        missing_durations=m['server_missing_execute_durations'],after_ms=m['protocol_after_response_ms'],
        foreground_exchanges=m['foreground_exchanges'],background_exchanges=m['background_exchanges'],
        protocol_overlap_ms=m['protocol_overlap_ms'],prefetch_wait_ms=m['prefetch_wait_ms'],
        drain_control_ms=m['drain_control_ms'],sql_completed=m['sql_completed'],sql_error=m['sql_error'],sql_skipped=m['sql_skipped']))
    assert m['sql_sent']==m['sql_completed']==float(p['sql']) and not any(float(p[k]) for k in ['write','unresolved'])
    exchanges.append(dict(**keys,**{k:p[k] for k in stacks[:-1]},ready_messages=p['exchanges'],sql_statements_sent=m['sql_sent'],
        sql_error=m['sql_error'],sql_skipped=m['sql_skipped'],write_update_statements=0,write_insert_statements=0,write_delete_statements=0))
for name,rows in [('dbtime-process',times),('exchanges-process',exchanges)]:
    assert len(rows)==180
    assert list(rows[0])==next(csv.reader((old.parent/(name+'.csv')).open()))
    write(name,rows)
