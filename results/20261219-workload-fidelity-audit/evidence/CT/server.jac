"""Contao navigation, regular pages, fixed publication window and hard depth limit."""
node NavPage {
    has key: str, parent_id: str, position: int, title: str, published: bool,
        hidden: bool, guest_only: bool, restricted: bool, groups: list[str];
}
edge NavChild { has parent_id: str, published: bool, hidden: bool; }
edge SuiteEntry {}

walker NavigationVisit {
    has member: bool, group_ids: list[str], show_protected: bool, max_level: int,
        depths: dict[str, int], branches: set[str] = set(), rows: list[dict] = [];

    can display with NavPage entry {
        level = self.depths[here.key];
        if level > 0 {
            if here.guest_only and self.member { return; }
            if here.restricted and not self.show_protected {
                granted = False;
                if self.member {
                    for group_id in here.groups {
                        if group_id in self.group_ids { granted = True; }
                    }
                }
                if not granted { return; }
            }
            self.rows.append({"page": here.key, "parent": here.parent_id, "title": here.title,
                              "level": level, "protected": here.restricted});
            if here.key not in self.branches or (self.max_level and level >= self.max_level) {
                return;
            }
        }
        pages = [->:NavChild:->[?:NavPage, published == True, hidden == False]];
        pages.sort(key=lambda (p: NavPage) { p.position; });
        # The fixture verifies the visibility index equals the child fields.
        # Retain one batched branch probe, including siblings not yet authorized.
        if pages {
            children = [pages ->:NavChild:->[?:NavPage, published == True, hidden == False]];
            for child in children { self.branches.add(child.parent_id); }
        }
        for page in pages { self.depths[page.key] = level + 1; }
        visit : 0 : pages;
    }
}

walker ContaoNavigation {
    has member: bool, group_ids: list[str], show_protected: bool, max_level: int;

    can read with NavPage entry {
        menu = NavigationVisit(member=self.member, group_ids=self.group_ids,
            show_protected=self.show_protected, max_level=self.max_level,
            depths={here.key: 0});
        menu spawn here;
        report {"rows": menu.rows};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"NavPage": NavPage}, {"NavChild": NavChild, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
