"""NEW compact observer entry; no runtime/core/ability replacement."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ttg-background-pushdown-portfolio-performance-20261115'))
import jaclang
from compact_observer import install
from background_observer import install as install_background
from control_server import start
install()
background_observer=install_background()
if os.environ.get('TTG_RESEARCH_CAPTURE')=='precision':
    from precision_observer import install as install_precision
    install_precision()
import importlib.util
probe_path=Path(__file__).resolve().parents[1]/'ttg-background-batching-performance-20261117/batch_probe.py'
spec=importlib.util.spec_from_file_location('_nov17_batch_probe',probe_path)
batch_probe=importlib.util.module_from_spec(spec);sys.modules[spec.name]=batch_probe
spec.loader.exec_module(batch_probe);batch_probe.install()
if os.environ.get('TTG_STAGE_MODE')=='heavy':
    observer_path=Path(os.environ['TTG_RECIPE_OBSERVER'])
    spec=importlib.util.spec_from_file_location('_nov18_recipe_timeliness',observer_path)
    observer=importlib.util.module_from_spec(spec);sys.modules[spec.name]=observer
    spec.loader.exec_module(observer);observer.install(Path(os.environ['TTG_PERF_DIR']))
if os.environ.get('TTG_STAGE_MODE') in ('stages','heavy'):
    from stage_probe import Probe
    import continuation_probe
    stages=Probe(continuation_probe,Path(os.environ['TTG_PERF_DIR']))
    stages.install(skip_submit=os.environ.get('TTG_STAGE_MODE')=='heavy');stages.finish_install()
control=start(int(os.environ['TTG_PERF_CONTROL_PORT']))
from jaclang.scale.server.native_server import NativeJServer
from jaclang.cli.cli_boot import start_cli
old=NativeJServer.run_server
def loopback(self,*args,**kwargs):
    kwargs['host']='127.0.0.1';return old(self,*args,**kwargs)
NativeJServer.run_server=loopback
sys.argv=['jac','run','--serve','--no-client','--port',os.environ['TTG_HTTP_PORT'],'server.jac']
start_cli()
