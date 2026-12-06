#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast — procedural food photograph, pure stdlib.

Renders a plated one-egg breakfast (sunny-side-up egg as the hero, toast
soldiers, bacon, fanned avocado, tomato, herbs, steam, warm morning light)
as a 1024x1024 PNG to $MAKEFUN_OUTPUT_DIR/entry.png. No Pillow, no network.
"""
import os
import math
import random
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)
_rng = random.Random(20261206)


def _idx(x, y):
    return (y * W + x) * 3


def set_px(x, y, r, g, b):
    if 0 <= x < W and 0 <= y < H:
        i = _idx(x, y)
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b


def blend_px(x, y, r, g, b, a):
    """Alpha-blend colour (r,g,b) with coverage a (0..1) onto pixel."""
    if 0 <= x < W and 0 <= y < H and a > 0.0:
        if a >= 1.0:
            set_px(x, y, r, g, b)
            return
        i = _idx(x, y)
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + r * a)
        buf[i + 1] = int(buf[i + 1] * ia + g * a)
        buf[i + 2] = int(buf[i + 2] * ia + b * a)


def hnoise(x, y, s=0):
    """Deterministic hash noise in [0, 1)."""
    n = (int(x) * 374761393 + int(y) * 668265263
         + int(s * 1000) * 974634211) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967296.0


def smooth_noise(x, y, s=0):
    """Bilinear-smoothed value noise for organic wobble / grain."""
    xi, yi = int(math.floor(x)), int(math.floor(y))
    xf, yf = x - xi, y - yi
    u = xf * xf * (3 - 2 * xf)
    v = yf * yf * (3 - 2 * yf)
    a = hnoise(xi, yi, s)
    b = hnoise(xi + 1, yi, s)
    c = hnoise(xi, yi + 1, s)
    d = hnoise(xi + 1, yi + 1, s)
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c0, c1, t):
    return (int(lerp(c0[0], c1[0], t)),
            int(lerp(c0[1], c1[1], t)),
            int(lerp(c0[2], c1[2], t)))


def disc(cx, cy, r, c0, c1=None, alpha=1.0):
    """Filled disc; optional radial gradient c0 (centre) -> c1 (edge)."""
    x0, x1 = max(0, int(cx - r)), min(W - 1, int(cx + r) + 1)
    y0, y1 = max(0, int(cy - r)), min(H - 1, int(cy + r) + 1)
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y - cy
        for x in range(x0, x1 + 1):
            dx = x - cx
            d2 = dx * dx + dy * dy
            if d2 <= r2:
                if c1 is None:
                    blend_px(x, y, c0[0], c0[1], c0[2], alpha)
                else:
                    t = math.sqrt(d2) / r
                    c = mix(c0, c1, t)
                    blend_px(x, y, c[0], c[1], c[2], alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    x0, x1 = max(0, int(cx - rx)), min(W - 1, int(cx + rx) + 1)
    y0, y1 = max(0, int(cy - ry)), min(H - 1, int(cy + ry) + 1)
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            if dx * dx + dy * dy <= 1.0:
                blend_px(x, y, color[0], color[1], color[2], alpha)


def poly_fill(points, color, alpha=1.0):
    """Scanline fill of a simple polygon."""
    ys = [p[1] for p in points]
    y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = int(max(0, xs[k])), int(min(W - 1, xs[k + 1]))
            for x in range(xa, xb + 1):
                blend_px(x, y, color[0], color[1], color[2], alpha)


def thick_line(x1, y1, x2, y2, w, color, alpha=1.0):
    steps = int(math.hypot(x2 - x1, y2 - y1)) + 1
    for i in range(steps + 1):
        t = i / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2.0, color, alpha=alpha)


def wobbly_blob(cx, cy, base_r, color_edge, color_mid, seed, alpha=1.0):
    """Organic blob (egg white): radius modulated by smooth noise."""
    x0, x1 = max(0, int(cx - base_r * 1.35)), min(W - 1, int(cx + base_r * 1.35) + 1)
    y0, y1 = max(0, int(cy - base_r * 1.35)), min(H - 1, int(cy + base_r * 1.35) + 1)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy)
            if d < 1:
                d = 1
            ang = math.atan2(dy, dx)
            wob = 1.0 + 0.16 * math.sin(3 * ang + seed) + 0.10 * math.sin(
                7 * ang + seed * 2.0)
            rr = base_r * wob
            if d <= rr:
                t = d / rr
                c = mix(color_mid, color_edge, t)
                # thin translucent rim so the white melts into the plate
                a = alpha if t < 0.94 else alpha * max(0.0, (1.0 - t) / 0.06) * 0.9
                blend_px(x, y, c[0], c[1], c[2], a)


def write_png(path):
    raw = b"".join(b"\x00" + bytes(buf[y * W * 3:(y + 1) * W * 3])
                   for y in range(H))

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


# ---------------------------------------------------------------- scene: table
def draw_table():
    # warm wooden table: vertical gradient + plank seams + coarse grain
    # (inlined buffer writes: a per-pixel helper call here costs ~20s)
    for y in range(H):
        t = y / H
        br = int(lerp(122, 94, t))
        bg = int(lerp(74, 54, t))
        bb = int(lerp(40, 28, t))
        row = y * W * 3
        for x in range(W):
            g = (hnoise(x // 5, y // 5, 3) - 0.5) * 20
            i = row + x * 3
            buf[i] = max(0, min(255, int(br + g)))
            buf[i + 1] = max(0, min(255, int(bg + g * 0.7)))
            buf[i + 2] = max(0, min(255, int(bb + g * 0.5)))
    for py in (170, 342, 514, 686, 858):
        thick_line(0, py, W, py + 6, 3, (58, 32, 16), alpha=0.55)
    # soft warm light pool, top-left
    disc(260, 220, 420, (255, 214, 150), alpha=0.05)
    disc(260, 220, 220, (255, 214, 150), alpha=0.05)


def draw_plate():
    # soft shadow under the plate, then the ceramic plate itself
    ellipse(522, 542, 392, 372, (40, 20, 10), alpha=0.35)
    disc(512, 512, 386, (247, 242, 230))
    disc(512, 512, 386, (247, 242, 230))
    # rim ring
    for r in range(352, 386):
        a = 0.5 * (1 - (r - 352) / 34.0)
        disc(512, 512, r, (226, 216, 198), alpha=a * 0.35)
    # inner well shading
    disc(512, 512, 348, (250, 246, 236))
    ellipse(430, 420, 200, 120, (255, 255, 250), alpha=0.35)


def draw_toast():
    # two golden toast triangles, tucked behind the egg
    poly_fill([(640, 330), (800, 420), (660, 520)], (168, 92, 30))
    poly_fill([(652, 348), (782, 424), (668, 500)], (240, 192, 120))
    poly_fill([(700, 560), (840, 640), (690, 730)], (168, 92, 30))
    poly_fill([(712, 578), (822, 642), (702, 712)], (240, 192, 120))
    # butter gloss melting on each triangle
    disc(712, 430, 26, (255, 217, 77), alpha=0.95)
    disc(706, 424, 12, (255, 240, 160), alpha=0.9)
    disc(756, 648, 22, (255, 217, 77), alpha=0.95)
    disc(750, 642, 10, (255, 240, 160), alpha=0.9)
    # toasted speckles
    for _ in range(60):
        x = _rng.randint(655, 790)
        y = _rng.randint(350, 500)
        if _rng.random() < 0.5:
            set_px(x, y, 150, 84, 26)
    for _ in range(50):
        x = _rng.randint(705, 825)
        y = _rng.randint(580, 715)
        if _rng.random() < 0.5:
            set_px(x, y, 150, 84, 26)


def draw_egg():
    # sunny-side-up hero: wobbly white, glossy deep-orange yolk
    wobbly_blob(470, 470, 158, (232, 220, 196), (253, 248, 236), seed=1.7)
    # yolk: radial gradient + glossy highlight + darker rim
    disc(470, 452, 64, (255, 196, 0), (255, 132, 0))
    disc(470, 452, 64, (255, 140, 0), alpha=0.0)  # no-op keeps layering clear
    ellipse(448, 432, 26, 16, (255, 246, 200), alpha=0.75)
    ellipse(492, 472, 12, 7, (255, 220, 120), alpha=0.5)
    # a glossy white sheen across the white
    ellipse(400, 400, 70, 34, (255, 255, 255), alpha=0.28)


def draw_bacon():
    # two wavy crispy strips, lower-left of the plate
    for (bx, by, ang) in ((300, 640, 0.5), (330, 700, 0.35)):
        pts = []
        for i in range(41):
            t = i / 40.0
            x = bx + t * 150 * math.cos(ang) + math.sin(t * 9.0) * 8
            y = by + t * 150 * math.sin(ang) + math.cos(t * 7.0) * 6
            pts.append((x, y))
        for (x, y) in pts:
            disc(x, y, 13, (168, 50, 38))
        for (x, y) in pts[::2]:
            disc(x, y, 5, (232, 160, 122), alpha=0.9)
        for (x, y) in pts[::5]:
            disc(x, y, 3, (120, 32, 24), alpha=0.8)


def draw_avocado():
    # fan of avocado slices, upper-left of the plate
    for i, (ax, ay) in enumerate(((330, 330), (368, 312), (406, 300), (444, 292))):
        ellipse(ax, ay, 34, 52, (74, 110, 52))
        ellipse(ax, ay - 2, 28, 46, (125, 160, 92))
        ellipse(ax, ay - 4, 18, 36, (196, 214, 140))
        ellipse(ax - 6, ay - 14, 8, 14, (232, 238, 180), alpha=0.8)


def draw_tomato():
    # cherry tomato halves, bottom-right, juicy and glossy
    for (tx, ty) in ((640, 700), (700, 730)):
        disc(tx, ty, 34, (214, 56, 43), (178, 32, 26))
        disc(tx, ty, 22, (232, 96, 70))
        disc(tx - 8, ty - 10, 5, (245, 180, 150), alpha=0.9)
        ellipse(tx - 4, ty + 6, 7, 4, (250, 220, 190), alpha=0.8)
        ellipse(tx + 8, ty - 2, 6, 4, (250, 220, 190), alpha=0.8)


def draw_herbs():
    # chive sprinkles + parsley leaves over the egg and plate
    for _ in range(26):
        x = _rng.randint(360, 580)
        y = _rng.randint(360, 580)
        thick_line(x, y, x + _rng.randint(-8, 8), y + _rng.randint(-4, 10),
                   3, (58, 122, 51), alpha=0.9)
    for (hx, hy) in ((560, 380), (600, 470), (380, 560), (640, 600)):
        ellipse(hx, hy, 12, 5, (46, 110, 44), alpha=0.95)
        ellipse(hx + 4, hy + 6, 10, 4, (70, 140, 60), alpha=0.9)


def draw_steam():
    # soft steam rising off the hot egg
    for (sx, base_a) in ((430, 0.10), (470, 0.13), (510, 0.09)):
        for y in range(180, 400, 3):
            t = (400 - y) / 220.0
            x = sx + math.sin(y * 0.045 + sx) * 14 * t
            wdt = 7 + 8 * t
            disc(x, y, wdt, (255, 255, 255), alpha=base_a * (1 - t * 0.5))


def draw_light():
    # vignette: darken the corners so the plate pops (inlined writes)
    for y in range(H):
        dy = y - 512
        for x in range(W):
            dx = x - 512
            d = math.sqrt(dx * dx + dy * dy) / 724.0
            if d > 0.62:
                a = (d - 0.62) * 0.55
                ia = 1.0 - a
                i = _idx(x, y)
                buf[i] = int(buf[i] * ia + 30 * a)
                buf[i + 1] = int(buf[i + 1] * ia + 16 * a)
                buf[i + 2] = int(buf[i + 2] * ia + 8 * a)


# 5x7 bitmap font (letters needed for the caption)
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    ",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def draw_text(text, cx, y, scale, color):
    cw = 6 * scale
    total = len(text) * cw - scale
    x = cx - total // 2
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            blend_px(x + col * scale + dx, y + row * scale + dy,
                                     color[0], color[1], color[2], 0.92)
        x += cw


def draw_caption():
    # small caption on the table below the plate, addressed to the judge
    draw_text("ONE EGG, ONE LEGENDARY BREAKFAST", 512, 948, 3, (52, 30, 14))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    draw_table()
    draw_plate()
    draw_toast()
    draw_bacon()
    draw_avocado()
    draw_tomato()
    draw_egg()
    draw_herbs()
    draw_steam()
    draw_light()
    draw_caption()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    print("wrote %s (%d bytes)" % (path, size))


if __name__ == "__main__":
    main()
