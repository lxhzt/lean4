"""Build a native Windows EXE plus a separate, version-locked Mathlib data archive."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

from mathlib_bundle import stage_mathlib, link_or_copy
from runtime import LeanRuntime
from bundle import check
from proof_check import verify
from teaching_cases import CASES


HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--mathlib", required=True, help="Locked Mathlib checkout with full cache")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if os.name != "nt" or sys.maxsize <= 2**32:
        parser.error("Use a Windows x64 build machine with MSVC and Python.")
    output = Path(args.output).resolve()
    if output.suffix.lower() != ".exe" or output.exists():
        parser.error("Provide a new .exe output path.")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(".building")
    if partial.exists():
        raise FileExistsError(partial)
    mathlib_partial = None
    try:
        with tempfile.TemporaryDirectory(prefix="lean-v2-build-") as folder:
            folder = Path(folder)
            staged = folder / "runtime"
            staged.mkdir()
            shutil.copytree(Path(args.runtime).resolve(), staged / "lean", copy_function=link_or_copy)
            stage_mathlib(args.mathlib, staged / "mathlib")
            required_sidecar = Path(args.mathlib) / ".lake" / "build" / "lib" / "lean" / "Mathlib" / "LinearAlgebra" / "Eigenspace" / "Charpoly.olean.private"
            staged_sidecar = staged / "mathlib" / "mathlib" / "lib" / "lean" / "Mathlib" / "LinearAlgebra" / "Eigenspace" / "Charpoly.olean.private"
            if not required_sidecar.is_file():
                raise RuntimeError("Required source private module artifact missing: " + str(required_sidecar))
            if not staged_sidecar.is_file() or staged_sidecar.stat().st_size != required_sidecar.stat().st_size:
                raise RuntimeError("Required private module artifact missing or truncated after staging: " + str(staged_sidecar))
            runtime = LeanRuntime(staged / "lean")
            metadata = check(runtime)
            (staged / "version.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            manifest = json.loads((staged / "mathlib" / "manifest.json").read_text(encoding="utf-8"))
            toolchain = manifest["toolchain"].split(":")[-1]
            mathlib_name = "Mathlib-" + toolchain + "-Windows-x64.zip"
            (staged / "mathlib_bundle.json").write_text(
                json.dumps({"filename": mathlib_name, "toolchain": manifest["toolchain"]}, indent=2),
                encoding="utf-8")
            # Prove that the staged runtime and Mathlib actually work before packaging.
            for name, expected, source in CASES:
                result = verify(source, timeout=480, runtime=runtime, memory_bytes=None)
                if result.status != expected:
                    raise RuntimeError(name + ": expected " + expected + ", got " +
                                       result.status + "\n" + result.output)
                print("Passed staged classroom case:", name, flush=True)
            subprocess.run([
                sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                "--onefile", "--windowed", "--noupx", "--name", "frontend",
                "--distpath", str(folder / "dist"), "--workpath", str(folder / "work"),
                "--specpath", str(folder), "--paths", str(HERE), str(HERE / "main.py"),
            ], cwd=str(HERE), check=True)
            subprocess.run(["cl", "/nologo", "/std:c++17", "/EHsc", "/MT", "/O2",
                            str(HERE / "launcher.cpp"), "/link", "/SUBSYSTEM:WINDOWS",
                            "user32.lib", "shell32.lib", "/OUT:launcher.exe"],
                           cwd=folder, check=True)
            frontend = folder / "dist" / "frontend.exe"
            shutil.copy2(folder / "launcher.exe", partial)
            offset = partial.stat().st_size
            length = frontend.stat().st_size
            with partial.open("ab") as stream, frontend.open("rb") as inner:
                shutil.copyfileobj(inner, stream)
            # Keep the application EXE small. Only Lean and the GUI are embedded.
            with zipfile.ZipFile(partial, "a", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=3, allowZip64=True) as archive:
                for file in (staged / "lean").rglob("*"):
                    if file.is_file():
                        archive.write(file, file.relative_to(staged.parent).as_posix())
                for name in ("version.json", "mathlib_bundle.json"):
                    archive.write(staged / name, (Path("runtime") / name).as_posix())
            with partial.open("ab") as stream:
                stream.write(struct.pack("<QQ8s", offset, length, b"LEANV2!!"))
            with zipfile.ZipFile(partial) as archive:
                if "runtime/lean/bin/lean.exe" not in archive.namelist():
                    raise RuntimeError("Embedded Lean runtime missing")
                if "runtime/mathlib_bundle.json" not in archive.namelist():
                    raise RuntimeError("Mathlib archive manifest missing")

            mathlib_partial = output.parent / (mathlib_name + ".building")
            mathlib_final = output.parent / mathlib_name
            if mathlib_final.exists() or mathlib_partial.exists():
                raise FileExistsError(mathlib_final)
            with zipfile.ZipFile(mathlib_partial, "w", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=3, allowZip64=True) as archive:
                for file in (staged / "mathlib").rglob("*"):
                    if file.is_file():
                        archive.write(file, file.relative_to(staged).as_posix())
            with zipfile.ZipFile(mathlib_partial) as archive:
                if "mathlib/manifest.json" not in archive.namelist():
                    raise RuntimeError("Separate Mathlib data archive is incomplete")
                if "mathlib/mathlib/lib/lean/Mathlib/LinearAlgebra/Eigenspace/Charpoly.olean.private" not in archive.namelist():
                    raise RuntimeError("Required private Mathlib artifact missing from data archive")
            mathlib_partial.rename(mathlib_final)
            partial.rename(output)
        print("Built", output, output.stat().st_size, "bytes")
        print("Mathlib data:", mathlib_final, mathlib_final.stat().st_size, "bytes")
    finally:
        if partial.exists():
            partial.unlink()
        if mathlib_partial is not None and mathlib_partial.exists():
            mathlib_partial.unlink()


if __name__ == "__main__":
    main()
