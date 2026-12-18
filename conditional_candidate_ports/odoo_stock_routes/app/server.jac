"""Odoo stock replenishment, one warehouse, direct locations, no transit."""
node StockLocation { has key: str, warehouse: str; }
node StockRule {
    has key: str, route_id: str, warehouse: str, priority: int, active: bool,
        action: str, method: str;
}
edge IncomingRule {}
edge SupplyFrom {}
edge SuiteEntry {}

walker SupplyVisit {
    has requested: list[str], product_routes: list[str], warehouse_routes: list[str],
        rules: list[str] = [], seen: set[str] = set();

    can choose with StockLocation entry {
        candidates = [->:IncomingRule:->[?:StockRule, active == True]];
        candidates.sort(key=lambda (r: StockRule) { r.priority; });
        routes: list[str] = [];
        # Only the first call receives explicit routes. Lists are ordered by route sequence.
        if not self.rules { routes.extend(self.requested); }
        routes.extend(self.product_routes);
        routes.extend(self.warehouse_routes);
        for route_id in routes {
            for warehouse_id in [here.warehouse, ""] {
                for rule in candidates {
                    if rule.action == "push" or rule.route_id != route_id or
                        rule.warehouse != warehouse_id { continue; }
                    if rule.key in self.seen { raise ValueError("Supply rule loop"); }
                    self.seen.add(rule.key);
                    self.rules.append(rule.key);
                    if rule.method == "make_to_stock" or rule.action not in ("pull", "pull_push") {
                        return;
                    }
                    locations = [rule ->:SupplyFrom:->[?:StockLocation]];
                    if len(locations) != 1 { raise ValueError("Missing rule source"); }
                    visit locations;
                    return;
                }
            }
        }
    }
}

walker SupplyRouteRead {
    has requested: list[str], product_routes: list[str], warehouse_routes: list[str];
    can read with StockLocation entry {
        walk = SupplyVisit(requested=self.requested, product_routes=self.product_routes,
                           warehouse_routes=self.warehouse_routes);
        walk spawn here;
        report {"rules": walk.rules};
    }
}
