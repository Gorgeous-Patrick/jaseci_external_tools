"""Compile ordinary graph Access demands independently of Visit scheduling.

The existing continuation/region plan remains the Visit scheduling projection.
This projection adds graph reads in the current ability and statically resolved
ordinary calls. It never executes a user function, modifies a queue, or infers
a callee from its name alone. Unknown calls/effects end an admitted region,
not analysis of the rest of the ability. Resumed regions bind live locals at
compiler-inserted statement hooks reached by native control flow.
"""
import ast
import copy
import json
import operator
from time import perf_counter
from uuid import UUID

from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_access_graph import text, children, builtin_jobj_available, builtin_available


class Unresolved(ValueError):
    pass


class DeferredGuard(Unresolved):
    """A safe condition needs a native value that is not available yet."""


def path(origin, node_type=None, hops=()):
    return dict(origin=origin, node_type=node_type, hops=list(hops))


class AccessCompiler:
    def __init__(self, arch):
        self.arch = arch
        self.module = arch.find_parent_of_type(u.Module)
        self.types = {}
        self.functions = {}
        self.methods = {}
        for item in self.module.body:
            if isinstance(item, u.Archetype):
                self.types[item.name.value] = item
                for method in item.get_methods():
                    self.methods[(item.name.value, method.py_resolve_name())] = method
            elif isinstance(item, u.Ability):
                self.functions[item.py_resolve_name()] = item
        self.demands = []
        self.rejections = []
        self.stack = []
        self.guards = []
        self.visit = False
        self.builtin_jobj = builtin_jobj_available(self.module)
        self.blocked = []
        self.guard_wait_sites = []
        self.builtin_isinstance = builtin_available(self.module, 'isinstance')

    def reject(self, node, reason):
        self.rejections.append(dict(file=node.loc.mod_path, line=node.loc.first_line,
                                    reason=reason, calls=list(self.stack)))

    def scalar(self, node, env=None):
        """Serializable closed scalar grammar; evaluated only from safe facts."""
        try:
            value = ast.parse(text(node), mode='eval').body
        except SyntaxError as exc:
            raise Unresolved('Unsupported scalar syntax') from exc
        def lower(n):
            if isinstance(n, ast.Name) and env is not None:
                binding = env.get(n.id)
                if binding and 'scalar' in binding:
                    return copy.deepcopy(binding['scalar'])
            if isinstance(n, ast.Constant) and type(n.value) in (str, int, float, bool, type(None)):
                return ['constant', n.value]
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'isinstance' and self.builtin_isinstance and len(n.args) == 2 and not n.keywords:
                value, kind = n.args
                binding = (env or {}).get(value.id) if isinstance(value, ast.Name) else None
                type_binding = (env or {}).get(kind.id) if isinstance(kind, ast.Name) else None
                name = type_binding.get('type_name') if type_binding else kind.id if isinstance(kind, ast.Name) and kind.id not in (env or {}) else None
                declared = self.types.get(name)
                if binding and 'hops' in binding and not binding['hops'] and declared is not None and declared.arch_type.value == 'node':
                    return ['node_isinstance', copy.deepcopy(binding), name]
                raise Unresolved('isinstance requires a bound object and exact declared node class')
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ('self', 'here'):
                receiver = (env or {}).get(n.value.id)
                if receiver and 'hops' in receiver and (n.value.id == 'self' or receiver['origin'] != 'here' or receiver['hops']):
                    raise Unresolved('Callee receiver field predicate requires live binding')
                return ['field', n.value.id, n.attr]
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'jid' and not n.keywords and len(n.args) == 1 and isinstance(n.args[0], ast.Name) and n.args[0].id in ('here', 'root') and 'jid' not in self.functions:
                return ['identity', n.args[0].id]
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
                return ['not', lower(n.operand)]
            if isinstance(n, ast.BoolOp):
                return ['and' if isinstance(n.op, ast.And) else 'or', *[lower(v) for v in n.values]]
            if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE):
                return ['compare', type(n.ops[0]).__name__, lower(n.left), lower(n.comparators[0])]
            raise Unresolved('Scalar depends on unresolved local/call/effect')
        return lower(value)

    def query(self, node, env):
        if node.edges_only or node.is_async:
            raise Unresolved('Edge-only/asynchronous Access not admitted')
        items = node.chain
        explicit = items and not isinstance(items[0], (u.EdgeOpRef, u.FilterCompr))
        base = self.expr(items[0], env) if explicit else env.get('here')
        if not base or 'hops' not in base:
            raise Unresolved('Graph Access origin is unresolved')
        hops = copy.deepcopy(base['hops'])
        added = 0
        for item in items[1:] if explicit else items:
            if isinstance(item, u.EdgeOpRef):
                edge = None
                if item.filter_cond is not None:
                    if item.filter_cond.compares:
                        raise Unresolved('Edge predicates not admitted in Access v1')
                    if item.filter_cond.f_type is not None:
                        if not isinstance(item.filter_cond.f_type, u.Name):
                            raise Unresolved('Dynamic edge type')
                        edge = item.filter_cond.f_type.value
                # The enum's numeric values are the graph-query ABI.
                direction = int(item.edge_dir.value)
                hops.append(dict(edge=edge, node=None, direction=direction, predicates=[]))
                added += 1
            elif isinstance(item, u.FilterCompr) and added:
                if item.f_type is not None:
                    if not isinstance(item.f_type, u.Name):
                        raise Unresolved('Dynamic node type')
                    hops[-1]['node'] = item.f_type.value
                for predicate in item.compares:
                    if not isinstance(predicate, u.CompareExpr) or not isinstance(predicate.left, u.Name) or len(predicate.rights) != 1:
                        raise Unresolved('Unsupported graph predicate')
                    expr = self.scalar(predicate.rights[0])
                    if expr[0] != 'constant':
                        raise Unresolved('Only constant query predicates admitted initially')
                    op = predicate.ops[0].value
                    if op not in ('==', '!=', '<', '<=', '>', '>='):
                        raise Unresolved('Unsupported predicate operator')
                    hops[-1]['predicates'].append([predicate.left.value, op, expr[1]])
            else:
                raise Unresolved('Graph query target constraint is unresolved')
        if not added:
            raise Unresolved('Graph query has no supported hop')
        result = path(base['origin'], hops[-1]['node'], hops)
        if 'lookup_id' in base:
            result['lookup_id'] = copy.deepcopy(base['lookup_id'])
        if 'local_name' in base:
            result['local_name'] = base['local_name']
        if base.get('singletons'):
            result['singletons'] = list(base['singletons'])
        demand = dict(kind='Access', access_kind='graph_query', id=len(self.demands), path=result,
                      guards=copy.deepcopy(self.guards), calls=list(self.stack),
                      file=node.loc.mod_path, line=node.loc.first_line,
                      column=node.loc.col_start,
                      scheduling='visit_projection' if self.visit else 'ordinary_access')
        self.demands.append(demand)
        return result

    def expr(self, node, env):
        if node is None:
            return None
        if isinstance(node, (u.Name, u.SpecialVarRef)):
            name = text(node)
            if name in env:
                return env[name]
            if name in self.types:
                return {'type_name': name}
            return None
        if isinstance(node, u.AtomUnit):
            return self.expr(node.value, env)
        if isinstance(node, u.EdgeRefTrailer):
            return self.query(node, env)
        if isinstance(node, u.AtomTrailer):
            base = self.expr(node.target, env)
            if not node.is_attr:
                # Choosing index zero is only projected when the full path is
                # singleton at runtime. Never substitute all rows for [0].
                if base and text(node.right).replace(' ', '') == '[0]':
                    base = copy.deepcopy(base)
                    base.setdefault('singletons', []).append(len(base['hops']))
                    return base
                self.expr(node.right, env)
            return None
        if isinstance(node, u.ListCompr):
            local = dict(env)
            for clause in node.compr:
                value = self.expr(clause.collection, local)
                if not isinstance(clause.target, u.Name) or clause.conditional:
                    raise Unresolved('Conditional/destructuring comprehension')
                local[clause.target.value] = value
            self.expr(node.out_expr, local)
            return None
        if isinstance(node, u.FuncCall):
            return self.call(node, env)
        if isinstance(node, u.BoolExpr):
            # Reads of the condition are dependencies in every expression
            # context. Never eagerly walk a short-circuited right operand.
            old = self.guards
            try:
                for index, value in enumerate(node.values):
                    self.expr(value, env)
                    if index + 1 < len(node.values):
                        condition = self.scalar(value, env)
                        self.guards = self.guards + [[condition, node.op.value == 'and']]
            finally:
                self.guards = old
            return None
        if isinstance(node, u.IfElseExpr):
            # No unconditional descent into both alternatives.
            raise Unresolved('Conditional expression requires selected-branch binding')
        if isinstance(node, u.CompareExpr) and len(node.rights) > 1:
            raise Unresolved('Chained comparison requires short-circuit binding')
        # Connections/deletions are graph effects, not ordinary expressions.
        if isinstance(node, (u.ConnectOp, u.DisconnectOp)):
            raise Unresolved('Graph mutation boundary')
        for child in children(node):
            self.expr(child, env)
        return None

    def argument(self, node, env):
        value = self.expr(node, env)
        if value is None:
            try:
                return {'scalar': self.scalar(node, env)}
            except Unresolved:
                pass
        return value

    def call(self, call, env):
        target = call.target
        callee = None
        receiver = None
        name = text(target)
        if isinstance(target, u.Name):
            if target.value == 'jobj' and self.builtin_jobj:
                args = list(call.params or [])
                if len(args) != 1 or isinstance(args[0], u.KWPair) and args[0].key.value != 'id':
                    raise Unresolved('Unsupported jobj argument binding')
                arg = args[0].value if isinstance(args[0], u.KWPair) else args[0]
                identity = self.scalar(arg, env)
                result = path('lookup')
                result['lookup_id'] = identity
                self.demands.append(dict(kind='Access', access_kind='lookup_by_id',
                    id=len(self.demands), path=copy.deepcopy(result), guards=copy.deepcopy(self.guards),
                    calls=list(self.stack), file=call.loc.mod_path, line=call.loc.first_line,
                    column=call.loc.col_start, scheduling='ordinary_access'))
                return result
            callee = self.functions.get(target.value)
            # Arguments are evaluated before the call, even at an unknown call.
            arguments = [self.argument(p.value if isinstance(p, u.KWPair) else p, env) for p in call.params or []]
            if callee is None:
                if target.value == 'cast' and len(arguments) == 2:
                    # typing.cast does not validate its type. Preserve identity
                    # but never infer a runtime receiver class from the cast.
                    return arguments[1]
                declared = self.types.get(target.value)
                data_constructor = declared is not None and declared.arch_type.value == 'obj' and not declared.get_methods() and not declared.base_classes
                if target.value in ('jid', 'len', 'sum', 'max', 'min', 'sorted', 'isinstance', 'cast') or data_constructor:
                    return None
                raise Unresolved('Unresolved call: ' + name)
        elif isinstance(target, u.AtomTrailer) and target.is_attr and isinstance(target.right, u.Name):
            receiver = self.expr(target.target, env)
            arguments = [self.argument(p.value if isinstance(p, u.KWPair) else p, env) for p in call.params or []]
            if receiver and receiver.get('node_type'):
                callee = self.methods.get((receiver['node_type'], target.right.value))
            if callee is None:
                raise Unresolved('Unresolved receiver/method: ' + name)
        else:
            raise Unresolved('Dynamic callee')
        if not isinstance(callee.signature, u.FuncSignature) or any(isinstance(p, u.KWPair) for p in call.params or []):
            raise Unresolved('Callee signature/keyword binding not supported')
        params = list(callee.signature.get_parameters())
        if len(params) != len(arguments):
            raise Unresolved('Argument binding does not match declaration')
        if id(callee) in [item[0] for item in getattr(self, '_active_calls', [])]:
            raise Unresolved('Recursive ordinary call')
        local = {'root': env['root']}
        if receiver:
            local['self'] = receiver
            # Implicit graph origins inside a node method refer to its node.
            local['here'] = receiver
        for param, value in zip(params, arguments):
            local[param.name.value] = value
        previous = getattr(self, '_active_calls', [])
        self._active_calls = previous + [(id(callee), name)]
        self.stack.append(name)
        try:
            before = len(self.rejections)
            result = self.block(self.body(callee), local)
            if len(self.rejections) != before:
                raise Unresolved('Callee prefix ended at an unresolved effect: ' + name)
            return result
        finally:
            self.stack.pop()
            self._active_calls = previous

    @staticmethod
    def body(ability):
        body = ability.body
        if isinstance(body, u.ImplDef):
            body = body.body
        if not isinstance(body, list):
            raise Unresolved('Missing function body')
        return body

    def block(self, statements, env):
        for stmt in statements:
            first_demand = len(self.demands)
            try:
                if isinstance(stmt, u.Assignment):
                    value = self.expr(stmt.value, env)
                    if len(stmt.target) != 1 or not isinstance(stmt.target[0], u.Name) or stmt.aug_op:
                        raise Unresolved('Nonlocal/augmented write boundary')
                    if value is None:
                        try:
                            value = {'scalar': self.scalar(stmt.value, env)}
                        except Unresolved:
                            pass
                    env[stmt.target[0].value] = value
                elif isinstance(stmt, u.VisitStmt):
                    old = self.visit
                    self.visit = True
                    try:
                        self.expr(stmt.target, env)
                    finally:
                        self.visit = old
                    # Enqueue is represented separately; no simulated method
                    # call or invented Access for visit xs.
                elif isinstance(stmt, u.IfStmt):
                    # Same Access/call traversal as assignments and returns.
                    # Extracting reads does not imply knowing the return value.
                    self.expr(stmt.condition, env)
                    if self.stack:
                        raise Unresolved('Callee guard receiver binding is not admitted yet')
                    condition = self.scalar(stmt.condition, env)
                    old = self.guards
                    self.guards = old + [[condition, True]]
                    self.block(stmt.body, dict(env))
                    self.guards = old + [[condition, False]]
                    other = stmt.else_body
                    if other is not None:
                        self.block([other] if isinstance(other, u.IfStmt) else other.body, dict(env))
                    self.guards = old
                    # No unproven reaching values after a branch merge.
                    raise Unresolved('Branch continuation requires a merged state')
                elif isinstance(stmt, (u.ReportStmt, u.ReturnStmt)):
                    value = self.expr(stmt.expr, env)
                    if isinstance(stmt, u.ReturnStmt):
                        return value
                elif isinstance(stmt, u.InForStmt):
                    value = self.expr(stmt.collection, env)
                    if not isinstance(stmt.target, u.Name) or stmt.else_body:
                        raise Unresolved('Destructured/else loop')
                    local = dict(env)
                    local[stmt.target.value] = value
                    self.block(stmt.body, local)
                    raise Unresolved('Loop continuation requires effect summary')
                elif isinstance(stmt, u.ExprStmt):
                    self.expr(stmt.expr, env)
                else:
                    raise Unresolved('Unsupported statement: ' + type(stmt).__name__)
            except Unresolved as exc:
                self.reject(stmt, str(exc))
                if not self.stack:
                    self.blocked.append(stmt)
                return None
            finally:
                if not self.stack and any(self.needs_live_guard(d['guards']) for d in self.demands[first_demand:]):
                    self.guard_wait_sites.append(stmt)
        return None

    @staticmethod
    def needs_live_guard(value):
        if not isinstance(value, list):
            return False
        if value and value[0] == 'node_isinstance':
            return value[1]['origin'] in ('lookup', 'local')
        return any(AccessCompiler.needs_live_guard(v) for v in value)

    def resumed_regions(self, ability, trigger, blocked):
        """Analyze suffixes using live bindings, never guessing branch outcomes.

        Hook coordinates name a statement BEFORE which the hook executes.
        Branch bodies and joins are distinct native control-flow locations.
        No loop/exception/function bodies are speculatively traversed here.
        """
        body = self.body(ability)
        sites, successors, unknown_branches = {}, {}, []
        names = set()
        for node in ability.flatten():
            if isinstance(node, u.Assignment):
                names.update(t.value for t in node.target if isinstance(t, u.Name))
        def scan(statements):
            for i, stmt in enumerate(statements):
                sites[id(stmt)] = (stmt, statements[i:])
                if i + 1 < len(statements):
                    successors[id(stmt)] = statements[i + 1]
                if isinstance(stmt, u.IfStmt):
                    try:
                        self.scalar(stmt.condition, {})
                    except Unresolved:
                        if stmt.body:
                            unknown_branches.append(stmt.body[0])
                        other = stmt.else_body
                        if isinstance(other, u.IfStmt):
                            unknown_branches.append(other)
                        elif other is not None and other.body:
                            unknown_branches.append(other.body[0])
                    scan(stmt.body)
                    other = stmt.else_body
                    if other is not None:
                        scan([other] if isinstance(other, u.IfStmt) else other.body)
        scan(body)
        # Retry type-dependent accesses at the native statement, after earlier
        # jobj/assignments have actually bound the object. No native fetch here.
        pending = list(unknown_branches) + list(self.guard_wait_sites)
        pending.extend(successors[id(s)] for s in blocked if id(s) in successors)
        seen, regions = set(), []
        while pending:
            start = pending.pop(0)
            if id(start) in seen or id(start) not in sites:
                continue
            seen.add(id(start))
            compiler = AccessCompiler(self.arch)
            env = {n: dict(path('local'), local_name=n, scalar=['local', n]) for n in names}
            env.update(here=path('here', trigger), root=path('root', 'Root'))
            compiler.block(sites[id(start)][1], env)
            pending.extend(successors[id(s)] for s in compiler.blocked if id(s) in successors)
            pending.extend(compiler.guard_wait_sites)
            demands = [d for d in compiler.demands if d['scheduling'] == 'ordinary_access']
            if not demands:
                continue
            regions.append(dict(id=len(regions), ability=ability.py_resolve_name(),
                trigger=trigger, file=start.loc.mod_path, line=start.loc.first_line,
                column=start.loc.col_start, placement='before_statement',
                binding='live_locals_after_native_control', demands=demands,
                rejections=compiler.rejections))
        return regions

    def compile(self):
        abilities = {}
        for ability in self.arch.get_methods():
            if not isinstance(ability.signature, u.EventSignature):
                continue
            names = ability.event_trigger_type_names() or []
            if not names and isinstance(ability.signature.arch_tag_info, u.Name):
                names = [ability.signature.arch_tag_info.value]
            if len(names) != 1:
                continue
            self.demands, self.rejections, self.stack, self.guards = [], [], [], []
            self.blocked = []
            self.guard_wait_sites = []
            name = ability.py_resolve_name()
            env = {'here': path('here', names[0]), 'root': path('root', 'Root')}
            try:
                self.block(self.body(ability), env)
            except Unresolved as exc:
                self.reject(ability, str(exc))
            abilities[name] = dict(trigger=names[0], demands=self.demands,
                                   rejections=self.rejections,
                                   resumed_regions=self.resumed_regions(ability, names[0], self.blocked))
        return dict(version=4, abilities=abilities,
                    contract='Access decides payload demand; Visit scheduling is separate. Unknown effects terminate speculative regions. Later native branch/body/join hooks bind live locals, without evaluating unknown conditions or reusing stale pre-call bindings. Loops and exception regions are not resumed yet.')


def compile_access_plan(arch, graph=None, regions=None):
    plan = AccessCompiler(arch).compile()
    plan['background_sql'] = compile_background_sql(plan, arch, graph)
    plan['sql_blocks'] = compile_sql_blocks(plan, arch, graph, regions or {})
    from jaclang.runtime.ttg_sqlregion import compile_catalog
    plan['sql_regions'] = compile_catalog(plan)
    from jaclang.runtime.ttg_visit_region_runtime import install_visit_catalog
    install_visit_catalog(plan, regions or {}, graph)
    from jaclang.runtime.ttg_recursive_call_runtime import compile_call_catalog
    recursive_calls = compile_call_catalog(plan, arch)
    if recursive_calls:
        plan['background_sql']['recursive_calls'] = recursive_calls
    return plan


def compile_sql_blocks(plan, arch, graph, regions):
    """Logical deterministic regions, independent of transport/query count.

    A certified graph traversal supersedes its ability-local projections. Its
    recursive activations bind ONE owner-scope instance, not one per Folder.
    Conditional members remain conditional; a catalog is never cache proof.
    """
    from hashlib import sha256
    from jaclang.runtime.ttg_output_tree import path_spec
    def digest(value):
        return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    source = digest([graph.walker_name if graph is not None else arch.name.value, text(arch)])
    catalog, trees, seen_certificates = {}, {}, set()
    programs = plan['background_sql']['programs']
    for tree in regions.get('regions', {}).values():
        if tree.get('kind') != 'output_tree' or tree.get('traversal') == 'visit_dependencies':
            continue
        if id(tree) in seen_certificates:
            continue
        seen_certificates.add(id(tree))
        ability = tree['ability']
        if tree.get('traversal') in ('effect_graph', 'access_dependencies'):
            abilities = [h['ability'] for h in tree['handlers']]
            members = [dict(member_id=str(r['rule_id']),
                native_shape_key=digest({k:r[k] for k in ('hops', 'predicates')}),
                required=True, line=r['line'], column=r['column'], ability=r['ability']) for r in tree['rules']]
            certificate = digest({k:v for k,v in tree.items()
                if k not in ('templates', 'native_rules', 'sql_block_id')})
            block_id = 'tree:' + digest([source, abilities, certificate])[:24]
            keys = [key for key in programs if key.split(':', 1)[0] in abilities]
            catalog[block_id] = dict(block_id=block_id, source_key=source, kind='output_tree',
                members=members, member_ids=[m['member_id'] for m in members],
                program_keys=keys, certificate_key=certificate, ability=ability, abilities=abilities)
            tree['sql_block_id'] = block_id
            trees.update({name:block_id for name in abilities})
            continue
        declaration = next(a for a in arch.get_methods() if a.py_resolve_name() == ability)
        members = []
        query_nodes = [node for statement in AccessCompiler.body(declaration)
                       for node in statement.get_all_sub_nodes(u.EdgeRefTrailer)]
        for node in query_nodes:
            try:
                spec = path_spec(node)
            except (ValueError, AttributeError, TypeError):
                continue
            if spec != {k: tree[k] for k in ('hops', 'predicates')}:
                continue
            members.append(dict(member_id=str(len(members)), native_shape_key=digest(spec),
                required=True, line=node.loc.first_line, column=node.loc.col_start))
        if not members:
            continue
        certificate = digest({k:v for k,v in tree.items()
                              if k not in ('templates', 'native', 'sql_block_id')})
        block_id = 'tree:' + digest([source, ability, certificate])[:24]
        keys = [key for key in programs if key.startswith(ability + ':')]
        catalog[block_id] = dict(block_id=block_id, source_key=source, kind='output_tree',
            members=members, member_ids=[m['member_id'] for m in members],
            program_keys=keys, certificate_key=certificate, ability=ability)
        tree['sql_block_id'] = block_id
        trees[ability] = block_id
    for key, program in programs.items():
        ability = key.split(':', 1)[0]
        if ability in trees:
            program['sql_block_id'] = trees[ability]
            continue
        if not program['demands'] or any(d['guards'] or d.get('recurrence') for d in program['demands']):
            # A list of conditional alternatives is not a determined runtime
            # block. Until selected-guard binding has a catalog certificate,
            # retain its existing guarded/native fallback without relabeling it.
            # A linear speculative overfetch certificate likewise does not prove
            # that native control consumes the whole chain (e.g. disengage).
            continue
        members = [dict(member_id=str(d['id']), native_shape_key=digest(d['path']),
                        required=not bool(d['guards']), line=d.get('line'), column=d.get('column'))
                   for d in program['demands']]
        block_id = 'finite:' + digest([source, key, members])[:24]
        catalog[block_id] = dict(block_id=block_id, source_key=source, kind='finite',
            members=members, member_ids=[m['member_id'] for m in members],
            program_keys=[key], certificate_key=None, ability=ability)
        program['sql_block_id'] = block_id
    return catalog


def scalar_value(spec, walker_facts, node_facts, origin, root, local_values=None, node_predicate=None):
    kind = spec[0]
    if kind == 'constant':
        return spec[1]
    if kind == 'node_isinstance':
        if node_predicate is None:
            raise Unresolved('Node type predicate requires a live binding')
        return node_predicate(spec[1], spec[2])
    if kind == 'local':
        value = (local_values or {}).get(spec[1])
        if local_values is None or spec[1] not in local_values or type(value) not in (bool, int, float, str, type(None)):
            raise Unresolved('Unavailable/nonprimitive live local scalar')
        return value
    if kind == 'field':
        facts = walker_facts if spec[1] == 'self' else node_facts
        if facts.get(spec[2] + '::unsafe') or spec[2] not in facts:
            raise Unresolved('Unavailable/unsafe scalar')
        value = facts[spec[2]]
        if type(value) not in (bool, int, float, str, type(None)):
            raise Unresolved('Nonprimitive scalar')
        return value
    if kind == 'identity':
        anchor = origin if spec[1] == 'here' else root
        if anchor is None:
            raise Unresolved('Missing identity')
        return anchor.id.hex
    if kind == 'not':
        return not scalar_value(spec[1], walker_facts, node_facts, origin, root, local_values, node_predicate)
    if kind in ('and', 'or'):
        for child in spec[1:]:
            value = scalar_value(child, walker_facts, node_facts, origin, root, local_values, node_predicate)
            if kind == 'and' and not value or kind == 'or' and value:
                return value
        return value
    if kind == 'compare':
        ops = {'Eq': operator.eq, 'NotEq': operator.ne, 'Lt': operator.lt,
               'LtE': operator.le, 'Gt': operator.gt, 'GtE': operator.ge}
        return ops[spec[1]](scalar_value(spec[2], walker_facts, node_facts, origin, root, local_values, node_predicate),
                            scalar_value(spec[3], walker_facts, node_facts, origin, root, local_values, node_predicate))
    raise Unresolved('Unknown scalar instruction')


def lookup_identity(spec, walker_facts, node_facts, origin, root, local_values=None):
    """Bind builtin jobj without invoking it or a user conversion method."""
    value = scalar_value(spec, walker_facts, node_facts, origin, root, local_values)
    if type(value) is not str:
        raise Unresolved('jobj ID is not an exact string')
    if value == 'root':
        if root is None:
            raise Unresolved('Missing user root')
        return root.id
    return UUID(value)


def prefetch_accesses(state, graph, scope, point, region=None, local_values=None):
    """Resolve ordinary Access paths and dispatch payload; never enqueue nodes."""
    from jaclang.runtime.ttg_continuation import continuation_type, known_node_fields
    from jaclang.runtime.ttg_dependencies import _trace_safe_storage
    from jaclang.runtime.archetype import Archetype, NodeArchetype
    from jaclang.runtime.graph_query import GraphQuery, QHop, QPred
    from jaclang.data.query_planner import resolve_ttg_path, _topology_node_ids
    from jaclang.runtime.ttg_dependency_prefetch import dispatch_fused_payload, model_ability_key
    if not state.fused_sql or graph.events[point].kind != 'entry' or scope.disengaged:
        return
    ability = graph.events[point].ability
    program = region if region is not None else graph.access_plan.get('abilities', {}).get(ability)
    if not program or not scope.path:
        return
    anchor = scope.path[-1]
    expected = continuation_type(scope.wlk, program['trigger'])
    if expected is None or type(anchor.archetype) is not expected:
        return
    if not _trace_safe_storage(type(scope.wlk)) or type(scope.wlk).__getattribute__ is not Archetype.__getattribute__:
        return
    if not _trace_safe_storage(expected) or expected.__getattribute__ is not NodeArchetype.__getattribute__:
        return
    mem = state.ctx.mem
    facts = known_node_fields(anchor.archetype)
    walker_facts = known_node_fields(scope.wlk)
    root = state.ctx.user_root
    def node_predicate(binding, type_name):
        """Prove builtin isinstance from existing objects; never materialize one."""
        wanted = continuation_type(scope.wlk, type_name)
        if type(wanted) is not type or not issubclass(wanted, NodeArchetype):
            raise Unresolved('Unsupported isinstance target')
        if binding['origin'] == 'local':
            if local_values is None or binding['local_name'] not in local_values:
                raise Unresolved('Unbound isinstance operand')
            value = local_values[binding['local_name']]
        elif binding['origin'] == 'lookup':
            uid = lookup_identity(binding['lookup_id'], walker_facts, facts, anchor, root, local_values)
            bound = mem.__mem__.get(uid)
            if bound is None or not bound.is_populated():
                raise DeferredGuard('isinstance awaits native object materialization')
            value = bound.archetype
        elif binding['origin'] in ('root', 'here'):
            bound = root if binding['origin'] == 'root' else anchor
            if bound is None:
                raise Unresolved('Missing instanceof origin')
            value = bound.archetype
        else:
            raise Unresolved('Unresolved isinstance operand')
        actual = type(value)
        if value is None or actual in (bool, int, float, str):
            return False
        if type(actual) is not type or not issubclass(actual, NodeArchetype) or not _trace_safe_storage(actual) or actual.__getattribute__ is not NodeArchetype.__getattribute__:
            raise Unresolved('Unsafe isinstance operand')
        return wanted in type.__getattribute__(actual, '__mro__')
    ids = []
    seen_paths = set()
    with mem._raw_lock:
        excluded = set(mem.__mem__) | set(mem.__raw_mem__) | state.submitted | set(mem._deleted)
    limit = state.max_length - len(state.submitted)
    if limit <= 0:
        return
    for demand in program['demands']:
        if demand['scheduling'] != 'ordinary_access':
            continue
        try:
            if any(bool(scalar_value(g, walker_facts, facts, anchor, root, local_values, node_predicate)) != wanted for g, wanted in demand['guards']):
                state.fusion['access_guard_skips'] += 1
                continue
            spec = demand['path']
            if spec['origin'] == 'lookup':
                origin_id = lookup_identity(spec['lookup_id'], walker_facts, facts, anchor, root, local_values)
            elif spec['origin'] == 'local':
                value = (local_values or {}).get(spec['local_name'])
                if not isinstance(value, NodeArchetype) or type(value).__getattribute__ is not NodeArchetype.__getattribute__ or not _trace_safe_storage(type(value)):
                    raise Unresolved('Live Access origin is not an ordinary node')
                # Only an already materialized object's existing native anchor.
                # Do not invoke a descriptor, fetch a node, or trust cast/type hints.
                bound = object.__getattribute__(value, '__dict__').get('__jac__')
                if bound is None or bound.archetype is not value or type(bound.id) is not UUID:
                    raise Unresolved('Live Access origin has no cached anchor')
                origin_id = bound.id
            else:
                origin = root if spec['origin'] == 'root' else anchor
                if origin is None:
                    continue
                origin_id = origin.id
            if demand.get('access_kind') == 'lookup_by_id':
                if origin_id not in excluded and len(ids) < limit:
                    ids.append(origin_id)
                    excluded.add(origin_id)
                    state.fusion['access_lookup_ids'] += 1
                else:
                    state.fusion['access_lookup_skips'] += 1
                continue
            if not spec['hops']:
                continue
            key = (origin_id, json.dumps(spec, sort_keys=True))
            if key in seen_paths:
                continue
            seen_paths.add(key)
            hops = []
            for hop in spec['hops']:
                edge = continuation_type(scope.wlk, hop['edge']) if hop['edge'] else None
                node = continuation_type(scope.wlk, hop['node']) if hop['node'] else None
                if hop['edge'] and edge is None or hop['node'] and node is None:
                    raise Unresolved('Unresolved Access type')
                hops.append(QHop(dir=hop['direction'], edge=edge, nd=node,
                                 preds=[QPred(field=f, op=o, value=v) for f, o, v in hop['predicates']]))
            query = GraphQuery([], hops=hops)
            # A static region may already have published this exact filtered
            # native path. Reuse its actor-bound, transaction-epoch cache before
            # constructing any SQL. Only skip if every payload is also covered.
            from jaclang.runtime.ttg_templates import cache_key
            from jaclang.data.query_planner import _acl_pushdown_root
            from jaclang.runtime.graph_walk import access_gated
            with mem._lock:
                mem.read_barrier()
                actor = _acl_pushdown_root(query, len(hops), mem)
                key_native = cache_key(query, [origin_id], actor)
                cached = mem.query_cache_get(key_native) if key_native is not None and (not access_gated() or actor is not None) else None
                if cached is not None and not cached[1] and all(pair[0] in excluded for pair in cached[0]):
                    state.fusion['access_cache_complete_skips'] += 1
                    continue
            if not any(hop['predicates'] for hop in spec['hops']):
                # Topology-only resolution does not materialize payload. Avoid
                # resolving already covered root/helper reads at every entry.
                cached_ids = _topology_node_ids(mem, [origin_id], query, len(hops))
                if cached_ids is not None and all(uid in excluded for uid in cached_ids):
                    state.fusion['access_cache_complete_skips'] += 1
                    continue
            for length in spec.get('singletons', []):
                rows = resolve_ttg_path(mem, GraphQuery([], hops=hops[:length]), origin_id, 1)
                if rows is None or len(rows) != 1:
                    raise Unresolved('Indexed Access prefix is not singleton')
            state.fusion['access_queries'] += 1
            rows = resolve_ttg_path(mem, query, origin_id, state.max_length)
            if rows is None:
                raise Unresolved('Access resolution declined')
            state.fusion['access_resolved_nodes'] += len(rows)
            for row in rows:
                uid = UUID(str(row[0]))
                if uid not in excluded and len(ids) < limit:
                    ids.append(uid)
                    excluded.add(uid)
        except DeferredGuard:
            state.fusion['access_guard_waits'] = state.fusion.get('access_guard_waits', 0) + 1
        except (Unresolved, ValueError, TypeError, KeyError) as exc:
            state.fusion['access_declines'] += 1
            state.fusion['access_last_decline'] = str(exc)
    if not ids:
        return
    plan = dict(origin=str(anchor.id), ability=ability, visit_event=point,
                demand_kind='Access', hops=[], ids=[], status='resolved',
                decisions=[], demanded=False, decision_ms=0.0, queue_position=0,
                candidate_at=perf_counter(), resolved_nodes=len(ids),
                site_key=model_ability_key(state, graph, ability) + ':access',
                ability_key=model_ability_key(state, graph, ability))
    state.plans.append(plan)
    dispatch_fused_payload(state, {len(state.plans) - 1: ids})
    state.fusion['access_payload_ids'] += len(ids)


def access_checkpoint(wlk, serialized, ability, region_id, owner):
    """A native-control-flow hook; never interprets or replays the condition."""
    from threading import get_ident
    from jaclang.runtime.ttg_dependency_prefetch import _active
    state = _active.get()
    if state is None or not (state.fused_sql or state.background_sql) or type(wlk) is not owner or state.owner_thread != get_ident():
        return
    from jaclang.runtime.osp_kernel import _current_scope
    from jaclang.runtime.ttg_checkpoints import _capture, cached_checkpoint_plan
    scope, capture = _current_scope(), _capture.get()
    if scope is None or capture is None or scope.wlk is not wlk or scope.disengaged or not scope.path:
        return
    graph, _ = cached_checkpoint_plan(capture, wlk, serialized)
    region = graph.access_plan['abilities'][ability]['resumed_regions'][region_id]
    # Read the original ability frame only after execution actually reaches
    # this location. No eager Name evaluation or getter calls in generated code.
    import sys
    local_values = sys._getframe(1).f_locals
    if state.background_sql:
        if state.background_run is not None:
            state.background_run.enqueue(graph, scope, graph.entries[ability], region, local_values)
        return
    state.fusion['access_resume_hooks'] = state.fusion.get('access_resume_hooks', 0) + 1
    prefetch_accesses(state, graph, scope, graph.entries[ability], region, local_values)


def with_access_checkpoint(emitter, statement, emitted) -> list:
    """Place hooks before exact source statements in their native CG block."""
    ability = statement.find_parent_of_type(u.Ability)
    if ability is None:
        implementation = statement.find_parent_of_type(u.ImplDef)
        if implementation is not None and isinstance(implementation.decl_link, u.Ability):
            ability = implementation.decl_link
    arch = ability.find_parent_of_type(u.Archetype) if ability is not None else None
    if ability is None or arch is None or arch.arch_type.value != 'walker':
        return emitted
    key = id(arch)
    if key not in emitter._ttg_plans:
        from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan
        plan = compile_checkpoint_plan(arch)
        emitter._ttg_plans[key] = (plan, json.dumps(plan, separators=(',', ':')))
    plan, serialized = emitter._ttg_plans[key]
    if not isinstance(ability.signature, u.EventSignature):
        cert = plan['access_plan'].get('background_sql', {}).get('recursive_calls', {}).get(ability.py_resolve_name())
        if cert is None:
            return emitted
        location = dict(file=statement.loc.mod_path, line=statement.loc.first_line,
                        column=statement.loc.col_start)
        phases = [phase for phase, field in (('entry', 'entry_location'), ('read', 'first_read_location'))
                  if cert[field] == location]
        n = emitter.nod
        hooks = []
        for phase in phases:
            module = n('Call', ['func', 'args', 'keywords'], [emitter.name_load('__import__'),
                [emitter.const_of('jaclang.runtime.ttg_recursive_call_runtime')],
                [n('keyword', ['arg', 'value'], ['fromlist', n('List', ['elts', 'ctx'],
                    [[emitter.const_of('recursive_checkpoint')], n('Load', [], [])])])]])
            function = n('Attribute', ['value', 'attr', 'ctx'], [module, 'recursive_checkpoint', n('Load', [], [])])
            call = n('Call', ['func', 'args', 'keywords'], [function,
                [emitter.name_load('self'), emitter.name_load(cert['origin_arg']),
                 emitter.const_of(serialized), emitter.const_of(ability.py_resolve_name()),
                 emitter.const_of(phase), emitter.name_load('__class__')], []])
            hooks.append(n('Expr', ['value'], [call], jac_node=statement))
        return [*hooks, *emitted]
    if ability.signature.event.value != 'entry':
        return emitted
    regions = plan['access_plan']['abilities'].get(ability.py_resolve_name(), {}).get('resumed_regions', [])
    matching = [r for r in regions if r['line'] == statement.loc.first_line and r['column'] == statement.loc.col_start and r['file'] == statement.loc.mod_path]
    if not matching:
        return emitted
    assert len(matching) == 1
    r = matching[0]
    n = emitter.nod
    module = n('Call', ['func', 'args', 'keywords'], [emitter.name_load('__import__'),
        [emitter.const_of('jaclang.runtime.ttg_access_plan')],
        [n('keyword', ['arg', 'value'], ['fromlist', n('List', ['elts', 'ctx'], [[emitter.const_of('access_checkpoint')], n('Load', [], [])])])]])
    function = n('Attribute', ['value', 'attr', 'ctx'], [module, 'access_checkpoint', n('Load', [], [])])
    call = n('Call', ['func', 'args', 'keywords'], [function,
        [emitter.name_load('self'), emitter.const_of(serialized), emitter.const_of(ability.py_resolve_name()), emitter.const_of(r['id']), emitter.name_load('__class__')], []])
    hook = n('Expr', ['value'], [call], jac_node=statement)
    return [hook, *emitted]


# Background SQL is a separate opt-in executor. Compiler work is performed only
# while emitting the checkpoint artifact; native statement execution is retained.
def _background_chain(ability, compiler, trigger):
    """One fixed hop; scalar output/cancellation never changes its target.

    This is a syntax certificate for speculative reads, not a walker interpreter.
    Counter cutoffs and early cancellation deliberately permit bounded overfetch.
    Unknown calls, mutation and additional visit sites reject the certificate.
    """
    visits = []
    def scalar(node):
        expression = ast.parse(text(node), mode='eval').body
        for item in ast.walk(expression):
            if not isinstance(item, (ast.Expression, ast.Constant, ast.Name, ast.Load,
                    ast.Attribute, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
                    ast.Add, ast.Sub, ast.Mult, ast.USub, ast.UAdd, ast.Not, ast.And,
                    ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                raise Unresolved('Unknown recurrence scalar/effect')
            if isinstance(item, ast.Name) and item.id not in ('self', 'here'):
                raise Unresolved('Unbound recurrence name')
    def walk(items):
        for stmt in items:
            if isinstance(stmt, u.VisitStmt):
                if stmt.else_body is not None or stmt.insert_loc is not None:
                    raise Unresolved('Non-tail queue insertion')
                visits.append(stmt)
            elif isinstance(stmt, u.Assignment):
                if len(stmt.target) != 1:
                    raise Unresolved('Unknown recurrence assignment')
                target = ast.parse(text(stmt.target[0]), mode='eval').body
                if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == 'self'):
                    raise Unresolved('Non-private recurrence write')
                scalar(stmt.value)
            elif isinstance(stmt, u.IfStmt):
                scalar(stmt.condition); walk(stmt.body)
                if stmt.else_body is not None:
                    walk([stmt.else_body] if isinstance(stmt.else_body, u.IfStmt) else stmt.else_body.body)
            elif isinstance(stmt, u.ReportStmt):
                scalar(stmt.expr)
            elif isinstance(stmt, u.DisengageStmt):
                pass
            else:
                raise Unresolved('Unknown recurrence statement')
    try:
        walk(compiler.body(ability))
        if len(visits) != 1:
            return None
        c = AccessCompiler(compiler.arch)
        c.visit = True
        c.query(visits[0].target, {'here':path('here',trigger), 'root':path('root','Root')})
        demand = c.demands[0]
        spec = demand['path']
        if spec['origin'] != 'here' or len(spec['hops']) != 1 or spec['hops'][0]['predicates']:
            return None
        if spec['hops'][0]['node'] not in (None, trigger):
            return None
        demand['recurrence'] = True
        demand['conditional_recurrence'] = any(isinstance(s, (u.IfStmt, u.DisengageStmt))
            for stmt in compiler.body(ability) for s in [stmt, *stmt.get_all_sub_nodes(u.IfStmt),
                                                        *stmt.get_all_sub_nodes(u.DisengageStmt)])
        demand['certificate'] = 'One fixed here-hop; ordinary scalar output/branch/cancel only. Native cutoff and disengage retained; bounded overfetch permitted. SQL continues only with one exact homogeneous successor.'
        return demand
    except (Unresolved, SyntaxError, AttributeError, TypeError):
        return None


def compile_background_sql(plan, arch=None, graph=None):
    from jaclang.data.sqlcompile import compile_query
    from jaclang.runtime.graph_query import GraphQuery, QHop, QPred
    from jaclang.runtime.ttg_templates import sql_descriptor
    import jaclang.sql as q
    programs = {}
    for ability, initial in plan['abilities'].items():
        regions = [copy.deepcopy(initial), *initial['resumed_regions']]
        declaration = next((a for a in arch.get_methods() if a.py_resolve_name() == ability), None) if arch is not None else None
        if declaration is not None:
            chain = _background_chain(declaration, AccessCompiler(arch), initial['trigger'])
            if chain is not None:
                regions[0]['demands'] = [chain]
        if graph is not None and declaration is not None:
            # Exact native visit hooks do not speculate across preceding output
            # or opaque helpers. Their path is reached by native control flow.
            for visit in declaration.get_all_sub_nodes(u.VisitStmt):
                event = next((e for e in graph.events if e.kind == 'visit' and e.ability == ability
                    and e.line == visit.loc.first_line and e.column == visit.loc.col_start), None)
                if event is None:
                    continue
                compiler = AccessCompiler(arch); compiler.visit = True
                try:
                    compiler.query(visit.target, {'here':path('here',initial['trigger']), 'root':path('root','Root')})
                except Unresolved:
                    continue
                regions.append(dict(id='visit:' + str(event.id), demands=compiler.demands))
        for region in regions:
            key = ability + ':' + str(region.get('id', -1))
            demands = []
            for demand in region['demands']:
                item = copy.deepcopy(demand)
                spec = item['path']
                if item['access_kind'] == 'lookup_by_id':
                    demands.append(item)
                    continue
                if not spec['hops'] or spec.get('singletons'):
                    continue  # Indexed prefixes require native singleton proof.
                hops = [QHop(dir=h['direction'],
                    edge=type(h['edge'], (), {}) if h['edge'] else None,
                    nd=type(h['node'], (), {}) if h['node'] else None,
                    preds=[QPred(field=f, op=o, value=v) for f,o,v in h['predicates']])
                    for h in spec['hops']]
                item['templates'] = {}
                for gated in (False, True):
                    compiled = compile_query(GraphQuery([], hops=hops), len(hops),
                        acl_root=str(UUID(int=1)) if gated else None)
                    if compiled.residual:
                        break
                    params = dict(compiled.params)
                    params.pop('origin')
                    slots = [('origin', q.DataType('text[]', False))]
                    for name in list(params):
                        if name.endswith('amu') or name.endswith('amt'):
                            params.pop(name)
                            slots.append((name, q.DataType('text', False)))
                    # The unbounded statement defines the exact native cache
                    # key; the emitted execution statement has a sentinel row.
                    native = q.CompiledSQL(sql=compiled.sql, params=params, slots=tuple(slots))
                    bounded = q.CompiledSQL(sql=compiled.sql + ' LIMIT 2049', params=params, slots=tuple(slots))
                    item['templates']['gated' if gated else 'open'] = {
                        'native': sql_descriptor(native), 'execute': sql_descriptor(bounded)}
                if len(item['templates']) == 2:
                    if item.get('recurrence'):
                        from jaclang.runtime.ttg_fusion_sql import compile_fused_region
                        rule = dict(event=0, origin='here', hops=[(h['edge'],h['node'],h['direction']) for h in spec['hops']])
                        item['linear'] = {}
                        item['linear_profiled'] = {}
                        if item.get('conditional_recurrence'):
                            item['region_templates'] = {}
                        for gated in (False, True):
                            actor = dict(uuid=q.slot('actor_uuid',q.uuid_type()),text=q.slot('actor_text',q.text_type())) if gated else None
                            item['linear']['gated' if gated else 'open'] = sql_descriptor(compile_fused_region(
                                dict(kind='linear', rules=[rule]), [], actor, 2048, template=True))
                            item['linear_profiled']['gated' if gated else 'open'] = sql_descriptor(compile_fused_region(
                                dict(kind='linear', rules=[rule]), [], actor, 2048,
                                template=True, probability_cutoff=True))
                            if item.get('conditional_recurrence'):
                                from jaclang.runtime.ttg_sqlregion import compile_region_sql
                                item['region_templates']['gated' if gated else 'open'] = sql_descriptor(
                                    compile_region_sql(rule, actor))
                    demands.append(item)
            pairs = []
            from jaclang.runtime.ttg_fusion_sql import compile_finite_pair
            # Bounded candidate search. Fusion legality is a compiler proof;
            # probability chooses among these artifacts, never proves legality.
            for left, right in zip(demands, demands[1:]):
                if len(pairs) >= 16:
                    break
                if any(d.get('recurrence') or d['access_kind'] != 'graph_query'
                       or d['path'].get('singletons')
                       or any(h['predicates'] for h in d['path']['hops']) for d in (left, right)):
                    continue
                rules = [dict(event=i, origin='here', hops=[(h['edge'], h['node'], h['direction'])
                         for h in d['path']['hops']]) for i, d in enumerate((left, right))]
                templates = {}
                for gated in (False, True):
                    actor = dict(uuid=q.slot('actor_uuid',q.uuid_type()),text=q.slot('actor_text',q.text_type())) if gated else None
                    fused = compile_finite_pair(dict(kind='batch', rules=rules), actor, 2048)
                    if fused is not None:
                        templates['gated' if gated else 'open'] = sql_descriptor(fused)
                if len(templates) == 2:
                    pairs.append(dict(ids=[left['id'], right['id']], templates=templates))
            # A finite deterministic region is a single logical block. Compile
            # its complete ID stage once; runtime never picks an arbitrary pair
            # from a three-member block. Unsupported shapes retain full native
            # demand descriptors and the existing separate-statement fallback.
            whole = None
            if demands and all(not d.get('recurrence') and not d['guards']
                    and d['access_kind'] == 'graph_query' and not d['path'].get('singletons')
                    and not any(h['predicates'] for h in d['path']['hops']) for d in demands):
                from jaclang.runtime.ttg_fusion_sql import compile_finite_block
                rules = [dict(event=i, origin='here', hops=[(h['edge'], h['node'], h['direction'])
                         for h in d['path']['hops']]) for i,d in enumerate(demands)]
                templates = {}
                for gated in (False, True):
                    actor = dict(uuid=q.slot('actor_uuid',q.uuid_type()),text=q.slot('actor_text',q.text_type())) if gated else None
                    fused = compile_finite_block(dict(kind='batch', rules=rules), actor, 2048)
                    if fused is not None:
                        templates['gated' if gated else 'open'] = sql_descriptor(fused)
                if len(templates) == 2:
                    whole = dict(ids=[d['id'] for d in demands], templates=templates)
            programs[key] = dict(trigger=initial['trigger'], demands=demands,
                                 fusion_pairs=pairs, finite_block=whole)
    return dict(version=1, max_rows=2048, programs=programs,
                contract='Finite emitted demands only; unsupported is native, never continuation interpretation')


def _background_plain_fields(value):
    """Capture exact primitives without invoking descriptors or user getters."""
    from jaclang.runtime.ttg_dependencies import _trace_safe_storage
    from jaclang.runtime.archetype import Archetype
    cls = type(value)
    if not _trace_safe_storage(cls) or cls.__getattribute__ is not Archetype.__getattribute__:
        raise Unresolved('Unsafe background capture receiver')
    result = {}
    for name, item in object.__getattribute__(value, '__dict__').items():
        if any(name in vars(base) and any('__get__' in vars(t) for t in type(vars(base)[name]).__mro__)
               for base in cls.__mro__):
            continue
        if type(item) in (str, int, float, bool, type(None)):
            result[name] = item
    return result


def _background_static_attribute(cls, name):
    """Ordinary-class metadata only; never invoke a class descriptor."""
    if type(cls) is not type:
        raise Unresolved('Custom type metaclass')
    for base in type.__getattribute__(cls, '__mro__'):
        namespace = type.__dict__['__dict__'].__get__(base, type(base))
        if name in namespace:
            return namespace[name]
    return None


def _background_safe_node_type(cls):
    from jaclang.runtime.archetype import Archetype, NodeArchetype
    from jaclang.runtime.ttg_dependencies import _trace_safe_storage
    return (type(cls) is type and NodeArchetype in type.__getattribute__(cls, '__mro__')
            and _trace_safe_storage(cls)
            and _background_static_attribute(cls, '__getattribute__') is
            _background_static_attribute(Archetype, '__getattribute__')
            and _background_static_attribute(cls, '__class__') is object.__dict__['__class__'])


def _background_loaded_node(anchor):
    from jaclang.runtime.archetype import NodeAnchor
    if type(anchor) is not NodeAnchor:
        return None
    fields = object.__getattribute__(anchor, '__dict__')
    value = fields.get('archetype')
    if ('edges' not in fields or type(fields.get('id')) is not UUID
            or not _background_safe_node_type(type(value))):
        return None
    return fields['id'], value


def _background_type_identity(binding, origin, root, walker, node, locals_, origins):
    """Only existing identities/exact captured string IDs, not guard evaluation."""
    kind = binding['origin']
    if kind == 'here':
        return str(UUID(str(origin)))
    if kind == 'root' and root is not None:
        return str(UUID(str(root)))
    if kind == 'local' and binding['local_name'] in origins:
        return str(origins[binding['local_name']])
    if kind == 'lookup':
        expr = binding['lookup_id']
        if expr[0] == 'constant':
            value = expr[1]
        elif expr[0] == 'field' and expr[1] in ('self', 'here'):
            facts = walker if expr[1] == 'self' else node
            value = None if facts.get(expr[2] + '::unsafe') else facts.get(expr[2])
        elif expr[0] == 'local':
            value = locals_.get(expr[1])
        else:
            raise Unresolved('Unsupported type-guard identity')
        if type(value) is str:
            if value == 'root' and root is not None:
                return str(UUID(str(root)))
            return str(UUID(value))
    raise Unresolved('Uncaptured type-guard identity')


def _background_type_fact_key(binding, name, identity):
    return json.dumps([binding, name], sort_keys=True, separators=(',', ':')), identity


def _background_capture_type_facts(program, wlk, anchor, root, mem, local_values,
                                   walker, node, locals_, origins):
    """One immutable bool per required safe populated-object type predicate."""
    from types import ModuleType
    import sys
    from jaclang.runtime.runtime import JacRuntime
    if type(type(wlk)) is not type:
        return ()
    namespace = type.__dict__['__dict__'].__get__(type(wlk), type)
    module_name = namespace.get('__module__')
    if type(module_name) is not str:
        return ()
    module = JacRuntime.loaded_modules.get(module_name) or sys.modules.get(module_name)
    if type(module) is not ModuleType:
        return ()
    declared = ModuleType.__getattribute__(module, '__dict__')
    facts = {}
    def collect(spec):
        if type(spec) is not list or not spec:
            return
        if spec[0] != 'node_isinstance':
            for item in spec[1:]:
                collect(item)
            return
        binding, name = spec[1:]
        try:
            wanted = declared.get(name)
            if not _background_safe_node_type(wanted):
                return
            identity = _background_type_identity(binding, anchor.id, root.id if root else None,
                                                 walker, node, locals_, origins)
            if binding['origin'] == 'local':
                value = (local_values or {}).get(binding['local_name'])
                if not _background_safe_node_type(type(value)):
                    return
                bound = object.__getattribute__(value, '__dict__').get('__jac__')
            elif binding['origin'] == 'here':
                bound = anchor
            elif binding['origin'] == 'root':
                bound = root
            else:
                bound = mem.__mem__.get(UUID(identity))  # Never Session.get/populate.
            loaded = _background_loaded_node(bound)
            if loaded is None or str(loaded[0]) != identity:
                return
            if binding['origin'] == 'local' and loaded[1] is not value:
                return
            key = _background_type_fact_key(binding, name, identity)
            facts[key] = wanted in type.__getattribute__(type(loaded[1]), '__mro__')
        except (Unresolved, ValueError, KeyError, TypeError):
            return  # Unknown is never a false fact (also for negated guards).
    for demand in program['demands']:
        for guard, wanted in demand['guards']:
            collect(guard)
    return tuple((key, identity, value) for (key, identity), value in facts.items())


_background_pools = {}
_background_pool_lock = __import__('threading').Lock()
_background_warmed = set()


def background_job_event(event):
    """Observer seam: primitive per-job events, never a pool-thread join handle."""
    pass


def background_job_submitted(future, event):
    """Observation-only Future binding; never join the persistent pool thread."""
    pass


def background_pool_state():
    """Noncreating inspection for cold/warm experiment labels."""
    with _background_pool_lock:
        return {workers: dict(capacity=workers * 2, threads=len(pool._threads))
                for workers,(pool,gate) in _background_pools.items()}


def _background_pool(workers):
    from concurrent.futures import ThreadPoolExecutor
    from threading import BoundedSemaphore
    workers = max(1, min(4, workers))
    with _background_pool_lock:
        if workers not in _background_pools:
            _background_pools[workers] = (
                ThreadPoolExecutor(max_workers=workers, thread_name_prefix='jac-sql'),
                BoundedSemaphore(workers * 2))
        return _background_pools[workers]


def _background_submit(pool, job):
    from contextvars import Context
    # Free-threaded Python may inherit Context at Thread creation. Enter an
    # empty Context for submit itself as well as each reused worker execution.
    return Context().run(pool.submit, Context().run, _background_work, job)


def warm_background_prefetch(cfg):
    """Prestart configured workers at application startup, without DB access."""
    run = getattr(cfg, 'run', None)
    if (run is None or str(getattr(run, 'prefetching', '')).strip().lower() != 'ttg_dependency'
            or int(getattr(run, 'prefetch_limit', 0) or 0) <= 0
            or not getattr(run, 'ttg_background_sql', False)
            or str(getattr(run, 'async_prefetch', '')) != 'thread'
            or str(getattr(run, 'ttg_prefetch_model', 'always')) not in ('always', 'probability')):
        return
    workers = max(1, min(4, int(getattr(run, 'prefetch_workers', 1) or 1)))
    pool, _ = _background_pool(workers)
    from contextvars import Context
    from threading import Barrier, Event
    with _background_pool_lock:
        if pool in _background_warmed:
            return
        ready, release = Barrier(workers + 1), Event()

        def started():
            ready.wait(timeout=10)
            release.wait(timeout=10)

        futures = []
        try:
            # Blocking startup tasks force all workers to exist; a series of
            # no-ops could run entirely on one thread. Neither thread birth nor
            # task execution inherits the startup caller's ContextVars.
            for _ in range(workers):
                futures.append(Context().run(pool.submit, Context().run, started))
            ready.wait(timeout=10)
        finally:
            release.set()
        for future in futures:
            future.result(timeout=10)
        _background_warmed.add(pool)


def _background_tree_query(job):
    """Select/bind the existing artifact without reading the private database."""
    from jaclang.runtime.ttg_templates import bind_template
    cert = job['tree']
    mode = 'gated' if job['actor'] else 'open'
    values = dict(origin=UUID(job['origin']), node_module=job['source_module'],
                  row_limit=job['limit'] + 1)
    if cert.get('traversal') == 'visit_dependencies':
        values.pop('node_module')
        values.update({'input_' + name: json.dumps(job['walker'][name]) for name in cert['self_inputs']})
        values.update({'module_' + str(i): job['graph_bindings'][name]['module'] for i,name in enumerate(cert['primitive_fields'])})
        values.update({'mean_' + str(rid): mean for rid,mean in job['visit_means'].items()})
        if cert.get('depth_profile'):
            values['depth_means'] = json.dumps(job['depth_means'])
        values.update(max_depth=cert['max_depth'], min_expected_visits=cert['min_expected_visits'])
        if cert.get('probe_depth_hint'):
            # A depth-L menu reads pages at source depths 0..L-1 and probes
            # only at 0..L-2. The Base seed-only cap is independent of L.
            stop = job.get('probe_stop', cert['max_depth'] + 1)
            values.update(max_depth=min(cert['max_depth'], stop), probe_stop=stop)
    if cert.get('traversal') == 'access_dependencies':
        values.pop('node_module')
        values.update({'input_' + name: json.dumps(job['walker'][name]) for name in cert['inputs']})
    if cert.get('traversal') == 'recursive_calls':
        values.pop('node_module')
        values.update({'input_' + name: json.dumps(job['walker'][name]) for name in cert['self_inputs']})
        if job.get('call_entry_only') and cert.get('entry_templates', {}).get(mode):
            if job['actor']:
                values.update(actor_uuid=UUID(job['actor']), actor_text=job['actor'])
            return bind_template(cert['entry_templates'][mode], values)
        values.update(adaptive=job['call_adaptive'], transition_mean=job['transition_mean'],
                      min_expected_visits=cert['min_expected_visits'], max_depth=cert['max_depth'])
    if cert.get('traversal') == 'effect_graph':
        values.pop('node_module')
        values.update({'module_' + str(i): job['graph_bindings'][h['source_type']]['module']
                       for i,h in enumerate(cert['handlers'])})
    if job['actor']:
        values.update(actor_uuid=UUID(job['actor']), actor_text=job['actor'])
    return bind_template(cert['templates'][mode], values)


def _background_tree_paths(reader, job, rows=None):
    """Prove the complete existing output-tree result before any publication."""
    from jaclang.runtime.ttg_templates import bind_template
    from jaclang.runtime.ttg_output_tree import validate_tree_rows
    from jaclang.data.query_planner import _query_cache_key
    cert = job['tree']
    mode = 'gated' if job['actor'] else 'open'
    if rows is None:
        compiled = _background_tree_query(job)
        rows = reader.rows(compiled.sql, compiled.params)
    if cert.get('traversal') == 'visit_dependencies':
        from jaclang.runtime.ttg_visit_region_runtime import visit_paths
        try:
            return visit_paths(job, rows)
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            return dict(declined='Visit dependency row proof: ' + str(exc))
    if cert.get('traversal') == 'access_dependencies':
        from jaclang.runtime.ttg_access_dependencies import dependency_paths
        return dependency_paths(job, rows)
    if cert.get('traversal') == 'recursive_calls':
        from jaclang.runtime.ttg_recursive_call_runtime import call_paths
        return call_paths(job, rows)
    if cert.get('traversal') == 'effect_graph':
        from jaclang.runtime.ttg_effect_graph import validate_graph_rows
        try:
            groups, source_types = validate_graph_rows(cert, rows, job['graph_bindings'], UUID(job['origin']), job['limit'])
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            return dict(declined='Effect graph row proof: ' + str(exc))
        puts, ids, seen = [], [], set(job['excluded'])
        for (source, rid), typed_pairs in groups.items():
            if rid < 0:
                continue
            pairs = tuple((p[0], p[1]) for p in typed_pairs)
            for name, descriptor in cert['native_rules'][mode][str(rid)].items():
                binds = {'origin': (str(source),)}
                for slot, dtype, nullable in descriptor['slots']:
                    if slot != 'origin': binds[slot] = job['actor']
                native = bind_template(descriptor, binds)
                key = _query_cache_key('ttg_path' if name == 'typed' else 'pairs', native.sql, native.params, 1)
                puts.append((key, tuple(typed_pairs) if name == 'typed' else (pairs, ())))
            alias = ('ttg_compiled_pairs_v1', (source,), job['graph_shapes'][rid], job['actor'])
            puts.append((alias, (pairs, ())))
            for uid, _ in pairs:
                if uid not in seen:
                    ids.append(uid); seen.add(uid)
        if len(ids) > job['limit']:
            return dict(declined='Effect graph payload budget')
        return dict(puts=puts, ids=ids, coverage=list(source_types), source_types=source_types,
                    path_count=sum(rid >= 0 for _, rid in groups), profile_paths=[])
    try:
        groups = validate_tree_rows(cert, rows, job['source_type'], job['source_module'],
            job['tree_fields'], UUID(job['origin']), job['limit'])
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        return dict(declined='Output tree row proof: ' + str(exc))
    puts, ids, seen, profile_paths = [], [], set(job['excluded']), []
    for source, typed_pairs in groups.items():
        pairs = tuple((p[0], p[1]) for p in typed_pairs)
        descriptors = cert['native'][mode]
        for name in ('typed', 'pairs'):
            descriptor = descriptors[name]
            binds = {'origin': (str(source),)}
            for slot,dtype,nullable in descriptor['slots']:
                if slot != 'origin':
                    binds[slot] = job['actor']
            native = bind_template(descriptor, binds)
            key = _query_cache_key('ttg_path' if name == 'typed' else 'pairs',
                                   native.sql, native.params, 1)
            puts.append((key, tuple(typed_pairs) if name == 'typed' else (pairs, ())))
        alias = ('ttg_compiled_pairs_v1', (source,), job['tree_shape'], job['actor'])
        puts.append((alias, (pairs, ())))
        if job.get('profile_enabled'):
            for member_id in job.get('sql_block_member_ids', ()):
                # No inferred tree depth: each actual source key is associated
                # with the one certified block and both native Access sites.
                profile_paths.append((member_id, 0, alias, key))
        for uid,_ in pairs:
            if uid not in seen and len(ids) < job['limit']:
                ids.append(uid); seen.add(uid)
    return dict(puts=puts, ids=ids, coverage=list(groups), profile_paths=profile_paths)


def _background_batch_demands(job, anchor, root):
    """Static binding only; keep demand order without executing abilities."""
    from jaclang.runtime.ttg_templates import bind_template
    facts = {(key, identity): value for key, identity, value in job.get('type_facts', ())}
    def node_predicate(binding, name):
        identity = _background_type_identity(binding, job['origin'], job['root'],
                                             job['walker'], job['node'], job['locals'], job['local_origins'])
        key = _background_type_fact_key(binding, name, identity)
        if key not in facts or type(facts[key]) is not bool:
            raise Unresolved('Missing immutable node type fact')
        return facts[key]
    prepared = []
    for demand in job['program']['demands']:
        try:
            if any(bool(scalar_value(g, job['walker'], job['node'], anchor, root,
                                     job['locals'], node_predicate)) != wanted for g,wanted in demand['guards']):
                continue
            spec = demand['path']
            if spec['origin'] == 'lookup':
                origin = lookup_identity(spec['lookup_id'], job['walker'], job['node'], anchor, root, job['locals'])
            elif spec['origin'] == 'local':
                origin = job['local_origins'][spec['local_name']]
            elif spec['origin'] == 'root':
                if root is None:
                    continue
                origin = root.id
            else:
                origin = anchor.id
            if demand['access_kind'] == 'lookup_by_id':
                prepared.append(dict(lookup=origin))
                continue
            descriptors = demand['templates']['gated' if job['actor'] else 'open']
            values = {'origin': (str(origin),)}
            for name,dtype,nullable in descriptors['execute']['slots']:
                if name != 'origin':
                    values[name] = job['actor']
            if demand.get('linear'):
                linear = demand['linear']['gated' if job['actor'] else 'open']
                bindings = dict(origin=UUID(str(origin)), source_type=job['source_type'],
                    source_module=job['source_module'], max_depth=job['limit'] - 1,
                    row_limit=2049)
                if job['actor']:
                    bindings.update(actor_uuid=UUID(job['actor']), actor_text=job['actor'])
                survival = job.get('profile_survival', {}).get(demand['id'])
                if job.get('sql_region') is not None:
                    from jaclang.runtime.ttg_sqlregion import validate_parameters
                    mean, threshold = validate_parameters(job['transition_mean'], job['min_expected_visits'])
                    linear = demand['region_templates']['gated' if job['actor'] else 'open']
                    bindings.update(transition_mean=mean, min_expected_visits=threshold)
                    bindings['max_depth'] = min(bindings['max_depth'], job['sql_region']['max_depth'])
                elif survival is not None:
                    from math import isfinite
                    if (type(survival) is not tuple or len(survival) > 64
                            or any(type(p) not in (float, int) or not isfinite(p) or not 0 <= p <= 1 for p in survival)):
                        raise Unresolved('Invalid probability profile')
                    linear = demand['linear_profiled']['gated' if job['actor'] else 'open']
                    bindings.update(profile_survival=survival, profile_min_survival=0.2)
                compiled = bind_template(linear, bindings)
            else:
                compiled = bind_template(descriptors['execute'], values)
            prepared.append(dict(demand=demand, spec=spec, origin=origin,
                                 values=values, descriptors=descriptors, compiled=compiled))
        except (Unresolved, ValueError, TypeError, KeyError):
            continue
    return prepared


def _background_work(job):
    if not job.get('profile_enabled'):
        return _background_work_impl(job)
    started = perf_counter()
    result = _background_work_impl(job)
    result['profile_worker_ms'] = (perf_counter() - started) * 1000
    return result


def _background_work_impl(job):
    """Only immutable capture and a private store cross the worker boundary."""
    from threading import get_ident
    from types import SimpleNamespace
    from jaclang.data.store import PgStore, ConnInfo, TxnIsolation
    from jaclang.data.pgwire import PgWireError
    from jaclang.runtime.ttg_templates import bind_template
    from jaclang.data.query_planner import _query_cache_key
    reader = None
    event = dict(job_id=job['job_id'], request_id=job['request_id'],
                 region=job['region'], actor=job['actor'], snapshot=job['snapshot'],
                 worker_thread=get_ident(), isolation=job['isolation'])
    event.update({k:job[k] for k in ('sql_block_id', 'sql_block_instance_id',
                  'sql_block_member_ids', 'sql_block_kind') if k in job})
    event.update({k:job[k] for k in ('sql_region_id', 'sql_region_instance_id', 'visit_means', 'visit_samples', 'depth_means', 'depth_samples', 'transition_mean', 'transition_samples',
                                   'min_expected_visits', 'sqlregion_estimator', 'learned_visit_means',
                                       'learned_transition_mean', 'visit_model_keys', 'transition_model_key',
                                       'prediction_min_samples') if k in job})
    try:
        background_job_event(dict(event, phase='started'))
        if job['cancel'].is_set():
            return dict(cancelled=True)
        # Bind immutable static demands before transport, without a Session.
        root = SimpleNamespace(id=UUID(job['root'])) if job['root'] else None
        anchor = SimpleNamespace(id=UUID(job['origin']))
        prepared = [] if job.get('tree') is not None else _background_batch_demands(job, anchor, root)
        queries = ([_background_tree_query(job)] if job.get('tree') is not None else
                   [item['compiled'] for item in prepared if 'lookup' not in item])
        paired = None
        whole = job['program'].get('finite_block')
        pair = whole or job.get('profile_pair')
        if pair is not None:
            items = [p for p in prepared if 'demand' in p and p['demand']['id'] in pair['ids']]
            # Both guarded bindings must actually be selected. Otherwise use
            # the original statements; never synthesize an inactive branch.
            if whole and (len(items) != len(pair['ids']) or len(items) != len(prepared)):
                raise Unresolved('Incomplete finite block binding')
            if len(items) == len(pair['ids']) and [p['demand']['id'] for p in items] == pair['ids']:
                prefix = 'block' if whole else 'pair'
                binds = {f'{prefix}_origin_{i}': UUID(str(p['origin'])) for i, p in enumerate(items)}
                if job['actor']:
                    binds.update(actor_uuid=UUID(job['actor']), actor_text=job['actor'])
                fused = bind_template(pair['templates']['gated' if job['actor'] else 'open'], binds)
                query_items = [p for p in prepared if 'lookup' not in p]
                positions = [query_items.index(p) for p in items]
                if positions == list(range(positions[0], positions[0] + len(items))):
                    queries[positions[0]:positions[-1]+1] = [fused]
                    paired = (positions[0], items)
        isolation = TxnIsolation.SERIALIZABLE if job['isolation'] == 'serializable' else TxnIsolation.SNAPSHOT_READ_ONLY
        import re
        if re.fullmatch(r'[0-9A-Fa-f]+-[0-9A-Fa-f]+-[0-9]+', job['snapshot']) is None:
            raise Unresolved('Invalid exported snapshot token')
        setup = [(f'BEGIN {isolation.value}', {}), ("SET LOCAL lock_timeout = '10s'", {})]
        if job['isolation'] == 'serializable':
            setup.append(('SET TRANSACTION READ ONLY', {}))
        snapshot_index = len(setup)
        # PostgreSQL requires a string literal for this control command. Keep
        # the pre-existing strict token check; all query values use Bind.
        setup.append(("SET TRANSACTION SNAPSHOT '" + job['snapshot'] + "'", {}))
        backend_index = len(setup)
        setup.append(('SELECT pg_backend_pid()', {}))
        if len(setup) + len(queries) > 64:
            return dict(declined='Static batch statement limit')
        # No foreground Store/Session or inherited ExecutionContext is used.
        # The Store/transaction stays job-local; the underlying connection is
        # exclusively checked out and reset by Store.close before reuse.
        reader = PgStore(conninfo=ConnInfo(**job['connection']), use_pool=True)
        try:
            first = reader.rows_batch(setup + [(q.sql, q.params) for q in queries], isolation=isolation)
        except PgWireError as exc:
            fields = next((a for a in exc.args if type(a) is dict), {})
            expired = (fields.get('C') == '42704' and fields.get('M') ==
                       'snapshot "' + job['snapshot'] + '" does not exist')
            source_exited = (fields.get('C') == '55000'
                and fields.get('M') == 'could not import the requested snapshot'
                and re.fullmatch(r'The source process with PID [1-9][0-9]* is not running anymore\.', fields.get('D', '')) is not None)
            batch = next((a for a in exc.args if type(a) is dict and 'statement_index' in a), {})
            if batch.get('statement_index') == snapshot_index and job['cancel'].is_set() and (expired or source_exited):
                background_job_event(dict(event, phase='cancelled', reason='expired_snapshot'))
                return dict(cancelled=True, reason='expired_snapshot_after_owner_cancel')
            raise
        backend = first[backend_index][0][0]
        path_rows = first[len(setup):]
        if paired is not None:
            index, items = paired
            unpacked = [[] for _ in items]
            arities = [None for _ in items]
            empties = set()
            seen_slots = set()
            for row in path_rows[index]:
                if len(row) != 8 or type(row[0]) is not int:
                    raise Unresolved('Invalid fused block row shape')
                slot = row[0]
                if slot not in range(len(items)) or UUID(str(row[1])) != items[slot]['origin']:
                    raise Unresolved('Invalid fused pair provenance')
                seen_slots.add(slot)
                if row[2] is None:
                    if any(v is not None for v in row[3:]) or unpacked[slot] or slot in empties:
                        raise Unresolved('Invalid fused empty path')
                    empties.add(slot)
                    continue
                if (slot in empties or int(row[6]) != len(unpacked[slot]) + 1
                        or int(row[7]) < 1):
                    raise Unresolved('Invalid fused pair provenance/order')
                if arities[slot] not in (None, int(row[7])):
                    raise Unresolved('Invalid fused pair cardinality')
                arities[slot] = int(row[7])
                unpacked[slot].append((row[2], row[3]))
            if seen_slots != set(range(len(items))):
                raise Unresolved('Missing fused pair branch (not an empty result)')
            if any(len(rows) > 2048 for rows in unpacked):
                return dict(overflow=True)
            if any(len(rows) != (arity or 0) for rows, arity in zip(unpacked, arities)):
                raise Unresolved('Incomplete fused pair')
            path_rows[index:index+1] = unpacked
        background_job_event(dict(event, phase='imported', backend_pid=int(backend),
                                  observation='after_setup_and_path_batch'))
        puts, ids, coverage, profile_paths = [], [], [], []
        seen = set(job['excluded'])
        root = SimpleNamespace(id=UUID(job['root'])) if job['root'] else None
        anchor = SimpleNamespace(id=UUID(job['origin']))
        if job.get('tree') is not None:
            tree_result = _background_tree_paths(reader, job, rows=path_rows[0])
            if 'declined' in tree_result:
                background_job_event(dict(event, phase='declined', kind='output_tree',
                                          reason=tree_result['declined']))
                return tree_result
            puts, ids, coverage = (tree_result[k] for k in ('puts', 'ids', 'coverage'))
            profile_paths = tree_result.get('profile_paths', [])
        path_index = 0
        for item in prepared:
            if job['cancel'].is_set():
                return dict(cancelled=True)
            try:
                if 'lookup' in item:
                    origin = item['lookup']
                    if origin not in seen and len(ids) < job['limit']:
                        ids.append(origin); seen.add(origin)
                    continue
                demand, spec, origin, values, descriptors = (item[k] for k in
                    ('demand', 'spec', 'origin', 'values', 'descriptors'))
                rows = path_rows[path_index]
                path_index += 1
                if len(rows) > 2048:
                    return dict(overflow=True)  # Never publish partial paths.
                if job.get('sql_region') is not None:
                    from jaclang.runtime.ttg_sqlregion import decode_region_rows
                    paths = decode_region_rows(rows, origin, job['source_type'], job['source_module'],
                                               min(job['limit'] - 1, job['sql_region']['max_depth']))
                elif demand.get('linear'):
                    groups, arities = {}, {}
                    for row in rows:
                        source = UUID(str(row[2]))
                        group = groups.setdefault((int(row[1]), source), [])
                        if row[3] is None:
                            if any(v is not None for v in row[4:]):
                                raise Unresolved('Invalid empty background path')
                        else:
                            count = int(row[8])
                            if int(row[7]) != len(group) + 1 or count <= 0 or arities.get((int(row[1]), source), count) != count:
                                raise Unresolved('Invalid background path order/cardinality')
                            arities[(int(row[1]), source)] = count
                            group.append((UUID(str(row[3])), UUID(str(row[4]))))
                    paths = []
                    for key,pairs in groups.items():
                        if len(pairs) != arities.get(key, 0):
                            raise Unresolved('Incomplete background path')
                        paths.append((key[1], tuple(pairs), key[0]))
                else:
                    paths = [(origin, tuple((UUID(str(r[0])), UUID(str(r[1])) if r[1] else None) for r in rows), 0)]
                for source,pairs,depth in paths:
                    native_values = dict(values, origin=(str(source),))
                    native = bind_template(descriptors['native'], native_values)
                    key = _query_cache_key('pairs', native.sql, native.params, len(spec['hops']))
                    puts.append((key, (pairs, ())))
                    shape = job['shapes'].get(demand['id'])
                    if shape is not None:
                        alias = ('ttg_compiled_pairs_v1', (source,), shape, job['actor'])
                        puts.append((alias, (pairs, ())))
                        if job.get('profile_enabled'):
                            profile_paths.append((demand['id'], depth, alias, key))
                    coverage.append(source)
                    for uid,_ in pairs:
                        if uid not in seen and len(ids) < job['limit']:
                            ids.append(uid); seen.add(uid)
            except (Unresolved, ValueError, TypeError, KeyError):
                if whole or job.get('sql_region') is not None:
                    raise  # A block's validated ID stage publishes atomically.
                continue  # Unsupported demand is a native miss.
        loaded = reader.load_full(ids, _batch_end=True)
        if job['cancel'].is_set():
            return dict(cancelled=True, profile_paths=profile_paths)
        path_count = tree_result.get('path_count', len(coverage)) if job.get('tree') is not None else len(coverage)
        background_job_event(dict(event, phase='completed', backend_pid=int(backend),
                                 paths=path_count, payloads=len(loaded),
                                 kind='output_tree' if job.get('tree') is not None else 'finite'))
        return dict(puts=puts, loaded=loaded, coverage=coverage,
                    path_count=path_count,
                    source_types=tree_result.get('source_types') if job.get('tree') is not None else None,
                    tree=job.get('tree') is not None,
                    profile_paths=profile_paths, profile_merged=paired is not None,
                    thread=get_ident(), backend_pid=int(backend))
    except Exception as exc:
        # An expired exporter or worker failure must never fail native business.
        background_job_event(dict(event, phase='failed', error=type(exc).__name__))
        return dict(error=type(exc).__name__ + ': ' + str(exc))
    finally:
        cleanup_errors = []
        if reader is not None:
            try:
                # Normal payload completion already reset/released the main
                # connection. Early cancellation/errors finish it here in one
                # ROLLBACK + DISCARD batch, before the Store's fallback close.
                reader._finish_read_batch([])
            except Exception as exc:
                cleanup_errors.append('reset: ' + str(exc))
                background_job_event(dict(event, phase='cleanup_failed', error=type(exc).__name__))
            try:
                reader.close()
            except Exception as exc:
                cleanup_errors.append('close: ' + str(exc))
                background_job_event(dict(event, phase='cleanup_failed', error=type(exc).__name__))
        if cleanup_errors:
            background_job_event(dict(event, phase='finished', cleanup_ok=False))
            return dict(error='Worker cleanup failed; result discarded: ' + '; '.join(cleanup_errors))
        background_job_event(dict(event, phase='finished', cleanup_ok=True))


def background_program(program, region_prediction=False):
    """Select a runtime projection without changing the shared compiler catalog.

    Base retains complete current-block reads but never expands a conditional
    recurrence through the old unprofiled linear CTE. Adaptive uses the existing
    certified SQLRegion. Deterministic blocks/trees keep their exact artifacts.
    """
    if program is None or region_prediction:
        return program
    if not program.get('sql_region') and not any(
            d.get('conditional_recurrence') for d in program.get('demands', ())):
        return program
    result = {key: value for key, value in program.items() if key != 'sql_region'}
    result['demands'] = [
        {key: value for key, value in demand.items()
         if key not in ('linear', 'linear_profiled', 'region_templates', 'recurrence')}
        if demand.get('conditional_recurrence') else demand
        for demand in program['demands']]
    return result


def payloads_resident(mem, ids):
    """Owner-side, no-I/O test for the two tiers used by Session.batch_get."""
    if not ids:
        return True
    with mem._raw_lock:
        loaded = getattr(mem, '__mem__', {})
        deleted = getattr(mem, '_deleted', ())
        for uid in ids:
            if uid is None or uid in deleted:
                return False
            anchor = loaded.get(uid)
            if anchor is not None:
                if not anchor.is_populated():
                    return False
            elif uid not in mem.__raw_mem__:
                return False
    return True


def _only_unbound_locals(program, origins):
    """Each such demand would be omitted by _background_batch_demands.

    A local list is not a bound scalar Node. Leave its native batch intact.
    """
    return bool(program['demands']) and all(
        d['path']['origin'] == 'local' and d['path']['local_name'] not in origins
        for d in program['demands'])


def _finite_block_cached(mem, block, program, shapes, actor, root, origins):
    """Skip a whole finite submission only with current, complete native evidence.

    Check all members, including empty paths. A pending job or a known origin
    alone proves neither full membership nor payload availability.
    """
    if (block.template.kind != 'finite' or block.epoch is not mem._query_cache
            or not block.epoch or not mem.store.in_txn()
            or mem._dirty or mem._deleted or mem._txn_changed
            or program.get('sql_region') or not program.get('demands')):
        return False
    from jaclang.data.query_planner import _query_cache_key
    from jaclang.runtime.ttg_templates import bind_template
    try:
        if (block.template.member_ids != tuple(str(d['id']) for d in program['demands'])
                or block.actor != (UUID(actor) if actor is not None else None)):
            return False
        for demand in program['demands']:
            if (demand['access_kind'] != 'graph_query' or demand.get('guards')
                    or demand.get('recurrence') or demand.get('linear')):
                return False
            spec = demand['path']
            if spec['origin'] == 'here':
                uid = block.origin
            elif spec['origin'] == 'root' and root is not None:
                uid = root.id
            elif spec['origin'] == 'local':
                uid = origins[spec['local_name']]
            else:
                return False
            shape = shapes.get(demand['id'])
            hit = None
            if shape:
                hit = mem.query_cache_get(('ttg_compiled_pairs_v1', (uid,), shape, actor))
            if hit is None:
                # Same unbounded descriptor and slot values as worker publication.
                native = demand['templates']['gated' if actor else 'open']['native']
                values = {name: actor for name, _, _ in native['slots']}
                values['origin'] = (str(uid),)
                query = bind_template(native, values)
                hit = mem.query_cache_get(_query_cache_key(
                    'pairs', query.sql, query.params, len(spec['hops'])))
            if hit is None or hit[1] or not payloads_resident(mem, [p[0] for p in hit[0]]):
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return block.epoch is mem._query_cache


def _background_wait_keys(job):
    """Known entry-origin aliases only; never guess recursive descendants.

    These are candidates for joining, not proof of a cache hit. Conditional
    pruning, declined proofs and overflow are decided by the existing worker.
    """
    from types import SimpleNamespace
    anchor = SimpleNamespace(id=UUID(job['origin']))
    root = SimpleNamespace(id=UUID(job['root'])) if job.get('root') else None
    keys = {}
    def add(origin, shape):
        if shape is not None:
            # Graph certificates retain an empty predicate tuple; native_shape
            # omits it. Preserve the original publication alias separately.
            native_shape = tuple(hop[:3] if len(hop) == 4 and not hop[3] else hop
                                 for hop in shape)
            native = ('ttg_compiled_pairs_v1', (origin,), native_shape, job['actor'])
            keys[native] = ('ttg_compiled_pairs_v1', (origin,), shape, job['actor'])
    if job.get('tree') is not None:
        for shape in job.get('graph_shapes', {}).values():
            add(anchor.id, shape)
        add(anchor.id, job.get('tree_shape'))
        cert = job['tree']
        if cert.get('traversal') == 'recursive_calls':
            # Only the first read after the helper guard is unconditional at
            # this origin. Later rules can depend on rows or a branch.
            from jaclang.runtime.ttg_recursive_call_runtime import call_query_key
            first = cert['rules'][0]
            if (first['rule_id'] == 0 and first['source_type'] == job['source_type']
                    and first['origin_rule'] is None and not first['conditional_transition']):
                try:
                    key = call_query_key(job, anchor.id, 0)
                except (KeyError, TypeError, ValueError):
                    return keys  # A failed optional join must not disrupt submission.
                keys[key] = key
        elif cert.get('traversal') == 'visit_dependencies' or cert.get('edge_handlers'):
            # Visit certificates publish native SQL keys, including node reads.
            # Bind only this entry source's rules, never descendant origins.
            # Join candidates do not bypass the worker's completeness checks.
            from jaclang.runtime.ttg_templates import bind_template
            from jaclang.data.query_planner import _query_cache_key
            mode = 'gated' if job['actor'] else 'open'
            for rule in cert['rules']:
                if rule['source_type'] != job['source_type'] or (
                        cert.get('traversal') != 'visit_dependencies' and not rule.get('edge_visit')):
                    continue
                descriptor = cert['native_rules'][mode][str(rule['rule_id'])]
                values = {'origin': (str(anchor.id),)}
                for j, (_, _, value, _) in enumerate(rule['predicates']):
                    values[f'h1np{j}v'] = job['walker'][value[1]] if value[0] == 'input' else value[1]
                for name, _, _ in descriptor['slots']:
                    if name not in values: values[name] = job['actor']
                native = bind_template(descriptor, values)
                key = _query_cache_key('pairs', native.sql, native.params, 1)
                keys[key] = key
    else:
        for demand in job['program']['demands']:
            try:
                spec = demand['path']
                if demand['access_kind'] == 'lookup_by_id':
                    continue
                if spec['origin'] == 'root':
                    if root is None:
                        continue
                    origin = root.id
                elif spec['origin'] == 'local':
                    origin = job['local_origins'][spec['local_name']]
                elif spec['origin'] == 'lookup':
                    origin = lookup_identity(spec['lookup_id'], job['walker'],
                        job['node'], anchor, root, job['locals'])
                else:
                    origin = anchor.id
                add(origin, job['shapes'].get(demand['id']))
            except (Unresolved, ValueError, TypeError, KeyError):
                continue
    return keys


class BackgroundSQLRun:
    """Owner-thread mailbox and snapshot lifetime; workers never access self."""
    def __init__(self, state):
        from threading import get_ident
        self.state, self.mem, self.owner = state, state.ctx.mem, get_ident()
        self.closed, self.exporting, self.draining = False, False, False
        self.snapshot, self.epoch, self.isolation = None, None, None
        self.pending, self.covered, self.raw_ids = {}, set(), set()
        self.tree_attempts = {}
        self.region_traces = {}
        self.call_traces = {}
        self.region_scopes = {}  # Strong references prevent owner-scope ID reuse.
        self.region_prediction = bool(getattr(state, 'sqlregion_prediction', False))
        self.region_estimator = getattr(state, 'sqlregion_estimator', 'learned')
        if self.region_estimator not in ('learned', 'constant_one'):
            raise ValueError('Unknown SQL region estimator: ' + str(self.region_estimator))
        self.block_wait = bool(getattr(state, 'block_wait', False))
        self.state.fusion.update(ttg_mode='adaptive' if self.region_prediction else 'base',
                                 region_prediction_enabled=self.region_prediction,
                                 sqlregion_estimator=self.region_estimator)
        from jaclang.runtime.ttg_sqlblock import BlockBindings
        self.block_bindings = BlockBindings(limit=256)
        self.block_templates = {}
        self.counts = dict(enqueued=0, duplicate_skips=0, queue_full=0, stale=0,
                           completed=0, published_paths=0, published_payloads=0,
                           snapshot_exports=0, native_declines=0, worker_errors=0,
                           tree_proofs=0, tree_publications=0, tree_cache_paths=0,
                           tree_declines=0)
        self.counts.update(finite_cache_skips=0, unbound_origin_skips=0,
                           block_wait_enabled=self.block_wait, block_wait_count=0,
                           block_wait_ns=0, block_wait_ready=0, block_wait_fallback=0)
        self.state.fusion['background_sql'] = self.counts
        self.counts['sql_blocks'] = self.block_bindings.summary
        self.mem._ttg_background_sql = self
        self.probability = None
        from jaclang.runtime.ttg_prefetch_model import ProbabilityPrefetch
        if type(getattr(state, 'model', None)) is ProbabilityPrefetch:
            from jaclang.runtime.ttg_probability_runtime import BackgroundProfile, default_model
            self.probability = BackgroundProfile(self, state.model.engine or default_model)
            self.counts['probability'] = self.probability.stats
            self.state.fusion.update(enabled=True, effective_mode='background_sql_probability',
                fallback_reason='', admission='Online exact-target demand/service and cost; certified SQL candidates only')

    def invalidate(self):
        # Called by native Session invalidation; no worker is allowed to mutate
        # the mailbox, raw memory, query cache, actor or exporting transaction.
        for future, record in list(self.pending.items()):
            record['cancel'].set()
            future.cancel()
        with self.mem._raw_lock:
            for uid in self.raw_ids:
                self.mem.__raw_mem__.pop(uid, None)
        self.raw_ids.clear()
        self.covered.clear()
        self.tree_attempts.clear()
        self.snapshot, self.epoch = None, None

    def _snapshot(self):
        import re
        from jaclang.data.store import PgStore, TxnIsolation
        mem = self.mem
        if self.closed or type(mem.store) is not PgStore or mem._dirty or mem._deleted or mem._txn_changed:
            return False
        if self.snapshot is not None and self.epoch is mem._query_cache and mem.store.in_txn():
            return True
        self.exporting = True
        try:
            with mem._lock:
                mem.read_barrier()  # Native owner only, before the export.
                if mem._dirty or mem._deleted or mem._txn_changed:
                    return False
                isolation = mem.store.txn_isolation()
                if isolation not in (TxnIsolation.SERIALIZABLE, TxnIsolation.SNAPSHOT_READ_ONLY):
                    return False
                token = mem.store.rows('SELECT pg_export_snapshot()', {})[0][0]
                if type(token) is not str or re.fullmatch(r'[0-9A-Fa-f]+-[0-9A-Fa-f]+-[0-9]+', token) is None:
                    return False
                self.snapshot, self.epoch = token, mem._query_cache
                self.isolation = 'serializable' if isolation is TxnIsolation.SERIALIZABLE else 'repeatable_read'
                self.counts['snapshot_exports'] += 1
                return True
        except Exception as exc:
            self.state.errors.append('Snapshot exporter failed: ' + type(exc).__name__ + ': ' + str(exc))
            self.counts['worker_errors'] += 1
            background_job_event(dict(phase='export_failed', request_id=self.state.cache_token,
                owner_thread=self.owner, error=type(exc).__name__))
            return False
        finally:
            self.exporting = False

    def enqueue(self, graph, scope, point, region=None, local_values=None, *, recursive=None, origin_anchor=None):
        from contextvars import Context
        from threading import Event, get_ident
        from jaclang.runtime.ttg_continuation import continuation_type
        if self.closed or get_ident() != self.owner or scope.disengaged or not scope.path:
            return
        self.drain()
        ability = graph.events[point].ability
        kind = graph.events[point].kind
        if str(point) in graph.access_plan.get('visit_dependency_points', {}):
            kind = 'visit'  # Passive confirmation; legacy trace stays a barrier.
        if kind not in ('entry', 'visit'):
            return
        region_id = region.get('id', -1) if region is not None else ('visit:' + str(point) if kind == 'visit' else -1)
        initial = graph.access_plan.get('background_sql', {}).get('programs', {}).get(ability + ':-1', {})
        if any(d.get('recurrence') for d in initial.get('demands', [])):
            region_id = -1  # Same static recurrence at entry and native visit.
        identity = (getattr(graph, '_model_prefix', graph.walker_name), ability, region_id)
        program = graph.access_plan.get('background_sql', {}).get('programs', {}).get(ability + ':' + str(region_id))
        program = background_program(program, self.region_prediction)
        tree = graph.interability_regions.get('regions', {}).get(str(graph.entries.get(ability)))
        if tree is not None and tree.get('kind') != 'output_tree':
            tree = None
        if tree is not None:
            identity = (identity[0], tree['ability'], 'output_tree', id(scope))
            trigger = next((h['source_type'] for h in tree.get('handlers', []) if h['ability'] == ability), tree['source_type'])
            program = dict(trigger=trigger, demands=[])
        if recursive is not None:
            tree = recursive
            identity = (identity[0], tree['helper_name'], 'recursive_calls', id(scope))
            program = dict(trigger=tree['source_type'], demands=[])
        visit_trace = None
        if tree is not None and tree.get('traversal') == 'visit_dependencies':
            if tree.get('probe_edge_type') and not self.region_prediction:
                # Base can fuse the seed's dependent batch, but cannot follow
                # a conditional visit. Only the seed hook may bind this block.
                if kind != 'entry' or region is not None or point != tree['entry'] or identity in self.tree_attempts:
                    return
                tree = dict(tree, max_depth=0, sql_block_id=tree['probe_block_id'])
            elif tree['conditional'] and not self.region_prediction:
                # Base has no conditional-region executor. Preserve native
                # reads instead of submitting per-Access speculative fallbacks.
                self.counts['conditional_base_native'] = self.counts.get('conditional_base_native', 0) + 1
                return
            if tree['conditional'] and self.region_prediction:
                from jaclang.runtime.ttg_visit_region_runtime import VisitRegionTrace, context_key
                from jaclang.runtime.ttg_sqlregion import default_visit_model
                visit_trace = self.region_traces.get(id(scope))
                if visit_trace is None:
                    visit_trace = VisitRegionTrace(tree, default_visit_model, context_key(tree, vars(scope.wlk)))
                    self.region_traces[id(scope)] = visit_trace
                    self.region_scopes[id(scope)] = scope
                    scope.ttg_visit_observer = visit_trace
                if kind == 'entry' and region is None:
                    visit_trace.entry(ability)
                elif kind == 'visit':
                    matches = [v for v in tree['visits'] if v['ability'] == ability and v['line'] == graph.events[point].line and v['column'] == graph.events[point].column]
                    if len(matches) == 1: visit_trace.confirm(matches[0]['rule_id'])
                    else: visit_trace.valid = False
                elif region is not None:
                    return
        sql_region = program.get('sql_region') if program and tree is None else None
        if sql_region is not None:
            from jaclang.runtime.ttg_sqlregion import VisitTrace
            trace = self.region_traces.get(id(scope))
            if trace is None:
                trace = VisitTrace()
                self.region_traces[id(scope)] = trace
                self.region_scopes[id(scope)] = scope
                scope.ttg_visit_observer = trace
            if kind == 'entry' and region is None:
                trace.entry(sql_region['transition_key'])
            elif kind == 'visit':
                trace.confirm()
            elif region is not None:
                return  # Resumed source hooks are not new native activations.
        if not program or (not program['demands'] and tree is None):
            self.counts['native_declines'] += 1
            return
        anchor = origin_anchor if recursive is not None else scope.path[-1]
        expected = continuation_type(scope.wlk, program['trigger'])
        if expected is None or type(anchor.archetype) is not expected:
            self.counts['native_declines'] += 1
            return
        # Bind before deduplication: cache-covered recursive native activations
        # belong to the same tree instance even when they launch no worker.
        from jaclang.runtime.graph_walk import access_gated
        root = self.state.ctx.user_root
        actor = str(root.id) if access_gated() else None
        try:
            bound_block = self._bind_sql_block(graph, tree or program, scope, anchor.id, actor)
        except (ValueError, TypeError, KeyError):
            self.counts['native_declines'] += 1
            return
        if (tree or program).get('sql_block_id') and bound_block is None:
            self.counts['native_declines'] += 1
            return  # Registry capacity/invalid catalog cannot silently relabel.
        if (recursive is not None and self.block_wait and not self.region_prediction
                and bound_block is not None and len(bound_block.template.members) == 1
                and len(recursive['rules'][0]['hops']) == 1
                and all(rule['conditional_transition'] for rule in recursive['rules'][1:])):
            # The recursive checkpoint immediately precedes the read. With no
            # region expansion there is neither another read to fuse nor work
            # to overlap. Keep the activation above, but avoid a worker round trip.
            self.counts['recursive_singleton_native'] = self.counts.get('recursive_singleton_native', 0) + 1
            return
        key = identity + (anchor.id,)
        if key in self.covered or any(r['region'] == identity for r in self.pending.values()):
            self.counts['duplicate_skips'] += 1
            return
        if tree is not None and recursive is None:
            if self.tree_attempts.get(identity) is self.mem._query_cache:
                self.counts['duplicate_skips'] += 1
                return
            if kind != 'entry' or point != tree['entry'] or region is not None:
                return
            self.tree_attempts[identity] = self.mem._query_cache
            if scope.ignores or scope.next_head < len(scope.next):
                self.counts['tree_declines'] += 1
                return
        try:
            facts = _background_plain_fields(anchor.archetype)
            walker = _background_plain_fields(scope.wlk)
            locals_, origins = {}, {}
            from jaclang.runtime.archetype import NodeArchetype
            from jaclang.runtime.ttg_dependencies import _trace_safe_storage
            for name,value in (local_values or {}).items():
                if type(value) in (str,int,float,bool,type(None)):
                    locals_[name] = value
                elif _background_safe_node_type(type(value)):
                    bound = object.__getattribute__(value, '__dict__').get('__jac__')
                    loaded = _background_loaded_node(bound)
                    if loaded is not None and loaded[1] is value:
                        origins[name] = loaded[0]
            from jaclang.runtime.graph_walk import access_gated
            root = self.state.ctx.user_root
            actor = str(root.id) if access_gated() else None
            # Standard access is a runtime-wide enforced contract in this
            # baseline. No custom-access implementation is eligible.
            from jaclang.data.ttg_acl import standard_node_access
            if not standard_node_access(expected):
                raise Unresolved('Nonstandard node access')
            from jaclang.runtime.ttg_frontier import template_type_matches
            shapes = {}
            tree_fields, tree_shape = None, None
            graph_bindings, graph_shapes, graph_types = None, None, None
            if tree is not None and tree.get('traversal') in ('effect_graph', 'access_dependencies', 'recursive_calls', 'visit_dependencies'):
                if self.probability is not None:
                    # Multi-shape whole-block probability feedback is a separate
                    # integration. Never feed fictitious homogeneous labels.
                    raise Unresolved('Effect graph probability feedback not yet supported')
                if self.mem._dirty or self.mem._deleted or self.mem._txn_changed:
                    raise Unresolved('Effect graph snapshot has native writes')
                self.counts['tree_proofs'] += 1
                if tree.get('traversal') == 'visit_dependencies':
                    from jaclang.runtime.ttg_visit_region_runtime import bind_visit
                    graph_bindings, graph_shapes, graph_types = bind_visit(tree, graph, scope.wlk, self.mem, scope)
                elif tree.get('traversal') == 'recursive_calls':
                    from jaclang.runtime.ttg_recursive_call_runtime import bind_call
                    graph_bindings, graph_shapes, graph_types = bind_call(tree, graph, scope.wlk, self.mem, scope)
                elif tree.get('traversal') == 'access_dependencies':
                    from jaclang.runtime.ttg_access_dependencies import bind_dependencies
                    graph_bindings, graph_shapes, graph_types = bind_dependencies(tree, graph, scope.wlk, self.mem, scope, root)
                else:
                    from jaclang.runtime.ttg_effect_graph import bind_graph
                    graph_bindings, graph_shapes, graph_types = bind_graph(tree, graph, scope.wlk, self.mem, scope, [root])
            elif tree is not None:
                from jaclang.runtime.ttg_dependencies import (
                    _trace_entry_handlers, _trace_node_effects, TraceEffects)
                from jaclang.runtime.ttg_output_tree import validate_effects, validate_node_effects
                validate_node_effects(expected)
                edge = continuation_type(scope.wlk, tree['hops'][0][0])
                if (not template_type_matches(edge, tree['hops'][0][0])
                        or not template_type_matches(expected, tree['hops'][0][1])):
                    raise Unresolved('Output tree type binding is unresolved')
                effects = TraceEffects()
                handlers = _trace_entry_handlers(graph, expected, effects)
                _trace_node_effects(graph, expected, effects)
                if effects.unknown or handlers != [tree['ability']]:
                    raise Unresolved('Output tree entry effects differ')
                if sorted(cb.name for cb in type(scope.wlk)._jac_exit_funcs_) != sorted(tree.get('exit_abilities', [])):
                    raise Unresolved('Output tree exit dispatch differs')
                if self.mem._dirty or self.mem._deleted or self.mem._txn_changed:
                    raise Unresolved('Output tree snapshot has native writes')
                self.counts['tree_proofs'] += 1
                try:
                    tree_fields = validate_effects(tree, scope.wlk, expected, self.mem, scope, [root])
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    raise Unresolved('Output tree effect proof: ' + str(exc)) from exc
                tree_shape = ((edge, expected, tree['hops'][0][2],
                               tuple(tuple(p) for p in tree['predicates'])),)
            for demand in program['demands']:
                shape = []
                cacheable = True
                for hop in demand['path']['hops']:
                    types = []
                    for token in (hop['edge'], hop['node']):
                        actual = continuation_type(scope.wlk, token) if token else None
                        if not template_type_matches(actual, token):
                            raise Unresolved('Unresolved or aliased background path type')
                        types.append(actual)
                    predicates = hop['predicates']
                    if predicates and not all(op == '==' and type(value) is bool for field,op,value in predicates):
                        cacheable = False
                    part = (*types, hop['direction'])
                    shape.append(part + (tuple(tuple(p) for p in predicates),) if predicates else part)
                shapes[demand['id']] = tuple(shape) if shape and cacheable else None
        except (Unresolved, ValueError, TypeError):
            self.counts['native_declines'] += 1
            if tree is not None:
                self.counts['tree_declines'] += 1
            return
        # Activation has already been bound. Avoid snapshot export, the queue
        # and the wait only for entirely covered, non-expanding blocks.
        if (self.block_wait and self.probability is None and tree is None
                and sql_region is None and bound_block is not None
                and bound_block.template.kind == 'finite'):
            if _only_unbound_locals(program, origins):
                self.counts['unbound_origin_skips'] += 1
                return
            if _finite_block_cached(self.mem, bound_block, program, shapes, actor, root, origins):
                self.counts['finite_cache_skips'] += 1
                return
        profile_records = []
        if self.probability is not None and sql_region is None:
            try:
                if bound_block is not None:
                    profile_records, program = self.probability.plan_block(identity, program, shapes,
                        anchor.id, root.id if root else None, origins, actor, bound_block,
                        immediate=kind == 'visit', tree_shape=tree_shape)
                else:
                    profile_records, program = self.probability.plan(identity, program, shapes,
                        anchor.id, root.id if root else None, origins, actor,
                        immediate=kind == 'visit')
            except (ValueError, TypeError, KeyError) as exc:
                self.probability.stats['errors'] += 1
                return  # Prediction failure only disables speculation.
            if not program['demands'] and not (tree is not None and program.get('block_admitted')):
                return
        pool, slots = _background_pool(self.state.workers)
        if not slots.acquire(blocking=False):
            self.counts['queue_full'] += 1
            return
        if not self._snapshot():
            slots.release()
            self.counts['native_declines'] += 1
            return
        if bound_block is not None and bound_block.epoch is not self.epoch:
            slots.release()
            self.counts['native_declines'] += 1
            return  # A native conflict recovery cannot rebind captured facts.
        if tree is not None:
            self.tree_attempts[identity] = self.epoch
        info = self.mem.store.conninfo
        with self.mem._raw_lock:
            excluded = tuple(set(self.mem.__mem__) | set(self.mem.__raw_mem__) | self.state.submitted)
        limit = min(16384, self.state.max_length - len(self.state.submitted))
        if limit <= 0:
            slots.release()
            return
        type_facts = _background_capture_type_facts(
            program, scope.wlk, anchor, root, self.mem, local_values,
            walker, facts, locals_, origins)
        job_id = self.state.cache_token + ':' + str(self.counts['enqueued'])
        cancel = Event()
        job = dict(job_id=job_id, request_id=self.state.cache_token, region=identity,
            actor=actor, snapshot=self.snapshot, isolation=self.isolation,
            origin=str(anchor.id), root=str(root.id) if root else None,
            walker=walker, node=facts, locals=locals_, local_origins=origins,
            source_type=expected.__name__, source_module=expected.__module__,
            program=program, excluded=excluded, limit=limit, cancel=cancel,
            shapes=shapes,
            tree=tree, tree_fields=tree_fields, tree_shape=tree_shape,
            connection={n:getattr(info,n) for n in ('host','port','user','password','database','unix_socket_dir')})
        if graph_bindings is not None:
            job.update(graph_bindings=graph_bindings, graph_shapes=graph_shapes)
        if tree is not None and tree.get('traversal') == 'visit_dependencies':
            means, samples, learned_means, model_keys = {}, {}, {}, {}
            if tree.get('probe_depth_hint'):
                from jaclang.runtime.ttg_visit_region_runtime import probe_stop
                job['probe_stop'] = probe_stop(tree, vars(scope.wlk), facts)
            min_samples = visit_trace.model.min_samples if visit_trace is not None else None
            for v in tree['visits']:
                rid = v['rule_id']
                model_keys[rid] = visit_trace.execution_key(rid) if visit_trace is not None else None
                estimate = visit_trace.model.estimate(model_keys[rid]) if visit_trace is not None else None
                learned_means[rid] = estimate.mean if estimate is not None and estimate.samples else None
                means[rid] = (1.0 if self.region_prediction and self.region_estimator == 'constant_one'
                              else learned_means[rid] if estimate is not None and estimate.samples >= min_samples else -1.0)
                samples[rid] = estimate.samples if estimate is not None else 0
            if tree.get('depth_profile'):
                depth_means, depth_samples = visit_trace.profile() if visit_trace is not None else ([], [])
                job.update(depth_means=[] if self.region_estimator == 'constant_one' else depth_means,
                           depth_samples=depth_samples)
            job.update(visit_means=means, visit_samples=samples,
                       learned_visit_means=learned_means, visit_model_keys=model_keys,
                       prediction_min_samples=min_samples, sqlregion_estimator=self.region_estimator)
            if tree['conditional'] and self.region_prediction:
                job.update(sql_region_id=tree['region_id'], sql_region_instance_id=self.state.cache_token+':'+str(id(scope)))
        if recursive is not None:
            from jaclang.runtime.ttg_call_prediction import default_call_model
            from jaclang.runtime.ttg_recursive_call_runtime import prediction_key
            model_key = prediction_key(recursive, walker)
            estimate = default_call_model.estimate(model_key)
            learned_mean = estimate.mean if estimate.samples else None
            mean = (1.0 if self.region_prediction and self.region_estimator == 'constant_one'
                    else learned_mean if estimate.samples >= default_call_model.min_samples else 1.0)
            if not 0 <= mean <= 1:
                slots.release()
                self.counts['native_declines'] += 1
                return
            job.update(call_adaptive=self.region_prediction,
                       call_entry_only=self.block_wait and not self.region_prediction,
                       transition_mean=mean,
                       learned_transition_mean=learned_mean, sqlregion_estimator=self.region_estimator,
                       transition_model_key=model_key, prediction_min_samples=default_call_model.min_samples,
                       transition_samples=estimate.samples, min_expected_visits=recursive['min_expected_visits'])
            if self.region_prediction:
                job['sql_region_id'] = recursive['region_id']
        if sql_region is not None:
            from jaclang.runtime.ttg_sqlregion import default_visit_model
            estimate = default_visit_model.estimate(sql_region['transition_key'])
            learned_mean = estimate.mean if estimate.samples else None
            mean = (1.0 if self.region_prediction and self.region_estimator == 'constant_one'
                    else learned_mean if estimate.samples >= default_visit_model.min_samples else 1.0)
            job.update(sql_region=sql_region, sql_region_id=sql_region['region_id'],
                       learned_transition_mean=learned_mean, sqlregion_estimator=self.region_estimator,
                       transition_model_key=sql_region['transition_key'], prediction_min_samples=default_visit_model.min_samples,
                       transition_mean=mean, transition_samples=estimate.samples,
                       min_expected_visits=sql_region['min_expected_visits'])
        if type_facts:
            job['type_facts'] = type_facts
        if bound_block is not None:
            job.update(sql_block_id=bound_block.template.block_id,
                       sql_block_instance_id=bound_block.instance_id,
                       sql_block_member_ids=tuple(m.member_id for m in bound_block.template.members),
                       sql_block_kind=bound_block.template.kind)
        if self.probability is not None and sql_region is None:
            job['profile_enabled'] = True
            job['profile_survival'] = {r.demand_id: self.probability.survival(r)
                for r in profile_records if any(d['id'] == r.demand_id and d.get('recurrence')
                                               for d in program['demands'])}
            pair = self.probability.choose_pair(program, profile_records) if bound_block is None else None
            if pair is not None:
                job['profile_pair'] = pair
        event = dict(phase='submitting', job_id=job_id,
            request_id=self.state.cache_token, region=identity, actor=actor,
            snapshot=self.snapshot, owner_thread=self.owner)
        event.update({k:job[k] for k in ('sql_block_id', 'sql_block_instance_id',
                      'sql_block_member_ids', 'sql_block_kind') if k in job})
        event.update({k:job[k] for k in ('sql_region_id', 'sql_region_instance_id', 'visit_means', 'visit_samples', 'depth_means', 'depth_samples', 'transition_mean', 'transition_samples',
                                       'min_expected_visits', 'sqlregion_estimator', 'learned_visit_means',
                                       'learned_transition_mean', 'visit_model_keys', 'transition_model_key',
                                       'prediction_min_samples') if k in job})
        background_job_event(event)  # Bind origin before a pool thread can run.
        try:
            future = _background_submit(pool, job)
        except Exception:
            slots.release()
            return
        future.add_done_callback(lambda _: slots.release())
        self.pending[future] = dict(key=key, region=identity, cancel=cancel,
                                    epoch=self.epoch, snapshot=self.snapshot, job_id=job_id,
                                    sql_block=bound_block,
                                    whole_finite=program.get('finite_block') is not None or sql_region is not None,
                                    graph_binding=(graph_types, graph_bindings) if graph_bindings is not None else None,
                                    recursive_calls=recursive is not None,
                                    visit_dependencies=tree is not None and tree.get('traversal') == 'visit_dependencies',
                                    tree_binding=(expected, tree_fields) if tree is not None else None)
        if self.block_wait and (bound_block is not None or (
                tree is not None and tree.get('traversal') == 'visit_dependencies'
                and tree.get('conditional') is True
                and tree.get('region_id') is not None
                and job.get('sql_region_id') == tree['region_id'])):
            self.pending[future]['wait_keys'] = _background_wait_keys(job)
        if self.probability is not None:
            self.probability.submitted(job, profile_records)
        self.counts['enqueued'] += 1
        event = dict(event, phase='submitted')
        background_job_event(event)
        background_job_submitted(future, event)

    def _bind_sql_block(self, graph, projection, scope, origin, actor):
        from jaclang.runtime.ttg_sqlblock import BlockMember, SQLBlockTemplate
        block_id = projection.get('sql_block_id')
        if block_id is None:
            return None  # Old serialized plans remain readable/native-safe.
        descriptor = graph.access_plan.get('sql_blocks', {}).get(block_id)
        if descriptor is None:
            return None
        cache_key = (descriptor['source_key'], block_id)
        template = self.block_templates.get(cache_key)
        if template is None:
            if len(self.block_templates) >= self.block_bindings.limit:
                return None
            template = SQLBlockTemplate(source_key=descriptor['source_key'], block_id=block_id,
                members=tuple(BlockMember(m['member_id'], m['native_shape_key'], m['required'])
                              for m in descriptor['members']), kind=descriptor['kind'],
                certificate_key=descriptor['certificate_key'])
            self.block_templates[cache_key] = template
        bound = self.block_bindings.bind(template, origin, actor, self.mem._query_cache,
                                        str(id(scope)))
        if bound is not None:
            self.block_bindings.record_activation(bound, origin,
                tuple(m.member_id for m in template.members))
        return bound

    def wait_for_query(self, key):
        """Join an already submitted block at an exact native demand.

        Waiting never submits work or promises coverage. Publication still goes
        through drain's epoch, row-proof and capacity checks; a missing key
        falls through to the unchanged native query. Workers own no Session.
        """
        from threading import get_ident
        from time import perf_counter_ns
        if (not self.block_wait or self.closed or self.exporting or self.draining
                or get_ident() != self.owner or key in self.mem._query_cache):
            return
        for future, record in list(self.pending.items()):
            if (key not in record.get('wait_keys', ())
                    or record['cancel'].is_set()
                    or record['epoch'] is not self.mem._query_cache
                    or not self.mem.store.in_txn()):
                continue
            started = perf_counter_ns()
            self.counts['block_wait_count'] += 1
            try:
                future.result()  # Future's condition releases the waiting thread.
            except Exception:
                pass  # drain records worker failures and preserves native fallback.
            finally:
                self.counts['block_wait_ns'] += perf_counter_ns() - started
            self.drain()  # Owner publication, not merely worker completion.
            published_key = record['wait_keys'][key]
            counter = 'block_wait_ready' if published_key in self.mem._query_cache else 'block_wait_fallback'
            self.counts[counter] += 1
            return

    def drain(self):
        from threading import get_ident
        if self.exporting or self.draining or self.closed or get_ident() != self.owner:
            return
        self.draining = True
        try:
            for future, record in list(self.pending.items()):
                if not future.done():
                    continue  # Only an explicitly matched demand may join a worker.
                del self.pending[future]
                if future.cancelled():
                    self.counts['stale'] += 1
                    continue
                try:
                    result = future.result()
                except Exception as exc:
                    self.counts['worker_errors'] += 1
                    self.state.errors.append(type(exc).__name__ + ': ' + str(exc))
                    continue
                if self.probability is not None:
                    self.probability.result(record, result)
                if record['cancel'].is_set() or record['epoch'] is not self.mem._query_cache or not self.mem.store.in_txn():
                    self.counts['stale'] += 1
                    continue
                if 'error' in result:
                    self.counts['worker_errors'] += 1
                    self.state.errors.append(result['error'])
                    continue
                if result.get('cancelled') or result.get('overflow') or result.get('declined'):
                    self.counts['native_declines'] += 1
                    if result.get('declined'):
                        self.counts['tree_declines'] += 1
                    continue
                # Publication is owner-only and all-or-nothing after complete
                # SQL validation. The worker never holds a Session reference.
                with self.mem._lock:
                    if result.get('tree') or record.get('whole_finite'):
                        # query_cache_put clears at the boundary even for an
                        # overwrite. Reserve every put, not just distinct keys.
                        if len(self.mem._query_cache) + len(result['puts']) > 4096:
                            self.counts['native_declines'] += 1
                            continue  # No mid-block capacity clear/partial publication.
                    if result.get('tree'):
                        from jaclang.runtime.ttg_output_tree import validate_cached_tree_sources
                        if record.get('recursive_calls'):
                            from jaclang.runtime.ttg_recursive_call_runtime import validate_cached_call_sources
                            validate_cached_tree_sources = validate_cached_call_sources
                        if record.get('visit_dependencies'):
                            from jaclang.runtime.ttg_visit_region_runtime import validate_cached_visit_sources
                            validate_cached_tree_sources = validate_cached_visit_sources
                        source, fields = record['tree_binding']
                        try:
                            if record.get('graph_binding') is not None:
                                types, bindings = record['graph_binding']
                                source_types = result.get('source_types')
                                if source_types is None or set(source_types) != set(result['coverage']):
                                    raise ValueError('Missing effect graph source proof')
                                for name, typ in types.items():
                                    validate_cached_tree_sources(self.mem, typ, bindings[name]['fields'],
                                        [uid for uid, n in source_types.items() if n == name])
                            else:
                                validate_cached_tree_sources(self.mem, source, fields, result['coverage'])
                        except (ValueError, TypeError, KeyError, AttributeError):
                            self.counts['tree_declines'] += 1
                            continue
                    for key,value in result['puts']:
                        self.mem.query_cache_put(key, value)
                    remaining = self.state.max_length - len(self.state.submitted)
                    for uid,row in list(result['loaded'].items())[:max(0,remaining)]:
                        self.mem.store_raw(uid, row)
                        self.raw_ids.add(uid)
                        self.state.submitted.add(uid)
                self.covered.add(record['key'])
                if record.get('sql_block') is not None:
                    self.block_bindings.record_coverage(record['sql_block'], result.get('coverage', []))
                if self.probability is not None:
                    self.probability.published(record, result['puts'])
                for uid in result.get('coverage', []):
                    self.covered.add(record['region'] + (uid,))
                self.counts['completed'] += 1
                self.counts['published_paths'] += result.get('path_count', len(result['puts']))
                self.counts['published_payloads'] += min(len(result['loaded']), max(0,remaining))
                if result.get('tree'):
                    self.counts['tree_publications'] += 1
                    self.counts['tree_cache_paths'] += result['path_count']
        finally:
            self.draining = False

    def close(self, scope_complete=True):
        self.drain()
        if self.call_traces:
            self.counts['recursive_calls'] = [trace.finish(scope_complete) for trace in self.call_traces.values()]
        if self.region_traces:
            self.counts['sql_regions'] = [trace.finish(scope_complete) for trace in self.region_traces.values()]
            for key, scope in self.region_scopes.items():
                if scope.ttg_visit_observer is self.region_traces[key]:
                    scope.ttg_visit_observer = None
            self.region_scopes.clear()
        if self.probability is not None:
            try:
                self.probability.close(scope_complete)
            except (ValueError, TypeError, KeyError):
                self.probability.stats['errors'] += 1
        self.closed = True
        self.invalidate()
        if getattr(self.mem, '_ttg_background_sql', None) is self:
            self.mem._ttg_background_sql = None
