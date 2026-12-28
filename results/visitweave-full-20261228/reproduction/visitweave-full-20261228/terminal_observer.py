"""Count successful scalar-set reads separately. No eager loads or invented object IDs."""
import os,json,functools
from pathlib import Path
def install():
    from jaclang.data import query_planner as planner
    import continuation_probe
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':return
    target=cfg.parent/'terminal-reads.jsonl'
    original=planner.try_project
    @functools.wraps(original)
    def projected(q,name,as_set):
        values=original(q,name,as_set)
        request,role,_=continuation_probe.binding()
        if values is not None and request and role=='foreground':
            assert as_set and name=='parent_id'
            with target.open('a') as f:
                print(json.dumps(dict(request=request,field=name,origins=len(q.origin),distinct_returned=len(values))),file=f)
        return values
    planner.try_project=projected
