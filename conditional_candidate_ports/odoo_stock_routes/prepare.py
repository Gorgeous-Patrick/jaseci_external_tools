"""Native suite adapter, constructed graph and reference for odoo_stock_routes."""
import sys
from ..common import Candidate, Graph, SIZES, op, project, tree_tables

APP = "odoo_stock_routes"
NODES = ("StockLocation", "StockRule")
EDGES = ("IncomingRule", "SupplyFrom")
HELPERS = ("SupplyVisit",)
TYPES = {"SuiteEntry": ("Root", "StockLocation"),
         "IncomingRule": ("StockLocation", "StockRule"),
         "SupplyFrom": ("StockRule", "StockLocation")}


def operations(scale):
    return [op(name, "loc0", "SupplyRouteRead", requested=explicit,
               product_routes=product, warehouse_routes=wh)
            for name, explicit, product, wh in [
                ("stock", ["stock"], ["standard"], ["fallback"]),
                ("buy", ["buy"], ["standard"], ["fallback"]),
                ("two_steps", ["fast"], ["stock"], ["fallback"]),
                ("through", [], ["standard"], ["fallback"]),
                ("generic", [], [], ["fallback"]),
                ("no_match", [], ["disabled"], [])]]


def make_fixture(scale="moderate", seed=42):
    depth = (4, 8, 14)[SIZES.index(scale)]
    g = Graph()
    for n in range(depth + 1):
        g.node(f"loc{n}", "StockLocation", warehouse="WH")
    g.edge("@actor", "SuiteEntry", "loc0")
    for i in range(depth):
        src = f"loc{i + 1}"

        def rule(route, priority, action="pull", method="make_to_order", wh="WH", active=True):
            key = f"{i}-{route}-{priority}"
            g.node(key, "StockRule", route_id=route, warehouse=wh, priority=priority,
                   active=active, action=action, method=method)
            g.edge(f"loc{i}", "IncomingRule", key)
            if action in ("pull", "pull_push"):
                g.edge(key, "SupplyFrom", src)

        # Even terminal make-to-stock rules have real upstream source locations.
        rule("stock", 10, method="make_to_stock")
        rule("buy", 10, action="buy")
        rule("fast", 10, action="pull_push")
        rule("standard", 1, action="push")
        rule("standard", 2, method="make_to_stock", wh="")
        rule("standard", 10, action="pull" if i % 2 == 0 else "pull_push")
        rule("standard", 20, method="make_to_stock")
        rule("fallback", 5, method="make_to_stock", wh="")
        rule("disabled", 1, active=False)
    return g.finish(APP, scale, seed, supply_depth=depth, warehouses=1)


def validate_fixture(f):
    rows, out = project(f, TYPES)
    ranks, selected = set(), set()
    for n in f["nodes"]:
        if n["type"] == "StockLocation":
            dst = n["id"]
            for key in out[dst, "IncomingRule"]:
                rule = rows[key]
                rank = (dst, rule["route_id"], rule["warehouse"], rule["priority"])
                assert rank not in ranks and key not in selected
                selected.add(key)
                ranks.add(rank)
                assert len(out[key, "SupplyFrom"]) == int(rule["action"] in ("pull", "pull_push"))
    return dict(rules=len(selected), locations=len(rows) - len(selected))


def reference(f, operation):
    rows, out = project(f, TYPES)
    b = operation["body"]
    def chain(location, explicit, history):
        # Choose lexicographic minimum, independently of the walker's ordered loops.
        routes = explicit + b["product_routes"] + b["warehouse_routes"]
        warehouse = rows[location]["warehouse"]
        valid = [rows[k] for k in out[location, "IncomingRule"]
                 if rows[k]["active"] and rows[k]["action"] != "push"
                 and rows[k]["route_id"] in routes and rows[k]["warehouse"] in (warehouse, "")]
        if not valid:
            return list(history)
        choice = min(valid, key=lambda r: (routes.index(r["route_id"]),
                                            r["warehouse"] != warehouse, r["priority"]))
        key = choice["key"]
        if key in history:
            raise ValueError("Supply rule loop")
        history = (*history, key)
        if choice["method"] != "make_to_stock" and choice["action"] in ("pull", "pull_push"):
            src, = out[key, "SupplyFrom"]
            return chain(src, [], history)
        return list(history)
    return {"rules": chain(operation["target_key"], b["requested"], ())}


def adapter(app=APP, scale="moderate", seed=42):
    return Candidate(sys.modules[__name__], app, scale, seed)


def prepare_case(app, scale, seed, directory):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
