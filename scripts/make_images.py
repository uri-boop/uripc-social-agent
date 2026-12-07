#!/usr/bin/env python3
"""Renders tip carousels (1080x1350) and stories (1080x1920) from content/*.json.
Each carousel/story gets one of several colour themes (rotating), and slides inside
a carousel alternate between the theme's two backgrounds, so the feed doesn't look
the same every week. Run locally: python3 scripts/make_images.py
Needs Pillow with libraqm (Hebrew right-to-left)."""
import json, os
from PIL import Image, ImageDraw, ImageFont, features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = f"{ROOT}/assets/fonts/Heebo.ttf"
NAVY, ORANGE, WHITE = (59, 74, 114), (243, 115, 32), (255, 255, 255)
MIDNIGHT, CREAM, MIST, SKY, PEACH = (30, 39, 66), (250, 246, 240), (232, 237, 247), (143, 179, 255), (255, 228, 207)
PHONE = "054-7800270"
AREA = "טבעון · חיפה · עמק יזרעאל"
assert features.check("raqm"), "Pillow needs libraqm for Hebrew"
LOGO = Image.open(f"{ROOT}/assets/logo.png").convert("RGBA")

# Each theme: two backgrounds (A = cover/CTA and odd tips, B = even tips).
# For each background: (bg, title, body, accent, accent2)
THEMES = [
    {"name": "navy",     "A": (NAVY, WHITE, (220, 227, 245), ORANGE, SKY),
                         "B": (WHITE, NAVY, (70, 82, 115), ORANGE, NAVY)},
    {"name": "orange",   "A": (ORANGE, WHITE, (255, 240, 228), NAVY, WHITE),
                         "B": (CREAM, NAVY, (70, 82, 115), ORANGE, NAVY)},
    {"name": "midnight", "A": (MIDNIGHT, WHITE, (205, 214, 240), ORANGE, SKY),
                         "B": (NAVY, WHITE, (220, 227, 245), SKY, ORANGE)},
    {"name": "light",    "A": (CREAM, NAVY, (70, 82, 115), ORANGE, NAVY),
                         "B": (MIST, NAVY, (70, 82, 115), NAVY, ORANGE)},
]


def font(size, weight="Bold"):
    f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
    f.set_variation_by_name(weight)
    return f


def wrap(d, text, f, width):
    lines = []
    text = text.replace("Windows ", "Windows ")  # keep "Windows 10" on one line
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            t = f"{cur} {w}".strip()
            if d.textlength(t, font=f, direction="rtl") <= width: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    return lines


def fit(d, text, width, max_lines, start, minimum, weight="Bold"):
    s = start
    while s > minimum:
        f = font(s, weight); ls = wrap(d, text, f, width)
        if len(ls) <= max_lines: return f, ls
        s -= 4
    f = font(minimum, weight); return f, wrap(d, text, f, width)


def lines_at(d, lines, f, x, y, fill, gap=1.25, anchor="ra"):
    for ln in lines:
        d.text((x, y), ln, font=f, fill=fill, anchor=anchor, direction="rtl"); y += int(f.size * gap)
    return y


def blend(c, bg, a):
    return tuple(int(c[i] * a + bg[i] * (1 - a)) for i in range(3))


def canvas(W, H, pal, seed):
    """Background with soft decorative shapes; returns image + draw."""
    bg, title, body, acc, acc2 = pal
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    s = seed % 3
    if s == 0:   # big circle top-left
        d.ellipse((-260, -300, 420, 380), fill=blend(acc, bg, 0.16))
        d.ellipse((W - 180, H - 420, W + 180, H - 60), fill=blend(acc2, bg, 0.12))
    elif s == 1:  # diagonal band
        d.polygon([(0, H * 0.72), (W, H * 0.52), (W, H * 0.64), (0, H * 0.84)], fill=blend(acc, bg, 0.12))
        d.ellipse((W - 300, -200, W + 160, 260), fill=blend(acc2, bg, 0.10))
    else:        # dot grid + ring
        for i in range(6):
            for j in range(6):
                d.ellipse((70 + i * 34, 70 + j * 34, 80 + i * 34, 80 + j * 34), fill=blend(acc, bg, 0.45))
        d.ellipse((W - 380, -160, W + 120, 340), outline=blend(acc2, bg, 0.25), width=26)
    return im, d


def logo_badge(im, W):
    pad = 18; lg = LOGO.resize((int(LOGO.width * 0.78), int(LOGO.height * 0.78)), Image.LANCZOS)
    bw, bh = lg.width + pad * 2, lg.height + pad * 2
    x, y = W - 60 - bw, 56
    ImageDraw.Draw(im).rounded_rectangle((x, y, x + bw, y + bh), 26, fill=WHITE)
    im.paste(lg, (x + pad, y + pad), lg)
    return y + bh


def footer(d, W, H, pal, i, n):
    bg, title, body, acc, acc2 = pal
    y = H - 110
    d.line((60, y - 30, W - 60, y - 30), fill=blend(title, bg, 0.18), width=2)
    d.text((W - 60, y), f"📞 {PHONE}".replace("📞 ", ""), font=font(44, "Black"), fill=title, anchor="ra")
    d.text((W - 60 - d.textlength(PHONE, font=font(44, "Black")) - 20, y + 4), "URI PC ·", font=font(38, "Bold"),
           fill=acc if acc != bg else title, anchor="ra")
    # progress dots (RTL: first slide on the right)
    for k in range(n):
        cx = 60 + (n - 1 - k) * 34 + 10
        r = 9 if k == i - 1 else 6
        d.ellipse((cx - r, y + 24 - r, cx + r, y + 24 + r), fill=acc if k == i - 1 else blend(title, bg, 0.3))


def pal_for(theme, which):
    return theme[which]


def carousel(tip, outdir, ti):
    theme = THEMES[ti % len(THEMES)]
    W, H = 1080, 1350; slides = tip["slides"]; n = len(slides) + 2; paths = []
    R, TW = W - 80, W - 170
    # ---- cover ----
    pal = theme["A"]; bg, title, body, acc, acc2 = pal
    im, d = canvas(W, H, pal, ti)
    y = logo_badge(im, W) + 110
    kf = font(44, "Bold"); kick = "טיפ של טכנאי"; kw = d.textlength(kick, font=kf, direction="rtl") + 70
    d.rounded_rectangle((R - kw, y, R, y + 80), 40, fill=acc)
    d.text((R - kw / 2, y + 40), kick, font=kf, fill=bg if acc != WHITE else NAVY, anchor="mm", direction="rtl")
    y += 130
    f, ls = fit(d, tip["title"], TW, 3, 120, 72, "Black")
    y = lines_at(d, ls, f, R, y, title, 1.12) + 30
    d.rectangle((R - 160, y, R, y + 14), fill=acc); y += 60
    f2, ls2 = fit(d, tip["intro"], TW - 60, 3, 46, 38, "Medium")
    y = lines_at(d, ls2, f2, R, y, body, 1.4) + 40
    sf = font(48, "Bold"); txt = "החליקו לטיפים"; tw = d.textlength(txt, font=sf, direction="rtl")
    d.text((R, y), txt, font=sf, fill=acc2 if acc2 != bg else acc, anchor="ra", direction="rtl")
    ax = R - tw - 30; ay = y + 32; c = acc2 if acc2 != bg else acc
    d.polygon([(ax - 52, ay), (ax - 22, ay - 20), (ax - 22, ay + 20)], fill=c); d.rectangle((ax - 24, ay - 6, ax, ay + 6), fill=c)
    footer(d, W, H, pal, 1, n); paths.append(save(im, outdir, tip["id"], 1))
    # ---- tips ----
    for k, s in enumerate(slides, start=1):
        pal = theme["B"] if k % 2 else theme["A"]; bg, title, body, acc, acc2 = pal
        im, d = canvas(W, H, pal, ti + k)
        logo_badge(im, W)
        # giant faded number on the left
        d.text((50, 20), str(k), font=font(420, "Black"), fill=blend(acc, bg, 0.22), anchor="la")
        y = 470
        d.ellipse((R - 120, y, R, y + 120), fill=acc)
        d.text((R - 60, y + 60), str(k), font=font(72, "Black"), fill=bg if acc != bg else title, anchor="mm")
        y += 170
        f, ls = fit(d, s["t"], TW, 2, 96, 66, "Black")
        y = lines_at(d, ls, f, R, y, title, 1.15) + 40
        f, ls = fit(d, s["b"], TW, 6, 56, 44, "Medium")
        lines_at(d, ls, f, R, y, body, 1.45)
        footer(d, W, H, pal, k + 1, n); paths.append(save(im, outdir, tip["id"], k + 1))
    # ---- call to action ----
    pal = theme["A"]; bg, title, body, acc, acc2 = pal
    im, d = canvas(W, H, pal, ti + 7)
    y = logo_badge(im, W) + 190
    y = lines_at(d, ["צריכים עזרה", "עם זה?"], font(120, "Black"), R, y, title, 1.08) + 40
    for ln in ["טכנאי מחשבים עד הבית", AREA]:
        d.text((R, y), ln, font=font(54, "Medium"), fill=body, anchor="ra", direction="rtl"); y += 80
    y += 40
    btn = acc if acc != bg else NAVY
    d.rounded_rectangle((R - 560, y, R, y + 130), 65, fill=btn)
    d.text((R - 280, y + 65), "שלחו וואטסאפ", font=font(62, "Black"), fill=WHITE if btn != WHITE else NAVY, anchor="mm", direction="rtl")
    y += 200
    d.text((R, y), "📌 שמרו את הפוסט לפעם הבאה".replace("📌 ", ""), font=font(46, "Bold"), fill=acc2 if acc2 != bg else acc, anchor="ra", direction="rtl")
    footer(d, W, H, pal, n, n); paths.append(save(im, outdir, tip["id"], n))
    return paths


def story(st, outdir, si):
    theme = THEMES[si % len(THEMES)]; pal = theme["A"]; bg, title, body, acc, acc2 = pal
    W, H = 1080, 1920; R, TW = W - 90, W - 200
    im, d = canvas(W, H, pal, si)
    y = logo_badge(im, W) + 300
    kf = font(54, "Bold"); kw = d.textlength(st["kicker"], font=kf, direction="rtl") + 90
    d.rounded_rectangle((R - kw, y, R, y + 96), 48, fill=acc)
    d.text((R - kw / 2, y + 48), st["kicker"], font=kf, fill=bg if acc != WHITE else NAVY, anchor="mm", direction="rtl"); y += 170
    f, ls = fit(d, st["title"], TW, 3, 130, 80, "Black")
    y = lines_at(d, ls, f, R, y, title, 1.12) + 40
    d.rectangle((R - 180, y, R, y + 16), fill=acc); y += 70
    f, ls = fit(d, st["body"], TW, 6, 60, 46, "Medium")
    lines_at(d, ls, f, R, y, body, 1.45)
    yb = H - 330
    light = sum(bg) > 600
    d.rounded_rectangle((90, yb, W - 90, yb + 150), 75, fill=NAVY if light else WHITE)
    d.text((W // 2, yb + 75), f"וואטסאפ  {PHONE}", font=font(64, "Black"), fill=WHITE if light else NAVY, anchor="mm", direction="rtl")
    d.text((W // 2, yb + 200), AREA, font=font(40, "Bold"), fill=body, anchor="mm", direction="rtl")
    os.makedirs(outdir, exist_ok=True)
    p = f"{outdir}/{st['id']}.png"; im.save(p, optimize=True); return p


def save(im, outdir, tid, i):
    os.makedirs(outdir, exist_ok=True)
    p = f"{outdir}/{tid}-{i}.png"; im.save(p, optimize=True); return p


if __name__ == "__main__":
    tips = json.load(open(f"{ROOT}/content/tips.json", encoding="utf8"))
    for i, t in enumerate(tips): print(len(carousel(t, f"{ROOT}/images/carousels", i)), "slides:", t["id"], THEMES[i % 4]["name"])
    for i, s in enumerate([s for s in json.load(open(f"{ROOT}/content/stories.json", encoding="utf8")) if "image" not in s]):
        print(story(s, f"{ROOT}/images/stories", i + 1))
