"""Verify packaged bytes and the frozen partial-report numeric binding offline."""
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "package-manifest.json").read_text())
    for item in manifest["files"]:
        path = root / item["path"]
        assert path.resolve().is_relative_to(root)
        content = path.read_bytes()
        assert len(content) == item["bytes"], item["path"]
        assert hashlib.sha256(content).hexdigest() == item["sha256"], item["path"]
    cross = json.loads((root / "numeric-crosscheck.json").read_text())
    assert cross["passed"] and len(cross["points"]) == 63
    with zipfile.ZipFile(root / "tables.zip") as archive:
        assert archive.testzip() is None
        inventory = json.loads(archive.read("inventory_rows.json"))
        assert len(inventory) == 47
        assert sum(row["n_accepted_cells"] for row in inventory) == 317
        assert sum(row["n_accepted_cells"] == 15 for row in inventory) == 21
    print(f"PASS: {len(manifest['files'])} files; 317 accepted cells; 21 complete configurations")


if __name__ == "__main__":
    main()
