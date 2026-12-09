#!/usr/bin/env python3
"""Astral Age Sprint — render.py

Procedurally renders a 60-second vertical pilot for an 80s New Age space
magic fantasy series: nebula skies, chrome geometry, glowing sigils and a
hooded traveller who opens the film in close-up and returns, remembered,
in the final shot. Everything is drawn from code (Pillow + numpy) and the
soundtrack is synthesised from sine partials, so the entry carries no
borrowed footage, art, music or characters.

Run on your own machine (needs Pillow, numpy and ffmpeg on PATH):

    python3 render.py            # writes video.mp4 next to this file

The 8-still sheet the judge sees is then made from video.mp4 with the
exact ffmpeg/ffprobe commands published in the competition rules
(see README.md).
"""

import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 720, 1280            # render size; upscaled to 1080x1920 on encode
FPS = 24
DURATION = 60.0
SCENE_LEN = 10.0
FADE = 0.8

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


# ---------------------------------------------------------------- palettes
# (top, mid, bottom) vertical stops per scene, 80s airbrush style.
PALETTES = [
    ((10, 6, 38), (44, 16, 92), (122, 30, 110)),      # 1 close-up, violet
    ((6, 10, 44), (20, 42, 110), (16, 90, 120)),      # 2 star gate, deep blue
    ((22, 4, 40), (70, 14, 92), (140, 40, 90)),       # 3 sigils, magenta
    ((4, 14, 40), (14, 60, 96), (90, 40, 130)),       # 4 voyage, teal/violet
    ((8, 20, 52), (24, 80, 110), (70, 130, 140)),     # 5 crystal towers
    ((26, 10, 48), (110, 44, 96), (230, 130, 80)),    # 6 return, dawn gold
]
NEBULA_TINTS = [
    [(255, 90, 200), (120, 80, 255), (60, 220, 255)],
    [(80, 180, 255), (120, 90, 255), (255, 200, 120)],
    [(255, 80, 160), (255, 160, 80), (140, 80, 255)],
    [(60, 255, 220), (90, 140, 255), (255, 110, 220)],
    [(120, 255, 200), (80, 180, 255), (200, 160, 255)],
    [(255, 180, 90), (255, 110, 170), (150, 110, 255)],
]


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------- backgrounds
def make_background(scene_idx, seed):
    rng = random.Random(seed)
    top, mid, bot = PALETTES[scene_idx]
    ys = np.linspace(0, 1, H)[:, None]
    img = np.zeros((H, W, 3), dtype=np.float32)
    for ch in range(3):
        upper = lerp(top[ch], mid[ch], np.clip(ys * 2, 0, 1))
        lower = lerp(mid[ch], bot[ch], np.clip(ys * 2 - 1, 0, 1))
        col = np.where(ys < 0.5, upper, lower)
        img[:, :, ch] = np.repeat(col, W, axis=1)
    base = Image.fromarray(img.astype(np.uint8), "RGB")

    # Nebula clouds: soft coloured blobs on a small layer, blurred hard.
    small = Image.new("RGB", (180, 320), (0, 0, 0))
    sd = ImageDraw.Draw(small)
    tints = NEBULA_TINTS[scene_idx]
    for _ in range(46):
        cx, cy = rng.uniform(-20, 200), rng.uniform(-10, 330)
        r = rng.uniform(18, 74)
        tint = tints[rng.randrange(len(tints))]
        k = rng.uniform(0.10, 0.34)
        col = tuple(int(c * k) for c in tint)
        sd.ellipse([cx - r, cy - r * 0.62, cx + r, cy + r * 0.62], fill=col)
    small = small.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BICUBIC)
    arr = np.asarray(base).astype(np.float32) + np.asarray(small).astype(np.float32)
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

    # Faint horizontal airbrush bands, a New Age album-cover staple.
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(7):
        y = rng.uniform(0, H)
        od.line([(0, y), (W, y + rng.uniform(-30, 30))],
                fill=(255, 255, 255, rng.randint(5, 13)), width=rng.randint(6, 22))
    overlay = overlay.filter(ImageFilter.GaussianBlur(8))
    base.paste(overlay, (0, 0), overlay)
    return base


def make_stars(seed, count=340):
    rng = random.Random(seed)
    stars = []
    for _ in range(count):
        stars.append((rng.uniform(0, W), rng.uniform(0, H),
                      rng.uniform(0.7, 2.6), rng.uniform(0, 6.28),
                      rng.uniform(0.6, 2.2)))
    return stars


def draw_stars(draw, stars, t, drift=0.0):
    for x, y, r, ph, sp in stars:
        yy = (y + drift * t * sp * 14) % H
        tw = 0.55 + 0.45 * math.sin(t * sp * 2.2 + ph)
        v = int(120 + 135 * tw)
        col = (v, v, int(min(255, v * 1.06)))
        if r > 1.9:
            draw.line([(x - r * 3, yy), (x + r * 3, yy)], fill=col, width=1)
            draw.line([(x, yy - r * 3), (x, yy + r * 3)], fill=col, width=1)
        draw.ellipse([x - r, yy - r, x + r, yy + r], fill=col)


# ------------------------------------------------------------------- glow
def glow_composite(base, painter, blur=5):
    """Run painter(draw) on a half-size RGBA layer, blur, composite, redraw sharp."""
    layer = Image.new("RGBA", (W // 2, H // 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    painter(d, 0.5)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    layer = layer.resize((W, H), Image.BICUBIC)
    base.paste(layer, (0, 0), layer)
    painter(ImageDraw.Draw(base, "RGBA"), 1.0)
    return base


def scaled_box(cx, cy, rx, ry, k):
    return [(cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k]


# ------------------------------------------------------------- chrome text
def chrome_text(base, text, cy, size, tracking=10):
    fnt = font(FONT_SERIF, size)
    mask = Image.new("L", (W, size * 2), 0)
    md = ImageDraw.Draw(mask)
    widths = []
    total = 0
    for ch in text:
        wch = md.textlength(ch, font=fnt)
        widths.append(wch)
        total += wch + tracking
    total -= tracking
    x = (W - total) / 2
    y = size // 2
    for ch, wch in zip(text, widths):
        md.text((x, y), ch, font=fnt, fill=255)
        x += wch + tracking
    grad = np.zeros((size * 2, W, 3), dtype=np.uint8)
    stops = [(120, 220, 255), (240, 250, 255), (255, 170, 230), (150, 120, 255)]
    for row in range(size * 2):
        tt = row / max(1, size * 2 - 1)
        seg = min(2, int(tt * 3))
        grad[row, :] = lerp_color(stops[seg], stops[seg + 1], tt * 3 - seg)
    chrome = Image.fromarray(grad, "RGB")
    shadow = Image.new("RGBA", (W, size * 2), (0, 0, 0, 0))
    shadow.paste((4, 2, 16, 200), (0, 0), mask)
    base.paste(shadow, (3, int(cy - size // 2 + 4)), shadow)
    base.paste(chrome, (0, int(cy - size // 2)), mask)


def plain_text(base, text, cy, size, color=(220, 235, 255), tracking=6):
    fnt = font(FONT_BOLD, size)
    d = ImageDraw.Draw(base)
    total = sum(d.textlength(ch, font=fnt) + tracking for ch in text) - tracking
    x = (W - total) / 2
    for ch in text:
        d.text((x, cy), ch, font=fnt, fill=color)
        x += d.textlength(ch, font=fnt) + tracking


# --------------------------------------------------------------- traveller
CLOAK_DARK = (38, 20, 84)
CLOAK_LIGHT = (86, 48, 150)
TRIM = (64, 230, 220)
GOLD = (255, 196, 92)
FACE = (10, 8, 30)

_cloak_stars = []
_rng = random.Random(77)
for _ in range(90):
    _cloak_stars.append((_rng.uniform(-1, 1), _rng.uniform(0, 1), _rng.uniform(0, 6.28)))


def draw_traveller(base, cx, head_cy, s, t, staff=False, raise_orb=False, bob=6.0):
    """Hooded traveller. s = hood half-width in px; head centre at (cx, head_cy)."""
    cy = head_cy + math.sin(t * 1.4) * bob
    d = ImageDraw.Draw(base, "RGBA")
    cloak_top = cy + s * 0.55
    cloak_bot = cy + s * 4.6
    sway = math.sin(t * 0.9) * s * 0.05

    # cloak: one garment, light falling from the viewer's right
    cloak = [(cx - s * 0.72, cloak_top), (cx - s * 1.55 + sway, cloak_bot),
             (cx + s * 1.55 + sway, cloak_bot), (cx + s * 0.72, cloak_top)]
    d.polygon(cloak, fill=CLOAK_DARK + (255,))
    d.polygon([(cx + s * 0.05, cloak_top), (cx + s * 1.55 + sway, cloak_bot),
               (cx + s * 0.72, cloak_top)], fill=CLOAK_LIGHT + (255,))
    d.polygon([(cx - s * 0.72, cloak_top), (cx + s * 0.05, cloak_top),
               (cx + s * 0.3 + sway, cloak_bot), (cx - s * 0.9 + sway, cloak_bot)],
              fill=(56, 32, 116, 255))
    # cloak hem trim
    d.line([(cx - s * 1.5 + sway, cloak_bot - s * 0.16),
            (cx + s * 1.5 + sway, cloak_bot - s * 0.16)], fill=TRIM + (200,),
           width=max(2, int(s * 0.045)))
    # stars woven into the cloak
    for fx, fy, ph in _cloak_stars:
        yy = cloak_top + fy * (cloak_bot - cloak_top)
        half = s * (0.72 + fy * 0.8)
        xx = cx + fx * half + sway * fy
        tw = 0.5 + 0.5 * math.sin(t * 2.0 + ph)
        v = int(90 + 150 * tw)
        r = max(1.0, s * 0.016 * (0.7 + tw))
        d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(v, v, 255, 255))

    # scarf tails streaming sideways
    for side in (-1, 1):
        pts = []
        for i in range(7):
            f = i / 6
            pts.append((cx + side * (s * 0.5 + f * s * 0.9),
                        cy + s * 0.62 + f * s * 0.34 + math.sin(t * 2.6 + f * 4 + side) * s * 0.07))
        d.line(pts, fill=(255, 120, 190, 235), width=max(2, int(s * 0.11)))

    # hood: pointed outer shape, then the shadowed face
    hood = [(cx, cy - s * 1.28), (cx + s * 0.86, cy - s * 0.55),
            (cx + s * 0.98, cy + s * 0.35), (cx + s * 0.62, cy + s * 0.86),
            (cx - s * 0.62, cy + s * 0.86), (cx - s * 0.98, cy + s * 0.35),
            (cx - s * 0.86, cy - s * 0.55)]
    d.polygon(hood, fill=CLOAK_LIGHT + (255,))
    d.polygon([(cx, cy - s * 1.28), (cx + s * 0.86, cy - s * 0.55),
               (cx + s * 0.4, cy - s * 0.2), (cx, cy - s * 0.72)],
              fill=(120, 80, 190, 255))
    d.line(hood + [hood[0]], fill=GOLD + (255,), width=max(2, int(s * 0.05)))
    # face shadow with a soft inner glow
    fx0, fy0, fx1, fy1 = cx - s * 0.58, cy - s * 0.62, cx + s * 0.58, cy + s * 0.72
    d.ellipse([fx0, fy0, fx1, fy1], fill=FACE + (255,))
    glow = 0.72 + 0.28 * math.sin(t * 1.7)
    d.ellipse([cx - s * 0.34, cy - s * 0.1, cx + s * 0.34, cy + s * 0.62],
              fill=(int(24 * glow + 12), int(40 * glow + 16), int(80 * glow + 30), 130))
    # glowing eyes — the face the viewer remembers
    for side in (-1, 1):
        ex = cx + side * s * 0.24
        ey = cy + s * 0.02
        er = s * 0.075
        d.ellipse([ex - er * 2.2, ey - er * 2.2, ex + er * 2.2, ey + er * 2.2],
                  fill=(70, 220, 255, 70))
        d.ellipse([ex - er, ey - er * 0.72, ex + er, ey + er * 0.72],
                  fill=(190, 250, 255, 255))
    # crescent brooch at the chest
    bx, by, br = cx, cy + s * 1.12, s * 0.17
    brooch = Image.new("RGBA", (int(br * 4) + 4, int(br * 4) + 4), (0, 0, 0, 0))
    bd = ImageDraw.Draw(brooch)
    bd.ellipse([2, 2, br * 4, br * 4], fill=GOLD + (255,))
    bd.ellipse([br * 1.5, 0, br * 4.4, br * 3.2], fill=(0, 0, 0, 0))
    base.paste(brooch, (int(bx - br * 2), int(by - br * 2)), brooch)
    d = ImageDraw.Draw(base, "RGBA")
    gr = s * 0.045
    d.ellipse([bx + br * 0.55 - gr, by - gr, bx + br * 0.55 + gr, by + gr],
              fill=(120, 255, 240, 255))

    if staff:
        sx = cx + s * 1.15
        top_y = cy - s * 0.5
        d.line([(sx, top_y), (sx + s * 0.25, cloak_bot - s * 0.1)],
               fill=(200, 170, 110, 255), width=max(2, int(s * 0.07)))
        orb_r = s * (0.16 + 0.02 * math.sin(t * 2.4))
        d.ellipse([sx - orb_r * 2.4, top_y - orb_r * 2.4, sx + orb_r * 2.4, top_y + orb_r * 2.4],
                  fill=(120, 255, 230, 60))
        d.ellipse([sx - orb_r, top_y - orb_r, sx + orb_r, top_y + orb_r],
                  fill=(200, 255, 245, 255))
    if raise_orb:
        hx, hy = cx + s * 1.05, cy - s * 0.75
        d.line([(cx + s * 0.55, cy + s * 0.9), (hx, hy)],
               fill=CLOAK_LIGHT + (255,), width=max(3, int(s * 0.16)))
        pulse = 0.85 + 0.15 * math.sin(t * 2.2)
        for rr, aa in ((s * 0.62, 40), (s * 0.42, 70), (s * 0.26, 120)):
            d.ellipse([hx - rr * pulse, hy - rr * pulse, hx + rr * pulse, hy + rr * pulse],
                      fill=(255, 220, 140, aa))
        d.ellipse([hx - s * 0.13, hy - s * 0.13, hx + s * 0.13, hy + s * 0.13],
                  fill=(255, 248, 220, 255))
        for i in range(8):
            ang = t * 0.7 + i * math.pi / 4
            r1, r2 = s * 0.3, s * (0.52 + 0.1 * math.sin(t * 3 + i))
            d.line([(hx + math.cos(ang) * r1, hy + math.sin(ang) * r1),
                    (hx + math.cos(ang) * r2, hy + math.sin(ang) * r2)],
                   fill=(255, 230, 160, 200), width=max(2, int(s * 0.03)))
    return cy


# ------------------------------------------------------------- geometry
GLYPHS = [
    [(0, -1), (0.7, 0.6), (-0.7, 0.6), (0, -1)],
    [(-0.7, -0.7), (0.7, 0.7)], [(-0.7, 0.7), (0.7, -0.7)],
    [(0, -1), (0, 1)], [(-1, 0), (1, 0)],
    [(0, -1), (1, 0), (0, 1), (-1, 0), (0, -1)],
    [(-0.8, -0.4), (0, 0.7), (0.8, -0.4)],
    [(0, -1), (0.35, -0.3), (1, -0.3), (0.5, 0.25), (0.65, 1), (0, 0.55),
     (-0.65, 1), (-0.5, 0.25), (-1, -0.3), (-0.35, -0.3), (0, -1)],
]


def draw_glyph(d, cx, cy, r, idx, color, width, k=1.0):
    pts = GLYPHS[idx % len(GLYPHS)]
    if len(pts) == 2 and idx % len(GLYPHS) in (1, 2):
        d.line([( (cx + x * r) * k, (cy + y * r) * k) for x, y in pts],
               fill=color, width=max(1, int(width * k)))
        return
    d.line([((cx + x * r) * k, (cy + y * r) * k) for x, y in pts],
           fill=color, width=max(1, int(width * k)))


def chrome_ring(base, cx, cy, r, t, glyph_count=12, lit=1.0, squash=1.0):
    def painter(d, k):
        for i, (rr, col, wd) in enumerate([
                (r, (210, 235, 255, 255), 5), (r * 0.9, (120, 220, 255, 220), 3),
                (r * 1.1, (255, 170, 230, 200), 3)]):
            box = [(cx - rr) * k, (cy - rr * squash) * k, (cx + rr) * k, (cy + rr * squash) * k]
            d.ellipse(box, outline=col, width=max(1, int(wd * k)))
        for i in range(glyph_count):
            ang = t * 0.25 + i * 2 * math.pi / glyph_count
            gx, gy = cx + math.cos(ang) * r, cy + math.sin(ang) * r * squash
            on = 1.0 if (i / glyph_count) <= lit else 0.25
            col = (int(140 + 115 * on), int(230 * on + 30), 255, int(90 + 165 * on))
            draw_glyph(d, gx, gy, r * 0.085, i, col, 3, k)
        for i in range(24):
            ang = -t * 0.4 + i * math.pi / 12
            x1, y1 = cx + math.cos(ang) * r * 1.16, cy + math.sin(ang) * r * 1.16 * squash
            x2, y2 = cx + math.cos(ang) * r * 1.24, cy + math.sin(ang) * r * 1.24 * squash
            d.line([(x1 * k, y1 * k), (x2 * k, y2 * k)],
                   fill=(255, 210, 130, 220), width=max(1, int(3 * k)))
    glow_composite(base, painter, blur=4)


def crystal(base, cx, base_y, height, width, t, hue=0):
    shades = [((150, 240, 255), (70, 160, 230), (30, 80, 170)),
              ((255, 190, 240), (200, 100, 210), (110, 50, 160)),
              ((190, 255, 220), (90, 220, 180), (40, 130, 120))][hue % 3]
    tip_y = base_y - height
    sway = math.sin(t * 0.8 + cx * 0.01) * 2
    d = ImageDraw.Draw(base, "RGBA")
    d.polygon([(cx - width, base_y), (cx + sway, tip_y), (cx, base_y)], fill=shades[2] + (255,))
    d.polygon([(cx, base_y), (cx + sway, tip_y), (cx + width, base_y)], fill=shades[1] + (255,))
    d.polygon([(cx - width * 0.35, base_y), (cx + sway, tip_y), (cx + width * 0.3, base_y)],
              fill=shades[0] + (200,))
    d.line([(cx + sway, tip_y), (cx, base_y)], fill=(255, 255, 255, 220), width=2)


def planet(base, cx, cy, r, ring=True):
    d = ImageDraw.Draw(base, "RGBA")
    for i in range(14, 0, -1):
        f = i / 14
        col = lerp_color((255, 190, 140), (120, 60, 170), f)
        d.ellipse([cx - r * f, cy - r * f, cx + r * f, cy + r * f], fill=col + (255,))
    d.ellipse([cx - r * 0.5, cy - r * 0.72, cx + r * 0.28, cy - r * 0.05],
              fill=(255, 235, 200, 90))
    if ring:
        for rr, col, wd in ((r * 1.75, (190, 230, 255, 200), 5), (r * 1.5, (255, 190, 230, 170), 3)):
            d.arc([cx - rr, cy - rr * 0.32, cx + rr, cy + rr * 0.32], 0, 360, fill=col, width=wd)
        d.arc([cx - r * 1.75, cy - r * 0.56, cx + r * 1.75, cy + r * 0.56], 180, 360,
              fill=(220, 240, 255, 230), width=5)


# ------------------------------------------------------------------ scenes
BACKGROUNDS = []
STARS = []


def scene1(t, ts):
    img = BACKGROUNDS[0].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[0], t)
    planet(img, 118, 190, 54)
    s = 205 * (1.0 + 0.07 * smooth(ts / SCENE_LEN))
    chrome_ring(img, W // 2, 500, 300, t)
    draw_traveller(img, W // 2, 520, s, t, bob=5)
    band = Image.new("RGBA", (W, 190), (8, 4, 28, 120))
    img.paste(band, (0, 1090), band)
    chrome_text(img, "ASTRAL AGE", 1136, 66)
    plain_text(img, "ONE MINUTE OF STAR MAGIC", 1206, 25, (255, 214, 240))
    return img


def scene2(t, ts):
    img = BACKGROUNDS[1].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[1], t)
    open_f = smooth(min(1.0, ts / 6.0))
    gx, gy, gr = W // 2, 540, 268
    # light pouring from the gate
    def light(d2, k):
        rr = gr * (0.15 + 0.8 * open_f)
        for f, a in ((1.0, 36), (0.7, 60), (0.42, 110)):
            d2.ellipse(scaled_box(gx, gy, rr * f, rr * f, k),
                       fill=(190, 240, 255, a))
        for i in range(10):
            ang = t * 0.5 + i * math.pi / 5
            d2.line([(gx * k, gy * k),
                     ((gx + math.cos(ang) * rr * 1.5) * k, (gy + math.sin(ang) * rr * 1.5) * k)],
                    fill=(170, 230, 255, int(40 + 90 * open_f)), width=max(1, int(5 * k)))
    glow_composite(img, light, blur=7)
    chrome_ring(img, gx, gy, gr, t, glyph_count=16, lit=open_f)
    # floating rocks
    d = ImageDraw.Draw(img, "RGBA")
    for i, (rx, ry, rw) in enumerate([(90, 880, 60), (620, 820, 74), (150, 1010, 44), (560, 990, 50)]):
        yy = ry + math.sin(t * 0.9 + i * 1.7) * 8
        d.polygon([(rx - rw, yy), (rx - rw * 0.3, yy - rw * 0.4), (rx + rw * 0.5, yy - rw * 0.25),
                   (rx + rw, yy + rw * 0.2), (rx, yy + rw * 0.45)], fill=(52, 44, 96, 255))
        d.line([(rx - rw, yy), (rx - rw * 0.3, yy - rw * 0.4), (rx + rw * 0.5, yy - rw * 0.25)],
               fill=(140, 220, 255, 200), width=2)
    # ground of light under the traveller
    d.ellipse([W // 2 - 190, 1130, W // 2 + 190, 1180], fill=(120, 220, 255, 46))
    draw_traveller(img, W // 2, 872, 58, t, staff=True)
    return img


def scene3(t, ts):
    img = BACKGROUNDS[2].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[2], t)
    # spell circle underfoot
    chrome_ring(img, W // 2, 1046, 240, t, glyph_count=12, squash=0.30)
    # orbiting chrome sigils
    sigils = [(3, (120, 240, 255)), (5, (255, 170, 230)), (0, (255, 220, 140))]
    for i, (gidx, col) in enumerate(sigils):
        ang = t * 0.55 + i * 2.1
        sx = W // 2 + math.cos(ang) * 198
        sy = 540 + math.sin(ang) * 148
        def painter(d2, k, sx=sx, sy=sy, col=col, gidx=gidx):
            d2.ellipse(scaled_box(sx, sy, 74, 74, k), outline=col + (220,), width=max(1, int(4 * k)))
            d2.ellipse(scaled_box(sx, sy, 58, 58, k), outline=(240, 250, 255, 200), width=max(1, int(2 * k)))
            draw_glyph(d2, sx, sy, 40, gidx, col + (255,), 5, k)
        glow_composite(img, painter, blur=4)
    crystal(img, 84, 1240, 330, 46, t, hue=1)
    crystal(img, 640, 1240, 380, 52, t, hue=0)
    crystal(img, 150, 1252, 200, 30, t, hue=2)
    crystal(img, 578, 1252, 230, 34, t, hue=1)
    draw_traveller(img, W // 2, 600, 108, t, raise_orb=True)
    return img


def scene4(t, ts):
    img = BACKGROUNDS[3].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[3], t, drift=1.0)
    planet(img, 540, 250, 120)
    # star streaks rushing past
    rng = random.Random(9)
    for i in range(26):
        x = rng.uniform(0, W)
        y = (rng.uniform(0, H) + t * rng.uniform(180, 380)) % H
        ln = rng.uniform(30, 90)
        d.line([(x, y), (x - ln * 0.18, y + ln)], fill=(180, 235, 255, 150), width=2)
    # crystal shard the traveller rides
    sy = 940 + math.sin(t * 1.1) * 12
    d.polygon([(W // 2 - 210, sy), (W // 2, sy + 120), (W // 2 + 210, sy),
               (W // 2 + 120, sy - 26), (W // 2 - 120, sy - 26)], fill=(64, 120, 190, 255))
    d.polygon([(W // 2 - 210, sy), (W // 2, sy + 120), (W // 2, sy - 26)], fill=(110, 200, 245, 255))
    d.line([(W // 2 - 210, sy), (W // 2 - 120, sy - 26), (W // 2 + 120, sy - 26), (W // 2 + 210, sy)],
           fill=(220, 250, 255, 230), width=3)
    crystal(img, W // 2 - 150, sy - 4, 120, 22, t, hue=0)
    draw_traveller(img, W // 2, sy - 330, 74, t, staff=True)
    return img


def scene5(t, ts):
    img = BACKGROUNDS[4].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[4], t)
    # aurora bands
    for band in range(3):
        pts = []
        for x in range(0, W + 20, 20):
            y = 120 + band * 56 + math.sin(x * 0.012 + t * 0.7 + band * 1.4) * 30
            pts.append((x, y))
        d.line(pts, fill=[(120, 255, 200, 90), (140, 200, 255, 80), (230, 160, 255, 70)][band],
               width=26)
    planet(img, 120, 300, 66, ring=False)
    # crystal spire city
    spires = [(60, 520, 40), (140, 700, 52), (230, 560, 44), (330, 820, 64),
              (430, 600, 48), (520, 740, 56), (610, 540, 42), (680, 660, 46)]
    for i, (x, hgt, wd) in enumerate(spires):
        crystal(img, x, 1286, hgt, wd, t, hue=i % 3)
    # beacon from the tallest spire; its beam widens as the traveller nears
    d = ImageDraw.Draw(img, "RGBA")
    bx, by = 330, 1286 - 820
    prog = smooth(ts / SCENE_LEN)
    pulse = 0.7 + 0.3 * math.sin(t * 2.0)
    beam_w = 26 + 70 * prog
    d.polygon([(bx, by), (bx - beam_w, 0), (bx + beam_w, 0)],
              fill=(190, 250, 255, int((24 + 30 * prog) * pulse)))
    d.ellipse([bx - 16, by - 16, bx + 16, by + 16], fill=(230, 255, 250, 255))
    chrome_ring(img, bx, by, 66, t, glyph_count=8)
    # traveller crosses floating steps from the cliff toward the beacon
    d.polygon([(0, 1010), (210, 1010), (250, 1280), (0, 1280)], fill=(30, 26, 66, 255))
    d.line([(0, 1010), (210, 1010)], fill=(150, 230, 255, 200), width=3)
    steps = [(120, 1006), (215, 962), (300, 918), (372, 872)]
    for i, (sx2, sy2) in enumerate(steps):
        if prog * len(steps) >= i:
            d.polygon([(sx2 - 52, sy2), (sx2 + 52, sy2), (sx2 + 34, sy2 + 20),
                       (sx2 - 34, sy2 + 20)], fill=(52, 70, 140, 255))
            d.line([(sx2 - 52, sy2), (sx2 + 52, sy2)], fill=(170, 240, 255, 220), width=3)
    tx = lerp(108, 372, prog)
    ty = lerp(800, 664, prog)
    ts2 = lerp(46, 58, prog)
    draw_traveller(img, tx, ty, ts2, t, staff=True)
    return img


def scene6(t, ts):
    img = BACKGROUNDS[5].copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, STARS[5], t)
    planet(img, 600, 180, 58)
    s = 195 * (1.0 + 0.08 * smooth(ts / SCENE_LEN))
    chrome_ring(img, W // 2, 500, 308, t, glyph_count=16)
    draw_traveller(img, W // 2, 528, s, t, raise_orb=True, bob=4)
    band = Image.new("RGBA", (W, 200), (20, 6, 24, 120))
    img.paste(band, (0, 1066), band)
    chrome_text(img, "ASTRAL AGE", 1110, 78)
    plain_text(img, "THE PILOT BEGINS", 1190, 27, (255, 230, 190))
    return img


SCENES = [scene1, scene2, scene3, scene4, scene5, scene6]


def render_frame(t):
    idx = min(5, int(t // SCENE_LEN))
    ts = t - idx * SCENE_LEN
    img = SCENES[idx](t, ts)
    if idx > 0 and ts < FADE:
        prev = SCENES[idx - 1](t, SCENE_LEN)
        img = Image.blend(prev, img, smooth(ts / FADE))
    # gentle vignette for a finished, postable look
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, 0, W - 1, H - 1], outline=(0, 0, 10, 90), width=26)
    return img


# ------------------------------------------------------------------- audio
def synth_pad(path):
    sr = 44100
    n = int(sr * DURATION)
    tt = np.arange(n) / sr
    out = np.zeros(n, dtype=np.float64)
    # Am(add9) – Fmaj7 – Cmaj9 – G(add9), two passes of 7.5 s chords.
    chords = [[110.0, 164.81, 261.63, 329.63, 493.88],
              [87.31, 130.81, 220.0, 261.63, 329.63],
              [130.81, 196.0, 261.63, 329.63, 587.33],
              [98.0, 146.83, 246.94, 293.66, 440.0]]
    chord_len = DURATION / 8
    for c in range(8):
        freqs = chords[c % 4]
        start = int(c * chord_len * sr)
        seg = np.zeros(int(chord_len * sr) + sr)
        st = np.arange(len(seg)) / sr
        for f in freqs:
            seg += 0.16 * np.sin(2 * np.pi * f * st + c)
            seg += 0.05 * np.sin(2 * np.pi * f * 2.001 * st)
            seg += 0.03 * np.sin(2 * np.pi * f * 3.01 * st)
        seg *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * st + c * 1.3)
        env = np.minimum(1.0, st / 1.6) * np.minimum(1.0, (chord_len + 1.0 - st) / 1.6)
        seg *= np.clip(env, 0, 1)
        end = min(n, start + len(seg))
        out[start:end] += seg[:end - start]
    # bass root, slow and warm
    for c in range(8):
        f = chords[c % 4][0] / 2
        start = int(c * chord_len * sr)
        seg_t = np.arange(int(chord_len * sr)) / sr
        seg = 0.20 * np.sin(2 * np.pi * f * seg_t) * np.minimum(1.0, seg_t / 0.8)
        end = min(n, start + len(seg))
        out[start:end] += seg[:end - start]
    # sparkle arpeggio, pentatonic bells
    scale = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0]
    rng = random.Random(4242)
    for i in range(int(DURATION / 0.75)):
        f = scale[rng.randrange(len(scale))]
        start = int(i * 0.75 * sr)
        seg_t = np.arange(int(1.4 * sr)) / sr
        seg = (0.10 * np.sin(2 * np.pi * f * seg_t) +
               0.04 * np.sin(2 * np.pi * f * 2.76 * seg_t)) * np.exp(-seg_t * 3.2)
        end = min(n, start + len(seg))
        out[start:end] += seg[:end - start]
    fade = np.minimum(1.0, tt / 2.0) * np.minimum(1.0, (DURATION - tt) / 2.5)
    out *= np.clip(fade, 0, 1)
    out /= max(1e-9, np.max(np.abs(out)))
    out *= 0.82
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# -------------------------------------------------------------------- main
def main():
    for i in range(6):
        BACKGROUNDS.append(make_background(i, seed=1000 + i * 37))
        STARS.append(make_stars(seed=500 + i * 91))
    audio = os.path.join(HERE, "_pad.wav")
    synth_pad(audio)
    silent = os.path.join(HERE, "_silent.mp4")
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-vf", "scale=1080:1920:flags=lanczos",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
         "-preset", "medium", "-r", str(FPS), silent],
        stdin=subprocess.PIPE)
    total = int(DURATION * FPS)
    for f in range(total):
        frame = render_frame(f / FPS)
        enc.stdin.write(frame.tobytes())
        if f % 240 == 0:
            print(f"frame {f}/{total}", flush=True)
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit("ffmpeg video encode failed")
    out = os.path.join(HERE, "video.mp4")
    mux = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", audio,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
         "-movflags", "+faststart", out])
    if mux.returncode != 0:
        sys.exit("ffmpeg mux failed")
    for tmp in (silent, audio):
        os.remove(tmp)
    print(out)


if __name__ == "__main__":
    main()
