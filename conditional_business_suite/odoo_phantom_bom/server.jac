"""Odoo phantom explosion: batch BFS preload with negative cache, then cached DFS."""
import math;
node Product { has key: str, is_service: bool, variant_values: list[str]; }
node ManufacturingBOM { has key: str, product_key: str, bom_type: str, active: bool, sequence: int, product_qty: float, uom_reference_units: float; }
node BOMLine { has key: str, bom_key: str, product_key: str, sequence: int, product_qty: float, uom_reference_units: float, rounding: float, variant_required: list[str], no_variant_required: list[str]; }
edge HasLine {}
edge Component {}
edge HasBOM {}
edge ForVariant {}

walker OdooExplode {
    has variant_key: str = "root:red", quantity: float = 1.0, never_values: list[str] = [];
    can run with Root entry {
        root_boms = [-->[?:ManufacturingBOM]]; assert len(root_boms) == 1;
        root_bom = root_boms[0];
        variants = [root_bom ->:ForVariant:->[?:Product, key == self.variant_key]]; assert len(variants) == 1;
        selected = variants[0];
        root_lines = sorted([root_bom ->:HasLine:->[?:BOMLine]], key=lambda (a: BOMLine) { (a.sequence, a.key); });
        product_nodes = [root_lines ->:Component:->[?:Product]];
        products: dict = {p.key: p for p in product_nodes};
        lines_by_bom: dict = {root_bom.key: root_lines};
        product_boms: dict = {};
        current: list = list(products.values());
        preload_batches: list = [];
        bom_query_batches: list = [];
        while current {
            unique: dict = {p.key: p for p in current if p.key not in product_boms};
            current = list(unique.values());
            if not current { break; }
            preload_batches.append(sorted([p.key for p in current]));
            eligible = [p for p in current if not p.is_service];
            found: list = [];
            if eligible {
                bom_query_batches.append(sorted([p.key for p in eligible]));
                found = [eligible ->:HasBOM:->[?:ManufacturingBOM, active == True, bom_type == "phantom"]];
            }
            chosen: dict = {};
            for bom in sorted(found, key=lambda (b: ManufacturingBOM) { (b.sequence, b.key); }) {
                # Fixture is the explicit one-active-product-specific-BOM subset.
                chosen[bom.key] = bom;
            }
            for p in current { product_boms[p.key] = None; }
            for p in eligible {
                matches = [bom for bom in chosen.values() if bom.product_key == p.key];
                if matches { product_boms[p.key] = matches[0]; }
            }
            selected_boms = list(chosen.values());
            level_lines: list = [];
            if selected_boms { level_lines = [selected_boms ->:HasLine:->[?:BOMLine]]; }
            for bom in selected_boms { lines_by_bom[bom.key] = sorted([line for line in level_lines if line.bom_key == bom.key], key=lambda (a: BOMLine) { (a.sequence, a.key); }); }
            next_products: list = [];
            if level_lines { next_products = [level_lines ->:Component:->[?:Product]]; }
            for p in next_products { products[p.key] = p; }
            current = [p for p in next_products if p.key not in product_boms];
        }
        boms_done: list = [{"bom": root_bom.key, "quantity": self.quantity, "product_context": selected.key, "parent_line": None}];
        lines_done: list = [];
        skipped: list = [];
        queue: list = [{"line": line, "product": selected, "quantity": self.quantity, "parent_line": None, "path": []} for line in root_lines];
        while queue {
            item = queue.pop(0); line = item["line"]; parent_product = item["product"];
            other_valid = all(value in parent_product.variant_values for value in line.variant_required);
            never_valid = not line.no_variant_required or any(value in self.never_values for value in line.no_variant_required);
            path = item["path"] + [line.key];
            if not other_valid or not never_valid { skipped.append(path); continue; }
            line_quantity = item["quantity"] * line.product_qty;
            bom = product_boms[line.product_key];
            if bom is not None {
                converted = line_quantity / bom.product_qty * line.uom_reference_units / bom.uom_reference_units;
                product = products[line.product_key];
                queue = [{"line": child, "product": product, "quantity": converted, "parent_line": line.key, "path": path} for child in lines_by_bom[bom.key]] + queue;
                boms_done.append({"bom": bom.key, "quantity": converted, "product_context": parent_product.key, "parent_line": line.key});
            } else {
                rounded = math.ceil(line_quantity / line.rounding) * line.rounding;
                lines_done.append({"line": line.key, "product": line.product_key, "quantity": rounded, "product_context": parent_product.key, "parent_line": item["parent_line"], "path": path});
            }
        }
        report {"boms_done": boms_done, "lines_done": lines_done, "skipped_paths": skipped, "preload_batches": preload_batches, "bom_query_batches": bom_query_batches, "cached_product_keys": sorted(list(product_boms.keys()))};
    }
}
import from native_seed { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(root); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry { report import_graph({"Product": Product, "ManufacturingBOM": ManufacturingBOM, "BOMLine": BOMLine}, {"HasLine": HasLine, "Component": Component, "HasBOM": HasBOM, "ForVariant": ForVariant}, self.roots); }
}
walker SuiteInspect { has mapping: dict; can inspect with Root entry { report inspect_graph(self.mapping); } }
