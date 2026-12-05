"""Independent Python graph reference checked against the pinned SQLite port."""
from collections import Counter
from . import upstream_prepare as relational


def graph_reference(fixture, body):
    nodes = {row['id']: row for row in fixture['nodes']}
    def root_query(kind, predicate):
        return [row for row in fixture['nodes'] if row['type'] == kind and predicate(row['fields'])]
    def outgoing(origin, edge_type, target_type, predicate):
        return [nodes[edge['target']] for edge in fixture['edges']
                if edge['source'] == origin and edge['type'] == edge_type
                and nodes[edge['target']]['type'] == target_type
                and predicate(nodes[edge['target']]['fields'])]
    pages = root_query('Page', lambda p: p['page_namespace'] == body['namespace'] and p['page_title'] == body['title'])
    if not pages:
        raise relational.OracleAbort('invalid_page')
    # The fixture has one matching page. Constant-index semantics are exercised
    # in production; this oracle does not depend on compiler plan ordering.
    if len(pages) != 1:
        raise AssertionError('Fixture requires a unique namespace/title key')
    page = pages[0]
    p = page['fields']
    restrictions = root_query('PageRestriction', lambda r: r['pr_page'] == p['page_id'])
    blocks = root_query('IPBlock', lambda b: b['ipb_address'] == body['user_ip'])
    revisions = outgoing(page['id'], 'HasRevision', 'Revision',
                         lambda r: r['rev_id'] == p['page_latest'] and r['rev_page'] == p['page_id'])
    if not revisions:
        raise relational.OracleAbort('invalid_revision')
    if len(revisions) != 1:
        raise AssertionError('Fixture requires one latest revision candidate')
    revision = revisions[0]
    r = revision['fields']
    texts = outgoing(revision['id'], 'HasText', 'Text', lambda t: t['old_id'] == r['rev_text_id'])
    if not texts:
        raise relational.OracleAbort('missing_text')
    if len(texts) != 1:
        raise AssertionError('Fixture requires one selected text candidate')
    result = None if body['for_select'] else dict(userText=body['user_ip'], pageId=p['page_id'],
                oldText=texts[0]['fields']['old_text'], textId=r['rev_text_id'], revisionId=r['rev_id'])
    return result, dict(page=page['id'], restrictions=[x['id'] for x in restrictions],
                        ipblocks=[x['id'] for x in blocks], revision=revision['id'], text=texts[0]['id'],
                        read_count=5, graph_path=[page['id'], revision['id'], texts[0]['id']])


def reference(fixture, operation):
    if operation['walker'] != 'GetPageAnonymous':
        raise ValueError('This suite measures the original anonymous read only')
    result, proof = graph_reference(fixture, operation['body'])
    db = relational.database(fixture)
    try:
        relational_result = relational.execute(db, operation['walker'], operation['body'])
        if result != relational_result:
            raise AssertionError('Independent graph and pinned relational references disagree')
    finally:
        db.close()
    return result, proof


def validate_fixture(fixture):
    nodes = fixture['nodes']
    ids = [n['id'] for n in nodes]
    assert len(ids) == len(set(ids))
    assert all(e['source'] in ids and e['target'] in ids for e in fixture['edges'])
    triples = [(e['source'], e['type'], e['target']) for e in fixture['edges']]
    assert len(triples) == len(set(triples))
    fields = lambda kind: [n['fields'] for n in nodes if n['type'] == kind]
    pages, revisions, texts = fields('Page'), fields('Revision'), fields('Text')
    pk, rk, tk = ({r[k] for r in rows} for rows, k in ((pages, 'page_id'), (revisions, 'rev_id'), (texts, 'old_id')))
    assert not (pk & rk or pk & tk or rk & tk)
    assert len(pk) == 64 and len(rk) == len(tk) == 256
    assert len({(p['page_namespace'], p['page_title']) for p in pages}) == 64
    for page in pages:
        operation = dict(walker='GetPageAnonymous', body=dict(user_ip='192.0.2.42',
                         namespace=page['page_namespace'], title=page['page_title'], user_id=0, for_select=False))
        result, _ = reference(fixture, operation)
        assert len({result['pageId'], result['revisionId'], result['textId']}) == 3
        assert page['page_latest'] < max(r['rev_id'] for r in revisions if r['rev_page'] == page['page_id'])
    return dict(passed=True, type_counts=dict(Counter(n['type'] for n in nodes)),
                nodes=len(nodes), domain_edges=len(triples), actor_root_edges=len(nodes),
                reference_scope='64 page keys checked by independent graph and SQLite references; not native execution.')

