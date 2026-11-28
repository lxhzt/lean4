"""Build one native Windows EXE containing a small frozen GUI and ZIP64 data."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import json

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
            # Early gate before the expensive large archive is created.
            name, expected, source = CASES[0]
            result = verify(source, timeout=240, runtime=runtime)
            if result.status != expected:
                raise RuntimeError(name + ": " + result.status + "\n" + result.output)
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
            # Avoid PyInstaller's archive-size constraints: the native launcher
            # extracts the small frontend; Python's ZIP64 implementation reads
            # the large archive from the outer EXE. No external unzip program.
            with zipfile.ZipFile(partial, "a", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=3, allowZip64=True) as archive:
                for file in staged.rglob("*"):
                    if file.is_file():
                        archive.write(file, file.relative_to(folder).as_posix())
            with partial.open("ab") as stream:
                stream.write(struct.pack("<QQ8s", offset, length, b"LEANV2!!"))
            with zipfile.ZipFile(partial) as archive:
                if "runtime/mathlib/manifest.json" not in archive.namelist():
                    raise RuntimeError("Mathlib payload missing")
            partial.rename(output)
        print("Built", output, output.stat().st_size, "bytes")
    finally:
        if partial.exists():
            partial.unlink()


if __name__ == "__main__":
    main()
