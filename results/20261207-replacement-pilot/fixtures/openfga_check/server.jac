"""Fixed OpenFGA union authorization model; serial reference evaluation.

PermissionObject represents a folder/document viewer or group member userset.
Tuple conditions and branch-local visited paths remain native decisions.
This is not the concurrent Go planner or a full OpenFGA implementation.
"""
node PermissionObject { has key: str, kind: str; }
node DirectGrant { has key: str, subject: str, not_before: int, expires: int; }
node UsersetTuple { has key: str, relation: str, position: int, not_before: int, expires: int; }
edge HasGrant {}
edge HasUserset {}
edge TupleTarget {}
edge SuiteEntry {}

walker PermissionCheck {
    has user: str, now: int = 100, max_depth: int = 32,
        grant_cache: dict[str, list[DirectGrant]] = {},
        tuple_cache: dict[str, list[UsersetTuple]] = {};

    def check(current: PermissionObject, path: set[str], depth: int) -> bool {
        if depth == self.max_depth { raise ValueError("Resolution depth exceeded"); }
        if current.key in path { return False; }
        branch = set(path);
        branch.add(current.key);
        if current.key not in self.grant_cache {
            self.grant_cache[current.key] = [current ->:HasGrant:->[?:DirectGrant, subject==self.user]];
        }
        for grant in self.grant_cache[current.key] {
            if grant.not_before <= self.now and self.now < grant.expires { return True; }
        }
        if current.key not in self.tuple_cache {
            self.tuple_cache[current.key] = [current ->:HasUserset:->[?:UsersetTuple]];
        }
        tuples = self.tuple_cache[current.key];
        tuples.sort(key=lambda (row: UsersetTuple) { row.position; });
        for row in tuples {
            if row.not_before <= self.now and self.now < row.expires {
                targets = [row ->:TupleTarget:->[?:PermissionObject]];
                if len(targets) != 1 { raise ValueError("Userset tuple must name one object"); }
                if self.check(targets[0], branch, depth + 1) { return True; }
            }
        }
        return False;
    }

    can read with PermissionObject entry {
        report {"allowed": self.check(here, set(), 0)};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
 has roots: dict;
 can load with Root entry {
  if [-->] { raise ValueError("Fixture root is not empty"); }
  report import_graph({"PermissionObject": PermissionObject, "DirectGrant": DirectGrant, "UsersetTuple": UsersetTuple}, {"HasGrant": HasGrant, "HasUserset": HasUserset, "TupleTarget": TupleTarget, "SuiteEntry": SuiteEntry}, self.roots);
 }
}
walker SuiteInspect { has mapping: dict; can inspect with Root entry { report inspect_graph(self.mapping); } }
