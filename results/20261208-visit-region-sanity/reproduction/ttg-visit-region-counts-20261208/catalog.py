"""Actual compiler SQLBlock AND SQLRegion catalogs, never inferred from jobs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
from jaclang.runtime.ttg_output_tree import path_spec


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()


def _member_source_map(arch, descriptor, recursive_calls=None):
    """Locate each catalog member in the exact compiled Jac module.

    Coordinates alone are ambiguous across imported modules. This map is
    emitted only when one AST node in the member's ability has the exact
    coordinate and native shape; the caller later binds each file to a SHA.
    """
    # Recursive helper members use certificate-digest:rule-id identities rather
    # than the ordinary path hash. Resolve them through the exact certified AST
    # grammar; never interpret missing coordinates as an ordinary path match.
    matching_calls = [cert for cert in (recursive_calls or {}).values()
                      if cert.get('source_digest') == descriptor.get('certificate_key')]
    if matching_calls:
        if len(matching_calls) != 1:
            raise ValueError('Ambiguous recursive helper certificate for SQLBlock')
        import importlib.util
        helper_path = (Path(__file__).resolve().parents[1]
                       / 'ttg-counts-source-map-20261207/recursive_member_map.py')
        spec = importlib.util.spec_from_file_location('_count_recursive_member_map', helper_path)
        if spec is None or spec.loader is None:
            raise ImportError('Cannot load the bound recursive member source mapper')
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        return helper.map_recursive_members(arch, descriptor, matching_calls[0])
    if descriptor.get('block_id','').startswith('visit-block:'):
        from jaclang.runtime.ttg_visit_dependencies import compile_visit_certificate
        cert=compile_visit_certificate(arch)
        if cert is None or cert['source_digest']!=descriptor.get('certificate_key'):
            raise ValueError('Visit source certificate differs from catalog')
        result=[]
        for member in descriptor['members']:
            rule=cert['rules'][int(member['rule_id'])]
            assert member['native_shape_key']==cert['source_digest']+':'+str(rule['rule_id'])
            methods=[m for m in arch.get_methods() if m.py_resolve_name()==rule['ability']]
            from jaclang.runtime.ttg_access_plan import AccessCompiler
            matches={}
            for method in methods:
                for stmt in AccessCompiler.body(method):
                    nodes=([stmt] if isinstance(stmt,u.EdgeRefTrailer) else [])+stmt.get_all_sub_nodes(u.EdgeRefTrailer)
                    for node in nodes:
                        loc=node.loc
                        if loc.first_line==rule['line'] and loc.col_start==rule['column']:
                            path=Path(loc.mod_path).resolve();matches[(str(path),loc.first_line,loc.col_start)]=dict(
                                source_file=str(path),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                line=loc.first_line,column=loc.col_start,ability=rule['ability'])
            if len(matches)!=1:raise ValueError('Ambiguous visit rule source location')
            result.append(dict(block_id=descriptor['block_id'],member_id=member['member_id'],
                certificate_key=cert['source_digest'],evidence_method='compiler_ast',rule_id=str(rule['rule_id']),
                **next(iter(matches.values()))))
        return result
    result = []
    # Match the compiler's actual ability-body selection. External ``.impl.jac``
    # bodies are attached through ImplDef and are not necessarily present in
    # ``method.get_all_sub_nodes`` on the declaration node.
    from jaclang.runtime.ttg_access_plan import AccessCompiler

    for member in descriptor.get('members', []):
        ability = member.get('ability', descriptor.get('ability'))
        if type(ability) is not str:
            continue
        methods = [method for method in arch.get_methods()
                   if method.py_resolve_name() == ability]
        matches = {}
        for method in methods:
            nodes = []
            for statement in AccessCompiler.body(method):
                if isinstance(statement, (u.VisitStmt, u.EdgeRefTrailer)):
                    nodes.append((statement, statement))
                nodes.extend((node, node) for node in statement.get_all_sub_nodes(u.VisitStmt))
                nodes.extend((node, node) for node in statement.get_all_sub_nodes(u.EdgeRefTrailer))
            for node, target_owner in nodes:
                location = getattr(node, 'loc', None)
                if (location is None or location.first_line != member.get('line')
                        or location.col_start != member.get('column')):
                    continue
                target = node.target if isinstance(node, u.VisitStmt) else target_owner
                try:
                    spec = path_spec(target, allow_untyped_edge=True)
                except (ValueError, AttributeError, TypeError):
                    continue
                if descriptor.get('kind') == 'output_tree':
                    shape = _digest({key: spec[key] for key in ('hops', 'predicates')})
                else:
                    shape = _digest(spec)
                if shape != member.get('native_shape_key'):
                    continue
                source_file = getattr(location, 'mod_path', None)
                if type(source_file) is not str:
                    continue
                source_path = Path(source_file)
                if source_path.is_symlink() or not source_path.is_file():
                    continue
                source_path = source_path.resolve()
                row = dict(source_file=str(source_path),
                    source_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest(),
                    line=location.first_line, column=location.col_start,
                    ability=ability)
                if member.get('rule_id') is not None:
                    row['rule_id'] = str(member['rule_id'])
                matches[(row['source_file'], row['line'], row['column'], shape)] = row
        if len(matches) == 1:
            result.append(dict(block_id=descriptor.get('block_id'),
                member_id=member.get('member_id'),
                certificate_key=descriptor.get('certificate_key'),
                evidence_method='compiler_ast', **next(iter(matches.values()))))
    return result


def run(source,walkers,output):
    compiler=JacProgram();m=compiler.compile(str(source),no_cgen=True)
    assert not compiler.errors_had,[str(e) for e in compiler.errors_had]
    rows=[]
    # Include every locally declared helper walker, not only HTTP entry points.
    # Suite setup walkers are also retained in the catalog for auditability;
    # they are not treated as measured business operations by the runner.
    declared = set(re.findall(r'(?m)^\s*walker\s+([A-Za-z_]\w*)',
                              Path(source).read_text()))
    names = sorted(set(walkers) | declared)
    for name in names:
        arch=next(a for a in m.get_all_sub_nodes(u.Archetype) if a.name.value==name)
        p=compile_checkpoint_plan(arch)['access_plan']
        blocks=[]
        for block_id, descriptor in p['sql_blocks'].items():
            blocks.append(dict(block_id=block_id, descriptor=descriptor,
                member_source_map=_member_source_map(arch, descriptor,
                    p.get('background_sql', {}).get('recursive_calls', {}))))
        rows.append(dict(walker=name,
            walker_role=('business_entry' if name in walkers else 'source_declared_helper_or_setup'),
            blocks=blocks,
            regions=p.get('sql_regions',{}),
            recursive_calls=p.get('background_sql',{}).get('recursive_calls',{}),
            catalog_sha256=hashlib.sha256(json.dumps({
                'sql_blocks':p['sql_blocks'], 'sql_regions':p.get('sql_regions',{}),
                'recursive_calls':p.get('background_sql',{}).get('recursive_calls',{})
            },sort_keys=True).encode()).hexdigest()))
    output.write_text(json.dumps(dict(passed=True,source=str(source),walkers=rows),indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True)
    p.add_argument('--walker',action='append',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();run(a.source,a.walker,a.output)
