"""Bounded CurrentUser DPAPI secret decoding for the monitor principal."""
import ctypes
from ctypes import wintypes
from pathlib import Path


class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _buffer(data):
    raw = ctypes.create_string_buffer(data, len(data))
    return Blob(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_byte))), raw


def protect(data):
    if os_name() != "nt":
        raise ValueError("DPAPI_WINDOWS_ONLY")
    if type(data) is not bytes or not 0 < len(data) <= 16384:
        raise ValueError("DPAPI_INPUT_INVALID")
    source, source_raw = _buffer(data)
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    crypt.CryptProtectData.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.POINTER(Blob),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.CryptProtectData.restype = wintypes.BOOL
    if not crypt.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.WinDLL("kernel32").LocalFree(output.pbData)


def unprotect_file(path):
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= 16384:
        raise ValueError("DPAPI_BLOB_INVALID")
    if os_name() != "nt":
        raise ValueError("DPAPI_WINDOWS_ONLY")
    source, source_raw = _buffer(raw)
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), wintypes.LPVOID, ctypes.POINTER(Blob),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    if not crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.WinDLL("kernel32").LocalFree(output.pbData)


def os_name():
    import os
    return os.name
