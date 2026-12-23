"""Builds today's edition: fetch feeds -> pick stories -> EPUB -> (optionally) email to Kindle.

Usage:
    python paper.py                 # build editions/<name> <date>.epub
    python paper.py --send          # build and email it to your Kindle
    python paper.py --offline DIR   # use saved feed files from DIR (for testing)
"""
import argparse
import datetime as dt
import html
import io
import os
import re
import smtplib
import ssl
import sys
import time
import urllib.request
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import feedparser
import yaml
from ebooklib import epub

import cover
import extras
import puzzles

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (personal e-reader newspaper; +https://github.com)"
FIRST_EDITION = dt.date(2026, 12, 19)

CSS = """
body { font-family: serif; line-height: 1.45; margin: 0 4%; }
h1.mast { text-align: center; font-size: 2.2em; margin: 0.2em 0 0; letter-spacing: 0.02em; }
p.dateline { text-align: center; font-style: italic; border-top: 3px double #000;
             border-bottom: 3px double #000; padding: 0.3em 0; margin: 0.4em 0 1em; }
h2.section { text-transform: uppercase; letter-spacing: 0.08em; font-size: 1.1em;
             border-bottom: 2px solid #000; padding-bottom: 0.2em; margin-top: 1.2em; }
h1.head { font-size: 1.55em; line-height: 1.15; margin: 0.3em 0 0.2em; }
p.kicker { text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.75em; margin: 0; }
p.byline { font-style: italic; font-size: 0.85em; margin: 0 0 1em; color: #333; }
p { margin: 0 0 0.7em; text-indent: 0; }
p.dek { font-size: 0.95em; }
ul.index { list-style: none; padding: 0; }
ul.index li { margin: 0 0 0.55em; }
ul.index li span { font-size: 0.8em; font-style: italic; }
p.src { font-size: 0.8em; border-top: 1px solid #999; padding-top: 0.4em; margin-top: 1.2em; }
table.sudoku { border-collapse: collapse; margin: 1em auto; }
table.sudoku td { width: 1.9em; height: 1.9em; text-align: center; border: 1px solid #555;
                  font-size: 1.1em; }
table.sudoku td.r { border-right: 3px solid #000; }
table.sudoku td.b { border-bottom: 3px solid #000; }
table.sudoku tr:first-child td { border-top: 3px solid #000; }
table.sudoku td:first-child { border-left: 3px solid #000; }
table.ws { border-collapse: collapse; margin: 1em auto; font-family: monospace; }
table.ws td { width: 1.4em; height: 1.4em; text-align: center; font-size: 1em; }
h1.today { text-align: center; font-size: 1.5em; margin: 0.3em 0 0; }
table.wx { width: 100%; border-collapse: collapse; margin: 0.4em 0 0.6em; }
table.wx td { padding: 0.25em 0.3em; border-bottom: 1px solid #999; vertical-align: top; }
table.wx td.city { font-weight: bold; }
table.wx td.temp { font-size: 1.3em; font-weight: bold; white-space: nowrap; }
p.word { font-size: 1.5em; font-weight: bold; margin: 0.2em 0 0.1em; }
p.zh { font-size: 2.2em; text-align: center; margin: 0.2em 0 0; }
p.py { text-align: center; font-style: italic; margin: 0 0 0.2em; }
p.year { font-weight: bold; margin: 0.2em 0 0.1em; }
ol.stretch li { margin: 0 0 0.6em; }
p.center { text-align: center; }
img.cartoon { max-width: 100%; }
"""


# ---------- fetching ----------

def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_feed(feed, offline_dir):
    if offline_dir:
        p = os.path.join(offline_dir, slug(feed["name"]) + ".xml")
        return feedparser.parse(p) if os.path.exists(p) else None
    try:
        return feedparser.parse(get(feed["url"]))
    except Exception as e:
        print(f"  ! {feed['name']}: {e}", file=sys.stderr)
        return None


def clean_text(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*(The post .* appeared first on .*|Continue reading.*|Read more.*)$", "", s)
    return s


def entry_time(e):
    for k in ("published_parsed", "updated_parsed"):
        t = e.get(k)
        if t:
            return dt.datetime.fromtimestamp(time.mktime(t), dt.timezone.utc)
    return None


def full_text(url):
    try:
        import trafilatura
        raw = trafilatura.fetch_url(url)
        if not raw:
            return None
        txt = trafilatura.extract(raw, include_comments=False, include_tables=False,
                                  favor_precision=True)
        if txt and len(txt) > 400:
            return [p.strip() for p in txt.split("\n") if p.strip()]
    except Exception as e:
        print(f"  ! full text failed for {url}: {e}", file=sys.stderr)
    return None


def norm_title(t):
    return re.sub(r"[^a-z0-9 ]", "", t.lower())[:70]


def collect(cfg, offline_dir):
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=cfg.get("lookback_hours", 30))
    seen = set()
    sections = []
    for sec in cfg["sections"]:
        per_feed = []
        for feed in sec["feeds"]:
            parsed = load_feed(feed, offline_dir)
            items = []
            for e in (parsed.entries if parsed else []):
                t = entry_time(e)
                title = clean_text(e.get("title", ""))
                if not title or (t and t < cutoff and not offline_dir):
                    continue
                key = norm_title(title)
                if key in seen:
                    continue
                seen.add(key)
                items.append({
                    "title": title,
                    "link": e.get("link", ""),
                    "source": feed["name"],
                    "author": clean_text(e.get("author", "")),
                    "time": t,
                    "summary": clean_text(e.get("summary", "")),
                    "fulltext": feed.get("fulltext", False),
                })
            print(f"  {feed['name']}: {len(items)} stories")
            per_feed.append(items)
        # round-robin across feeds so no single source takes over a section
        picked, i = [], 0
        while len(picked) < sec.get("max_stories", 8) and any(i < len(f) for f in per_feed):
            for f in per_feed:
                if i < len(f) and len(picked) < sec.get("max_stories", 8):
                    picked.append(f[i])
            i += 1
        for s in picked:
            s["body"] = full_text(s["link"]) if (s["fulltext"] and not offline_dir) else None
        sections.append({"title": sec["title"], "stories": picked})
    return sections


def get_cartoon(cfg, offline_dir):
    c = cfg.get("cartoon") or {}
    if not c.get("enabled"):
        return None
    try:
        if offline_dir:
            p = os.path.join(offline_dir, "cartoon.xml")
            parsed = feedparser.parse(p)
        else:
            parsed = feedparser.parse(get(c["url"]))
        e = parsed.entries[0]
        desc = e.get("summary", "")
        src = re.search(r'src="([^"]+)"', desc)
        alt = re.search(r'title="([^"]*)"', desc) or re.search(r'alt="([^"]*)"', desc)
        if not src:
            return None
        url = src.group(1)
        if offline_dir:
            data = open(os.path.join(offline_dir, "cartoon.png"), "rb").read()
        else:
            data = get(url)
        ext = os.path.splitext(url)[1].lower() or ".png"
        return {"title": clean_text(e.get("title", "")), "link": e.get("link", ""),
                "alt": html.unescape(alt.group(1)) if alt else "", "data": data,
                "ext": ext, "source": c.get("name", "Cartoon")}
    except Exception as ex:
        print(f"  ! cartoon: {ex}", file=sys.stderr)
        return None


# ---------- building ----------

def esc(s):
    return html.escape(s or "", quote=True)


_pages = [0]


def page(title, body, book_title):
    _pages[0] += 1
    c = epub.EpubHtml(title=title, file_name=f"p{_pages[0]:03d}.xhtml", lang="en")
    c.content = f"<html><head><title>{esc(title)}</title></head><body>{body}</body></html>"
    return c


def article_html(s, tz):
    when = s["time"].astimezone(tz).strftime("%-I:%M %p, %b %-d") if s["time"] else ""
    by = " · ".join(x for x in [s["author"] and f"By {s['author']}", when] if x)
    out = [f'<p class="kicker">{esc(s["source"])}</p>', f'<h1 class="head">{esc(s["title"])}</h1>']
    if by:
        out.append(f'<p class="byline">{esc(by)}</p>')
    if s.get("body"):
        out += [f"<p>{esc(p)}</p>" for p in s["body"]]
    else:
        out.append(f'<p class="dek">{esc(s["summary"]) or "(No summary in the feed.)"}</p>')
        out.append('<p class="byline">Full story at the source link below.</p>')
    if s["link"]:
        out.append(f'<p class="src">Source: {esc(s["source"])} · <a href="{esc(s["link"])}">{esc(s["link"])}</a></p>')
    return "\n".join(out)


def sudoku_html(grid):
    rows = []
    for r in range(9):
        cells = []
        for c in range(9):
            cls = " ".join(x for x in ["r" if c in (2, 5, 8) else "", "b" if r in (2, 5, 8) else ""] if x)
            v = grid[r][c] or ""
            cells.append(f'<td class="{cls}">{v}</td>' if cls else f"<td>{v}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<table class="sudoku">' + "".join(rows) + "</table>"


def grid_html(grid):
    return '<table class="ws">' + "".join(
        "<tr>" + "".join(f"<td>{ch}</td>" for ch in row) + "</tr>" for row in grid) + "</table>"


def build(cfg, offline_dir=None, out_dir=None):
    tz = ZoneInfo(cfg.get("timezone", "America/Los_Angeles"))
    today = dt.datetime.now(tz).date()
    date_str = today.strftime("%A, %B %-d, %Y")
    edition_no = max(1, (today - FIRST_EDITION).days + 1)
    name = cfg["name"]
    book_title = f"{name} · {today.strftime('%b %-d, %Y')}"

    print("Collecting stories…")
    sections = collect(cfg, offline_dir)
    cartoon = get_cartoon(cfg, offline_dir)
    tcfg = cfg.get("today") or {}
    print("Collecting the Today page…")
    wx = extras.weather(tcfg["weather"], cfg.get("timezone", "America/Los_Angeles"), offline_dir) if tcfg.get("weather") else None
    wotd = extras.word_of_the_day(offline_dir) if tcfg.get("word_of_the_day") else None
    otd = extras.on_this_day(today, offline_dir) if tcfg.get("on_this_day") else None
    fact = extras.fun_fact(offline_dir) if tcfg.get("fun_fact") else None
    zcfg = tcfg.get("chinese_word") or {}
    zh = extras.chinese_word(zcfg["app_url"], today, offline_dir) if zcfg.get("enabled") else None
    moves = extras.stretches(today, tcfg["stretches"]) if tcfg.get("stretches") else None
    all_stories = [s for sec in sections for s in sec["stories"]]
    if not all_stories:
        sys.exit("No stories found. Check the feed URLs in config.yaml.")

    book = epub.EpubBook()
    book.set_identifier(f"{slug(name)}-{today.isoformat()}")
    book.set_title(book_title)
    book.set_language("en")
    book.add_author(name)
    book.add_metadata("DC", "date", today.isoformat())

    out_dir = out_dir or os.path.join(HERE, "editions")
    os.makedirs(out_dir, exist_ok=True)
    cover_path = os.path.join(out_dir, "_cover.jpg")
    inside = [(sec["title"], st["title"]) for sec in sections[1:] for st in sec["stories"][:2]]
    cover_date = date_str
    if wx:
        cover_date += "  ·  " + "  ·  ".join(f"{w['name']} {w['high']}°/{w['low']}°" for w in wx)
    cover.make_cover(cover_path, name, cfg.get("tagline", ""), cover_date, edition_no,
                     sections[0]["stories"], inside[:4])
    book.set_cover("cover.jpg", open(cover_path, "rb").read())
    os.remove(cover_path)

    style = epub.EpubItem(uid="style", file_name="style.css", media_type="text/css", content=CSS)
    book.add_item(style)

    def add(title, body):
        p = page(title, body, book_title)
        p.add_item(style)
        book.add_item(p)
        return p

    spine, toc = [], []

    # Today page
    t = [f'<h1 class="mast">{esc(name)}</h1>', f'<p class="dateline">{esc(date_str)} · No. {edition_no}</p>']
    if wx:
        t.append('<h2 class="section">Weather</h2><table class="wx">')
        for w in wx:
            t.append(f'<tr><td class="city">{esc(w["name"])}<br/><i>{esc(w["sky"])}</i></td>'
                     f'<td class="temp">{w["high"]}° / {w["low"]}°</td>'
                     f'<td>Rain {w["rain"]}%<br/>Sun {esc(w["sunrise"])} – {esc(w["sunset"])}</td></tr>')
        t.append("</table>")
    if wotd:
        t += ['<h2 class="section">Word of the Day</h2>', f'<p class="word">{esc(wotd["word"])}</p>',
              f'<p class="byline">{esc(wotd["say"])}</p>' if wotd["say"] else "",
              f'<p>{esc(wotd["text"])}</p>', f'<p class="byline">{esc(wotd["source"])}</p>']
    if zh:
        t += ['<h2 class="section">中文 Word of the Day</h2>',
              f'<p class="zh" lang="zh-Hans">{esc(zh["zh"])}</p>', f'<p class="py">{esc(zh["py"])}</p>',
              f'<p class="center"><b>{esc(zh["en"])}</b></p>']
        if zh["note"]:
            t.append(f'<p class="center" lang="zh-Hans">{esc(zh["note"])}</p>')
        t.append(f'<p class="byline center">From 法律中文 · {esc(zh["deck"])}</p>')
    if otd:
        t += ['<h2 class="section">On This Day</h2>', f'<p class="year">{otd["year"]}</p>', f'<p>{esc(otd["text"])}</p>']
    if fact:
        t += ['<h2 class="section">Fun Fact</h2>', f'<p>{esc(fact["text"])}</p>']
    if moves:
        t.append('<h2 class="section">Today\'s Stretches</h2><ol class="stretch">')
        t += [f'<li><b>{esc(n)}.</b> {esc(d)}</li>' for n, d in moves]
        t.append('</ol><p class="byline">Move slowly and stop if anything hurts.</p>')
    today_page = add("Today", "\n".join(t))
    spine.append(today_page)
    toc.append(today_page)

    # front page index
    idx = ['<h1 class="today">In Today\'s Paper</h1>']
    article_pages = []
    for sec in sections:
        idx.append(f'<h2 class="section">{esc(sec["title"])}</h2><ul class="index">')
        pages = []
        for s in sec["stories"]:
            p = add(s["title"], article_html(s, tz))
            pages.append(p)
            idx.append(f'<li><a href="{p.file_name}">{esc(s["title"])}</a> <span>{esc(s["source"])}</span></li>')
        idx.append("</ul>")
        article_pages.append(pages)
    back = []
    if cartoon:
        back.append("Cartoon")
    if cfg.get("puzzles", {}).get("sudoku") or cfg.get("puzzles", {}).get("word_search"):
        back.append("Puzzles")
    if back:
        idx.append(f'<h2 class="section">Back Pages</h2><p>{" · ".join(back)}</p>')
    front_page = add("Front Page", "\n".join(idx))
    spine.append(front_page)
    toc.append(front_page)

    for sec, pages in zip(sections, article_pages):
        spine += pages
        toc.append((epub.Section(sec["title"], href=pages[0].file_name), pages))

    # cartoon
    if cartoon:
        img = epub.EpubItem(uid="cartoon", file_name=f"images/cartoon{cartoon['ext']}",
                            media_type="image/png" if cartoon["ext"] == ".png" else "image/jpeg",
                            content=cartoon["data"])
        book.add_item(img)
        body = (f'<h2 class="section">Cartoon</h2><h1 class="head">{esc(cartoon["title"])}</h1>'
                f'<p class="center"><img class="cartoon" src="images/cartoon{cartoon["ext"]}" alt="{esc(cartoon["alt"])}"/></p>'
                f'<p class="byline">{esc(cartoon["alt"])}</p>'
                f'<p class="src">{esc(cartoon["source"])} · <a href="{esc(cartoon["link"])}">{esc(cartoon["link"])}</a></p>')
        p = add("Cartoon", body)
        spine.append(p)
        toc.append(p)

    # puzzles + answers
    pz = cfg.get("puzzles", {})
    seed = today.toordinal()
    puzzle_body, answer_body = ['<h2 class="section">Puzzles</h2>'], ['<h2 class="section">Answers</h2>']
    if pz.get("sudoku"):
        grid, sol = puzzles.sudoku(seed)
        puzzle_body += ['<h1 class="head">Sudoku</h1>', "<p>Fill each row, column and 3×3 box with 1 to 9.</p>",
                        sudoku_html(grid)]
        answer_body += ['<h1 class="head">Sudoku</h1>', sudoku_html(sol)]
    if pz.get("word_search"):
        words = puzzles.headline_words([s["title"] for s in all_stories])
        grid, key, placed = puzzles.word_search(words, seed)
        if placed:
            puzzle_body += ['<h1 class="head">Headline Word Search</h1>',
                            "<p>Every word is from today's headlines. Words run in any direction.</p>",
                            grid_html(grid), f'<p class="center">{" · ".join(placed)}</p>']
            answer_body += ['<h1 class="head">Headline Word Search</h1>', grid_html(key)]
    if len(puzzle_body) > 1:
        p1, p2 = add("Puzzles", "\n".join(puzzle_body)), add("Answers", "\n".join(answer_body))
        spine += [p1, p2]
        toc += [p1, p2]

    book.toc = toc
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = spine

    out_dir = out_dir or os.path.join(HERE, "editions")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{name} {today.isoformat()}.epub")
    epub.write_epub(out, book)
    print(f"Wrote {out} ({len(all_stories)} stories)")
    return out, book_title


def send_to_kindle(path, title):
    """Emails the EPUB to your Kindle. Defaults to iCloud Mail; set SMTP_HOST/SMTP_PORT for another provider."""
    env = os.environ
    user = env.get("SMTP_USER") or env["GMAIL_USER"]
    pw = env.get("SMTP_PASSWORD") or env["GMAIL_APP_PASSWORD"]
    sender = env.get("SMTP_FROM") or user
    to = env["KINDLE_EMAIL"]
    host = env.get("SMTP_HOST") or ("smtp.gmail.com" if user.endswith("@gmail.com") else "smtp.mail.me.com")
    port = int(env.get("SMTP_PORT") or 587)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, title
    msg.set_content("Today's paper is attached.")
    with open(path, "rb") as f:
        msg.add_attachment(f.read(), maintype="application", subtype="epub+zip",
                           filename=os.path.basename(path))
    with smtplib.SMTP(host, port, timeout=60) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(user, pw)
        s.send_message(msg)
    print(f"Sent to {to} via {host}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", action="store_true", help="email the edition to your Kindle")
    ap.add_argument("--offline", metavar="DIR", help="read saved feeds from DIR instead of the web")
    ap.add_argument("--out", metavar="DIR", help="where to write the EPUB")
    a = ap.parse_args()
    with open(os.path.join(HERE, "config.yaml")) as f:
        cfg = yaml.safe_load(f)
    path, title = build(cfg, a.offline, a.out)
    if a.send:
        send_to_kindle(path, title)
