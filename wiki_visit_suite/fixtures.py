"""Deterministic fixtures; no compiler/runtime imports or measured results."""
import random

CASE = 'wikipedia/GetPageAnonymous/history64'
APP = 'wikipedia'
SCALE = 'history64'


def operations():
    return [dict(op_id=CASE, walker='GetPageAnonymous',
                 body=dict(user_ip='192.0.2.42', namespace=0, title='Graph Systems',
                           user_id=0, for_select=False))]


def make_fixture(app=APP, scale=SCALE, seed=42):
    if (app, scale) != (APP, SCALE):
        raise ValueError('Unknown declared Wikipedia case')
    nodes, edges = [], []
    def add(identity, kind, **fields):
        nodes.append(dict(id=identity, type=kind, fields=fields))
    def link(source, target, kind):
        edges.append(dict(source=source, target=target, type=kind))
    for i, name in enumerate(('Avery', 'Blair', 'Casey'), 1):
        add(f'user:{i}', 'WikiUser', user_id=i, user_name=name,
            user_touched='20260101000000', user_editcount=0)
    add('group:1', 'UserGroup', user_id=1, group_name='editor')
    for i in range(64):
        page_id = 1001 + 17 * i
        title = 'Graph Systems' if i < 2 else f'Wiki Page {i:03d}'
        namespace = 0 if i == 0 else (1 if i == 1 else i % 3)
        latest_history = 2  # Deliberately not the maximum revision ID.
        latest = 100001 + 101 * i + 7 * latest_history
        latest_text = f'Page {page_id}; history {latest_history}; selected payload.'
        add(f'page:{i}', 'Page', page_id=page_id, page_namespace=namespace,
            page_title=title, page_latest=latest, page_touched='20260101000000',
            page_is_new=0, page_is_redirect=0, page_len=len(latest_text))
        for history in range(4):
            revision_id = 100001 + 101 * i + 7 * history
            text_id = 900001 + 211 * i + 11 * history
            text = f'Page {page_id}; history {history}; selected payload.'
            add(f'text:{i}:{history}', 'Text', old_id=text_id, old_page=page_id,
                old_text=text, old_flags='utf-8')
            add(f'revision:{i}:{history}', 'Revision', rev_id=revision_id,
                rev_page=page_id, rev_text_id=text_id, rev_comment=f'History {history}',
                rev_minor_edit=history % 2, rev_user=1, rev_user_text='Avery',
                rev_timestamp=f'2026010100000{history}', rev_deleted=0,
                rev_len=len(text), rev_parent_id=0 if history == 0 else revision_id - 7)
            link(f'page:{i}', f'revision:{i}:{history}', 'HasRevision')
            link(f'revision:{i}:{history}', f'text:{i}:{history}', 'HasText')
        for restriction in ('edit', 'move'):
            add(f'restriction:{i}:{restriction}', 'PageRestriction', pr_page=page_id, pr_type=restriction)
        add(f'block:{i}', 'IPBlock', ipb_user=i + 1,
            ipb_address='192.0.2.42' if i == 0 else f'198.51.100.{i}', ipb_expiry='infinity')
    # Extra adjacency candidates are intentional. They do not satisfy the
    # original dynamic filters, and the full-state oracle retains them.
    for i in range(64):
        link(f'page:{i}', f'revision:{(i + 1) % 64}:2', 'HasRevision')
        link(f'revision:{i}:2', f'text:{i}:0', 'HasText')
    for user in (1, 2, 3):
        add(f'watch:{user}', 'Watch', wl_user=user, wl_namespace=0,
            wl_title='Graph Systems', wl_notificationtimestamp=None)
    rng = random.Random(seed)
    rng.shuffle(nodes)
    rng.shuffle(edges)
    return dict(nodes=nodes, edges=edges, metadata=dict(
        family='wikipedia', app=APP, scale=SCALE, seed=seed, pages=64, revisions_per_page=4,
        domain_nodes=len(nodes), domain_edges=len(edges), root_attachments=len(nodes),
        total_edges=len(edges) + len(nodes), dynamic_key_domains_disjoint=True,
        latest_is_not_maximum_revision=True, extra_nonmatching_adjacencies=128,
        scope='Fixed read-only research fixture; not a representative Wikipedia population.'))

