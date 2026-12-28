"""Use indexed validation, exact row reuse and origin-only key preparation. No diagnostic timers."""
import functools, hashlib, json, os
from pathlib import Path

def install():
    cfg=Path(os.environ['TTG_ACCURACY_SERVICE_CONFIG'])
    if cfg.name!='service-config-2.json':return
    import reuse_rows,key_shape
    from jaclang.runtime import ttg_visit_region_rows as rows,ttg_visit_region_runtime as rt
    def digest(mod):return hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()
    assert digest(rt)=='17b906677544ea29bd8eb33975b2a25ce703dbff63b0235892dbc6d7bf7cf38d'
    assert digest(rows)=='9dbb7ec56c2fdcfe2b06f5d7b3762fccc1a86a5f103c456e99f43835d3a0f4d5'
    for mod in (key_shape,reuse_rows):
        assert Path(mod.__file__).resolve().parent==Path(__file__).resolve().parents[1]/'visitweave-full-20261228'
    rows.validate_visit_rows=reuse_rows.validate_visit_rows
    rt.visit_paths=functools.partial(key_shape.visit_paths,keys=True,shape=False)
    with (cfg.parent/'e2e-overlay.json').open('x') as f:
        json.dump(dict(keys=True,shape=False,source_index=True,validated_reuse=True,
            hashes={m.__name__:digest(m) for m in (key_shape,reuse_rows)}),f)
