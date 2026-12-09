"""Assetto Corsa (2014) e Assetto Corsa Competizione — memória compartilhada oficial da Kunos.

Mapeamentos: Local\\acpmf_physics, Local\\acpmf_graphics, Local\\acpmf_static.
Estruturas transcritas de leitores comunitários que reproduzem a documentação oficial
(ver docs/jogos.md — fontes). Alinhamento natural de 4 bytes (#pragma pack(4) / Pack=4),
strings em wchar_t (UTF-16, 2 bytes no Windows) representadas como uint16.

STATUS: AC validado com o jogo (capturas reais de 2026-12-09: Porsche GT3 RS e Toyota Supra de mod na
Shuto Revival). ACC: só buffers sintéticos.
"""
from __future__ import annotations

import ctypes as C
import functools
import json
import re
import time
from pathlib import Path

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo
from .procs import any_running
from .winshm import BufferReader, SharedMemoryReader, wstr

F = C.c_float
I = C.c_int32


def W(n):  # wchar_t[n]
    return C.c_uint16 * n


class _PhysicsCommon(C.Structure):
    _fields_ = [
        ("packetId", I), ("gas", F), ("brake", F), ("fuel", F), ("gear", I), ("rpms", I),
        ("steerAngle", F), ("speedKmh", F), ("velocity", F * 3), ("accG", F * 3),
        ("wheelSlip", F * 4), ("wheelLoad", F * 4), ("wheelsPressure", F * 4), ("wheelAngularSpeed", F * 4),
        ("tyreWear", F * 4), ("tyreDirtyLevel", F * 4), ("tyreCoreTemperature", F * 4), ("camberRAD", F * 4),
        ("suspensionTravel", F * 4), ("drs", F), ("tc", F), ("heading", F), ("pitch", F), ("roll", F),
        ("cgHeight", F), ("carDamage", F * 5), ("numberOfTyresOut", I), ("pitLimiterOn", I), ("abs", F),
        ("kersCharge", F), ("kersInput", F), ("autoShifterOn", I), ("rideHeight", F * 2), ("turboBoost", F),
        ("ballast", F), ("airDensity", F), ("airTemp", F), ("roadTemp", F), ("localAngularVel", F * 3),
        ("finalFF", F), ("performanceMeter", F), ("engineBrake", I), ("ersRecoveryLevel", I),
        ("ersPowerLevel", I), ("ersHeatCharging", I), ("ersIsCharging", I), ("kersCurrentKJ", F),
        ("drsAvailable", I), ("drsEnabled", I), ("brakeTemp", F * 4), ("clutch", F), ("tyreTempI", F * 4),
        ("tyreTempM", F * 4), ("tyreTempO", F * 4), ("isAIControlled", I), ("tyreContactPoint", F * 12),
        ("tyreContactNormal", F * 12), ("tyreContactHeading", F * 12), ("brakeBias", F), ("localVelocity", F * 3),
    ]


class ACPhysics(_PhysicsCommon):
    pass


class ACCPhysics(C.Structure):
    _fields_ = list(_PhysicsCommon._fields_) + [
        ("P2PActivation", I), ("P2PStatus", I), ("currentMaxRpm", I), ("mz", F * 4), ("fz", F * 4), ("my", F * 4),
        ("slipRatio", F * 4), ("slipAngle", F * 4), ("tcinAction", I), ("absinAction", I),
        ("suspensionDamage", F * 4), ("tyreTemp", F * 4), ("waterTemp", F), ("brakePressure", F * 4),
        ("frontBrakeCompound", I), ("rearBrakeCompound", I), ("padLife", F * 4), ("discLife", F * 4),
        ("ignitionOn", I), ("starterEngineOn", I), ("isEngineRunning", I), ("kerbVibration", F),
        ("slipVibrations", F), ("gVibrations", F), ("absVibrations", F),
    ]


_GRAPHICS_COMMON = [
    ("packetId", I), ("status", I), ("session", I), ("currentTime", W(15)), ("lastTime", W(15)),
    ("bestTime", W(15)), ("split", W(15)), ("completedLaps", I), ("position", I), ("iCurrentTime", I),
    ("iLastTime", I), ("iBestTime", I), ("sessionTimeLeft", F), ("distanceTraveled", F), ("isInPit", I),
    ("currentSectorIndex", I), ("lastSectorTime", I), ("numberOfLaps", I), ("tyreCompound", W(33)),
    ("replayTimeMultiplier", F), ("normalizedCarPosition", F),
]


class ACGraphics(C.Structure):
    _fields_ = _GRAPHICS_COMMON + [
        ("carCoordinates", F * 3), ("penaltyTime", F), ("flag", I), ("idealLineOn", I), ("isInPitLane", I),
        ("surfaceGrip", F), ("mandatoryPitDone", I),
    ]


class ACCGraphics(C.Structure):
    _fields_ = _GRAPHICS_COMMON + [
        ("activeCars", I), ("carCoordinates", F * 180), ("carID", I * 60), ("playerCarID", I), ("penaltyTime", F),
        ("flag", I), ("penalty", I), ("idealLineOn", I), ("isInPitLane", I), ("surfaceGrip", F),
        ("mandatoryPitDone", I), ("windSpeed", F), ("windDirection", F), ("isSetupMenuVisible", I),
        ("mainDisplayIndex", I), ("secondaryDisplayIndex", I), ("TC", I), ("TCCut", I), ("EngineMap", I),
        ("ABS", I), ("fuelXLap", F), ("rainLights", I), ("flashingLights", I), ("lightsStage", I),
        ("exhaustTemperature", F), ("wiperLV", I), ("driverStintTotalTimeLeft", I), ("driverStintTimeLeft", I),
        ("rainTyres", I), ("sessionIndex", I), ("usedFuel", F), ("deltaLapTime", W(15)), ("iDeltaLapTime", I),
        ("estimatedLapTime", W(15)), ("iEstimatedLapTime", I), ("isDeltaPositive", I), ("iSplit", I),
        ("isValidLap", I), ("fuelEstimatedLaps", F), ("trackStatus", W(33)), ("missingMandatoryPits", I),
        ("Clock", F), ("directionLightsLeft", I), ("directionLightsRight", I), ("GlobalYellow", I),
        ("GlobalYellow1", I), ("GlobalYellow2", I), ("GlobalYellow3", I), ("GlobalWhite", I), ("GlobalGreen", I),
        ("GlobalChequered", I), ("GlobalRed", I), ("mfdTyreSet", I), ("mfdFuelToAdd", F),
        ("mfdTyrePressureLF", F), ("mfdTyrePressureRF", F), ("mfdTyrePressureLR", F), ("mfdTyrePressureRR", F),
        ("trackGripStatus", I), ("rainIntensity", I), ("rainIntensityIn10min", I), ("rainIntensityIn30min", I),
        ("currentTyreSet", I), ("strategyTyreSet", I), ("gapAhead", I), ("gapBehind", I),
    ]


class StaticHead(C.Structure):
    """Apenas o início de SPageFileStatic (comum a AC e ACC) — o resto não é usado."""

    _fields_ = [
        ("smVersion", W(15)), ("acVersion", W(15)), ("numberOfSessions", I), ("numCars", I),
        ("carModel", W(33)), ("track", W(33)), ("playerName", W(33)), ("playerSurname", W(33)),
        ("playerNick", W(33)), ("sectorCount", I), ("maxTorque", F), ("maxPower", F), ("maxRpm", I),
        ("maxFuel", F),
    ]


# Tamanhos esperados — conferidos com os tamanhos declarados pelos leitores de referência.
assert C.sizeof(ACCPhysics) == 800, C.sizeof(ACCPhysics)
assert C.sizeof(ACCGraphics) == 1588, C.sizeof(ACCGraphics)

STATUS_LIVE, STATUS_PAUSE, STATUS_REPLAY = 2, 3, 1
# AC_FLAG_TYPE / ACC_FLAG_TYPE -> enum "flag" do protocolo
FLAG_MAP = {0: 0, 1: 3, 2: 2, 3: 6, 4: 4, 5: 7, 6: 10, 7: 1, 8: 8}
SESSION_MAP = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5}
PSI_TO_KPA = 6.894757


def _valid_ms(v: int) -> bool:
    return 0 < v < 2_000_000_000


def map_common(f: Frame, ph, gr, st) -> None:
    status = gr.status
    f.set("session_state", {STATUS_LIVE: 2, STATUS_PAUSE: 3, STATUS_REPLAY: 4}.get(status, 1))
    if gr.session in SESSION_MAP:
        f.set("session_type", SESSION_MAP[gr.session])
    f.set("rpm", max(0, ph.rpms))
    f.set("gear", ph.gear - 1)  # AC: 0=R, 1=N, 2=1ª
    f.set("speed_kmh", max(0.0, ph.speedKmh))
    f.set("throttle_pct", ph.gas * 100)
    f.set("brake_pct", ph.brake * 100)
    f.set("fuel_l", ph.fuel)
    f.set("pit_limiter", 1 if ph.pitLimiterOn else 0)
    for i, pos in enumerate(("fl", "fr", "rl", "rr")):
        f.set(f"tyre_temp_{pos}_c", ph.tyreCoreTemperature[i])
        f.set(f"tyre_press_{pos}_kpa", ph.wheelsPressure[i] * PSI_TO_KPA)
        f.set(f"brake_temp_{pos}_c", ph.brakeTemp[i])
    f.set("lap", gr.completedLaps + 1)
    if gr.position > 0:
        f.set("position", gr.position)
    if gr.numberOfLaps > 0:
        f.set("laps_total", gr.numberOfLaps)
    if gr.iCurrentTime >= 0:
        f.set("lap_time_ms", gr.iCurrentTime)
    if _valid_ms(gr.iLastTime):
        f.set("last_lap_ms", gr.iLastTime)
    if _valid_ms(gr.iBestTime):
        f.set("best_lap_ms", gr.iBestTime)
    f.set("in_pit", 1 if gr.isInPit else 0)
    if gr.flag in FLAG_MAP:
        f.set("flag", FLAG_MAP[gr.flag])
    f.set("sector", gr.currentSectorIndex + 1)
    if st.maxRpm > 0:
        f.set("rpm_max", st.maxRpm)
    if st.maxFuel > 0:
        f.set("fuel_capacity_l", st.maxFuel)
    f.strings["car_name"] = wstr(st.carModel)
    f.strings["track_name"] = wstr(st.track)


# --- nomes de exibição do AC -----------------------------------------------------------------------
# A memória só traz o nome da PASTA do carro/pista (ex.: "tgn_x_prvvy_toyota_supra_gr"). O nome bonito está
# em content/cars/<id>/ui/ui_car.json e content/tracks/<id>/ui/[<layout>/]ui_track.json, na pasta do jogo.
_SAFE_ID = re.compile(r"[\w.\-]+")


@functools.lru_cache(maxsize=1)
def _ac_dir() -> Path | None:
    try:
        from desktop.games import installed
        return next((g.path for g in installed.find_installed() if g.game.id == "ac"), None)
    except Exception:
        return None


def _json_name(p: Path) -> str | None:
    try:
        text = p.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return None
    try:  # os ui_*.json da Kunos e de mods costumam ter quebras de linha dentro de textos
        name = json.loads(text, strict=False).get("name")
    except (ValueError, AttributeError):
        m = re.search(r'"name"\s*:\s*"([^"]*)"', text)
        name = m.group(1) if m else None
    return name.strip() if isinstance(name, str) and name.strip() else None


@functools.lru_cache(maxsize=128)
def ac_ui_name(kind: str, ident: str) -> str | None:
    """Nome de exibição de um carro (kind="cars") ou pista ("tracks"); None se não achar."""
    root = _ac_dir()
    if root is None or not _SAFE_ID.fullmatch(ident or ""):
        return None
    ui = root / "content" / kind / ident / "ui"
    files = [ui / ("ui_car.json" if kind == "cars" else "ui_track.json")]
    if kind == "tracks":
        files += sorted(ui.glob("*/ui_track.json"))  # pista com vários traçados
    for p in files:
        name = _json_name(p)
        if name:
            return name
    return None


def parse_ac(phys: bytes, graph: bytes, static: bytes) -> Frame:
    ph = ACPhysics.from_buffer_copy(phys[: C.sizeof(ACPhysics)])
    gr = ACGraphics.from_buffer_copy(graph[: C.sizeof(ACGraphics)])
    st = StaticHead.from_buffer_copy(static[: C.sizeof(StaticHead)])
    f = Frame(source="ac")
    map_common(f, ph, gr, st)
    # Carros sem freio simulado (comum em mods) publicam a temperatura do AR nos 4 freios, que não sobe nem
    # freando (captura real 2026-12-09: 21 °C cravados com 94% de freio): é dado indisponível, não 21 °C.
    if ph.airTemp and all(abs(ph.brakeTemp[i] - ph.airTemp) < 0.01 for i in range(4)):
        for pos in ("fl", "fr", "rl", "rr"):
            f.set(f"brake_temp_{pos}_c", None)
    for key, kind in (("car_name", "cars"), ("track_name", "tracks")):
        name = ac_ui_name(kind, f.strings.get(key, ""))
        if name:
            f.strings[key] = name
    f.set("drs_available", 1 if ph.drsAvailable else 0)
    f.set("drs_active", 1 if ph.drsEnabled else 0)
    f.set("air_temp_c", ph.airTemp)
    f.set("track_temp_c", ph.roadTemp)
    # Conferidos com captura real (diagnóstico 2026-12-09, nohesi_porsche_gt3rs):
    # clutch = 1.0 com pedal solto, cai a ~0 nas trocas -> % pressionado = (1 - clutch).
    f.set("clutch_pct", (1.0 - ph.clutch) * 100)
    # accG[2] positivo ao acelerar em reta (~0.7-1.0 G de 0 a 100 km/h).
    f.set("g_lon", ph.accG[2])
    if 0.0 < ph.brakeBias < 1.0:  # fração no eixo dianteiro (0.70 no carro capturado)
        f.set("brake_bias_pct", ph.brakeBias * 100)
    # NÃO disponíveis no AC original: temperatura de água/óleo e pressão de óleo não
    # existem na memória compartilhada da Kunos (só a do ACC tem waterTemp).
    f.strings["game_name"] = "Assetto Corsa"
    return f


def parse_acc(phys: bytes, graph: bytes, static: bytes) -> Frame:
    ph = ACCPhysics.from_buffer_copy(phys[: C.sizeof(ACCPhysics)])
    gr = ACCGraphics.from_buffer_copy(graph[: C.sizeof(ACCGraphics)])
    st = StaticHead.from_buffer_copy(static[: C.sizeof(StaticHead)])
    f = Frame(source="acc")
    map_common(f, ph, gr, st)
    if ph.currentMaxRpm > 0:
        f.set("rpm_max", ph.currentMaxRpm)
    f.set("water_temp_c", ph.waterTemp)
    f.set("tc_level", gr.TC)
    f.set("abs_level", gr.ABS)
    f.set("engine_map", gr.EngineMap + 1)
    f.set("tc_active", 1 if ph.tcinAction else 0)
    f.set("abs_active", 1 if ph.absinAction else 0)
    if gr.fuelXLap > 0:
        f.set("fuel_per_lap_l", gr.fuelXLap)
    if gr.fuelEstimatedLaps > 0:
        f.set("fuel_laps_left", gr.fuelEstimatedLaps)
    d = abs(gr.iDeltaLapTime)
    f.set("delta_ms", d if gr.isDeltaPositive else -d)
    f.set("air_temp_c", ph.airTemp)
    f.set("track_temp_c", ph.roadTemp)
    f.strings["game_name"] = "Assetto Corsa Competizione"
    return f


class _KunosAdapter(Adapter):
    parser = staticmethod(parse_ac)
    physics_size = C.sizeof(ACPhysics)
    graphics_size = C.sizeof(ACGraphics)

    def __init__(self) -> None:
        self._ph = SharedMemoryReader("Local\\acpmf_physics", self.physics_size)
        self._gr = SharedMemoryReader("Local\\acpmf_graphics", self.graphics_size)
        self._st = SharedMemoryReader("Local\\acpmf_static", 2048)
        self._last_packet = -1
        self._static: bytes | None = None
        self._static_t = 0.0

    def probe(self) -> bool:
        # AC e ACC usam os MESMOS nomes de mapeamento; o processo diferencia os jogos.
        return SharedMemoryReader.available() and any_running(self.info.process_names)

    def open(self) -> None:
        self._ph.open()
        self._gr.open()
        self._st.open()

    def read(self) -> Frame | None:
        if not (self._ph.open() and self._gr.open() and self._st.open()):
            return None
        ph = self._ph.read()
        if ph is None:
            return None
        packet = int.from_bytes(ph[:4], "little", signed=True)
        if packet == 0:
            # memória criada mas a física nunca rodou (menu inicial / carregando): tudo zerado, inclusive a
            # marcha 0 = "R" (captura real 2026-12-09) — sem dados, e não um carro parado de ré
            return None
        if packet == self._last_packet:
            return self._hold()  # pausado: a física para de contar pacotes
        now = time.monotonic()
        if self._static is None or now - self._static_t > 2.0:
            self._static, self._static_t = self._st.read(), now
        gr = self._gr.read()
        if gr is None or self._static is None:
            return None
        self._last_packet = packet
        return self._fresh(self.parser(ph, gr, self._static))

    def snapshot(self) -> dict[str, bytes] | None:
        if not (self._ph.open() and self._gr.open() and self._st.open()):
            return None
        # Página inteira (não só a nossa struct): mostra campos de versões mais novas do jogo.
        regions = {"physics": self._ph.read(0, getattr(self._ph, "mapped_size", 0)) or self._ph.read(),
                   "graphics": self._gr.read(0, getattr(self._gr, "mapped_size", 0)) or self._gr.read(),
                   "static": self._st.read()}
        if any(v is None for v in regions.values()):
            return None
        st = bytearray(regions["static"])  # nome/sobrenome/apelido do piloto fora do arquivo
        a, b = StaticHead.playerName.offset, StaticHead.playerNick.offset + StaticHead.playerNick.size
        st[a:b] = bytes(b - a)
        regions["static"] = bytes(st)
        return regions

    def load_snapshot(self, regions: dict[str, bytes]) -> None:
        self._ph = BufferReader(regions["physics"], self.physics_size)
        self._gr = BufferReader(regions["graphics"], self.graphics_size)
        self._st = BufferReader(regions["static"], 2048)

    def mapping_status(self) -> dict:
        return {r.name: (r.mapped_size if r.open() else None) for r in (self._ph, self._gr, self._st)}

    def close(self) -> None:
        for r in (self._ph, self._gr, self._st):
            r.close()
        self._last_packet = -1
        self._static = None


class AssettoCorsaAdapter(_KunosAdapter):
    info = AdapterInfo(
        id="ac", name="Assetto Corsa", method="shared_memory", platforms=("windows",), status="implementado",
        rate_hz="física a cada passo (~333 Hz); lido a 60 Hz", setup="Nenhuma: a memória compartilhada é sempre ativa.",
        notes="Estruturas conferidas com captura real. O AC não publica temperatura de água/óleo nem pressão de óleo. Desgaste de pneus, G lateral e ângulo de volante não mapeados (escala/sentido não confirmados).",
        process_names=("acs.exe", "acs_x86.exe"))
    parser = staticmethod(parse_ac)
    physics_size = C.sizeof(ACPhysics)
    graphics_size = C.sizeof(ACGraphics)


class ACCAdapter(_KunosAdapter):
    info = AdapterInfo(
        id="acc", name="Assetto Corsa Competizione", method="shared_memory", platforms=("windows",),
        status="implementado", rate_hz="física ~333 Hz; lido a 60 Hz",
        setup="Nenhuma para memória compartilhada (a API UDP de broadcasting é separada e não é usada).",
        notes="Estruturas de fonte comunitária (pyaccsharedmemory), tamanhos 800/1588 bytes conferidos.",
        process_names=("ac2-win64-shipping.exe",))
    parser = staticmethod(parse_acc)
    physics_size = C.sizeof(ACCPhysics)
    graphics_size = C.sizeof(ACCGraphics)
