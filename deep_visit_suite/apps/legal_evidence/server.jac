"""Appeal and cited evidence review. Follow cited cases and admitted exhibits, retaining separate evidence and hearing reductions."""
node Case {
    has key: str, level: int, disputed: int, open: bool;
}
node Hearing {
    has key: str, level: int, minutes: int, held: bool;
}
node Exhibit {
    has key: str, level: int, weight: int, admissible: bool;
}
node Citation {
    has key: str, level: int, authority: int, accepted: bool;
}
edge Schedules {}
edge Presents {}
edge SupportedBy {}
edge CitesCase {}

walker EvidenceReview {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        disputed_amount: int = 0,
        hearing_minutes: int = 0,
        evidence_weight: int = 0,
        citation_authority: int = 0,
        strong_exhibits: int = 0;

    can start with Root entry {
        visit [-->[?:Case, open==True]];
    }

    can `case with Case entry {
        self.trace.append({"key": here.key, "handler": "case", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.disputed_amount += here.disputed;
        visit [->:Schedules:->[?:Hearing, held==True]];
    }

    can hearing with Hearing entry {
        self.trace.append({"key": here.key, "handler": "hearing", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.hearing_minutes += here.minutes;
        visit [->:Presents:->[?:Exhibit, admissible==True]];
    }

    can exhibit with Exhibit entry {
        self.trace.append({"key": here.key, "handler": "exhibit", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.evidence_weight += here.weight;
        if here.weight > self.threshold { self.strong_exhibits += 1; }
        visit [->:SupportedBy:->[?:Citation, accepted==True]];
    }

    can citation with Citation entry {
        self.trace.append({"key": here.key, "handler": "citation", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.citation_authority += here.authority;
        visit [->:CitesCase:->[?:Case, open==True]];
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"disputed_amount": self.disputed_amount, "hearing_minutes": self.hearing_minutes, "evidence_weight": self.evidence_weight, "citation_authority": self.citation_authority, "strong_exhibits": self.strong_exhibits}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Case": Case, "Hearing": Hearing, "Exhibit": Exhibit, "Citation": Citation},
                            {"Schedules": Schedules, "Presents": Presents, "SupportedBy": SupportedBy, "CitesCase": CitesCase}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
