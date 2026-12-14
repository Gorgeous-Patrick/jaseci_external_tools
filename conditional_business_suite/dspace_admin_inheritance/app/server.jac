"""DSpace single-parent Community ADMIN subset; request-local read-only cache.

Batch selection is workload orchestration. Single-parent visits preserve the
source decision order; cache commits after the helper returns implement unwind.
"""
node AdminBatch { has key: str, name: str; }
node Community { has key: str, name: str, position: int; }
node AdminPolicy {
    has key: str, action: int, subject: str, group_id: str | None,
        has_start: bool, start_day: int, has_end: bool, end_day: int;
}
edge ChecksCommunity {}
edge HasPolicy {}
edge ParentCommunity {}
edge SuiteEntry {}

walker CommunityAdminVisit {
    has user: str, today: int, cache: dict[str, bool] = {},
        path: list[str] = [], allowed: bool = False;

    can check with Community entry {
        if here.key in self.cache {
            self.allowed = self.cache[here.key];
            return;
        }
        self.path.append(here.key);
        policies = [->:HasPolicy:->[?:AdminPolicy, action == 11]];
        for policy in policies {
            if (not policy.has_start or policy.start_day <= self.today) and
               (not policy.has_end or self.today <= policy.end_day) {
                if policy.subject == self.user {
                    self.allowed = True;
                    disengage;
                    return;
                }
            }
        }
        parents = [->:ParentCommunity:->[?:Community]];
        if len(parents) > 1 { raise ValueError("Single-parent Community subset violated"); }
        if parents { visit parents; }
    }
}

walker AdminBatchRead {
    has user: str, today: int, cache: dict[str, bool] = {};
    can read with AdminBatch entry {
        targets = [->:ChecksCommunity:->[?:Community]];
        targets.sort(key=lambda (row: Community) { row.position; });
        rows: list[dict] = [];
        for target in targets {
            check = CommunityAdminVisit(user=self.user, today=self.today, cache=self.cache);
            check spawn target;
            # In an acyclic single-parent immutable hierarchy every traversed
            # descendant has the same inherited result; cache both true/false.
            for key in check.path { self.cache[key] = check.allowed; }
            rows.append({"key": target.key, "admin": check.allowed});
        }
        report {"rows": rows};
    }
}
