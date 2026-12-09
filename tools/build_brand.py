"""Render the brand assets and synthesise the chime.

    python tools/build_brand.py

Writes:

    cbnload/assets/logo.png        (brand tile, 1024 px)
    cbnload/assets/logo_idle.png   (idle state)
    cbnload/assets/logo_busy.png   (progress-ring state)
    cbnload/assets/logo.ico        (multi-size Windows icon)
    cbnload/assets/complete.wav    (short two-note chime)
    cbnload/assets/all_done.wav    (longer three-note “everything is done” chime)

The mark itself lives in ``tools/make_logo.py`` — edit it there.
"""
from __future__ import annotations

import math
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "cbnload" / "assets"


def build_logo() -> None:
    """The mark is drawn in code (tools/make_logo.py), so just run the renderer."""
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import make_logo

    if make_logo.main() != 0:
        raise SystemExit("logo render failed")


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


def build_done_chime() -> None:
    """Three rising notes with a long tail — clearly not the single-file chime."""
    rate = 22050
    duration = 1.35
    frames = int(rate * duration)
    samples = []
    for index in range(frames):
        t = index / rate
        value = 0.0
        for start, freq, gain in ((0.0, 784.0, 0.42), (0.18, 1046.5, 0.40),
                                  (0.38, 1568.0, 0.42)):
            if t >= start:
                local = t - start
                envelope = math.exp(-local * 3.6) * min(1.0, local * 80)
                value += gain * envelope * math.sin(2 * math.pi * freq * local)
                # A soft octave above gives it a bell-like body.
                value += 0.16 * gain * envelope * math.sin(4 * math.pi * freq * local)
        samples.append(int(max(-1.0, min(1.0, value)) * 30000))

    with wave.open(str(ASSETS / "all_done.wav"), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    print("done chime written · cbnload/assets/all_done.wav")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    build_logo()
    build_chime()
    build_done_chime()
