"""Transport only: no Lean or GUI dependencies."""
import json
import os
import sys
import queue
import subprocess
import threading


def encode(message):
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


def read_message(stream):
    headers = {}
    while True:
        line = stream.readline()
        if not line:
            if not headers:
                return None
            raise EOFError("Incomplete LSP header")
        if line in (b"\r\n", b"\n"):
            break
        name, value = line.decode("ascii").split(":", 1)
        headers[name.lower()] = value.strip()
    size = int(headers["content-length"])
    if not 0 <= size <= 64 * 1024 * 1024:
        raise ValueError("Invalid LSP message size")
    body = stream.read(size)
    if len(body) != size:
        raise EOFError("Incomplete LSP body")
    return json.loads(body.decode("utf-8"))


class Transport:
    def __init__(self, command, cwd, env=None):
        self.events = queue.Queue()
        self.outgoing = queue.Queue()
        # PyInstaller on Windows sets a DLL directory for its own Python
        # runtime. Do not leak that search directory into native Lean.
        reset = os.name == "nt" and getattr(sys, "frozen", False)
        if reset:
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            self.process = subprocess.Popen(
                command, cwd=str(cwd), env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        finally:
            if reset:
                ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))
        for target in (self._reader, self._writer, self._stderr):
            threading.Thread(target=target, daemon=True).start()

    def send(self, message):
        self.outgoing.put(encode(message))

    def _reader(self):
        try:
            while True:
                msg = read_message(self.process.stdout)
                if msg is None:
                    break
                self.events.put(("message", msg))
        except Exception as exc:
            self.events.put(("error", str(exc)))
        finally:
            self.events.put(("exit", None))

    def _writer(self):
        try:
            while True:
                data = self.outgoing.get()
                if data is None:
                    break
                self.process.stdin.write(data)
                self.process.stdin.flush()
        except (OSError, ValueError) as exc:
            self.events.put(("error", str(exc)))

    def _stderr(self):
        for line in iter(self.process.stderr.readline, b""):
            self.events.put(("log", line.decode("utf-8", errors="replace").rstrip()))

    def close(self, graceful=False):
        self.outgoing.put(None)

        def reap():
            try:
                if graceful:
                    self.process.wait(timeout=2)
                else:
                    self.process.terminate()
                    self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            except OSError:
                pass
            finally:
                for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
                    stream.close()

        threading.Thread(target=reap, daemon=False).start()
