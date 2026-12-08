"""Teste ponta a ponta em software: Spotify real (GSMTC) -> MediaBridge -> DeviceLink
-> protocolo -> ESP32 emulado. Valida a cadeia toda sem hardware.

Uso: python tools/e2e_spotify_emulator.py [segundos]
Requer o Spotify aberto (tocando ou pausado).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from desktop.communication import protocol as P  # noqa: E402
from desktop.communication.emulator import EmulatedDevice  # noqa: E402
from desktop.communication.link import DeviceLink  # noqa: E402
from desktop.media.bridge import MediaBridge  # noqa: E402
from desktop.media.gsmtc import GsmtcProvider  # noqa: E402


def main() -> int:
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    dev = EmulatedDevice()
    link = DeviceLink(lambda: [("EMU", "bluetooth")], opener=lambda p: dev)
    bridge = MediaBridge(link)
    prov = GsmtcProvider()
    prov.start(bridge.update)
    link.start()
    t0 = time.time()
    while time.time() - t0 < secs:
        time.sleep(0.25)
    m = dev.last("media")
    prov.stop()
    link.stop()
    print("conectado:", dev.session, "| rtt ms:", link.status.rtt_ms)
    if m is None:
        clear = dev.last("media_clear")
        print("nenhuma sessão do Spotify encontrada" if clear else "nenhuma mensagem de mídia recebida")
        return 1
    print("ESP32 recebeu:", {k: v for k, v in m.items() if k != "type"})
    art = m.get("artwork_id")
    if art:
        got = dev.art_cache.get(P.art_id_from_str(art))
        print(f"capa {art}: {'recebida, ' + str(len(got)) + ' B (JPEG ' + str(got[:2] == bytes([0xFF, 0xD8])) + ')' if got else 'NÃO recebida'}")
    print("transferências de capa:", link.status.art_transfers, "| bytes:", link.status.art_bytes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
