"""Telemetria pela rede local: o PC do jogo compartilha, outro PC lê ao vivo (para diagnóstico).

A memória compartilhada do jogo só existe no PC onde ele roda. Com a opção *Compartilhar telemetria na rede*
ligada (aba Jogos e volume), o AuxDeck do PC do jogo responde na porta 8765 com as MESMAS cópias anonimizadas
que o botão *Gravar diagnóstico do jogo* grava. Do outro PC:

    python -m desktop.games.remote <IP-do-PC-do-jogo> --code <código> [--seconds 15] [--out arquivo.zip]

mostra cada amostra lida pelo código ATUAL deste PC e, ao terminar (tempo ou Ctrl+C), grava um .zip no formato
do diagnóstico (`python -m desktop.games.diagnostics arquivo.zip` e desktop/tests/data/games/ funcionam igual).

Segurança: desligado por padrão e não fica salvo (desliga ao fechar o app); só leitura; só dados de jogos
suportados, sem nomes de pilotos, Steam IDs nem placas; cada pedido exige o código de 6 dígitos mostrado na tela.
HTTP simples, sem criptografia: use só na rede de casa.

Rotas (todas com ?code=<código>): /status (versões, adaptadores, jogos instalados), /snapshot (amostra crua
de cada jogo aberto, em base64) e /log (linhas de jogos/erros do log, anonimizadas).
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import logging
import platform
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from desktop.games import diagnostics
from desktop.games.adapters.base import Adapter

log = logging.getLogger(__name__)
DEFAULT_PORT = 8765


def new_code() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def lan_addresses() -> list[str]:
    """IPv4 deste PC na rede local (sem 127.x), para mostrar ao usuário."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:  # rota padrão (não envia nada: UDP sem dados)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


# --- servidor (PC do jogo) --------------------------------------------------------------------------
class ShareServer:
    def __init__(self, port: int = DEFAULT_PORT, code: str | None = None, adapters: list[Adapter] | None = None,
                 host: str = "0.0.0.0"):
        self.code = code or new_code()
        self.adapters = diagnostics._adapters() if adapters is None else adapters
        self._lock = threading.Lock()
        self._httpd = ThreadingHTTPServer((host, port), self._handler_class())
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="telemetry-share", daemon=True)
        self._thread.start()
        log.info("telemetria compartilhada na rede: porta %d (%s)", self.port, ", ".join(lan_addresses()) or "?")

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        with self._lock:
            for a in self.adapters:
                try:
                    a.close()
                except Exception:
                    pass
        log.info("telemetria compartilhada na rede: desligada")

    # -- respostas ---------------------------------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            adapters = [diagnostics.adapter_status(a) for a in self.adapters]
        return {"format": diagnostics.FORMAT, "app_version": diagnostics._app_version(),
                "windows": platform.version(), "python": platform.python_version(), "adapters": adapters,
                "installed_games": diagnostics._installed_games(),
                "game_like_processes": diagnostics.game_like_processes()}

    def snapshot(self) -> dict:
        from desktop.games.adapters.procs import any_running
        samples = []
        with self._lock:
            for a in self.adapters:
                if not any_running(a.info.process_names):
                    continue
                try:
                    regions = a.snapshot()
                except Exception as exc:
                    samples.append({"adapter": a.info.id, "error": f"snapshot: {exc}"})
                    continue
                if regions:
                    sample = {"adapter": a.info.id,
                              "regions": {k: base64.b64encode(v).decode("ascii") for k, v in regions.items()}}
                    # o que ESTE PC (o do jogo) entende: nomes que dependem da pasta do jogo, por exemplo
                    try:
                        rec = diagnostics._frame_record(diagnostics.replay_one(a.info.id, regions))
                        sample["remote"] = {"strings": rec["strings"], "display": rec["display"]}
                    except Exception as exc:
                        sample["remote"] = {"error": f"{type(exc).__name__}: {exc}"}
                    samples.append(sample)
        return {"t": time.time(), "samples": samples}

    def _handler_class(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # sem uma linha de log por pedido
                pass

            def do_GET(self):  # noqa: N802
                url = urllib.parse.urlsplit(self.path)
                code = urllib.parse.parse_qs(url.query).get("code", [""])[0]
                if not hmac.compare_digest(code.encode(), server.code.encode()):
                    return self._send(403, b"codigo errado", "text/plain")
                try:
                    if url.path == "/status":
                        body = json.dumps(server.status(), ensure_ascii=False).encode()
                    elif url.path == "/snapshot":
                        body = json.dumps(server.snapshot()).encode()
                    elif url.path == "/log":
                        return self._send(200, diagnostics._log_tail().encode(), "text/plain; charset=utf-8")
                    else:
                        return self._send(404, b"rota desconhecida", "text/plain")
                except Exception as exc:
                    log.exception("telemetria na rede: falha em %s", url.path)
                    return self._send(500, str(exc).encode(), "text/plain; charset=utf-8")
                self._send(200, body, "application/json; charset=utf-8")

            def _send(self, status: int, body: bytes, ctype: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return Handler


# --- cliente (o outro PC) ---------------------------------------------------------------------------
class RemoteError(RuntimeError):
    pass


class Client:
    def __init__(self, host: str, code: str, port: int = DEFAULT_PORT, timeout: float = 5.0):
        if ":" in host and not host.startswith("["):
            host, _, p = host.rpartition(":")
            port = int(p)
        self.base, self.code, self.timeout = f"http://{host}:{port}", code, timeout

    def get(self, path: str) -> bytes:
        url = f"{self.base}{path}?code={urllib.parse.quote(self.code)}"
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            raise RemoteError("código errado" if exc.code == 403 else f"HTTP {exc.code}: {exc.read()[:200]!r}")
        except (urllib.error.URLError, OSError) as exc:
            raise RemoteError(f"sem resposta de {self.base} ({exc}); a opção está ligada no PC do jogo e o "
                              "firewall do Windows de lá permite o AuxDeck na rede privada?") from exc

    def status(self) -> dict:
        return json.loads(self.get("/status"))

    def snapshot(self) -> dict:
        d = json.loads(self.get("/snapshot"))
        for s in d["samples"]:
            if "regions" in s:
                s["regions"] = {k: base64.b64decode(v) for k, v in s["regions"].items()}
        return d

    def log_text(self) -> str:
        return self.get("/log").decode("utf-8", errors="replace")


def capture(client: Client, seconds: float | None, fps: float, out: Path | None,
            emit=print, sleep=time.sleep, stop: threading.Event | None = None) -> Path | None:
    """Lê amostras até `seconds` (None = até Ctrl+C / `stop`), mostra cada uma e grava o .zip em `out`."""
    status = client.status()
    running = [a["name"] for a in status["adapters"] if a.get("process_running")]
    emit(f"conectado: AuxDeck {status.get('app_version')} - jogo aberto: {', '.join(running) or 'nenhum'}")
    for a in status["adapters"]:
        if a.get("hint"):
            emit(f"aviso {a['id']}: {a['hint']}")
    frames: list[dict] = []
    raw: dict[str, bytes] = {}
    recorded: list[str] = []
    t0 = time.monotonic()
    i = 0
    try:
        while (seconds is None or time.monotonic() - t0 < seconds) and not (stop and stop.is_set()):
            snap = client.snapshot()
            for s in snap["samples"]:
                rec: dict = {"i": i, "t": round(time.monotonic() - t0, 3), "adapter": s["adapter"]}
                if s["adapter"] not in recorded:
                    recorded.append(s["adapter"])
                if "error" in s:
                    rec["error"] = s["error"]
                else:
                    for name, data in s["regions"].items():
                        raw[f"raw/{s['adapter']}/{i:04d}_{name}.bin"] = data
                    try:
                        rec.update(diagnostics._frame_record(diagnostics.replay_one(s["adapter"], s["regions"])))
                    except Exception as exc:
                        rec["error"] = f"parse: {type(exc).__name__}: {exc}"
                if s.get("remote"):
                    rec["remote"] = s["remote"]
                frames.append(rec)
                line = diagnostics.describe(s["adapter"], i, rec) + (f" ERRO {rec['error']}" if "error" in rec else "")
                remote_strings = (s.get("remote") or {}).get("strings")
                if remote_strings and remote_strings != rec.get("strings"):
                    line += f"  [no PC do jogo: {remote_strings}]"
                emit(line)
            if not snap["samples"]:
                emit(f"#{i:03d} nenhum jogo aberto no PC remoto")
            i += 1
            sleep(1.0 / fps)
    except KeyboardInterrupt:
        pass
    if out is None:
        return None
    try:
        log_txt = client.log_text()
    except RemoteError:
        log_txt = ""
    manifest = dict(status, created=datetime.now().isoformat(timespec="seconds"), source=f"rede ({client.base})",
                    seconds=round(time.monotonic() - t0, 1), fps=fps,
                    samples=sum(1 for f in frames if "values" in f), recorded_adapters=recorded)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in raw.items():
            z.writestr(name, data)
        z.writestr("frames.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in frames))
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr("log.txt", diagnostics.anonymize_log(log_txt))
    emit(f"gravado: {out} ({manifest['samples']} amostras)")
    return out


def _main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m desktop.games.remote",
                                 description="Lê ao vivo a telemetria compartilhada por outro PC com o AuxDeck.")
    ap.add_argument("host", help="IP do PC do jogo (ex.: 192.168.0.20 ou 192.168.0.20:8765)")
    ap.add_argument("--code", required=True, help="código de 6 dígitos mostrado no AuxDeck do PC do jogo")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--seconds", type=float, default=None, help="duração (padrão: até Ctrl+C)")
    ap.add_argument("--fps", type=float, default=4.0)
    ap.add_argument("--out", type=Path, default=None, help="arquivo .zip (padrão: AuxDeck-remoto-<data>.zip)")
    ap.add_argument("--no-save", action="store_true", help="só mostrar, sem gravar .zip")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = None if a.no_save else (a.out or Path(f"AuxDeck-remoto-{datetime.now():%Y%m%d-%H%M%S}.zip"))
    try:
        capture(Client(a.host, a.code, a.port), a.seconds, a.fps, out, emit=lambda s: print(s, flush=True))
    except RemoteError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
