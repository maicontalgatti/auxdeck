"""Configurações persistentes (JSON em %APPDATA%\\ESP32DesktopCompanion)."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field, fields

from .paths import config_dir

log = logging.getLogger(__name__)


@dataclass
class Settings:
    transport: str = "auto"              # auto | bluetooth | usb
    port: str = "auto"                   # "auto" ou "COM7"
    last_good_port: str = ""
    mode: str = "spotify"                # tela no ESP32
    auto_mode: bool = True               # Spotify tocando <-> Ambiente parado
    idle_minutes: int = 5
    other_players: bool = False          # além do Spotify, outros players do Windows
    source_priority: list[str] = field(default_factory=lambda: ["spotify"])
    hw_interval_s: float = 2.0
    gpu_nvidia: bool = False
    games_enabled: bool = True           # detecta jogos suportados (memória compartilhada, só leitura)
    games_auto: bool = True              # troca para a tela de telemetria enquanto um jogo roda
    show_volume: bool = True             # aviso de volume no display ao mudar o volume do Windows             # nvidia-smi pode engasgar o áudio em notebooks híbridos
    start_minimized: bool = False
    first_run: bool = True
    pc_checked: bool = False             # a verificação do PC já foi mostrada (abre sozinha só no primeiro uso)

    @classmethod
    def path(cls):
        return config_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except Exception as exc:
            log.warning("configurações inválidas, usando padrão: %s", exc)
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self) -> None:
        tmp = self.path().with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path())
