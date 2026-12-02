"""Watershed tributary survey. Accumulate open tributary flow and count readings above a threshold."""
node Reach {
    has key: str, level: int, `flow: int, open: bool;
}
edge Feeds {}

walker FlowAudit {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        flow_total: int = 0,
        high_flow_count: int = 0;

    can start with Root entry {
        visit [-->[?:Reach, open==True]];
    }

    can reach with Reach entry {
        self.trace.append({"key": here.key, "handler": "reach", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.flow_total += here.`flow;
        if here.`flow > self.threshold { self.high_flow_count += 1; }
        visit [->:Feeds:->[?:Reach, open==True]];
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"flow_total": self.flow_total, "high_flow_count": self.high_flow_count}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Reach": Reach},
                            {"Feeds": Feeds}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
