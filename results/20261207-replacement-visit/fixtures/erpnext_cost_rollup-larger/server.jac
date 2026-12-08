"""ERPNext cost rollup: visit collects unique rows, pure assembly stays in HTTP."""
import from assemble { assemble }
node BOM { has key: str, operating_cost: float, quantity: float; }
node BOMItem { has key: str, stock_qty: float, docstatus: int, position: int; }
edge HasItem {}
edge SubAssembly {}
edge SuiteEntry {}

walker CostCollect {
    has bom_rows: list[dict] = [], item_rows: list[dict] = [],
        owners: dict[str, str] = {}, seen: set[str] = set();
    can bom with BOM entry {
        if here.key in self.seen { return; }
        self.seen.add(here.key);
        self.bom_rows.append({"key": here.key, "operating_cost": here.operating_cost,
            "quantity": here.quantity});
        items = [->:HasItem:->[?:BOMItem, docstatus==1]];
        for item in items { self.owners[item.key] = here.key; }
        visit items;
    }
    can item with BOMItem entry {
        children = [->:SubAssembly:->[?:BOM]];
        if len(children) != 1 { raise ValueError("BOM Item must reference one subassembly"); }
        self.item_rows.append({"key": here.key, "parent": self.owners[here.key],
            "child": children[0].key, "stock_qty": here.stock_qty, "position": here.position});
        visit children;
    }
}
walker CostRollup {
    has initial_cost: float = 0.0;
    can read with BOM entry {
        collected = CostCollect();
        collected spawn here;
        report assemble(collected.bom_rows, collected.item_rows, here.key, self.initial_cost);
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
