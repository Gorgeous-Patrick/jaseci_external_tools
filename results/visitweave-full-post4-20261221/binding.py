import sys
from pathlib import Path
Z=Path(__file__).resolve().parent
P=Z.parent/'visitweave-postwrite-20261221'
sys.path[:0]=[str(P),str(P/'prototype')]
import profile_vw as profile
RT=profile.RUNTIME
SOURCES=[P/'profile_vw.py',P/'runtime_check.py',Path(__file__),*[Path(s['path']) for s in profile.verify()]]
STAGE=Path("/dev/shm/visitweave-full-post4-20261221-primary")
def bind(v,h):
    w=profile.adapt(v,h/'cache-post4')
    # FormalServer supplies this value explicitly, runtime_check asserts the effective value.
    assert w["environment"].pop("JAC_DB_POOL")=="1"
    w['python_paths'].insert(0,str(Z))
    return w
