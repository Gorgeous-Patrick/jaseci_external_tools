"""Additive compiler-catalog wrapper with exact Visit target read locations.

The frozen catalog producer locates a VisitStmt by its statement location but
must bind the emitted source row to the target EdgeRefTrailer, where the
runtime native Access is located. This wrapper imports a hash-pinned producer,
replaces only its private source-map function, and delegates compilation and
catalog emission to the original producer unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
from pathlib import Path
from types import ModuleType


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_map_row(*, block_id: str, member_id: str, certificate_key: str,
                   ability: str, source_file: str, source_sha256: str,
                   node_kind: str, statement_line: int, statement_column: int,
                   query_line: int, query_column: int,
                   rule_id: str | None = None) -> dict:
    """Build a hash-bound proof row at the exact AST query location."""
    if node_kind not in ("VisitStmt", "EdgeRefTrailer"):
        raise ValueError(f"unsupported AST read node: {node_kind}")
    if not all(type(value) is int and value > 0 for value in
               (statement_line, statement_column, query_line, query_column)):
        raise ValueError("AST source coordinates must be positive integers")
    if node_kind == "EdgeRefTrailer" and (
            statement_line != query_line or statement_column != query_column):
        raise ValueError("ordinary EdgeRefTrailer query location must equal its node location")
    if not Path(source_file).is_absolute() or not source_sha256:
        raise ValueError("source file and SHA binding are required")
    row = dict(block_id=block_id, member_id=member_id,
        certificate_key=certificate_key, evidence_method="compiler_ast",
        source_file=source_file, source_sha256=source_sha256,
        line=query_line, column=query_column, ability=ability,
        location_kind=("visit_target_loc" if node_kind == "VisitStmt"
                       else "edge_ref_trailer_loc"),
        statement_line=statement_line, statement_column=statement_column)
    if rule_id is not None:
        row["rule_id"] = str(rule_id)
    return row


def _load_producer(path: Path, expected_sha256: str) -> ModuleType:
    path = path.resolve(strict=True)
    if path.is_symlink() or _sha256(path) != expected_sha256:
        raise ValueError("catalog producer path/hash does not match the frozen binding")
    spec = importlib.util.spec_from_file_location("_frozen_catalog_producer_v2", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load frozen catalog producer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, "run", None)) or not callable(
            getattr(module, "_member_source_map", None)):
        raise ValueError("frozen producer lacks the expected catalog API")
    return module


def _member_source_map_v2(module: ModuleType, arch, descriptor: dict) -> list[dict]:
    """Mirror the frozen mapper, changing only VisitStmt output coordinates."""
    result = []
    unitree = module.u
    from jaclang.runtime.ttg_access_plan import AccessCompiler
    for member in descriptor.get("members", []):
        ability = member.get("ability", descriptor.get("ability"))
        if type(ability) is not str:
            continue
        methods = [method for method in arch.get_methods()
                   if method.py_resolve_name() == ability]
        candidates = []
        for method in methods:
            for statement in AccessCompiler.body(method):
                nodes = []
                if isinstance(statement, (unitree.VisitStmt, unitree.EdgeRefTrailer)):
                    nodes.append(statement)
                nodes.extend(statement.get_all_sub_nodes(unitree.VisitStmt))
                nodes.extend(statement.get_all_sub_nodes(unitree.EdgeRefTrailer))
                for node in nodes:
                    if isinstance(node, unitree.VisitStmt):
                        candidates.append((node, node.target, "VisitStmt"))
                    else:
                        candidates.append((node, node, "EdgeRefTrailer"))

        matches = {}
        for node, query, node_kind in candidates:
            statement_loc = getattr(node, "loc", None)
            query_loc = getattr(query, "loc", None)
            if statement_loc is None or query_loc is None:
                continue
            # Descriptor coordinates identify the compiled statement/member.
            if (statement_loc.first_line != member.get("line")
                    or statement_loc.col_start != member.get("column")):
                continue
            try:
                spec = module.path_spec(query, allow_untyped_edge=True)
            except (ValueError, AttributeError, TypeError):
                continue
            if descriptor.get("kind") == "output_tree":
                shape = module._digest({key: spec[key] for key in ("hops", "predicates")})
            else:
                shape = module._digest(spec)
            if shape != member.get("native_shape_key"):
                continue

            statement_path = getattr(statement_loc, "mod_path", None)
            query_path = getattr(query_loc, "mod_path", None)
            if type(statement_path) is not str or type(query_path) is not str:
                continue
            statement_path = Path(statement_path).resolve(strict=True)
            query_path = Path(query_path).resolve(strict=True)
            # A Visit target must remain in the exact source module containing
            # the matched statement. No cross-file or nearby-location fallback.
            if statement_path != query_path:
                continue
            if statement_path.is_symlink() or not statement_path.is_file():
                continue
            source_hash = _sha256(statement_path)
            row = source_map_row(block_id=descriptor.get("block_id"),
                member_id=member.get("member_id"),
                certificate_key=descriptor.get("certificate_key"),
                ability=ability, source_file=str(statement_path),
                source_sha256=source_hash, node_kind=node_kind,
                statement_line=statement_loc.first_line,
                statement_column=statement_loc.col_start,
                query_line=query_loc.first_line, query_column=query_loc.col_start,
                rule_id=member.get("rule_id"))
            # Shape and exact statement identity are part of the key; multiple
            # AST candidates remain ambiguous and produce no proof row.
            key = (row["source_file"], row["line"], row["column"], shape,
                   node_kind, row["statement_line"], row["statement_column"])
            matches[key] = row
        if len(matches) == 1:
            result.append(next(iter(matches.values())) | {
                "block_id": descriptor.get("block_id"),
                "member_id": member.get("member_id"),
                "certificate_key": descriptor.get("certificate_key"),
                "evidence_method": "compiler_ast"})
    return result


def run(producer_path: Path, producer_sha256: str, source: Path,
        walkers: list[str], output: Path) -> dict:
    producer = _load_producer(producer_path, producer_sha256)
    original_mapper = producer._member_source_map
    def mapper(arch, descriptor, recursive_calls=None):
        if any(cert.get('source_digest') == descriptor.get('certificate_key')
               for cert in (recursive_calls or {}).values()):
            return original_mapper(arch, descriptor, recursive_calls)
        return _member_source_map_v2(producer, arch, descriptor)
    producer._member_source_map = mapper
    try:
        producer.run(source, walkers, output)
    finally:
        producer._member_source_map = original_mapper
    return {"output": str(output.resolve(strict=True)),
            "output_sha256": _sha256(output),
            "producer": str(Path(producer_path).resolve(strict=True)),
            "producer_sha256": producer_sha256,
            "source": str(Path(source).resolve(strict=True))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--producer", type=Path, required=True)
    parser.add_argument("--producer-sha256", required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--walker", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import json
    print(json.dumps(run(args.producer, args.producer_sha256, args.source,
                         args.walker, args.output), sort_keys=True))


if __name__ == "__main__":
    main()
