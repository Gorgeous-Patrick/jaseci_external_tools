"""Manufacturing batch provenance trace. Trace nested manufacturing inputs; units, energy, volume and certification remain distinct."""
node Batch {
    has key: str, level: int, units: int, released: bool;
}
node Process {
    has key: str, level: int, energy: int, approved: bool;
}
node Input {
    has key: str, level: int, volume: int, usable: bool;
}
node Certificate {
    has key: str, level: int, score: int, valid: bool;
}
edge ProducedBy {}
edge CertifiedBy {}
edge UsesInput {}
edge FromBatch {}

walker RecallTrace {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        batch_units: int = 0,
        process_energy: int = 0,
        input_volume: int = 0,
        certificate_score: int = 0,
        weak_certificates: int = 0;

    can start with Root entry {
        visit [-->[?:Batch, released==True]];
    }

    can batch with Batch entry {
        self.trace.append({"key": here.key, "handler": "batch", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.batch_units += here.units;
        visit [->:ProducedBy:->[?:Process, approved==True]];
        visit [->:CertifiedBy:->[?:Certificate, valid==True]];
    }

    can process with Process entry {
        self.trace.append({"key": here.key, "handler": "process", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.process_energy += here.energy;
        visit [->:UsesInput:->[?:Input, usable==True]];
    }

    can input with Input entry {
        self.trace.append({"key": here.key, "handler": "input", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.input_volume += here.volume;
        visit [->:FromBatch:->[?:Batch, released==True]];
    }

    can certificate with Certificate entry {
        self.trace.append({"key": here.key, "handler": "certificate", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.certificate_score += here.score;
        if here.score < self.threshold { self.weak_certificates += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"batch_units": self.batch_units, "process_energy": self.process_energy, "input_volume": self.input_volume, "certificate_score": self.certificate_score, "weak_certificates": self.weak_certificates}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Batch": Batch, "Process": Process, "Input": Input, "Certificate": Certificate},
                            {"ProducedBy": ProducedBy, "CertifiedBy": CertifiedBy, "UsesInput": UsesInput, "FromBatch": FromBatch}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
