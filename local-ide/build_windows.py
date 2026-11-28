"""Build the v3 Windows EXE and its version-locked Mathlib archive."""
import argparse
import hashlib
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


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            chunk = stream.read(8 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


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
    mathlib_final = None
    published_mathlib = False
    try:
        with tempfile.TemporaryDirectory(prefix="lean-v3-build-") as folder:
            folder = Path(folder)
            staged = folder / "runtime"
            staged.mkdir()
            shutil.copytree(Path(args.runtime).resolve(), staged / "lean", copy_function=link_or_copy)
            stage_mathlib(args.mathlib, staged / "mathlib")

            required_sidecar = (Path(args.mathlib) / ".lake" / "build" / "lib" / "lean" /
                                "Mathlib" / "LinearAlgebra" / "Eigenspace" /
                                "Charpoly.olean.private")
            staged_sidecar = (staged / "mathlib" / "mathlib" / "lib" / "lean" /
                              "Mathlib" / "LinearAlgebra" / "Eigenspace" /
                              "Charpoly.olean.private")
            if not required_sidecar.is_file():
                raise RuntimeError("Required source private module artifact missing: " + str(required_sidecar))
            if not staged_sidecar.is_file() or staged_sidecar.stat().st_size != required_sidecar.stat().st_size:
                raise RuntimeError("Required private module artifact missing or truncated after staging: " + str(staged_sidecar))

            runtime = LeanRuntime(staged / "lean")
            version = check(runtime)
            (staged / "version.json").write_text(
                json.dumps(version, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            manifest_path = staged / "mathlib" / "manifest.json"
            manifest_bytes = manifest_path.read_bytes()
            manifest = json.loads(manifest_bytes)
            toolchain = manifest["toolchain"]
            mathlib_name = "Mathlib-" + toolchain.split(":")[-1] + "-Windows-x64.zip"
            manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

            # Build the data archive first. Its digest becomes part of the
            # executable's embedded identity, so mismatched files are rejected.
            mathlib_final = output.parent / mathlib_name
            mathlib_partial = output.parent / (mathlib_name + ".building")
            if mathlib_final.exists() or mathlib_partial.exists():
                raise FileExistsError(mathlib_final)
            with zipfile.ZipFile(mathlib_partial, "w", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=3, allowZip64=True) as archive:
                for file in (staged / "mathlib").rglob("*"):
                    if file.is_file():
                        archive.write(file, file.relative_to(staged).as_posix())
            with zipfile.ZipFile(mathlib_partial) as archive:
                names = set(archive.namelist())
                required = {
                    "mathlib/manifest.json",
                    "mathlib/mathlib/lib/lean/Mathlib/LinearAlgebra/Eigenspace/Charpoly.olean.private",
                }
                if not required.issubset(names):
                    raise RuntimeError("Required Mathlib files are missing from the data archive")
            archive_sha = sha256_file(mathlib_partial)
            archive_size = mathlib_partial.stat().st_size

            identity = {
                "toolchain": toolchain,
                "lean": version["lean"],
                "lake": version["lake"],
                "mathlib_manifest_sha256": manifest_sha,
                "mathlib_archive_sha256": archive_sha,
            }
            bundle_id = hashlib.sha256(
                json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()[:24]
            (staged / "mathlib_bundle.json").write_text(json.dumps({
                "filename": mathlib_name,
                "toolchain": toolchain,
                "bundle_id": bundle_id,
                "mathlib_manifest_sha256": manifest_sha,
                "mathlib_archive_sha256": archive_sha,
                "mathlib_archive_size": archive_size,
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            # Real proof acceptance tests run against the exact staged payload.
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

            # Lean and small manifests stay embedded in the application EXE.
            with zipfile.ZipFile(partial, "a", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=3, allowZip64=True) as archive:
                for file in (staged / "lean").rglob("*"):
                    if file.is_file():
                        archive.write(file, file.relative_to(staged.parent).as_posix())
                for name in ("version.json", "mathlib_bundle.json"):
                    archive.write(staged / name, (Path("runtime") / name).as_posix())
            with partial.open("ab") as stream:
                stream.write(struct.pack("<QQ8s", offset, length, b"LEANV3!!"))
            with zipfile.ZipFile(partial) as archive:
                names = set(archive.namelist())
                if "runtime/lean/bin/lean.exe" not in names:
                    raise RuntimeError("Embedded Lean runtime missing")
                if "runtime/mathlib_bundle.json" not in names:
                    raise RuntimeError("Embedded runtime manifest missing")

            mathlib_partial.rename(mathlib_final)
            partial.rename(output)
            published_mathlib = True

        print("Built", output, output.stat().st_size, "bytes")
        print("Mathlib data:", mathlib_final, mathlib_final.stat().st_size, "bytes")
        print("Bundle identity:", bundle_id)
    finally:
        if partial.exists():
            partial.unlink()
        if mathlib_partial is not None and mathlib_partial.exists():
            mathlib_partial.unlink()
        if not published_mathlib and mathlib_final is not None and mathlib_final.exists():
            mathlib_final.unlink()


if __name__ == "__main__":
    main()
