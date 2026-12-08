"""Protocolo serial do ESP32 Desktop Companion (versão 1).

Especificação completa em docs/protocolo.md. Resumo:

    quadro no fio = COBS( tipo:u8 | payload | crc16:u16le ) 0x00

* CRC-16/CCITT-FALSE (poli 0x1021, inicial 0xFFFF) sobre ``tipo + payload``.
* COBS garante que 0x00 só aparece como delimitador: ressincronização imediata
  após ruído, reset do ESP32 ou mensagens de boot da ROM.
* Payload máximo: ``MAX_PAYLOAD`` bytes. Quadros maiores ou com CRC errado são
  descartados (e contados).
* Mensagens de controle/metadados: tipo ``T_JSON`` com JSON UTF-8 (campo ``type``).
* Capas: binário (``T_IMG_BEGIN``/``T_IMG_CHUNK`` → ``T_IMG_ACK``) com CRC32,
  controle de fluxo e retomada. Sem Base64.

Este módulo não depende de Qt nem de pyserial: é usado pelo app, pelo
simulador e pelos testes.
"""

from __future__ import annotations

import json
import struct
import zlib
from dataclasses import dataclass
from typing import Iterator

PROTO_VERSION = 1
MAX_PAYLOAD = 4096          # bytes de payload por quadro (igual ao firmware)
IMG_CHUNK_SIZE = 1024       # bytes de imagem por T_IMG_CHUNK
IMG_MAX_SIZE = 20 * 1024    # limite do buffer de imagem no ESP32 (config.h)
IMG_WINDOW = 4              # blocos enviados sem aguardar ACK

# Tipos de quadro -----------------------------------------------------------
T_JSON = 0x10          # PC -> ESP32: JSON (hello, ping, media, hw, mode, layout...)
T_IMG_BEGIN = 0x20     # PC -> ESP32: u32 id, u32 size, u32 crc32, u16 w, u16 h, u8 fmt
T_IMG_CHUNK = 0x21     # PC -> ESP32: u32 id, u32 offset, bytes
T_JSON_DEV = 0x90      # ESP32 -> PC: JSON (hello_ack, pong, art_req, status, log, error)
T_IMG_ACK = 0xA0       # ESP32 -> PC: u32 id, u8 status, u32 next_offset

IMG_FMT_JPEG = 1

# Status de T_IMG_ACK
IMG_OK = 0             # continuar a partir de next_offset
IMG_DONE = 1           # imagem completa, CRC conferido
IMG_ERR_CRC = 2        # CRC32 final não confere (transferência descartada)
IMG_ERR_SIZE = 3       # tamanho/dimensões fora dos limites
IMG_ERR_NO_XFER = 4    # bloco sem IMG_BEGIN correspondente
IMG_ERR_DECODE = 5     # JPEG inválido
IMG_GAP = 6            # bloco fora de ordem: reenviar a partir de next_offset

_IMG_BEGIN = struct.Struct("<IIIHHB")
_IMG_CHUNK_HDR = struct.Struct("<II")
_IMG_ACK = struct.Struct("<IBI")


# --- CRC -------------------------------------------------------------------
def crc16_ccitt(data: bytes, crc: int = 0xFFFF) -> int:
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


# --- COBS ------------------------------------------------------------------
def cobs_encode(data: bytes) -> bytes:
    out = bytearray()
    idx = 0
    n = len(data)
    while True:
        block = bytearray()
        while idx < n and data[idx] != 0 and len(block) < 254:
            block.append(data[idx])
            idx += 1
        if idx < n and data[idx] == 0:
            out.append(len(block) + 1)
            out += block
            idx += 1
            if idx == n:          # zero final: precisa de um bloco vazio
                out.append(1)
                break
        elif len(block) == 254:
            out.append(255)
            out += block
            if idx == n:
                break
        else:                     # fim dos dados
            out.append(len(block) + 1)
            out += block
            break
    return bytes(out)


def cobs_decode(data: bytes) -> bytes:
    out = bytearray()
    idx = 0
    n = len(data)
    while idx < n:
        code = data[idx]
        if code == 0:
            raise ValueError("byte zero dentro de bloco COBS")
        idx += 1
        end = idx + code - 1
        if end > n:
            raise ValueError("bloco COBS truncado")
        out += data[idx:end]
        idx = end
        if code < 255 and idx < n:
            out.append(0)
    return bytes(out)


# --- Quadros ---------------------------------------------------------------
def encode_frame(ftype: int, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload de {len(payload)} B excede {MAX_PAYLOAD} B")
    body = bytes([ftype]) + payload
    body += struct.pack("<H", crc16_ccitt(body))
    return cobs_encode(body) + b"\x00"


def encode_json(msg: dict) -> bytes:
    raw = json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return encode_frame(T_JSON, raw)


def encode_json_dev(msg: dict) -> bytes:
    """Quadro no sentido ESP32 -> PC (usado pelo emulador e pelos testes)."""
    raw = json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return encode_frame(T_JSON_DEV, raw)


@dataclass(frozen=True)
class Frame:
    type: int
    payload: bytes

    def json(self) -> dict:
        obj = json.loads(self.payload.decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("JSON do quadro não é um objeto")
        return obj


class FrameDecoder:
    """Decodificador incremental de fluxo. Alimente com bytes, receba quadros."""

    def __init__(self, max_payload: int = MAX_PAYLOAD):
        self._buf = bytearray()
        self._max_encoded = max_payload + 3 + (max_payload + 3) // 254 + 2
        self._overflow = False
        self.crc_errors = 0
        self.format_errors = 0
        self.overflow_errors = 0

    def feed(self, data: bytes) -> Iterator[Frame]:
        for b in data:
            if b == 0:
                if self._overflow:
                    self._overflow = False
                elif self._buf:
                    frame = self._finish(bytes(self._buf))
                    if frame is not None:
                        yield frame
                self._buf.clear()
                continue
            if self._overflow:
                continue
            if len(self._buf) >= self._max_encoded:
                self._overflow = True
                self.overflow_errors += 1
                self._buf.clear()
                continue
            self._buf.append(b)

    def _finish(self, enc: bytes) -> Frame | None:
        try:
            body = cobs_decode(enc)
        except ValueError:
            self.format_errors += 1
            return None
        if len(body) < 3:
            self.format_errors += 1
            return None
        crc = struct.unpack_from("<H", body, len(body) - 2)[0]
        if crc16_ccitt(body[:-2]) != crc:
            self.crc_errors += 1
            return None
        return Frame(body[0], body[1:-2])


# --- Imagens ---------------------------------------------------------------
def encode_img_begin(img_id: int, data: bytes, w: int, h: int, fmt: int = IMG_FMT_JPEG) -> bytes:
    return encode_frame(T_IMG_BEGIN, _IMG_BEGIN.pack(img_id, len(data), crc32(data), w, h, fmt))


def encode_img_chunk(img_id: int, offset: int, chunk: bytes) -> bytes:
    return encode_frame(T_IMG_CHUNK, _IMG_CHUNK_HDR.pack(img_id, offset) + chunk)


def decode_img_begin(payload: bytes) -> tuple[int, int, int, int, int, int]:
    return _IMG_BEGIN.unpack(payload)


def decode_img_chunk(payload: bytes) -> tuple[int, int, bytes]:
    img_id, off = _IMG_CHUNK_HDR.unpack_from(payload)
    return img_id, off, payload[_IMG_CHUNK_HDR.size:]


def encode_img_ack(img_id: int, status: int, next_offset: int) -> bytes:
    return encode_frame(T_IMG_ACK, _IMG_ACK.pack(img_id, status, next_offset))


def decode_img_ack(payload: bytes) -> tuple[int, int, int]:
    return _IMG_ACK.unpack(payload)


def art_id_to_str(img_id: int) -> str:
    return f"{img_id:08x}"


def art_id_from_str(s: str) -> int:
    return int(s, 16) & 0xFFFFFFFF
