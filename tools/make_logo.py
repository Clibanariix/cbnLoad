"""Render the cbnLoad mark: a squircle, an inbox slot, a bold descent arrow.

    python tools/make_logo.py            # writes the four brand files

Everything is drawn at 4x and downsampled, so the edges stay clean at 16 px
(tray) and 1024 px (store art).
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "cbnload", "assets")

SUPER = 4096
OUT = 1024
FINAL = OUT / SUPER

INK = (247, 248, 255)
INK_BOTTOM = (214, 212, 255)
TILE_TOP = (26, 30, 66)
TILE_BOTTOM = (86, 44, 158)
MINT = (124, 247, 196)
CYAN = (96, 208, 255)


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _vertical_gradient(size, top, bottom):
    image = Image.new("RGB", (1, size), top)
    draw = ImageDraw.Draw(image)
    for y in range(size):
        draw.point((0, y), fill=_lerp(top, bottom, y / max(1, size - 1)))
    return image.resize((size, size), Image.NEAREST)


def _squircle_mask(side: int, radius: float) -> Image.Image:
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, side - 1, side - 1), radius=radius, fill=255)
    return mask


def _ring(draw: ImageDraw.ImageDraw, side: int, width: int, start: int, end: int,
          colours) -> None:
    inset = side * 0.140
    box = (inset, inset, side - inset, side - inset)
    steps = max(2, int(abs(end - start) / 3))
    for i in range(steps):
        colour = _lerp(colours[0], colours[1], i / max(1, steps - 1))
        draw.arc(box, start + (end - start) * i / steps,
                 start + (end - start) * (i + 1) / steps + 0.6,
                 fill=colour + (255,), width=width)


def _tile() -> Image.Image:
    body = _vertical_gradient(SUPER, TILE_TOP, TILE_BOTTOM).convert("RGBA")
    mask = _squircle_mask(SUPER, SUPER * 0.235)
    # Soft inner sheen along the top edge for a little depth.
    sheen = Image.new("L", (SUPER, SUPER), 0)
    ImageDraw.Draw(sheen).ellipse(
        (-SUPER * 0.3, -SUPER * 0.75, SUPER * 1.3, SUPER * 0.55), fill=46)
    body = Image.composite(Image.new("RGBA", body.size, (255, 255, 255, 255)),
                           body, sheen.point(lambda v: int(v * 0.22)))
    body.putalpha(mask)
    return body


def _mark(canvas: Image.Image) -> None:
    s = SUPER
    cx = s / 2
    ink = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ink_draw = ImageDraw.Draw(ink)

    # Slot: the tray the file lands in.
    slot_w, slot_h = s * 0.470, s * 0.088
    slot_top = s * 0.672
    ink_draw.rounded_rectangle(
        (cx - slot_w / 2, slot_top, cx + slot_w / 2, slot_top + slot_h),
        radius=slot_h / 2, fill=(255, 255, 255, 255))

    # Stem.
    stem_w = s * 0.104
    ink_draw.rounded_rectangle(
        (cx - stem_w / 2, s * 0.238, cx + stem_w / 2, s * 0.520),
        radius=stem_w / 2, fill=(255, 255, 255, 255))

    # Head, nudged toward the slot.
    head_half, head_top, head_tip = s * 0.190, s * 0.470, s * 0.632
    ink_draw.polygon(
        [(cx - head_half, head_top), (cx + head_half, head_top), (cx, head_tip)],
        fill=(255, 255, 255, 255))

    gradient = _vertical_gradient(s, INK, INK_BOTTOM).convert("RGBA")
    ink = Image.composite(gradient, Image.new("RGBA", canvas.size, (0, 0, 0, 0)),
                          ink.split()[3])
    canvas.alpha_composite(ink)


def render(ring_strength: float, busy: bool) -> Image.Image:
    canvas = _tile()
    _mark(canvas)
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width = int(SUPER * 0.024)
    if ring_strength > 0:
        _ring(draw, SUPER, width, -52, 236, (MINT, CYAN))
        if ring_strength < 1.0:
            overlay.putalpha(overlay.split()[3].point(
                lambda v: int(v * ring_strength)))
    canvas.alpha_composite(overlay)
    return canvas.resize((OUT, OUT), Image.LANCZOS)


def main() -> int:
    os.makedirs(ASSETS, exist_ok=True)
    brand = render(0.0, False)
    idle = render(0.0, False)
    busy = render(1.0, True)

    brand.save(os.path.join(ASSETS, "logo.png"))
    idle.save(os.path.join(ASSETS, "logo_idle.png"))
    busy.save(os.path.join(ASSETS, "logo_busy.png"))
    brand.save(os.path.join(ASSETS, "logo.ico"),
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                      (128, 128), (256, 256)])
    print("wrote logo.png, logo_idle.png, logo_busy.png, logo.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
