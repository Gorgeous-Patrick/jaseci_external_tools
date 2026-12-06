"""Visit-based equivalent of the pinned Keycloak attribute resolver.

Only the Group -> ParentGroup recursive step is rewritten as a Jac visit.
The ordered MemberOf loop remains sequential so non-aggregate lookup can stop
at the first matching group. Attribute values, nullable-FK validation,
duplicate list values, and diagnostic traces retain the original fixture and
oracle contract.
"""
node UserAccount { has key: str; }
node Group { has key: str, port_order: int, parent_key: str | None; }
node Attribute { has key: str, name: str, value: str, position: int; }
edge HasAttribute {}
edge MemberOf {}
edge ParentGroup {}
edge SuiteEntry {}

walker _GroupValues {
    has attribute_name: str, aggregate: bool = False,
        values: set[str] = set(), group_entries: list[str] = [],
        parent_reads: list[str] = [];

    can resolve with Group entry {
        self.group_entries.append(here.key);
        attributes = [here ->:HasAttribute:->[?:Attribute, name==self.attribute_name]];
        for attribute in attributes { self.values.add(attribute.value); }

        if (not self.values or self.aggregate) and here.parent_key is not None {
            self.parent_reads.append(here.key);
            parents = [here ->:ParentGroup:->[?:Group]];
            if len(parents) != 1 or parents[0].key != here.parent_key {
                raise ValueError("Group parent foreign key mismatch");
            }
            # The validated query result is itself the visit target, avoiding a
            # second ParentGroup lookup. A valid fixture has exactly one parent,
            # so the helper processes one ancestor before continuing upward.
            visit parents;
        }
    }
}

walker AttributeRead {
    has attribute_name: str, aggregate: bool = False,
        group_entries: list[str] = [], parent_reads: list[str] = [],
        user_attribute_rows: list[str] = [];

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
            reader = group spawn _GroupValues(attribute_name=self.attribute_name,
                                                aggregate=self.aggregate);
            for group_key in reader.group_entries { self.group_entries.append(group_key); }
            for group_key in reader.parent_reads { self.parent_reads.append(group_key); }
            if reader.values {
                values.update(reader.values);
                if not self.aggregate { break; }
            }
        }
        report {"values": sorted(values), "collection_kind": "set",
            "group_entries": self.group_entries, "parent_reads": self.parent_reads,
            "user_attribute_rows": self.user_attribute_rows};
    }
}
