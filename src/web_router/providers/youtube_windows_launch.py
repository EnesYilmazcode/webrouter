"""Create a suspended Windows process inheriting only its standard-stream handles."""

from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes
from typing import Any, BinaryIO, ClassVar, cast

import win32con

from web_router.constants_youtube_captions import CAPTIONS_WINDOWS_EXTENDED_STARTUP, CAPTIONS_WINDOWS_HANDLE_LIST


class _Startup(ctypes.Structure):
    _fields_: ClassVar[list[tuple[str, Any]]] = [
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
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _ExtendedStartup(ctypes.Structure):
    _fields_: ClassVar[list[tuple[str, Any]]] = [("startup", _Startup), ("attributes", ctypes.c_void_p)]


class _Process(ctypes.Structure):
    _fields_: ClassVar[list[tuple[str, Any]]] = [
        ("process", wintypes.HANDLE),
        ("thread", wintypes.HANDLE),
        ("process_id", wintypes.DWORD),
        ("thread_id", wintypes.DWORD),
    ]


def _kernel() -> Any:
    kernel = cast(Any, ctypes).WinDLL("kernel32", use_last_error=True)
    kernel.InitializeProcThreadAttributeList.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    kernel.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    kernel.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    kernel.UpdateProcThreadAttribute.restype = wintypes.BOOL
    kernel.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel.CreateProcessW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    kernel.CreateProcessW.restype = wintypes.BOOL
    return kernel


def launch_suspended(command: list[str], streams: tuple[BinaryIO, BinaryIO, BinaryIO]) -> tuple[int, int]:
    """Restrict inheritance with STARTUPINFOEX while retaining the primary thread handle."""
    kernel = _kernel()
    size = ctypes.c_size_t()
    kernel.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
    buffer = ctypes.create_string_buffer(size.value)
    startup = _ExtendedStartup()
    startup.startup.cb = ctypes.sizeof(startup)
    startup.startup.dwFlags = win32con.STARTF_USESTDHANDLES
    startup.attributes = ctypes.addressof(buffer)
    handles = (wintypes.HANDLE * 3)(*(cast(Any, msvcrt).get_osfhandle(stream.fileno()) for stream in streams))
    startup.startup.hStdInput, startup.startup.hStdOutput, startup.startup.hStdError = handles
    if not kernel.InitializeProcThreadAttributeList(startup.attributes, 1, 0, ctypes.byref(size)):
        raise cast(Any, ctypes).WinError()
    try:
        for stream in streams:
            os.set_inheritable(stream.fileno(), True)
        if not kernel.UpdateProcThreadAttribute(
            startup.attributes, 0, CAPTIONS_WINDOWS_HANDLE_LIST, handles, ctypes.sizeof(handles), None, None
        ):
            raise cast(Any, ctypes).WinError()
        process = _Process()
        args = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
        flags = win32con.CREATE_SUSPENDED | win32con.CREATE_NO_WINDOW | CAPTIONS_WINDOWS_EXTENDED_STARTUP
        if not kernel.CreateProcessW(
            None, args, None, None, True, flags, None, None, ctypes.byref(startup), ctypes.byref(process)
        ):
            raise cast(Any, ctypes).WinError()
        return int(process.process), int(process.thread)
    finally:
        for stream in streams:
            os.set_inheritable(stream.fileno(), False)
        kernel.DeleteProcThreadAttributeList(startup.attributes)
