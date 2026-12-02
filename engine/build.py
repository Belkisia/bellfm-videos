"""Gera um episódio BellFM a partir de episodes/<id>.json.

Uso:  python3 engine/build.py episodes/mateus-01.json [--out out/] [--no-voice]

Precisa de ELEVENLABS_API_KEY no ambiente (nunca no código).
A voz é a "BellFM Voz" (ELEVENLABS_VOICE_ID, padrão abaixo).
"""
import argparse, json, os, subprocess, sys, wave, urllib.request
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from engine import *  # noqa

VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "qQx8VRj3y1IbrdwEnMj6")
MODEL_ID = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
SR = 44100
VO_START = 0.35
VO_TAIL = 0.65

FONTS = {"anton": ANTON, "mont": MONT, "cardo": CARDO, "cardo_i": CARDO_I,
         "cardo_b": CARDO_B, "hebrew": FREES_B, "greek": CARDO_I}
COLORS = {"cream": CREAM, "dim": DIM, "lime": GOLD, "red": CRIMSON}


def make_img(e):
    font = FONTS[e.get("font", "mont")]
    size = e.get("size", 50)
    color = COLORS[e.get("color", "cream")]
    kw = dict(maxw=e.get("maxw", 920 if font != ANTON else 980), glow=e.get("glow", False))
    if font == MONT:
        kw["wght"] = e.get("weight", 500)
    if font == ANTON:
        kw["spacing"] = 1.0
    if e.get("tracking"):
        kw["tracking"] = e["tracking"]
    return rich(e["text"], font, size, color, **kw)


# ---------- efeitos especiais reutilizáveis ----------
def fx_names_scroll(names, speed=140):
    cache = {}
    def draw(fr, t):
        if "im" not in cache:
            f = font(CARDO, 46)
            hh = 74 * len(names)
            im = Image.new("RGBA", (W, hh * 2), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            for rep in range(2):
                for i, n in enumerate(names):
                    x = 140 if i % 2 == 0 else W - 140 - f.getlength(n)
                    d.text((x, rep * hh + i * 74), n, font=f, fill=(242, 232, 213, 34))
            cache["im"], cache["hh"] = im, hh
        off = int((t * speed) % cache["hh"])
        fr.alpha_composite(cache["im"].crop((0, off, W, off + H)), (0, 0))
    return draw


def fx_counter(lines, end_t, label, fade_at):
    """Lista rolando + contador grande (ex.: 39 vezes 'gerou')."""
    n = len(lines)
    cache = {}
    def k_at(t):
        p = max(0.0, min(1.0, t / end_t))
        return int(n * p ** 1.6), p ** 1.6
    def back(fr, t):
        a = 1 - ease((t - fade_at) / 0.5)
        if a <= 0:
            return
        if "im" not in cache:
            f = font(CARDO, 50)
            im = Image.new("RGBA", (W, 80 * n + H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            for i, s in enumerate(lines):
                d.text((W / 2 - f.getlength(s) / 2, H * 0.55 + i * 80), s, font=f, fill=(242, 232, 213, 120))
            cache["im"] = im
            mask = Image.new("L", (W, H), 255)
            md = ImageDraw.Draw(mask)
            for yy in range(0, 420):
                md.line((0, yy, W, yy), fill=int(255 * max(0, (yy - 260) / 160)))
            cache["mask"] = mask
        _, p = k_at(t)
        off = int(p * 80 * n)
        crop = cache["im"].crop((0, off, W, off + H))
        al = Image.composite(crop.getchannel("A"), Image.new("L", (W, H), 0), cache["mask"])
        if a < 1:
            al = al.point(lambda v: int(v * a))
        crop.putalpha(al)
        fr.alpha_composite(crop, (0, 0))
    def front(fr, t):
        a = 1 - ease((t - fade_at) / 0.5)
        if a <= 0 or t < 0.2:
            return
        k, _ = k_at(t)
        key = ("n", k)
        if key not in cache:
            cache[key] = rich(str(k), ANTON, 200, GOLD, spacing=1.0, glow=True)
        if "lbl" not in cache:
            cache["lbl"] = rich(label, MONT, 44, CREAM, wght=600)
        box = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
        im = cache[key]
        box.alpha_composite(im, (W // 2 - im.width // 2, 10))
        box.alpha_composite(cache["lbl"], (W // 2 - cache["lbl"].width // 2, 270))
        if a < 1:
            box.putalpha(box.getchannel("A").point(lambda v: int(v * a)))
        fr.alpha_composite(Image.new("RGBA", (W, 420), (12, 10, 9, int(200 * a))), (0, 300))
        fr.alpha_composite(box, (0, 320))
    return back, front, k_at


def fx_arrow(x0, x1, y, t0):
    def draw(fr, t):
        p = ease((t - t0) / 1.0)
        if p <= 0:
            return
        d = ImageDraw.Draw(fr)
        d.line((x0, y, x0 + (x1 - x0) * p, y), fill=GOLD, width=4)
        if p > 0.95:
            d.polygon([(x1, y), (x1 - 18, y - 11), (x1 - 18, y + 11)], fill=GOLD)
    return draw


def fx_rules(rules):
    def draw(fr, t):
        d = ImageDraw.Draw(fr)
        for r in rules:
            p = ease((t - r["t0"]) / 0.6)
            if p > 0:
                L = r.get("half", 260) * p
                d.line((W / 2 - L, r["y"], W / 2 + L, r["y"]), fill=GOLD, width=2)
    return draw


def build_scene(sd):
    elems = [E(make_img(e), e.get("x", W // 2), e["y"], e["t0"], e.get("t1"), e.get("anim", "rise"))
             for e in sd.get("elements", [])]
    custom = front = None
    ticks = None
    fx = sd.get("fx")
    if fx:
        kind = fx["kind"]
        if kind == "names_scroll":
            custom = fx_names_scroll(fx["names"])
        elif kind == "counter":
            custom, front, ticks = fx_counter(fx["lines"], fx["end_t"], fx["label"], fx["fade_at"])
        elif kind == "arrow":
            custom = fx_arrow(fx["x0"], fx["x1"], fx["y"], fx["t0"])
        elif kind == "rules":
            custom = fx_rules(fx["rules"])
    sc = Scene(sd.get("name", "s"), sd["dur"], sd["label"], elems, custom=custom, custom_front=front)
    sc.ticks = ticks
    sc.booms = sd.get("booms", [])
    return sc


# ---------- voz ----------
VOICE_USED = set()
_KOKORO = []


def _resample(a, sr_in):
    n = int(len(a) * SR / sr_in)
    return np.interp(np.arange(n) * sr_in / SR, np.arange(len(a)), a).astype(np.float32)


def tts_kokoro(text, path):
    """Voz sintética gratuita (Kokoro, pt-BR), usada quando o ElevenLabs falha."""
    if not _KOKORO:
        mdir = os.path.expanduser("~/.cache/kokoro")
        os.makedirs(mdir, exist_ok=True)
        base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
        for fn in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
            fp = os.path.join(mdir, fn)
            if not os.path.exists(fp):
                subprocess.run(["curl", "-sSL", "-o", fp, base + fn], check=True)
        try:
            from kokoro_onnx import Kokoro
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages",
                            "kokoro-onnx", "soundfile"], check=True)
            from kokoro_onnx import Kokoro
        _KOKORO.append(Kokoro(os.path.join(mdir, "kokoro-v1.0.onnx"), os.path.join(mdir, "voices-v1.0.bin")))
    s, sr = _KOKORO[0].create(text, voice="pm_alex", speed=1.08, lang="pt-br")
    a = _resample(np.asarray(s, dtype=np.float32), sr)
    np.save(path, a)
    VOICE_USED.add("gratuita")
    return a


def tts(text, path):
    mode = os.environ.get("BELLFM_VOICE", "auto")
    if mode == "kokoro":
        return tts_kokoro(text, path)
    try:
        a = tts_eleven(text, path)
        VOICE_USED.add("bellfm")
        return a
    except Exception as e:  # sem chave, conta bloqueada, rede etc.
        if mode == "eleven":
            raise
        print(f"[voz] ElevenLabs indisponível ({str(e)[:120]}); usando voz gratuita", file=sys.stderr)
        os.environ["BELLFM_VOICE"] = "kokoro"
        return tts_kokoro(text, path)


def tts_eleven(text, path):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY ausente no ambiente")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}?output_format=pcm_24000"
    body = json.dumps({"text": text, "model_id": MODEL_ID, "language_code": "pt",
                       "voice_settings": {"stability": 0.45, "similarity_boost": 0.85, "style": 0.35,
                                          "use_speaker_boost": True}}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        pcm = r.read()
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    # o plano Creator entrega PCM a 24 kHz; reamostra para 44,1 kHz
    a = _resample(a, 24000)
    np.save(path, a)
    return a


# ---------- trilha ----------
def score(scenes, DUR, ST, TOT, voices, F):
    N = int(TOT * SR) + SR
    t = np.arange(N) / SR
    def pad(freqs, env):
        s = np.zeros(N)
        for i, f in enumerate(freqs):
            for det in (-0.6, 0.6):
                s += np.sin(2 * np.pi * (f + det) * t + i) / (1 + i * 0.5)
        return s * env
    minor = [73.42, 110, 146.83, 174.61, 220, 293.66]
    major = [73.42, 110, 146.83, 185.0, 220, 293.66]
    resolve = ST[-1] + 2.0 * F[-1]
    xf = np.clip((t - resolve) / 1.5, 0, 1)
    lfo = 0.75 + 0.25 * np.sin(2 * np.pi * t / 7)
    fade = np.clip(t / 2, 0, 1) * np.clip((TOT - t) / 3, 0, 1)
    mus = pad(minor, lfo * (1 - xf) * fade) + pad(major, 1.15 * lfo * xf * fade)
    mus = np.convolve(mus, np.ones(40) / 40, "same")
    mus /= np.abs(mus).max() + 1e-9
    fx = np.zeros(N)
    vo = np.zeros(N)
    rng = np.random.default_rng(1)
    def boom(at, g):
        i = int(at * SR)
        if i >= N:
            return
        L = min(int(2.2 * SR), N - i); tt = np.arange(L) / SR
        f = 45 + 60 * np.exp(-tt * 8)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2)
        nz = np.convolve(rng.normal(0, 1, L), np.ones(60) / 60, "same") * np.exp(-tt * 9) * 0.6
        fx[i:i + L] += (s + nz) * g
    def tick(at, g, f):
        i = int(at * SR); L = int(0.06 * SR)
        if i + L >= N:
            return
        tt = np.arange(L) / SR
        fx[i:i + L] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 80) * g
    for i, sc in enumerate(scenes):
        if i:
            boom(ST[i], 0.35)
        for b in sc.booms:
            boom(ST[i] + b * F[i], 0.55)
        if sc.ticks:
            prev = 0
            for fr in range(int(DUR[i] * 30)):
                tr = fr / 30
                k, _ = sc.ticks(tr / F[i])
                if k > prev:
                    for j in range(k - prev):
                        tick(ST[i] + tr + j * 0.012, 0.08, 1500 + k * 12)
                    prev = k
    for i, v in enumerate(voices):
        if v is None:
            continue
        x = v / (np.abs(v).max() + 1e-9)
        a = int((ST[i] + VO_START) * SR)
        vo[a:a + len(x)] += x[:N - a]
    env = np.convolve(np.abs(vo), np.ones(int(0.25 * SR)) / (0.25 * SR), "same")
    env = np.clip(env / 0.08, 0, 1)
    mix = vo * 0.92 + mus * 0.22 * (1 - 0.55 * env) + fx * 0.7 * (1 - 0.35 * env)
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix = mix[:int(TOT * SR)]
    mix /= np.abs(mix).max() * 1.05
    st = np.stack([mix, mix], 1)
    return (st * 32767).astype(np.int16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--out", default="out")
    ap.add_argument("--no-voice", action="store_true")
    a = ap.parse_args()
    ep = json.load(open(a.episode, encoding="utf-8"))
    os.makedirs(a.out, exist_ok=True)
    if ep.get("theme") == "manha":
        import engine as _e
        _e.THEME.update({"glow": (70, 52, 18), "cy": 0.72})
        _e.DUST.p = _e.DUST.p[:25]
    work = os.path.join(a.out, "work_" + ep["id"])
    os.makedirs(work, exist_ok=True)
    scenes = [build_scene(sd) for sd in ep["scenes"]]
    voices = []
    for i, sd in enumerate(ep["scenes"]):
        if a.no_voice or not sd.get("narration"):
            voices.append(None); continue
        p = os.path.join(work, f"vo_{i:02d}.npy")
        voices.append(np.load(p) if os.path.exists(p) else tts(sd["narration"], p))
    DUR = [max(sc.dur, (VO_START + len(v) / SR + VO_TAIL) if v is not None else 0) for sc, v in zip(scenes, voices)]
    F = [d / sc.dur for d, sc in zip(DUR, scenes)]
    ST = [sum(DUR[:i]) for i in range(len(DUR))]
    TOT = sum(DUR)
    parts = []
    for i, sc in enumerate(scenes):
        part = os.path.join(work, f"part_{i:02d}.mp4")
        parts.append(part)
        if os.path.exists(part):
            continue
        tmp = part.replace(".mp4", ".tmp.mp4")
        n = int(round(DUR[i] * FPS))
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "22",
                              "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS), tmp], stdin=subprocess.PIPE)
        for k in range(n):
            t = k / FPS
            p.stdin.write(render_frame(sc, t / F[i], ST[i], TOT, Treal=ST[i] + t).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit("ffmpeg falhou na cena %d" % i)
        os.rename(tmp, part)
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for pth in parts:
            f.write(f"file '{os.path.abspath(pth)}'\n")
    wav = os.path.join(work, "score.wav")
    pcm = score(scenes, DUR, ST, TOT, voices, F)
    w = wave.open(wav, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes()); w.close()
    vid = os.path.join(work, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid], check=True)
    final = os.path.join(a.out, ep["id"] + ".mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final], check=True)
    cover = os.path.join(a.out, ep["id"] + "_capa.jpg")
    ct = ep.get("cover_time", 4.0)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ct), "-i", final, "-frames:v", "1", "-q:v", "3", cover], check=True)
    voz = "BellFM Voz" if VOICE_USED == {"bellfm"} else ("voz gratuita" if VOICE_USED == {"gratuita"} else ("mista" if VOICE_USED else "sem voz"))
    print(json.dumps({"video": final, "cover": cover, "duration": round(TOT, 1), "voz": voz}, ensure_ascii=False))


if __name__ == "__main__":
    main()
