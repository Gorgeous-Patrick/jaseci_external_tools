"""ERPNext version-15 unit operating-cost rollup, read-only numeric subset."""
node BOM { has key: str, operating_cost: float, quantity: float; }
node BOMItem { has key: str, stock_qty: float, docstatus: int, position: int; }
edge HasItem {}
edge SubAssembly {}
edge SuiteEntry {}

walker CostRollup {
    has initial_cost: float = 0.0, unit_costs: dict[str, float] = {};

    def unit_cost(current: BOM) -> float {
        if current.key in self.unit_costs { return self.unit_costs[current.key]; }
        quantity = current.quantity;
        if quantity == 0.0 { quantity = 1.0; }
        cost = current.operating_cost / quantity;
        items = [current ->:HasItem:->[?:BOMItem, docstatus==1]];
        items.sort(key=lambda (row: BOMItem) { row.position; });
        for item in items {
            children = [item ->:SubAssembly:->[?:BOM]];
            if len(children) != 1 { raise ValueError("BOM Item must reference one subassembly"); }
            cost += item.stock_qty / quantity * self.unit_cost(children[0]);
        }
        self.unit_costs[current.key] = cost;
        return cost;
    }

    can read with BOM entry {
        result = self.initial_cost + self.unit_cost(here);
        report {"operating_cost": result};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
 has roots: dict;
 can load with Root entry {
  if [-->] { raise ValueError("Fixture root is not empty"); }
  report import_graph({"BOM": BOM, "BOMItem": BOMItem}, {"HasItem": HasItem, "SubAssembly": SubAssembly, "SuiteEntry": SuiteEntry}, self.roots);
 }
}
walker SuiteInspect { has mapping: dict; can inspect with Root entry { report inspect_graph(self.mapping); } }
