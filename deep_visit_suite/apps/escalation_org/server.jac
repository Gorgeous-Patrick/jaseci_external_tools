"""Delegated organization budget review. Follow delegated teams, retaining staff payroll and budget as different reductions."""
node Team {
    has key: str, level: int, allocation: int, approved: bool;
}
node Staff {
    has key: str, level: int, salary: int, employed: bool;
}
edge Delegates {}
edge Employs {}

walker BudgetReview {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        approved_budget: int = 0,
        payroll: int = 0,
        high_salary_count: int = 0;

    can start with Root entry {
        visit [-->[?:Team, approved==True]];
    }

    can team with Team entry {
        self.trace.append({"key": here.key, "handler": "team", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.approved_budget += here.allocation;
        visit [->:Delegates:->[?:Team, approved==True]];
        visit [->:Employs:->[?:Staff, employed==True]];
    }

    can staff with Staff entry {
        self.trace.append({"key": here.key, "handler": "staff", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.payroll += here.salary;
        if here.salary > self.threshold { self.high_salary_count += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"approved_budget": self.approved_budget, "payroll": self.payroll, "high_salary_count": self.high_salary_count}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Team": Team, "Staff": Staff},
                            {"Delegates": Delegates, "Employs": Employs}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
