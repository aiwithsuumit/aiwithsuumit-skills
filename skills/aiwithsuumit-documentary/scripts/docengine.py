"""
AI with Suumit - Documentary engine
Multi-style history documentary videos drawn 100% in code (Pillow + numpy) and encoded with ffmpeg.

Styles (one per narration line, mixed freely):
  map_shot      vintage parchment map: camera moves, countries/regions glow, pins, routes, labels
  board_shot    evidence board: polaroid photos, typewriter title, red stamp, marker underline
  slam_shot     keyword slam: one huge word on crimson (or any colour)
  card_shot     paper card: one elegant italic sentence on parchment
  sober_shot    plain white text on black, for serious or tragic lines (no effects)
  photo_shot    archive photo: slow push-in, black & white / sepia grade, grain
  diagram_shot  glowing nodes and connectors on dark blue (who is linked to whom)
  timeline_shot years along a line with events popping in

MIT License - Copyright (c) 2026 AI with Suumit
Map data: Natural Earth (public domain). Fonts: see fonts/FONTS-LICENSES.txt
"""
import gzip, json, math, os, re, shutil, subprocess, sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VERTICAL = os.environ.get("VERTICAL") == "1"
DRAFT = os.environ.get("DRAFT") == "1"            # DRAFT=1: 720p / 24 fps, about 3x faster (slow laptops, Claude web app)
W, H = (1080, 1920) if VERTICAL else (1920, 1080)
if DRAFT:
    W, H = W * 2 // 3, H * 2 // 3
FPS = 24 if DRAFT else 30
U = W / 1920                                       # size unit: every pixel size is written for 1920 wide

INK = (58, 40, 26)
PAPER = (232, 219, 190)
CREAM = (246, 238, 220)
RED = (194, 38, 34)
NAVY = (36, 52, 96)
GOLD = (214, 170, 72)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


# ------------------------------------------------------------------ helpers
def find_ffmpeg():
    p = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("ffmpeg not found. Run:  pip install imageio-ffmpeg")

def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x

def lerp(a, b, t):
    return a + (b - a) * t

def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)

def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3

def back_out(t, c=1.7):
    t = clamp(t)
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2

def prog(t, t0, dur=0.6):
    """0 before t0, eases to 1 over dur seconds."""
    return ease((t - t0) / dur) if dur > 0 else float(t >= t0)

def mix(c1, c2, t):
    return tuple(int(lerp(a, b, clamp(t))) for a, b in zip(c1, c2))

def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def rgba(c, a=1.0):
    return tuple(c[:3]) + (int(255 * clamp(a)),)


# ------------------------------------------------------------------ fonts + text
FONT_FILES = {"serif": "PlayfairDisplay[wght].ttf", "italic": "PlayfairDisplay-Italic[wght].ttf",
              "type": "SpecialElite-Regular.ttf", "bold": "Montserrat[wght].ttf", "cond": "Oswald[wght].ttf"}

@lru_cache(maxsize=256)
def font(kind="serif", size=48, weight=None):
    f = ImageFont.truetype(os.path.join(ROOT, "fonts", FONT_FILES[kind]), int(size * U))
    if weight:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f

def text_w(txt, f, spacing=0):
    return f.getlength(txt) + spacing * max(0, len(txt) - 1)

def draw_text(img, xy, txt, f, fill=INK, anchor="mm", spacing=0, alpha=1.0, stroke=0, stroke_fill=None, shadow=None):
    """Text with optional letter spacing, outline and soft shadow. anchor like PIL (lt, mm, ms, rb...)."""
    if alpha <= 0 or not txt:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y = xy
    tw = text_w(txt, f, spacing)
    if anchor[0] == "m": x -= tw / 2
    elif anchor[0] == "r": x -= tw
    va = "l" + anchor[1]
    def put(dx, dy, col, sw=0, sf=None):
        if spacing:
            cx = x + dx
            for ch in txt:
                d.text((cx, y + dy), ch, font=f, fill=col, anchor=va, stroke_width=sw, stroke_fill=sf)
                cx += f.getlength(ch) + spacing
        else:
            d.text((x + dx, y + dy), txt, font=f, fill=col, anchor=va, stroke_width=sw, stroke_fill=sf)
    if shadow:
        sl = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d0 = d
        d = ImageDraw.Draw(sl)
        put(shadow[0], shadow[1], (0, 0, 0, 150), stroke, (0, 0, 0, 150))
        sl = sl.filter(ImageFilter.GaussianBlur(shadow[2] if len(shadow) > 2 else 4))
        layer.alpha_composite(sl)
        d = d0
    put(0, 0, rgba(fill), stroke, rgba(stroke_fill or fill) if stroke else None)
    if alpha < 1:
        a = np.array(layer)
        a[..., 3] = (a[..., 3] * alpha).astype(np.uint8)
        layer = Image.fromarray(a)
    _paste(img, layer)

def _paste(img, layer):
    if img.mode == "RGBA":
        img.alpha_composite(layer)
    else:
        img.paste(layer, (0, 0), layer)

def wrap_text(txt, f, maxw):
    lines, cur = [], ""
    for word in txt.split():
        test = (cur + " " + word).strip()
        if not cur or f.getlength(test) <= maxw:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ textures
def _noise(h, w, scale, rng):
    small = rng.standard_normal((max(2, h // scale + 2), max(2, w // scale + 2))).astype(np.float32)
    return np.array(Image.fromarray(small, "F").resize((w, h), Image.BICUBIC))

@lru_cache(maxsize=8)
def paper_texture(tone=PAPER, seed=1, stains=True, w=None, h=None):
    """Aged paper: blotchy tone variation, fine grain, darker edges, a few faint stains."""
    w, h = w or W, h or H
    rng = np.random.default_rng(seed)
    n = _noise(h, w, 300, rng) * 0.022 + _noise(h, w, 60, rng) * 0.012 + _noise(h, w, 3, rng) * 0.018
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
    edge = np.clip(r - 0.55, 0, 1) ** 1.6 * 0.38
    k = 1 + n - edge
    if stains:
        for _ in range(4):
            cx, cy, rad = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(60, 220) * U
            d = np.hypot(xx - cx, yy - cy) / rad
            k -= np.exp(-((d - 1) ** 2) * 60) * 0.025 + np.exp(-d ** 2 * 2) * 0.01
    arr = np.clip(np.array(tone, np.float32)[None, None, :] * k[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(arr)

@lru_cache(maxsize=6)
def _grain(i, w, h, amount):
    rng = np.random.default_rng(100 + i)
    return (rng.standard_normal((h, w)) * amount).astype(np.float32)

@lru_cache(maxsize=4)
def _vignette(w, h, strength):
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
    return (1 - np.clip(r - 0.45, 0, 1) ** 2 * strength).astype(np.float32)

def film(img, T, grain=2.5, vignette=0.55, flicker=0.008):
    """Documentary film look: moving grain, vignette, tiny exposure flicker."""
    a = np.array(img).astype(np.float32)
    a *= _vignette(img.width, img.height, vignette)[..., None]
    a *= 1 + math.sin(T * 37.0) * flicker * math.sin(T * 5.3)
    a += _grain(int(T * 6) % 6, img.width, img.height, grain)[..., None]     # light grain, changes 6x a second (keeps files small)
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))

def blur_l(mask, r):
    """Fast blur of an 'L' mask (blurs at quarter size)."""
    if r <= 0:
        return mask
    small = mask.resize((max(1, mask.width // 4), max(1, mask.height // 4)), Image.BILINEAR)
    return small.filter(ImageFilter.GaussianBlur(r / 4)).resize(mask.size, Image.BILINEAR)


# ------------------------------------------------------------------ map data
_MAP = {}

def _load_map():
    if not _MAP:
        raw = json.loads(gzip.open(os.path.join(ROOT, "data", "mapdata.json.gz")).read())
        for group in ("countries", "regions"):
            out = {}
            for key, v in raw[group].items():
                polys = []
                for flat in v["polys"]:
                    p = np.array(flat, np.float64).reshape(-1, 2) / 1000.0
                    polys.append((p, p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max()))
                out[key] = dict(name=v["name"], polys=polys, lon=v.get("lon"), lat=v.get("lat"))
            _MAP[group] = out
        _MAP["all"] = [p for v in _MAP["countries"].values() for p in v["polys"]]
    return _MAP

def area(name):
    """Look up a country (ISO3 code like 'ARE' or name like 'Japan') or a region ('ARE/Dubay' or 'Dubay').
    Returns the dict with 'polys', 'lon', 'lat'. Use list_areas('ARE') to see region names."""
    m = _load_map()
    if name in m["countries"]:
        return m["countries"][name]
    if name in m["regions"]:
        return m["regions"][name]
    low = name.lower()
    for group in ("countries", "regions"):
        for k, v in m[group].items():
            if v["name"].lower() == low:
                return v
    for group in ("countries", "regions"):
        for k, v in m[group].items():
            if low in v["name"].lower():
                return v
    raise KeyError(f"no country/region called {name!r}")

def list_areas(prefix=""):
    m = _load_map()
    return sorted([k for k in m["countries"] if k.startswith(prefix)] + [k for k in m["regions"] if k.startswith(prefix)])


# ------------------------------------------------------------------ map camera + rendering
class Cam:
    """lon/lat = centre of view, span = degrees of longitude visible across the frame."""
    def __init__(self, lon, lat, span):
        self.lon, self.lat, self.span = lon, lat, span

    def xy(self, lon, lat):
        k = W / self.span
        c = math.cos(math.radians(self.lat))
        return W / 2 + (lon - self.lon) * k, H / 2 - (lat - self.lat) * k / c

    def xy_arr(self, p):
        k = W / self.span
        c = math.cos(math.radians(self.lat))
        return np.column_stack([W / 2 + (p[:, 0] - self.lon) * k, H / 2 - (p[:, 1] - self.lat) * k / c])

    def bounds(self):
        k = W / self.span
        c = math.cos(math.radians(self.lat))
        hl, hh = self.span / 2, (H / 2) * c / k
        return self.lon - hl, self.lon + hl, self.lat - hh, self.lat + hh

def cam_move(a, b, p):
    """Smooth camera move between two Cams (zooms feel even, not rushed)."""
    p = ease(p)
    span = math.exp(lerp(math.log(a.span), math.log(b.span), p))
    return Cam(lerp(a.lon, b.lon, p), lerp(a.lat, b.lat, p), span)

def _mask(polys, cam, ss=2, width=0):
    x0, x1, y0, y1 = cam.bounds()
    m = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(m)
    for p, a0, a1, b0, b1 in polys:
        if a1 < x0 or a0 > x1 or b1 < y0 or b0 > y1:
            continue
        xy = cam.xy_arr(p) * ss
        if ss * W / cam.span * max(a1 - a0, b1 - b0) < 1.5:
            continue
        pts = [tuple(v) for v in xy]
        if width:
            d.line(pts + [pts[0]], fill=255, width=max(1, int(width * ss)), joint="curve")
        else:
            d.polygon(pts, fill=255)
    return m.reduce(ss) if ss > 1 else m

MAP_STYLES = {
    "vintage": dict(sea=(234, 226, 204), land=(208, 182, 128), coast_land=(140, 152, 92), coast_sea=(206, 200, 178),
                    line=(92, 66, 44), border=(120, 96, 70), grid=(150, 126, 96)),
    "night":   dict(sea=(18, 28, 52), land=(46, 60, 86), coast_land=(70, 92, 124), coast_sea=(28, 42, 72),
                    line=(150, 176, 210), border=(90, 110, 140), grid=(40, 56, 90)),
    "clean":   dict(sea=(196, 220, 236), land=(242, 238, 228), coast_land=(220, 214, 200), coast_sea=(170, 200, 224),
                    line=(90, 100, 110), border=(160, 160, 160), grid=(180, 200, 216)),
}

def draw_map(img, cam, highlights=(), style="vintage", T=0.0, borders=True, grid=True):
    """Draw the base map for this camera. highlights: list of dicts
       {"area": "ARE/Dubay", "p": 0..1, "color": RED, "pulse": True}  (p = fade-in amount)"""
    st = MAP_STYLES[style]
    land = _mask(_load_map()["all"], cam)
    la = np.array(land, np.float32) / 255
    near = np.array(blur_l(land, 28 * U), np.float32) / 255
    paper = np.array(paper_texture(st["sea"], 3, stains=True), np.float32)
    tex = paper / np.array(st["sea"], np.float32)
    inner = np.clip((1 - near) * 2.2, 0, 1) * la                    # land close to the coast
    outer = np.clip(near * 1.6, 0, 1) * (1 - la)                     # sea close to the coast
    land_col = np.array(st["land"], np.float32) * (1 - inner[..., None]) + np.array(st["coast_land"], np.float32) * inner[..., None]
    sea_col = np.array(st["sea"], np.float32) * (1 - outer[..., None] * 0.6) + np.array(st["coast_sea"], np.float32) * (outer[..., None] * 0.6)
    out = (sea_col * (1 - la[..., None]) + land_col * la[..., None]) * tex
    img.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)))

    ov = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if grid:
        step = 30 if cam.span > 120 else 10 if cam.span > 40 else 5 if cam.span > 12 else 1
        x0, x1, y0, y1 = cam.bounds()
        for lon in np.arange(math.floor(x0 / step) * step, x1 + step, step):
            x, _ = cam.xy(lon, cam.lat)
            d.line([(x * 2, 0), (x * 2, H * 2)], fill=rgba(st["grid"], 0.35), width=2)
        for lat in np.arange(math.floor(y0 / step) * step, y1 + step, step):
            _, y = cam.xy(cam.lon, lat)
            d.line([(0, y * 2), (W * 2, y * 2)], fill=rgba(st["grid"], 0.35), width=2)
    img.paste(Image.alpha_composite(img.convert("RGBA"), ov.reduce(2)).convert("RGB"))

    if borders:
        bmask = np.array(_mask([p for v in _load_map()["countries"].values() for p in v["polys"]], cam, 2, 1.2 * U), np.float32) / 255
        _tint(img, bmask * 0.45, st["border"])
    coast = np.array(_mask(_load_map()["all"], cam, 2, 2.2 * U), np.float32) / 255
    _tint(img, coast * 0.85, st["line"])

    for hl in highlights:
        p = hl.get("p", 1.0)
        if p <= 0:
            continue
        col = hl.get("color", RED)
        polys = area(hl["area"])["polys"]
        m = _mask(polys, cam)
        ma = np.array(m, np.float32) / 255
        glow = np.array(blur_l(m, 34 * U), np.float32) / 255
        pulse = 0.88 + 0.12 * math.sin(T * 3.2) if hl.get("pulse", True) else 1.0
        _tint(img, np.clip(glow * 1.4, 0, 1) * (1 - ma) * 0.55 * p, mix(col, WHITE, 0.25))
        _tint(img, ma * 0.82 * p * pulse, col)
        rim = np.array(_mask(polys, cam, 2, 2.4 * U), np.float32) / 255
        _tint(img, rim * 0.9 * p, mix(col, WHITE, 0.55))

def _tint(img, alpha, color):
    a = np.array(img, np.float32)
    al = alpha[..., None]
    a = a * (1 - al) + np.array(color, np.float32) * al
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))


# ------------------------------------------------------------------ map overlays
def _overlay():
    return Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))

def _flatten(img, ov):
    img.paste(ov.reduce(2), (0, 0), ov.reduce(2))

def pin(img, cam, lon, lat, label=None, p=1.0, color=RED, T=0.0, side="right"):
    """Location marker with a pulsing ring and a small serif label."""
    if p <= 0:
        return
    x, y = cam.xy(lon, lat)
    ov = _overlay()
    d = ImageDraw.Draw(ov)
    s = back_out(p) * U
    ring = (T * 0.8) % 1
    rr = (14 + ring * 34) * U
    d.ellipse([(x - rr) * 2, (y - rr) * 2, (x + rr) * 2, (y + rr) * 2], outline=rgba(color, (1 - ring) * 0.8 * p), width=int(4 * U))
    r = 11 * s
    d.ellipse([(x - r) * 2, (y - r) * 2, (x + r) * 2, (y + r) * 2], fill=rgba(color, p), outline=rgba(WHITE, p), width=int(5 * U))
    _flatten(img, ov)
    if label:
        dx = 26 * U if side == "right" else -26 * U
        draw_text(img, (x + dx, y), label.upper(), font("serif", 34, 700), INK, "lm" if side == "right" else "rm",
                  spacing=3 * U, alpha=p, stroke=int(5 * U), stroke_fill=CREAM)

def route(img, cam, pts, p, color=RED, dashed=True, arrow=True, width=5):
    """Animated path through [(lon, lat), ...]; p = how much of it is drawn (0..1)."""
    if p <= 0:
        return
    xy = [cam.xy(lo, la) for lo, la in pts]
    segs = [math.dist(a, b) for a, b in zip(xy, xy[1:])]
    total = sum(segs) or 1
    want = total * clamp(p)
    path, acc = [xy[0]], 0
    for (a, b), L in zip(zip(xy, xy[1:]), segs):
        if acc + L >= want:
            k = (want - acc) / L if L else 0
            path.append((lerp(a[0], b[0], k), lerp(a[1], b[1], k)))
            break
        path.append(b)
        acc += L
    ov = _overlay()
    d = ImageDraw.Draw(ov)
    pts2 = [(x * 2, y * 2) for x, y in path]
    wd = int(width * U * 2)
    if dashed:
        dash, gap, run = 22 * U * 2, 14 * U * 2, 0.0
        for a, b in zip(pts2, pts2[1:]):
            L = math.dist(a, b)
            t0 = 0.0
            while t0 < L:
                pos = (run + t0) % (dash + gap)
                if pos < dash:
                    t1 = min(L, t0 + dash - pos)
                    d.line([(lerp(a[0], b[0], t0 / L), lerp(a[1], b[1], t0 / L)),
                            (lerp(a[0], b[0], t1 / L), lerp(a[1], b[1], t1 / L))], fill=rgba(color), width=wd)
                    t0 = t1
                else:
                    t0 += dash + gap - pos
            run += L
    else:
        d.line(pts2, fill=rgba(color), width=wd, joint="curve")
    if arrow and len(pts2) >= 2:
        (ax, ay), (bx, by) = pts2[-2], pts2[-1]
        ang = math.atan2(by - ay, bx - ax)
        L = 30 * U * 2
        d.polygon([(bx + math.cos(ang) * L * 0.4, by + math.sin(ang) * L * 0.4),
                   (bx + math.cos(ang + 2.5) * L, by + math.sin(ang + 2.5) * L),
                   (bx + math.cos(ang - 2.5) * L, by + math.sin(ang - 2.5) * L)], fill=rgba(color))
    _flatten(img, ov)

def map_label(img, cam, lon, lat, txt, p=1.0, size=64, color=INK, italic=False, spacing=8):
    """Big place-name label (serif caps). italic=True for seas and oceans."""
    if p <= 0:
        return
    x, y = cam.xy(lon, lat)
    f = font("italic" if italic else "serif", size, 600 if italic else 800)
    draw_text(img, (x, y - (1 - ease_out(p)) * 18 * U), txt.upper() if not italic else txt, f, color, "mm",
              spacing=spacing * U, alpha=p, stroke=int(6 * U) if not italic else 0, stroke_fill=CREAM)

def distance_line(img, cam, a, b, label, p, color=RED):
    """Dashed line between two (lon, lat) points with a big distance label above it."""
    route(img, cam, [a, b], p, color, dashed=True, arrow=False, width=4)
    for pt in (a, b):
        pin(img, cam, pt[0], pt[1], None, min(1, p * 3), color)
    if p > 0.6:
        draw_text(img, (W / 2, 120 * U), label, font("serif", 96, 800), color, "mm", alpha=prog(p, 0.6, 0.4),
                  stroke=int(4 * U), stroke_fill=CREAM)


# ------------------------------------------------------------------ shared overlays
def kinetic(img, words, t, y=None, color=INK, halo=CREAM, size=60, per=3):
    """Narration words shown 2-3 at a time at the bottom. words = [(time, "word"), ...] (block-local)."""
    shown = [w for w in words if w[0] <= t]
    if not shown:
        return
    i = len(shown) - 1
    g0 = (i // per) * per
    group = words[g0:g0 + per]
    if not group or t - group[0][0] < 0:
        return
    # the whole group appears at once (no word-by-word build-up that reads like repeated text);
    # words already spoken are solid, the next ones are faded
    f = font("bold", size, 800)
    k = ease_out((t - group[0][0]) / 0.15)
    yy = (y or H - 110 * U) + (1 - k) * 12 * U
    parts = [(tm, w.upper()) for tm, w in group]
    gap = text_w(" ", f)
    widths = [text_w(w, f, 2 * U) for _, w in parts]
    x = W / 2 - (sum(widths) + gap * (len(parts) - 1)) / 2
    for (tm, w), ww in zip(parts, widths):
        spoken = tm <= t + 0.01
        draw_text(img, (x, yy), w, f, color, "lm", spacing=2 * U, alpha=k * (1.0 if spoken else 0.35),
                  stroke=int(5 * U), stroke_fill=halo, shadow=(0, 4 * U, 6 * U) if spoken else None)
        x += ww + gap

def year_chip(img, txt, p, x=None, y=None):
    """Small boxed date in the corner, typed in."""
    if p <= 0:
        return
    x, y = x or 70 * U, y or 70 * U
    f = font("type", 46)
    n = max(1, int(len(txt) * clamp(p * 1.6)))
    tw = text_w(txt, f, 4 * U)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rectangle([x - 18 * U, y - 14 * U, x + tw + 18 * U, y + 58 * U], fill=rgba(CREAM, 0.92 * p), outline=rgba(INK, p), width=int(3 * U))
    _paste(img, ov)
    draw_text(img, (x, y + 22 * U), txt[:n], f, INK, "lm", spacing=4 * U, alpha=p)

def stamp(img, x, y, txt, p, color=RED, angle=-9, size=54, sub=None):
    """Inked rubber stamp: slams in big, settles, slightly rough edges."""
    if p <= 0:
        return
    f = font("type", size)
    tw = int(text_w(txt, f, 4 * U))
    fs = font("type", size * 0.45) if sub else None
    sw = int(text_w(sub, fs, 2 * U)) if sub else 0
    w = max(tw, sw) + int(60 * U)
    h = int((size * 1.5 + (size * 0.6 if sub else 0)) * U) + int(30 * U)
    layer = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle([10, 10, w + 9, h + 9], outline=rgba(color), width=int(6 * U))
    d.rectangle([22 * U, 22 * U, w - 3 * U, h - 3 * U], outline=rgba(color), width=int(2 * U))
    draw_text(layer, ((w + 20) / 2, 10 + h * (0.42 if sub else 0.5)), txt, f, color, "mm", spacing=4 * U)
    if sub:
        draw_text(layer, ((w + 20) / 2, 10 + h * 0.76), sub, fs, color, "mm", spacing=2 * U)
    a = np.array(layer)
    rng = np.random.default_rng(len(txt))
    holes = _noise(a.shape[0], a.shape[1], 4, rng) > 1.1
    a[..., 3] = np.where(holes, a[..., 3] * 0.25, a[..., 3] * 0.9).astype(np.uint8)
    layer = Image.fromarray(a)
    s = lerp(1.7, 1.0, ease_out(p / 0.35)) if p < 0.35 else 1.0
    layer = layer.resize((int(layer.width * s), int(layer.height * s)), Image.BICUBIC).rotate(angle, Image.BICUBIC, expand=True)
    a = np.array(layer)
    a[..., 3] = (a[..., 3] * clamp(p * 4)).astype(np.uint8)
    layer = Image.fromarray(a)
    img.paste(layer, (int(x - layer.width / 2), int(y - layer.height / 2)), layer)

def marker_underline(img, x0, x1, y, p, color=RED, width=7):
    if p <= 0:
        return
    ov = _overlay()
    d = ImageDraw.Draw(ov)
    pts = []
    n = 40
    for i in range(int(n * clamp(p)) + 1):
        k = i / n
        pts.append(((x0 + (x1 - x0) * k) * 2, (y + math.sin(k * 9) * 3 * U) * 2))
    if len(pts) > 1:
        d.line(pts, fill=rgba(color, 0.9), width=int(width * U * 2), joint="curve")
    _flatten(img, ov)


# ------------------------------------------------------------------ photos
def load_photo(path_or_img, bw=True, sepia=0.25, gamma=1.0):
    """Open a photo (or take a PIL image) and give it an archive grade: black & white, warm tint, contrast."""
    im = path_or_img if isinstance(path_or_img, Image.Image) else Image.open(path_or_img)
    im = im.convert("RGB")
    if bw:
        g = np.array(im.convert("L"), np.float32)
        g = np.clip((g - 128) * 1.12 + 128, 0, 255)
        if gamma != 1.0:                      # gamma > 1 darkens washed-out old photos
            g = 255 * (g / 255) ** gamma
        warm = np.array([1.0 + 0.10 * sepia, 1.0, 1.0 - 0.18 * sepia], np.float32)
        im = Image.fromarray(np.clip(g[..., None] * warm[None, None, :], 0, 255).astype(np.uint8))
    return im

def cover(im, w, h, zoom=1.0, fx=0.5, fy=0.5):
    """Crop/scale an image to fill w x h. zoom > 1 pushes in toward the focus point (fx, fy)."""
    s = max(w / im.width, h / im.height) * zoom
    nw, nh = int(im.width * s), int(im.height * s)
    big = im.resize((nw, nh), Image.LANCZOS)
    x = int(clamp(fx * nw - w / 2, 0, nw - w))
    y = int(clamp(fy * nh - h / 2, 0, nh - h))
    return big.crop((x, y, x + w, y + h))

def polaroid(img, photo, cx, cy, w, p, angle=-4, caption=None, from_dir=(0, 1)):
    """Polaroid print that slides in and settles, with a soft shadow. photo: PIL image."""
    if p <= 0:
        return
    w = int(w * U)
    ph = int(w * 0.82)
    m = int(w * 0.06)
    bottom = int(w * 0.2)
    card = Image.new("RGBA", (w + 2 * m, ph + m + bottom), rgba((244, 240, 230)))
    card.paste(cover(photo, w, ph), (m, m))
    if caption:
        draw_text(card, (card.width / 2, ph + m + bottom * 0.5), caption, font("type", 26), (60, 60, 60), "mm")
    k = ease_out(p)
    ang = angle + (1 - k) * 12
    rot = card.rotate(ang, Image.BICUBIC, expand=True)
    sh = Image.new("RGBA", rot.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 110), (0, 0), rot.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(10 * U))
    x = cx - rot.width / 2 + from_dir[0] * (1 - k) * W * 0.6
    y = cy - rot.height / 2 + from_dir[1] * (1 - k) * H * 0.7
    img.paste(sh, (int(x + 10 * U), int(y + 16 * U)), sh)
    img.paste(rot, (int(x), int(y)), rot)


# ------------------------------------------------------------------ illustrations (stand-ins when no photo is supplied)
def illustration(kind, w=800, h=650, seed=1):
    """Simple engraved-looking stand-in pictures: 'fort', 'dhow', 'diver', 'creek', 'skyline', 'oil', 'port', 'plane'.
    Use real public-domain photos when the user has them; these are clearly drawings, never fake 'archive photos'."""
    im = Image.new("RGB", (w, h), (214, 204, 182))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(seed)
    ink, mid, light = (52, 46, 38), (128, 116, 96), (188, 176, 150)
    sky_h = int(h * 0.62)
    for i in range(0, sky_h, 6):
        d.line([(0, i), (w, i)], fill=mix(light, (226, 218, 198), i / sky_h), width=6)
    def hatch(box, step=7, col=mid):
        x0, y0, x1, y1 = box
        for x in range(int(x0) - int(y1 - y0), int(x1), step):
            d.line([(x, y1), (x + (y1 - y0), y0)], fill=col, width=2)
    if kind in ("fort", "creek"):
        d.rectangle([0, sky_h, w, h], fill=(170, 156, 126))
        fx = w * 0.22
        d.rectangle([fx, sky_h - h * 0.26, fx + w * 0.5, sky_h + 4], fill=(196, 182, 150), outline=ink, width=3)
        d.rectangle([fx + w * 0.38, sky_h - h * 0.42, fx + w * 0.5, sky_h], fill=(186, 170, 138), outline=ink, width=3)
        for i in range(5):
            bx = fx + i * w * 0.1
            d.rectangle([bx, sky_h - h * 0.29, bx + w * 0.05, sky_h - h * 0.26], fill=(196, 182, 150), outline=ink, width=2)
        d.rectangle([fx + w * 0.2, sky_h - h * 0.12, fx + w * 0.27, sky_h + 4], fill=(90, 70, 50), outline=ink, width=3)
        hatch((fx + w * 0.38, sky_h - h * 0.42, fx + w * 0.5, sky_h), 9)
        for i in range(3):
            px = w * (0.78 + i * 0.07)
            d.line([(px, sky_h), (px + 6, sky_h - h * 0.2)], fill=ink, width=4)
            for a in range(6):
                ang = a * 1.05
                d.line([(px + 6, sky_h - h * 0.2), (px + 6 + math.cos(ang) * 40, sky_h - h * 0.2 + math.sin(ang) * 18 - 8)], fill=ink, width=3)
    if kind == "diver":
        for i in range(0, h, 6):
            d.line([(0, i), (w, i)], fill=mix((150, 160, 158), (70, 84, 86), i / h), width=6)
        d.polygon([(w * 0.18, 0), (w * 0.82, 0), (w * 0.7, h * 0.09), (w * 0.3, h * 0.09)], fill=(60, 48, 36), outline=ink)
        d.line([(w * 0.55, h * 0.09), (w * 0.55, h * 0.62)], fill=(200, 196, 180), width=3)
        dx, dy = w * 0.55, h * 0.66
        d.ellipse([dx - 16, dy - 16, dx + 16, dy + 16], fill=(40, 36, 32))
        d.polygon([(dx - 12, dy + 10), (dx + 12, dy + 10), (dx + 30, dy + 120), (dx + 4, dy + 124)], fill=(40, 36, 32))
        d.line([(dx + 22, dy + 118), (dx + 40, dy + 200)], fill=(40, 36, 32), width=12)
        d.line([(dx + 8, dy + 120), (dx - 6, dy + 204)], fill=(40, 36, 32), width=12)
        d.line([(dx - 8, dy + 24), (dx - 60, dy + 80)], fill=(40, 36, 32), width=10)
        d.rectangle([0, int(h * 0.9), w, h], fill=(96, 92, 80))
        for k in range(9):
            ox = rng.uniform(0, w)
            d.ellipse([ox - 14, h * 0.9 - 8, ox + 14, h * 0.9 + 6], fill=(150, 140, 120), outline=ink)
        for k in range(30):
            bx_, by_ = dx + rng.uniform(-6, 12), dy - rng.uniform(20, 300)
            r_ = rng.uniform(2, 6)
            d.ellipse([bx_ - r_, by_ - r_, bx_ + r_, by_ + r_], outline=(220, 224, 220), width=1)
    if kind in ("dhow", "creek", "port"):
        d.rectangle([0, int(h * 0.7), w, h], fill=(150, 150, 140))
        for i in range(int(h * 0.7), h, 9):
            d.line([(0, i), (w, i + rng.uniform(-3, 3))], fill=(120, 122, 116), width=2)
        bx, by = w * (0.5 if kind != "creek" else 0.62), h * 0.74
        d.polygon([(bx - w * 0.28, by - 30), (bx + w * 0.3, by - 40), (bx + w * 0.2, by + 18), (bx - w * 0.2, by + 18)], fill=(98, 76, 52), outline=ink)
        d.line([(bx, by - 30), (bx - 10, by - h * 0.5)], fill=ink, width=5)
        d.polygon([(bx - 10, by - h * 0.5), (bx + w * 0.22, by - h * 0.12), (bx - w * 0.06, by - 40)], fill=(226, 214, 188), outline=ink)
        hatch((bx - w * 0.2, by - 20, bx + w * 0.2, by + 16), 8, (70, 54, 38))

    if kind == "skyline":
        d.rectangle([0, int(h * 0.8), w, h], fill=(140, 140, 132))
        for i in range(14):
            bw = rng.uniform(30, 70); bh = rng.uniform(0.15, 0.45) * h; bx = rng.uniform(0, w - bw)
            d.rectangle([bx, h * 0.8 - bh, bx + bw, h * 0.8], fill=(150, 146, 136), outline=ink, width=2)
        cx = w * 0.5
        d.polygon([(cx - 26, h * 0.8), (cx - 8, h * 0.08), (cx + 8, h * 0.08), (cx + 26, h * 0.8)], fill=(176, 172, 160), outline=ink)
        d.line([(cx, h * 0.08), (cx, h * 0.0)], fill=ink, width=3)
    if kind == "oil":
        d.rectangle([0, int(h * 0.7), w, h], fill=(150, 150, 140))
        bx = w * 0.5
        d.polygon([(bx - 70, h * 0.7), (bx, h * 0.15), (bx + 70, h * 0.7)], outline=ink, width=5)
        for k in range(1, 6):
            y = lerp(h * 0.15, h * 0.7, k / 6); half = 70 * k / 6
            d.line([(bx - half, y), (bx + half, y)], fill=ink, width=3)
        d.rectangle([bx - 120, h * 0.68, bx + 120, h * 0.72], fill=(90, 80, 70))
    if kind == "plane":
        cx, cy = w * 0.5, h * 0.4
        d.ellipse([cx - 220, cy - 26, cx + 220, cy + 26], fill=(200, 196, 188), outline=ink, width=3)
        d.polygon([(cx - 40, cy), (cx + 60, cy), (cx - 60, cy + 130), (cx - 120, cy + 130)], fill=(186, 182, 174), outline=ink)
        d.polygon([(cx + 170, cy - 10), (cx + 220, cy - 100), (cx + 240, cy - 100), (cx + 210, cy)], fill=(186, 182, 174), outline=ink)
    a = np.array(im, np.float32) + _noise(h, w, 2, rng)[..., None] * 9
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


# ------------------------------------------------------------------ backgrounds
def crimson_bg(img, color=(150, 18, 26)):
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2))
    k = np.clip(1.05 - r * 0.75, 0.25, 1.05)
    tex = np.array(paper_texture((200, 200, 200), 7, False), np.float32) / 200
    a = np.array(color, np.float32)[None, None, :] * k[..., None] * tex
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))

def glass_bg(img):
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot((xx - W * 0.5) / W, (yy - H * 0.35) / H)
    base = np.array([10, 22, 52], np.float32)
    top = np.array([28, 58, 120], np.float32)
    k = np.clip(1 - r * 1.6, 0, 1)[..., None]
    img.paste(Image.fromarray((base * (1 - k) + top * k).astype(np.uint8)))

def pearl(img, x, y, r, p=1.0):
    """A shiny pearl (used in the Dubai example)."""
    if p <= 0:
        return
    r = r * back_out(p)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    steps = 40
    for i in range(steps):
        k = i / steps
        rr = r * (1 - k)
        c = mix((176, 168, 170), (255, 252, 246), k ** 0.7)
        cx, cy = x - r * 0.25 * k, y - r * 0.3 * k
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=rgba(c, p))
    glow = ov.filter(ImageFilter.GaussianBlur(r * 0.6))
    _paste(img, glow)
    _paste(img, ov)


# ------------------------------------------------------------------ shot styles
def map_shot(img, c, cam_from, cam_to=None, highlights=(), labels=(), pins=(), routes=(), style="vintage",
             year=None, stamp_spec=None, distance=None, move=(0.0, 1.0)):
    """Vintage map. c = shot context (see Doc). highlights: [{"area", "at", "color"}], labels: [(lon, lat, text, at, kw)],
       pins: [(lon, lat, label, at)], routes: [([(lon, lat), ...], at, dur, kw)], year: (text, at),
       stamp_spec: (x, y, text, at, kw), distance: (a, b, label, at)."""
    t, T = c["t"], c["T"]
    m0, m1 = move
    cam = cam_move(cam_from, cam_to or cam_from, (t / c["dur"] - m0) / max(0.01, m1 - m0))
    hls = [dict(h, p=prog(t, h.get("at", 0), h.get("fade", 0.6))) for h in highlights]
    draw_map(img, cam, hls, style, T)
    for pts, at, dur, kw in routes:
        route(img, cam, pts, prog(t, at, dur), **kw)
    for lon, lat, label, at in pins:
        pin(img, cam, lon, lat, label, prog(t, at, 0.4), T=T)
    for lon, lat, txt, at, kw in labels:
        map_label(img, cam, lon, lat, txt, prog(t, at, 0.5), **kw)
    if distance:
        a, b, label, at = distance
        distance_line(img, cam, a, b, label, prog(t, at, 1.2))
    if year:
        year_chip(img, year[0], prog(t, year[1], 0.5))
    if stamp_spec:
        x, y, txt, at, kw = stamp_spec
        stamp(img, x * U, y * U, txt, prog(t, at, 0.5), **kw)

def board_shot(img, c, title, photos=(), stamp_spec=None, underline=True, title_at=0.2, subtitle=None):
    """Evidence board. photos: [(PIL image, cx, cy, width, at, angle, caption)] in 1920x1080 units."""
    t = c["t"]
    img.paste(paper_texture(CREAM, 11, True))
    zoom = 1 + 0.035 * ease(t / c["dur"])
    f = font("type", 64)
    tx = W * (0.68 if photos else 0.5)
    ty = H * 0.28
    lines = wrap_text(title, f, W * (0.5 if photos else 0.8))
    typed = int(len(title) * clamp((t - title_at) / max(0.5, len(title) * 0.045)))
    lh = 78 * U
    for i, ln in enumerate(lines):
        shown = ln[:max(0, typed)]
        typed -= len(ln) + 1
        if shown:
            draw_text(img, (tx, ty + i * lh), shown, f, INK, "mm", spacing=3 * U)
    yb = ty + (len(lines) - 1) * lh
    if underline:
        tw = max(text_w(l, f, 3 * U) for l in lines)
        marker_underline(img, tx - tw / 2, tx + tw / 2, yb + 46 * U, prog(t, title_at + len(title) * 0.045, 0.5))
    if subtitle:
        draw_text(img, (tx, yb + 100 * U), subtitle, font("italic", 46, 500), INK, "mm", alpha=prog(t, title_at + 1.0))
    for ph, cx, cy, w, at, ang, cap in photos:
        polaroid(img, ph, cx * U, cy * U, w, prog(t, at, 0.7), ang, cap)
    if stamp_spec:
        x, y, txt, at, kw = stamp_spec
        stamp(img, x * U, y * U, txt, prog(t, at, 0.5), **kw)
    if zoom != 1:
        z = img.resize((int(W * zoom), int(H * zoom)), Image.BILINEAR)
        img.paste(z.crop(((z.width - W) // 2, (z.height - H) // 2, (z.width - W) // 2 + W, (z.height - H) // 2 + H)))

def slam_shot(img, c, word, pre=None, color=(150, 18, 26), graphic=None, at=0.35):
    """One huge word slammed in. pre = small line above it. graphic(img, c) draws behind the word."""
    t = c["t"]
    crimson_bg(img, color)
    if graphic:
        graphic(img, c)
    if pre:
        draw_text(img, (W / 2, H * 0.3), pre.upper(), font("serif", 40, 600), CREAM, "mm", spacing=6 * U, alpha=prog(t, 0.05, 0.4))
    p = prog(t, at, 0.01)
    if p > 0:
        k = (t - at)
        s = lerp(1.35, 1.0, ease_out(k / 0.25))
        f = font("serif", 230 * s, 900)
        dx = math.sin(k * 70) * 10 * U * max(0, 1 - k / 0.3)
        draw_text(img, (W / 2 + dx, H * 0.52), word.upper(), f, CREAM, "mm", shadow=(0, 10 * U, 18 * U))

def card_shot(img, c, txt, size=72, at=0.2):
    """One elegant italic sentence on parchment, fading in phrase by phrase."""
    t = c["t"]
    img.paste(paper_texture(PAPER, 21, True))
    f = font("italic", size, 500)
    lines = wrap_text(txt, f, W * 0.72)
    lh = size * 1.35 * U
    y0 = H / 2 - (len(lines) - 1) * lh / 2
    for i, ln in enumerate(lines):
        draw_text(img, (W / 2, y0 + i * lh), ln, f, INK, "mm", alpha=prog(t, at + i * 0.6, 0.8))

def sober_shot(img, c, txt, size=54, at=0.3):
    """Plain white serif text on black. For tragic or serious lines: no effects, slow fade."""
    t = c["t"]
    img.paste((8, 8, 8), (0, 0, W, H))
    f = font("serif", size, 400)
    lines = wrap_text(txt, f, W * 0.7)
    lh = size * 1.5 * U
    y0 = H / 2 - (len(lines) - 1) * lh / 2
    for i, ln in enumerate(lines):
        draw_text(img, (W / 2, y0 + i * lh), ln, f, (236, 236, 236), "mm", alpha=prog(t, at, 1.2))

def photo_shot(img, c, photo, zoom=(1.0, 1.12), focus=(0.5, 0.5), caption=None):
    """Full-screen archive photo with a slow push-in. photo: PIL image (graded with load_photo)."""
    t = c["t"]
    z = lerp(zoom[0], zoom[1], ease(t / c["dur"]))
    img.paste(cover(photo, W, H, z, *focus))
    if caption:
        draw_text(img, (60 * U, H - 60 * U), caption, font("type", 32), CREAM, "lm", alpha=prog(t, 0.4), shadow=(0, 2, 4))

def vintage_shot(img, c, photo, caption=None, zoom=(1.0, 1.1), focus=(0.5, 0.5), scratches=True):
    """VINTAGE: old-film look. Archive photo with slow push-in, gate weave, scratches, dust and an elegant
    italic place/date caption (e.g. "Dubai Creek, 1950s"). photo: PIL image (graded with load_photo)."""
    t = c["t"]
    z = lerp(zoom[0], zoom[1], ease(t / c["dur"]))
    k = int(c["T"] * 12)
    rng = np.random.default_rng(k)
    jx, jy = rng.normal(0, 1.2 * U), rng.normal(0, 1.2 * U)      # gate weave
    fr = cover(photo, W + 8, H + 8, z, *focus)
    img.paste(fr, (int(-4 + jx), int(-4 + jy)))
    if scratches:
        d = ImageDraw.Draw(img)
        for _ in range(rng.integers(1, 4)):
            x = rng.uniform(0, W)
            d.line([(x, 0), (x + rng.normal(0, 6), H)], fill=(235, 230, 215) if rng.random() < 0.6 else (40, 36, 30),
                   width=max(1, int(rng.uniform(1, 2.5) * U)))
        for _ in range(rng.integers(3, 9)):
            x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(1.5, 5) * U
            d.ellipse([x - r, y - r * rng.uniform(0.5, 1.5), x + r, y + r], fill=(20, 18, 15) if rng.random() < 0.7 else (240, 236, 222))
    # gentle darkening at the edges and bottom (old lenses + keeps captions readable on bright photos)
    a = np.asarray(img, np.float32)
    yy = np.linspace(0, 1, H)[:, None, None]
    a *= 1 - 0.45 * np.clip((yy - 0.62) / 0.38, 0, 1) ** 1.5
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))
    if caption:
        draw_text(img, (W - 70 * U, H - 70 * U), caption, font("italic", 44, 500), (245, 240, 228), "rm",
                  alpha=prog(t, 0.5, 0.9), shadow=(0, 2 * U, 8 * U))

def vox_shot(img, c, photo, caption, color=(178, 40, 30), panel=0.36, side="left", at=0.15, bg=CREAM, sub=None):
    """VOX-STYLE: a flat colour panel slides in with a short caption ("He noticed"), next to a photo.
    If photo has transparency (a cut-out person/object PNG), it sits on the paper with a drop shadow;
    otherwise it fills the rest of the frame with a slow push-in."""
    t = c["t"]
    pw = int(W * panel)
    img.paste(paper_texture(bg, 31, False))
    k = ease_out(prog(t, 0.0, 0.5))
    ox = pw if side == "left" else 0                      # photo area
    aw = W - pw
    zoom = lerp(1.0, 1.08, ease(t / c["dur"]))
    if photo.mode == "RGBA":
        ph = photo.copy()
        s = min(aw * 0.85 / ph.width, H * 0.92 / ph.height) * zoom
        ph = ph.resize((int(ph.width * s), int(ph.height * s)), Image.LANCZOS)
        x = ox + (aw - ph.width) // 2
        y = H - ph.height
        sh = Image.new("RGBA", ph.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 120), (0, 0), ph.split()[3])
        sh = sh.filter(ImageFilter.GaussianBlur(14 * U))
        img.paste(sh, (x + int(18 * U), y + int(10 * U)), sh)
        img.paste(ph, (x, y), ph)
    else:
        img.paste(cover(photo, aw, H, zoom, 0.5, 0.5), (ox, 0))
    px = int(-pw * (1 - k)) if side == "left" else int(W - pw + pw * (1 - k))
    img.paste(color, (px, 0, px + pw, H))
    ImageDraw.Draw(img).rectangle([px + (pw if side == "left" else 0) - int(3 * U), 0,
                                   px + (pw if side == "left" else 0) + int(3 * U), H], fill=(20, 16, 14))
    f = font("bold", 66, 700)
    lines = wrap_text(caption, f, pw * 0.74)
    words_total = sum(len(l.split()) for l in lines)
    shown = int(clamp((t - at) / 0.22, 0, words_total + 0.99))
    lh = 84 * U
    y0 = H / 2 - (len(lines) - 1) * lh / 2 - (40 * U if sub else 0)
    for i, ln in enumerate(lines):
        ws = ln.split()
        take = max(0, min(len(ws), shown))
        shown -= len(ws)
        if take:
            draw_text(img, (px + pw * 0.13, y0 + i * lh), " ".join(ws[:take]), f, WHITE, "lm")
    if sub:
        draw_text(img, (px + pw * 0.13, y0 + len(lines) * lh + 10 * U), sub, font("serif", 46, 500),
                  (255, 230, 220), "lm", alpha=prog(t, at + words_total * 0.22 + 0.2))

def diagram_shot(img, c, nodes, links, title=None):
    """Glowing node diagram. nodes: {key: (x, y, label, at, color)}, links: [(a, b, at, dashed)] in 1920x1080 units."""
    t = c["t"]
    glass_bg(img)
    if title:
        draw_text(img, (W / 2, 110 * U), title, font("bold", 50, 700), WHITE, "mm", alpha=prog(t, 0.1))
    ov = _overlay()
    d = ImageDraw.Draw(ov)
    for a, b, at, dashed in links:
        p = prog(t, at, 0.6)
        if p <= 0:
            continue
        (ax, ay), (bx, by) = [(nodes[k][0] * U * 2, nodes[k][1] * U * 2) for k in (a, b)]
        ex, ey = lerp(ax, bx, p), lerp(ay, by, p)
        col = rgba((120, 190, 255), 0.9)
        if dashed:
            n = int(math.dist((ax, ay), (ex, ey)) / 28)
            for i in range(n):
                if i % 2 == 0:
                    d.line([(lerp(ax, ex, i / max(1, n)), lerp(ay, ey, i / max(1, n))),
                            (lerp(ax, ex, (i + 1) / max(1, n)), lerp(ay, ey, (i + 1) / max(1, n)))], fill=col, width=int(4 * U * 2))
        else:
            d.line([(ax, ay), (ex, ey)], fill=col, width=int(4 * U * 2))
    glow = ov.filter(ImageFilter.GaussianBlur(10))
    _paste(img, glow.reduce(2))
    _flatten(img, ov)
    for key, (x, y, label, at, col) in nodes.items():
        p = prog(t, at, 0.4)
        if p <= 0:
            continue
        f = font("bold", 40, 600)
        tw = text_w(label, f) + 60 * U
        box = Image.new("RGBA", img.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        x, y = x * U, y * U
        bd.rounded_rectangle([x - tw / 2, y - 38 * U, x + tw / 2, y + 38 * U], radius=int(16 * U),
                             fill=rgba((16, 30, 66), 0.9 * p), outline=rgba(col, p), width=int(3 * U))
        _paste(img, box.filter(ImageFilter.GaussianBlur(14 * U)))
        _paste(img, box)
        draw_text(img, (x, y), label, f, WHITE, "mm", alpha=p)

def timeline_shot(img, c, events, span=None):
    """Years along a line. events: [(year_text, label, at)] or [(year_text, label, at, photo)].
    With photos, every event gets a small polaroid above its year and all events stay on screen."""
    t = c["t"]
    img.paste(paper_texture(PAPER, 31, True))
    n = len(events)
    has_photos = any(len(e) > 3 and e[3] is not None for e in events)
    if has_photos:
        gap = min(560 * U, W * 0.72 / max(1, n - 1))
        x0 = W / 2 - (n - 1) * gap / 2
        y = H * 0.66
    else:
        gap = 520 * U
        focus = max([i for i, e in enumerate(events) if t >= e[2]] or [0])
        x0 = W * 0.22 - max(0, focus - 1) * gap
        y = H * 0.55
    ov = _overlay()
    d = ImageDraw.Draw(ov)
    d.line([((x0 - 200 * U) * 2, y * 2), ((x0 + (n - 1) * gap + 300 * U) * 2, y * 2)], fill=rgba(INK, 0.8), width=int(5 * U * 2))
    _flatten(img, ov)
    for i, ev in enumerate(events):
        yr, label, at = ev[:3]
        photo = ev[3] if len(ev) > 3 else None
        p = prog(t, at, 0.5)
        x = x0 + i * gap
        if photo is not None:
            polaroid(img, photo, x, y - 330 * U, 330, prog(t, at - 0.15, 0.6), angle=(-4, 3, -2, 4)[i % 4], from_dir=(0, -1))
        pin_r = 16 * U * back_out(p)
        ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dd = ImageDraw.Draw(ov)
        dd.ellipse([x - pin_r, y - pin_r, x + pin_r, y + pin_r], fill=rgba(RED, p), outline=rgba(CREAM, p), width=int(4 * U))
        _paste(img, ov)
        yy = y - (75 if photo is not None else 90) * U
        draw_text(img, (x, yy), yr, font("serif", 70 if photo is not None else 84, 800), RED, "mm", alpha=p)
        f = font("italic", 40, 500)
        for j, ln in enumerate(wrap_text(label, f, gap * 0.85)):
            draw_text(img, (x, y + 70 * U + j * 52 * U), ln, f, INK, "mm", alpha=prog(t, at + 0.2, 0.5))


def sequence_shot(img, c, parts, xfade=0.45):
    """Several styles inside ONE narration line, e.g. a real photo that dissolves into an animation.
    parts: [(start_fraction, style_function, kwargs), ...] - start fractions of the line length, first = 0."""
    t, d = c["t"], c["dur"]
    starts = [f * d for f, _, _ in parts] + [d]
    def run(k):
        out = Image.new("RGB", img.size)
        c2 = dict(c, t=t - starts[k], dur=starts[k + 1] - starts[k])
        parts[k][1](out, c2, **parts[k][2])
        return out
    k = max(i for i in range(len(parts)) if starts[i] <= t or i == 0)
    frame = run(k)
    if k + 1 < len(parts) and starts[k + 1] - t < xfade:
        nxt_c = dict(c, t=0.0, dur=starts[k + 2] - starts[k + 1])
        nxt = Image.new("RGB", img.size); parts[k + 1][1](nxt, nxt_c, **parts[k + 1][2])
        frame = Image.blend(frame, nxt, ease(1 - (starts[k + 1] - t) / xfade))
    img.paste(frame)


def _sepia(img, amount=1.0):
    g = np.asarray(img.convert("L"), np.float32)
    warm = np.array([1.06, 0.98, 0.84], np.float32)
    a = np.clip(g[..., None] * warm, 0, 255)
    if amount < 1:
        a = a * amount + np.asarray(img, np.float32) * (1 - amount)
    img.paste(Image.fromarray(a.astype(np.uint8)))


def _dhow(d, x, y, s, ang=0.0, ink=(40, 32, 26), sail=(236, 228, 210)):
    """Draw a dhow (traditional Gulf sailing boat) with its keel at (x, y), scale s."""
    ca, sa = math.cos(ang), math.sin(ang)
    P = lambda px, py: (x + (px * ca - py * sa) * s, y + (px * sa + py * ca) * s)
    d.polygon([P(-120, -18), P(125, -30), P(95, 8), P(-90, 8)], fill=ink)                      # hull
    d.line([P(-120, -18), P(125, -30)], fill=(90, 74, 58), width=max(1, int(3 * s)))
    d.line([P(10, -18), P(18, -190)], fill=ink, width=max(2, int(5 * s)))                        # mast
    d.polygon([P(18, -190), P(-95, -30), P(95, -45)], fill=sail, outline=ink)                     # lateen sail
    d.line([P(-110, -12), P(140, -205)], fill=ink, width=max(2, int(4 * s)))                       # yard


def anim_shot(img, c, kind, caption=None, vintage=True):
    """Animated drawn scenes in an archive look (pair them with real photos via sequence_shot).
    kind: "diver"  - a pearl diver drops down a rope to the seabed, bubbles rising, oysters below
          "creek"  - dhows sail along a creek town, then a big cargo ship comes in
          "dhows"  - a fleet of dhows sailing on open sea"""
    t, dur = c["t"], c["dur"]
    rng = np.random.default_rng(7)
    d = ImageDraw.Draw(img)
    ink = (40, 32, 26)
    if kind == "diver":
        for i in range(0, H, 4):                                                       # water, light to dark
            d.line([(0, i), (W, i)], fill=mix((150, 168, 166), (36, 50, 54), (i / H) ** 0.8), width=4)
        for k in range(5):                                                             # light rays
            x0 = W * (0.15 + 0.18 * k) + math.sin(t * 0.6 + k) * 40 * U
            ov = _overlay(); od = ImageDraw.Draw(ov)
            od.polygon([(x0 * 2, 0), ((x0 + 60 * U) * 2, 0), ((x0 + 260 * U) * 2, H * 1.6), ((x0 + 120 * U) * 2, H * 1.6)],
                       fill=(255, 255, 240, 22))
            _flatten(img, ov)
        d = ImageDraw.Draw(img)
        bx = W * 0.5 + math.sin(t * 0.8) * 6 * U                                        # boat hull seen from below
        d.polygon([(bx - 520 * U, 0), (bx + 520 * U, 0), (bx + 420 * U, 70 * U), (bx - 420 * U, 70 * U)], fill=(28, 22, 18))
        rope_x = bx + 140 * U
        d.line([(rope_x, 70 * U), (rope_x, H * 0.9)], fill=(205, 196, 170), width=int(4 * U))
        sea_y = H * 0.86                                                               # seabed + oysters
        d.rectangle([0, sea_y, W, H], fill=(70, 66, 56))
        for k in range(16):
            ox, oy = rng.uniform(0, W), sea_y + rng.uniform(-8, 30) * U
            d.ellipse([ox - 26 * U, oy - 12 * U, ox + 26 * U, oy + 10 * U], fill=(150, 140, 118), outline=ink, width=int(2 * U))
        Q = 2.2 * U                                                                     # diver drawing scale
        k = ease(clamp(t / max(1.0, dur * 0.8)))                                        # diver goes down the rope
        dy = lerp(H * 0.42, sea_y - 60 * U, k)
        dx = rope_x - 70 * U
        kick = math.sin(t * 6) * 0.35
        body = (34, 30, 28)
        d.ellipse([dx - 26 * Q, dy - 26 * Q, dx + 26 * Q, dy + 26 * Q], fill=body)                       # head (going down)
        d.polygon([(dx - 22 * Q, dy - 10 * Q), (dx + 22 * Q, dy - 10 * Q), (dx + 30 * Q, dy - 150 * Q), (dx - 18 * Q, dy - 155 * Q)], fill=body)
        for sgn, ph in ((-1, 0), (1, math.pi)):                                                          # kicking legs
            a = kick * math.sin(t * 6 + ph)
            hx, hy = dx + sgn * 8 * Q, dy - 150 * Q
            d.line([(hx, hy), (hx + math.sin(a) * 120 * Q, hy - math.cos(a) * 120 * Q)], fill=body, width=int(18 * Q))
        d.line([(dx + 10 * Q, dy - 20 * Q), (rope_x, dy + 10 * Q)], fill=body, width=int(14 * Q))        # arm on rope
        d.line([(dx - 10 * Q, dy - 20 * Q), (dx - 70 * Q, dy + 50 * Q)], fill=body, width=int(14 * Q))  # arm reaching down
        d.ellipse([dx - 70 * Q - 16 * Q, dy + 42 * Q, dx - 70 * Q + 16 * Q, dy + 66 * Q], fill=(120, 110, 90))  # basket
        for j in range(26):                                                              # bubbles rise from the diver
            age = (t * 0.9 + j / 26) % 1.0
            bxj = dx + 10 * Q + math.sin(j * 3.1 + t * 2) * 22 * Q
            byj = dy - 30 * Q - age * (dy - 80 * Q)
            r = (3 + (j % 4) * 2) * Q
            d.ellipse([bxj - r, byj - r, bxj + r, byj + r], outline=(230, 236, 232), width=max(1, int(2 * Q)))
    elif kind in ("creek", "dhows"):
        hor = H * (0.5 if kind == "creek" else 0.45)
        for i in range(0, int(hor), 4):
            d.line([(0, i), (W, i)], fill=mix((214, 206, 186), (236, 230, 214), i / hor), width=4)
        d.ellipse([W * 0.78, H * 0.1, W * 0.78 + 110 * U, H * 0.1 + 110 * U], fill=(246, 240, 226))   # sun
        if kind == "creek":                                                             # creek-side town with wind towers
            x = -40 * U
            r2 = np.random.default_rng(3)
            while x < W:
                bw, bh = r2.uniform(90, 200) * U, r2.uniform(60, 140) * U
                d.rectangle([x, hor - bh, x + bw, hor], fill=(176, 162, 136), outline=(120, 106, 86))
                if r2.random() < 0.45:
                    tw = 34 * U
                    d.rectangle([x + bw * 0.3, hor - bh - 70 * U, x + bw * 0.3 + tw, hor - bh], fill=(160, 146, 120), outline=(120, 106, 86))
                for wx in range(int(x + 15 * U), int(x + bw - 20 * U), int(40 * U)):
                    d.rectangle([wx, hor - bh * 0.6, wx + 12 * U, hor - bh * 0.6 + 22 * U], fill=(110, 96, 78))
                if r2.random() < 0.2:
                    d.line([(x + bw * 0.7, hor - bh), (x + bw * 0.7, hor - bh - 110 * U)], fill=(90, 80, 64), width=int(6 * U))
                    for k in range(5):
                        a = -math.pi / 2 + (k - 2) * 0.5
                        d.line([(x + bw * 0.7, hor - bh - 110 * U),
                                (x + bw * 0.7 + math.cos(a + 0.9) * 60 * U, hor - bh - 110 * U + math.sin(a + 0.9) * 40 * U + 30 * U)],
                               fill=(90, 80, 64), width=int(5 * U))
                x += bw + r2.uniform(0, 30) * U
        for i in range(int(hor), H, 4):                                                  # water
            d.line([(0, i), (W, i)], fill=mix((178, 170, 150), (120, 112, 96), (i - hor) / (H - hor)), width=4)
        for k in range(40):                                                              # moving wave strokes
            wy = hor + (k / 40) ** 1.6 * (H - hor)
            wx = (rng.uniform(0, W) + t * 40 * U * (1 + k / 20)) % (W + 200 * U) - 100 * U
            ln = (30 + k * 2) * U
            d.line([(wx, wy), (wx + ln, wy)], fill=(214, 206, 186), width=max(1, int((1 + k / 15) * U)))
        boats = ([(0.12, 0.62, 0.9, 60), (0.3, 0.8, 1.3, 50)] if kind == "creek"
                 else [(0.1, 0.58, 0.8, 55), (0.35, 0.7, 1.1, 45), (0.6, 0.82, 1.5, 38)])
        for x0, yf, sc, spd in boats:                                                     # dhows sail left to right
            delay = x0
            x = W * x0 + t * spd * U * sc
            y = H * yf + math.sin(t * 2.2 + delay * 9) * 5 * U * sc
            _dhow(d, x, y, sc * U, math.sin(t * 1.8 + delay * 5) * 0.03)
        if kind == "creek":                                                             # the big cargo ship comes in
            k = ease(clamp((t - dur * 0.35) / (dur * 0.6)))
            sx = lerp(W + 700 * U, W * 0.52, k)
            sy = H * 0.68 + math.sin(t * 1.4) * 3 * U
            L = 620 * U
            d.polygon([(sx - L / 2, sy - 70 * U), (sx + L / 2, sy - 70 * U), (sx + L / 2 - 50 * U, sy), (sx - L / 2 + 30 * U, sy)], fill=ink)
            for k2 in range(6):
                d.rectangle([sx - L * 0.32 + k2 * 62 * U, sy - 120 * U, sx - L * 0.32 + k2 * 62 * U + 55 * U, sy - 70 * U],
                            fill=((120, 96, 70), (90, 100, 104), (140, 120, 90))[k2 % 3], outline=ink)
            d.rectangle([sx + L * 0.28, sy - 170 * U, sx + L * 0.42, sy - 70 * U], fill=(214, 206, 186), outline=ink, width=int(3 * U))
            d.rectangle([sx + L * 0.33, sy - 230 * U, sx + L * 0.37, sy - 170 * U], fill=ink)
            for j in range(6):                                                           # funnel smoke
                age = (t * 0.5 + j / 6) % 1
                r = (14 + age * 40) * U
                cx, cy = sx + L * 0.35 + age * 90 * U, sy - 240 * U - age * 120 * U
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=mix((110, 104, 94), (214, 206, 186), age))
    if vintage:
        _sepia(img)
        z = 1.0 + 0.05 * ease(t / max(dur, 0.1))
        if z > 1.001:
            zz = img.resize((int(W * z), int(H * z)), Image.BILINEAR)
            img.paste(zz.crop(((zz.width - W) // 2, (zz.height - H) // 2, (zz.width - W) // 2 + W, (zz.height - H) // 2 + H)))
        r3 = np.random.default_rng(int(c["T"] * 12))
        d = ImageDraw.Draw(img)
        for _ in range(r3.integers(0, 3)):
            x = r3.uniform(0, W)
            d.line([(x, 0), (x + r3.normal(0, 5), H)], fill=(230, 224, 206), width=max(1, int(1.5 * U)))
        for _ in range(r3.integers(2, 7)):
            x, y, r = r3.uniform(0, W), r3.uniform(0, H), r3.uniform(1.5, 4) * U
            d.ellipse([x - r, y - r, x + r, y + r], fill=(24, 20, 16))
    if caption:
        draw_text(img, (W - 70 * U, H - 70 * U), caption, font("italic", 40, 500), (245, 240, 228), "rm",
                  alpha=prog(t, 0.4, 0.8), shadow=(0, 2 * U, 8 * U))


def flag(img, cx, cy, w, p, stripes, hoist=None, t=0.0, wave=True):
    """A waving flag. stripes: horizontal colours top to bottom; hoist: (colour, fraction) vertical band.
    UAE: stripes=[(0,115,47), WHITE, BLACK], hoist=((239,51,64), 0.25). Pops in with p (0..1)."""
    if p <= 0:
        return
    w = int(w * U); h = w // 2
    f = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(f)
    for i, col in enumerate(stripes):
        d.rectangle([0, i * h // len(stripes), w, (i + 1) * h // len(stripes)], fill=col)
    if hoist:
        d.rectangle([0, 0, int(w * hoist[1]), h], fill=hoist[0])
    a = np.asarray(f, np.float32)
    pad = int(h * 0.12)
    out = np.zeros((h + 2 * pad, w, 4), np.float32)
    xs = np.arange(w)
    amp = (xs / w) * pad * 0.9 if wave else xs * 0
    off = (np.sin(xs / w * 7 - t * 5) * amp).astype(int)
    shade = 1 + 0.12 * np.cos(xs / w * 7 - t * 5) * (xs / w)
    for x in range(w):
        out[pad + off[x]:pad + off[x] + h, x, :3] = a[:, x] * shade[x]
        out[pad + off[x]:pad + off[x] + h, x, 3] = 255
    fl = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
    k = back_out(clamp(p))
    fl = fl.resize((max(1, int(fl.width * k)), max(1, int(fl.height * k))), Image.BILINEAR)
    sh = Image.new("RGBA", fl.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 90), (0, 0), fl.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(8 * U))
    x, y = int(cx - fl.width / 2), int(cy - fl.height / 2)
    img.paste(sh, (x + int(8 * U), y + int(10 * U)), sh)
    img.paste(fl, (x, y), fl)
    d = ImageDraw.Draw(img)                                    # flag pole
    d.rectangle([x - int(6 * U), y + pad * k - 6 * U, x, y + fl.height + 60 * U * k], fill=(70, 60, 50))


def ships(img, cam, path, t, start=0.0, n=3, spacing=0.22, speed=0.08, size=1.0, color=(52, 44, 38)):
    """Little tankers / cargo ships that bob on the water and sail along path [(lon, lat), ...] on a map.
    They appear (fade in) one after another from `start` seconds; speed = fraction of the path per second."""
    pts = [cam.xy(lo, la) for lo, la in path]
    seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(seg) or 1
    def at(f):
        f = clamp(f) * total
        for i, L in enumerate(seg):
            if f <= L or i == len(seg) - 1:
                k = f / L if L else 0
                return lerp(pts[i][0], pts[i + 1][0], k), lerp(pts[i][1], pts[i + 1][1], k), \
                       math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
            f -= L
    ov = _overlay(); d = ImageDraw.Draw(ov)
    for j in range(n):
        tj = t - start - j * spacing / max(speed, 1e-3)
        if tj < 0:
            continue
        a_ = clamp(tj / 0.5)
        x, y, ang = at(min(1.0, tj * speed))
        y += math.sin(t * 3.2 + j * 1.7) * 3 * U                     # bobbing
        ang += math.sin(t * 2.4 + j) * 0.05
        L = 46 * U * size; Hh = 11 * U * size
        ca, sa = math.cos(ang), math.sin(ang)
        def P(px, py):
            return ((x + px * ca - py * sa) * 2, (y + px * sa + py * ca) * 2)
        d.line([P(-L * 1.9, 0), P(-L * 0.55, 0)], fill=rgba(WHITE, 0.55 * a_), width=int(4 * U * 2))        # wake
        d.polygon([P(-L * 0.5, -Hh * 0.5), P(L * 0.38, -Hh * 0.5), P(L * 0.55, 0), P(L * 0.38, Hh * 0.5), P(-L * 0.5, Hh * 0.5)],
                  fill=rgba(color, a_))
        d.polygon([P(-L * 0.45, -Hh * 0.32), P(-L * 0.22, -Hh * 0.32), P(-L * 0.22, Hh * 0.32), P(-L * 0.45, Hh * 0.32)],
                  fill=rgba(CREAM, a_))                                                                      # bridge
        d.line([P(-L * 0.12, 0), P(L * 0.3, 0)], fill=rgba(RED, a_), width=int(3 * U * 2))                   # deck pipe
    _flatten(img, ov)


# ------------------------------------------------------------------ timing + the whole documentary
def estimate_timing(lines, wps=2.6, pause=0.35, start=0.4):
    """Guess narration timing when there is no voiceover yet (about 2.6 words per second)."""
    out, t = [], start
    for ln in lines:
        dur = max(1.6, len(ln.split()) / wps)
        out.append({"start": round(t, 2), "end": round(t + dur, 2), "text": ln})
        t += dur + pause
    return out

def word_times(text, dur, lead=0.1):
    """Spread words across a line by length (good enough for kinetic captions)."""
    words = text.split()
    weights = [len(w) + 2 for w in words]
    total = sum(weights) or 1
    acc, out = 0, []
    for w, k in zip(words, weights):
        out.append((lead + (dur - lead) * acc / total, re.sub(r"[^\w'%,.$-]", "", w)))
        acc += k
    return out

class Doc:
    """blocks: list of dicts, one per narration line:
         {"style": map_shot, "args": {...}, "kinetic": True}
       timing: list of {"start","end","text"} (from align.py or estimate_timing), same length as blocks.
       Each block's picture runs from its start until the next block starts (or tail seconds after the last)."""

    def __init__(self, blocks, timing, tail=2.5, xfade=0.35, film_look=True):
        assert len(blocks) == len(timing), f"{len(blocks)} blocks but {len(timing)} timed lines"
        self.blocks, self.timing = blocks, timing
        self.starts = [0.0] + [tm["start"] for tm in timing[1:]]
        self.dur = timing[-1]["end"] + tail
        self.xfade, self.film_look = xfade, film_look

    def _render_block(self, i, T):
        b, tm = self.blocks[i], self.timing[i]
        start = self.starts[i]
        end = self.starts[i + 1] if i + 1 < len(self.blocks) else self.dur
        img = Image.new("RGB", (W, H))
        c = {"t": T - start, "T": T, "dur": end - start, "i": i, "text": tm["text"],
             "words": [(tt + (tm["start"] - start), w) for tt, w in word_times(tm["text"], tm["end"] - tm["start"])]}
        b["style"](img, c, **b.get("args", {}))
        if b.get("kinetic", False):
            kinetic(img, c["words"], c["t"], **b.get("kinetic_args", {}))
        return img

    def frame(self, T):
        i = max(j for j, s in enumerate(self.starts) if s <= T or j == 0)
        img = self._render_block(i, T)
        nxt = self.starts[i + 1] if i + 1 < len(self.blocks) else None
        if nxt is not None and nxt - T < self.xfade and not self.blocks[i + 1].get("cut"):
            k = 1 - (nxt - T) / self.xfade
            img = Image.blend(img, self._render_block(i + 1, nxt), ease(k))
        if self.film_look:
            film(img, T)
        fade = max(1 - T / 0.6, 1 - (self.dur - T) / 1.0, 0)
        if fade > 0:
            img = Image.blend(img, Image.new("RGB", img.size), clamp(fade))
        return img

    def render(self, out="doc_silent.mp4", t0=0.0, t1=None):
        t1 = t1 or self.dur
        ff = find_ffmpeg()
        cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-tune", "film", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p", out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        frames = range(int(t0 * FPS), int(t1 * FPS))
        global _DOC
        _DOC = self
        try:
            import multiprocessing as mp
            ctx = mp.get_context("fork")
            pool = ctx.Pool(max(1, (os.cpu_count() or 2) - 1))
            it = pool.imap(_frame_bytes, frames, chunksize=4)
        except (ValueError, OSError):
            pool, it = None, map(_frame_bytes, frames)
        for n, data in enumerate(it):
            proc.stdin.write(data)
            if n % (FPS * 5) == 0:
                print(f"  rendering {t0 + n / FPS:6.1f}s / {t1:.1f}s", flush=True)
        if pool:
            pool.close()
        proc.stdin.close()
        proc.wait()
        print("wrote", out)
        return out

    def stills(self, times=None, out="doc_stills.jpg", cols=3):
        if not times:
            times = [round((self.starts[i] + (self.starts[i + 1] if i + 1 < len(self.starts) else self.dur)) / 2, 2)
                     for i in range(len(self.blocks))]
        cw, ch = W // 3, H // 3
        rows = (len(times) + cols - 1) // cols
        sheet = Image.new("RGB", (cw * cols, ch * rows), (20, 20, 20))
        for k, t in enumerate(times):
            fr = self.frame(t).resize((cw, ch), Image.LANCZOS)
            ImageDraw.Draw(fr).text((8, 6), f"{t:.1f}s", fill=(255, 255, 0))
            sheet.paste(fr, ((k % cols) * cw, (k // cols) * ch))
        sheet.save(out, quality=88)
        print("wrote", out, "times:", times)
        return out

    def cli(self, name="doc", music=None, voiceover=None):
        """python video.py                 -> full render (+ music / voiceover) -> <name>.mp4
           python video.py stills          -> contact sheet, middle of every block
           python video.py stills 3 9.5    -> contact sheet at those times
           python video.py frame 12.5      -> one full-size PNG
           python video.py part 0 20       -> render only 0-20 s (quick test) -> <name>_part.mp4"""
        a = sys.argv[1:]
        if a and a[0] == "stills":
            self.stills([float(x) for x in a[1:]] or None, f"{name}_stills.jpg")
        elif a and a[0] == "frame":
            self.frame(float(a[1])).save(f"{name}_{float(a[1]):.1f}.png")
            print("wrote", f"{name}_{float(a[1]):.1f}.png")
        else:
            part = a and a[0] == "part"
            t0, t1 = (float(a[1]), float(a[2])) if part else (0.0, None)
            silent = self.render(f"{name}_silent.mp4", t0, t1)
            final = f"{name}_part.mp4" if part else f"{name}.mp4"
            if music or voiceover:
                from docaudio import mux
                wav = music() if callable(music) else music
                mux(silent, final, music=wav, vo=voiceover, offset=t0)
            else:
                os.replace(silent, final)
                print("wrote", final)

_DOC = None
def _frame_bytes(n):
    return _DOC.frame(n / FPS).tobytes()
