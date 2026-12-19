"""Pure post-traversal assembly. No DB, Jac, cache, or network imports."""
from collections import defaultdict, deque

def assemble(bom_rows, item_rows, root_key, initial_cost):
    boms={}
    for row in bom_rows:
        key=row['key']
        if key in boms:raise ValueError('Duplicate collected BOM')
        boms[key]=row
    if root_key not in boms:raise ValueError('Root was not collected')
    children=defaultdict(list);parents=defaultdict(set);pending={key:set() for key in boms};seen=set()
    for row in item_rows:
        if row['key'] in seen:raise ValueError('Duplicate collected BOM Item')
        seen.add(row['key'])
        parent,child=row['parent'],row['child']
        if parent not in boms or child not in boms:raise ValueError('Incomplete BOM collection')
        children[parent].append(row);pending[parent].add(child);parents[child].add(parent)
    ready=deque(key for key,deps in pending.items() if not deps);costs={}
    while ready:
        key=ready.popleft();row=boms[key];quantity=row['quantity'] or 1.0
        cost=row['operating_cost']/quantity
        for item in sorted(children[key],key=lambda r:r['position']):
            cost+=item['stock_qty']/quantity*costs[item['child']]
        costs[key]=cost
        for parent in parents[key]:
            pending[parent].remove(key)
            if not pending[parent]:ready.append(parent)
    if len(costs)!=len(boms):raise ValueError('Cyclic BOM graph')
    return {'operating_cost':float(initial_cost)+costs[root_key]}
