#!/usr/bin/env python3
"""Renders tip carousels (1080x1350) and stories (1080x1920) from content/*.json.
Run locally after editing content: python3 scripts/make_images.py
Needs Pillow with libraqm (Hebrew right-to-left)."""
import json, os
from PIL import Image, ImageDraw, ImageFont, features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = f"{ROOT}/assets/fonts/Heebo.ttf"
NAVY, ORANGE, WHITE, LIGHT = (59, 74, 114), (243, 115, 32), (255, 255, 255), (246, 247, 251)
PHONE, NAME = "054-7800270", "אורי פליטי · טכנאי מחשבים"
AREA = "טבעון · חיפה · עמק יזרעאל"
assert features.check("raqm"), "Pillow needs libraqm for Hebrew"
LOGO = Image.open(f"{ROOT}/assets/logo.png").convert("RGBA")


def font(size, weight="Bold"):
    f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
    f.set_variation_by_name(weight)
    return f


def wrap(d, text, f, width):
    lines = []
    text = text.replace("Windows ", "Windows\u00a0")  # keep "Windows 10" on one line
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            t = f"{cur} {w}".strip()
            if d.textlength(t, font=f, direction="rtl") <= width: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    return lines


def text_block(d, lines, f, right, y, fill, gap=1.35, center=None):
    for ln in lines:
        if center: d.text((center, y), ln, font=f, fill=fill, anchor="ma", direction="rtl")
        else: d.text((right, y), ln, font=f, fill=fill, anchor="ra", direction="rtl")
        y += int(f.size * gap)
    return y


def fit(d, text, width, max_lines, start, minimum, weight="Bold"):
    s = start
    while s > minimum:
        f = font(s, weight); ls = wrap(d, text, f, width)
        if len(ls) <= max_lines: return f, ls
        s -= 4
    f = font(minimum, weight); return f, wrap(d, text, f, width)


def frame(w, h, footer=150):
    im = Image.new("RGB", (w, h), NAVY); d = ImageDraw.Draw(im)
    d.rectangle((0, h - footer - 120, w, h), fill=ORANGE)
    d.rounded_rectangle((44, 44, w - 44, h - footer - 40), 48, fill=WHITE)
    fy = h - footer + 10
    d.text((w // 2, fy), PHONE, font=font(70, "Black"), fill=WHITE, anchor="ma")
    d.text((w // 2, fy - 58), NAME, font=font(40), fill=NAVY, anchor="ma", direction="rtl")
    return im, d


def logo(im, cx, y, scale=1.0):
    lg = LOGO.resize((int(LOGO.width * scale), int(LOGO.height * scale)), Image.LANCZOS)
    im.paste(lg, (cx - lg.width // 2, y), lg); return y + lg.height


def layer(w, h):
    L = Image.new("RGBA", (w, h), (0, 0, 0, 0)); return L, ImageDraw.Draw(L)


def place(im, L, top, bottom):
    """Paste the drawn content centred vertically between top and bottom."""
    bb = L.getbbox(); c = L.crop((0, bb[1], L.width, bb[3]))
    im.paste(c, (0, top + max(0, (bottom - top - c.height) // 2)), c)


def arrow_left(d, x, y, size, fill):
    d.polygon([(x, y), (x + size, y - size * 0.6), (x + size, y + size * 0.6)], fill=fill)
    d.rectangle((x + size, y - size * 0.18, x + size * 2.1, y + size * 0.18), fill=fill)


def counter(d, i, n, w):
    d.rounded_rectangle((84, 84, 204, 134), 25, fill=LIGHT)
    d.text((144, 109), f"{i}/{n}", font=font(30), fill=NAVY, anchor="mm")


def carousel(tip, outdir):
    W, H = 1080, 1350; slides = tip["slides"]; n = len(slides) + 2; paths = []
    R, TW, TOP, BOT = W - 110, W - 220, 150, H - 190
    # cover
    im, d = frame(W, H); counter(d, 1, n, W); L, ld = layer(W, H)
    y = logo(L, W // 2, 0, 1.15) + 80
    f, ls = fit(ld, tip["title"], TW, 4, 112, 68, "Black")
    y = text_block(ld, ls, f, R, y, NAVY, 1.18, center=W // 2) + 50
    sf = font(52); tw = ld.textlength("החליקו לטיפים", font=sf, direction="rtl")
    x0 = W // 2 - (tw + 90) // 2
    ld.text((x0 + 90 + tw, y), "החליקו לטיפים", font=sf, fill=ORANGE, anchor="ra", direction="rtl")
    arrow_left(ld, x0, y + 34, 32, ORANGE)
    place(im, L, TOP, BOT); paths.append(save(im, outdir, tip["id"], 1))
    # tips
    for k, s in enumerate(slides, start=1):
        im, d = frame(W, H); counter(d, k + 1, n, W); L, ld = layer(W, H)
        ld.ellipse((W // 2 - 80, 0, W // 2 + 80, 160), fill=ORANGE)
        ld.text((W // 2, 80), str(k), font=font(110, "Black"), fill=WHITE, anchor="mm")
        f, ls = fit(ld, s["t"], TW, 2, 96, 64, "Black")
        y = text_block(ld, ls, f, R, 210, NAVY, 1.2, center=W // 2) + 40
        ld.rounded_rectangle((W // 2 - 60, y, W // 2 + 60, y + 10), 5, fill=ORANGE); y += 60
        f, ls = fit(ld, s["b"], TW, 6, 62, 46, "Medium")
        text_block(ld, ls, f, R, y, NAVY, 1.45, center=W // 2)
        place(im, L, TOP, BOT); paths.append(save(im, outdir, tip["id"], k + 1))
    # call to action
    im, d = frame(W, H); counter(d, n, n, W); L, ld = layer(W, H)
    y = logo(L, W // 2, 0, 1.15) + 80
    y = text_block(ld, ["צריכים עזרה עם זה?"], font(92, "Black"), R, y, NAVY, 1.2, center=W // 2) + 20
    for ln in ["טכנאי מחשבים עד הבית", AREA, "שמרו את הפוסט לפעם הבאה"]:
        ld.text((W // 2, y), ln, font=font(54, "Medium"), fill=NAVY, anchor="ma", direction="rtl"); y += 82
    ld.rounded_rectangle((W // 2 - 310, y + 30, W // 2 + 310, y + 150), 60, fill=ORANGE)
    ld.text((W // 2, y + 90), "שלחו וואטסאפ", font=font(62, "Black"), fill=WHITE, anchor="mm", direction="rtl")
    place(im, L, TOP, BOT); paths.append(save(im, outdir, tip["id"], n))
    return paths


def story(st, outdir):
    W, H = 1080, 1920; R, TW = W - 120, W - 240
    im, d = frame(W, H, footer=190); L, ld = layer(W, H)
    y = logo(L, W // 2, 0, 1.3) + 130
    kf = font(54, "Bold"); kw = ld.textlength(st["kicker"], font=kf, direction="rtl") + 90
    ld.rounded_rectangle((W // 2 - kw / 2, y, W // 2 + kw / 2, y + 96), 48, fill=ORANGE)
    ld.text((W // 2, y + 48), st["kicker"], font=kf, fill=WHITE, anchor="mm", direction="rtl"); y += 170
    f, ls = fit(ld, st["title"], TW, 3, 124, 76, "Black")
    y = text_block(ld, ls, f, R, y, NAVY, 1.2, center=W // 2) + 60
    f, ls = fit(ld, st["body"], TW, 6, 62, 46, "Medium")
    text_block(ld, ls, f, R, y, NAVY, 1.45, center=W // 2)
    place(im, L, 140, H - 260)
    os.makedirs(outdir, exist_ok=True)
    p = f"{outdir}/{st['id']}.png"; im.save(p, optimize=True); return p


def save(im, outdir, tid, i):
    os.makedirs(outdir, exist_ok=True)
    p = f"{outdir}/{tid}-{i}.png"; im.save(p, optimize=True); return p


if __name__ == "__main__":
    tips = json.load(open(f"{ROOT}/content/tips.json", encoding="utf8"))
    for t in tips: print(len(carousel(t, f"{ROOT}/images/carousels")), "slides:", t["id"])
    for s in json.load(open(f"{ROOT}/content/stories.json", encoding="utf8")):
        if "image" not in s: print(story(s, f"{ROOT}/images/stories"))
