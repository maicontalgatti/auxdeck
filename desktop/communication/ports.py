"""Descoberta de portas COM: USB (ponte serial do DevKit) e Bluetooth SPP."""

from __future__ import annotations

import re
from dataclasses import dataclass

from serial.tools import list_ports

# VID:PID das pontes USB-serial usadas em DevKits ESP32
USB_BRIDGES = {
    (0x10C4, 0xEA60): "CP210x",
    (0x1A86, 0x55D4): "CH9102",
    (0x1A86, 0x7523): "CH340",
    (0x0403, 0x6001): "FT232",
    (0x303A, 0x1001): "ESP32 USB-JTAG",
}

# Ex.: BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0002\7&2F4C1A&0&A0B1C2D3E4F5_C00000000
_BT_RE = re.compile(r"&([0-9A-F]{12})_[0-9A-F]+$", re.IGNORECASE)


@dataclass(frozen=True)
class PortInfo:
    device: str           # "COM7"
    kind: str             # "usb" | "bluetooth" | "other"
    description: str
    bt_address: str | None = None   # MAC do dispositivo remoto (porta de saída)
    likely_esp32: bool = False

    @property
    def label(self) -> str:
        extra = f" [{self.bt_address}]" if self.bt_address else ""
        star = " ★" if self.likely_esp32 else ""
        return f"{self.device} — {self.description}{extra}{star}"


def classify(device: str, description: str, hwid: str, vid: int | None, pid: int | None) -> PortInfo:
    if hwid.upper().startswith("BTHENUM"):
        m = _BT_RE.search(hwid)
        addr = m.group(1).upper() if m else None
        # No Windows cada pareamento SPP cria 2 portas: "saída" (tem o MAC do
        # dispositivo) e "entrada" (MAC zerado). Só a de saída serve para conectar.
        if addr == "000000000000":
            return PortInfo(device, "bluetooth", "Bluetooth (entrada — não usar)", None, False)
        mac = ":".join(addr[i:i + 2] for i in range(0, 12, 2)) if addr else None
        return PortInfo(device, "bluetooth", "Bluetooth SPP (saída)", mac, mac is not None)
    if vid is not None and pid is not None:
        bridge = USB_BRIDGES.get((vid, pid))
        if bridge:
            return PortInfo(device, "usb", f"USB {bridge}", None, True)
        return PortInfo(device, "usb", description or "USB serial", None, False)
    return PortInfo(device, "other", description or device, None, False)


def bt_device_name(mac: str) -> str | None:
    """Nome do dispositivo pareado, lido do registro (leitura em HKLM não exige admin)."""
    try:
        import winreg

        key = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices" + "\\" + mac.replace(":", "").lower()
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
            raw, _ = winreg.QueryValueEx(k, "Name")
        if isinstance(raw, bytes):
            return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        return str(raw)
    except Exception:
        return None


ESP32_BT_PREFIX = ("AuxDeck", "ESP32-Companion")  # nome atual e o dos firmwares até a 0.7.x


def list_device_ports() -> list[PortInfo]:
    result = []
    for p in list_ports.comports():
        info = classify(p.device, p.description or "", p.hwid or "", p.vid, p.pid)
        if info.kind == "bluetooth" and info.bt_address:
            name = bt_device_name(info.bt_address)
            if name:
                info = PortInfo(info.device, info.kind, f"Bluetooth SPP — {name}", info.bt_address,
                                name.startswith(ESP32_BT_PREFIX))
        result.append(info)

    def _num(info: PortInfo) -> int:
        m = re.search(r"(\d+)$", info.device)
        return int(m.group(1)) if m else 0

    result.sort(key=lambda i: (not i.likely_esp32, i.kind != "bluetooth", _num(i)))
    return result
