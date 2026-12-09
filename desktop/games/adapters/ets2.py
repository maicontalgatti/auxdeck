"""Euro Truck Simulator 2 (e American Truck Simulator) — SCS Telemetry SDK via plugin.

Os jogos da SCS não publicam memória compartilhada sozinhos: o SDK oficial entrega a telemetria a
uma DLL na pasta `bin\\win_x64\\plugins` do jogo. Usamos o plugin open source
**RenCloud/scs-sdk-plugin** (MIT, revisão 12 / release V.1.12.1), que copia os dados para a memória
compartilhada `Local\\SCSTelemetry`. O AuxDeck traz a DLL e instala com um clique
(Verificar este PC → Euro Truck Simulator 2); ver desktop/games/scs_plugin.py.

Estrutura transcrita de scs-telemetry/inc/scs-telemetry-common.hpp (scsTelemetryMap_t), só até a
zona de textos (offset 4000); os offsets de cada zona são conferidos abaixo contra os comentários
do próprio cabeçalho. Unidades do SDK: velocidades em m/s, temperaturas em °C, pressões em psi,
combustível em litros, distância em metros.

STATUS: validado com o jogo (ETS2, 2026-12-09, Iveco Stralis em Paris: velocidade, marcha, giro, pedais,
temperaturas, pressão do óleo, limite de velocidade e textos conferidos contra uma gravação real em
desktop/tests/data/games/).
"""
from __future__ import annotations

import ctypes as C
import time

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo
from .procs import any_running
from .winshm import BufferReader, SharedMemoryReader, bstr

B, U32, I32, F, U64, I64, D = C.c_bool, C.c_uint32, C.c_int32, C.c_float, C.c_uint64, C.c_int64, C.c_double
PLUGIN_REVISION = 12
STRING = 64
PSI_TO_KPA = 6.894757


def S(n):
    return C.c_char * n


def _sub(name: str, fields: list) -> type:
    return type(name, (C.Structure,), {"_fields_": fields})


ScsValues = _sub("ScsValues", [("telemetry_plugin_revision", U32), ("version_major", U32), ("version_minor", U32),
                               ("game", U32), ("telemetry_version_game_major", U32),
                               ("telemetry_version_game_minor", U32)])
ConfigUI = _sub("ConfigUI", [("gears", U32), ("gears_reverse", U32), ("retarderStepCount", U32),
                             ("truckWheelCount", U32), ("selectorCount", U32), ("time_abs_delivery", U32),
                             ("maxTrailerCount", U32), ("unitCount", U32), ("plannedDistanceKm", U32)])
TruckUI = _sub("TruckUI", [("shifterSlot", U32), ("retarderBrake", U32), ("lightsAuxFront", U32),
                           ("lightsAuxRoof", U32), ("truck_wheelSubstance", U32 * 16), ("hshifterPosition", U32 * 32),
                           ("hshifterBitmask", U32 * 32)])
GameplayUI = _sub("GameplayUI", [("jobDeliveredDeliveryTime", U32), ("jobStartingTime", U32),
                                 ("jobFinishedTime", U32)])
TruckI = _sub("TruckI", [("gear", I32), ("gearDashboard", I32), ("hshifterResulting", I32 * 32)])
ConfigF = _sub("ConfigF", [
    ("fuelCapacity", F), ("fuelWarningFactor", F), ("adblueCapacity", F), ("adblueWarningFactor", F),
    ("airPressureWarning", F), ("airPressurEmergency", F), ("oilPressureWarning", F),
    ("waterTemperatureWarning", F), ("batteryVoltageWarning", F), ("engineRpmMax", F), ("gearDifferential", F),
    ("cargoMass", F), ("truckWheelRadius", F * 16), ("gearRatiosForward", F * 24), ("gearRatiosReverse", F * 8),
    ("unitMass", F)])
TruckF = _sub("TruckF", [
    ("speed", F), ("engineRpm", F), ("userSteer", F), ("userThrottle", F), ("userBrake", F), ("userClutch", F),
    ("gameSteer", F), ("gameThrottle", F), ("gameBrake", F), ("gameClutch", F), ("cruiseControlSpeed", F),
    ("airPressure", F), ("brakeTemperature", F), ("fuel", F), ("fuelAvgConsumption", F), ("fuelRange", F),
    ("adblue", F), ("oilPressure", F), ("oilTemperature", F), ("waterTemperature", F), ("batteryVoltage", F),
    ("lightsDashboard", F), ("wearEngine", F), ("wearTransmission", F), ("wearCabin", F), ("wearChassis", F),
    ("wearWheels", F), ("truckOdometer", F), ("routeDistance", F), ("routeTime", F), ("speedLimit", F),
    ("truck_wheelSuspDeflection", F * 16), ("truck_wheelVelocity", F * 16), ("truck_wheelSteering", F * 16),
    ("truck_wheelRotation", F * 16), ("truck_wheelLift", F * 16), ("truck_wheelLiftOffset", F * 16)])
ConfigB = _sub("ConfigB", [("truckWheelSteerable", B * 16), ("truckWheelSimulated", B * 16),
                           ("truckWheelPowered", B * 16), ("truckWheelLiftable", B * 16), ("isCargoLoaded", B),
                           ("specialJob", B)])
TruckB = _sub("TruckB", [(n, B) for n in (
    "parkBrake", "motorBrake", "airPressureWarning", "airPressureEmergency", "fuelWarning", "adblueWarning",
    "oilPressureWarning", "waterTemperatureWarning", "batteryVoltageWarning", "electricEnabled", "engineEnabled",
    "wipers", "blinkerLeftActive", "blinkerRightActive", "blinkerLeftOn", "blinkerRightOn", "lightsParking",
    "lightsBeamLow", "lightsBeamHigh", "lightsBeacon", "lightsBrake", "lightsReverse", "lightsHazard",
    "cruiseControl")] + [("truck_wheelOnGround", B * 16), ("shifterToggle", B * 2), ("differentialLock", B),
                         ("liftAxle", B), ("liftAxleIndicator", B), ("trailerLiftAxle", B),
                         ("trailerLiftAxleIndicator", B)])
ConfigS = _sub("ConfigS", [(n, S(STRING)) for n in (
    "truckBrandId", "truckBrand", "truckId", "truckName", "cargoId", "cargo", "cityDstId", "cityDst", "compDstId",
    "compDst", "citySrcId", "citySrc", "compSrcId", "compSrc")] + [("shifterType", S(16))] + [
    (n, S(STRING)) for n in ("truckLicensePlate", "truckLicensePlateCountryId", "truckLicensePlateCountry")] + [
    ("jobMarket", S(32))])


class ScsTelemetry(C.Structure):
    """scsTelemetryMap_t até o fim de config_s (o resto — trabalhos, substâncias, reboques — não é usado)."""

    _fields_ = [
        # zona 1 (0)
        ("sdkActive", B), ("placeHolder", S(3)), ("paused", B), ("placeHolder2", S(3)), ("time", U64),
        ("simulatedTime", U64), ("renderTime", U64), ("multiplayerTimeOffset", I64),
        # zona 2 (40): unsigned int
        ("scs_values", ScsValues), ("common_ui", _sub("CommonUI", [("time_abs", U32)])), ("config_ui", ConfigUI),
        ("truck_ui", TruckUI), ("gameplay_ui", GameplayUI), ("buffer_ui", S(48)),
        # zona 3 (500): int
        ("common_i", _sub("CommonI", [("restStop", I32)])), ("truck_i", TruckI),
        ("gameplay_i", _sub("GameplayI", [("jobDeliveredEarnedXp", I32)])), ("buffer_i", S(56)),
        # zona 4 (700): float
        ("common_f", _sub("CommonF", [("scale", F)])), ("config_f", ConfigF), ("truck_f", TruckF),
        ("gameplay_f", _sub("GameplayF", [("jobDeliveredCargoDamage", F), ("jobDeliveredDistanceKm", F),
                                          ("refuelAmount", F)])),
        ("job_f", _sub("JobF", [("cargoDamage", F)])), ("buffer_f", S(28)),
        # zona 5 (1500): bool
        ("config_b", ConfigB), ("truck_b", TruckB),
        ("gameplay_b", _sub("GameplayB", [("jobDeliveredAutoparkUsed", B), ("jobDeliveredAutoloadUsed", B)])),
        ("buffer_b", S(25)),
        # zona 6 (1640): vetores float
        ("config_fv", _sub("ConfigFV", [(n, F) for n in (
            "cabinPositionX", "cabinPositionY", "cabinPositionZ", "headPositionX", "headPositionY", "headPositionZ",
            "truckHookPositionX", "truckHookPositionY", "truckHookPositionZ")] + [
            ("truckWheelPositionX", F * 16), ("truckWheelPositionY", F * 16), ("truckWheelPositionZ", F * 16)])),
        ("truck_fv", _sub("TruckFV", [(n, F) for n in (
            "lv_accelerationX", "lv_accelerationY", "lv_accelerationZ", "av_accelerationX", "av_accelerationY",
            "av_accelerationZ", "accelerationX", "accelerationY", "accelerationZ", "aa_accelerationX",
            "aa_accelerationY", "aa_accelerationZ", "cabinAVX", "cabinAVY", "cabinAVZ", "cabinAAX", "cabinAAY",
            "cabinAAZ")])),
        ("buffer_fv", S(60)),
        # zona 7 (2000): fplacement
        ("truck_fp", _sub("TruckFP", [(n, F) for n in (
            "cabinOffsetX", "cabinOffsetY", "cabinOffsetZ", "cabinOffsetrotationX", "cabinOffsetrotationY",
            "cabinOffsetrotationZ", "headOffsetX", "headOffsetY", "headOffsetZ", "headOffsetrotationX",
            "headOffsetrotationY", "headOffsetrotationZ")])),
        ("buffer_fp", S(152)),
        # zona 8 (2200): dplacement
        ("truck_dp", _sub("TruckDP", [(n, D) for n in (
            "coordinateX", "coordinateY", "coordinateZ", "rotationX", "rotationY", "rotationZ")])),
        ("buffer_dp", S(52)),
        # zona 9 (2300): textos
        ("config_s", ConfigS),
    ]


# início de cada zona, como declarado nos comentários do cabeçalho (layout do plugin revisão 12)
for _field, _offset in (("scs_values", 40), ("common_i", 500), ("common_f", 700), ("config_b", 1500),
                        ("config_fv", 1640), ("truck_fp", 2000), ("truck_dp", 2200), ("config_s", 2300)):
    assert getattr(ScsTelemetry, _field).offset == _offset, (_field, getattr(ScsTelemetry, _field).offset)

GAMES = {1: "Euro Truck Simulator 2", 2: "American Truck Simulator"}


def parse_scs(mem: bytes) -> Frame | None:
    s = ScsTelemetry.from_buffer_copy(mem[: C.sizeof(ScsTelemetry)])
    if not s.sdkActive or s.scs_values.telemetry_plugin_revision != PLUGIN_REVISION:
        return None
    t, cf = s.truck_f, s.config_f
    f = Frame(source="ets2")
    f.set("session_state", 3 if s.paused else 2)
    f.set("rpm", max(0.0, t.engineRpm))
    if cf.engineRpmMax > 0:
        f.set("rpm_max", cf.engineRpmMax)
    f.set("gear", s.truck_i.gearDashboard)            # marcha do painel do caminhão (<0 = ré)
    if s.config_ui.gears > 0:
        f.set("gear_count", s.config_ui.gears)
    f.set("speed_kmh", abs(t.speed) * 3.6)            # o SDK dá velocidade negativa em ré
    f.set("throttle_pct", t.gameThrottle * 100)
    f.set("brake_pct", t.gameBrake * 100)
    f.set("clutch_pct", t.gameClutch * 100)
    f.set("handbrake_pct", 100 if s.truck_b.parkBrake else 0)
    f.set("fuel_l", t.fuel)
    if cf.fuelCapacity > 0:
        f.set("fuel_capacity_l", cf.fuelCapacity)
    f.set("water_temp_c", t.waterTemperature)
    f.set("oil_temp_c", t.oilTemperature)
    f.set("oil_press_kpa", t.oilPressure * PSI_TO_KPA)
    if t.speedLimit > 0:                               # 0 = via sem limite sinalizado
        f.set("speed_limit_kmh", t.speedLimit * 3.6)
    f.set("cruise_control", 1 if s.truck_b.cruiseControl else 0)
    if s.truck_b.cruiseControl:
        f.set("cruise_speed_kmh", t.cruiseControlSpeed * 3.6)
    if t.fuelRange > 0:
        f.set("fuel_range_km", t.fuelRange)
    brand, name = bstr(s.config_s.truckBrand), bstr(s.config_s.truckName)
    f.strings["car_name"] = name if name.lower().startswith(brand.lower()) else f"{brand} {name}".strip()
    f.strings["track_name"] = bstr(s.config_s.cityDst)  # destino da carga (vazio sem trabalho)
    cargo = bstr(s.config_s.cargo)
    if cargo:
        f.strings["cargo_name"] = cargo
    f.strings["game_name"] = GAMES.get(s.scs_values.game, "Euro Truck Simulator 2")
    return f


class ETS2Adapter(Adapter):
    info = AdapterInfo(
        id="ets2", name="Euro Truck Simulator 2", method="shared_memory", platforms=("windows",),
        status="testado", rate_hz="a cada quadro do jogo; lido a 60 Hz",
        setup="Precisa do plugin de telemetria (scs-telemetry.dll) na pasta bin\\win_x64\\plugins do jogo: "
              "Verificar este PC → Instalar plugin. Na 1ª abertura o jogo avisa do SDK: clique OK.",
        notes="Plugin open source RenCloud/scs-sdk-plugin (MIT) → memória Local\\SCSTelemetry. Também serve "
              "para o American Truck Simulator. Validado com o ETS2.",
        process_names=("eurotrucks2.exe", "amtrucks.exe"))

    PLUGIN_CHECK_S = 60.0

    def __init__(self) -> None:
        self._shm = SharedMemoryReader("Local\\SCSTelemetry", C.sizeof(ScsTelemetry))
        self._last_time = None
        self._plugin_checked: tuple[float, bool] | None = None

    def probe(self) -> bool:
        return (SharedMemoryReader.available() and any_running(self.info.process_names) and self._shm.open()
                and self.plugin_revision() == PLUGIN_REVISION)

    def read(self) -> Frame | None:
        if not self._shm.open():
            return None
        mem = self._shm.read()
        if mem is None:
            return None
        stamp = mem[ScsTelemetry.time.offset:ScsTelemetry.time.offset + 8]
        if stamp == self._last_time:  # pausado ou no menu: o carimbo de tempo para
            return self._hold()
        frame = parse_scs(mem)
        if frame is None:
            return None
        self._last_time = stamp
        return self._fresh(frame)

    def snapshot(self) -> dict[str, bytes] | None:
        if not self._shm.open():
            return None
        raw = self._shm.read(0, min(32 * 1024, self._shm.mapped_size))
        if raw is None:
            return None
        s = bytearray(raw)  # placa do caminhão fora do arquivo
        if len(s) >= C.sizeof(ScsTelemetry):
            off = ScsTelemetry.config_s.offset + ConfigS.truckLicensePlate.offset
            s[off:off + STRING] = bytes(STRING)
        return {"scs": bytes(s)}

    def load_snapshot(self, regions: dict[str, bytes]) -> None:
        self._shm = BufferReader(regions["scs"], C.sizeof(ScsTelemetry))

    def mapping_status(self) -> dict:
        st = {self._shm.name: self._shm.mapped_size if self._shm.open() else None}
        raw = self._shm.read(ScsTelemetry.scs_values.offset, C.sizeof(ScsValues)) if self._shm.open() else None
        if raw is not None:
            v = ScsValues.from_buffer_copy(raw)
            # nenhuma das duas é a versão do jogo em si (o ETS2 está na 1.5x): a 1ª é a versão do SDK de
            # telemetria da SCS que o plugin usa, a 2ª a versão da telemetria que o jogo publica
            st.update(plugin_revision=v.telemetry_plugin_revision, game=v.game,
                      scs_sdk_version=f"{v.version_major}.{v.version_minor}",
                      game_telemetry_version=f"{v.telemetry_version_game_major}.{v.telemetry_version_game_minor}")
        return st

    def plugin_revision(self) -> int | None:
        if not self._shm.open():
            return None
        mem = self._shm.read(ScsTelemetry.scs_values.offset, 4)
        return None if mem is None else int.from_bytes(mem, "little")

    def plugin_installed(self) -> bool:
        """Nosso plugin está na pasta de algum jogo SCS instalado? (consulta o disco no máximo 1x/min)"""
        now = time.monotonic()
        if self._plugin_checked is None or now - self._plugin_checked[0] > self.PLUGIN_CHECK_S:
            try:
                from desktop.games import installed
                ok = any(installed.scs_plugin_state(g.path) == "ok" for g in installed.find_installed()
                         if g.game.id in installed.SCS_GAMES)
            except Exception:
                ok = False
            self._plugin_checked = (now, ok)
        return self._plugin_checked[1]

    def waiting_hint(self) -> str | None:
        if not self._shm.open():
            # o plugin só cria a memória quando o jogo termina de carregar
            if self.plugin_installed():
                return ("Euro Truck Simulator 2 abrindo: aguardando o jogo carregar. Se os dados não aparecerem "
                        "depois de entrar no mapa, reinicie o jogo e, na abertura, aceite o aviso do SDK.")
            return ("Euro Truck Simulator 2 aberto, mas sem dados: instale o plugin de telemetria em Verificar este "
                    "PC e reinicie o jogo (na abertura, aceite o aviso do SDK).")
        rev = self.plugin_revision()
        if rev is not None and rev != PLUGIN_REVISION:
            return (f"O plugin de telemetria do caminhão instalado é de outra versão (revisão {rev}); reinstale pelo "
                    "Verificar este PC.")
        return None

    def close(self) -> None:
        self._shm.close()
        self._last_time = None
