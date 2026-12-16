"""Diagnostic-only GC intervals; does not alter collection or runtime policy.

Install and close outside measured business requests. All modes must install
this same probe. Its callback bookkeeping is part of diagnostic execution cost.
Close writes a new receipt before raising on overflow or callback errors.
"""
import gc
import json
import sys
import threading
import time
from pathlib import Path


MAX_EVENTS = 4096


def _metadata():
    gil_check = getattr(sys, "_is_gil_enabled", None)
    return {
        "perf_counter_ns": time.perf_counter_ns(),
        "gil_enabled": bool(gil_check()) if callable(gil_check) else None,
        "gc_enabled": gc.isenabled(),
        "gc_threshold": list(gc.get_threshold()),
        "gc_stats": gc.get_stats() if hasattr(gc, "get_stats") else None,
    }


class GCProbe:
    def __init__(self):
        self.events = []
        self.dropped = 0
        self.callback_error = None
        self._closed = False
        self._receipt = None
        self._lock = threading.Lock()
        self.start = _metadata()
        # Retain this exact bound-method object for identity-based removal.
        self._callback = self._record
        gc.callbacks.append(self._callback)

    def _record(self, phase, info):
        try:
            event = {
                "phase": phase,
                "generation": info.get("generation"),
                "perf_counter_ns": time.perf_counter_ns(),
                "thread_id": threading.get_ident(),
                "collected": info.get("collected"),
                "uncollectable": info.get("uncollectable"),
            }
            with self._lock:
                if self._closed:
                    return
                if len(self.events) >= MAX_EVENTS:
                    self.dropped += 1
                else:
                    self.events.append(event)
        except Exception as error:
            # GC callback exceptions are otherwise ignored by the interpreter.
            self.callback_error = type(error).__name__

    def close(self, path):
        """Detach this callback only and persist outside timed application work."""
        with self._lock:
            if self._closed:
                if self._receipt is None:
                    raise RuntimeError("GC probe closed without persisted receipt")
                return self._receipt
            self._closed = True
        for index in range(len(gc.callbacks) - 1, -1, -1):
            if gc.callbacks[index] is self._callback:
                del gc.callbacks[index]
        end = _metadata()
        with self._lock:
            receipt = {
                "schema": "visitweave-gc-diagnostic-v1",
                "passed": self.dropped == 0 and self.callback_error is None,
                "limit": MAX_EVENTS,
                "dropped": self.dropped,
                "callback_error": self.callback_error,
                "start": self.start,
                "end": end,
                "events": list(self.events),
            }
        # Refuse to overwrite any prior diagnostic evidence.
        with Path(path).open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, separators=(",", ":"))
            stream.write("\n")
        self._receipt = receipt
        if not receipt["passed"]:
            raise RuntimeError("GC probe capture invalid; see persisted receipt")
        return receipt


def install():
    return GCProbe()
