"""Automobilista 2 — memória compartilhada no formato "Project CARS 2" ($pcars2$).

No jogo: Opções > Sistema > Memória compartilhada = "Project CARS 2".
Estrutura transcrita do CrewChiefV4 (PCars2/PCars2Struct.cs, layout sequencial, alinhamento
natural) até mSequenceNumber. Ver docs/jogos.md.

STATUS: implementado; testado com buffers sintéticos. PENDENTE de validação com o jogo.
"""
from __future__ import annotations

import ctypes as C

from desktop.games.model import Frame

from .base import Adapter, AdapterInfo
from .procs import any_running
from .winshm import BufferReader, SharedMemoryReader, bstr

F, I, U, B = C.c_float, C.c_int32, C.c_uint32, C.c_bool
PARTICIPANTS = 64


class Participant(C.Structure):
    _fields_ = [("mIsActive", B), ("mName", C.c_uint8 * 64), ("mWorldPosition", F * 3),
                ("mCurrentLapDistance", F), ("mRacePosition", U), ("mLapsCompleted", U), ("mCurrentLap", U),
                ("mCurrentSector", I)]


class PCars2(C.Structure):
    _fields_ = [
        ("mVersion", U), ("mBuildVersionNumber", U), ("mGameState", U), ("mSessionState", U), ("mRaceState", U),
        ("mViewedParticipantIndex", I), ("mNumParticipants", I), ("mParticipantData", Participant * PARTICIPANTS),
        ("mUnfilteredThrottle", F), ("mUnfilteredBrake", F), ("mUnfilteredSteering", F), ("mUnfilteredClutch", F),
        ("mCarName", C.c_uint8 * 64), ("mCarClassName", C.c_uint8 * 64), ("mLapsInEvent", U),
        ("mTrackLocation", C.c_uint8 * 64), ("mTrackVariation", C.c_uint8 * 64), ("mTrackLength", F),
        ("mNumSectors", I), ("mLapInvalidated", B), ("mBestLapTime", F), ("mLastLapTime", F), ("mCurrentTime", F),
        ("mSplitTimeAhead", F), ("mSplitTimeBehind", F), ("mSplitTime", F), ("mEventTimeRemaining", F),
        ("mPersonalFastestLapTime", F), ("mWorldFastestLapTime", F),
        ("mCurrentSector1Time", F), ("mCurrentSector2Time", F), ("mCurrentSector3Time", F),
        ("mFastestSector1Time", F), ("mFastestSector2Time", F), ("mFastestSector3Time", F),
        ("mPersonalFastestSector1Time", F), ("mPersonalFastestSector2Time", F), ("mPersonalFastestSector3Time", F),
        ("mWorldFastestSector1Time", F), ("mWorldFastestSector2Time", F), ("mWorldFastestSector3Time", F),
        ("mHighestFlagColour", U), ("mHighestFlagReason", U), ("mPitMode", U), ("mPitSchedule", U),
        ("mCarFlags", U), ("mOilTempCelsius", F), ("mOilPressureKPa", F), ("mWaterTempCelsius", F),
        ("mWaterPressureKPa", F), ("mFuelPressureKPa", F), ("mFuelLevel", F), ("mFuelCapacity", F), ("mSpeed", F),
        ("mRpm", F), ("mMaxRPM", F), ("mBrake", F), ("mThrottle", F), ("mClutch", F), ("mSteering", F),
        ("mGear", I), ("mNumGears", I), ("mOdometerKM", F), ("mAntiLockActive", B),
        ("mLastOpponentCollisionIndex", I), ("mLastOpponentCollisionMagnitude", F), ("mBoostActive", B),
        ("mBoostAmount", F), ("mOrientation", F * 3), ("mLocalVelocity", F * 3), ("mWorldVelocity", F * 3),
        ("mAngularVelocity", F * 3), ("mLocalAcceleration", F * 3), ("mWorldAcceleration", F * 3),
        ("mExtentsCentre", F * 3), ("mTyreFlags", U * 4), ("mTerrain", U * 4), ("mTyreY", F * 4),
        ("mTyreRPS", F * 4), ("mTyreSlipSpeed", F * 4), ("mTyreTemp", F * 4), ("mTyreGrip", F * 4),
        ("mTyreHeightAboveGround", F * 4), ("mTyreLateralStiffness", F * 4), ("mTyreWear", F * 4),
        ("mBrakeDamage", F * 4), ("mSuspensionDamage", F * 4), ("mBrakeTempCelsius", F * 4),
        ("mTyreTreadTemp", F * 4), ("mTyreLayerTemp", F * 4), ("mTyreCarcassTemp", F * 4), ("mTyreRimTemp", F * 4),
        ("mTyreInternalAirTemp", F * 4), ("mCrashState", U), ("mAeroDamage", F), ("mEngineDamage", F),
        ("mAmbientTemperature", F), ("mTrackTemperature", F), ("mRainDensity", F), ("mWindSpeed", F),
        ("mWindDirectionX", F), ("mWindDirectionY", F), ("mCloudBrightness", F), ("mSequenceNumber", U),
        ("mWheelLocalPositionY", F * 4), ("mSuspensionTravel", F * 4), ("mSuspensionVelocity", F * 4),
        ("mAirPressure", F * 4),
    ]


GAME_INGAME_PLAYING, GAME_INGAME_PAUSED = 2, 3
CAR_SPEED_LIMITER, CAR_ABS = 1 << 3, 1 << 4
# eFlagColour -> enum de bandeira do protocolo
# 8 = preta e branca (advertência) -> preta; 9 = preta com círculo laranja (falha mecânica) -> laranja
FLAG_MAP = {0: 0, 1: 1, 2: 3, 3: 4, 4: 4, 5: 5, 6: 2, 7: 2, 8: 6, 9: 8, 10: 6, 11: 7}
SESSION_MAP = {1: 1, 2: 1, 3: 2, 4: 3, 5: 3, 6: 5}
PIT_IN = {1, 2, 3, 4, 5}


def parse_ams2(mem: bytes) -> Frame | None:
    s = PCars2.from_buffer_copy(mem[: C.sizeof(PCars2)])
    if s.mSequenceNumber & 1:  # escrita em andamento
        return None
    game = s.mGameState & 7
    f = Frame(source="ams2")
    f.set("session_state", {GAME_INGAME_PLAYING: 2, GAME_INGAME_PAUSED: 3}.get(game, 1))
    sess = s.mGameState >> 4 if s.mSessionState == 0 else s.mSessionState
    if sess in SESSION_MAP:
        f.set("session_type", SESSION_MAP[sess])
    f.set("rpm", s.mRpm)
    if s.mMaxRPM > 0:
        f.set("rpm_max", s.mMaxRPM)
    f.set("gear", s.mGear)
    if s.mNumGears > 0:
        f.set("gear_count", s.mNumGears)
    f.set("speed_kmh", s.mSpeed * 3.6)
    f.set("throttle_pct", s.mThrottle * 100)
    f.set("brake_pct", s.mBrake * 100)
    f.set("clutch_pct", s.mClutch * 100)
    if s.mFuelCapacity > 0:
        f.set("fuel_capacity_l", s.mFuelCapacity)
        f.set("fuel_l", s.mFuelLevel * s.mFuelCapacity)  # mFuelLevel é fração 0..1
    f.set("water_temp_c", s.mWaterTempCelsius)
    f.set("oil_temp_c", s.mOilTempCelsius)
    f.set("oil_press_kpa", s.mOilPressureKPa)
    f.set("pit_limiter", 1 if s.mCarFlags & CAR_SPEED_LIMITER else 0)
    f.set("abs_active", 1 if s.mAntiLockActive else 0)
    f.set("in_pit", 1 if s.mPitMode in PIT_IN else 0)
    if s.mHighestFlagColour in FLAG_MAP:
        f.set("flag", FLAG_MAP[s.mHighestFlagColour])
    for i, pos in enumerate(("fl", "fr", "rl", "rr")):
        f.set(f"tyre_temp_{pos}_c", s.mTyreTemp[i])
        f.set(f"tyre_wear_{pos}_pct", s.mTyreWear[i] * 100)
        f.set(f"brake_temp_{pos}_c", s.mBrakeTempCelsius[i])
        # mAirPressure já vem em kPa (captura real AMS2 2026-12-09: ~178 kPa no Stock Car)
        f.set(f"tyre_press_{pos}_kpa", s.mAirPressure[i])
    if s.mLapsInEvent > 0:
        f.set("laps_total", s.mLapsInEvent)
    if s.mBestLapTime > 0:
        f.set("best_lap_ms", s.mBestLapTime * 1000)
    if s.mLastLapTime > 0:
        f.set("last_lap_ms", s.mLastLapTime * 1000)
    if s.mCurrentTime >= 0:
        f.set("lap_time_ms", s.mCurrentTime * 1000)
    idx = s.mViewedParticipantIndex
    if 0 <= idx < PARTICIPANTS:
        p = s.mParticipantData[idx]
        if p.mRacePosition > 0:
            f.set("position", p.mRacePosition)
        f.set("lap", p.mCurrentLap)
        f.set("sector", p.mCurrentSector + 1)
    if s.mNumParticipants > 0:
        f.set("cars_count", s.mNumParticipants)
    f.set("air_temp_c", s.mAmbientTemperature)
    f.set("track_temp_c", s.mTrackTemperature)
    f.strings["car_name"] = bstr(s.mCarName)
    f.strings["track_name"] = bstr(s.mTrackLocation)
    f.strings["game_name"] = "Automobilista 2"
    return f


class AMS2Adapter(Adapter):
    info = AdapterInfo(
        id="ams2", name="Automobilista 2", method="shared_memory", platforms=("windows",), status="implementado",
        rate_hz="taxa de física (~até 600 Hz); lido a 60 Hz",
        setup="Opções > Sistema > Memória compartilhada: 'Project CARS 2'.",
        notes="Também deve servir para Project CARS 2 (mesmo formato) — não validado.",
        process_names=("ams2avx.exe", "ams2.exe"))

    def __init__(self) -> None:
        self._shm = SharedMemoryReader("$pcars2$", C.sizeof(PCars2))
        self._last_seq = -1

    def probe(self) -> bool:
        return SharedMemoryReader.available() and any_running(self.info.process_names) and self._shm.open()

    def read(self) -> Frame | None:
        if not self._shm.open():
            return None
        off = PCars2.mSequenceNumber.offset
        for _ in range(3):  # número ímpar = o jogo está escrevendo; tenta de novo
            mem = self._shm.read()
            if mem is None:
                return None
            seq = int.from_bytes(mem[off:off + 4], "little")
            if seq == self._last_seq:
                return self._hold()
            # a cópia só vale se a sequência não mudou durante a leitura
            if seq & 1 == 0 and self._shm.read(off, 4) == mem[off:off + 4]:
                frame = parse_ams2(mem)
                if frame is not None:
                    self._last_seq = seq
                    return self._fresh(frame)
        return None

    def snapshot(self) -> dict[str, bytes] | None:
        if not self._shm.open():
            return None
        raw = self._shm.read()
        if raw is None:
            return None
        s = PCars2.from_buffer_copy(raw)
        for p in s.mParticipantData:  # nomes dos pilotos fora do arquivo
            C.memset(C.addressof(p.mName), 0, C.sizeof(p.mName))
        return {"pcars2": bytes(s)}

    def load_snapshot(self, regions: dict[str, bytes]) -> None:
        self._shm = BufferReader(regions["pcars2"], C.sizeof(PCars2))

    def mapping_status(self) -> dict:
        return {self._shm.name: self._shm.mapped_size if self._shm.open() else None}

    def waiting_hint(self) -> str | None:
        if not self._shm.open():
            return ("Automobilista 2 aberto, mas sem dados: no jogo, Opções → Sistema → Memória compartilhada = "
                    "'Project CARS 2' (e reinicie o jogo).")
        return None

    def close(self) -> None:
        self._shm.close()
        self._last_seq = -1
