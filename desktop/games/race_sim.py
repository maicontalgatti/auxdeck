"""Simulador de telemetria: um carro fictício dando voltas num circuito fictício.

Gera aceleração progressiva, trocas de marcha (no ponto de troca), frenagens, corte de giro,
aquecimento do motor, consumo, voltas completas, temperaturas/pressões de pneus e bandeiras.
Os dados passam pelo MESMO fluxo dos jogos reais (Frame -> hub -> serial/WebSocket).
"""
from __future__ import annotations

import math
import random
import threading
import time

from desktop.games.model import FIELD_BY_KEY, Frame
from desktop.games.adapters.base import Adapter, AdapterInfo

GEARS = [3.25, 2.35, 1.80, 1.45, 1.20, 1.02]
FINAL = 3.7
WHEEL_R = 0.33
MASS = 1250.0
RPM_IDLE, RPM_SHIFT, RPM_LIMIT, RPM_MAX = 1100, 7900, 8350, 8500
# Circuito: (comprimento em m, velocidade alvo em km/h, curvatura 0..1)
TRACK = [(600, 260, 0.0), (120, 95, 0.9), (380, 205, 0.1), (160, 120, 0.7), (520, 245, 0.0),
         (90, 75, 1.0), (300, 170, 0.3), (220, 140, 0.6), (700, 270, 0.0), (140, 110, 0.8)]
TRACK_LEN = sum(s[0] for s in TRACK)


def torque_nm(rpm: float) -> float:
    x = max(0.0, min(1.0, (rpm - RPM_IDLE) / (RPM_MAX - RPM_IDLE)))
    return 260 + 230 * math.sin(math.pi * (0.25 + 0.6 * x))


class CarModel:
    def __init__(self, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.reset()

    def reset(self) -> None:
        self.v = 0.0  # m/s
        self.gear = 1
        self.rpm = float(RPM_IDLE)
        self.dist = 0.0
        self.lap = 1
        self.lap_time = 0.0
        self.last_lap: float | None = None
        self.best_lap: float | None = None
        self.best_profile: list[float] = []  # tempo por 50 m da melhor volta (para o delta)
        self.cur_profile: list[float] = []
        self.fuel = 55.0
        self.fuel_lap_start = self.fuel
        self.fuel_per_lap: float | None = None
        self.water = 70.0
        self.oil = 75.0
        self.tyre_t = [40.0] * 4
        self.wear = [0.0] * 4
        self.position = 6
        self.flag = 1
        self.flag_t = 6.0
        self.throttle = self.brake = self.clutch = 0.0
        self.steer = 0.0
        self.shift_t = 0.0
        self.limiter = False
        self.g_lat = self.g_lon = 0.0
        self.session_t = 0.0

    def segment(self) -> tuple[float, float, int]:
        d = self.dist % TRACK_LEN
        acc = 0.0
        for i, (length, target, curv) in enumerate(TRACK):
            if d < acc + length:
                # antecipa a frenagem para o próximo trecho
                nxt = TRACK[(i + 1) % len(TRACK)]
                remaining = acc + length - d
                v_next = nxt[1] / 3.6
                brake_dist = max(0.0, (self.v ** 2 - v_next ** 2) / (2 * 13.0))
                tgt = nxt[1] if remaining < brake_dist + 15 else target
                return tgt, curv, i
            acc += length
        return TRACK[0][1], TRACK[0][2], 0

    def step(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.session_t += dt
        target_kmh, curv, _ = self.segment()
        kmh = self.v * 3.6
        # "piloto"
        if self.shift_t > 0:
            self.shift_t -= dt
            self.throttle, self.clutch = 0.0, 1.0
        elif kmh < target_kmh - 3:
            self.throttle, self.brake, self.clutch = 1.0, 0.0, 0.0
        elif kmh > target_kmh + 4:
            self.throttle, self.brake, self.clutch = 0.0, min(1.0, (kmh - target_kmh) / 40 + 0.35), 0.0
        else:
            self.throttle, self.brake, self.clutch = 0.45, 0.0, 0.0
        if self.v < 3 and self.gear == 1:
            self.clutch = 0.4
        # trocas: sobe um pouco depois do ponto ideal (para o shift light piscar)
        if self.rpm >= RPM_SHIFT + self.rng.uniform(0, 300) and self.gear < len(GEARS) and self.shift_t <= 0:
            self.gear += 1
            self.shift_t = 0.12
        elif self.rpm < 3600 and self.gear > 1 and self.brake > 0:
            self.gear -= 1
        ratio = GEARS[self.gear - 1] * FINAL
        wheel_rpm = self.v / (2 * math.pi * WHEEL_R) * 60
        self.rpm = max(RPM_IDLE + self.rng.uniform(-15, 15), wheel_rpm * ratio)
        self.limiter = self.rpm >= RPM_LIMIT
        if self.limiter:
            self.throttle = 0.0
            self.rpm = RPM_LIMIT - self.rng.uniform(0, 120)
        force = self.throttle * torque_nm(self.rpm) * ratio / WHEEL_R * 0.9 * (0 if self.shift_t > 0 else 1)
        drag = 0.42 * self.v ** 2 + 180
        brake_f = self.brake * 13.5 * MASS
        a = (force - drag - brake_f) / MASS
        self.v = max(0.0, self.v + a * dt)
        self.g_lon = a / 9.81
        self.g_lat = curv * min(2.6, self.v ** 2 / 400) * (1 if int(self.dist / 500) % 2 else -1)
        self.steer = self.g_lat * 35
        self.dist += self.v * dt
        self.lap_time += dt
        # perfil para o delta (a cada 50 m)
        idx = int((self.dist % TRACK_LEN) / 50)
        while len(self.cur_profile) <= idx:
            self.cur_profile.append(self.lap_time)
        # volta completa
        if self.dist >= self.lap * TRACK_LEN:
            self.last_lap = self.lap_time
            if self.best_lap is None or self.lap_time < self.best_lap:
                self.best_lap = self.lap_time
                self.best_profile = list(self.cur_profile)
            self.fuel_per_lap = self.fuel_lap_start - self.fuel
            self.fuel_lap_start = self.fuel
            self.cur_profile = []
            self.lap += 1
            self.lap_time = 0.0
            self.position = max(1, min(20, self.position + self.rng.choice([-1, 0, 0, 1])))
        # motor e combustível
        load = self.throttle * self.rpm / RPM_MAX
        self.fuel = max(0.0, self.fuel - (0.00012 + 0.0009 * load) * dt * 10)
        self.water += ((86 + 14 * load) - self.water) * 0.02 * dt
        self.oil += ((95 + 20 * load) - self.oil) * 0.01 * dt
        # pneus
        for i in range(4):
            front = i < 2
            heat = 25 + 0.25 * kmh * (0.6 + curv) + (40 * self.brake if front else 20 * self.throttle)
            self.tyre_t[i] += ((25 + heat) - self.tyre_t[i]) * 0.05 * dt
            self.wear[i] = min(100.0, self.wear[i] + (0.0006 + 0.002 * curv) * dt * (1.3 if front else 1.0) * kmh / 50)
        # bandeiras
        self.flag_t -= dt
        if self.flag_t <= 0:
            self.flag = self.rng.choices([0, 2, 3, 1], weights=[70, 12, 10, 8])[0]
            self.flag_t = self.rng.uniform(6, 15) if self.flag else self.rng.uniform(20, 40)

    def delta_ms(self) -> float | None:
        if not self.best_profile:
            return None
        idx = min(int((self.dist % TRACK_LEN) / 50), len(self.best_profile) - 1)
        return (self.lap_time - self.best_profile[idx]) * 1000

    def frame(self, laps_total: int) -> Frame:
        f = Frame(source="simulator")
        s = f.set
        s("rpm", self.rpm)
        s("rpm_max", RPM_MAX)
        s("rpm_limit", RPM_LIMIT)
        s("rpm_shift", RPM_SHIFT)
        s("rpm_idle", RPM_IDLE)
        s("gear", self.gear if self.v > 0.5 or self.throttle > 0 else 0)
        s("gear_count", len(GEARS))
        s("speed_kmh", self.v * 3.6)
        s("throttle_pct", self.throttle * 100)
        s("brake_pct", self.brake * 100)
        s("clutch_pct", self.clutch * 100)
        s("steering_deg", self.steer)
        s("abs_level", 3)
        s("abs_active", 1 if self.brake > 0.8 and self.v > 10 else 0)
        s("tc_level", 4)
        s("tc_active", 1 if self.throttle > 0.9 and self.gear <= 2 and self.v > 5 else 0)
        s("fuel_l", self.fuel)
        s("fuel_capacity_l", 60)
        if self.fuel_per_lap:
            s("fuel_per_lap_l", self.fuel_per_lap)
            s("fuel_laps_left", self.fuel / self.fuel_per_lap)
        s("water_temp_c", self.water)
        s("oil_temp_c", self.oil)
        s("oil_press_kpa", 150 + 350 * self.rpm / RPM_MAX)
        s("turbo_bar", 1.4 * self.throttle * min(1.0, self.rpm / 4000))
        s("lap", self.lap)
        s("laps_total", laps_total)
        s("position", self.position)
        s("cars_count", 20)
        s("lap_time_ms", self.lap_time * 1000)
        if self.last_lap:
            s("last_lap_ms", self.last_lap * 1000)
        if self.best_lap:
            s("best_lap_ms", self.best_lap * 1000)
        s("delta_ms", self.delta_ms())
        s("flag", 7 if self.lap > laps_total else self.flag)
        s("pit_limiter", 0)
        s("in_pit", 0)
        s("drs_available", 1 if self.segment()[2] in (0, 8) else 0)
        s("drs_active", 1 if self.segment()[2] in (0, 8) and self.throttle > 0.9 else 0)
        s("ers_pct", 50 + 40 * math.sin(self.session_t / 20))
        s("ers_mode", 2)
        for i, pos in enumerate(("fl", "fr", "rl", "rr")):
            s(f"tyre_temp_{pos}_c", self.tyre_t[i])
            s(f"tyre_press_{pos}_kpa", 165 + (self.tyre_t[i] - 20) * 0.32)
            s(f"tyre_wear_{pos}_pct", self.wear[i])
            s(f"brake_temp_{pos}_c", 150 + 600 * self.brake + self.tyre_t[i])
        s("g_lat", self.g_lat)
        s("g_lon", self.g_lon)
        s("session_state", 2)
        s("session_type", 3)
        s("brake_bias_pct", 56.5)
        s("engine_map", 1)
        s("air_temp_c", 24)
        s("track_temp_c", 33)
        s("sector", 1 + int((self.dist % TRACK_LEN) / TRACK_LEN * 3))
        f.strings.update(car_name="Simulador GT", track_name="Circuito Virtual", game_name="Simulador")
        return f


class SimulatorAdapter(Adapter):
    info = AdapterInfo(id="simulator", name="Simulador interno", method="simulator", platforms=("windows", "linux"),
                       status="testado", rate_hz="até 60 Hz", setup="Ative na página Simulador do Studio.",
                       notes="Gera dados fictícios coerentes para desenvolvimento sem jogos.")

    def __init__(self, seed: int | None = None, laps_total: int = 20) -> None:
        self.car = CarModel(seed)
        self.laps_total = laps_total
        self.enabled = False
        self.paused = False
        self.manual = False          # modo manual: apenas os valores definidos pelo usuário
        self.overrides: dict[str, float] = {}
        self.time_scale = 1.0
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def probe(self) -> bool:
        return self.enabled

    def set_override(self, key: str, value: float | None) -> None:
        if key not in FIELD_BY_KEY:
            raise KeyError(key)
        with self._lock:
            if value is None:
                self.overrides.pop(key, None)
            else:
                self.overrides[key] = float(value)

    def reset(self) -> None:
        with self._lock:
            self.car.reset()

    def step(self, dt: float) -> Frame:
        with self._lock:
            if not self.paused and not self.manual:
                self.car.step(dt * self.time_scale)
            if self.manual:
                f = Frame(source="simulator")
                f.strings.update(car_name="Manual", track_name="-", game_name="Simulador (manual)")
                f.set("session_state", 2)
            else:
                f = self.car.frame(self.laps_total)
            for k, v in self.overrides.items():
                f.set(k, v)
            f.timestamp = time.monotonic()
            return f

    def read(self) -> Frame | None:
        now = time.monotonic()
        dt, self._last = now - self._last, now
        return self.step(dt)
