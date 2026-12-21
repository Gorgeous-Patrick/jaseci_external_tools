"""Prepare new side-by-side ports without modifying frozen experiment inputs."""
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent
WORKSPACE = SUITE.parent
REPRO = WORKSPACE / 'reproduction'
sys.path.insert(0, str(SUITE))
from conditional_candidate_ports.contao_navigation import prepare as contao
from conditional_candidate_ports.typo3_menu import prepare as typo
from conditional_business_suite.erpnext_cost_rollup import prepare as erp


APPS = {a.APP: a for a in (contao, typo, erp)}


def adapter(app, scale):
    return APPS[app].adapter(app, scale, 42)


def prepare(app, scale, directory, configure=None):
    """Use the existing schema/views/pool and a fresh copy of business code."""
    port = adapter(app, scale)
    if configure:
        configure(port)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    port.prepare_case(app, scale, 42, directory / 'jac')
    business = Path(APPS[app].__file__).parent / 'sequelize'
    shutil.copytree(business, directory / 'js')
    (directory / 'operations.json').write_text(json.dumps(port.operations, indent=2) + '\n')
    return port


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('app', choices=APPS)
    parser.add_argument('scale')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prepare(args.app, args.scale, args.output)
