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
    inline=(kind=='entry' and region is None and tree is not None and point==tree.get('entry') and _owner.begin(self,tree))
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
            if not inline and (self.mem._dirty or self.mem._deleted or self.mem._txn_changed):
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
            if not inline and (self.mem._dirty or self.mem._deleted or self.mem._txn_changed):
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
    if inline:
        if not _owner.stable(self):return
        owner_epoch=self.mem._query_cache
        if bound_block is not None and bound_block.epoch is not owner_epoch:return
    else:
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
        self.tree_attempts[identity] = owner_epoch if inline else self.epoch
    info = self.mem.store.conninfo
    with self.mem._raw_lock:
        excluded = tuple(set(self.mem.__mem__) | set(self.mem.__raw_mem__) | self.state.submitted)
    limit = min(16384, self.state.max_length - len(self.state.submitted))
    if limit <= 0:
        if not inline:slots.release()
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
    if inline:
        record=dict(key=key,region=identity,cancel=cancel,epoch=owner_epoch,snapshot=None,job_id=job_id,
                    sql_block=bound_block,whole_finite=True,graph_binding=(graph_types,graph_bindings) if graph_bindings is not None else None,
                    recursive_calls=False,visit_dependencies=tree.get("traversal")=="visit_dependencies",tree_binding=(expected,tree_fields))
        _owner.execute(self,job,record,owner_epoch)
        return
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

