"""Load the embedded Lean runtime and the adjacent Mathlib data archive."""
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from runtime import configure_runtime


def _extract_checked(archive_path, destination):
    destination = Path(destination).resolve()
    with zipfile.ZipFile(archive_path) as archive:
        total = sum(item.file_size for item in archive.infolist())
        if shutil.disk_usage(destination).free < total + 512 * 1024**2:
            raise OSError("Not enough free disk space for the bundled Lean/Mathlib data.")
        for item in archive.infolist():
            target = (destination / item.filename).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("Invalid bundled archive path: " + item.filename)
        archive.extractall(destination)


def load_payload(executable):
    """The EXE contains Lean and the GUI; its sibling ZIP contains Mathlib."""
    directory = tempfile.TemporaryDirectory(prefix="lean-v2-", ignore_cleanup_errors=True)
    root = Path(directory.name)
    try:
        executable = Path(executable).resolve()
        _extract_checked(executable, root)
        metadata_path = root / "runtime" / "mathlib_bundle.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        filename = metadata.get("filename")
        if not isinstance(filename, str) or Path(filename).name != filename:
            raise ValueError("Invalid Mathlib bundle filename")
        mathlib_archive = executable.with_name(filename)
        if not mathlib_archive.is_file():
            raise FileNotFoundError(
                "The Mathlib data archive must be next to the EXE: " + str(mathlib_archive))
        _extract_checked(mathlib_archive, root / "runtime")
        configure_runtime(root / "runtime" / "lean")
        return directory
    except BaseException:
        directory.cleanup()
        raise
