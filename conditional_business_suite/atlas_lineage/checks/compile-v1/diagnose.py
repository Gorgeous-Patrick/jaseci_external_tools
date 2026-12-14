"""Actual frozen-compiler admission callbacks; no runtime/database launch."""
import hashlib
import json
from pathlib import Path
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import analyze_walker_ast, compile_checkpoint_plan
from jaclang.runtime.ttg_output_tree import compile_effect_certificate
from jaclang.runtime.ttg_access_dependencies import compile_dependency_certificate
from jaclang.runtime.ttg_visit_dependencies import compile_visit_certificate

base = Path(__file__).resolve().parent
source = base / 'prepared/server.jac'
compiler = JacProgram()
module = compiler.compile(str(source), no_cgen=True)
assert not compiler.errors_had, [str(e) for e in compiler.errors_had]
rows = []
for name in ('AtlasLineageCollect', 'AtlasLineageRead'):
    arch = next(a for a in module.get_all_sub_nodes(u.Archetype) if a.name.value == name)
    graph = analyze_walker_ast(arch)
    access_diagnostics, visit_diagnostics = [], []
    effect = compile_effect_certificate(arch)
    access = compile_dependency_certificate(arch, diagnostics=access_diagnostics)
    visit = compile_visit_certificate(arch, diagnostics=visit_diagnostics, graph=graph)
    plan = compile_checkpoint_plan(arch)['access_plan']
    rows.append(dict(walker=name, effect_certificate=effect, access_certificate=access,
        access_diagnostics=access_diagnostics, visit_certificate=visit,
        visit_diagnostics=visit_diagnostics, sql_blocks=plan['sql_blocks'],
        sql_regions=plan.get('sql_regions', {}),
        handlers=[dict(ability=a.py_resolve_name(), trigger=a.event_trigger_type_names())
                  for a in arch.get_methods()],
        queries=[dict(line=q.loc.first_line, column=q.loc.col_start, edges_only=q.edges_only,
                      is_async=q.is_async) for q in arch.get_all_sub_nodes(u.EdgeRefTrailer)]))
result=dict(passed=True, meaning='Compilation succeeds; no business certificate is accepted',
    source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), walkers=rows)
(base/'diagnostics.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
