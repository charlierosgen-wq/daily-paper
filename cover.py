"""Draws a broadsheet-style front page as the EPUB cover (sized for a Kindle Paperwhite)."""
import os
import textwrap
from PIL import Image, ImageDraw, ImageFont

W, H = 1236, 1648
M = 70  # margin
HERE = os.path.dirname(os.path.abspath(__file__))

SERIF = ["LiberationSerif-Regular.ttf", "DejaVuSerif.ttf"]
SERIF_BOLD = ["LiberationSerif-Bold.ttf", "DejaVuSerif-Bold.ttf"]
SERIF_ITALIC = ["LiberationSerif-Italic.ttf", "DejaVuSerif-Italic.ttf"]
FONT_DIRS = [os.path.join(HERE, "fonts"), "/usr/share/fonts/truetype/liberation",
             "/usr/share/fonts/truetype/liberation2", "/usr/share/fonts/truetype/dejavu",
             "/System/Library/Fonts/Supplemental", "/Library/Fonts"]


def font(names, size):
    for d in FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def masthead_font(size):
    # Drop any .ttf named Masthead.ttf into fonts/ to change the nameplate (the workflow fetches one).
    return font(["Masthead.ttf"] + SERIF_BOLD, size)


def fit(draw, text, fnt_fn, max_w, start):
    size = start
    while size > 20:
        f = fnt_fn(size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return fnt_fn(size)


def wrap(draw, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_block(draw, x, y, width, story, head_size, body_lines, bottom):
    hf = font(SERIF_BOLD, head_size)
    bf = font(SERIF, 26)
    sf = font(SERIF_ITALIC, 22)
    for line in wrap(draw, story["title"], hf, width)[:4]:
        if y + head_size > bottom:
            return y
        draw.text((x, y), line, font=hf, fill=0)
        y += int(head_size * 1.12)
    y += 6
    draw.text((x, y), story["source"].upper(), font=sf, fill=60)
    y += 34
    for line in wrap(draw, story.get("summary", ""), bf, width)[:body_lines]:
        if y + 30 > bottom:
            break
        draw.text((x, y), line, font=bf, fill=30)
        y += 34
    return y


def make_cover(path, name, tagline, date_str, edition_no, stories, inside=None):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    inner = W - 2 * M

    # ear lines
    small = font(SERIF_ITALIC, 24)
    d.text((M, 46), tagline, font=small, fill=40)
    no = f"No. {edition_no}"
    d.text((W - M - d.textlength(no, font=small), 46), no, font=small, fill=40)

    # nameplate
    mf = fit(d, name, masthead_font, inner, 150)
    tw = d.textlength(name, font=mf)
    bbox = d.textbbox((0, 0), name, font=mf)
    d.text(((W - tw) / 2, 90 - bbox[1]), name, font=mf, fill=0)
    y = 90 + (bbox[3] - bbox[1]) + 26

    # dateline between double rules
    d.line((M, y, W - M, y), fill=0, width=4)
    d.line((M, y + 8, W - M, y + 8), fill=0, width=1)
    df = font(SERIF, 26)
    d.text(((W - d.textlength(date_str, font=df)) / 2, y + 18), date_str, font=df, fill=0)
    y += 62
    d.line((M, y, W - M, y), fill=0, width=1)
    d.line((M, y + 8, W - M, y + 8), fill=0, width=4)
    y += 34

    if not stories:
        img.save(path, "JPEG", quality=90)
        return

    # lead story across the page
    lead = stories[0]
    y = draw_block(d, M, y, inner, lead, 64, 5, H - 300) + 18
    d.line((M, y, W - M, y), fill=0, width=2)
    y += 26

    # two columns below
    gap = 40
    colw = (inner - gap) // 2
    cols = [M, M + colw + gap]
    rest = stories[1:5]
    top = y
    col_bottom = H - M - (60 + 44 * len(inside or [])) if inside else H - M
    for i, s in enumerate(rest):
        col = i % 2
        if i == 2:
            top = max(yl, yr) + 14
            d.line((M, top - 16, W - M, top - 16), fill=0, width=1)
        yy = draw_block(d, cols[col], top, colw, s, 38, 6, col_bottom)
        if col == 0:
            yl = yy
        else:
            yr = yy
    d.line((M + colw + gap // 2, y, M + colw + gap // 2, col_bottom), fill=120, width=1)

    # "inside today" box: one headline per later section
    if inside:
        by = col_bottom + 14
        d.line((M, by, W - M, by), fill=0, width=4)
        d.text((M, by + 14), "INSIDE TODAY", font=font(SERIF_BOLD, 24), fill=0)
        by += 52
        hf, sf = font(SERIF_BOLD, 28), font(SERIF_ITALIC, 24)
        for sec, title in inside:
            label = sec.upper() + "  "
            d.text((M, by), label, font=sf, fill=60)
            lw = d.textlength(label, font=sf)
            t = title
            while d.textlength(t, font=hf) > inner - lw and len(t) > 10:
                t = t[:-2].rstrip() + "…" if not t.endswith("…") else t[:-2].rstrip() + "…"
            d.text((M + lw, by - 2), t, font=hf, fill=0)
            by += 44

    img.save(path, "JPEG", quality=90)
