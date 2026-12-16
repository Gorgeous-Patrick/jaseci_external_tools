import from server { Folder, Contains, FolderTrashWorkflow }
import from support { run }
with entry { run({"Folder":Folder},{"Contains":Contains},FolderTrashWorkflow); }
