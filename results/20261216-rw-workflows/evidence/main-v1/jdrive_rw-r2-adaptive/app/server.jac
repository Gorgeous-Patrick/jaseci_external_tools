node Folder {
    has name: str = "";
    has created_at: str = "";
    has updated_at: str = "";
    has trashed: bool = False;
}

edge Contains {}

obj FolderTreeEntry {
    has id: str = "",
        name: str = "",
        depth: int = 0,
        path: str = "";
}

obj FolderTreeView {
    has id: str = "",
        entries: list[FolderTreeEntry] = [];
}

walker VisibleFolderTree {
    has start_id: str = "",
        entries: list[FolderTreeEntry] = [],
        depths: dict[str, int] = {},
        paths: dict[str, str] = {},
        reports: list[FolderTreeView] = [];

    can walk with Folder entry;
    can done with Folder exit;
}

impl VisibleFolderTree.walk {
    cur_id = jid(here);
    if not self.start_id {
        self.start_id = cur_id;
        self.depths[cur_id] = 0;
        self.paths[cur_id] = here.name;
    }
    depth = self.depths.get(cur_id, 0);
    path = self.paths.get(cur_id, here.name);
    self.entries.append(
        FolderTreeEntry(id=cur_id, name=here.name, depth=depth, path=path)
    );
    children = [here ->:Contains:->[?:Folder, trashed == False]];
    for child in children {
        child_id = jid(child);
        self.depths[child_id] = depth + 1;
        self.paths[child_id] = path + "/" + child.name;
    }
    visit children;
}

impl VisibleFolderTree.done {
    if jid(here) == self.start_id {
        self.entries.sort(key=lambda (e: FolderTreeEntry) { e.path; });
        report FolderTreeView(id=self.start_id, entries=self.entries);
    }
}

walker FolderTrashWorkflow {
    has target_id: str, new_trashed: bool, result: dict = {};
    can run with Folder entry {
        before = VisibleFolderTree();
        before spawn here;
        target = &(self.target_id);
        if not isinstance(target, Folder) { raise ValueError("Expected Folder target"); }
        old_trashed = target.trashed;
        target.trashed = self.new_trashed;
        after = VisibleFolderTree();
        after spawn here;
        self.result = {"before": [{"id": row.id, "name": row.name, "depth": row.depth, "path": row.path} for row in before.entries],
            "after": [{"id": row.id, "name": row.name, "depth": row.depth, "path": row.path} for row in after.entries],
            "target_id": self.target_id, "old_value": old_trashed, "new_value": target.trashed};
    }
}
