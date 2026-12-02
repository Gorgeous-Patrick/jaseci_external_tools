"""Incident action and checkpoint audit. Follow required subtasks and corrective actions, with confirmed event-time reduction."""
node Incident {
    has key: str, level: int, severity: int, active: bool;
}
node Task {
    has key: str, level: int, effort: int, required: bool;
}
node Checkpoint {
    has key: str, level: int, failures: int, applicable: bool;
}
node Event {
    has key: str, level: int, minutes: int, confirmed: bool;
}
edge Requires {}
edge Subtask {}
edge Checks {}
edge Records {}
edge Corrective {}

walker IncidentImpact {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        incident_severity: int = 0,
        task_effort: int = 0,
        checkpoint_failures: int = 0,
        event_minutes: int = 0,
        expensive_tasks: int = 0;

    can start with Root entry {
        visit [-->[?:Incident, active==True]];
    }

    can incident with Incident entry {
        self.trace.append({"key": here.key, "handler": "incident", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.incident_severity += here.severity;
        visit [->:Requires:->[?:Task, required==True]];
    }

    can task with Task entry {
        self.trace.append({"key": here.key, "handler": "task", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.task_effort += here.effort;
        if here.effort > self.threshold { self.expensive_tasks += 1; }
        visit [->:Subtask:->[?:Task, required==True]];
        visit [->:Checks:->[?:Checkpoint, applicable==True]];
        visit [->:Records:->[?:Event, confirmed==True]];
    }

    can checkpoint with Checkpoint entry {
        self.trace.append({"key": here.key, "handler": "checkpoint", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.checkpoint_failures += here.failures;
        visit [->:Corrective:->[?:Task, required==True]];
    }

    can event with Event entry {
        self.trace.append({"key": here.key, "handler": "event", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.event_minutes += here.minutes;
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"incident_severity": self.incident_severity, "task_effort": self.task_effort, "checkpoint_failures": self.checkpoint_failures, "event_minutes": self.event_minutes, "expensive_tasks": self.expensive_tasks}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Incident": Incident, "Task": Task, "Checkpoint": Checkpoint, "Event": Event},
                            {"Requires": Requires, "Subtask": Subtask, "Checks": Checks, "Records": Records, "Corrective": Corrective}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
