"""Le Mans Ultimate — memória compartilhada NATIVA do jogo ("LMU_Data"), sem plugin de terceiros.

No jogo: Configurações → Jogabilidade → "Enable Plugins" = ON (é o que liga a interface de memória
compartilhada). Estruturas transcritas de pyLMUSharedMemory (TinyPedal, MIT), que mapeia o cabeçalho
oficial `Support\\SharedMemoryInterface\\SharedMemoryInterface.hpp` da Studio 397 (structs do
InternalsPlugin.hpp do rFactor 2, #pragma pack(4)). Ver docs/jogos.md.

Unidades conferidas com o leitor de referência do TinyPedal: temperaturas de pneu E de freio em Kelvin
(o comentário "Celsius" de mBrakeTemp no cabeçalho não vale), pressão em kPa, mWear = fração restante
(1,0 = pneu novo), velocidade = módulo de mLocalVel (m/s).

STATUS: implementado; testado com buffers sintéticos. PENDENTE de validação com o jogo.
"""
from __future__ import annotations

import ctypes as C
import math
import re

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo
from .procs import any_running
from .winshm import BufferReader, SharedMemoryReader, bstr

D, F, I = C.c_double, C.c_float, C.c_int32
U8, I8, I16, U16, U32, U64, B = C.c_uint8, C.c_int8, C.c_int16, C.c_uint16, C.c_uint32, C.c_uint64, C.c_bool
MAX_VEHICLES = 104
KELVIN = 273.15


def S(n):  # char[n]
    return C.c_char * n


class _P4(C.Structure):
    _pack_ = 4


class Vect3(_P4):
    _fields_ = [("x", D), ("y", D), ("z", D)]


class Wheel(_P4):  # TelemWheelV01
    _pack_ = 4
    _fields_ = [
        ("mSuspensionDeflection", D), ("mRideHeight", D), ("mSuspForce", D), ("mBrakeTemp", D),
        ("mBrakePressure", D), ("mRotation", D), ("mLateralPatchVel", D), ("mLongitudinalPatchVel", D),
        ("mLateralGroundVel", D), ("mLongitudinalGroundVel", D), ("mCamber", D), ("mLateralForce", D),
        ("mLongitudinalForce", D), ("mTireLoad", D), ("mGripFract", D), ("mPressure", D), ("mTemperature", D * 3),
        ("mWear", D), ("mTerrainName", S(16)), ("mSurfaceType", U8), ("mFlat", B), ("mDetached", B),
        ("mStaticUndeflectedRadius", U8), ("mVerticalTireDeflection", D), ("mWheelYLocation", D), ("mToe", D),
        ("mTireCarcassTemperature", D), ("mTireInnerLayerTemperature", D * 3), ("mOptimalTemp", F),
        ("mCompoundIndex", U8), ("mCompoundType", U8), ("mExpansion", U8 * 18),
    ]


class Telem(_P4):  # TelemInfoV01 (versão LMU)
    _pack_ = 4
    _fields_ = [
        ("mID", I), ("mDeltaTime", D), ("mElapsedTime", D), ("mLapNumber", I), ("mLapStartET", D),
        ("mVehicleName", S(64)), ("mTrackName", S(64)), ("mPos", Vect3), ("mLocalVel", Vect3),
        ("mLocalAccel", Vect3), ("mOri", Vect3 * 3), ("mLocalRot", Vect3), ("mLocalRotAccel", Vect3),
        ("mGear", I), ("mEngineRPM", D), ("mEngineWaterTemp", D), ("mEngineOilTemp", D), ("mClutchRPM", D),
        ("mUnfilteredThrottle", D), ("mUnfilteredBrake", D), ("mUnfilteredSteering", D), ("mUnfilteredClutch", D),
        ("mFilteredThrottle", D), ("mFilteredBrake", D), ("mFilteredSteering", D), ("mFilteredClutch", D),
        ("mSteeringShaftTorque", D), ("mFront3rdDeflection", D), ("mRear3rdDeflection", D),
        ("mFrontWingHeight", D), ("mFrontRideHeight", D), ("mRearRideHeight", D), ("mDrag", D),
        ("mFrontDownforce", D), ("mRearDownforce", D), ("mFuel", D), ("mEngineMaxRPM", D),
        ("mScheduledStops", U8), ("mOverheating", B), ("mDetached", B), ("mHeadlights", B),
        ("mDentSeverity", U8 * 8), ("mLastImpactET", D), ("mLastImpactMagnitude", D), ("mLastImpactPos", Vect3),
        ("mEngineTorque", D), ("mCurrentSector", I), ("mSpeedLimiter", U8), ("mMaxGears", U8),
        ("mFrontTireCompoundIndex", U8), ("mRearTireCompoundIndex", U8), ("mFuelCapacity", D),
        ("mFrontFlapActivated", U8), ("mRearFlapActivated", U8), ("mRearFlapLegalStatus", U8),
        ("mIgnitionStarter", U8), ("mFrontTireCompoundName", S(18)), ("mRearTireCompoundName", S(18)),
        ("mSpeedLimiterAvailable", U8), ("mAntiStallActivated", U8), ("mUnused", U8 * 2),
        ("mVisualSteeringWheelRange", F), ("mRearBrakeBias", D), ("mTurboBoostPressure", D),
        ("mPhysicsToGraphicsOffset", F * 3), ("mPhysicalSteeringWheelRange", F), ("mDeltaBest", D),
        ("mBatteryChargeFraction", D), ("mElectricBoostMotorTorque", D), ("mElectricBoostMotorRPM", D),
        ("mElectricBoostMotorTemperature", D), ("mElectricBoostWaterTemperature", D),
        ("mElectricBoostMotorState", U8), ("mLapInvalidated", B), ("mABSActive", B), ("mTCActive", B),
        ("mSpeedLimiterActive", B), ("mWiperState", U8), ("mTC", U8), ("mTCMax", U8), ("mTCSlip", U8),
        ("mTCSlipMax", U8), ("mTCCut", U8), ("mTCCutMax", U8), ("mABS", U8), ("mABSMax", U8), ("mMotorMap", U8),
        ("mMotorMapMax", U8), ("mMigration", U8), ("mMigrationMax", U8), ("mFrontAntiSway", U8),
        ("mFrontAntiSwayMax", U8), ("mRearAntiSway", U8), ("mRearAntiSwayMax", U8),
        ("mLiftAndCoastProgress", U8), ("mTrackLimitsSteps", U8), ("mRegen", F), ("mStateOfCharge", F),
        ("mVirtualEnergy", F), ("mTimeGapCarAhead", F), ("mTimeGapCarBehind", F), ("mTimeGapPlaceAhead", F),
        ("mTimeGapPlaceBehind", F), ("mVehicleModel", S(30)), ("mVehicleClass", U8),
        ("mVehicleChampionship", U8), ("mExpansion", U8 * 20), ("mWheels", Wheel * 4),
    ]


class VehScoring(_P4):  # VehicleScoringInfoV01 (versão LMU)
    _pack_ = 4
    _fields_ = [
        ("mID", I), ("mDriverName", S(32)), ("mVehicleName", S(64)), ("mTotalLaps", I16), ("mSector", I8),
        ("mFinishStatus", I8), ("mLapDist", D), ("mPathLateral", D), ("mTrackEdge", D), ("mBestSector1", D),
        ("mBestSector2", D), ("mBestLapTime", D), ("mLastSector1", D), ("mLastSector2", D), ("mLastLapTime", D),
        ("mCurSector1", D), ("mCurSector2", D), ("mNumPitstops", I16), ("mNumPenalties", I16), ("mIsPlayer", B),
        ("mControl", I8), ("mInPits", B), ("mPlace", U8), ("mVehicleClass", S(32)), ("mTimeBehindNext", D),
        ("mLapsBehindNext", I), ("mTimeBehindLeader", D), ("mLapsBehindLeader", I), ("mLapStartET", D),
        ("mPos", Vect3), ("mLocalVel", Vect3), ("mLocalAccel", Vect3), ("mOri", Vect3 * 3), ("mLocalRot", Vect3),
        ("mLocalRotAccel", Vect3), ("mHeadlights", U8), ("mPitState", U8), ("mServerScored", U8),
        ("mIndividualPhase", U8), ("mQualification", I), ("mTimeIntoLap", D), ("mEstimatedLapTime", D),
        ("mPitGroup", S(24)), ("mFlag", U8), ("mUnderYellow", B), ("mCountLapFlag", U8), ("mInGarageStall", B),
        ("mUpgradePack", U8 * 16), ("mPitLapDist", F), ("mBestLapSector1", F), ("mBestLapSector2", F),
        ("mSteamID", U64), ("mVehFilename", S(32)), ("mAttackMode", I16), ("mFuelFraction", U8),
        ("mDRSState", B), ("mExpansion", U8 * 4),
    ]


class ScoringInfo(_P4):  # ScoringInfoV01 (versão LMU)
    _pack_ = 4
    _fields_ = [
        ("mTrackName", S(64)), ("mSession", I), ("mCurrentET", D), ("mEndET", D), ("mMaxLaps", I),
        ("mLapDist", D), ("mResultsStreamPointer", U8 * 8), ("mNumVehicles", I), ("mGamePhase", U8),
        ("mYellowFlagState", I8), ("mSectorFlag", U8 * 3), ("mStartLight", U8), ("mNumRedLights", U8),
        ("mInRealtime", B), ("mPlayerName", S(32)), ("mPlrFileName", S(64)), ("mDarkCloud", D), ("mRaining", D),
        ("mAmbientTemp", D), ("mTrackTemp", D), ("mWind", Vect3), ("mMinPathWetness", D), ("mMaxPathWetness", D),
        ("mGameMode", U8), ("mIsPasswordProtected", B), ("mServerPort", U16), ("mServerPublicIP", U32),
        ("mMaxPlayers", I), ("mServerName", S(32)), ("mStartET", F), ("mAvgPathWetness", D),
        ("mSessionTimeRemaining", F), ("mTimeOfDay", F), ("mIsFixedSetup", B), ("mTrackGripLevel", U8),
        ("mCloudCoverage", U8), ("mTrackLimitsStepsPerPenalty", U8), ("mTrackLimitsStepsPerPoint", U8),
        ("mExpansion", U8 * 187), ("mVehiclePointer", U8 * 8),
    ]


class Events(_P4):  # SharedMemoryEvent, um uint32 por evento
    _pack_ = 4
    _fields_ = [(n, U32) for n in (
        "SME_ENTER", "SME_EXIT", "SME_STARTUP", "SME_SHUTDOWN", "SME_LOAD", "SME_UNLOAD", "SME_START_SESSION",
        "SME_END_SESSION", "SME_ENTER_REALTIME", "SME_EXIT_REALTIME", "SME_UPDATE_SCORING", "SME_UPDATE_TELEMETRY",
        "SME_INIT_APPLICATION", "SME_UNINIT_APPLICATION", "SME_SET_ENVIRONMENT", "SME_FFB")]


class AppState(_P4):  # ApplicationStateV01
    _pack_ = 4
    _fields_ = [("mAppWindow", U64), ("mWidth", U32), ("mHeight", U32), ("mRefreshRate", U32), ("mWindowed", U32),
                ("mOptionsLocation", U8), ("mOptionsPage", S(31)), ("mExpansion", U8 * 204)]


class Generic(_P4):
    _pack_ = 4
    _fields_ = [("events", Events), ("gameVersion", I), ("FFBTorque", F), ("appInfo", AppState)]


class Paths(_P4):
    _pack_ = 4
    _fields_ = [(n, S(260)) for n in ("userData", "customVariables", "stewardResults", "playerProfile",
                                       "pluginsFolder")]


class ScoringData(_P4):
    _pack_ = 4
    _fields_ = [("scoringInfo", ScoringInfo), ("scoringStreamSize", U8 * 12),
                ("vehScoringInfo", VehScoring * MAX_VEHICLES), ("scoringStream", S(65536))]


class TelemetryHead(_P4):
    _pack_ = 4
    _fields_ = [("activeVehicles", U8), ("playerVehicleIdx", U8), ("playerHasVehicle", B)]


class TelemetryData(_P4):
    _pack_ = 4
    _fields_ = [("activeVehicles", U8), ("playerVehicleIdx", U8), ("playerHasVehicle", B),
                ("telemInfo", Telem * MAX_VEHICLES)]


class ObjectOut(_P4):  # SharedMemoryObjectOut
    _pack_ = 4
    _fields_ = [("generic", Generic), ("paths", Paths), ("scoring", ScoringData), ("telemetry", TelemetryData)]


# Tamanhos conferidos campo a campo com pyLMUSharedMemory (mesmos offsets em todas as estruturas).
assert C.sizeof(Telem) == 1888 and C.sizeof(VehScoring) == 584 and C.sizeof(ScoringInfo) == 548
assert C.sizeof(ObjectOut) == 324820, C.sizeof(ObjectOut)

# offsets absolutos usados na leitura parcial (não copiamos ~300 KB a cada quadro)
OFF_SCORING_INFO = ObjectOut.scoring.offset + ScoringData.scoringInfo.offset
OFF_VEH_SCORING = ObjectOut.scoring.offset + ScoringData.vehScoringInfo.offset
OFF_TELEMETRY = ObjectOut.telemetry.offset
OFF_TELEM_INFO = OFF_TELEMETRY + TelemetryData.telemInfo.offset

# mSession: 0 = test day, 1–4 treino, 5–8 classificação, 9 warm-up, 10–13 corrida
def _session_type(s: int) -> int | None:
    if 0 <= s <= 4 or s == 9:
        return 1
    if 5 <= s <= 8:
        return 2
    if 10 <= s <= 13:
        return 3
    return None


GAME_PHASE_FCY, GAME_PHASE_STOPPED, GAME_PHASE_OVER, GAME_PHASE_PAUSED = 6, 7, 8, 9
PIT_STATES_IN = {2, 3, 4}  # entrando, parado, saindo


def _c(kelvin: float) -> float | None:
    return kelvin - KELVIN if kelvin > 0 else None


def parse_lmu(info: ScoringInfo, veh: VehScoring | None, tel: Telem, active_vehicles: int) -> Frame:
    f = Frame(source="lmu")
    if not info.mInRealtime:
        f.set("session_state", 1)          # no monitor/menu
    elif info.mGamePhase == GAME_PHASE_PAUSED:
        f.set("session_state", 3)
    else:
        f.set("session_state", 2)
    st = _session_type(info.mSession)
    if st is not None:
        f.set("session_type", st)
    f.set("rpm", max(0.0, tel.mEngineRPM))
    if tel.mEngineMaxRPM > 0:
        f.set("rpm_max", tel.mEngineMaxRPM)
    f.set("gear", tel.mGear)
    if tel.mMaxGears > 0:
        f.set("gear_count", tel.mMaxGears)
    v = tel.mLocalVel
    f.set("speed_kmh", math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) * 3.6)
    f.set("throttle_pct", tel.mUnfilteredThrottle * 100)
    f.set("brake_pct", tel.mUnfilteredBrake * 100)
    f.set("clutch_pct", tel.mUnfilteredClutch * 100)
    f.set("fuel_l", tel.mFuel)
    if tel.mFuelCapacity > 0:
        f.set("fuel_capacity_l", tel.mFuelCapacity)
    # 0,0 exato = motor ainda não simulado (menu/monitor, captura real 2026-12-09): indisponível, não 0 °C
    if tel.mEngineWaterTemp != 0:
        f.set("water_temp_c", tel.mEngineWaterTemp)
    if tel.mEngineOilTemp != 0:
        f.set("oil_temp_c", tel.mEngineOilTemp)
    f.set("tc_level", tel.mTC)
    f.set("abs_level", tel.mABS)
    f.set("engine_map", tel.mMotorMap)
    f.set("tc_active", 1 if tel.mTCActive else 0)
    f.set("abs_active", 1 if tel.mABSActive else 0)
    f.set("pit_limiter", 1 if tel.mSpeedLimiterActive else 0)
    if 0 < tel.mRearBrakeBias < 1:
        f.set("brake_bias_pct", (1 - tel.mRearBrakeBias) * 100)  # dianteiro, como nos jogos
    if veh is None or veh.mBestLapTime > 0:  # sem volta válida o jogo dá 0: o painel mostraria "+0.000"
        f.set("delta_ms", tel.mDeltaBest * 1000)
    if tel.mElapsedTime >= tel.mLapStartET:
        f.set("lap_time_ms", (tel.mElapsedTime - tel.mLapStartET) * 1000)
    sector = tel.mCurrentSector & 0x7FFFFFFF  # o bit de sinal indica pit lane
    if 0 <= sector <= 2:
        f.set("sector", sector + 1)
    for i, pos in enumerate(("fl", "fr", "rl", "rr")):
        w = tel.mWheels[i]
        f.set(f"tyre_temp_{pos}_c", _c(sum(w.mTemperature) / 3))
        if w.mPressure > 0:
            f.set(f"tyre_press_{pos}_kpa", w.mPressure)
        if 0 <= w.mWear <= 1:
            f.set(f"tyre_wear_{pos}_pct", (1 - w.mWear) * 100)
        f.set(f"brake_temp_{pos}_c", _c(w.mBrakeTemp))
    if info.mMaxLaps > 0 and info.mMaxLaps < 10000:  # corrida por tempo usa um valor enorme
        f.set("laps_total", info.mMaxLaps)
    if info.mSessionTimeRemaining > 0:
        f.set("session_left_ms", info.mSessionTimeRemaining * 1000)
    if info.mNumVehicles > 0:
        f.set("cars_count", info.mNumVehicles)
    f.set("air_temp_c", info.mAmbientTemp)
    f.set("track_temp_c", info.mTrackTemp)
    flag = 0
    if info.mGamePhase == GAME_PHASE_FCY:
        flag = 9                                             # safety car / full course yellow
    elif info.mGamePhase == GAME_PHASE_STOPPED:
        flag = 5
    elif info.mGamePhase == GAME_PHASE_OVER:
        flag = 7
    if veh is not None:
        if veh.mPlace > 0:
            f.set("position", veh.mPlace)
        f.set("lap", veh.mTotalLaps + 1)
        if veh.mBestLapTime > 0:
            f.set("best_lap_ms", veh.mBestLapTime * 1000)
        if veh.mLastLapTime > 0:
            f.set("last_lap_ms", veh.mLastLapTime * 1000)
        f.set("in_pit", 1 if veh.mInPits or veh.mPitState in PIT_STATES_IN else 0)
        if flag == 0 and veh.mFlag == 6:
            flag = 3                                         # azul
        elif flag == 0 and veh.mUnderYellow:
            flag = 2
    else:
        f.set("lap", tel.mLapNumber + 1)
    f.set("flag", flag)
    # o LMU acrescenta a especificação ao nome ("Aston Martin THOR Team 2026 #007:LM"): só o nome
    f.strings["car_name"] = re.sub(r":[A-Za-z0-9]+$", "", bstr(tel.mVehicleName))
    f.strings["track_name"] = bstr(tel.mTrackName) or bstr(info.mTrackName)
    f.strings["game_name"] = "Le Mans Ultimate"
    return f


def anonymize(raw: bytes) -> bytes:
    """Zera nomes de pilotos, Steam IDs, servidor, pastas do usuário e o fluxo de resultados."""
    if len(raw) < C.sizeof(ObjectOut):
        return raw  # versão diferente da nossa: não sabemos onde estão os campos; grava como veio
    buf = bytearray(raw)

    def zero(offset: int, size: int) -> None:
        buf[offset:offset + size] = bytes(size)

    zero(ObjectOut.paths.offset, C.sizeof(Paths))
    for name in ("mPlayerName", "mPlrFileName", "mServerName", "mServerPublicIP"):
        fld = getattr(ScoringInfo, name)
        zero(OFF_SCORING_INFO + fld.offset, fld.size)
    zero(ObjectOut.scoring.offset + ScoringData.scoringStream.offset, ScoringData.scoringStream.size)
    for i in range(MAX_VEHICLES):
        base = OFF_VEH_SCORING + i * C.sizeof(VehScoring)
        for name in ("mDriverName", "mSteamID"):
            fld = getattr(VehScoring, name)
            zero(base + fld.offset, fld.size)
    return bytes(buf)


class LMUAdapter(Adapter):
    info = AdapterInfo(
        id="lmu", name="Le Mans Ultimate", method="shared_memory", platforms=("windows",), status="implementado",
        rate_hz="telemetria ~50 Hz, classificação ~5 Hz; lido a 60 Hz",
        setup="No jogo: Configurações → Jogabilidade → 'Enable Plugins' = ON (liga a memória compartilhada nativa).",
        notes="Memória compartilhada nativa (LMU_Data), sem plugin. Estruturas do cabeçalho oficial via "
              "pyLMUSharedMemory; ainda não validado com o jogo.",
        process_names=("le mans ultimate.exe",))

    def __init__(self) -> None:
        self._shm = SharedMemoryReader("LMU_Data", C.sizeof(ObjectOut))
        self._last_et = None
        self._player_scor = -1

    def probe(self) -> bool:
        return SharedMemoryReader.available() and any_running(self.info.process_names) and self._shm.open()

    def _read(self, cls, offset: int):
        raw = self._shm.read(offset, C.sizeof(cls))
        return None if raw is None else cls.from_buffer_copy(raw)

    def _player_scoring(self, n: int) -> VehScoring | None:
        size = C.sizeof(VehScoring)
        if 0 <= self._player_scor < n:  # índice da última vez (barato): confere se ainda é o jogador
            v = self._read(VehScoring, OFF_VEH_SCORING + self._player_scor * size)
            if v is not None and v.mIsPlayer:
                return v
        raw = self._shm.read(OFF_VEH_SCORING, size * n)
        if raw is None:
            return None
        for i in range(n):
            v = VehScoring.from_buffer_copy(raw, i * size)
            if v.mIsPlayer:
                self._player_scor = i
                return v
        self._player_scor = -1
        return None

    def read(self) -> Frame | None:
        if not self._shm.open():
            return None
        head = self._read(TelemetryHead, OFF_TELEMETRY)
        info = self._read(ScoringInfo, OFF_SCORING_INFO)
        if head is None or info is None:
            return None
        n_veh = max(0, min(MAX_VEHICLES, info.mNumVehicles))
        n_tel = max(0, min(MAX_VEHICLES, head.activeVehicles))
        veh = self._player_scoring(n_veh) if n_veh else None
        tel = None
        size = C.sizeof(Telem)
        if veh is not None and n_tel:  # telemetria do jogador = mesmo mID da classificação
            raw = self._shm.read(OFF_TELEM_INFO, size * n_tel)
            if raw is not None:
                for i in range(n_tel):
                    t = Telem.from_buffer_copy(raw, i * size)
                    if t.mID == veh.mID:
                        tel = t
                        break
        if tel is None and head.playerHasVehicle and head.playerVehicleIdx < MAX_VEHICLES:
            tel = self._read(Telem, OFF_TELEM_INFO + head.playerVehicleIdx * size)
        if tel is None:
            return self._hold()
        if tel.mElapsedTime == self._last_et:  # nada novo (pausado / no menu)
            return self._hold()
        self._last_et = tel.mElapsedTime
        return self._fresh(parse_lmu(info, veh, tel, n_tel))

    def snapshot(self) -> dict[str, bytes] | None:
        if not self._shm.open():
            return None
        n = min(C.sizeof(ObjectOut), self._shm.mapped_size)
        raw = self._shm.read(0, n)
        if raw is None:
            return None
        return {"lmu_data": anonymize(raw)}

    def load_snapshot(self, regions: dict[str, bytes]) -> None:
        self._shm = BufferReader(regions["lmu_data"], C.sizeof(ObjectOut))

    def mapping_status(self) -> dict:
        st = {self._shm.name: self._shm.mapped_size if self._shm.open() else None}
        g = self._read(Generic, 0) if self._shm.open() else None
        if g is not None:
            st["gameVersion"] = g.gameVersion
        return st

    def waiting_hint(self) -> str | None:
        if not self._shm.open():
            return ("Le Mans Ultimate aberto, mas sem dados: no jogo, Configurações → Jogabilidade → "
                    "'Enable Plugins' = ON (e reinicie o jogo).")
        return None

    def close(self) -> None:
        self._shm.close()
        self._last_et = None
        self._player_scor = -1
