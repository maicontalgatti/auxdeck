"""Coleta de métricas do notebook com baixo custo (sem privilégios administrativos).

* CPU, RAM, disco, rede, bateria: psutil.
* GPU NVIDIA (uso e temperatura): nvidia-smi, só se habilitado (a cada 10 s). Desligado por padrão:
  em notebooks com GPU híbrida cada chamada acorda a GPU dedicada e gera picos de latência que
  engasgam o áudio (observado no notebook do usuário com MX230).
* Temperatura da CPU: o Windows não a expõe sem driver/admin; o campo é
  omitido (o display mostra "--"). Nada é estimado ou inventado.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from typing import Callable

import psutil

log = logging.getLogger(__name__)
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def fmt_rate(bytes_per_s: float) -> str:
    if bytes_per_s < 1000:
        return f"{bytes_per_s:.0f} B/s"
    if bytes_per_s < 1_000_000:
        return f"{bytes_per_s / 1000:.0f} KB/s"
    return f"{bytes_per_s / 1_000_000:.1f} MB/s".replace(".", ",")


class NvidiaSmi:
    def __init__(self):
        self.path = shutil.which("nvidia-smi")
        self._last = 0.0
        self._cache: dict = {}

    def read(self) -> dict:
        if not self.path:
            return {}
        now = time.monotonic()
        if now - self._last < 10:
            return self._cache
        self._last = now
        try:
            out = subprocess.run([self.path, "--query-gpu=utilization.gpu,temperature.gpu",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                 timeout=3, creationflags=_NO_WINDOW).stdout.strip().splitlines()
            util, temp = (x.strip() for x in out[0].split(","))
            res = {}
            if util.isdigit():
                res["gpu"] = int(util)
            if temp.isdigit():
                res["gpu_temp"] = int(temp)
            self._cache = res
        except Exception as exc:
            log.debug("nvidia-smi falhou: %s", exc)
            self._cache = {}
        return self._cache


class HardwareMonitor:
    def __init__(self, interval: float = 2.0, disk_path: str | None = None, use_gpu: bool = False):
        self.interval = interval
        self.disk_path = disk_path or (os.environ.get("SystemDrive", "C:") + "\\")
        self._gpu = NvidiaSmi()
        self.use_gpu = use_gpu
        self._active = threading.Event()   # só coleta enquanto alguém usa os dados
        self._net_last: tuple[float, int, int] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        psutil.cpu_percent(None)  # inicializa a medição

    def sample(self) -> dict:
        msg: dict = {"type": "hw"}
        msg["cpu"] = round(psutil.cpu_percent(None))
        vm = psutil.virtual_memory()
        msg["ram"] = round(vm.percent)
        msg["ram_used"] = round((vm.total - vm.available) / 2**30, 1)
        msg["ram_total"] = round(vm.total / 2**30, 1)
        try:
            du = psutil.disk_usage(self.disk_path)
            msg["disk"] = round(du.percent)
            msg["disk_free"] = round(du.free / 2**30)
        except OSError:
            pass
        now = time.monotonic()
        io = psutil.net_io_counters()
        if self._net_last:
            dt = max(now - self._net_last[0], 1e-3)
            msg["net_down"] = fmt_rate((io.bytes_recv - self._net_last[1]) / dt)
            msg["net_up"] = fmt_rate((io.bytes_sent - self._net_last[2]) / dt)
        self._net_last = (now, io.bytes_recv, io.bytes_sent)
        bat = psutil.sensors_battery()
        if bat is not None:
            msg["battery"] = round(bat.percent)
            msg["power"] = "na tomada" if bat.power_plugged else "na bateria"
        if self.use_gpu:
            msg.update(self._gpu.read())
        return msg

    def start(self, on_sample: Callable[[dict], None]) -> None:
        self._stop.clear()

        def run():
            while not self._stop.wait(self.interval):
                if not self._active.is_set():
                    continue
                try:
                    on_sample(self.sample())
                except Exception:
                    log.exception("falha na coleta de hardware")

        self._thread = threading.Thread(target=run, name="hw-monitor", daemon=True)
        self._thread.start()

    def set_active(self, active: bool) -> None:
        if active:
            self._active.set()
        else:
            self._active.clear()

    def stop(self) -> None:
        self._stop.set()
