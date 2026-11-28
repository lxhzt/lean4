"""Install the embedded Lean/Mathlib payload once and reuse it across launches."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
import zipfile

from runtime import LeanRuntime, configure_runtime


@dataclass(frozen=True)
class PayloadResult:
    runtime_dir: Path
    cache_hit: bool


class _ProgressWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("大学数学证明验证器 - 首次初始化")
        self.root.geometry("470x150")
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", lambda: None)
        self.label = ttk.Label(self.root, text="正在准备本地数学环境……", padding=(18, 18, 18, 8))
        self.label.pack(fill="x")
        self.bar = ttk.Progressbar(self.root, orient="horizontal", mode="determinate",
                                   maximum=1000, length=420)
        self.bar.pack(padx=18, pady=8, fill="x")
        self.detail = ttk.Label(self.root, text="首次初始化只需执行一次，请勿关闭程序", padding=(18, 4, 18, 12))
        self.detail.pack(fill="x")
        self.root.update_idletasks()
        self._center()

    def _center(self):
        self.root.update_idletasks()
        width, height = self.root.winfo_width(), self.root.winfo_height()
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def update(self, phase, done, total):
        self.label.configure(text=phase)
        ratio = 1.0 if total <= 0 else min(1.0, done / total)
        self.bar["value"] = int(ratio * 1000)
        self.detail.configure(text=f"{done / 1024**3:.2f} / {total / 1024**3:.2f} GB")
        self.root.update_idletasks()
        self.root.update()

    def close(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def _data_root(executable):
    override = os.environ.get("LEAN_IDE_HOME")
    if override:
        root = Path(override).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".lean-ide-write-", dir=root, delete=True):
            pass
        return root

    # Portable default: keep the persistent runtime beside the EXE. If that
    # location is read-only (e.g. Program Files), fall back to Local AppData.
    candidate = Path(executable).resolve().parent / "LocalLeanIDE-data"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".lean-ide-write-", dir=candidate, delete=True):
            pass
        return candidate
    except OSError:
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        root = local / "UniversityProofChecker" / "LocalLeanIDE-v3"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".lean-ide-write-", dir=root, delete=True):
            pass
        return root


def _safe_members(archive):
    for item in archive.infolist():
        name = item.filename.replace("\\", "/")
        path = PurePosixPath(name)
        if (not name or name.startswith("/") or ":" in path.parts[0]
                or any(part in ("", ".", "..") for part in path.parts)
                or "\x00" in name):
            raise ValueError("Unsafe path in bundled archive: " + item.filename)
        # Do not materialize symlinks from an archive.
        mode = (item.external_attr >> 16) & 0xFFFF
        if mode and (mode & 0o170000) == 0o120000:
            raise ValueError("Symbolic links are not allowed in bundled archives: " + item.filename)
        yield item, path


def _archive_size(archive_path):
    with zipfile.ZipFile(archive_path) as archive:
        return sum(item.file_size for item in archive.infolist())


def _extract_checked(archive_path, destination, progress=None, phase="正在释放文件"):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    total = _archive_size(archive_path)
    if shutil.disk_usage(destination).free < total + 1024**3:
        raise OSError(
            f"磁盘空间不足。需要至少 {total / 1024**3 + 1:.1f} GB 可用空间；"
            f"目标位置：{destination}"
        )
    done = 0
    with zipfile.ZipFile(archive_path) as archive:
        for item, relative in _safe_members(archive):
            target = (destination.joinpath(*relative.parts)).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("Invalid bundled archive path: " + item.filename)
            if item.is_dir() or item.filename.endswith(("/", "\\")):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item, "r") as source, target.open("wb") as output:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    done += len(chunk)
                    if progress is not None:
                        progress(phase, done, total)
            if progress is not None:
                progress(phase, done, total)
    return total


def _metadata_from_executable(executable):
    with zipfile.ZipFile(executable) as archive:
        metadata = json.loads(archive.read("runtime/mathlib_bundle.json").decode("utf-8"))
    bundle_id = metadata.get("bundle_id")
    if not isinstance(bundle_id, str) or not bundle_id or len(bundle_id) > 80:
        raise ValueError("Invalid runtime bundle identity in EXE")
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in bundle_id):
        raise ValueError("Invalid runtime bundle identity in EXE")
    filename = metadata.get("filename")
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValueError("Invalid Mathlib bundle filename")
    digest = metadata.get("mathlib_archive_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
        raise ValueError("Invalid Mathlib archive checksum in EXE")
    return metadata


def _manifest_digest(mathlib_archive):
    with zipfile.ZipFile(mathlib_archive) as archive:
        data = archive.read("mathlib/manifest.json")
    return hashlib.sha256(data).hexdigest()




def _sha256_file(path, progress=None):
    digest = hashlib.sha256()
    total = Path(path).stat().st_size
    done = 0
    with Path(path).open("rb") as stream:
        while True:
            chunk = stream.read(8 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            done += len(chunk)
            if progress is not None:
                progress("正在校验 Mathlib 数据包", done, total)
    return digest.hexdigest()


def _valid_install(runtime_dir, metadata, executable, mathlib_archive):
    marker_path = runtime_dir / ".install-complete.json"
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        exe_stat = executable.stat()
        mathlib_stat = mathlib_archive.stat()
        if marker.get("bundle_id") != metadata["bundle_id"]:
            return False
        if marker.get("mathlib_archive_size") != mathlib_stat.st_size:
            return False
        if marker.get("mathlib_archive_mtime_ns") != mathlib_stat.st_mtime_ns:
            return False
        if marker.get("exe_size") != exe_stat.st_size or marker.get("exe_mtime_ns") != exe_stat.st_mtime_ns:
            return False
        if marker.get("mathlib_archive_sha256") != metadata.get("mathlib_archive_sha256"):
            return False
        LeanRuntime(runtime_dir / "lean")
        sidecar = (runtime_dir / "mathlib" / "mathlib" / "lib" / "lean" /
                   "Mathlib" / "LinearAlgebra" / "Eigenspace" / "Charpoly.olean.private")
        return sidecar.is_file()
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def load_payload(executable, show_progress=True):
    """Install once under LEAN_IDE_HOME (or beside the EXE) and reuse forever."""
    executable = Path(executable).resolve()
    metadata = _metadata_from_executable(executable)
    mathlib_archive = executable.with_name(metadata["filename"])
    if not mathlib_archive.is_file():
        raise FileNotFoundError(
            "Mathlib 数据包必须与 EXE 放在同一个文件夹：\n" + str(mathlib_archive)
        )
    archive_stat = mathlib_archive.stat()
    expected_size = metadata.get("mathlib_archive_size")
    if expected_size is not None and archive_stat.st_size != expected_size:
        raise OSError("Mathlib ZIP 大小与当前 EXE 版本不匹配，请重新下载完整构建附件。")

    data_root = _data_root(executable)
    runtimes = data_root / "runtimes"
    runtimes.mkdir(parents=True, exist_ok=True)
    target = runtimes / metadata["bundle_id"]
    runtime_dir = target / "runtime"
    if _valid_install(runtime_dir, metadata, executable, mathlib_archive):
        configure_runtime(runtime_dir / "lean")
        return PayloadResult(runtime_dir=runtime_dir, cache_hit=True)

    stage = runtimes / (metadata["bundle_id"] + ".installing-" + str(os.getpid()))
    for stale in runtimes.glob(metadata["bundle_id"] + ".installing-*"):
        if stale != stage:
            shutil.rmtree(stale, ignore_errors=True)
    if stage.exists():
        shutil.rmtree(stage, ignore_errors=True)

    splash = None
    try:
        if show_progress:
            splash = _ProgressWindow()

        # Verify the exact companion archive before installing it. This is
        # done only on first install or repair, never on a normal cached launch.
        if _manifest_digest(mathlib_archive) != metadata["mathlib_manifest_sha256"]:
            raise OSError("Mathlib manifest 与当前 EXE 不匹配，请确认两个文件来自同一次构建。")
        archive_sha = _sha256_file(mathlib_archive, splash.update if splash else None)
        if archive_sha != metadata["mathlib_archive_sha256"]:
            raise OSError("Mathlib ZIP 的 SHA-256 校验失败，请重新下载完整构建附件。")

        stage.mkdir(parents=True)
        if splash:
            splash.update("正在释放内置 Lean 4 运行环境……", 0, 1)
        _extract_checked(executable, stage, splash.update if splash else None,
                         "正在释放内置 Lean 4 运行环境")
        if splash:
            splash.update("正在安装 Mathlib 及其全部依赖（首次启动）……", 0, 1)
        _extract_checked(mathlib_archive, stage / "runtime",
                         splash.update if splash else None,
                         "正在安装 Mathlib 及其全部依赖")
        staged_runtime = stage / "runtime"
        if _manifest_digest_from_directory(staged_runtime / "mathlib" / "manifest.json") != metadata["mathlib_manifest_sha256"]:
            raise OSError("解压后的 Mathlib manifest 校验失败。")
        LeanRuntime(staged_runtime / "lean")
        sidecar = (staged_runtime / "mathlib" / "mathlib" / "lib" / "lean" /
                   "Mathlib" / "LinearAlgebra" / "Eigenspace" / "Charpoly.olean.private")
        if not sidecar.is_file():
            raise OSError("Mathlib 安装不完整：缺少必要的 private 模块文件。")
        exe_stat = executable.stat()
        mathlib_stat = mathlib_archive.stat()
        marker = {
            "bundle_id": metadata["bundle_id"],
            "toolchain": metadata["toolchain"],
            "mathlib_archive_sha256": metadata["mathlib_archive_sha256"],
            "mathlib_archive_size": mathlib_stat.st_size,
            "mathlib_archive_mtime_ns": mathlib_stat.st_mtime_ns,
            "exe_size": exe_stat.st_size,
            "exe_mtime_ns": exe_stat.st_mtime_ns,
        }
        (staged_runtime / ".install-complete.json").write_text(
            json.dumps(marker, indent=2), encoding="utf-8")
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        stage.rename(target)
        configure_runtime(runtime_dir / "lean")
        if splash:
            splash.update("初始化完成，正在启动界面……", 1, 1)
        return PayloadResult(runtime_dir=runtime_dir, cache_hit=False)
    except BaseException:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        raise
    finally:
        if splash:
            splash.close()


def _manifest_digest_from_directory(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
