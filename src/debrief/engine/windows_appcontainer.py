"""Native Windows AppContainer launcher for the frozen exercise worker."""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping, Sequence


_PROFILE_NAME = "debrief.exercise.sandbox.v1"
_ERROR_ALREADY_EXISTS = 183
_ERROR_INSUFFICIENT_BUFFER = 122
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 258
_INFINITE = 0xFFFFFFFF
_STILL_ACTIVE = 259
_EXTENDED_STARTUPINFO_PRESENT = 0x00080000
_CREATE_UNICODE_ENVIRONMENT = 0x00000400
_CREATE_NO_WINDOW = 0x08000000
_PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009


class WindowsAppContainerUnavailable(RuntimeError):
    """Raised when Windows cannot create the required AppContainer."""


class _SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = (
        ("AppContainerSid", wintypes.LPVOID),
        ("Capabilities", wintypes.LPVOID),
        ("CapabilityCount", wintypes.DWORD),
        ("Reserved", wintypes.DWORD),
    )


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = (
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_ubyte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    )


class _STARTUPINFOEXW(ctypes.Structure):
    _fields_ = (
        ("StartupInfo", _STARTUPINFOW),
        ("lpAttributeList", wintypes.LPVOID),
    )


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = (
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    )


@dataclass(frozen=True)
class _WindowsApi:
    userenv: object
    kernel32: object
    advapi32: object
    ole32: object


def _windows_api() -> _WindowsApi:
    if os.name != "nt":
        raise WindowsAppContainerUnavailable("Windows AppContainer 仅能在 Windows 上创建")
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32", use_last_error=True)

    userenv.CreateAppContainerProfile.argtypes = (
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID),
    )
    userenv.CreateAppContainerProfile.restype = ctypes.c_long
    userenv.DeriveAppContainerSidFromAppContainerName.argtypes = (
        wintypes.LPCWSTR, ctypes.POINTER(wintypes.LPVOID),
    )
    userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
    userenv.GetAppContainerFolderPath.argtypes = (
        wintypes.LPCWSTR, ctypes.POINTER(wintypes.LPWSTR),
    )
    userenv.GetAppContainerFolderPath.restype = ctypes.c_long

    advapi32.ConvertSidToStringSidW.argtypes = (
        wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR),
    )
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.FreeSid.argtypes = (wintypes.LPVOID,)
    advapi32.FreeSid.restype = wintypes.LPVOID

    kernel32.InitializeProcThreadAttributeList.argtypes = (
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_size_t),
    )
    kernel32.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    kernel32.UpdateProcThreadAttribute.argtypes = (
        wintypes.LPVOID, wintypes.DWORD, ctypes.c_size_t, wintypes.LPVOID,
        ctypes.c_size_t, wintypes.LPVOID, wintypes.LPVOID,
    )
    kernel32.UpdateProcThreadAttribute.restype = wintypes.BOOL
    kernel32.DeleteProcThreadAttributeList.argtypes = (wintypes.LPVOID,)
    kernel32.CreateProcessW.argtypes = (
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.LPVOID, wintypes.LPVOID,
        wintypes.BOOL, wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR,
        ctypes.POINTER(_STARTUPINFOW), ctypes.POINTER(_PROCESS_INFORMATION),
    )
    kernel32.CreateProcessW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = (wintypes.LPVOID,)
    kernel32.LocalFree.restype = wintypes.LPVOID
    ole32.CoTaskMemFree.argtypes = (wintypes.LPVOID,)
    return _WindowsApi(userenv, kernel32, advapi32, ole32)


def _failed_hresult(value: int) -> bool:
    return int(value) < 0


def _format_windows_error(prefix: str, code: int | None = None) -> WindowsAppContainerUnavailable:
    error_code = int(code if code is not None else ctypes.get_last_error())
    return WindowsAppContainerUnavailable(f"{prefix} (Windows error {error_code})")


def _profile_identity(api: _WindowsApi) -> tuple[wintypes.LPVOID, str, Path]:
    sid = wintypes.LPVOID()
    result = api.userenv.CreateAppContainerProfile(
        _PROFILE_NAME,
        "debrief exercise sandbox",
        "Isolated execution for beginner Python exercises",
        None,
        0,
        ctypes.byref(sid),
    )
    already_exists = ctypes.c_long(0x80070000 | _ERROR_ALREADY_EXISTS).value
    if result == already_exists:
        result = api.userenv.DeriveAppContainerSidFromAppContainerName(
            _PROFILE_NAME,
            ctypes.byref(sid),
        )
    if _failed_hresult(result) or not sid:
        raise _format_windows_error("无法创建 Windows AppContainer", result & 0xFFFFFFFF)

    sid_text_ptr = wintypes.LPWSTR()
    folder_ptr = wintypes.LPWSTR()
    try:
        if not api.advapi32.ConvertSidToStringSidW(sid, ctypes.byref(sid_text_ptr)):
            raise _format_windows_error("无法读取 Windows AppContainer SID")
        sid_text = sid_text_ptr.value
        result = api.userenv.GetAppContainerFolderPath(sid_text, ctypes.byref(folder_ptr))
        if _failed_hresult(result) or not folder_ptr:
            raise _format_windows_error("无法定位 Windows AppContainer 私有目录", result & 0xFFFFFFFF)
        return sid, sid_text, Path(folder_ptr.value)
    except BaseException:
        api.advapi32.FreeSid(sid)
        raise
    finally:
        if sid_text_ptr:
            api.kernel32.LocalFree(ctypes.cast(sid_text_ptr, wintypes.LPVOID))
        if folder_ptr:
            api.ole32.CoTaskMemFree(ctypes.cast(folder_ptr, wintypes.LPVOID))


def _worker_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def _cache_executable(
    source: Path,
    profile_folder: Path,
    *,
    name: str,
) -> Path:
    source = source.resolve()
    if not source.is_file():
        raise WindowsAppContainerUnavailable(f"Windows 练习运行时不存在: {name}")
    runtime_dir = profile_folder / "LocalState" / "debrief-runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    destination = runtime_dir / f"{name}-{_worker_digest(source)}.exe"
    if not destination.is_file() or destination.stat().st_size != source.stat().st_size:
        temporary = destination.with_suffix(f".{os.getpid()}.tmp")
        try:
            shutil.copy2(source, temporary)
            os.replace(temporary, destination)
        finally:
            try:
                temporary.unlink()
            except OSError:
                pass
    for stale in runtime_dir.glob(f"{name}-*.exe"):
        if stale != destination:
            try:
                stale.unlink()
            except OSError:
                pass
    return destination


def _environment_block(environment: Mapping[str, str]) -> ctypes.Array:
    entries = []
    for key, value in sorted(environment.items(), key=lambda item: item[0].upper()):
        if "\0" in key or "=" in key or "\0" in value:
            continue
        entries.append(f"{key}={value}")
    return ctypes.create_unicode_buffer("\0".join(entries) + "\0\0")


class WindowsAppContainerProcess:
    """Small Popen-compatible wrapper around an AppContainer process handle."""

    def __init__(self, api: _WindowsApi, handle: wintypes.HANDLE, command: Sequence[str]) -> None:
        self._api = api
        self._handle = handle
        self.args = list(command)
        self.returncode: int | None = None

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        status = self._api.kernel32.WaitForSingleObject(self._handle, 0)
        if status == _WAIT_TIMEOUT:
            return None
        if status != _WAIT_OBJECT_0:
            raise _format_windows_error("等待 Windows AppContainer 失败")
        code = wintypes.DWORD()
        if not self._api.kernel32.GetExitCodeProcess(self._handle, ctypes.byref(code)):
            raise _format_windows_error("读取 Windows AppContainer 退出码失败")
        if code.value == _STILL_ACTIVE:
            return None
        self.returncode = int(code.value)
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        milliseconds = _INFINITE if timeout is None else max(0, int(timeout * 1000))
        status = self._api.kernel32.WaitForSingleObject(self._handle, milliseconds)
        if status == _WAIT_TIMEOUT:
            raise subprocess.TimeoutExpired(self.args, timeout)
        result = self.poll()
        if result is None:
            raise _format_windows_error("Windows AppContainer 未返回退出码")
        return result

    def terminate(self) -> None:
        if self.poll() is None and not self._api.kernel32.TerminateProcess(self._handle, 130):
            raise _format_windows_error("终止 Windows AppContainer 失败")

    def kill(self) -> None:
        self.terminate()

    def close(self) -> None:
        if self._handle:
            self._api.kernel32.CloseHandle(self._handle)
            self._handle = None


@dataclass(frozen=True)
class WindowsAppContainerRun:
    worker_path: Path
    work_dir: Path
    runtime_paths: tuple[Path, ...] = ()

    def start(
        self,
        command: Sequence[str],
        environment: Mapping[str, str],
    ) -> WindowsAppContainerProcess:
        api = _windows_api()
        sid, _sid_text, _profile_folder = _profile_identity(api)
        attribute_size = ctypes.c_size_t()
        attribute_buffer = None
        attribute_list_initialized = False
        process_info = _PROCESS_INFORMATION()
        try:
            api.kernel32.InitializeProcThreadAttributeList(
                None,
                1,
                0,
                ctypes.byref(attribute_size),
            )
            if ctypes.get_last_error() != _ERROR_INSUFFICIENT_BUFFER:
                raise _format_windows_error("初始化 Windows AppContainer 属性失败")
            attribute_buffer = ctypes.create_string_buffer(attribute_size.value)
            attribute_list = ctypes.cast(attribute_buffer, wintypes.LPVOID)
            if not api.kernel32.InitializeProcThreadAttributeList(
                attribute_list,
                1,
                0,
                ctypes.byref(attribute_size),
            ):
                raise _format_windows_error("创建 Windows AppContainer 属性失败")
            attribute_list_initialized = True

            capabilities = _SECURITY_CAPABILITIES(sid, None, 0, 0)
            if not api.kernel32.UpdateProcThreadAttribute(
                attribute_list,
                0,
                _PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                ctypes.byref(capabilities),
                ctypes.sizeof(capabilities),
                None,
                None,
            ):
                raise _format_windows_error("配置 Windows AppContainer 安全能力失败")

            startup = _STARTUPINFOEXW()
            startup.StartupInfo.cb = ctypes.sizeof(startup)
            startup.lpAttributeList = attribute_list
            command_line = ctypes.create_unicode_buffer(
                subprocess.list2cmdline([str(part) for part in command])
            )
            environment_block = _environment_block(environment)
            created = api.kernel32.CreateProcessW(
                str(self.worker_path),
                command_line,
                None,
                None,
                False,
                _EXTENDED_STARTUPINFO_PRESENT
                | _CREATE_UNICODE_ENVIRONMENT
                | _CREATE_NO_WINDOW,
                ctypes.cast(environment_block, wintypes.LPVOID),
                str(self.work_dir),
                ctypes.cast(ctypes.byref(startup), ctypes.POINTER(_STARTUPINFOW)),
                ctypes.byref(process_info),
            )
            if not created:
                raise _format_windows_error("启动 Windows AppContainer 失败")
            api.kernel32.CloseHandle(process_info.hThread)
            return WindowsAppContainerProcess(api, process_info.hProcess, command)
        finally:
            if attribute_list_initialized and attribute_buffer is not None:
                api.kernel32.DeleteProcThreadAttributeList(
                    ctypes.cast(attribute_buffer, wintypes.LPVOID)
                )
            api.advapi32.FreeSid(sid)


@contextmanager
def appcontainer_run(
    worker_source: Path,
    additional_executables: Sequence[Path] = (),
) -> Iterator[WindowsAppContainerRun]:
    """Create one private run directory and expose a cached self-contained worker."""
    api = _windows_api()
    sid, _sid_text, profile_folder = _profile_identity(api)
    api.advapi32.FreeSid(sid)
    worker_path = _cache_executable(
        worker_source,
        profile_folder,
        name="debrief-exercise-worker",
    )
    runtime_paths = tuple(
        _cache_executable(
            source,
            profile_folder,
            name=f"debrief-runtime-{index}",
        )
        for index, source in enumerate(additional_executables, start=1)
    )
    temp_root = profile_folder / "Temp"
    temp_root.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="debrief-exercise-", dir=temp_root))
    try:
        yield WindowsAppContainerRun(worker_path, work_dir, runtime_paths)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
