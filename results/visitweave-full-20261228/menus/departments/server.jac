"""Contao regular-page navigation. The starting page is a container, not a menu row."""
import from jaclang.runtime.graph_query { field_set }
node NavPage {
    has key: str, parent_id: str, position: int, title: str, published: bool,
        hidden: bool, guest_only: bool, restricted: bool, groups: list[str];
}
edge NavChild { has parent_id: str, published: bool, hidden: bool; }
edge SuiteEntry {}

walker NavigationVisit {
    # For this visitor, None means public and a bool is the inherited group grant.
    has member: bool, visitor_groups: list[str], show_protected: bool, max_level: int,
        depths: dict[str, int], protection: dict[str, bool | None],
        branches: set[str] = set(), rows: list[dict] = [];

    can display with NavPage entry {
        level = self.depths.pop(here.key);
        # The starting container supplies context but is not a menu item.
        inherited = self.protection.pop(here.key);
        protected = inherited is not None;
        granted = inherited is not False;
        if level > 0 {
            if here.guest_only and self.member { return; }
            # An explicit restriction replaces inherited groups, even if empty.
            if here.restricted {
                protected = True;
                granted = False;
                for group_id in here.groups {
                    if group_id in self.visitor_groups { granted = True; }
                }
            }
            if not granted and not self.show_protected { return; }
            self.rows.append({"page": here.key, "parent": here.parent_id, "title": here.title,
                              "level": level, "protected": protected});
            if self.max_level and level >= self.max_level { return; }
            if here.key not in self.branches { return; }
        }

        pages = [->:NavChild:->[?:NavPage, published == True, hidden == False]];
        if not pages { return; }
        pages.sort(key=lambda (p: NavPage) { p.position; });
        # Probe all siblings together. Permission checks still run on entry.
        if not self.max_level or level + 1 < self.max_level {
            self.branches.update(field_set([pages ->:NavChild:->[?:NavPage, published == True, hidden == False]], "parent_id"));
        }
        for page in pages {
            self.depths[page.key] = level + 1;
            if protected { self.protection[page.key] = granted; }
            else { self.protection[page.key] = None; }
        }
        visit : 0 : pages;
    }
}

walker ContaoNavigation {
    has member: bool, group_ids: list[str], show_protected: bool, max_level: int;

    can read with NavPage entry {
        # A custom starting container can itself inherit protection.
        page = here;
        seen: set[str] = set();
        while not page.restricted and page.parent_id {
            if page.key in seen { raise ValueError("Cyclic page hierarchy"); }
            seen.add(page.key);
            parents = [page <-:NavChild:<-[?:NavPage]];
            if len(parents) != 1 { raise ValueError("Expected one parent"); }
            page = parents[0];
        }
        visitor_groups = self.group_ids if self.member else ["-1"];
        initial = None;
        if page.restricted { initial = any(g in visitor_groups for g in page.groups); }
        menu = NavigationVisit(member=self.member, visitor_groups=visitor_groups,
            show_protected=self.show_protected, max_level=self.max_level,
            depths={here.key: 0}, protection={here.key: initial});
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
