"""Cross-process admission for containers created by X.A.A.'s local Docker backend."""

from __future__ import annotations

import asyncio
import ctypes
import os
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO

DOCKER_BUDGET_MUTEX_NAME = r"Global\XAA-Docker-Resource-Budget-v1"


def docker_budget_lock_path() -> Path:
    """Return the per-user lock path used on platforms without a global mutex."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "XAA" / "docker-resource-budget.lock"
    return Path.home() / ".xaa" / "docker-resource-budget.lock"


def docker_budget_lock_name() -> str:
    """Return the global Windows kernel mutex identity used by every account."""
    return DOCKER_BUDGET_MUTEX_NAME


def _windows_mutex_api() -> tuple[ctypes.WinDLL, ctypes.c_void_p]:
    """Create a global mutex openable by every authenticated local account."""
    from ctypes import wintypes

    class SecurityAttributes(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    descriptor = ctypes.c_void_p()
    convert = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.DWORD),
    ]
    convert.restype = wintypes.BOOL
    # Grant only wait/release rights; users cannot rewrite the lock DACL.
    if not convert(
        "D:(A;;0x00100001;;;AU)(A;;0x00100001;;;SY)",
        1,
        ctypes.byref(descriptor),
        None,
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    attributes = SecurityAttributes(ctypes.sizeof(SecurityAttributes), descriptor, False)
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = [
        ctypes.POINTER(SecurityAttributes),
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    create_mutex.restype = wintypes.HANDLE
    open_mutex = kernel32.OpenMutexW
    open_mutex.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    open_mutex.restype = wintypes.HANDLE
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    try:
        # CreateMutex requests MUTEX_ALL_ACCESS when opening an existing object.
        # OpenMutex lets other accounts request only SYNCHRONIZE | MODIFY_STATE.
        handle = open_mutex(0x00100001, False, DOCKER_BUDGET_MUTEX_NAME)
        if not handle:
            error = ctypes.get_last_error()
            if error != 2:  # ERROR_FILE_NOT_FOUND: create the shared object.
                raise ctypes.WinError(error)
            handle = create_mutex(ctypes.byref(attributes), False, DOCKER_BUDGET_MUTEX_NAME)
            if not handle:
                error = ctypes.get_last_error()
                if error != 5:  # ERROR_ACCESS_DENIED: another account won creation.
                    raise ctypes.WinError(error)
                handle = open_mutex(0x00100001, False, DOCKER_BUDGET_MUTEX_NAME)
    finally:
        kernel32.LocalFree(descriptor)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel32.ReleaseMutex.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32, handle


async def _acquire_windows_mutex(*, deadline: float) -> tuple[ctypes.WinDLL, ctypes.c_void_p]:
    kernel32, handle = _windows_mutex_api()
    try:
        while time.monotonic() < deadline:
            result = kernel32.WaitForSingleObject(handle, 0)
            if result in (0x00000000, 0x00000080):  # WAIT_OBJECT_0 / WAIT_ABANDONED
                return kernel32, handle
            if result != 0x00000102:  # WAIT_TIMEOUT
                raise ctypes.WinError(ctypes.get_last_error())
            await asyncio.sleep(min(0.05, max(0, deadline - time.monotonic())))
        raise TimeoutError("Timed out waiting for local Docker resource admission.")
    except BaseException:
        kernel32.CloseHandle(handle)
        raise


def _try_lock(path: Path) -> BinaryIO | None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    stream = os.fdopen(descriptor, "r+b", buffering=0)
    try:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\0")
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                stream.close()
                return None
        else:
            import fcntl

            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                stream.close()
                return None
        return stream
    except BaseException:
        if not stream.closed:
            stream.close()
        raise


def _unlock(stream: BinaryIO) -> None:
    try:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    finally:
        stream.close()


@asynccontextmanager
async def docker_container_creation_lock(*, deadline: float) -> AsyncGenerator[None]:
    """Serialize X.A.A. container inventory and create across local accounts."""
    if os.name == "nt":
        kernel32, handle = await _acquire_windows_mutex(deadline=deadline)
        try:
            yield
        finally:
            try:
                if not kernel32.ReleaseMutex(handle):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                kernel32.CloseHandle(handle)
        return

    path = docker_budget_lock_path()
    stream: BinaryIO | None = None
    try:
        while time.monotonic() < deadline:
            stream = _try_lock(path)
            if stream is not None:
                break
            await asyncio.sleep(min(0.05, max(0, deadline - time.monotonic())))
        if stream is None:
            raise TimeoutError("Timed out waiting for local Docker resource admission.")
        yield
    finally:
        if stream is not None:
            _unlock(stream)
