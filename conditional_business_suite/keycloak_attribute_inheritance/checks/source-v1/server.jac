"""Keycloak26 resolveAttribute, with separate real Attribute rows.

The chosen user-group stream is sorted by declared port_order. Upstream stream
ordering is unspecified: this is one declared deterministic order, not a claim
of identical Java probe counts. Group/set-valued results use sorted encoding;
the user's early-return LIST retains duplicates and its row order.
"""
node UserAccount { has key: str; }
node Group { has key: str, port_order: int, parent_key: str | None; }
node Attribute { has key: str, name: str, value: str, position: int; }
edge HasAttribute {}
edge MemberOf {}
edge ParentGroup {}
edge SuiteEntry {}

walker AttributeRead {
    has attribute_name: str, aggregate: bool = False,
        group_entries: list[str] = [], parent_reads: list[str] = [],
        user_attribute_rows: list[str] = [];

    def group_values(group: Group) -> set[str] {
        self.group_entries.append(group.key);
        attributes = [group ->:HasAttribute:->[?:Attribute, name==self.attribute_name]];
        values: set[str] = set();
        for attribute in attributes { values.add(attribute.value); }
        if (not values or self.aggregate) and group.parent_key is not None {
            self.parent_reads.append(group.key);
            parents = [group ->:ParentGroup:->[?:Group]];
            if len(parents) != 1 or parents[0].key != group.parent_key {
                raise ValueError("Group parent foreign key mismatch");
            }
            values.update(self.group_values(parents[0]));
        }
        return values;
    }

    can read with UserAccount entry {
        attributes = [->:HasAttribute:->[?:Attribute, name==self.attribute_name]];
        attributes.sort(key=lambda (row: Attribute) { row.position; });
        local_values: list[str] = [];
        for attribute in attributes {
            self.user_attribute_rows.append(attribute.key);
            local_values.append(attribute.value);
        }
        values: set[str] = set();
        if local_values {
            if not self.aggregate {
                report {"values": local_values, "collection_kind": "list",
                    "group_entries": self.group_entries, "parent_reads": self.parent_reads,
                    "user_attribute_rows": self.user_attribute_rows};
                return;
            }
            values.update(local_values);
        }
        groups = [->:MemberOf:->[?:Group]];
        groups.sort(key=lambda (row: Group) { row.port_order; });
        for group in groups {
            found = self.group_values(group);
            if found {
                values.update(found);
                if not self.aggregate { break; }
            }
        }
        report {"values": sorted(values), "collection_kind": "set",
            "group_entries": self.group_entries, "parent_reads": self.parent_reads,
            "user_attribute_rows": self.user_attribute_rows};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"UserAccount": UserAccount, "Group": Group, "Attribute": Attribute},
            {"HasAttribute": HasAttribute, "MemberOf": MemberOf, "ParentGroup": ParentGroup, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
