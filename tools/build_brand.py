"""Turn the supplied logo artwork into app assets, and synthesise the chime.

    python tools/build_brand.py

Reads the attached artwork (``.cloud-attachments/*.webp``), keys the white
background out, trims it to its content box and writes:

    cbnload/assets/logo.png   (512 px, transparent)
    cbnload/assets/logo.ico   (multi-size Windows icon)
    cbnload/assets/complete.wav  (short two-note chime)
"""
from __future__ import annotations

import math
import os
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "cbnload" / "assets"


def find_source() -> Path:
    attachments = sorted((ROOT / ".cloud-attachments").glob("*.webp"))
    attachments += sorted((ROOT / ".cloud-attachments").glob("*.png"))
    if not attachments:
        raise SystemExit("no attachment image found in .cloud-attachments")
    return attachments[0]


def build_logo() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication, QImage, QImageReader
    from PySide6.QtCore import Qt

    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841

    reader = QImageReader(str(find_source()))
    reader.setAutoTransform(True)
    source = reader.read()
    if source.isNull():
        raise SystemExit(f"could not read {find_source()}")

    image = source.convertToFormat(QImage.Format_ARGB32)
    width, height = image.width(), image.height()

    # Key the flat white studio background out, keeping a soft edge so the
    # gradient tips of the mark do not get chewed.
    for y in range(height):
        for x in range(width):
            pixel = image.pixel(x, y)
            blue = pixel & 0xFF
            green = (pixel >> 8) & 0xFF
            red = (pixel >> 16) & 0xFF
            lowest = min(red, green, blue)
            if lowest >= 244:
                alpha = 0
            elif lowest >= 226:
                alpha = int((244 - lowest) / 18.0 * 255)
            else:
                alpha = 255
            if alpha != 255:
                if alpha > 0:
                    # Un-mix the white studio backdrop out of the edge pixels so
                    # the mark has no pale halo once it sits on a dark window.
                    ratio = alpha / 255.0
                    red = max(0, min(255, int((red - 255 * (1 - ratio)) / ratio)))
                    green = max(0, min(255, int((green - 255 * (1 - ratio)) / ratio)))
                    blue = max(0, min(255, int((blue - 255 * (1 - ratio)) / ratio)))
                image.setPixel(x, y, (alpha << 24) | (red << 16) | (green << 8) | blue)

    # Trim the transparent margin so the mark fills its box on every surface.
    left, top, right, bottom = width, height, -1, -1
    for y in range(height):
        for x in range(width):
            if ((image.pixel(x, y) >> 24) & 0xFF) > 40:
                left = min(left, x)
                right = max(right, x)
                top = min(top, y)
                bottom = max(bottom, y)
    if right > left and bottom > top:
        image = image.copy(left, top, right - left + 1, bottom - top + 1)

    side = max(image.width(), image.height())
    canvas = QImage(side, side, QImage.Format_ARGB32)
    canvas.fill(Qt.transparent)
    from PySide6.QtGui import QPainter
    painter = QPainter(canvas)
    painter.drawImage((side - image.width()) // 2, (side - image.height()) // 2, image)
    painter.end()

    for size in (512, 256, 128, 64, 32, 16):
        scaled = canvas.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if size == 512:
            scaled.save(str(ASSETS / "logo.png"), "PNG")
        scaled.save(str(ASSETS / f"_logo{size}.png"), "PNG")

    ico_ok = canvas.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
        str(ASSETS / "logo.ico"), "ICO")
    if not ico_ok:
        print("ICO writer unavailable — keeping PNG only")
    for size in (256, 128, 64, 32, 16):
        leftover = ASSETS / f"_logo{size}.png"
        if leftover.exists():
            leftover.unlink()
    print(f"logo written from {find_source().name}")


def build_chime() -> None:
    """Two rising bell notes, short decay, mono 22.05 kHz."""
    rate = 22050
    duration = 0.62
    frames = int(rate * duration)
    samples = []
    for index in range(frames):
        t = index / rate
        value = 0.0
        for start, freq, gain in ((0.0, 1046.5, 0.55), (0.13, 1568.0, 0.45)):
            if t >= start:
                local = t - start
                envelope = math.exp(-local * 6.4) * min(1.0, local * 90)
                value += gain * envelope * math.sin(2 * math.pi * freq * local)
        value += 0.06 * math.exp(-t * 8) * math.sin(2 * math.pi * 523.25 * t)
        samples.append(int(max(-1.0, min(1.0, value)) * 32000))

    with wave.open(str(ASSETS / "complete.wav"), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    print("chime written · cbnload/assets/complete.wav")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    build_logo()
    build_chime()
