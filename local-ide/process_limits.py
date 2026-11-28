"""Process-tree lifetime and memory controls, not a security sandbox."""
import ctypes
from ctypes import wintypes
import os
import signal
import subprocess
import sys
import time


class WindowsJob:
    def __init__(self, process, memory_bytes=None):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.SetInformationJobObject.restype = wintypes.BOOL
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.AssignProcessToJobObject.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                        ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t),
                        ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Counters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in
                        ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                         "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Counters),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        self.k = k
        self.handle = k.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.BasicLimitInformation.LimitFlags = 0x2000
        if memory_bytes is not None:
            limits.BasicLimitInformation.LimitFlags |= 0x0200
            limits.JobMemoryLimit = memory_bytes
        if not k.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error
        if not k.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(process._handle))):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def run_limited(command, cwd, env, cancel, timeout=120, memory_bytes=6 * 1024**3):
    """Returns (status, output). Cancel is a threading.Event.

    Windows uses a Job Object. Child creation before job assignment and
    arbitrary filesystem access remain outside this containment guarantee.
    """
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    reset = os.name == "nt" and getattr(sys, "frozen", False)
    if reset:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        proc = subprocess.Popen(command, cwd=str(cwd), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                creationflags=flags, start_new_session=os.name != "nt")
    finally:
        if reset:
            ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))
    job = None
    try:
        if os.name == "nt":
            job = WindowsJob(proc, memory_bytes)
        deadline = time.monotonic() + timeout
        while True:
            if cancel.is_set() or time.monotonic() >= deadline:
                status = "cancelled" if cancel.is_set() else "timeout"
                if job is not None:
                    job.close()
                elif os.name != "nt":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if proc.poll() is None:
                    proc.kill()
                output, _ = proc.communicate()
                return status, output.decode("utf-8", errors="replace")
            try:
                output, _ = proc.communicate(timeout=0.2)
                return ("ok" if proc.returncode == 0 else "failed",
                        output.decode("utf-8", errors="replace"))
            except subprocess.TimeoutExpired:
                continue
    finally:
        if job is not None:
            job.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
