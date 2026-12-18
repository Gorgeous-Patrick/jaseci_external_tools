"""Explicit, files-only materialization into a new empty directory."""
import argparse
from pathlib import Path
import json
from .common import SIZES
from .contao_navigation import prepare as nav
from .typo3_menu import prepare as typo
from .woocommerce_variations import prepare as woo
from .odoo_stock_routes import prepare as stock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=SIZES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    prepared = {m.APP: m.prepare_case(m.APP, args.scale, 42, out / m.APP)
                for m in (nav, typo, woo, stock)}
    (out / "cases.json").write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
