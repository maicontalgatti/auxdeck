"""EA SPORTS F1 25 (e F1 25: 2026 Season Pack) — telemetria UDP oficial.

Estruturas: little-endian, empacotadas (Pack=1). Cabeçalho de 29 bytes.
Duas variantes do formato coexistem no F1 25 (escolhidas nas configurações do jogo):
  * "F1 25" (packetFormat 2025): 22 carros
  * "2026 Season Pack": 24 carros, CarTelemetryData de 59 bytes
A variante é detectada pelo TAMANHO do pacote; só são lidos os campos do prefixo comum das
estruturas. Fontes: biblioteca F1Game.UDP (MIT) para o layout 2026 — ver docs/jogos.md.

STATUS: implementado; testado com pacotes sintéticos. PENDENTE de validação com o jogo
(a especificação oficial no fórum da EA não pôde ser lida automaticamente).
"""
from __future__ import annotations

import socket
import struct
import time

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo

HEADER = struct.Struct("<HBBBBBQfIIBB")  # 29 bytes
assert HEADER.size == 29
PKT_SESSION, PKT_LAP, PKT_TELEMETRY, PKT_STATUS, PKT_DAMAGE = 1, 2, 6, 7, 10
CAR_COUNTS = (22, 24)
TYRE_ORDER = ("rl", "rr", "fl", "fr")  # ordem das arrays de pneus no F1
PSI_TO_KPA = 6.894757
ERS_MAX_J = 4_000_000.0
# vehicleFiaFlags: -1 inválido, 0 nenhuma, 1 verde, 2 azul, 3 amarela
FIA_FLAG_MAP = {0: 0, 1: 1, 2: 3, 3: 2}


def _stride(length: int, trailer: int, min_stride: int) -> tuple[int, int] | None:
    body = length - HEADER.size - trailer
    for n in CAR_COUNTS:
        if body > 0 and body % n == 0 and body // n >= min_stride:
            return n, body // n
    return None


class F1State:
    """Acumula os vários tipos de pacote num único quadro normalizado."""

    def __init__(self) -> None:
        self.values: dict[str, float] = {}
        self.updated = 0.0
        self.player = 0

    def handle(self, data: bytes) -> bool:
        if len(data) < HEADER.size:
            return False
        (fmt, year, _maj, _min, _ver, pid, _uid, _t, _frame, _oframe, player, _p2) = HEADER.unpack_from(data)
        if fmt not in (2025, 2026) and year != 25:
            return False
        self.player = player
        v = self.values
        if pid == PKT_TELEMETRY:
            st = _stride(len(data), 3, 59)
            if not st or st[1] not in (59, 60) or player >= st[0]:
                return False
            o = HEADER.size + player * st[1]
            speed, thr, _steer, brk, clutch, gear, rpm, drs, rev_pct = struct.unpack_from("<HfffBbHBB", data, o)
            v.update(speed_kmh=speed, throttle_pct=thr * 100, brake_pct=brk * 100, clutch_pct=clutch,
                     gear=gear, rpm=rpm, drs_active=1 if drs else 0, rev_lights_pct=rev_pct)
            brakes = struct.unpack_from("<4H", data, o + 22)
            surf = struct.unpack_from("<4B", data, o + 30)
            if st[1] == 60:
                eng = struct.unpack_from("<H", data, o + 38)[0]
                press = struct.unpack_from("<4f", data, o + 40)
            else:
                eng = data[o + 38]
                press = struct.unpack_from("<4f", data, o + 39)
            v["water_temp_c"] = float(eng)  # "engineTemperature" (°C) — o jogo não separa água/óleo
            for i, pos in enumerate(TYRE_ORDER):
                v[f"brake_temp_{pos}_c"] = brakes[i]
                v[f"tyre_temp_{pos}_c"] = surf[i]
                v[f"tyre_press_{pos}_kpa"] = press[i] * PSI_TO_KPA
            sugg = struct.unpack_from("<b", data, len(data) - 1)[0]
            if sugg != 0:
                v["suggested_gear"] = sugg
            else:
                v.pop("suggested_gear", None)
        elif pid == PKT_LAP:
            st = _stride(len(data), 2, 34)
            if not st or player >= st[0]:
                return False
            o = HEADER.size + player * st[1]
            last, cur = struct.unpack_from("<II", data, o)
            pos, lap = struct.unpack_from("<BB", data, o + 32)
            if last > 0:
                v["last_lap_ms"] = last
            v.update(lap_time_ms=cur, position=pos, lap=lap)
        elif pid == PKT_STATUS:
            st = _stride(len(data), 0, 41)
            if not st or player >= st[0]:
                return False
            o = HEADER.size + player * st[1]
            tc, abs_, _mix, bias, pit, fuel, cap, laps_left, max_rpm, idle_rpm, max_gears, drs_allowed = \
                struct.unpack_from("<BBBBBfffHHBB", data, o)
            fia = struct.unpack_from("<b", data, o + 28)[0]
            ers = struct.unpack_from("<f", data, o + 37)[0]
            v.update(tc_level=tc, abs_level=abs_, brake_bias_pct=bias, pit_limiter=1 if pit else 0, fuel_l=fuel,
                     fuel_capacity_l=cap, fuel_laps_left=laps_left, rpm_max=max_rpm, rpm_idle=idle_rpm,
                     gear_count=max_gears, drs_available=1 if drs_allowed else 0,
                     ers_pct=max(0.0, min(100.0, ers / ERS_MAX_J * 100)))
            if fia in FIA_FLAG_MAP:
                v["flag"] = FIA_FLAG_MAP[fia]
        elif pid == PKT_DAMAGE:
            st = _stride(len(data), 0, 16)
            if not st or player >= st[0]:
                return False
            o = HEADER.size + player * st[1]
            wear = struct.unpack_from("<4f", data, o)
            for i, pos in enumerate(TYRE_ORDER):
                v[f"tyre_wear_{pos}_pct"] = wear[i]
        elif pid == PKT_SESSION:
            if len(data) < HEADER.size + 14:
                return False
            _weather, track_t, air_t, total_laps = struct.unpack_from("<BbbB", data, HEADER.size)
            v.update(track_temp_c=track_t, air_temp_c=air_t)
            if total_laps:
                v["laps_total"] = total_laps
        else:
            return False
        self.updated = time.monotonic()
        return True

    def frame(self) -> Frame:
        f = Frame(source="f1", timestamp=self.updated)
        for k, val in self.values.items():
            f.set(k, val)
        f.set("session_state", 2)
        f.strings["game_name"] = "F1 25"
        return f


class F1Adapter(Adapter):
    info = AdapterInfo(
        id="f1_25", name="EA SPORTS F1 25", method="udp", platforms=("windows", "linux"), status="implementado",
        rate_hz="configurável no jogo: 10–60 Hz",
        setup="Configurações > Telemetria: UDP Telemetry = Ligado, Broadcast = Desligado, IP 127.0.0.1, "
              "Porta 20777, Taxa 60 Hz. Formato 'F1 25' ou '2026 Season Pack'.",
        notes="Variante detectada pelo tamanho do pacote. Campos fora do prefixo comum não são lidos.")

    def __init__(self, port: int = 20777, host: str = "127.0.0.1") -> None:
        self.port, self.host = port, host
        self._sock: socket.socket | None = None
        self._state = F1State()
        self._last_emit = 0.0

    def _ensure(self) -> bool:
        if self._sock:
            return True
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.setblocking(False)
            self._sock = s
            return True
        except OSError:
            return False

    def _drain(self) -> bool:
        got = False
        if not self._ensure():
            return False
        for _ in range(256):
            try:
                data = self._sock.recv(2048)
            except (BlockingIOError, OSError):
                break
            got |= self._state.handle(data)
        return got

    def probe(self) -> bool:
        self._drain()
        return time.monotonic() - self._state.updated < 2.0

    def read(self) -> Frame | None:
        self._drain()
        if self._state.updated <= self._last_emit:
            return None
        self._last_emit = self._state.updated
        return self._state.frame()

    def close(self) -> None:
        if self._sock:
            self._sock.close()
            self._sock = None
