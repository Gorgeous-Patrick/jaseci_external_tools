"""Declared relational business keys; no query or traversal oracle logic."""
import json

WIKI_KEYS = {
    'WikiUser': ('user_id',), 'UserGroup': ('user_id', 'group_name'),
    'Page': ('page_id',), 'PageRestriction': ('pr_page', 'pr_type'),
    'IPBlock': ('ipb_user', 'ipb_address', 'ipb_expiry'), 'Text': ('old_id',),
    'Revision': ('rev_id',), 'Watch': ('wl_user', 'wl_namespace', 'wl_title'),
    'RecentChange': ('rc_cur_id', 'rc_this_oldid'),
    'Log': ('log_page', 'log_params'),
}


def wiki_key(kind, fields):
    return kind + ':' + json.dumps([fields[k] for k in WIKI_KEYS[kind]], separators=(',', ':'), ensure_ascii=False)


def edge_sort(row):
    return json.dumps(row, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def root_edge(root, target):
    return dict(source='$root:' + root, target=target, type='GenericEdge', fields={}, undirected=False)
