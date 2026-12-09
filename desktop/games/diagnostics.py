"""Diagnóstico de jogos: grava ~15 s da memória crua do jogo + o que o AuxDeck entendeu dela, num .zip.

Feito para o primeiro teste num PC onde não dá para depurar ao vivo: o usuário aperta um botão com o jogo
aberto e manda o arquivo. Aqui o arquivo é reproduzido offline pelos MESMOS adaptadores
(`python -m desktop.games.diagnostics <arquivo.zip>`), e pode virar teste em desktop/tests/data/games/.

Privacidade: só lê memórias de jogos suportados (somente leitura). Nomes de pilotos, Steam IDs, servidor,
pastas do usuário e placa do caminhão são zerados antes de gravar; do log vão só linhas dos jogos e de erros.

Formato do zip:
  manifest.json   versões, Windows, jogos instalados, estado de cada adaptador (processo, memória, aviso)
  frames.jsonl    uma linha por amostra: {"i", "t", "adapter", "values", "strings", "display", "error"}
  raw/<adapter>/<i>_<região>.bin   cópia crua da memória em cada amostra
  log.txt         linhas do log relacionadas a jogos/erros
"""
from __future__ import annotations

import io
import json
import logging
import platform
import re
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

from desktop.games.adapters.base import Adapter
from desktop.games.model import Frame

log = logging.getLogger(__name__)
FORMAT = 1


def _adapters() -> list[Adapter]:
    from desktop.games.adapters.registry import all_adapters
    return all_adapters()


def adapter_by_id(adapter_id: str) -> Adapter:
    for a in _adapters():
        if a.info.id == adapter_id:
            return a
    raise KeyError(adapter_id)


def replay_one(adapter_id: str, regions: dict[str, bytes]) -> Frame | None:
    """Passa uma amostra gravada pelo adaptador (novo, sem estado) e devolve o quadro que ele produz."""
    a = adapter_by_id(adapter_id)
    a.load_snapshot(regions)
    return a.read()


def _frame_record(frame: Frame | None) -> dict:
    from desktop.games.service import frame_to_values
    if frame is None:
        return {"values": None, "strings": None, "display": None}
    disp = {k: v for k, v in frame_to_values(frame).items() if isinstance(v, str)}
    return {"values": {k: round(v, 3) for k, v in frame.values.items()}, "strings": dict(frame.strings),
            "display": disp}


# --- gravação -------------------------------------------------------------------------------------
def default_output_dir() -> Path:
    if sys.platform == "win32":
        import os
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
            if p.is_dir():
                return p
        except OSError:
            pass
    p = Path.home() / "Desktop"
    return p if p.is_dir() else Path.home()


def _log_tail(max_lines: int = 600) -> str:
    try:
        from desktop.app.paths import log_dir
        lines = (log_dir() / "app.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    keep = re.compile(r" (ERROR|WARNING|CRITICAL) | desktop\.games")
    return anonymize_log("\n".join([ln for ln in lines if keep.search(ln)][-max_lines:]))


_USER_DIR = re.compile(r"(?i)\b([a-z]:[\\/](?:users|usuários|documents and settings)[\\/])[^\\/\r\n\"']+")


def anonymize_log(text: str) -> str:
    """Troca o nome do usuário do Windows nos caminhos (C:\\Users\\<nome>\\...) por <usuário>."""
    return _USER_DIR.sub(r"\1<usuário>", text)


def _app_version() -> str:
    try:
        from desktop.app.flasher import bundled_firmware
        b = bundled_firmware()
        return b[1] if b else "?"
    except Exception:
        return "?"


def _installed_games() -> list[dict]:
    try:
        from desktop.games import installed
        out = []
        for g in installed.find_installed():
            row = {"id": g.game.id, "name": g.game.name}
            if g.game.id in installed.SCS_GAMES:
                row["scs_plugin"] = installed.scs_plugin_state(g.path)
            out.append(row)
        return out
    except Exception as exc:  # nunca impede o diagnóstico
        return [{"error": str(exc)}]


GAME_PROCESS_HINTS = re.compile(r"acs|assetto|ac2|ams2|automobilista|le ?mans|lmu|rfactor|eurotruck|amtruck|"
                                r"iracing|truck", re.IGNORECASE)


def game_like_processes() -> list[str]:
    """Processos com cara de jogo suportado (só os nomes): revela um .exe com nome diferente do esperado."""
    from desktop.games.adapters.procs import running_process_names
    return sorted(n for n in running_process_names(0) if GAME_PROCESS_HINTS.search(n))


def adapter_status(a: Adapter) -> dict:
    from desktop.games.adapters.procs import any_running
    st: dict = {"id": a.info.id, "name": a.info.name, "process_running": any_running(a.info.process_names)}
    checks = [("mapping", a.mapping_status)] + ([("hint", a.waiting_hint)] if st["process_running"] else [])
    for key, fn in checks:
        try:
            st[key] = fn()
        except Exception as exc:
            st[key] = f"erro: {exc}"
    return st


def _safe_snapshot(a: Adapter) -> bool:
    try:
        return bool(a.snapshot())
    except Exception:
        return False


def record(seconds: float = 15.0, fps: float = 4.0, out_dir: Path | None = None,
           progress: Callable[[float], None] | None = None, adapters: list[Adapter] | None = None,
           sleep: Callable[[float], None] = time.sleep) -> Path:
    """Grava o diagnóstico e devolve o caminho do .zip (na Área de Trabalho, por padrão)."""
    adapters = _adapters() if adapters is None else adapters
    status = [adapter_status(a) for a in adapters]
    # grava os jogos com processo aberto; sem nenhum, qualquer memória de jogo que exista (ex.: nome de
    # processo diferente do esperado — exatamente o tipo de problema que o diagnóstico deve revelar)
    active = [a for a, st in zip(adapters, status) if st["process_running"]]
    if not active:
        active = [a for a in adapters if _safe_snapshot(a)]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = (out_dir or default_output_dir()) / f"AuxDeck-diagnostico-jogo-{stamp}.zip"
    buf = io.BytesIO()
    n = max(1, int(seconds * fps))
    samples = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        lines = []
        t0 = time.monotonic()
        for i in range(n):
            for a in active:
                rec: dict = {"i": i, "t": round(time.monotonic() - t0, 3), "adapter": a.info.id}
                try:
                    regions = a.snapshot()
                except Exception as exc:
                    regions, rec["error"] = None, f"snapshot: {exc}"
                if regions:
                    for name, data in regions.items():
                        z.writestr(f"raw/{a.info.id}/{i:04d}_{name}.bin", data)
                    try:
                        rec.update(_frame_record(replay_one(a.info.id, regions)))
                    except Exception as exc:
                        rec["error"] = f"parse: {type(exc).__name__}: {exc}"
                    samples += 1
                lines.append(json.dumps(rec, ensure_ascii=False))
            if progress:
                progress((i + 1) / n)
            if i + 1 < n:
                sleep(1.0 / fps)
        for a in adapters:
            try:
                a.close()
            except Exception:
                pass
        z.writestr("frames.jsonl", "\n".join(lines) + "\n")
        manifest = {
            "format": FORMAT, "created": datetime.now().isoformat(timespec="seconds"), "app_version": _app_version(),
            "windows": platform.version(), "python": platform.python_version(), "seconds": seconds, "fps": fps,
            "samples": samples, "recorded_adapters": [a.info.id for a in active], "adapters": status,
            "installed_games": _installed_games(), "game_like_processes": game_like_processes(),
        }
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr("log.txt", _log_tail())
    out.write_bytes(buf.getvalue())
    log.info("diagnóstico de jogo gravado: %s (%d amostras de %s)", out, samples,
             ", ".join(manifest["recorded_adapters"]) or "nenhum jogo")
    return out


# --- reprodução ------------------------------------------------------------------------------------
def load_zip(path: Path) -> tuple[dict, list[dict], dict[tuple[str, int], dict[str, bytes]]]:
    """(manifest, linhas de frames.jsonl, {(adapter, i): {região: bytes}})."""
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        frames = [json.loads(ln) for ln in z.read("frames.jsonl").decode("utf-8").splitlines() if ln.strip()]
        raw: dict[tuple[str, int], dict[str, bytes]] = {}
        for name in z.namelist():
            m = re.fullmatch(r"raw/([^/]+)/(\d+)_([^/]+)\.bin", name)
            if m:
                raw.setdefault((m.group(1), int(m.group(2))), {})[m.group(3)] = z.read(name)
    return manifest, frames, raw


def replay_zip(path: Path) -> list[dict]:
    """Reprocessa cada amostra com o código ATUAL; devolve gravado x agora para comparar."""
    _manifest, frames, raw = load_zip(path)
    out = []
    for rec in frames:
        regions = raw.get((rec["adapter"], rec["i"]))
        now = _frame_record(replay_one(rec["adapter"], regions)) if regions else None
        out.append({"i": rec["i"], "adapter": rec["adapter"], "recorded": rec, "now": now})
    return out


def _main(argv: list[str]) -> int:
    if not argv:
        print("uso: python -m desktop.games.diagnostics <AuxDeck-diagnostico-jogo-*.zip>")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path = Path(argv[0])
    manifest, _frames, _raw = load_zip(path)
    print(json.dumps({k: manifest[k] for k in ("app_version", "windows", "samples", "recorded_adapters",
                                               "installed_games", "game_like_processes") if k in manifest}, ensure_ascii=False, indent=1))
    for st in manifest["adapters"]:
        if st["process_running"] or st.get("hint") or any((st.get("mapping") or {}).values()):
            print("adaptador:", json.dumps(st, ensure_ascii=False))
    for r in replay_zip(path):
        now = r["now"] or {}
        changed = "" if (r["recorded"].get("values") == now.get("values")) else "  [MUDOU desde a gravação]"
        print(describe(r["adapter"], r["i"], now) + changed
              + (f" ERRO {r['recorded']['error']}" if r["recorded"].get("error") else ""))
    return 0


BRIEF_KEYS = ("rpm", "rpm_max", "speed_kmh", "fuel_l", "position", "lap", "water_temp_c", "tyre_temp_fl_c",
              "brake_temp_fl_c", "tyre_press_fl_kpa", "speed_limit_kmh", "session_state")


def describe(adapter_id: str, i: int, rec: dict | None) -> str:
    """Uma linha legível de uma amostra (o que `_frame_record` produziu)."""
    rec = rec or {}
    v, d, s = rec.get("values") or {}, rec.get("display") or {}, rec.get("strings") or {}
    brief = " ".join(f"{k}={v[k]:g}" for k in BRIEF_KEYS if k in v)
    return f"{adapter_id} #{i:03d} gear={d.get('gear')} {brief} {s}"


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
