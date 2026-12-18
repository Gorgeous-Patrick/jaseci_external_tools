"""Contao navigation, regular pages, fixed publication window and hard depth limit."""
node NavPage {
    has key: str, parent_id: str, position: int, title: str, published: bool,
        hidden: bool, guest_only: bool, restricted: bool, groups: list[str];
}
edge NavChild { has parent_id: str, published: bool, hidden: bool; }
edge SuiteEntry {}

walker ContaoNavigation {
    has member: bool, group_ids: list[str], show_protected: bool, max_level: int,
        rows: list[dict] = [];

    def render_menu(page: NavPage, level: int) -> None {
        pages = [page ->:NavChild:->[?:NavPage, published == True, hidden == False]];
        pages.sort(key=lambda (p: NavPage) { p.position; });
        # Batched existence probe over the child index, before membership checks.
        branches: set[str] = set();
        if pages {
            links = [edge pages ->:NavChild:->];
            for link in links {
                if link.published and not link.hidden { branches.add(link.parent_id); }
            }
        }
        for child in pages {
            if child.guest_only and self.member { continue; }
            if child.restricted and not self.show_protected {
                granted = False;
                if self.member {
                    for group_id in child.groups {
                        if group_id in self.group_ids { granted = True; break; }
                    }
                }
                if not granted { continue; }
            }
            self.rows.append({"page": child.key, "parent": page.key, "title": child.title,
                              "level": level, "protected": child.restricted});
            if child.key in branches and (not self.max_level or level < self.max_level) {
                self.render_menu(child, level + 1);
            }
        }
    }

    can read with NavPage entry {
        self.render_menu(here, 1);
        report {"rows": self.rows};
    }
}
