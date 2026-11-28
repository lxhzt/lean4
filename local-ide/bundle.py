"""Build a portable IDE folder from a complete, native Lean distribution.

Only the packaging machine needs an existing Lean build or extracted release.
The resulting IDE starts its own private copy, never the system Lean.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
import json
import os

from runtime import LeanRuntime
from mathlib_bundle import stage_mathlib


HERE = Path(__file__).resolve().parent
APP_FILES = ("main.py", "lean_backend.py", "lsp.py", "runtime.py", "README.md",
             "proof_check.py", "process_limits.py", "selftest.py", "teaching_cases.py", "payload.py")


def check(runtime):
    env = runtime.environment()
    # Remove all non-bundled executable paths except basic operating-system paths
    # for these smoke tests (not for project builds, which may require git/clang).
    system = Path(env.get("SystemRoot", r"C:\Windows"))
    os_paths = [system / "System32", system] if os.name == "nt" else [Path("/usr/bin"), Path("/bin")]
    env["PATH"] = os.pathsep.join(map(str, [runtime.bin, *os_paths]))
    with tempfile.TemporaryDirectory() as tmp:
        def run(args):
            return subprocess.run(
                [str(a) for a in args], cwd=tmp, env=env, check=True,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=240,
            ).stdout.strip()

        lean = runtime.executable("lean")
        version = run([lean, "--version"])
        lake = run([runtime.executable("lake"), "--version"])
        example = Path(tmp) / "Smoke.lean"
        example.write_text("import Mathlib\nexample (n : Nat) : n = n := by rfl\n", encoding="utf-8")
        run([lean, "-o", Path(tmp) / "Smoke.olean", example])
        return {"lean": version, "lake": lake}


def bundle(source, output, mathlib):
    source = LeanRuntime(source, require_mathlib=False).root
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Output already exists: " + str(output))
    if source == output or source in output.parents:
        raise ValueError("Output must not be inside the source toolchain")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stage beside the final destination, then publish only after validation.
    with tempfile.TemporaryDirectory(prefix=".lean-ide-", dir=output.parent) as tmp:
        staged = Path(tmp) / "app"
        staged.mkdir()
        for name in APP_FILES:
            shutil.copy2(HERE / name, staged / name)
        shutil.copytree(HERE / "examples", staged / "examples")
        runtime_dir = staged / "runtime" / "lean"
        shutil.copytree(source, runtime_dir)
        # Retain the license included with a release; for a source-built toolchain
        # also include the fork's upstream license and notices if present.
        for name in ("LICENSE", "LICENSES", "NOTICE"):
            src = HERE.parent / name
            dest = runtime_dir / name
            if src.is_file() and not dest.exists():
                shutil.copy2(src, dest)
            elif src.is_dir() and not dest.exists():
                shutil.copytree(src, dest)
        stage_mathlib(mathlib, staged / "runtime" / "mathlib")
        metadata = check(LeanRuntime(runtime_dir))
        (staged / "runtime" / "version.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staged.rename(output)
    print("Bundle created:", output)
    print(metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True,
                        help="Complete toolchain root (contains bin/ and lib/), not bin/")
    parser.add_argument("--mathlib", required=True, help="Complete built Mathlib checkout")
    parser.add_argument("--output", default=str(HERE / "dist" / "LocalLeanIDE"))
    args = parser.parse_args()
    try:
        bundle(args.runtime, args.output, args.mathlib)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, "Bundle failed: " + str(exc) + "\n" +
                    str(getattr(exc, "stderr", "") or "") + "\n")


if __name__ == "__main__":
    main()
