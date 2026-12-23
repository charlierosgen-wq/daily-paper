"""The "Today" page: weather, word of the day, on this day, fun fact, Chinese word, stretches.

Every function returns None if its source is down, so one broken source never stops the paper.
"""
import datetime as dt
import html
import json
import os
import random
import re
import sys
import urllib.request

UA = "TheMorningFold/1.0 (personal e-reader newspaper)"

WEATHER_CODES = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow", 80: "Showers", 81: "Showers",
    82: "Heavy showers", 85: "Snow showers", 86: "Snow showers", 95: "Thunderstorms",
    96: "Thunderstorms", 99: "Thunderstorms",
}

# Gentle desk-and-car stretches. Three are picked each day.
STRETCHES = [
    ("Neck tilt", "Drop your right ear toward your right shoulder. Hold 20 seconds, then switch sides."),
    ("Chin tuck", "Sit tall and slide your chin straight back, making a double chin. Hold 5 seconds; repeat 10 times."),
    ("Shoulder rolls", "Roll both shoulders up, back and down 10 times, then forward 10 times."),
    ("Doorway chest stretch", "Forearms on either side of a doorframe, elbows at shoulder height. Step through gently until you feel your chest open. Hold 30 seconds."),
    ("Upper back stretch", "Clasp your hands in front of you and push them away, rounding your upper back. Hold 20 seconds."),
    ("Seated spinal twist", "Sit tall, put your left hand on your right knee and turn to look over your right shoulder. Hold 20 seconds each side."),
    ("Overhead side reach", "Reach your right arm overhead and lean left. Hold 20 seconds each side."),
    ("Wrist flexor stretch", "Arm straight, palm up, gently pull your fingers back with your other hand. Hold 20 seconds each side."),
    ("Wrist extensor stretch", "Arm straight, palm down, gently press the back of your hand toward you. Hold 20 seconds each side."),
    ("Standing quad stretch", "Holding a wall, bend one knee and hold your ankle behind you, knees together. Hold 30 seconds each leg."),
    ("Hip flexor lunge", "Step into a lunge with your back knee down, tuck your hips under and lean forward slightly. Hold 30 seconds each side."),
    ("Seated figure four", "Sitting, cross your right ankle over your left knee and lean forward with a flat back. Hold 30 seconds each side."),
    ("Hamstring stretch", "Heel on a low step, leg straight, hinge forward from your hips. Hold 30 seconds each leg."),
    ("Calf stretch", "Hands on a wall, one foot back with the heel down and knee straight. Hold 30 seconds each leg."),
    ("Cat-cow", "On hands and knees, arch your back up, then let it sag as you look up. Move slowly for 10 breaths."),
    ("Child's pose", "Kneel, sit back on your heels and walk your hands forward, forehead down. Breathe for 30 seconds."),
    ("Ankle circles", "Lift one foot and circle the ankle 10 times each way. Switch feet."),
    ("Thoracic opener", "Hands behind your head, sit tall and gently arch back over your chair back. Hold 5 seconds; repeat 8 times."),
]


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _load(name, url, offline_dir):
    if offline_dir:
        p = os.path.join(offline_dir, name)
        return open(p, "rb").read() if os.path.exists(p) else None
    return _get(url)


def _safe(fn):
    def wrapped(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            print(f"  ! {fn.__name__}: {e}", file=sys.stderr)
            return None
    return wrapped


def _clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


@_safe
def weather(places, tz_name, offline_dir=None):
    out = []
    for p in places:
        url = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
               "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
               "sunrise,sunset&temperature_unit=fahrenheit&forecast_days=1&timezone={tz}"
               ).format(lat=p["lat"], lon=p["lon"], tz=tz_name.replace("/", "%2F"))
        raw = _load(f"weather-{p['name'].lower().replace(' ', '-')}.json", url, offline_dir)
        d = json.loads(raw)["daily"]
        fmt = lambda t: dt.datetime.fromisoformat(t).strftime("%-I:%M %p")
        out.append({
            "name": p["name"],
            "high": round(d["temperature_2m_max"][0]),
            "low": round(d["temperature_2m_min"][0]),
            "rain": d["precipitation_probability_max"][0],
            "sky": WEATHER_CODES.get(d["weather_code"][0], ""),
            "sunrise": fmt(d["sunrise"][0]),
            "sunset": fmt(d["sunset"][0]),
        })
    return out


@_safe
def word_of_the_day(offline_dir=None):
    import feedparser
    raw = _load("wotd.xml", "https://www.merriam-webster.com/wotd/feed/rss2", offline_dir)
    e = feedparser.parse(raw).entries[0]
    word = _clean(e.title)
    text = _clean(e.get("summary", ""))
    # Keep the pronunciation, part of speech and definition; drop examples and "Did you know".
    text = re.split(r"\s*(?:// |See the entry|Examples?:|Did You Know\?)", text)[0].strip()
    if text.lower().startswith(word.lower()):
        text = text[len(word):].strip(" •")
    say = ""
    m = re.match(r"^(\\[^\\]+\\)\s*•\s*([a-z]+)\s+(.*)$", text)
    if m:
        say, text = f"{m.group(1)} · {m.group(2)}", m.group(3)
    if len(text) > 420:
        text = text[:420].rsplit(" ", 1)[0] + "…"
    return {"word": word, "say": say, "text": text, "source": "Merriam-Webster"}


@_safe
def on_this_day(date, offline_dir=None):
    url = f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/{date.month:02d}/{date.day:02d}"
    data = json.loads(_load("onthisday.json", url, offline_dir))
    events = [e for e in data.get("selected", []) if e.get("text") and e.get("year")]
    if not events:
        return None
    e = random.Random(date.toordinal()).choice(events)
    link = ""
    if e.get("pages"):
        link = e["pages"][0].get("content_urls", {}).get("desktop", {}).get("page", "")
    return {"year": e["year"], "text": e["text"], "link": link}


@_safe
def fun_fact(offline_dir=None):
    raw = _load("funfact.json", "https://uselessfacts.jsph.pl/api/v2/facts/today?language=en", offline_dir)
    d = json.loads(raw)
    return {"text": d["text"].strip(), "link": d.get("source_url", "")}


@_safe
def chinese_word(app_url, date, offline_dir=None):
    """Picks a card from the 法律中文 app. The deck is shuffled once (fixed seed) and walked one card
    per day, so you don't see a repeat until you've been through the whole deck."""
    raw = _load("legal-chinese.html", app_url, offline_dir).decode("utf-8")
    i = raw.find("const CARDS = ")
    if i < 0:
        return None
    cards, _ = json.JSONDecoder().raw_decode(raw[i + len("const CARDS = "):])
    cards = [c for c in cards if c.get("zh") and c.get("en")]
    order = list(range(len(cards)))
    random.Random(2026).shuffle(order)
    c = cards[order[date.toordinal() % len(cards)]]
    note = c.get("note", "")
    return {"zh": c["zh"], "py": c.get("py", ""), "en": c["en"], "deck": c.get("cat", ""), "note": note}


def stretches(date, n=3):
    rng = random.Random(date.toordinal())
    return rng.sample(STRETCHES, n)
