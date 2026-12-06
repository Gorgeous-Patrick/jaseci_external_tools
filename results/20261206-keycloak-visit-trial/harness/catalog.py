"""Actual compiler SQLBlock AND SQLRegion catalogs, never inferred from jobs."""
import argparse
import hashlib
import json
from pathlib import Path
from jaclang.compiler.driver.program import JacProgram
from jaclang.compiler.frontend import unitree as u
from jaclang.runtime.ttg_dependencies import compile_checkpoint_plan


def run(source,walkers,output):
    compiler=JacProgram();m=compiler.compile(str(source),no_cgen=True)
    assert not compiler.errors_had,[str(e) for e in compiler.errors_had]
    rows=[]
    for name in walkers:
        arch=next(a for a in m.get_all_sub_nodes(u.Archetype) if a.name.value==name)
        p=compile_checkpoint_plan(arch)['access_plan']
        rows.append(dict(walker=name,blocks=[dict(block_id=k,descriptor=v) for k,v in p['sql_blocks'].items()],
            regions=p.get('sql_regions',{}),catalog_sha256=hashlib.sha256(json.dumps(p['sql_blocks'],sort_keys=True).encode()).hexdigest()))
    output.write_text(json.dumps(dict(passed=True,walkers=rows),indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True)
    p.add_argument('--walker',action='append',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();run(a.source,a.walker,a.output)
