"""OpenFGA fixed union model: native visit scheduling, no recursive app helper.

Front-insert visits preserve serial DFS. A matching private queue transports
branch-local path/depth only; it does not compute or predict successors.
"""
node PermissionObject { has key: str, kind: str; }
node DirectGrant { has key: str, subject: str, not_before: int, expires: int; }
node UsersetTuple { has key: str, relation: str, position: int, not_before: int, expires: int; }
edge HasGrant {}
edge HasUserset {}
edge TupleTarget {}
edge SuiteEntry {}

walker PermissionVisit {
    has user: str, now: int = 100, max_depth: int = 32, allowed: bool = False,
        pending: list[dict] = [],
        grant_cache: dict[str, list[DirectGrant]] = {},
        tuple_cache: dict[str, list[UsersetTuple]] = {};

    can object with PermissionObject entry {
        context = self.pending.pop(0);
        if context["key"] != here.key { raise ValueError("Visit context mismatch"); }
        if context["depth"] == self.max_depth { raise ValueError("Resolution depth exceeded"); }
        if here.key in context["path"] { return; }
        branch = set(context["path"]);
        branch.add(here.key);
        if here.key not in self.grant_cache {
            grants = [->:HasGrant:->[?:DirectGrant, subject==self.user]];
            self.grant_cache[here.key] = grants;
        }
        else { grants = self.grant_cache[here.key]; }
        for grant in grants {
            if grant.not_before <= self.now and self.now < grant.expires {
                self.allowed = True;
                disengage;
                return;
            }
        }
        if here.key not in self.tuple_cache {
            tuples = [->:HasUserset:->[?:UsersetTuple]];
            self.tuple_cache[here.key] = tuples;
        }
        else { tuples = self.tuple_cache[here.key]; }
        tuples.sort(key=lambda (row: UsersetTuple) { row.position; });
        next_contexts: list[dict] = [];
        for row in tuples {
            next_contexts.append({"key": row.key, "path": branch, "depth": context["depth"]});
        }
        self.pending = next_contexts + self.pending;
        visit : 0 : tuples;
    }
    can tuple with UsersetTuple entry {
        context = self.pending.pop(0);
        if context["key"] != here.key { raise ValueError("Tuple context mismatch"); }
        if here.not_before <= self.now and self.now < here.expires {
            targets = [->:TupleTarget:->[?:PermissionObject]];
            if len(targets) != 1 { raise ValueError("Userset tuple must name one object"); }
            self.pending = [{"key": targets[0].key, "path": context["path"],
                "depth": context["depth"] + 1}] + self.pending;
            visit : 0 : targets;
        }
    }
}
walker PermissionCheck {
    has user: str, now: int = 100, max_depth: int = 32;
    can read with PermissionObject entry {
        check = PermissionVisit(user=self.user, now=self.now, max_depth=self.max_depth,
            pending=[{"key": here.key, "path": set(), "depth": 0}]);
        check spawn here;
        report {"allowed": check.allowed};
    }
}

walker GrantValidityWorkflow {
    has target_id: str, new_expires: int, user: str = "bob", now: int = 100,
        max_depth: int = 32, result: dict = {};
    can run with PermissionObject entry {
        before = PermissionVisit(user=self.user, now=self.now, max_depth=self.max_depth,
            pending=[{"key": here.key, "path": set(), "depth": 0}]);
        before spawn here;
        target = &(self.target_id);
        if not isinstance(target, DirectGrant) { raise ValueError("Expected DirectGrant target"); }
        old_expires = target.expires;
        target.expires = self.new_expires;
        after = PermissionVisit(user=self.user, now=self.now, max_depth=self.max_depth,
            pending=[{"key": here.key, "path": set(), "depth": 0}]);
        after spawn here;
        self.result = {"before": {"allowed": before.allowed}, "after": {"allowed": after.allowed},
            "target_id": self.target_id, "old_value": old_expires, "new_value": target.expires};
    }
}
