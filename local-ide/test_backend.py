import io
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lsp import encode, read_message
from lean_backend import LeanBackend, position, project_root
from runtime import LeanRuntime


class FakeTransport:
    def __init__(self, command, cwd, env=None):
        import queue
        self.events = queue.Queue()
        self.sent = []
        self.command = command
        self.cwd = cwd
        self.env = env

    def send(self, message):
        self.sent.append(message)

    def close(self, graceful=False):
        pass


def fake_runtime(directory):
    root = Path(directory) / "runtime" / "lean"
    (root / "bin").mkdir(parents=True)
    (root / "lib" / "lean").mkdir(parents=True)
    for name in ("lean", "lake"):
        (root / "bin" / (name + (".exe" if os.name == "nt" else ""))).touch()
    (root / "lib" / "lean" / "Init.olean").touch()
    return LeanRuntime(root, require_mathlib=False)


class ProtocolTests(unittest.TestCase):
    def test_runtime_missing(self):
        with TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                LeanRuntime(directory)

    def test_runtime_isolation(self):
        with TemporaryDirectory() as directory:
            runtime = fake_runtime(directory)
            elan = Path(directory) / "elan"
            env = runtime.environment({
                "PATH": os.pathsep.join([str(elan / "bin"), str(Path(directory) / "other")]),
                "ELAN_HOME": str(elan), "ELAN_TOOLCHAIN": "other",
                "LEAN_PATH": "foreign", "LEAN_SYSROOT": "foreign",
            })
            self.assertEqual(env["PATH"].split(os.pathsep)[0], str(runtime.bin))
            self.assertNotIn(str(elan / "bin"), env["PATH"].split(os.pathsep))
            self.assertNotIn("ELAN_TOOLCHAIN", env)
            self.assertNotIn("LEAN_PATH", env)
            self.assertEqual(env["LEAN_SYSROOT"], str(runtime.root))
            self.assertEqual(runtime.server_command(True), [str(runtime.executable("lake")), "serve"])

    def test_framing(self):
        messages = [{"jsonrpc": "2.0", "result": "∀ α, α → α 😀"}, {"id": 1}]
        stream = io.BytesIO(b"".join(map(encode, messages)))
        self.assertEqual(read_message(stream), messages[0])
        self.assertEqual(read_message(stream), messages[1])
        self.assertIsNone(read_message(stream))

    def test_position(self):
        self.assertEqual(position("abc\n∀😀"), {"line": 1, "character": 3})
        self.assertEqual(position("a\n"), {"line": 1, "character": 0})

    def test_project_root(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "lakefile.toml").touch()
            self.assertEqual(project_root(root / "src" / "Main.lean"), (root, True))

    @patch("lean_backend.Transport", FakeTransport)
    def test_backend(self):
        events = []
        with TemporaryDirectory() as directory:
            runtime = fake_runtime(directory)
            backend = LeanBackend(Path(directory) / "Main.lean", "α😀\n",
                                  lambda *event: events.append(event), runtime=runtime)
            self.assertEqual(backend.command, [str(runtime.executable("lean")), "--server"])
            self.assertEqual(backend.transport.env["LEAN_SYSROOT"], str(runtime.root))
            server = backend.transport
            server.events.put(("message", {
                "id": 1, "result": {"capabilities": {"textDocumentSync": {"change": 2}}}
            }))
            backend.poll()
            self.assertTrue(backend.ready)
            self.assertEqual(server.sent[-1]["method"], "textDocument/didOpen")
            backend.change("β")
            change = server.sent[-1]["params"]["contentChanges"][0]
            self.assertEqual(change["range"]["end"], {"line": 1, "character": 0})
            self.assertEqual(change["text"], "β")
            backend.change("😀")
            backend.change("γ")
            self.assertEqual(server.sent[-1]["params"]["contentChanges"][0]["range"]["end"],
                             {"line": 0, "character": 2})
            backend.goal({"line": 0, "character": 0})
            old = backend.goal_id
            backend.goal({"line": 0, "character": 1})
            current = backend.goal_id
            server.events.put(("message", {"id": old, "result": {"goals": ["stale"]}}))
            server.events.put(("message", {"id": current, "result": {"goals": ["⊢ True"]}}))
            backend.poll()
            self.assertEqual(events[-1], ("goal", "⊢ True"))
            self.assertNotIn(("goal", "stale"), events)
            server.events.put(("message", {"method": "textDocument/publishDiagnostics",
                "params": {"uri": backend.uri, "version": 1, "diagnostics": []}}))
            before = len(events)
            backend.poll()
            self.assertEqual(len(events), before)


if __name__ == "__main__":
    unittest.main()
