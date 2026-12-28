"""Offline only. Match the frozen Atlas+post4 projections without changing capture inputs."""
import importlib.util,runpy,hashlib
from phases_s2 import Z,combined_shapes
p=Z/'combined_shapes.py'
spec=importlib.util.spec_from_file_location('atlas_projection',p)
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(p,hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
combined_shapes.wrap=mod.wrap
runpy.run_path(str(Z/'replay_protocol.py'),run_name='__main__')
