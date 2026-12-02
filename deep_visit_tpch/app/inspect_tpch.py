"""Untimed complete typed graph inspection using the inherited strict projector."""
from jaclang import JacRuntimeInterface as Jac
import os
from native_state import inspect_state


def inspect_tpch() -> dict:
    root = str(Jac.object_ref(Jac.root()))
    result = inspect_state("tpch", {"primary": root}, os.environ["TTG_TPCH_STATE_STORE"])
    return dict(result, root=root)
