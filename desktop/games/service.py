"""Serviço de telemetria de jogos: detecta o jogo, lê os dados e entrega mensagens `telemetry`.

* Só adaptadores de memória compartilhada, somente leitura (sem rede, sem tocar no jogo).
* Envia ao ESP32 só as chaves usadas pela tela de telemetria (o ESP32 guarda até 64 variáveis)
  e no máximo `rate_hz` vezes por segundo.
* Campos que o jogo não fornece NÃO são enviados (o display mostra `--`).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Callable

from desktop.games.adapters.base import Adapter
from desktop.games.model import ENUMS, Frame

log = logging.getLogger(__name__)

_TEL_KEY = re.compile(r"\{tel\.([a-z0-9_]+)\}")
SHIFT_FALLBACK_PCT = 95  # ponto de troca estimado quando o jogo não informa (% do RPM máximo)


def fmt_laptime(ms: float | None) -> str | None:
    if ms is None or ms <= 0:
        return None
    s = ms / 1000.0
    return f"{int(s // 60)}:{s % 60:06.3f}"


def fmt_delta(ms: float | None) -> str | None:
    if ms is None:
        return None
    return f"{'+' if ms >= 0 else '-'}{abs(ms) / 1000:.3f}"


def gear_label(g: float | None) -> str | None:
    if g is None:
        return None
    g = int(g)
    return "R" if g < 0 else ("N" if g == 0 else str(g))


def frame_to_values(f: Frame) -> dict[str, object]:
    """Converte um quadro normalizado nas chaves `tel.*` (sem o prefixo) usadas pelos layouts.

    Inclui os campos brutos do modelo (ex.: `rpm`, `speed_kmh`, `fuel_l`) e derivados prontos para
    exibir (ex.: `gear` como "R/N/1..", `rpm_pct`, `lap_time` formatado).
    """
    v = f.values
    out: dict[str, object] = {}
    for k, x in v.items():
        out[k] = int(round(x)) if abs(x - round(x)) < 1e-6 or abs(x) >= 100 else round(x, 1)

    def put(key: str, val) -> None:
        if val is not None:
            out[key] = val

    put("gear_num", out.get("gear"))
    put("gear", gear_label(v.get("gear")))
    if "speed_kmh" in v:
        out["speed"] = int(round(v["speed_kmh"]))
    rpm, rmax = v.get("rpm"), v.get("rpm_max") or v.get("rpm_limit")
    if rpm is not None and rmax:
        out["rpm_pct"] = max(0, min(100, int(rpm * 100 / rmax)))
    if "rev_lights_pct" in v:
        out["rpm_pct"] = int(v["rev_lights_pct"])
    shift = v.get("rpm_shift")
    if not shift and rmax and "rev_lights_pct" not in v:
        # Só o iRacing informa o ponto de troca; AC, ACC, AMS2, LMU e ETS2 dão só o RPM máximo. Sem isto as
        # regras "% do RPM de troca" (marcha vermelha, flash, conta-giros) nunca disparavam nesses jogos.
        # 95% do máximo = o mesmo critério da luz de troca segmentada sem ponto de troca (fb_pct padrão).
        shift = rmax * SHIFT_FALLBACK_PCT / 100
        out["rpm_shift"] = int(round(shift))
    if rpm is not None and shift:
        out["shift"] = 1 if rpm >= shift else 0
    put("lap_time", fmt_laptime(v.get("lap_time_ms")))
    put("last_lap", fmt_laptime(v.get("last_lap_ms")))
    put("best_lap", fmt_laptime(v.get("best_lap_ms")))
    put("delta", fmt_delta(v.get("delta_ms")))
    if "fuel_l" in v:
        out["fuel"] = f"{v['fuel_l']:.1f}".replace(".", ",")
    if "position" in v:
        out["pos"] = f"P{int(v['position'])}" + (f"/{int(v['cars_count'])}" if "cars_count" in v else "")
    if "lap" in v:
        out["lap_str"] = f"{int(v['lap'])}" + (f"/{int(v['laps_total'])}" if v.get("laps_total") else "")
    if "water_temp_c" in v:
        out["water_temp"] = int(round(v["water_temp_c"]))
    if "oil_temp_c" in v:
        out["oil_temp"] = int(round(v["oil_temp_c"]))
    if "flag" in v:
        out["flag_label"] = ENUMS["flag"].get(str(int(v["flag"])), "")
    put("car", f.strings.get("car_name"))
    put("track", f.strings.get("track_name"))
    put("game", f.strings.get("game_name"))
    put("cargo", f.strings.get("cargo_name"))
    if "speed_limit_kmh" in v:
        out["speed_limit"] = int(round(v["speed_limit_kmh"]))
    if "cruise_speed_kmh" in v:
        out["cruise_speed"] = int(round(v["cruise_speed_kmh"]))
    return out


def layout_tel_keys(layout: dict | None) -> set[str]:
    """Chaves `tel.*` (sem prefixo) usadas por elementos visíveis de um layout."""
    from ..layout_editor.model import layout_keys
    return {k[4:] for k in layout_keys(layout) if k.startswith("tel.")}


class GameService:
    """Thread que procura um jogo suportado e publica telemetria normalizada.

    on_telemetry(dict | None): valores prontos (None = jogo terminou / sem dados)
    on_game(str | None): nome do jogo detectado (None = nenhum)
    on_hint(str | None): jogo aberto mas sem dados — o que ajustar (None = nada)
    """

    PROBE_EVERY_S = 2.0
    STALE_S = 3.0

    def __init__(self, on_telemetry: Callable[[dict | None], None], on_game: Callable[[str | None], None],
                 adapters: list[Adapter] | None = None, rate_hz: float = 15.0,
                 on_hint: Callable[[str | None], None] | None = None):
        if adapters is None:
            from desktop.games.adapters.registry import all_adapters
            adapters = all_adapters()
        self.adapters = [a for a in adapters if a.supported_here()]
        self.on_telemetry, self.on_game = on_telemetry, on_game
        self.on_hint = on_hint or (lambda _h: None)
        self.hint: str | None = None
        self.rate_hz = rate_hz
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sim: Adapter | None = None
        self._lock = threading.Lock()
        self.active_name: str | None = None

    # -- simulação (demonstração sem jogo) ------------------------------------
    def set_simulation(self, on: bool) -> None:
        with self._lock:
            if on and self._sim is None:
                from desktop.games.race_sim import SimulatorAdapter
                self._sim = SimulatorAdapter()
            elif not on:
                self._sim = None

    @property
    def simulating(self) -> bool:
        return self._sim is not None

    # -- ciclo de vida ----------------------------------------------------------
    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="games", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _set_active(self, name: str | None) -> None:
        if name != self.active_name:
            self.active_name = name
            log.info("jogo: %s", name or "nenhum")
            if name is None:
                self.on_telemetry(None)
            self.on_game(name)

    def _run(self) -> None:
        current: Adapter | None = None
        last_probe = 0.0
        last_data = 0.0
        last_emit = 0.0
        period = 1.0 / self.rate_hz
        while not self._stop.is_set():
            now = time.monotonic()
            with self._lock:
                sim = self._sim
            src = sim or current
            if sim is not None:
                frame = sim.step(period) if hasattr(sim, "step") else sim.read()
                self._set_active("Simulador de corrida")
            else:
                if current is None and now - last_probe >= self.PROBE_EVERY_S:
                    last_probe = now
                    current = self._probe()
                    last_data = now
                frame = None
                if current is not None:
                    try:
                        frame = current.read()
                    except Exception:
                        log.exception("falha lendo %s", current.info.name)
                    if frame is not None:
                        last_data = now
                        self._set_active(current.info.name)
                    elif now - last_data > self.STALE_S:
                        self._close(current)
                        current = None
                        self._set_active(None)
                elif self.active_name == "Simulador de corrida":
                    self._set_active(None)
            if frame is not None and src is not None and now - last_emit >= period * 0.9:
                last_emit = now
                try:
                    self.on_telemetry(frame_to_values(frame))
                except Exception:
                    log.exception("falha publicando telemetria")
            self._stop.wait(period / 2)
        if current is not None:
            self._close(current)

    def _set_hint(self, hint: str | None) -> None:
        if hint != self.hint:
            self.hint = hint
            if hint:
                log.info("jogo sem dados: %s", hint)
            self.on_hint(hint)

    def _probe(self) -> Adapter | None:
        from desktop.games.adapters.procs import any_running
        hint = None
        for a in self.adapters:
            try:
                if a.probe():
                    a.open()
                    self._set_hint(None)
                    return a
                if hint is None and any_running(a.info.process_names):
                    hint = a.waiting_hint()
            except Exception:
                log.debug("probe falhou: %s", a.info.name, exc_info=True)
        self._set_hint(hint)
        return None

    @staticmethod
    def _close(a: Adapter) -> None:
        try:
            a.close()
        except Exception:
            pass
