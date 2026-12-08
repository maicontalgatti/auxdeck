"""Emulador do ESP32 no nível de protocolo (para testes e para o simulador).

Comporta-se como o firmware (firmware/src/main.cpp + artwork.cpp): handshake,
ping/pong, pedido de capa por artwork_id, recepção de imagem com ACK/retomada,
layouts validados. Implementa a interface "serial" usada por DeviceLink.

Também permite simular falhas: silêncio (ESP32 travado/fora de alcance),
desconexão (porta some), corrupção de bytes e perda de quadros.
"""

from __future__ import annotations

import json
import random
import threading
import time

from . import protocol as P


class PortClosed(OSError):
    pass


class EmulatedDevice:
    def __init__(self, app_id: str = "esp32-companion", proto: int = P.PROTO_VERSION):
        self.app_id = app_id
        self.proto = proto
        self._rx = bytearray()       # bytes que o PC vai ler
        self._lock = threading.Lock()
        self._dec = P.FrameDecoder()
        self.session = False
        self.closed = False
        self.silent = False          # não responde nada
        self.drop_rate = 0.0         # descarta quadros recebidos
        self.rx_limit = 0            # >0: imita a fila de 512 B do BluetoothSerial (descarta o excesso da rajada)
        self.rx_dropped = 0
        self._burst_t = 0.0
        self._burst_n = 0
        self.corrupt_rate = 0.0      # corrompe bytes enviados ao PC
        self.rng = random.Random(1234)
        self.received: list[dict] = []
        self.art_cache: dict[int, bytes] = {}
        self.layouts: dict[str, dict] = {}
        self.wanted_art = 0
        self.mode: str | None = None
        self.state: dict = {}
        self._rx_img = None          # [id, size, crc, w, h, buf]
        self.img_acks: list[tuple[int, int, int]] = []

    # -- interface SerialLike ----------------------------------------------------
    @property
    def in_waiting(self) -> int:
        return len(self._rx)

    def read(self, size: int = 1) -> bytes:
        if self.closed:
            raise PortClosed("porta fechada")
        with self._lock:
            data = bytes(self._rx[:size])
            del self._rx[:size]
        if not data:
            time.sleep(0.002)
        return data

    def write(self, data: bytes) -> int:
        if self.closed:
            raise PortClosed("porta fechada")
        if self.rx_limit:
            now = time.monotonic()
            if now - self._burst_t > 0.01:   # o loop do ESP32 esvaziou a fila
                self._burst_t, self._burst_n = now, 0
            room = max(0, self.rx_limit - self._burst_n)
            self._burst_n += len(data)
            if len(data) > room:
                self.rx_dropped += len(data) - room
                data = data[:room]
        for fr in self._dec.feed(data):
            if self.drop_rate and self.rng.random() < self.drop_rate:
                continue
            self._handle(fr)
        return len(data)

    def close(self) -> None:
        self.closed = True

    # -- envio ao PC ---------------------------------------------------------------
    def _send(self, frame: bytes) -> None:
        if self.silent:
            return
        if self.corrupt_rate:
            frame = bytes(b ^ 0x55 if (b and self.rng.random() < self.corrupt_rate) else b for b in frame)
        with self._lock:
            self._rx += frame

    def send_json(self, msg: dict) -> None:
        self._send(P.encode_json_dev(msg))

    # -- tratamento ---------------------------------------------------------------
    def _handle(self, fr: P.Frame) -> None:
        if fr.type == P.T_JSON:
            msg = fr.json()
            self.received.append(msg)
            self._json(msg)
        elif fr.type == P.T_IMG_BEGIN and self.session:
            self._img_begin(fr.payload)
        elif fr.type == P.T_IMG_CHUNK and self.session:
            self._img_chunk(fr.payload)

    def _json(self, m: dict) -> None:
        t = m.get("type")
        if t == "hello":
            self.send_json({"type": "hello_ack", "app": self.app_id, "proto": self.proto,
                            "nonce": m.get("nonce"), "fw": "emu", "board": "emulador",
                            "w": 320, "h": 240, "link": "emu"})
            self.session = m.get("proto") == self.proto
            return
        if not self.session:
            return
        if t == "ping":
            self.send_json({"type": "pong", "n": m.get("n"), "up": int(time.monotonic() * 1000)})
        elif t == "media":
            self.state["media"] = m
            art = m.get("artwork_id")
            art_id = P.art_id_from_str(art) if isinstance(art, str) and len(art) == 8 else 0
            self.wanted_art = art_id
            if art_id and art_id not in self.art_cache:
                self.send_json({"type": "art_req", "id": P.art_id_to_str(art_id)})
        elif t == "media_clear":
            self.state.pop("media", None)
            self.wanted_art = 0
        elif t in ("hw", "telemetry", "time", "audio"):
            self.state[t] = m
        elif t == "telemetry_clear":
            self.state.pop("telemetry", None)
        elif t == "mode":
            self.mode = m.get("mode")
        elif t == "layout":
            from desktop.layout_editor.model import LayoutError, validate_layout
            try:
                validate_layout(m.get("layout"))
                if m["layout"]["screen"] != m.get("screen"):
                    raise LayoutError("tela divergente")
                self.layouts[m["screen"]] = m["layout"]
                self.send_json({"type": "ack", "ref": "layout", "screen": m.get("screen"), "ok": True})
            except (LayoutError, KeyError, TypeError) as exc:
                self.send_json({"type": "ack", "ref": "layout", "screen": m.get("screen"),
                                "ok": False, "err": str(exc)})
        elif t == "status_req":
            self.send_json({"type": "status", "fw": "emu", "heap": 150000})

    def _ack(self, img_id: int, status: int, nxt: int) -> None:
        self.img_acks.append((img_id, status, nxt))
        self._send(P.encode_img_ack(img_id, status, nxt))

    def _img_begin(self, payload: bytes) -> None:
        img_id, size, crc, w, h, fmt = P.decode_img_begin(payload)
        if fmt != P.IMG_FMT_JPEG or not 0 < size <= P.IMG_MAX_SIZE or not (0 < w <= 320 and 0 < h <= 320):
            return self._ack(img_id, P.IMG_ERR_SIZE, 0)
        if img_id in self.art_cache:
            return self._ack(img_id, P.IMG_DONE, size)
        r = self._rx_img
        if r and r[0] == img_id and r[1] == size and r[2] == crc:
            return self._ack(img_id, P.IMG_OK, len(r[5]))
        self._rx_img = [img_id, size, crc, w, h, bytearray()]
        self._ack(img_id, P.IMG_OK, 0)

    def _img_chunk(self, payload: bytes) -> None:
        img_id, off, data = P.decode_img_chunk(payload)
        r = self._rx_img
        if not r or r[0] != img_id:
            return self._ack(img_id, P.IMG_ERR_NO_XFER, 0)
        buf = r[5]
        if off != len(buf):
            return self._ack(img_id, P.IMG_GAP, len(buf))
        if len(data) > r[1] - len(buf):
            self._rx_img = None
            return self._ack(img_id, P.IMG_ERR_SIZE, 0)
        buf += data
        if len(buf) < r[1]:
            return self._ack(img_id, P.IMG_OK, len(buf))
        self._rx_img = None
        if P.crc32(bytes(buf)) != r[2]:
            return self._ack(img_id, P.IMG_ERR_CRC, 0)
        self.art_cache[img_id] = bytes(buf)
        self._ack(img_id, P.IMG_DONE, len(buf))

    def last(self, mtype: str) -> dict | None:
        for m in reversed(self.received):
            if m.get("type") == mtype:
                return m
        return None

    def dump_state(self) -> str:
        return json.dumps(self.state, ensure_ascii=False, indent=1)
