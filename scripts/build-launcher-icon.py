"""Genera PNG transparente e ICO multi-tamaño a partir del arte del lanzador."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "apps" / "launcher" / "assets"
SOURCE_CANDIDATES = [
    ASSETS / "bolsa-launcher-source.jpg",
    ASSETS / "bolsa-launcher-source.png",
    Path(sys.argv[1]) if len(sys.argv) > 1 else None,
]
PNG_OUT = ASSETS / "bolsa-launcher.png"
ICO_OUT = ASSETS / "bolsa-launcher.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def _source() -> Path:
    for candidate in SOURCE_CANDIDATES:
        if candidate is not None and candidate.exists():
            return candidate
    raise SystemExit("No se encontró el arte fuente del icono.")


def _knockout_navy(image: QImage) -> QImage:
    img = image.convertToFormat(QImage.Format.Format_ARGB32)
    width, height = img.width(), img.height()
    for y in range(height):
        for x in range(width):
            color = img.pixelColor(x, y)
            dark = color.red() < 38 and color.green() < 48 and color.blue() < 62
            near = color.red() < 52 and color.green() < 64 and color.blue() < 82
            if dark:
                color.setAlpha(0)
                img.setPixelColor(x, y, color)
            elif near:
                fade = max(color.red(), color.green(), color.blue())
                color.setAlpha(max(0, min(255, int((fade - 28) * 8))))
                img.setPixelColor(x, y, color)
    return img


def _png_bytes(image: QImage) -> bytes:
    payload = QByteArray()
    buffer = QBuffer(payload)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(payload)


def _write_ico(path: Path, images: list[tuple[int, bytes]]) -> None:
    count = len(images)
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, data in images:
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        blobs += data
        offset += len(data)
    path.write_bytes(struct.pack("<HHH", 0, 1, count) + entries + blobs)


def main() -> int:
    app = QApplication.instance() or QApplication([])
    del app
    ASSETS.mkdir(parents=True, exist_ok=True)
    source = QImage(str(_source()))
    if source.isNull():
        raise SystemExit("No se pudo leer el arte fuente.")
    keyed = _knockout_navy(source)
    keyed.save(str(PNG_OUT), "PNG")
    packed: list[tuple[int, bytes]] = []
    for size in SIZES:
        canvas = QImage(size, size, QImage.Format.Format_ARGB32)
        canvas.fill(QColor(0, 0, 0, 0))
        scaled = keyed.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter = QPainter(canvas)
        painter.drawImage((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
        painter.end()
        packed.append((size, _png_bytes(canvas)))
    _write_ico(ICO_OUT, packed)
    print(f"PNG {PNG_OUT}")
    print(f"ICO {ICO_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
