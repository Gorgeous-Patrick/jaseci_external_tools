"""Count-only exact AST member location projection; no compiler changes."""
from pathlib import Path
import argparse
from catalog_query_locations_v2 import run
if __name__ == '__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--walker',action='append',required=True);a=p.parse_args()
 run(Path('/home/baichuan/jaseci/reproduction/ttg-replacement-visit-20261207/catalog.py'),'4f3c3d93fbd7049959a3fbcc9fa04c5c2103b8e2236c7d999d8683d75bd0fa93',a.source,a.walker,a.output)
