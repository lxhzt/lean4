import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import payload


class FakeRuntime:
    def __init__(self, root):
        self.root = Path(root)
        assert (self.root / "bin" / "lean.exe").is_file()
        assert (self.root / "lib" / "lean" / "Init.olean").is_file()
        assert (self.root.parent / "mathlib" / "manifest.json").is_file()
        assert (self.root.parent / "mathlib" / "mathlib" / "lib" / "lean" / "Mathlib.olean").is_file()


def write_fixture(directory):
    directory = Path(directory)
    manifest = {
        "toolchain": "leanprover/lean4:v4.36.0",
        "packages": [],
    }
    mathlib = directory / "Mathlib-test.zip"
    with zipfile.ZipFile(mathlib, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("mathlib/manifest.json", json.dumps(manifest))
        archive.writestr("mathlib/mathlib/lib/lean/Mathlib.olean", b"mathlib")
        archive.writestr(
            "mathlib/mathlib/lib/lean/Mathlib/LinearAlgebra/Eigenspace/Charpoly.olean.private",
            b"private",
        )
    manifest_sha = hashlib.sha256(json.dumps(manifest).encode()).hexdigest()
    archive_sha = hashlib.sha256(mathlib.read_bytes()).hexdigest()
    metadata = {
        "filename": mathlib.name,
        "toolchain": manifest["toolchain"],
        "bundle_id": "test-bundle-123",
        "mathlib_manifest_sha256": manifest_sha,
        "mathlib_archive_sha256": archive_sha,
        "mathlib_archive_size": mathlib.stat().st_size,
    }
    executable = directory / "LocalLeanIDE-v3.exe"
    with zipfile.ZipFile(executable, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("runtime/mathlib_bundle.json", json.dumps(metadata))
        archive.writestr("runtime/version.json", "{}")
        archive.writestr("runtime/lean/bin/lean.exe", b"lean")
        archive.writestr("runtime/lean/bin/lake.exe", b"lake")
        archive.writestr("runtime/lean/lib/lean/Init.olean", b"init")
    return executable, mathlib


class PayloadTests(unittest.TestCase):
    def test_extract_progress_and_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive_path = root / "sample.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("folder/file.txt", "persistent")
            destination = root / "out"
            events = []
            with patch.object(payload.shutil, "disk_usage",
                              return_value=SimpleNamespace(free=10 * 1024**3)):
                payload._extract_checked(archive_path, destination,
                                         lambda *args: events.append(args), "extract")
            self.assertEqual((destination / "folder" / "file.txt").read_text(), "persistent")
            self.assertTrue(events)
            self.assertEqual(events[-1][0], "extract")

    def test_reject_zip_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive_path = root / "bad.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../escape.txt", "bad")
            with patch.object(payload.shutil, "disk_usage",
                              return_value=SimpleNamespace(free=10 * 1024**3)):
                with self.assertRaises(ValueError):
                    payload._extract_checked(archive_path, root / "out")
            self.assertFalse((root / "escape.txt").exists())

    def test_first_install_is_persistent_and_second_load_reuses_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable, _ = write_fixture(root)
            data = root / "chosen-data"
            old = os.environ.get("LEAN_IDE_HOME")
            os.environ["LEAN_IDE_HOME"] = str(data)
            try:
                with patch.object(payload, "LeanRuntime", FakeRuntime), \
                     patch.object(payload, "configure_runtime") as configure, \
                     patch.object(payload.shutil, "disk_usage",
                                  return_value=SimpleNamespace(free=20 * 1024**3)):
                    first = payload.load_payload(executable, show_progress=False)
                    self.assertFalse(first.cache_hit)
                    marker = first.runtime_dir / ".install-complete.json"
                    self.assertTrue(marker.is_file())
                    marker_time = marker.stat().st_mtime_ns

                    second = payload.load_payload(executable, show_progress=False)
                    self.assertTrue(second.cache_hit)
                    self.assertEqual(first.runtime_dir, second.runtime_dir)
                    self.assertEqual(marker_time, marker.stat().st_mtime_ns)
                    self.assertEqual(configure.call_count, 2)
            finally:
                if old is None:
                    os.environ.pop("LEAN_IDE_HOME", None)
                else:
                    os.environ["LEAN_IDE_HOME"] = old

    def test_environment_override_selects_data_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "app.exe"
            exe.touch()
            data = Path(tmp) / "custom-data"
            old = os.environ.get("LEAN_IDE_HOME")
            os.environ["LEAN_IDE_HOME"] = str(data)
            try:
                self.assertEqual(payload._data_root(exe), data.resolve())
            finally:
                if old is None:
                    os.environ.pop("LEAN_IDE_HOME", None)
                else:
                    os.environ["LEAN_IDE_HOME"] = old


if __name__ == "__main__":
    unittest.main()
