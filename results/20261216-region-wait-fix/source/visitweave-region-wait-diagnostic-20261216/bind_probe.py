"""One-run effect-graph rejection diagnostic; never changes proof outcomes."""
import json
from pathlib import Path
import traceback


MAX_ERRORS = 16


class BindProbe:
    def __init__(self, module):
        self._module = module
        self._original = module.bind_graph
        self._closed = False
        self._receipt = None
        self.calls = 0
        self.successes = 0
        self.errors = []
        self.dropped = 0
        self.capture_error = None

        def wrapped(*args, **kwargs):
            self.calls += 1
            try:
                result = self._original(*args, **kwargs)
            except Exception as error:
                try:
                    if len(self.errors) < MAX_ERRORS:
                        self.errors.append({
                            "type": type(error).__name__,
                            "message": str(error),
                            "traceback": [
                                {"file": frame.filename, "line": frame.lineno,
                                 "function": frame.name}
                                for frame in traceback.extract_tb(error.__traceback__)
                            ],
                        })
                    else:
                        self.dropped += 1
                except Exception as capture_error:
                    self.capture_error = type(capture_error).__name__
                raise
            self.successes += 1
            return result

        self._wrapper = wrapped
        module.bind_graph = wrapped

    def close(self, path):
        if self._closed:
            return self._receipt
        # Restore only our installation; leave any later wrapper intact.
        restored = self._module.bind_graph is self._wrapper
        if restored:
            self._module.bind_graph = self._original
        receipt = {
            "schema": "visitweave-bind-diagnostic-v1",
            "calls": self.calls,
            "successes": self.successes,
            "errors": self.errors,
            "dropped": self.dropped,
            "wrapper_restored": restored,
            "capture_error": self.capture_error,
            "capture_complete": self.dropped == 0 and self.capture_error is None,
        }
        with Path(path).open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, separators=(",", ":"))
            stream.write("\n")
        self._receipt = receipt
        self._closed = True
        if not receipt["capture_complete"]:
            raise RuntimeError("Bind probe capture incomplete; see saved receipt")
        return receipt


def install():
    # Import only after the harness activates its exact frozen runtime.
    from jaclang.runtime import ttg_effect_graph
    return BindProbe(ttg_effect_graph)
