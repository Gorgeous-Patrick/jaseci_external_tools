"""Nested clinical ward census. Compute capacity, patient acuity and laboratory readings across nested wards."""
node Clinic {
    has key: str, level: int, capacity: int, operational: bool;
}
node Ward {
    has key: str, level: int, beds: int, accepting: bool;
}
node Room {
    has key: str, level: int, capacity: int, open: bool;
}
node Patient {
    has key: str, level: int, acuity: int, admitted: bool;
}
node Test {
    has key: str, level: int, reading: int, valid: bool;
}
edge HasWard {}
edge Subward {}
edge HasRoom {}
edge Houses {}
edge HasTest {}

walker CareCensus {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        clinic_capacity: int = 0,
        ward_beds: int = 0,
        room_capacity: int = 0,
        patient_acuity: int = 0,
        test_readings: int = 0,
        high_tests: int = 0;

    can start with Root entry {
        visit [-->[?:Clinic, operational==True]];
    }

    can clinic with Clinic entry {
        self.trace.append({"key": here.key, "handler": "clinic", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.clinic_capacity += here.capacity;
        visit [->:HasWard:->[?:Ward, accepting==True]];
    }

    can ward with Ward entry {
        self.trace.append({"key": here.key, "handler": "ward", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.ward_beds += here.beds;
        visit [->:Subward:->[?:Ward, accepting==True]];
        visit [->:HasRoom:->[?:Room, open==True]];
    }

    can room with Room entry {
        self.trace.append({"key": here.key, "handler": "room", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.room_capacity += here.capacity;
        visit [->:Houses:->[?:Patient, admitted==True]];
    }

    can patient with Patient entry {
        self.trace.append({"key": here.key, "handler": "patient", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.patient_acuity += here.acuity;
        visit [->:HasTest:->[?:Test, valid==True]];
    }

    can `test with Test entry {
        self.trace.append({"key": here.key, "handler": "test", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.test_readings += here.reading;
        if here.reading > self.threshold { self.high_tests += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"clinic_capacity": self.clinic_capacity, "ward_beds": self.ward_beds, "room_capacity": self.room_capacity, "patient_acuity": self.patient_acuity, "test_readings": self.test_readings, "high_tests": self.high_tests}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Clinic": Clinic, "Ward": Ward, "Room": Room, "Patient": Patient, "Test": Test},
                            {"HasWard": HasWard, "Subward": Subward, "HasRoom": HasRoom, "Houses": Houses, "HasTest": HasTest}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
