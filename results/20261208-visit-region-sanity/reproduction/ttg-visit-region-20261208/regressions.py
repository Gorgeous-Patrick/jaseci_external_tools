import importlib.util,sys,unittest
from pathlib import Path
p=Path('/home/baichuan/jaseci/jac-ttg/jac/tests/runtimelib');sys.path.insert(0,str(p))
suite=unittest.TestSuite()
for name in ['test_ttg_effect_certificates','test_ttg_effect_graph','test_ttg_effect_graph_worker','test_ttg_sqlregion','test_ttg_recursive_call_rows','test_ttg_recursive_calls']:
 spec=importlib.util.spec_from_file_location(name,p/(name+'.py'));m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(m))
r=unittest.TextTestRunner(verbosity=1).run(suite);sys.exit(not r.wasSuccessful())
