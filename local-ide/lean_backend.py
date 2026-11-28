"""Lean-specific adapter. The GUI depends on this interface, not on LSP."""
import os
from pathlib import Path
import queue
import threading
import time

from lsp import Transport
from runtime import LeanRuntime


def position(text):
    """Position at end of text in LSP's UTF-16 coordinate system."""
    lines = text.split("\n")
    return {"line": len(lines) - 1,
            "character": len(lines[-1].encode("utf-16-le")) // 2}


def project_root(file):
    for folder in (file.parent, *file.parent.parents):
        if (folder / "lakefile.lean").is_file() or (folder / "lakefile.toml").is_file():
            return folder, True
    return file.parent, False


class LeanBackend:
    def __init__(self, file, text, listener, runtime=None):
        self.file = Path(file).resolve()
        self.uri = self.file.as_uri()
        self.root, lake = project_root(self.file)
        self.listener = listener
        self.text = text
        self.sent_text = text
        self.version = 1
        self.ready = False
        self.closed = False
        self.next_id = 0
        self.pending = {}
        self.goal_id = None
        self.runtime = runtime if runtime is not None else LeanRuntime()
        self.command = self.runtime.server_command(False)
        # Teaching mode does not evaluate an arbitrary lakefile.
        self.root = self.file.parent
        self.transport = Transport(self.command, self.root, env=self.runtime.environment())
        self.request("initialize", {
            "processId": os.getpid(),
            "rootUri": self.root.as_uri(),
            "workspaceFolders": [{"uri": self.root.as_uri(), "name": self.root.name}],
            "capabilities": {
                "general": {"positionEncodings": ["utf-16"]},
                "textDocument": {"publishDiagnostics": {"versionSupport": True}},
            },
            "clientInfo": {"name": "Local Lean IDE", "version": "0.1"},
        }, self._initialized)

    def _send(self, **fields):
        self.transport.send({"jsonrpc": "2.0", **fields})

    def notify(self, method, params):
        self._send(method=method, params=params)

    def request(self, method, params, callback):
        self.next_id += 1
        ident = self.next_id
        self.pending[ident] = callback
        self._send(id=ident, method=method, params=params)
        return ident

    def _initialized(self, result, error):
        if error:
            self.listener("error", str(error))
            return
        capabilities = (result or {}).get("capabilities", {})
        if capabilities.get("positionEncoding", "utf-16") != "utf-16":
            self.listener("error", "Server does not use UTF-16 positions")
            return
        sync = capabilities.get("textDocumentSync", 2)
        self.sync = sync.get("change", 2) if isinstance(sync, dict) else sync
        self.notify("initialized", {})
        self.sent_text = self.text
        self.notify("textDocument/didOpen", {"textDocument": {
            "uri": self.uri, "languageId": "lean4",
            "version": self.version, "text": self.text}})
        self.ready = True
        self.listener("ready", " ".join(self.command))

    def change(self, text):
        self.text = text
        if not self.ready or text == self.sent_text:
            return
        self.version += 1
        self.cancel_goal()
        if self.sync == 2:
            # A single ranged replacement is valid incremental synchronization.
            change = {"range": {"start": {"line": 0, "character": 0},
                                "end": position(self.sent_text)}, "text": text}
        else:
            change = {"text": text}
        self.notify("textDocument/didChange", {
            "textDocument": {"uri": self.uri, "version": self.version},
            "contentChanges": [change]})
        self.sent_text = text

    def saved(self):
        if self.ready:
            self.notify("textDocument/didSave", {
                "textDocument": {"uri": self.uri}, "text": self.text})

    def cancel_goal(self):
        if self.goal_id is not None:
            self.pending.pop(self.goal_id, None)
            self.notify("$/cancelRequest", {"id": self.goal_id})
            self.goal_id = None

    def goal(self, pos):
        if not self.ready:
            return
        self.cancel_goal()
        version = self.version

        def done(result, error):
            self.goal_id = None
            if version != self.version:
                return
            if error:
                self.listener("goal", "Goal unavailable: " + str(error.get("message", error)))
            elif result is None:
                self.listener("goal", "No tactic proof at this position.")
            else:
                goals = result.get("goals")
                self.listener("goal", "\n\n".join(goals) if goals else
                              ("No goals remaining." if goals == [] else result.get("rendered", "")))

        self.goal_id = self.request("$/lean/plainGoal", {
            "textDocument": {"uri": self.uri}, "position": pos}, done)

    def poll(self):
        """Run on the caller's event-loop thread; never touch GUI in workers."""
        for _ in range(100):
            try:
                kind, payload = self.transport.events.get_nowait()
            except queue.Empty:
                return
            if kind != "message":
                if kind == "exit":
                    self.ready = False
                    self.pending.clear()
                self.listener(kind, payload)
                continue
            msg = payload
            if "method" not in msg:
                cb = self.pending.pop(msg.get("id"), None)
                if cb:
                    cb(msg.get("result"), msg.get("error"))
                continue
            method, params = msg["method"], msg.get("params") or {}
            if "id" in msg:
                if method == "workspace/configuration":
                    self._send(id=msg["id"], result=[None for _ in params.get("items", [])])
                elif method == "workspace/workspaceFolders":
                    self._send(id=msg["id"], result=[{"uri": self.root.as_uri(), "name": self.root.name}])
                elif method in ("client/registerCapability", "client/unregisterCapability",
                                "window/workDoneProgress/create"):
                    self._send(id=msg["id"], result=None)
                else:
                    self._send(id=msg["id"], error={"code": -32601, "message": "Unsupported client method"})
            elif method == "textDocument/publishDiagnostics" and params.get("uri") == self.uri:
                if params.get("version") in (None, self.version):
                    self.listener("diagnostics", params.get("diagnostics", []))
            elif method == "$/lean/fileProgress":
                doc = params.get("textDocument", {})
                if doc.get("uri") == self.uri and doc.get("version") in (None, self.version):
                    self.listener("progress", params.get("processing", []))
            elif method in ("window/logMessage", "window/showMessage"):
                self.listener("log", params.get("message", ""))

    def close(self):
        if self.closed:
            return
        self.closed = True
        if not self.ready:
            self.pending.clear()
            self.transport.close()
            return
        self.cancel_goal()
        self.notify("textDocument/didClose", {"textDocument": {"uri": self.uri}})
        self.next_id += 1
        shutdown_id = self.next_id
        self._send(id=shutdown_id, method="shutdown", params=None)
        self.ready = False
        self.pending.clear()

        def finish():
            deadline = time.monotonic() + 2
            graceful = False
            while time.monotonic() < deadline:
                try:
                    kind, msg = self.transport.events.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                if kind == "exit":
                    break
                if kind == "message" and msg.get("id") == shutdown_id and "method" not in msg:
                    if "error" not in msg:
                        self.notify("exit", None)
                        graceful = True
                    break
            self.transport.close(graceful=graceful)

        threading.Thread(target=finish, daemon=False).start()
