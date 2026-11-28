"""Extract trusted distribution data from the native launcher ZIP64 overlay."""
from pathlib import Path
import shutil
import tempfile
import zipfile

from runtime import configure_runtime


def load_payload(executable):
    # Lifetime belongs to the application; cleanup on orderly exit.
    directory = tempfile.TemporaryDirectory(prefix="lean-v2-", ignore_cleanup_errors=True)
    root = Path(directory.name)
    try:
        with zipfile.ZipFile(executable) as archive:
            total = sum(info.file_size for info in archive.infolist())
            if shutil.disk_usage(root).free < total + 512 * 1024**2:
                raise OSError("Not enough free disk space to extract bundled Lean and Mathlib.")
            for item in archive.infolist():
                dest = (root / item.filename).resolve()
                if not dest.is_relative_to(root.resolve()):
                    raise ValueError("Invalid embedded archive path")
                archive.extract(item, root)
        configure_runtime(root / "runtime" / "lean")
        return directory
    except BaseException:
        directory.cleanup()
        raise
