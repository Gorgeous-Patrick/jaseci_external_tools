"""Cascaded distribution load balance. Expand cascaded substations and sum feeder loss separately from customer demand."""
node Substation {
    has key: str, level: int, capacity: int, energized: bool;
}
node Feeder {
    has key: str, level: int, loss: int, closed: bool;
}
node Meter {
    has key: str, level: int, demand: int, connected: bool;
}
edge FeedsLine {}
edge Supplies {}
edge Measures {}

walker LoadBalance {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        installed_capacity: int = 0,
        feeder_loss: int = 0,
        meter_demand: int = 0,
        high_demand_meters: int = 0;

    can start with Root entry {
        visit [-->[?:Substation, energized==True]];
    }

    can substation with Substation entry {
        self.trace.append({"key": here.key, "handler": "substation", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.installed_capacity += here.capacity;
        visit [->:FeedsLine:->[?:Feeder, closed==True]];
    }

    can feeder with Feeder entry {
        self.trace.append({"key": here.key, "handler": "feeder", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.feeder_loss += here.loss;
        visit [->:Supplies:->[?:Substation, energized==True]];
        visit [->:Measures:->[?:Meter, connected==True]];
    }

    can meter with Meter entry {
        self.trace.append({"key": here.key, "handler": "meter", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.meter_demand += here.demand;
        if here.demand > self.threshold { self.high_demand_meters += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"installed_capacity": self.installed_capacity, "feeder_loss": self.feeder_loss, "meter_demand": self.meter_demand, "high_demand_meters": self.high_demand_meters}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Substation": Substation, "Feeder": Feeder, "Meter": Meter},
                            {"FeedsLine": FeedsLine, "Supplies": Supplies, "Measures": Measures}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
