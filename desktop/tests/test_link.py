"""DeviceLink contra o emulador do ESP32: handshake, heartbeat, capas, reconexão."""

import io
import time

from PIL import Image

from desktop.communication import protocol as P
from desktop.communication.emulator import EmulatedDevice
from desktop.communication.link import DeviceLink
from desktop.media.artwork import prepare_artwork


def wait(cond, timeout=6.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


def make_art(color=(200, 30, 30), size=300) -> bytes:
    img = Image.new("RGB", (size, size), color)
    for x in range(0, size, 7):
        img.putpixel((x, x), (255, 255, 255))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


class Harness:
    def __init__(self, devices):
        self.devices = list(devices)
        self.opened = []

    def opener(self, port):
        dev = self.devices.pop(0) if self.devices else None
        if dev is None:
            raise OSError("porta indisponível")
        self.opened.append(dev)
        return dev


def test_handshake_media_and_artwork_transfer():
    dev = EmulatedDevice()
    h = Harness([dev])
    link = DeviceLink(lambda: [("COM9", "bluetooth")], opener=h.opener)
    art = prepare_artwork(make_art(), (140, 140))
    link.add_artwork(art)
    link.set_media({"type": "media", "title": "In The End", "artist": "Linkin Park",
                    "artwork_id": P.art_id_to_str(art.art_id), "playing": True})
    link.start()
    try:
        assert wait(lambda: link.connected)
        assert wait(lambda: art.art_id in dev.art_cache)
        assert dev.art_cache[art.art_id] == art.jpeg
        assert dev.last("time") is not None
        assert wait(lambda: link.status.rtt_ms is not None)
        assert link.status.art_transfers == 1
        # mesma capa de novo: o ESP32 não pede, nada é reenviado
        n_acks = len(dev.img_acks)
        link.set_media({"type": "media", "title": "Numb", "artwork_id": P.art_id_to_str(art.art_id)})
        assert wait(lambda: dev.last("media")["title"] == "Numb")
        time.sleep(0.3)
        assert len(dev.img_acks) == n_acks
    finally:
        link.stop()


def test_artwork_survives_lost_frames():
    dev = EmulatedDevice()
    link = DeviceLink(lambda: [("COM9", "usb")], opener=Harness([dev]).opener)
    import random
    rnd = random.Random(5)
    noisy = Image.frombytes("RGB", (200, 200), bytes(rnd.randrange(256) for _ in range(200 * 200 * 3)))
    buf = io.BytesIO()
    noisy.save(buf, "PNG")
    art = prepare_artwork(buf.getvalue(), (160, 160), max_bytes=P.IMG_MAX_SIZE, quality=95)
    assert len(art.jpeg) > 4 * P.IMG_CHUNK_SIZE
    link.add_artwork(art)
    link.start()
    try:
        assert wait(lambda: link.connected)
        dev.drop_rate = 0.25           # perde 1 em cada 4 quadros do PC
        link.set_media({"type": "media", "title": "x", "artwork_id": P.art_id_to_str(art.art_id)})
        assert wait(lambda: art.art_id in dev.art_cache, timeout=20)
        assert dev.art_cache[art.art_id] == art.jpeg
    finally:
        dev.drop_rate = 0
        link.stop()


def test_reconnects_after_silence_and_resends_state():
    dev1, dev2 = EmulatedDevice(), EmulatedDevice()
    link = DeviceLink(lambda: [("COM9", "bluetooth")], opener=Harness([dev1, dev2]).opener)
    link.set_media({"type": "media", "title": "Persistente"})
    link.set_mode("ambient")
    link.start()
    try:
        assert wait(lambda: link.connected)
        dev1.silent = True             # ESP32 desligado / fora de alcance
        assert wait(lambda: dev2.session, timeout=15)
        assert wait(lambda: dev2.last("media") is not None)
        assert dev2.last("media")["title"] == "Persistente"
        assert dev2.mode == "ambient"
    finally:
        link.stop()


def test_rejects_other_device_and_tries_next_port():
    stranger = EmulatedDevice(app_id="outro-aparelho")
    good = EmulatedDevice()
    link = DeviceLink(lambda: [("COM3", "usb"), ("COM9", "bluetooth")],
                      opener=Harness([stranger, good]).opener)
    link.start()
    try:
        assert wait(lambda: link.connected)
        assert link.status.port == "COM9"
    finally:
        link.stop()


def test_layout_ack_event():
    from desktop.layout_editor.model import load_default_layouts

    dev = EmulatedDevice()
    events = []
    link = DeviceLink(lambda: [("COM9", "usb")], opener=Harness([dev]).opener, on_event=events.append)
    link.start()
    try:
        assert wait(lambda: link.connected)
        lay = load_default_layouts()["clock"]
        link.send({"type": "layout", "screen": "clock", "layout": lay})
        assert wait(lambda: any(e.get("ref") == "layout" for e in events))
        assert [e for e in events if e.get("ref") == "layout"][0]["ok"] is True
    finally:
        link.stop()
