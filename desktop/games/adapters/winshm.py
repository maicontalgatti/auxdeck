"""Leitura de memória compartilhada nomeada do Windows SEM criá-la.

`mmap.mmap(-1, n, tagname=...)` criaria o mapeamento se o jogo não estivesse aberto;
por isso usamos OpenFileMappingW, que só abre um mapeamento existente (somente leitura).
"""
from __future__ import annotations

import ctypes
import sys

FILE_MAP_READ = 0x0004


class SharedMemoryReader:
    def __init__(self, name: str, size: int) -> None:
        self.name, self.size = name, size
        self._handle = None
        self._view = None

    @staticmethod
    def available() -> bool:
        return sys.platform == "win32"

    def open(self) -> bool:
        if not self.available():
            return False
        if self._view:
            return True
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenFileMappingW.restype = ctypes.c_void_p
        k32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        k32.MapViewOfFile.restype = ctypes.c_void_p
        k32.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        h = k32.OpenFileMappingW(FILE_MAP_READ, False, self.name)
        if not h:
            return False
        v = k32.MapViewOfFile(h, FILE_MAP_READ, 0, 0, self.size)
        if not v:
            k32.CloseHandle(ctypes.c_void_p(h))
            return False
        self._k32, self._handle, self._view = k32, h, v
        return True

    def read(self) -> bytes | None:
        if not self._view:
            return None
        return ctypes.string_at(self._view, self.size)

    def close(self) -> None:
        if self._view:
            self._k32.UnmapViewOfFile(ctypes.c_void_p(self._view))
            self._k32.CloseHandle(ctypes.c_void_p(self._handle))
        self._view = self._handle = None


def wstr(arr) -> str:
    """Converte um array ctypes de uint16 (wchar_t do Windows) em str."""
    chars = []
    for c in arr:
        if c == 0:
            break
        chars.append(chr(c))
    return "".join(chars)


def bstr(arr) -> str:
    raw = bytes(arr)
    return raw.split(b"\x00", 1)[0].decode("utf-8", "replace")
