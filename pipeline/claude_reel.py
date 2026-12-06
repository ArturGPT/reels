"""Серия «Claude делает за меня всю работу» — рилс без озвучки: крупный текст, окна, шаги, итог, CTA.
Usage: python3 pipeline/claude_reel.py episodes/claude/claude_001.json videos/claude/claude_001.mp4
Каждая сцена — кадр-картинка; кадры склеиваются ffconcat-ом в один проход + свой бит (music.py).
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

W, H = 1080, 1920
F = "/usr/share/fonts/opentype/inter/"
from functools import lru_cache
from PIL import ImageFont

BG = (13, 14, 17); GRIDC = (26, 28, 33); WIN = (19, 21, 26); BAR = (27, 29, 35)
WHITE = (246, 246, 248); GREY = (140, 142, 150); DIM = (95, 97, 106)
CLAUDE = (217, 119, 87)  # терракотовый акцент
LIME = (198, 255, 61); RED = (255, 84, 84)


@lru_cache(None)
def fnt(name, size): return ImageFont.truetype(F + name, size)


def wrap(d, text, f, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= maxw or not cur: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    return lines


def fit(d, text, name, maxw, maxh, start, lh=1.15, minsize=40):
    s = start
    while s > minsize:
        f = fnt(name, s); ls = wrap(d, text, f, maxw)
        if len(ls) * s * lh <= maxh and all(d.textlength(l, font=f) <= maxw for l in ls): return f, ls
        s -= 4
    f = fnt(name, minsize); return f, wrap(d, text, f, maxw)


def base():
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    for x in range(0, W, 120): d.line((x, 0, x, H), fill=GRIDC, width=2)
    for y in range(0, H, 120): d.line((0, y, W, y), fill=GRIDC, width=2)
    # мягкое тёплое свечение снизу
    g = Image.new("RGB", (W // 8, H // 8), (0, 0, 0)); gd = ImageDraw.Draw(g)
    gd.ellipse((-20, 170, W // 8 + 20, 290), fill=(60, 26, 16))
    g = g.filter(ImageFilter.GaussianBlur(14)).resize((W, H), Image.BILINEAR)
    im = Image.fromarray(np.clip(np.asarray(im, "int16") + np.asarray(g, "int16"), 0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    # подпись бренда
    f = fnt("Inter-SemiBold.otf", 34)
    d.text((W / 2, 1790), "@arturgpt", font=f, fill=DIM, anchor="mm")
    return im


BASE = base()


def glow(im, box, col, r=36):
    x0, y0, x1, y1 = box; pad = r * 2
    gx0, gy0, gx1, gy1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    g = Image.new("RGB", ((gx1 - gx0) // 4, (gy1 - gy0) // 4)); gd = ImageDraw.Draw(g)
    gd.rounded_rectangle(((x0 - gx0) / 4, (y0 - gy0) / 4, (x1 - gx0) / 4, (y1 - gy0) / 4), 8,
                         outline=tuple(int(c * 0.6) for c in col), width=5)
    g = g.filter(ImageFilter.GaussianBlur(r / 6)).resize((gx1 - gx0, gy1 - gy0), Image.BILINEAR)
    reg = im.crop((gx0, gy0, gx1, gy1))
    im.paste(Image.fromarray(np.clip(np.asarray(reg, "int16") + np.asarray(g, "int16"), 0, 255).astype("uint8")), (gx0, gy0))


def window(im, box, title, accent=CLAUDE):
    glow(im, box, accent); d = ImageDraw.Draw(im); x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 26, fill=WIN, outline=(44, 46, 54), width=2)
    d.rounded_rectangle((x0, y0, x1, y0 + 70), 26, fill=BAR); d.rectangle((x0, y0 + 44, x1, y0 + 70), fill=BAR)
    for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        d.ellipse((x0 + 28 + i * 32, y0 + 26, x0 + 48 + i * 32, y0 + 46), fill=c)
    d.text(((x0 + x1) / 2, y0 + 36), title, font=fnt("Inter-SemiBold.otf", 32), fill=accent, anchor="mm")
    return d


def tag(d, y, text, col):
    f = fnt("Inter-ExtraBold.otf", 40); tw = d.textlength(text, font=f)
    d.rounded_rectangle(((W - tw) / 2 - 28, y, (W + tw) / 2 + 28, y + 70), 35, fill=col)
    d.text((W / 2, y + 35), text, font=f, fill=BG, anchor="mm")


def block(d, lines, f, y, col=WHITE, lh=1.15, x=None, anchor="ma", hl=None):
    for ln in lines:
        c = col
        if hl and ln.strip().startswith(hl): c = CLAUDE
        if x is None: d.text((W / 2, y), ln, font=f, fill=c, anchor=anchor)
        else: d.text((x, y), ln, font=f, fill=c)
        y += int(f.size * lh)
    return y


def sc_hook(ep):
    im = BASE.copy(); d = ImageDraw.Draw(im)
    tag(d, 470, ep.get("kicker", "CLAUDE ДЕЛАЕТ ЗА МЕНЯ"), CLAUDE)
    f, ls = fit(d, ep["hook"], "Inter-Black.otf", 940, 620, 120)
    h = len(ls) * int(f.size * 1.12)
    block(d, ls, f, 640 + (620 - h) // 2, lh=1.12)
    f2, l2 = fit(d, ep["hook_sub"], "Inter-Medium.otf", 900, 200, 50)
    block(d, l2, f2, 1340, col=GREY)
    return im


def sc_prompt(ep):
    im = BASE.copy(); d = ImageDraw.Draw(im)
    d.text((W / 2, 300), "Я пишу Claude:", font=fnt("Inter-ExtraBold.otf", 64), fill=WHITE, anchor="ma")
    box = (70, 430, W - 70, 1330); window(im, box, "Claude"); d = ImageDraw.Draw(im)
    f, ls = fit(d, "«" + ep["prompt"] + "»", "Inter-SemiBold.otf", 860, 680, 64, lh=1.3)
    block(d, ls, f, 560, lh=1.3, x=110)
    d.rounded_rectangle((110, 1220, W - 110, 1295), 37, outline=(60, 62, 70), width=2)
    d.text((150, 1257), "Отправить ↵", font=fnt("Inter-Medium.otf", 32), fill=GREY, anchor="lm")
    return im


def sc_steps(ep, n):
    im = BASE.copy(); d = ImageDraw.Draw(im)
    d.text((W / 2, 300), "Claude сам:", font=fnt("Inter-ExtraBold.otf", 64), fill=WHITE, anchor="ma")
    box = (70, 430, W - 70, 1420); window(im, box, "Claude работает…"); d = ImageDraw.Draw(im)
    y = 540
    for i, s in enumerate(ep["steps"]):
        done = i < n
        col = WHITE if done else (48, 50, 58)
        cx, cy = 150, y + 34
        if done:
            d.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), fill=LIME)
            d.line([(cx - 14, cy), (cx - 3, cy + 12), (cx + 16, cy - 12)], fill=BG, width=7)
        else:
            d.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), outline=(60, 62, 70), width=4)
        f, ls = fit(d, s, "Inter-Bold.otf", 720, 250, 54, lh=1.2)
        yy = block(d, ls, f, y, col=col, lh=1.2, x=210)
        y = max(yy, y + 90) + 70
    return im


def sc_result(ep):
    im = BASE.copy(); d = ImageDraw.Draw(im)
    d.text((W / 2, 380), "Раньше", font=fnt("Inter-SemiBold.otf", 60), fill=GREY, anchor="ma")
    sz = 130
    while d.textlength(ep["before"], font=fnt("Inter-Black.otf", sz)) > 960: sz -= 6
    f = fnt("Inter-Black.otf", sz)
    d.text((W / 2, 470), ep["before"], font=f, fill=RED, anchor="ma")
    tw = d.textlength(ep["before"], font=f)
    d.line(((W - tw) / 2 - 10, 545, (W + tw) / 2 + 10, 545), fill=RED, width=10)
    d.text((W / 2, 760), "С Claude", font=fnt("Inter-SemiBold.otf", 60), fill=GREY, anchor="ma")
    sz = 170
    while d.textlength(ep["after"], font=fnt("Inter-Black.otf", sz)) > 980: sz -= 6
    d.text((W / 2, 850 + (170 - sz) // 2), ep["after"], font=fnt("Inter-Black.otf", sz), fill=LIME, anchor="ma")
    f2, l2 = fit(d, ep["punch"], "Inter-ExtraBold.otf", 920, 330, 72)
    block(d, l2, f2, 1180)
    return im


def sc_cta(ep):
    im = BASE.copy(); d = ImageDraw.Draw(im)
    f, ls = fit(d, ep.get("cta", "Хочешь так же?"), "Inter-Black.otf", 920, 300, 110)
    block(d, ls, f, 560)
    d.text((W / 2, 900), "Напиши в комментах", font=fnt("Inter-SemiBold.otf", 58), fill=GREY, anchor="ma")
    word = ep.get("cta_word", "CLAUDE"); fw = fnt("Inter-Black.otf", 130)
    tw = d.textlength(word, font=fw); box = ((W - tw) / 2 - 50, 1010, (W + tw) / 2 + 50, 1190)
    glow(im, [int(v) for v in box], CLAUDE); d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, 40, fill=CLAUDE)
    d.text((W / 2, 1100), word, font=fw, fill=BG, anchor="mm")
    d.text((W / 2, 1290), "— пришлю, как настроить", font=fnt("Inter-Medium.otf", 48), fill=WHITE, anchor="ma")
    return im


import re
EMO = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]")


def scenes(ep):
    ep = {k: (EMO.sub("", v).strip() if isinstance(v, str) else [EMO.sub("", x).strip() for x in v] if isinstance(v, list) else v) for k, v in ep.items()}
    return [(sc_hook(ep), 2.6), (sc_prompt(ep), 2.8), (sc_steps(ep, 1), 1.3), (sc_steps(ep, 2), 1.3),
            (sc_steps(ep, 3), 1.6), (sc_result(ep), 2.9), (sc_cta(ep), 2.6)]


def render(ep, out, work):
    os.makedirs(work, exist_ok=True)
    sc = scenes(ep); total = sum(t for _, t in sc)
    lst = os.path.join(work, "list.ffconcat")
    with open(lst, "w") as fh:
        fh.write("ffconcat version 1.0\n")
        for i, (im, t) in enumerate(sc):
            p = os.path.join(work, f"s{i}.png"); im.save(p)
            fh.write(f"file '{p}'\nduration {t}\n")
        fh.write(f"file '{p}'\n")
    here = os.path.dirname(os.path.abspath(__file__))
    bed = os.path.join(work, "bed.wav")
    subprocess.run(["python3", os.path.join(here, "music.py"), bed, str(total + 0.5)], check=True)
    tmp = out[:-4] + ".part.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-i", bed, "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                    "-t", f"{total:.2f}", "-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, out)


if __name__ == "__main__":
    src, out = sys.argv[1], sys.argv[2]
    eps = json.load(open(src))
    if isinstance(eps, dict): eps = [eps]
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    for ep in eps:
        o = out if len(eps) == 1 else os.path.join(out, ep["id"] + ".mp4")
        render(ep, o, os.path.join(tempfile.gettempdir(), "claudereel", ep.get("id", "x")))
        print(o)
