"""OFBiz nonvirtual/no-substitution manufacturing explosion; normalized date ticks."""
node Product { has key: str, product_type: str, is_virtual: bool = False; }
node ProductAssoc { has key: str, to_key: str, assoc_type: str, sequence: int, from_tick: int, thru_tick: int, quantity: float, scrap_percent: float | None = None; }
node ProductFacility { has key: str, facility_id: str, minimum_stock: float | None = None, reorder_quantity: float | None = None; }
edge HasAssoc {}
edge Component {}
edge HasFacility {}
obj BOMFrame { has product: Product, quantity: float, path: list[str], depth: int, rows: list[ProductAssoc] = [], cursor: int = 0, loaded: bool = False; }

walker OfbizExplode {
    has as_of: int = 100, quantity: float = 1.0, assoc_type: str = "MANUF_COMPONENT";
    can run with Root entry {
        roots = [-->[?:Product]];
        assert len(roots) == 1;
        root_product = roots[0];
        assert not root_product.is_virtual;
        output: list = [{"product": root_product.key, "association": None, "path": [], "depth": 0, "quantity": self.quantity, "warehouse_managed": False}];
        expanded: list = [];
        facility_reads: list = [];
        facility_cache: dict[str, list[ProductFacility]] = {};
        stack: list[BOMFrame] = [BOMFrame(product=root_product, quantity=self.quantity, path=[], depth=0)];
        while stack {
            frame = stack[-1];
            product = frame.product;
            if not frame.loaded {
                rows = [product ->:HasAssoc:->[?:ProductAssoc, assoc_type == self.assoc_type, from_tick <= self.as_of, thru_tick > self.as_of]];
                frame.rows = sorted(rows, key=lambda (a: ProductAssoc) { (a.sequence, a.to_key); });
                expanded.append(product.key);
                frame.loaded = True;
            }
            if frame.cursor >= len(frame.rows) { stack.pop(); continue; }
            assoc = frame.rows[frame.cursor];
            frame.cursor += 1;
            children = [assoc ->:Component:->[?:Product]];
            assert len(children) == 1;
            child = children[0];
            assert not child.is_virtual and child.key == assoc.to_key;
            managed = False;
            if child.product_type != "WIP" {
                if child.key not in facility_cache {
                    facility_cache[child.key] = [child ->:HasFacility:->[?:ProductFacility]];
                    facility_reads.append(child.key);
                }
                for pf in facility_cache[child.key] {
                    if pf.minimum_stock is not None and pf.reorder_quantity is not None { managed = True; break; }
                }
            }
            scrap = 1.0;
            if assoc.scrap_percent is not None {
                if assoc.scrap_percent > -100.0 and assoc.scrap_percent < 100.0 { scrap += assoc.scrap_percent / 100.0; }
            }
            amount = frame.quantity * assoc.quantity * scrap;
            path = frame.path + [assoc.key];
            depth = frame.depth + 1;
            output.append({"product": child.key, "association": assoc.key, "path": path, "depth": depth, "quantity": amount, "warehouse_managed": managed});
            if not managed { stack.append(BOMFrame(product=child, quantity=amount, path=path, depth=depth)); }
        }
        report {"components": output, "expanded_products": expanded, "facility_cache_misses": facility_reads};
    }
}
import from native_seed { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(root); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry { report import_graph({"Product": Product, "ProductAssoc": ProductAssoc, "ProductFacility": ProductFacility}, {"HasAssoc": HasAssoc, "Component": Component, "HasFacility": HasFacility}, self.roots); }
}
walker SuiteInspect { has mapping: dict; can inspect with Root entry { report inspect_graph(self.mapping); } }
