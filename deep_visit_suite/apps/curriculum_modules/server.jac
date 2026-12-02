"""Recursive learning module audit. Traverse nested published modules, released lessons and enabled practice exercises."""
node Module {
    has key: str, level: int, hours: int, published: bool;
}
node Lesson {
    has key: str, level: int, minutes: int, released: bool;
}
node Exercise {
    has key: str, level: int, points: int, enabled: bool;
}
edge Submodule {}
edge Teaches {}
edge Practices {}

walker LearningPath {
    has threshold: int = 25,
        trace: list[dict] = [],
        max_depth: int = 0,
        module_hours: int = 0,
        lesson_minutes: int = 0,
        exercise_points: int = 0,
        hard_exercises: int = 0;

    can start with Root entry {
        visit [-->[?:Module, published==True]];
    }

    can module with Module entry {
        self.trace.append({"key": here.key, "handler": "module", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.module_hours += here.hours;
        visit [->:Submodule:->[?:Module, published==True]];
        visit [->:Teaches:->[?:Lesson, released==True]];
    }

    can lesson with Lesson entry {
        self.trace.append({"key": here.key, "handler": "lesson", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.lesson_minutes += here.minutes;
        visit [->:Practices:->[?:Exercise, enabled==True]];
    }

    can exercise with Exercise entry {
        self.trace.append({"key": here.key, "handler": "exercise", "level": here.level});
        self.max_depth = max(self.max_depth, here.level);
        self.exercise_points += here.points;
        if here.points > self.threshold { self.hard_exercises += 1; }
    }

    can finish with Root exit {
        report {"trace": self.trace, "visited": len(self.trace), "max_depth": self.max_depth,
                "metrics": {"module_hours": self.module_hours, "lesson_minutes": self.lesson_minutes, "exercise_points": self.exercise_points, "hard_exercises": self.hard_exercises}};
    }
}

import from native_seed { import_graph, inspect_graph }
walker SuiteRoot {
    can identify with Root entry { report jid(root); }
}
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        report import_graph({"Module": Module, "Lesson": Lesson, "Exercise": Exercise},
                            {"Submodule": Submodule, "Teaches": Teaches, "Practices": Practices}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
