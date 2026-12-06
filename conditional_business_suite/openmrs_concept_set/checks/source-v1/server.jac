"""OpenMRS explodeConceptSetHelper: occurrence output, visited expansion.

Recursive ordinary calls deliberately preserve depth-first return order rather
than replacing the source algorithm with a FIFO visit traversal. Member rows
are real nodes; the condition reads the actual returned Concept.is_set field.
Fixture sort weights are unique within a set; no invented tie-breaker.
"""
node Concept { has key: str, is_set: bool, retired: bool; }
node ConceptMember { has key: str, sort_weight: int; }
edge HasMember {}
edge MemberConcept {}
edge SuiteEntry {}

walker ConceptSetRead {
    has concepts: list[str] = [], expanded: list[str] = [],
        member_rows: list[str] = [], seen: set[str] = set();

    def expand(current: Concept) -> None {
        if current.key in self.seen { return; }
        self.seen.add(current.key);
        self.expanded.append(current.key);
        members = [current ->:HasMember:->[?:ConceptMember]];
        members.sort(key=lambda (row: ConceptMember) { row.sort_weight; });
        for member in members {
            children = [member ->:MemberConcept:->[?:Concept]];
            if len(children) != 1 { raise ValueError("Membership must name one Concept"); }
            child = children[0];
            self.member_rows.append(member.key);
            self.concepts.append(child.key);
            if child.is_set { self.expand(child); }
        }
    }

    can read with Concept entry {
        self.expand(here);
        report {"concepts": self.concepts, "expanded": self.expanded,
            "member_rows": self.member_rows, "membership_lookups": len(self.expanded)};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"Concept": Concept, "ConceptMember": ConceptMember},
            {"HasMember": HasMember, "MemberConcept": MemberConcept, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
