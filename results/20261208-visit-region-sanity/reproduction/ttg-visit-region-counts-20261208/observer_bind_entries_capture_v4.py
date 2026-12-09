"""Compose the unchanged CountObserver with bounded SQLBlock bind capture."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import os

from observer_bind_entries_v4 import install as install_bind_entries


HERE = Path(__file__).resolve().parent


def _load_original_observer():
    path = HERE / "observer.py"
    spec = importlib.util.spec_from_file_location(
        f"_ttg_count_observer_original_{os.getpid()}", path)
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load the unchanged count observer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ObserverBindEntriesCapture:
    def __init__(self, observer, bind_capture):
        self._observer = observer
        self._bind_capture = bind_capture
        self._old_export_raw = observer.export_raw
        self._active = True

        def export_raw_with_bind_entries():
            raw = self._old_export_raw()
            bind = self._bind_capture.export()
            raw["sql_block_bind_attempts"] = bind
            raw["bind_attempt_capture_passed"] = bind["complete"]
            try:
                self.validate_raw(raw)
            except ValueError as exc:
                raw["bind_attempt_capture_passed"] = False
                raw["bind_attempt_validation_error"] = str(exc)
            else:
                raw["bind_attempt_capture_passed"] = True
            return raw

        self._export_wrapper = export_raw_with_bind_entries
        observer.export_raw = export_raw_with_bind_entries

    def __getattr__(self, name):
        return getattr(self._observer, name)

    def export_raw(self):
        return self._observer.export_raw()

    def validate_raw(self, raw):
        bind = raw.get("sql_block_bind_attempts")
        if (type(bind) is not dict
                or bind.get("schema") != "ttg-sqlblock-bind-attempts-v3"
                or bind.get("complete") is not True
                or bind.get("capture_errors") != 0
                or bind.get("dropped_attempts") != 0
                or bind.get("recorded_attempts") != len(bind.get("events", []))
                or bind.get("recorded_attempts") != bind.get("total_attempts")
                or bind.get("recorded_attempts", 0) > 250_000
                or raw.get("bind_attempt_capture_passed") is not True):
            raise ValueError("SQLBlock bind-attempt capture is incomplete")
        return True

    def uninstall(self):
        if not self._active:
            return
        # Restore the outer export wrapper before removing the bind seam, then
        # let the original observer restore its own planner/session wrappers.
        if self._observer.export_raw is self._export_wrapper:
            self._observer.export_raw = self._old_export_raw
        self._bind_capture.uninstall()
        self._observer.uninstall()
        self._active = False


def install(planner_module, session_class, *, background_run_class=None,
            max_events=250_000, max_bind_attempts=250_000):
    """Keep the original install signature and add one reversible bind seam."""
    if background_run_class is None:
        raise ValueError("bind-entry capture requires BackgroundSQLRun")
    original_module = _load_original_observer()
    observer = original_module.install(planner_module, session_class,
        background_run_class=background_run_class, max_events=max_events)
    try:
        bind_capture = install_bind_entries(observer, background_run_class,
                                             max_attempts=max_bind_attempts)
    except BaseException:
        observer.uninstall()
        raise
    return ObserverBindEntriesCapture(observer, bind_capture)
