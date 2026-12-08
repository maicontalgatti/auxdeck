"""Preparação das capas para o ESP32.

* recorta ao centro (capa quadrada), redimensiona para o tamanho do widget;
* JPEG **baseline** (o decodificador TJpgDec do ESP32 não aceita progressivo),
  4:2:0, sem metadados;
* reduz a qualidade até caber em ``max_bytes``;
* ``artwork_id`` = 32 bits do SHA-1 do JPEG gerado: muda se a capa ou o
  tamanho mudam, e é o que o ESP32 usa para decidir se precisa pedir a imagem.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps

from desktop.communication.protocol import IMG_MAX_SIZE


@dataclass(frozen=True)
class PreparedArtwork:
    art_id: int
    jpeg: bytes
    width: int
    height: int
    quality: int


def prepare_artwork(data: bytes, size: tuple[int, int] = (140, 140),
                    max_bytes: int = 16 * 1024, quality: int = 85) -> PreparedArtwork:
    if max_bytes > IMG_MAX_SIZE:
        raise ValueError("max_bytes acima do limite do firmware")
    img = Image.open(io.BytesIO(data))
    img.load()
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (0, 0, 0))
        bg.paste(rgba, mask=rgba.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    img = ImageOps.fit(img, size, Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    q = quality
    while True:
        out = io.BytesIO()
        img.save(out, "JPEG", quality=q, optimize=True, progressive=False, subsampling=2)
        jpeg = out.getvalue()
        if len(jpeg) <= max_bytes or q <= 30:
            break
        q -= 10
    if len(jpeg) > max_bytes:
        raise ValueError(f"capa não coube em {max_bytes} B")
    art_id = int.from_bytes(hashlib.sha1(jpeg).digest()[:4], "big") or 1
    return PreparedArtwork(art_id, jpeg, size[0], size[1], q)
