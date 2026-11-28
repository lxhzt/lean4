import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from proof_check import (
    DEFAULT_MEMORY_BYTES, DEFAULT_TIMEOUT_SECONDS, MARKER,
    classify, compose_audit_source, verify,
)

class FakeRuntime:
    def environment(self):
        return {"LEAN_PATH": "fake-mathlib-path"}
    def executable(self, name):
        return Path(name + ".exe")

class AuditTests(unittest.TestCase):
    def test_standard(self):
        rows = [{"name": "t", "axioms": ["propext", "Classical.choice", "Quot.sound"]}]
        self.assertEqual(classify(rows), "passed")
    def test_sorry(self):
        self.assertEqual(classify([{"name": "t", "axioms": ["sorryAx"]}]), "incomplete")
    def test_axiom(self):
        self.assertEqual(classify([{"name": "t", "axioms": ["My.fake"]}]), "extra_axioms")
    def test_empty(self):
        self.assertEqual(classify([]), "no_theorem")
    def test_mixed(self):
        rows = [{"name": "t", "axioms": []}, {"name": "u", "axioms": ["sorryAx"]}]
        self.assertEqual(classify(rows), "incomplete")
        self.assertEqual(rows[0]["status"], "passed")
    def test_audit_import_is_inserted_after_prelude(self):
        result = compose_audit_source("prelude\nimport Mathlib\ntheorem t : True := by trivial\n")
        self.assertTrue(result.startswith("prelude\nimport Lean\nimport Mathlib\n"))
        self.assertIn("LOCAL_LEAN_AUDIT_JSON:", result)
        self.assertNotIn("import Submission", result)
    def test_simple_proof_uses_one_lean_process_and_default_limits(self):
        source = "import Mathlib\ntheorem simple : (1 : Nat) + 1 = 2 := by norm_num\n"
        marker_output = MARKER + '[{"name":"simple","axioms":["propext"]}]'
        def fake_run(command, cwd, env, cancel, timeout, memory_bytes):
            self.assertEqual(Path(command[0]).name, "lean.exe")
            self.assertEqual(command[1:], ["-o", "Submission.olean", "Submission.lean"])
            submitted = (Path(cwd) / "Submission.lean").read_text(encoding="utf-8")
            self.assertIn("import Lean\nimport Mathlib", submitted)
            self.assertIn("theorem simple", submitted)
            self.assertIn("collectAxioms", submitted)
            self.assertIn("getModuleIdxFor? n == none", submitted)
            return "ok", marker_output
        with patch("proof_check.run_limited", side_effect=fake_run) as runner:
            result = verify(source, threading.Event(), runtime=FakeRuntime())
        self.assertEqual(result.status, "passed")
        self.assertEqual(len(result.theorems), 1)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(runner.call_args.args[4], DEFAULT_TIMEOUT_SECONDS)
        self.assertEqual(runner.call_args.args[5], DEFAULT_MEMORY_BYTES)
        self.assertGreaterEqual(result.elapsed_seconds, 0.0)
        self.assertIn("Lean 编译与公理审计用时", result.output)

if __name__ == "__main__":
    unittest.main()
