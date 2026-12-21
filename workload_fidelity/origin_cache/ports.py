"""Isolated variants. Keep the original importer, inputs, oracles and verification."""
from pathlib import Path
import hashlib
import importlib


def use_variant(port):
    original = port.prepare_case
    server = Path(__file__).parent / port.app / "server.jac"

    def prepare_case(app, scale, seed, directory):
        result = original(app, scale, seed, directory)
        source = result["fixture_metadata"]["business_source"]
        prefix = Path(source["path"]).read_bytes()
        target = Path(directory) / "server.jac"
        combined = target.read_bytes()
        assert combined.startswith(prefix)
        target.write_bytes(server.read_bytes() + combined[len(prefix):])
        source.update(path=str(server.resolve()), sha256=hashlib.sha256(server.read_bytes()).hexdigest())
        return result

    port.prepare_case = prepare_case
    return port


def adapter(app, scale, seed):
    assert app in ("contao_navigation", "typo3_menu")
    module = importlib.import_module(f"conditional_candidate_ports.{app}.prepare")
    return use_variant(module.adapter(app, scale, seed))
