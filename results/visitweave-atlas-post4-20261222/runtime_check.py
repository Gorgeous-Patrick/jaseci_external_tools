"""Install the sealed clarity2 experiment only in the business process."""
import json
import os
from pathlib import Path
from profile_vw import FLAGS, RUNTIME, MODULES, verify, sha


def install():
    cfg = Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name != 'service-config-2.json':
        return
    for key, value in FLAGS.items():
        assert os.environ.get(key) == value, key
    sources = verify()
    from jaclang.runtime import ttg_access_plan as ap, ttg_recursive_call_runtime as rc
    import probe123, bg_prepared, shape, owner_inline
    for mod in (probe123, bg_prepared, shape, owner_inline):
        assert Path(mod.__file__).resolve() == MODULES/(mod.__name__+'.py')
    paths = [Path(m.__file__).resolve() for m in (ap,rc)]
    assert all(p.parent == RUNTIME/'jac/jaclang/runtime' for p in paths)
    if hasattr(ap, '_owner'):
        raise RuntimeError('duplicate prototype installation')
    # Protocol counters must be driven by pgwire. An inline result is not a worker.
    import continuation_probe as sink
    def emit(row):
        if row['kind'] in ('inline','inline_declined'):
            # Do not serialize changed object contents or charge an extra worker.
            fields = {k: row[k] for k in ('published','changed_count','changed_in_targets',
                      'traversal','returned','unique','loaded','paths','puts','estimator') if k in row}
            sink.event('vw_owner_' + row['kind'], **fields)
    probe123.install(emit)
    assert ap.BackgroundSQLRun.enqueue is ap.enqueue and ap._owner is owner_inline
    receipt = dict(variant='both',prepared=False,single_origin=True,shape='1m',
                   post=True, sources={s['path']:s['sha256'] for s in sources})
    for name,obj in [('protocol-runtime',receipt),('loaded-runtime',{str(p):sha(p) for p in paths})]:
        with (cfg.parent/(name+'.json')).open('x') as f:
            json.dump(obj,f,indent=2)
