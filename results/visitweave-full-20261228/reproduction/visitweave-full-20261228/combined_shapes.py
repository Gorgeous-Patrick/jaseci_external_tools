"""Classify the emitted protocol prototype projections, after timing only."""
import re


def wrap(legacy):
    def classify(statements, views):
        sql = [' '.join(s.strip().split()) for s in statements]
        if (len(sql)==4 and sql[0].startswith('BEGIN ') and 'SERIALIZABLE' in sql[0]
            and sql[1].startswith('SET LOCAL lock_timeout') and ' FROM anchors a WHERE a.id = ANY(' in sql[2]
            and 'a.arch_type =' in sql[2] and 'a.id::text' in sql[2] and 'FROM graph_types' in sql[3]):
            return 'control',['Begin, timeout, authenticated root pair and type map (one Ready)']
        if sql==['COMMIT','DISCARD ALL']:
            return 'control',['Release request transaction and reset session']
        if len(sql)==1 and 'JOIN anchors n1 ON ' in sql[0]:
            q=sql[0]
            if re.match(r"^SELECT (?:n1.id, )?n1.props->'[^']+'->'[^']+' FROM unnest\(",q):
                return 'combined',['Relationship and terminal scalar set']
            if q.startswith('SELECT n1.id, e1.id, n1.props, json_build_array(n1.arch_module,n1.fingerprint,n1.version,n1.src,n1.dst,n1.undirected) FROM ') and q.endswith((' ORDER BY e1.seq, e1.id',' ORDER BY f0.ord, e1.seq, e1.id')):
                return 'combined',['Relationship and compact typed target']
        if sql==['ROLLBACK','RESET ALL']:
            return 'control', ['Close and reset imported reader']
        if len(sql) == 1:
            edge_prefix = 'SELECT n1.id, e1.id, ' + ', '.join(
                ', '.join(alias+'.'+k for k in 'id kind arch_type arch_module fingerprint root_id src dst undirected props version'.split())+', NULL::text'
                for alias in ('n1','e1')) + ' FROM '
            if sql[0].startswith(edge_prefix) and 'JOIN anchors n1 ON ' in sql[0] and sql[0].endswith((' ORDER BY e1.seq, e1.id',' ORDER BY f0.ord, e1.seq, e1.id')):
                return 'combined', ['Relationship IDs with both node and edge payloads']
            from shape import MAPSQL
            mapping = ' '.join(MAPSQL.split())
            if sql[0] in ('SELECT '+mapping, 'SELECT pg_export_snapshot(), '+mapping):
                return 'control', ['Type metadata, possibly with snapshot export']
            if sql[0].startswith('SELECT n1.id, e1.id, n1.kind, n1.arch_type, n1.arch_module, n1.fingerprint, n1.root_id, n1.src, n1.dst, n1.undirected, n1.props, n1.version, NULL::text FROM '):
                if 'JOIN anchors n1 ON ' not in sql[0] or not sql[0].endswith((' ORDER BY e1.seq, e1.id',' ORDER BY f0.ord, e1.seq, e1.id')):
                    raise ValueError('Unexpected direct target shape')
                return 'combined', ['Relationship IDs and direct target payload']
            if sql[0].startswith('SELECT n1.id, e1.id FROM anchors e1 JOIN anchors n1 ON ') and ':vw_single' in sql[0] and sql[0].endswith(' ORDER BY e1.seq, e1.id'):
                return 'id', ['Single origin relationship IDs']
            if re.fullmatch(r'SELECT e\.id FROM anchors e WHERE e\.src=:vw_node OR e\.dst=:vw_node ORDER BY e\.seq, ?e\.id', sql[0]):
                return 'id', ['Deferred incident edge IDs']
            if sql[0].startswith('SELECT n1.id, e1.id FROM (SELECT (CAST(:origin AS uuid[]))[1] AS id, 1::bigint AS ord) AS f0 '):
                return 'id', ['One-origin read returning node and edge IDs']
        for i,q in enumerate(sql):
            if q.startswith('WITH vw_paths AS MATERIALIZED (') and q.endswith('SELECT * FROM vw_paths ORDER BY origin_id,rule_id,ord'):
                assert all(k in q for k in ('target_props','n.kind,n.fingerprint,n.root_id,n.src,n.dst,n.undirected,n.version','JOIN anchors n ON'))
            elif q.startswith(('SELECT a.*,b.* FROM (SELECT n.id AS target_id,','SELECT s.id,s.arch_type,s.arch_module,s.props,a.*,b.* FROM anchors s ')):
                assert q.count('FROM anchors e JOIN anchors n ON')==2 and q.count('n.props')>=2
                assert 'LEFT JOIN LATERAL' in q and ('ORDER BY a.edge_seq,a.edge_id,b.edge_seq,b.edge_id LIMIT ' in q or (q.startswith('SELECT a.*,b.*') and ') b ON TRUE LIMIT ' in q))
            else:
                continue
            if any(j!=i and t!='RESET ALL' and legacy([t],views)[0]!='control' for j,t in enumerate(sql)):
                raise ValueError('Unexpected statement in projected batch')
            return 'combined',['Projected ordered relationship and target payloads']
        candidates = [i for i,s in enumerate(sql) if s.startswith('WITH vw_paths AS MATERIALIZED (')]
        if not candidates:
            return legacy(statements, views)
        if len(candidates) != 1:
            raise ValueError('More than one combined query per batch')
        i, = candidates
        q = sql[i]
        if 'picked_edges AS (' in q:
            if not all(t in q for t in ['min(vw_order) AS vw_order FROM vw_paths','SELECT p.*,a.id, a.kind,','b.id, b.kind,','e.props AS edge_props','n.props AS target_props','LEFT JOIN anchors a ON a.id=k.target_id','LEFT JOIN anchors b ON b.id=j.edge_id ORDER BY p.vw_order']):
                raise ValueError('Unrecognized edge projection')
            for j, other in enumerate(sql):
                if j != i and other != 'RESET ALL' and legacy([other],views)[0] != 'control':
                    raise ValueError('extra data statement')
            return 'combined', ['Validated ordered paths with node and edge payloads']
        if ('min(v.vw_order) AS vw_order FROM vw_paths v' not in q or
                'SELECT p.*,a.id, a.kind, a.arch_type, a.arch_module, a.fingerprint,' not in q or
                'a.props, a.version, NULL::text FROM vw_paths p' not in q or
                not q.endswith('LEFT JOIN anchors a ON a.id=k.target_id ORDER BY p.vw_order') or
                not ('AS target_id' in q or 'target_id' in q and 'origin_id' in q)):
            raise ValueError('Unreviewed projection')
        for j, other in enumerate(sql):
            if j != i and other != 'RESET ALL' and legacy([other],views)[0] != 'control':
                raise ValueError('Additional data statement next to combined query')
        return 'combined', ['Ordered relationship rows with target anchor payload in one result']
    return classify


def attach(analyzer):
    load = analyzer.load_classifier
    def updated(*args, **kw):
        classifier, views = load(*args, **kw)
        classifier.classify_exchange = wrap(classifier.classify_exchange)
        return classifier, views
    analyzer.load_classifier = updated


def attach_external(bridge):
    module = bridge.module
    def updated(name, path):
        loaded = module(name, path)
        if name == '_large_external_scale_analyze':
            attach(loaded)
        return loaded
    bridge.module = updated
