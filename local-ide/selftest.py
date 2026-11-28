"""End-to-end packaged application smoke test (real Lean, no mocks)."""
import json
from pathlib import Path
import tempfile
import time
import traceback
from proof_check import verify
from teaching_cases import CASES

from lean_backend import LeanBackend
from runtime import LeanRuntime


def run(report_path, IDE, payload_result=None):
    report = {"ok": False}
    backend = None
    root = None
    try:
        import tkinter as tk
        runtime = LeanRuntime()
        report["runtime"] = str(runtime.root)
        marker = runtime.root / ".install-complete.json"
        report["runtime_persistent_marker"] = marker.is_file()
        report["runtime_cache_hit_on_first_launch"] = bool(payload_result and payload_result.cache_hit)
        if not marker.is_file():
            raise RuntimeError("Persistent runtime completion marker is missing")
        events = []
        with tempfile.TemporaryDirectory(prefix="lean-ide-test-") as tmp:
            file = Path(tmp) / "Check.lean"
            source = "import Mathlib\nexample (p : Prop) (h : p) : p := by\n  exact h\n"
            file.write_text(source, encoding="utf-8")
            root = tk.Tk()
            root.withdraw()
            # Verify actual Tk editor construction, not merely the import.
            app = IDE(root)
            app.editor.delete("1.0", "end")
            app.editor.insert("1.0", source)
            root.update()
            assert app.text() == source
            report["tk"] = str(root.tk.call("info", "patchlevel"))
            backend = LeanBackend(file, source, lambda *e: events.append(e))

            def wait(predicate, seconds=120):
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    backend.poll()
                    root.update()
                    if predicate():
                        return
                    if any(k == "exit" for k, _ in events):
                        raise RuntimeError("Lean exited: " + repr(events[-10:]))
                    time.sleep(0.03)
                raise TimeoutError("Lean timed out: " + repr(events[-10:]))

            def diagnostics_done():
                done = []
                backend.request("textDocument/waitForDiagnostics",
                                {"uri": backend.uri, "version": backend.version},
                                lambda result, error: done.append((result, error)))
                wait(lambda: bool(done))
                if done[0][1]:
                    raise RuntimeError(str(done[0][1]))
                return [data for kind, data in events if kind == "diagnostics"]

            wait(lambda: backend.ready)
            diagnostics = diagnostics_done()
            if any(d.get("severity") == 1 for ds in diagnostics for d in ds):
                raise RuntimeError("Valid proof produced errors: " + repr(diagnostics))
            backend.goal({"line": 2, "character": 2})
            wait(lambda: any(k == "goal" for k, _ in events))
            goal = next(data for kind, data in reversed(events) if kind == "goal")
            if "⊢" not in goal:
                raise RuntimeError("Expected a proof goal: " + str(goal))
            report["goal"] = goal

            events.clear()
            backend.change(source.replace("exact h", "exact 0"))
            diagnostics = diagnostics_done()
            if not any(d.get("severity") == 1 for ds in diagnostics for d in ds):
                raise RuntimeError("Expected a diagnostic for an invalid proof")
            report["invalid_proof_diagnosed"] = True
            backend.close()
            backend = None
            root.destroy()
            root = None
        report["classroom_cases"] = []
        for name, expected, text in CASES:
            result = verify(text, timeout=480, memory_bytes=None)
            report["classroom_cases"].append({
                "name": name, "expected": expected, "actual": result.status,
                "theorems": result.theorems, "output": result.output[-12000:],
            })
            if result.status != expected:
                raise RuntimeError(name + ": expected " + expected + ", got " + result.status)
        report["ok"] = True
    except Exception:
        report["error"] = traceback.format_exc()
    finally:
        if backend is not None:
            backend.close()
        if root is not None:
            root.destroy()
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    return 0 if report["ok"] else 1
