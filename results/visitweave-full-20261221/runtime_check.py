"""Verify loaded runtime once before the first HTTP request."""
def install():
    import os, hashlib, json
    from pathlib import Path
    from jaclang.runtime import ttg_access_plan, ttg_recursive_call_runtime
    cfg = Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    assert os.environ["JAC_QUERY_CACHE_BY_ORIGIN"]=="0" and os.environ["JAC_QUERY_CACHE"]=="1"
    if cfg.name != 'service-config-2.json':
        return
    assert os.environ['TREAT']=='unnamed' and os.environ['VW_DIAG']=='both' and os.environ['EXCLUSION']=='local'
    import probe_abl, bg_prepared
    from jaclang.data.store import PgStore
    import functools
    probe_abl.install(lambda row:None)
    # Equivalent singleton specialization to the pilot, at the SQL boundary so
    # the original pgwire observer records the text actually sent.
    rows=PgStore.rows
    @functools.wraps(rows)
    def singleton(store,sql,params):
        prefix='SELECT n1.id, e1.id FROM '
        src='unnest(CAST(:origin AS uuid[])) WITH ORDINALITY AS f0(id, ord)'
        if (sql.startswith(prefix) and src in sql and isinstance(params.get('origin'),list)
                and len(params['origin'])==1):
            sql=sql.replace(src,'(SELECT (CAST(:origin AS uuid[]))[1] AS id, 1::bigint AS ord) AS f0',1)
        return rows(store,sql,params)
    PgStore.rows=singleton
    with (cfg.parent/'protocol-runtime.json').open('x') as f:
        json.dump(dict(variant='both',prepared=False,single_origin=True,
            sources={str(Path(m.__file__).resolve()):hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
            for m in (probe_abl,bg_prepared)}),f)
    files = [Path(m.__file__).resolve() for m in (ttg_access_plan, ttg_recursive_call_runtime)]
    with (cfg.parent/'loaded-runtime.json').open('x') as output:
        json.dump({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}, output)
