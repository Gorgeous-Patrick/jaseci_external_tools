"""Nested assembly material rollup. Expand released subassemblies and aggregate available material mass separately from overhead."""
node Part {
    has key: str, level: int, overhead: int, released: bool;
}
node Material {
    has key: str, level: int, mass: int, available: bool;
}
edge Subassembly {}
edge Consumes {}

walker MaterialRollup {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        assembly_overhead: int = 0,
        material_mass: int = 0,
        heavy_materials: int = 0;

    can start with Root entry {
        visit [-->[?:Part, released==True]];
    }

    can part with Part entry {
        self.trace.append({"key": here.key, "handler": "part", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.assembly_overhead += here.overhead;
        visit [->:Subassembly:->[?:Part, released==True]];
        visit [->:Consumes:->[?:Material, available==True]];
    }

    can material with Material entry {
        self.trace.append({"key": here.key, "handler": "material", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.material_mass += here.mass;
        if here.mass > self.threshold { self.heavy_materials += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"assembly_overhead": self.assembly_overhead, "material_mass": self.material_mass, "heavy_materials": self.heavy_materials}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Part": Part, "Material": Material},
                            {"Subassembly": Subassembly, "Consumes": Consumes}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
