"""Enlace com o ESP32 sobre uma porta serial (Bluetooth SPP ou USB).

Um thread de trabalho cuida de tudo: escolher a porta, abrir, fazer o
handshake, manter o heartbeat, enviar o estado mais recente e transferir capas.
Quando a conexão cai, fecha a porta e tenta de novo com espera crescente.

O enlace guarda o **estado mais recente** (mídia, hardware, modo) e não uma fila:
após reconectar, o ESP32 recebe imediatamente a situação atual.
"""

from __future__ import annotations

import logging
import queue
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from . import protocol as P

log = logging.getLogger(__name__)

HANDSHAKE_TIMEOUT = 4.0     # USB: o ESP32 pode reiniciar ao abrir a porta
PING_INTERVAL = 1.0
LINK_TIMEOUT = 4.5          # sem nenhum quadro do ESP32 -> considera perdido
MEDIA_RESYNC = 5.0          # reenvia posição para corrigir deriva
HW_MIN_INTERVAL = 1.0
TIME_RESYNC = 600.0
ART_ACK_TIMEOUT = 2.5
ART_MAX_RETRIES = 4
# Bluetooth: o BluetoothSerial do ESP32 (core 2.0.17) tem fila de recepção de só 512 bytes e DESCARTA o
# excesso. Capas vão em blocos pequenos, um por vez (cada bloco espera o ACK), e escritas grandes (layouts de até
# 4 KB) saem fatiadas com um respiro para o loop do ESP32 esvaziar a fila.
BT_IMG_CHUNK = 256
BT_IMG_WINDOW = 1
BT_SLICE = 256
BT_SLICE_GAP = 0.015
DEVICE_APP_ID = "esp32-companion"


class SerialLike(Protocol):
    def read(self, size: int = 1) -> bytes: ...
    def write(self, data: bytes) -> int | None: ...
    def close(self) -> None: ...
    @property
    def in_waiting(self) -> int: ...


def open_serial(port: str) -> SerialLike:
    import serial

    s = serial.Serial()
    s.port = port
    s.baudrate = 115200
    s.timeout = 0.05
    s.write_timeout = 3
    # Evita reset do ESP32 via DTR/RTS ao abrir a porta USB.
    s.dtr = False
    s.rts = False
    s.open()
    return s


@dataclass
class LinkStatus:
    state: str = "parado"           # parado | procurando | conectando | conectado | aguardando
    port: str | None = None
    transport: str | None = None    # "bluetooth" | "usb"
    device: dict = field(default_factory=dict)
    rtt_ms: float | None = None
    last_error: str | None = None
    art_transfers: int = 0
    art_bytes: int = 0
    crc_errors: int = 0


@dataclass
class _ArtXfer:
    art: object               # PreparedArtwork
    acked: int = 0
    sent: int = 0
    started: bool = False
    last_tx: float = 0.0
    retries: int = 0
    t0: float = field(default_factory=time.monotonic)
    chunk: int = P.IMG_CHUNK_SIZE
    window: int = P.IMG_WINDOW


class _PacedSerial:
    """Envolve a porta Bluetooth: fatia escritas grandes para não estourar a fila de 512 B do ESP32."""

    def __init__(self, ser, slice_size: int = BT_SLICE, gap: float = BT_SLICE_GAP, sleep=time.sleep):
        self._ser, self._slice, self._gap, self._sleep = ser, slice_size, gap, sleep

    def write(self, data: bytes) -> int:
        n = 0
        for i in range(0, len(data), self._slice):
            if i:
                self._sleep(self._gap)
            n += self._ser.write(data[i:i + self._slice]) or 0
        return n

    def read(self, size: int = 1) -> bytes:
        return self._ser.read(size)

    def close(self) -> None:
        self._ser.close()

    @property
    def in_waiting(self) -> int:
        return getattr(self._ser, "in_waiting", 0)


class DeviceLink:
    def __init__(self, candidates: Callable[[], list[tuple[str, str]]],
                 opener: Callable[[str], SerialLike] = open_serial,
                 on_status: Callable[[LinkStatus], None] | None = None,
                 on_event: Callable[[dict], None] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        """``candidates`` devolve [(porta, transporte), ...] na ordem de tentativa."""
        self._candidates = candidates
        self._opener = opener
        self._on_status = on_status
        self._on_event = on_event
        self._clock = clock
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._commands: queue.Queue[dict] = queue.Queue(maxsize=64)
        self._media: dict | None = None
        self._media_dirty = False
        self._hw: dict | None = None
        self._hw_dirty = False
        self._mode: str | None = None
        # estados "último valor vence" (telemetria, volume...): chave -> (msg, msg_ao_reconectar)
        self._states: dict[str, tuple[dict, dict | None]] = {}
        self._states_dirty: set[str] = set()
        self._artworks: dict[int, object] = {}     # id -> PreparedArtwork (LRU pequeno)
        self._art_requests: list[int] = []
        self.status = LinkStatus()
        self._ser: SerialLike | None = None

    # -- API pública (thread-safe) --------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="device-link", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._set_status(state="parado", port=None, transport=None)

    def restart(self) -> None:
        """Força reconexão (ex.: usuário trocou a porta/transporte)."""
        self._wake.set()
        with self._lock:
            ser = self._ser
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    def set_media(self, msg: "dict | Callable[[], dict] | None") -> None:
        """``msg`` pode ser uma função: é chamada a cada envio (posição sempre atual)."""
        with self._lock:
            self._media = msg
            self._media_dirty = True

    def add_artwork(self, art) -> None:
        with self._lock:
            self._artworks.pop(art.art_id, None)
            self._artworks[art.art_id] = art
            while len(self._artworks) > 8:
                self._artworks.pop(next(iter(self._artworks)))

    def set_hw(self, msg: dict) -> None:
        with self._lock:
            self._hw = msg
            self._hw_dirty = True

    def set_state(self, key: str, msg: dict, on_reconnect: dict | None = None) -> None:
        """Só a mensagem mais recente de cada `key` é enviada (sem fila). Ao reconectar, envia
        `on_reconnect` (padrão: a própria mensagem); passe {} para não reenviar."""
        with self._lock:
            self._states[key] = (msg, msg if on_reconnect is None else on_reconnect)
            self._states_dirty.add(key)

    def set_mode(self, mode: str) -> None:
        with self._lock:
            self._mode = mode
        self.send({"type": "mode", "mode": mode})

    def send(self, msg: dict) -> bool:
        try:
            self._commands.put_nowait(msg)
            return True
        except queue.Full:
            log.warning("fila de comandos cheia; descartando %s", msg.get("type"))
            return False

    @property
    def connected(self) -> bool:
        return self.status.state == "conectado"

    # -- interno --------------------------------------------------------------
    def _set_status(self, **kw) -> None:
        for k, v in kw.items():
            setattr(self.status, k, v)
        if self._on_status:
            try:
                self._on_status(self.status)
            except Exception:
                log.exception("on_status falhou")

    def _run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            self._set_status(state="procurando")
            cands = []
            try:
                cands = self._candidates()
            except Exception as exc:
                log.warning("falha ao listar portas: %s", exc)
            connected_once = False
            for port, transport in cands:
                if self._stop.is_set():
                    break
                ok = self._try_port(port, transport)
                connected_once |= ok
                if ok:
                    break
            if self._stop.is_set():
                break
            if connected_once:
                backoff = 1.0
            else:
                backoff = min(backoff * 2, 20.0)
            self._set_status(state="aguardando", port=None)
            self._wake.wait(backoff + random.uniform(0, 0.5))
            self._wake.clear()

    def _try_port(self, port: str, transport: str) -> bool:
        self._set_status(state="conectando", port=port, transport=transport)
        log.info("abrindo %s (%s)", port, transport)
        try:
            ser = self._opener(port)
            if transport == "bluetooth":
                ser = _PacedSerial(ser)
        except Exception as exc:
            self._set_status(last_error=f"{port}: {exc}")
            log.info("não abriu %s: %s", port, exc)
            return False
        with self._lock:
            self._ser = ser
        dec = P.FrameDecoder()
        try:
            info = self._handshake(ser, dec)
            if info is None:
                self._set_status(last_error=f"{port}: sem resposta de handshake")
                return False
            log.info("conectado em %s: %s", port, info)
            self._set_status(state="conectado", device=info, last_error=None)
            self._session(ser, dec)
            return True
        except Exception as exc:
            log.info("conexão em %s encerrada: %s", port, exc)
            self._set_status(last_error=f"{port}: {exc}")
            return self.status.state == "conectado"
        finally:
            with self._lock:
                self._ser = None
            try:
                ser.close()
            except Exception:
                pass
            self._set_status(crc_errors=self.status.crc_errors + dec.crc_errors)

    def _handshake(self, ser: SerialLike, dec: P.FrameDecoder) -> dict | None:
        nonce = random.randint(1, 2**31 - 1)
        hello = P.encode_json({"type": "hello", "proto": P.PROTO_VERSION, "nonce": nonce,
                               "app": "desktop-companion"})
        deadline = self._clock() + HANDSHAKE_TIMEOUT
        next_tx = 0.0
        while self._clock() < deadline and not self._stop.is_set():
            now = self._clock()
            if now >= next_tx:
                ser.write(b"\x00" + hello)   # 0x00 inicial descarta lixo pendente no ESP32
                next_tx = now + 0.7
            data = ser.read(max(1, getattr(ser, "in_waiting", 0) or 1))
            for fr in dec.feed(data):
                if fr.type != P.T_JSON_DEV:
                    continue
                try:
                    msg = fr.json()
                except ValueError:
                    continue
                if msg.get("type") == "hello_ack" and msg.get("nonce") == nonce:
                    if msg.get("app") != DEVICE_APP_ID:
                        log.info("dispositivo respondeu, mas não é o companion: %s", msg.get("app"))
                        return None
                    if msg.get("proto") != P.PROTO_VERSION:
                        raise RuntimeError(f"protocolo incompatível: ESP32 v{msg.get('proto')}, "
                                           f"app v{P.PROTO_VERSION}")
                    return msg
        return None

    def _session(self, ser: SerialLike, dec: P.FrameDecoder) -> None:
        now = self._clock()
        last_rx = now
        last_ping = 0.0
        ping_sent: dict[int, float] = {}
        last_media_tx = 0.0
        last_hw_tx = 0.0
        last_time_tx = 0.0
        xfer: _ArtXfer | None = None
        with self._lock:
            self._media_dirty = self._media is not None
            self._hw_dirty = self._hw is not None
            mode = self._mode
            resend = [r for _m, r in self._states.values() if r]
            self._states_dirty.clear()
            self._art_requests.clear()
        if mode:
            ser.write(P.encode_json({"type": "mode", "mode": mode}))
        for r in resend:
            ser.write(P.encode_json(r))

        while not self._stop.is_set():
            if self._wake.is_set():
                raise RuntimeError("reconexão solicitada")
            now = self._clock()
            # --- recepção ---------------------------------------------------
            data = ser.read(max(1, getattr(ser, "in_waiting", 0) or 1))
            for fr in dec.feed(data):
                last_rx = now
                if fr.type == P.T_IMG_ACK and xfer is not None:
                    xfer = self._on_img_ack(ser, xfer, fr.payload)
                elif fr.type == P.T_JSON_DEV:
                    try:
                        msg = fr.json()
                    except ValueError:
                        continue
                    self._on_device_msg(msg, ping_sent)
            if now - last_rx > LINK_TIMEOUT:
                raise TimeoutError("ESP32 parou de responder")

            # --- heartbeat --------------------------------------------------
            if now - last_ping >= PING_INTERVAL:
                n = int(now * 1000) & 0x7FFFFFFF
                ping_sent[n] = now
                if len(ping_sent) > 8:
                    ping_sent.pop(next(iter(ping_sent)))
                ser.write(P.encode_json({"type": "ping", "n": n}))
                last_ping = now

            # --- relógio ----------------------------------------------------
            if now - last_time_tx >= TIME_RESYNC or last_time_tx == 0.0:
                ser.write(P.encode_json(time_message()))
                last_time_tx = now

            # --- comandos avulsos -------------------------------------------
            while True:
                try:
                    cmd = self._commands.get_nowait()
                except queue.Empty:
                    break
                ser.write(P.encode_json(cmd))

            # --- estado: mídia e hardware ------------------------------------
            with self._lock:
                media, media_dirty = self._media, self._media_dirty
                hw, hw_dirty = self._hw, self._hw_dirty
                self._media_dirty = False
                if hw_dirty and now - last_hw_tx >= HW_MIN_INTERVAL:
                    self._hw_dirty = False
                else:
                    hw_dirty = False
            if media_dirty or (media is not None and now - last_media_tx >= MEDIA_RESYNC):
                payload = media() if callable(media) else media
                ser.write(P.encode_json(payload if payload is not None else {"type": "media_clear"}))
                last_media_tx = now
            if hw_dirty and hw is not None:
                ser.write(P.encode_json(hw))
                last_hw_tx = now
            with self._lock:
                pending = [self._states[k][0] for k in self._states_dirty]
                self._states_dirty.clear()
            for msg in pending:
                ser.write(P.encode_json(msg))

            # --- capas --------------------------------------------------------
            if xfer is None:
                xfer = self._next_xfer()
            if xfer is not None:
                xfer = self._pump_xfer(ser, xfer, now)

    # -- mensagens do ESP32 ---------------------------------------------------
    def _on_device_msg(self, msg: dict, ping_sent: dict[int, float]) -> None:
        t = msg.get("type")
        if t == "pong":
            sent = ping_sent.pop(msg.get("n"), None)
            if sent is not None:
                self._set_status(rtt_ms=round((self._clock() - sent) * 1000, 1))
            return
        if t == "art_req":
            try:
                art_id = P.art_id_from_str(str(msg.get("id", "")))
            except ValueError:
                return
            with self._lock:
                if art_id not in self._art_requests:
                    self._art_requests.append(art_id)
            return
        if t == "log":
            log.info("ESP32: %s", msg.get("msg"))
        elif t == "error":
            log.warning("ESP32 erro %s: %s", msg.get("code"), msg.get("msg"))
        if self._on_event:
            try:
                self._on_event(msg)
            except Exception:
                log.exception("on_event falhou")

    # -- transferência de capa ------------------------------------------------
    def _next_xfer(self) -> _ArtXfer | None:
        with self._lock:
            while self._art_requests:
                art_id = self._art_requests.pop(0)
                art = self._artworks.get(art_id)
                if art is not None:
                    if self.status.transport == "bluetooth":
                        return _ArtXfer(art, chunk=BT_IMG_CHUNK, window=BT_IMG_WINDOW)
                    return _ArtXfer(art)
                log.info("ESP32 pediu capa %08x que não está mais disponível", art_id)
        return None

    def _pump_xfer(self, ser: SerialLike, x: _ArtXfer, now: float) -> _ArtXfer | None:
        art = x.art
        if not x.started or now - x.last_tx > ART_ACK_TIMEOUT:
            if x.started:
                x.retries += 1
                if x.retries > ART_MAX_RETRIES:
                    log.warning("capa %08x: desistindo após %d tentativas", art.art_id, x.retries)
                    return None
            # BEGIN também serve de "retomar": o ESP32 responde com o offset já recebido.
            ser.write(P.encode_img_begin(art.art_id, art.jpeg, art.width, art.height))
            x.started = True
            x.last_tx = now
            x.sent = x.acked = -1          # aguarda o ACK do BEGIN
            return x
        if x.acked < 0:
            return x
        size = len(art.jpeg)
        while x.sent < size and x.sent < x.acked + x.window * x.chunk:
            chunk = art.jpeg[x.sent:x.sent + x.chunk]
            ser.write(P.encode_img_chunk(art.art_id, x.sent, chunk))
            x.sent += len(chunk)
            x.last_tx = now
        return x

    def _on_img_ack(self, ser: SerialLike, x: _ArtXfer, payload: bytes) -> _ArtXfer | None:
        try:
            art_id, status, nxt = P.decode_img_ack(payload)
        except Exception:
            return x
        if art_id != x.art.art_id:
            return x
        x.last_tx = self._clock()
        if status == P.IMG_DONE:
            dt = self._clock() - x.t0
            log.info("capa %08x enviada: %d B em %.2f s", art_id, len(x.art.jpeg), dt)
            self._set_status(art_transfers=self.status.art_transfers + 1,
                             art_bytes=self.status.art_bytes + len(x.art.jpeg))
            return None
        if status == P.IMG_OK:
            if x.acked < 0:                  # resposta ao BEGIN: retoma do offset informado
                x.acked = x.sent = nxt
            else:
                x.acked = max(x.acked, nxt)
            return x
        if status == P.IMG_GAP:
            x.acked = x.sent = nxt
            return x
        log.warning("capa %08x recusada pelo ESP32 (status %d)", art_id, status)
        if status == P.IMG_ERR_CRC and x.retries < ART_MAX_RETRIES:
            x.retries += 1
            x.started = False                # recomeça do zero
            return x
        return None


def time_message() -> dict:
    lt = time.localtime()
    return {"type": "time", "epoch": int(time.time()), "tz_min": int(lt.tm_gmtoff // 60)}
