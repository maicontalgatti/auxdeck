"""Volume geral do Windows (Core Audio / IAudioEndpointVolume) via ctypes, sem dependências.

Somente leitura: nunca altera o volume. Uma thread consulta o dispositivo de saída padrão
5x por segundo (chamada local barata) e avisa quando volume ou mudo mudam.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import uuid
from ctypes import POINTER, byref, c_float, c_int, c_uint, c_void_p
from typing import Callable

log = logging.getLogger(__name__)

CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"
CLSCTX_ALL = 0x17
E_RENDER, E_MULTIMEDIA = 0, 1


class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_byte * 16)]

    @classmethod
    def of(cls, s: str) -> "GUID":
        g = cls()
        ctypes.memmove(g.data, uuid.UUID(s).bytes_le, 16)
        return g


def _method(obj: c_void_p, index: int, restype, *argtypes):
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    fn = proto(vtbl[index])
    return lambda *a: fn(obj, *a)


def _release(obj: c_void_p | None) -> None:
    if obj:
        _method(obj, 2, c_uint)()


class EndpointVolume:
    """Volume do dispositivo de saída padrão. Use numa única thread (COM)."""

    def __init__(self) -> None:
        self._vol: c_void_p | None = None

    def open(self) -> bool:
        self.close()
        ole = ctypes.OleDLL("ole32")
        enum = c_void_p()
        ole.CoCreateInstance(byref(GUID.of(CLSID_MMDeviceEnumerator)), None, CLSCTX_ALL,
                             byref(GUID.of(IID_IMMDeviceEnumerator)), byref(enum))
        dev = c_void_p()
        try:
            # IMMDeviceEnumerator::GetDefaultAudioEndpoint (índice 4)
            hr = _method(enum, 4, ctypes.HRESULT, c_int, c_int, POINTER(c_void_p))(E_RENDER, E_MULTIMEDIA, byref(dev))
            if hr:
                return False
            vol = c_void_p()
            # IMMDevice::Activate (índice 3)
            _method(dev, 3, ctypes.HRESULT, POINTER(GUID), c_uint, c_void_p, POINTER(c_void_p))(
                byref(GUID.of(IID_IAudioEndpointVolume)), CLSCTX_ALL, None, byref(vol))
            self._vol = vol
            return True
        except OSError:
            return False
        finally:
            _release(dev)
            _release(enum)

    def read(self) -> tuple[int, bool] | None:
        if not self._vol:
            return None
        lvl, mute = c_float(), c_int()
        try:
            _method(self._vol, 9, ctypes.HRESULT, POINTER(c_float))(byref(lvl))   # GetMasterVolumeLevelScalar
            _method(self._vol, 15, ctypes.HRESULT, POINTER(c_int))(byref(mute))   # GetMute
        except OSError:
            return None
        return int(round(lvl.value * 100)), bool(mute.value)

    def close(self) -> None:
        _release(self._vol)
        self._vol = None


class VolumeWatcher:
    """on_change(volume_pct, muted) quando o volume geral muda (e uma vez ao iniciar)."""

    POLL_S = 0.2
    REOPEN_S = 5.0  # o dispositivo padrão pode mudar (fone, HDMI...)

    def __init__(self, on_change: Callable[[int, bool], None]):
        self.on_change = on_change
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last: tuple[int, bool] | None = None

    @staticmethod
    def available() -> bool:
        return sys.platform == "win32"

    def start(self) -> None:
        if not self.available():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="volume", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        ole = ctypes.OleDLL("ole32")
        try:
            ole.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
        except OSError:
            pass
        ep = EndpointVolume()
        since_open = self.REOPEN_S
        try:
            while not self._stop.wait(self.POLL_S):
                since_open += self.POLL_S
                if since_open >= self.REOPEN_S:
                    since_open = 0
                    try:
                        ep.open()
                    except OSError as exc:
                        log.debug("volume indisponível: %s", exc)
                cur = ep.read()
                if cur is not None and cur != self.last:
                    self.last = cur
                    try:
                        self.on_change(*cur)
                    except Exception:
                        log.exception("callback de volume")
        finally:
            ep.close()
            ole.CoUninitialize()
