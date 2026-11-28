"""Single-process Lean compilation and transitive axiom audit."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from dataclasses import dataclass, field
from runtime import LeanRuntime
from process_limits import run_limited

ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
MARKER = "LOCAL_LEAN_AUDIT_JSON:"
DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_MEMORY_BYTES = None

AUDIT_SUFFIX = r'''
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
    elapsed_seconds: float = 0.0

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

def compose_audit_source(source):
    """Put Lean's audit API before user code, then audit the current module."""
    stripped = source.lstrip()
    if stripped.startswith("prelude") and (
            len(stripped) == len("prelude") or stripped[len("prelude")].isspace()):
        offset = len(source) - len(stripped) + len("prelude")
        rest = source[offset:]
        if rest.startswith("\r\n"):
            rest = rest[2:]
        elif rest.startswith("\n"):
            rest = rest[1:]
        source = source[:offset] + "\nimport Lean\n" + rest
    else:
        source = "import Lean\n" + source
    return source.rstrip() + "\n\n" + AUDIT_SUFFIX.strip() + "\n"

def verify(source, cancel=None, timeout=DEFAULT_TIMEOUT_SECONDS, runtime=None,
           memory_bytes=DEFAULT_MEMORY_BYTES):
    """Compile and audit trusted teaching submissions in one Lean process."""
    cancel = cancel if cancel is not None else threading.Event()
    started = time.monotonic()
    try:
        runtime = runtime if runtime is not None else LeanRuntime()
        with tempfile.TemporaryDirectory(prefix="lean-classroom-") as folder:
            root = Path(folder)
            submission = root / "Submission.lean"
            submission.write_text(compose_audit_source(source), encoding="utf-8")
            env = runtime.environment()
            env["LEAN_PATH"] = os.pathsep.join(
                [str(root), env.get("LEAN_PATH", "")]).rstrip(os.pathsep)
            lean = str(runtime.executable("lean"))
            status, output = run_limited(
                [lean, "-o", "Submission.olean", "Submission.lean"],
                root, env, cancel, timeout, memory_bytes)
            elapsed = time.monotonic() - started
            timing = "Lean 编译与公理审计用时：{:.2f} 秒".format(elapsed)
            if status != "ok":
                if status == "timeout":
                    detail = "超过 {} 秒仍未完成；Lean 进程已终止。".format(timeout)
                elif status == "cancelled":
                    detail = "验证已取消。"
                else:
                    detail = "Lean 编译或公理审计失败。"
                return ProofResult(status, timing + "\n" + detail + "\n\n" + output,
                                   elapsed_seconds=elapsed)
            lines = [line[len(MARKER):] for line in output.splitlines()
                     if line.startswith(MARKER)]
            if len(lines) != 1:
                return ProofResult("audit_error",
                    timing + "\n未收到唯一的公理审计报告，不能判定证明通过。\n\n" + output,
                    elapsed_seconds=elapsed)
            try:
                rows = json.loads(lines[0])
            except (TypeError, ValueError) as exc:
                return ProofResult("audit_error",
                    timing + "\n公理审计报告无法解析：" + str(exc) + "\n\n" + output,
                    elapsed_seconds=elapsed)
            if not isinstance(rows, list) or any(
                not isinstance(row, dict) or not isinstance(row.get("name"), str)
                or not isinstance(row.get("axioms"), list)
                or not all(isinstance(a, str) for a in row["axioms"])
                for row in rows
            ):
                return ProofResult("audit_error",
                    timing + "\n公理审计报告格式无效。\n\n" + output,
                    elapsed_seconds=elapsed)
            return ProofResult(classify(rows), timing + "\n\n" + output, rows, elapsed)
    except Exception as exc:
        elapsed = time.monotonic() - started
        return ProofResult("audit_error",
            "验证器初始化或运行异常：{}\n耗时：{:.2f} 秒".format(exc, elapsed),
            elapsed_seconds=elapsed)
