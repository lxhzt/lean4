"""Build a single-file Windows x64 EXE with private Python/Tk and Lean."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from bundle import bundle


HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, help="Complete native Lean distribution root")
    parser.add_argument("--output", required=True, help="Destination .exe")
    args = parser.parse_args()
    if os.name != "nt" or sys.maxsize <= 2**32:
        parser.error("Build using 64-bit Python on Windows.")
    output = Path(args.output).resolve()
    if output.suffix.lower() != ".exe" or output.exists():
        parser.error("Provide a new .exe output path.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lean-ide-build-") as temp:
        temp = Path(temp)
        staged = temp / "app"
        bundle(args.runtime, staged)
        # Runtime files must retain their original relative paths; do not
        # ask PyInstaller to inspect/relocate Lean's DLLs as Python modules.
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--onefile", "--windowed", "--noupx", "--name", "LocalLeanIDE",
            "--distpath", str(temp / "dist"), "--workpath", str(temp / "work"),
            "--specpath", str(temp), "--paths", str(HERE),
            "--add-data", str(staged / "runtime") + ":runtime",
            str(HERE / "main.py"),
        ], cwd=str(HERE), check=True)
        shutil.copy2(temp / "dist" / "LocalLeanIDE.exe", output)
    print("Built", output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
