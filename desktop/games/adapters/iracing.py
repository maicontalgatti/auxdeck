"""iRacing — SDK oficial de telemetria por memória compartilhada (Local\\IRSDKMemMapFileName).

O formato é AUTODESCRITIVO: o cabeçalho lista as variáveis (nome, tipo, unidade, offset).
Por isso procuramos as variáveis pelo nome e convertemos pela UNIDADE declarada; se uma
variável não existir, o campo fica indisponível (nada é inventado).

Layout do cabeçalho conforme pyirsdk (kutu/pyirsdk) — ver docs/jogos.md.
STATUS: implementado; testado com memória sintética. PENDENTE de validação com o simulador.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo
from .procs import any_running
from .winshm import SharedMemoryReader

MEMMAP_NAME = "Local\\IRSDKMemMapFileName"
MEMMAP_SIZE = 1164 * 1024
STATUS_CONNECTED = 1
VAR_TYPES = {0: ("c", 1), 1: ("?", 1), 2: ("i", 4), 3: ("I", 4), 4: ("f", 4), 5: ("d", 8)}
VAR_HEADER_SIZE = 144

# Bits de SessionFlags (irsdk_Flags)
FLAG_CHECKERED, FLAG_WHITE, FLAG_GREEN, FLAG_YELLOW, FLAG_RED, FLAG_BLUE = 0x1, 0x2, 0x4, 0x8, 0x10, 0x20
FLAG_CAUTION, FLAG_CAUTION_WAVING, FLAG_YELLOW_WAVING, FLAG_BLACK = 0x4000, 0x8000, 0x100, 0x10000
ENGINE_PIT_LIMITER = 0x10


@dataclass
class VarHeader:
    type: int
    offset: int
    count: int
    name: str
    unit: str


def parse_header(mem: bytes):
    ver, status, tick_rate, si_update, si_len, si_off, num_vars, var_hdr_off, num_buf, buf_len = \
        struct.unpack_from("<10i", mem, 0)
    bufs = [struct.unpack_from("<ii", mem, 48 + i * 16) for i in range(min(num_buf, 4))]  # (tickCount, bufOffset)
    return dict(ver=ver, status=status, tick_rate=tick_rate, si_update=si_update, si_len=si_len, si_off=si_off,
                num_vars=num_vars, var_hdr_off=var_hdr_off, num_buf=num_buf, buf_len=buf_len, bufs=bufs)


def parse_var_headers(mem: bytes, hdr: dict) -> dict[str, VarHeader]:
    out = {}
    for i in range(hdr["num_vars"]):
        o = hdr["var_hdr_off"] + i * VAR_HEADER_SIZE
        vtype, voff, vcount = struct.unpack_from("<3i", mem, o)
        name = mem[o + 16:o + 48].split(b"\x00", 1)[0].decode("latin-1")
        unit = mem[o + 112:o + 144].split(b"\x00", 1)[0].decode("latin-1")
        out[name] = VarHeader(vtype, voff, vcount, name, unit)
    return out


def _conv(value: float, unit: str, target: str) -> float | None:
    """Converte pela unidade declarada pelo SDK. Retorna None se a unidade for desconhecida."""
    u = unit.strip()
    if target == "kmh":
        return {"m/s": value * 3.6, "km/h": value, "kph": value}.get(u)
    if target == "c":
        return value if u in ("C", "degC") else None
    if target == "kpa":
        return {"kPa": value, "bar": value * 100.0, "psi": value * 6.894757}.get(u)
    if target == "l":
        return value if u in ("l", "L") else None
    if target == "s":
        return value if u == "s" else None
    if target == "pct01":  # fração 0..1 -> %
        return value * 100.0 if u in ("%", "") else None
    if target == "deg":
        return {"rad": value * 57.29578, "deg": value}.get(u)
    if target == "g":
        return value / 9.80665 if u == "m/s^2" else None
    return None


def session_yaml_value(yaml_text: str, key: str) -> float | None:
    m = re.search(rf"^\s*{re.escape(key)}:\s*([-0-9.]+)", yaml_text, re.MULTILINE)
    return float(m.group(1)) if m else None


def parse_iracing(mem: bytes) -> Frame | None:
    hdr = parse_header(mem)
    if not hdr["status"] & STATUS_CONNECTED or hdr["num_buf"] <= 0:
        return None
    vars_ = parse_var_headers(mem, hdr)
    # buffer mais recente (maior tickCount)
    tick, buf_off = max(hdr["bufs"], key=lambda b: b[0])

    def get(name: str, idx: int = 0):
        v = vars_.get(name)
        if v is None or idx >= v.count:
            return None
        fmt, size = VAR_TYPES.get(v.type, (None, 0))
        if fmt is None:
            return None
        return struct.unpack_from("<" + fmt, mem, buf_off + v.offset + idx * size)[0]

    def unit(name: str) -> str:
        v = vars_.get(name)
        return v.unit if v else ""

    f = Frame(source="iracing")

    def setc(key: str, var: str, target: str | None = None, scale: float = 1.0) -> None:
        raw = get(var)
        if raw is None:
            return
        val = float(raw)
        if target:
            val = _conv(val, unit(var), target)
            if val is None:
                return
        f.set(key, val * scale)

    setc("rpm", "RPM")
    setc("gear", "Gear")
    setc("speed_kmh", "Speed", "kmh")
    setc("throttle_pct", "Throttle", "pct01")
    setc("brake_pct", "Brake", "pct01")
    clutch = get("Clutch")
    if clutch is not None:  # iRacing: 1 = embreagem engatada (pedal solto) -> invertido
        f.set("clutch_pct", (1.0 - float(clutch)) * 100.0)
    setc("steering_deg", "SteeringWheelAngle", "deg")
    setc("fuel_l", "FuelLevel", "l")
    setc("water_temp_c", "WaterTemp", "c")
    setc("oil_temp_c", "OilTemp", "c")
    setc("oil_press_kpa", "OilPress", "kpa")
    setc("lap", "Lap")
    setc("position", "PlayerCarPosition")
    for key, var in (("lap_time_ms", "LapCurrentLapTime"), ("last_lap_ms", "LapLastLapTime"),
                     ("best_lap_ms", "LapBestLapTime"), ("delta_ms", "LapDeltaToBestLap")):
        raw = get(var)
        if raw is not None and _conv(float(raw), unit(var), "s") is not None:
            if key != "delta_ms" and raw <= 0:
                continue
            f.set(key, float(raw) * 1000.0)
    setc("g_lat", "LatAccel", "g")
    setc("g_lon", "LongAccel", "g")
    for pos, pre in (("fl", "LF"), ("fr", "RF"), ("rl", "LR"), ("rr", "RR")):
        setc(f"tyre_temp_{pos}_c", f"{pre}tempCM", "c")
        setc(f"tyre_press_{pos}_kpa", f"{pre}pressure", "kpa")
        wear = get(f"{pre}wearM")
        if wear is not None and unit(f"{pre}wearM") == "%":
            f.set(f"tyre_wear_{pos}_pct", (1.0 - float(wear)) * 100.0)  # SDK: % restante (0..1)
    flags = get("SessionFlags")
    if flags is not None:
        fl = int(flags)
        flag = 0
        for bit, val in ((FLAG_GREEN, 1), (FLAG_BLUE, 3), (FLAG_WHITE, 4), (FLAG_YELLOW | FLAG_YELLOW_WAVING
                         | FLAG_CAUTION | FLAG_CAUTION_WAVING, 2), (FLAG_BLACK, 6), (FLAG_RED, 5),
                         (FLAG_CHECKERED, 7)):
            if fl & bit:
                flag = val  # ordem crescente de prioridade
        f.set("flag", flag)
    warnings = get("EngineWarnings")
    if warnings is not None:
        f.set("pit_limiter", 1 if int(warnings) & ENGINE_PIT_LIMITER else 0)
    on_pit = get("OnPitRoad")
    if on_pit is not None:
        f.set("in_pit", 1 if on_pit else 0)
    # Informações estáticas na string YAML da sessão
    if 0 < hdr["si_len"] and hdr["si_off"] + hdr["si_len"] <= len(mem):
        yaml_text = mem[hdr["si_off"]:hdr["si_off"] + hdr["si_len"]].split(b"\x00", 1)[0].decode("latin-1")
        for key, ykey in (("rpm_max", "DriverCarRedLine"), ("rpm_shift", "DriverCarSLShiftRPM"),
                          ("rpm_idle", "DriverCarIdleRPM"), ("fuel_capacity_l", "DriverCarFuelMaxLtr")):
            val = session_yaml_value(yaml_text, ykey)
            if val and val > 0:
                f.set(key, val)
        m = re.search(r"^\s*TrackDisplayName:\s*(.+)$", yaml_text, re.MULTILINE)
        if m:
            f.strings["track_name"] = m.group(1).strip()
    f.set("session_state", 2)
    f.strings["game_name"] = "iRacing"
    return f


class IRacingAdapter(Adapter):
    info = AdapterInfo(
        id="iracing", name="iRacing", method="shared_memory", platforms=("windows",), status="implementado",
        rate_hz="60 Hz (tickRate)", setup="Nenhuma: a telemetria ao vivo do SDK é sempre publicada.",
        notes="Variáveis lidas por nome e convertidas pela unidade declarada pelo SDK.",
        process_names=("iracingsim64dx11.exe", "iracingsim64.exe"))

    def __init__(self) -> None:
        self._shm = SharedMemoryReader(MEMMAP_NAME, MEMMAP_SIZE)
        self._last_tick = -1

    def probe(self) -> bool:
        return SharedMemoryReader.available() and self._shm.open()

    def read(self) -> Frame | None:
        if not self._shm.open():
            return None
        mem = self._shm.read()
        hdr = parse_header(mem)
        tick = max((b[0] for b in hdr["bufs"]), default=-1)
        if tick == self._last_tick:
            return None
        self._last_tick = tick
        return parse_iracing(mem)

    def close(self) -> None:
        self._shm.close()
