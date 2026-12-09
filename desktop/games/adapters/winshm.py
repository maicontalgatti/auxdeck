"""Leitura de memória compartilhada nomeada do Windows SEM criá-la.

`mmap.mmap(-1, n, tagname=...)` criaria o mapeamento se o jogo não estivesse aberto;
por isso usamos OpenFileMappingW, que só abre um mapeamento existente (somente leitura).

O mapeamento inteiro é aberto (tamanho 0) e o tamanho real vem de VirtualQuery: assim uma
estrutura nossa um pouco maior que a do jogo (versões diferentes) não faz MapViewOfFile falhar,
e uma leitura fora do tamanho real devolve None em vez de ler memória inválida.
"""
from __future__ import annotations

import ctypes
import sys

FILE_MAP_READ = 0x0004


class _MBI(ctypes.Structure):  # MEMORY_BASIC_INFORMATION (64 bits)
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", ctypes.c_uint32), ("PartitionId", ctypes.c_uint16),
                ("RegionSize", ctypes.c_size_t), ("State", ctypes.c_uint32), ("Protect", ctypes.c_uint32),
                ("Type", ctypes.c_uint32)]


class SharedMemoryReader:
    def __init__(self, name: str, size: int) -> None:
        self.name, self.size = name, size
        self.mapped_size = 0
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
        k32.VirtualQuery.restype = ctypes.c_size_t
        k32.VirtualQuery.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MBI), ctypes.c_size_t]
        h = k32.OpenFileMappingW(FILE_MAP_READ, False, self.name)
        if not h:
            return False
        v = k32.MapViewOfFile(h, FILE_MAP_READ, 0, 0, 0)  # 0 = o mapeamento inteiro
        if not v:
            k32.CloseHandle(ctypes.c_void_p(h))
            return False
        mbi = _MBI()
        size = mbi.RegionSize if k32.VirtualQuery(ctypes.c_void_p(v), ctypes.byref(mbi), ctypes.sizeof(mbi)) else 0
        self._k32, self._handle, self._view, self.mapped_size = k32, h, v, int(size)
        return True

    def read(self, offset: int = 0, size: int | None = None) -> bytes | None:
        """`size` bytes a partir de `offset` (padrão: a estrutura inteira); None se não couber no mapeamento."""
        if not self._view:
            return None
        n = self.size if size is None else size
        if offset < 0 or offset + n > self.mapped_size:
            return None
        return ctypes.string_at(self._view + offset, n)

    def close(self) -> None:
        if self._view:
            self._k32.UnmapViewOfFile(ctypes.c_void_p(self._view))
            self._k32.CloseHandle(ctypes.c_void_p(self._handle))
        self._view = self._handle = None
        self.mapped_size = 0


class BufferReader:
    """Mesma interface do SharedMemoryReader, servindo bytes gravados (diagnóstico / testes)."""

    def __init__(self, data: bytes, size: int) -> None:
        self.data, self.size = bytes(data), size
        self.mapped_size = len(self.data)

    def open(self) -> bool:
        return True

    def read(self, offset: int = 0, size: int | None = None) -> bytes | None:
        n = self.size if size is None else size
        if offset < 0 or offset + n > self.mapped_size:
            return None
        return self.data[offset:offset + n]

    def close(self) -> None:
        pass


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
