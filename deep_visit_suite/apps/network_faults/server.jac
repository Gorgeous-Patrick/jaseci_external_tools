"""Inter-site network fault survey. Survey an inter-site route and side racks, counting high-risk devices and latency."""
node Site {
    has key: str, level: int, power: int, online: bool;
}
node Rack {
    has key: str, level: int, load: int, powered: bool;
}
node Device {
    has key: str, level: int, risk: int, online: bool;
}
node Link {
    has key: str, level: int, latency: int, up: bool;
}
edge HasRack {}
edge HasDevice {}
edge Uplink {}
edge Reaches {}

walker FaultSurvey {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        site_power: int = 0,
        rack_load: int = 0,
        device_risk: int = 0,
        link_latency: int = 0,
        high_risk_devices: int = 0;

    can start with Root entry {
        visit [-->[?:Site, online==True]];
    }

    can site with Site entry {
        self.trace.append({"key": here.key, "handler": "site", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.site_power += here.power;
        visit [->:HasRack:->[?:Rack, powered==True]];
    }

    can rack with Rack entry {
        self.trace.append({"key": here.key, "handler": "rack", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.rack_load += here.load;
        visit [->:HasDevice:->[?:Device, online==True]];
    }

    can device with Device entry {
        self.trace.append({"key": here.key, "handler": "device", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.device_risk += here.risk;
        if here.risk > self.threshold { self.high_risk_devices += 1; }
        visit [->:Uplink:->[?:Link, up==True]];
    }

    can link with Link entry {
        self.trace.append({"key": here.key, "handler": "link", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.link_latency += here.latency;
        visit [->:Reaches:->[?:Site, online==True]];
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"site_power": self.site_power, "rack_load": self.rack_load, "device_risk": self.device_risk, "link_latency": self.link_latency, "high_risk_devices": self.high_risk_devices}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Site": Site, "Rack": Rack, "Device": Device, "Link": Link},
                            {"HasRack": HasRack, "HasDevice": HasDevice, "Uplink": Uplink, "Reaches": Reaches}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
