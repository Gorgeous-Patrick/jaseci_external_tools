"""Replay the Jac recursive validator regression cases on raw and projected rows."""
import importlib.util,json,sys,unittest
from types import SimpleNamespace
from pathlib import Path
from inline_rows import decode
root=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[name]=mod
    spec.loader.exec_module(mod)
    return mod
runtime=load('jaclang.runtime.ttg_recursive_call_rows',root/'project-notes/measurements/visitweave-full-20261221/snapshot/jac/jaclang/runtime/ttg_recursive_call_rows.py')
tests=load('regressions',root/'jac-ttg/jac/tests/runtimelib/test_ttg_recursive_call_rows.py')
def projected(cert,rows,*args,**kwargs):
    result=None
    try: result=runtime.validate_recursive_rows(cert,rows,*args,**kwargs)
    except ValueError as err: error=err
    def parse(raw):return SimpleNamespace(id=raw[0],props=json.loads(raw[9]))
    try:
        raw=[tuple(r)+(('NodeAnchor','fp',None,None,None,False,1) if r[1] else (None,)*7) for r in rows]
        paths,objs=decode(raw,parse)
        assert len(paths)==len(rows) and set(objs)=={r[1] for r in rows if r[1]}
        for r,p in zip(rows,paths):
            assert r[:8]==p[:8] and r[9:]==p[9:] and (r[8] is None or p[8]==json.loads(r[8]))
        new=runtime.validate_recursive_rows(cert,paths,*args,**kwargs)
    except ValueError:
        assert result is None,'original valid result rejected'
        raise error
    assert new==result
    return new
tests.validate_recursive_rows=projected
if __name__=='__main__':unittest.main(module=tests)
