"""Faithful executable Python reference of the pinned Java decision path.

Not execution of Java/Hibernate. Read-only Context caches results by object,
ADMIN action and EPerson. Fixed non-admin user and no group policies bound scope.
Entity eviction has no result effect in an immutable fixture and is not modeled
as extra DB work. Uncached policy/parent calls and cache hits are recorded.
"""
from collections import defaultdict
from .fixtures import ADMIN


class ReadOnlyContext:
    def __init__(self, fixture, user, today):
        self.nodes = {r['id']: r['fields'] for r in fixture['nodes']}
        self.edges = defaultdict(list)
        for e in fixture['edges']:
            self.edges[(e['source'], e['type'])].append(e['target'])
        self.user, self.today = user, today
        self.cache, self.trace = {}, []

    def cache_key(self, key):
        return key, ADMIN, self.user

    def policies(self, key):
        self.trace.append(('policies', key))
        return [self.nodes[p] for p in self.edges[(key, 'HasPolicy')] if self.nodes[p]['action'] == ADMIN]

    def matches(self, policy):
        # Decode the storage representation before the unchanged Java decisions.
        sd = policy['start_day'] if policy['has_start'] else None
        ed = policy['end_day'] if policy['has_end'] else None
        return ((sd is None or self.today >= sd) and (ed is None or self.today <= ed)
                and policy['subject'] == self.user)

    def parent(self, key):
        self.trace.append(('parent', key))
        # Community.getParentCommunities sorts by name; singleton in this subset.
        parents = sorted(self.edges[(key, 'ParentCommunity')], key=lambda p: self.nodes[p]['name'])
        return parents[0] if parents else None

    def is_admin(self, key):
        # Fixed system-admin false / authorization enabled. Java checks it first.
        if key is None:
            return False
        cache_key = self.cache_key(key)
        if cache_key in self.cache:
            self.trace.append(('cache', key))
            return self.cache[cache_key]
        for policy in self.policies(key):
            if self.matches(policy):
                self.cache[cache_key] = True
                return True
        parent = self.parent(key)
        if parent is not None:
            admin = self.is_admin(parent)
            self.cache[cache_key] = admin
            return admin
        self.cache[cache_key] = False
        return False


def run(fixture, operation, *, visit_model=False):
    context = ReadOnlyContext(fixture, operation['body']['user'], operation['body']['today'])
    targets = sorted(context.edges[(operation['target_key'], 'ChecksCommunity')],
                     key=lambda k: context.nodes[k]['position'])
    rows = []
    for target in targets:
        if not visit_model:
            allowed = context.is_admin(target)
        else:
            # Independent iterative model of the authored single-successor visit.
            pending, path, allowed = [target], [], False
            while pending:
                here = pending.pop(0)
                cache_key = context.cache_key(here)
                if cache_key in context.cache:
                    context.trace.append(('cache', here))
                    allowed = context.cache[cache_key]
                    break
                path.append(here)
                if any(context.matches(p) for p in context.policies(here)):
                    allowed = True
                    break
                parent = context.parent(here)
                if parent is not None:
                    pending.append(parent)
            for key in path:
                context.cache[context.cache_key(key)] = allowed
        rows.append(dict(key=target, admin=allowed))
    return {'rows': rows}, context
