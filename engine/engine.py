import math, random, re, subprocess, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
G = "/usr/share/fonts/truetype/google-fonts/ofl/"
ANTON = G + "anton/Anton-Regular.ttf"
CARDO = G + "cardo/Cardo-Regular.ttf"
CARDO_I = G + "cardo/Cardo-Italic.ttf"
CARDO_B = G + "cardo/Cardo-Bold.ttf"
MONT = G + "montserrat/Montserrat[wght].ttf"
FREES = "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"
FREES_B = "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"

CREAM = (242, 232, 213)
DIM = (170, 160, 145)
GOLD = (206, 232, 64)  # verde-limão BellFM
CRIMSON = (205, 52, 58)
BG = (12, 10, 9)

_fc = {}
def font(path, size, wght=None):
    k = (path, size, wght)
    if k not in _fc:
        f = ImageFont.truetype(path, size)
        if wght:
            f.set_variation_by_axes([wght])
        _fc[k] = f
    return _fc[k]

def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3

def back(x):
    x = max(0.0, min(1.0, x))
    c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def rich(text, path, size, color=CREAM, maxw=920, wght=None, hl=GOLD, hl2=CRIMSON,
         spacing=1.18, tracking=0, glow=False):
    """{word} -> gold, [word] -> crimson. Centered, wrapped. Returns RGBA."""
    f = font(path, size, wght)
    stream = []
    for m in re.finditer(r"\{([^}]*)\}|\[([^\]]*)\]|([^{\[]+)", text):
        if m.group(1) is not None: stream.append((m.group(1), hl))
        elif m.group(2) is not None: stream.append((m.group(2), hl2))
        else: stream.append((m.group(3), color))
    merged, cur = [], []
    for s, c in stream:
        parts = s.split(" ")
        for i, p in enumerate(parts):
            if i > 0:
                if cur: merged.append(cur)
                cur = []
            if p: cur.append((p, c))
    if cur: merged.append(cur)
    def tw(s):
        if tracking:
            return sum(f.getlength(ch) + tracking for ch in s) - tracking
        return f.getlength(s)
    sp = f.getlength(" ")
    lines, line, lw = [], [], 0
    for wd in merged:
        wl = sum(tw(s) for s, _ in wd)
        if line and lw + sp + wl > maxw:
            lines.append((line, lw)); line, lw = [], 0
        lw = lw + (sp if line else 0) + wl
        line.append(wd)
    if line:
        lines.append((line, lw))
    asc, desc = f.getmetrics()
    lh = int(size * spacing)
    pad = 30
    width = int(max(l for _, l in lines)) + pad * 2
    height = lh * (len(lines) - 1) + asc + desc + pad * 2
    im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = pad
    for ln, l in lines:
        x = (width - l) / 2
        for i, wd in enumerate(ln):
            if i:
                x += sp
            for s, c in wd:
                if tracking:
                    for ch in s:
                        d.text((x, y), ch, font=f, fill=c)
                        x += f.getlength(ch) + tracking
                else:
                    d.text((x, y), s, font=f, fill=c)
                    x += f.getlength(s)
        y += lh
    if glow:
        g = im.filter(ImageFilter.GaussianBlur(14))
        a = g.getchannel("A").point(lambda v: int(v * 0.55))
        g.putalpha(a)
        out = Image.new("RGBA", im.size, (0, 0, 0, 0))
        out.alpha_composite(g); out.alpha_composite(im)
        im = out
    return im

class E:
    def __init__(self, img, cx, cy, t0, t1=None, anim="rise", dur=0.5, out=0.35):
        self.img, self.cx, self.cy, self.t0, self.t1 = img, cx, cy, t0, t1
        self.anim, self.dur, self.out = anim, dur, out
        self._a = {}
    def alpha_img(self, a):
        q = int(a * 40)
        if q not in self._a:
            im = self.img.copy()
            im.putalpha(im.getchannel("A").point(lambda v: v * q // 40))
            self._a[q] = im
        return self._a[q]
    def draw(self, fr, t):
        if t < self.t0:
            return
        p = (t - self.t0) / self.dur
        a = ease(p)
        if self.t1 is not None and t > self.t1:
            a *= 1 - ease((t - self.t1) / self.out)
        if a <= 0.01:
            return
        im = self.img
        dy = 0
        if self.anim == "rise":
            dy = (1 - ease(p)) * 60
        elif self.anim == "pop":
            s = 0.78 + 0.22 * back(p * 1.1)
            if abs(s - 1) > 0.004:
                im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BILINEAR)
            a = min(1.0, p * 3) if self.t1 is None or t <= self.t1 else a
        elif self.anim == "left":
            dx = -(1 - ease(p)) * 80
        q = int(a * 40)
        if q < 40:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: v * q // 40))
        dx = -(1 - ease(p)) * 80 if self.anim == "left" else 0
        x = int(self.cx - im.width / 2 + dx)
        y = int(self.cy - im.height / 2 + dy)
        sx, sy = max(-x, 0), max(-y, 0)
        if sx or sy:
            im = im.crop((sx, sy, im.width, im.height))
        im = im.crop((0, 0, min(im.width, W - max(x, 0)), min(im.height, H - max(y, 0))))
        fr.alpha_composite(im, (max(x, 0), max(y, 0)))

# ---------- background ----------
THEME = {'glow': (26, 34, 8), 'cy': 0.46}

def make_bg(seed):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2, H * THEME['cy']
    r = np.sqrt(((xx - cx) / W) ** 2 + ((yy - cy) / H * 1.1) ** 2)
    glow = np.clip(1 - r * 1.9, 0, 1) ** 2
    base = np.zeros((H, W, 3), np.float32)
    base[:] = BG
    base += glow[..., None] * np.array(THEME['glow'], np.float32)
    vign = np.clip(1 - (r * 1.25) ** 3, 0.25, 1)
    base *= vign[..., None]
    noise = rng.normal(0, 7, (H // 2, W // 2)).astype(np.float32)
    noise = np.kron(noise, np.ones((2, 2), np.float32))
    base += noise[..., None]
    a = np.clip(base, 0, 255).astype(np.uint8)
    im = Image.fromarray(a, "RGB").convert("RGBA")
    return im

BGS = None
def bgs():
    global BGS
    if BGS is None:
        BGS = [make_bg(0)]
    return BGS

class Dust:
    def __init__(self, n=55, seed=3):
        r = random.Random(seed)
        self.p = [(r.uniform(0, W), r.uniform(0, H), r.uniform(1.2, 3.6), r.uniform(8, 30), r.uniform(0, 6.28), r.uniform(0.15, 0.55)) for _ in range(n)]
    def draw(self, fr, T):
        d = ImageDraw.Draw(fr, "RGBA")
        for x, y, s, v, ph, al in self.p:
            yy = (y - v * T) % H
            xx = x + math.sin(T * 0.6 + ph) * 18
            a = int(255 * al * (0.6 + 0.4 * math.sin(T * 1.3 + ph)))
            d.ellipse((xx - s, yy - s, xx + s, yy + s), fill=(206, 232, 64, a))

DUST = Dust()
_LOGO = []
def get_logo():
    if not _LOGO:
        p = os.path.join(os.path.dirname(__file__), "..", "assets", "logo_bellfm.png")
        if os.path.exists(p):
            lg = Image.open(p).convert("RGBA")
            h = 110
            lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS)
            _LOGO.append(lg)
        else:
            _LOGO.append(None)
    return _LOGO[0]
TAG = None

def chrome(fr, T, total, label):
    global TAG
    d = ImageDraw.Draw(fr)
    # progress
    d.rectangle((0, 0, int(W * T / total), 7), fill=GOLD)
    if TAG is None or TAG[0] != label:
        TAG = (label, rich(label, MONT, 30, GOLD, wght=600, tracking=8))
    fr.alpha_composite(TAG[1], (int(W / 2 - TAG[1].width / 2), 170))
    d.line((W / 2 - 40, 245, W / 2 + 40, 245), fill=GOLD, width=2)
    logo = get_logo()
    if logo is not None:
        fr.alpha_composite(logo, (int(W / 2 - logo.width / 2), 40))

class Scene:
    def __init__(self, name, dur, label, elems, custom=None, custom_front=None):
        self.name, self.dur, self.label, self.elems = name, dur, label, elems
        self.custom, self.custom_front = custom, custom_front

def render_frame(sc, t, T0, total, fade_in=0.3, fade_out=0.3, Treal=None):
    T = T0 + t if Treal is None else Treal
    fr = bgs()[0].copy()
    DUST.draw(fr, T)
    if sc.custom:
        sc.custom(fr, t)
    for e in sc.elems:
        e.draw(fr, t)
    if sc.custom_front:
        sc.custom_front(fr, t)
    chrome(fr, T, total, sc.label)
    k = 1.0
    if t < fade_in:
        k = ease(t / fade_in)
    if t > sc.dur - fade_out:
        k = min(k, ease((sc.dur - t) / fade_out))
    rgb = fr.convert("RGB")
    if k < 0.999:
        a = np.asarray(rgb).astype(np.float32) * k
        rgb = Image.fromarray(a.astype(np.uint8))
    return rgb
