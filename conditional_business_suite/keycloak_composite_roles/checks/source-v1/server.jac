"""Role identity shortcut, graph-derived isComposite, visited and anyMatch.

The port orders composites by integer ordinal; Java HashSet order is unspecified.
isComposite and the following stream share the same returned graph collection.
No composite boolean, transitive closure, or answer is stored in the fixture.
"""
node Role { has key: str, ordinal: int; }
edge Composite {}
edge SuiteEntry {}

walker HasRole {
    has target_role: str, seen: set[str] = set(), visited: list[str] = [],
        composite_checks: list[str] = [];

    def search(current: Role) -> bool {
        if current.key in self.seen { return False; }
        self.seen.add(current.key);
        self.visited.append(current.key);
        self.composite_checks.append(current.key);
        composites = [current ->:Composite:->[?:Role]];
        if not composites { return False; }
        composites.sort(key=lambda (role: Role) { role.ordinal; });
        // contains(target) precedes every recursive branch.
        for child in composites {
            if child.key == self.target_role { return True; }
        }
        for child in composites {
            self.composite_checks.append(child.key);
            child_composites = [child ->:Composite:->[?:Role]];
            if child_composites and self.search(child) { return True; }
        }
        return False;
    }

    can read with Role entry {
        found = here.key == self.target_role;
        if not found { found = self.search(here); }
        report {"has_role": found, "visited": self.visited,
                "composite_checks": self.composite_checks};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"Role": Role},
            {"Composite": Composite, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
