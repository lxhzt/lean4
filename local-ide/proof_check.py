"""Two-phase proof verification; no regex-based classification of sorry."""
import json
import os
from pathlib import Path
import tempfile
import threading
from dataclasses import dataclass, field

from runtime import LeanRuntime
from process_limits import run_limited


ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
MARKER = "LOCAL_LEAN_AUDIT_JSON:"
AUDIT_SOURCE = '''import Lean
import Submission
open Lean Elab Command

run_cmd do
  let env ← getEnv
  let some idx := env.getModuleIdx? (Name.mkSimple "Submission")
    | throwError "Submission module not found"
  let names := env.constants.fold (fun acc n info =>
    if env.getModuleIdxFor? n == some idx then
      match info with
      | .thmInfo _ => acc.push n
      | _ => acc
    else acc) (#[] : Array Name)
  let mut rows : Array Json := #[]
  for n in names do
    let axs ← liftCoreM (collectAxioms n)
    rows := rows.push (Json.mkObj [
      ("name", toJson n.toString),
      ("axioms", toJson (axs.map Name.toString))])
  liftIO <| IO.println ("LOCAL_LEAN_AUDIT_JSON:" ++ (Json.arr rows).compress)
'''


@dataclass
class ProofResult:
    status: str
    output: str = ""
    theorems: list = field(default_factory=list)


def classify(rows):
    if not rows:
        return "no_theorem"
    for row in rows:
        axioms = set(row["axioms"])
        row["status"] = ("incomplete" if "sorryAx" in axioms else
                         "extra_axioms" if axioms - ALLOWED_AXIOMS else "passed")
    for status in ("incomplete", "extra_axioms"):
        if any(row["status"] == status for row in rows):
            return status
    return "passed"


def verify(source, cancel=None, timeout=120, runtime=None, memory_bytes=6 * 1024**3):
    """For trusted teaching submissions. Never treat arbitrary Lean code as safe."""
    cancel = cancel if cancel is not None else threading.Event()
    try:
        runtime = runtime if runtime is not None else LeanRuntime()
        with tempfile.TemporaryDirectory(prefix="lean-classroom-") as folder:
            root = Path(folder)
            submission = root / "Submission.lean"
            submission.write_text(source, encoding="utf-8")
            env = runtime.environment()
            env["LEAN_PATH"] = os.pathsep.join([str(root), env.get("LEAN_PATH", "")]).rstrip(os.pathsep)
            lean = str(runtime.executable("lean"))
            status, output = run_limited([lean, "-o", "Submission.olean", "Submission.lean"],
                                         root, env, cancel, timeout, memory_bytes)
            if status != "ok":
                return ProofResult(status, output)
            (root / "Audit.lean").write_text(AUDIT_SOURCE, encoding="utf-8")
            status, audit = run_limited([lean, "Audit.lean"], root, env, cancel, timeout, memory_bytes)
            if status != "ok":
                return ProofResult("audit_error" if status == "failed" else status, output + "\n" + audit)
            lines = [line[len(MARKER):] for line in audit.splitlines() if line.startswith(MARKER)]
            if len(lines) != 1:
                return ProofResult("audit_error", output + "\n" + audit)
            rows = json.loads(lines[0])
            if not isinstance(rows, list) or any(
                not isinstance(row, dict) or not isinstance(row.get("name"), str)
                or not isinstance(row.get("axioms"), list)
                or not all(isinstance(a, str) for a in row["axioms"]) for row in rows):
                return ProofResult("audit_error", "Malformed audit report")
            return ProofResult(classify(rows), output + "\n" + audit, rows)
    except Exception as exc:
        return ProofResult("audit_error", str(exc))
