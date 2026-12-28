"""TYPO3 ordinary hierarchical menu, same-site pages, no mount or shortcut."""
import from jaclang.runtime.graph_query { field_set }
node MenuPage {
    has key: str, parent_id: str, position: int, caption: str, enabled: bool;
}
edge MenuChild {}
edge SuiteEntry {}

walker TypoMenuVisit {
    has rootline: set[str], current_id: str, expand_all: bool,
        always_open: list[str], show_substate: bool, max_level: int,
        depths: dict[str, int] = {}, has_children: set[str] = set(),
        rows: list[dict] = [];

    can display with MenuPage entry {
        level = self.depths.pop(here.key);
        active = here.key in self.rootline or here.key in self.always_open;
        if level > 0 {
            self.rows.append({"page": here.key, "title": here.caption,
                 "parent": here.parent_id, "level": level,
                 "active": active, "current": here.key == self.current_id,
                 "submenu_state": here.key in self.has_children});
        }
        if level >= self.max_level or (level > 0 and not self.expand_all and not active) {
            return;
        }
        # isSubMenu caches a decision. Only a known negative skips getMenu.
        if level > 0 and self.show_substate and here.key not in self.has_children {
            return;
        }
        children = [->:MenuChild:->[?:MenuPage, enabled == True]];
        children.sort(key=lambda (p: MenuPage) { p.position; });
        if self.show_substate and children {
            self.has_children.update(field_set([children ->:MenuChild:->[?:MenuPage, enabled == True]], "parent_id"));
        }
        for child in children { self.depths[child.key] = level + 1; }
        visit : 0 : children;
    }
}

walker TypoMenuRead {
    has expand_all: bool, always_open: list[str], show_substate: bool, max_level: int;
    can read with MenuPage entry {
        page = here;
        chain: set[str] = set();
        while True {
            if page.key in chain { raise ValueError("Invalid rootline"); }
            chain.add(page.key);
            if not page.parent_id { break; }
            parents = [page <-:MenuChild:<-[?:MenuPage]];
            if len(parents) != 1 { raise ValueError("Expected one parent"); }
            page = parents[0];
        }
        menu = TypoMenuVisit(rootline=chain, current_id=here.key,
            expand_all=self.expand_all, always_open=self.always_open,
            show_substate=self.show_substate, max_level=self.max_level,
            depths={page.key: 0});
        menu spawn page;
        report {"rows": menu.rows};
    }
}

import from native_suite { import_graph, inspect_graph }
walker SuiteRoot { can identify with Root entry { report jid(here); } }
walker SuiteImport {
    has roots: dict;
    can load with Root entry {
        if [-->] { raise ValueError("Fixture root is not empty"); }
        report import_graph({"MenuPage": MenuPage}, {"MenuChild": MenuChild, "SuiteEntry": SuiteEntry}, self.roots);
    }
}
walker SuiteInspect {
    has mapping: dict;
    can inspect with Root entry { report inspect_graph(self.mapping); }
}
