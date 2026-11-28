"""Location and process environment of the bundled Lean distribution."""
import os
import json
from pathlib import Path


BUNDLED_ROOT = Path(__file__).resolve().parent / "runtime" / "lean"
_runtime_root = None


def configure_runtime(root):
    global _runtime_root
    _runtime_root = Path(root).resolve()


class LeanRuntime:
    def __init__(self, root=None, require_mathlib=True):
        self.root = Path(root if root is not None else (_runtime_root or BUNDLED_ROOT)).resolve()
        self.bin = self.root / "bin"
        missing = [str(p) for p in (
            self.executable("lean"), self.executable("lake"),
            self.root / "lib" / "lean" / "Init.olean",
        ) if not p.is_file()]
        if missing:
            raise FileNotFoundError(
                "Bundled Lean runtime is incomplete. Run bundle.py with a complete "
                "Lean distribution. Missing:\n" + "\n".join(missing))

        self.mathlib = self.root.parent / "mathlib"
        self.packages = []
        if require_mathlib:
            manifest = self.mathlib / "manifest.json"
            if not manifest.is_file():
                raise FileNotFoundError("Missing bundled Mathlib: " + str(manifest))
            self.packages = json.loads(manifest.read_text(encoding="utf-8"))["packages"]
            if not (self.mathlib / "mathlib" / "lib" / "lean" / "Mathlib.olean").is_file():
                raise FileNotFoundError("Bundled Mathlib.olean is missing")
            for package in self.packages:
                for key in ("lib", "src"):
                    if not (self.mathlib / package[key]).is_dir():
                        raise FileNotFoundError("Missing Mathlib dependency: " + package["name"])

    def executable(self, name):
        return self.bin / (name + (".exe" if os.name == "nt" else ""))

    def server_command(self, lake):
        return [str(self.executable("lake" if lake else "lean")),
                "serve" if lake else "--server"]

    def environment(self, source=None):
        env = dict(os.environ if source is None else source)
        elan_home = Path(env.get("ELAN_HOME") or Path.home() / ".elan").resolve()
        # Ignore inherited Lean library paths, toolchain shims and version overrides.
        remove = {"LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT", "LEAN_GITHASH",
                  "LEAN_CC", "LEAN_AR", "LEAN", "LAKE", "ELAN", "ELAN_HOME",
                  "ELAN_TOOLCHAIN", "ELAN_TOOLCHAIN_DIR"}
        for key in list(env):
            if key.upper() in remove:
                del env[key]
        path_key = next((key for key in env if key.upper() == "PATH"), "PATH")
        paths = []
        for entry in env.pop(path_key, "").split(os.pathsep):
            if not entry:
                continue
            candidate = Path(entry.strip('"')).resolve()
            if candidate in (elan_home / "bin", Path.home().resolve() / ".elan" / "bin"):
                continue
            paths.append(entry)
        env["PATH"] = os.pathsep.join([str(self.bin), *paths])
        env["LEAN_SYSROOT"] = str(self.root)
        if self.packages:
            env["LEAN_PATH"] = os.pathsep.join(str(self.mathlib / p["lib"]) for p in self.packages)
            env["LEAN_SRC_PATH"] = os.pathsep.join(str(self.mathlib / p["src"]) for p in self.packages)
            env["PATH"] = os.pathsep.join([env["PATH"], *(str((self.mathlib / p["lib"]).parent) for p in self.packages)])
        return env
