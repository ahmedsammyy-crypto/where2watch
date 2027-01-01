# بيحوّل guide.xml (جدول القنوات) لملف data.js اللي الموقع بيقراه
import json, os, sys, re, time, datetime as dt
import urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
import xml.etree.ElementTree as ET
src = sys.argv[1] if len(sys.argv) > 1 else "guide.xml"
chans = json.load(open("channels.json", encoding="utf-8"))
ids = {c["id"] for c in chans}
def ms(s):
    return int(dt.datetime.strptime(s.strip(), "%Y%m%d%H%M%S %z").timestamp() * 1000)
progs = []
for p in ET.parse(src).getroot().findall("programme"):
    title = (p.findtext("title") or "").strip()
    if title and p.get("channel") in ids and p.get("stop"):
        progs.append({"c": p.get("channel"), "t": title, "s": ms(p.get("start")), "e": ms(p.get("stop"))})
if not progs:
    sys.exit("الجدول فاضي: مش هنمسح البيانات القديمة")
# تظبيط المواعيد: elcinema بيعرض الوقت حسب مكان السيرفر، فبنقارن بصفحة "يعرض الآن" ونصحح الفرق
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
def now_page(html, now):  # [(رقم القناة, الاسم, الوقت زي ما الصفحة عارضاه)]
    rx = re.compile(r'tvguide/(\d+)|href="[^"]*/work/\d+/?"[^>]*>([^<]+)<|(\d{1,2})\s+(' + "|".join(MONTHS) + r')\s+(\d{1,2}):(\d\d)\s*(صباح|مساء)')
    out, ch, title = [], None, ""
    for m in rx.finditer(html):
        if m[1]:
            ch = m[1]
        elif m[2]:
            title = m[2].strip() or title
        elif ch and title:
            h = int(m[5]) % 12 + (12 if m[7] == "مساء" else 0)
            dates = [dt.datetime(y, MONTHS.index(m[4]) + 1, int(m[3]), h, int(m[6]), tzinfo=dt.timezone.utc) for y in (now.year - 1, now.year, now.year + 1)]
            out.append((ch, title, min(dates, key=lambda d: abs(d - now))))
            title = ""
    return out
def fix_times(progs, html=None, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if html is None:
        req = urllib.request.Request("https://elcinema.com/tvsummary/now/", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8")
    items = now_page(html, now)
    if not items:
        return print("تظبيط الوقت: معرفتش أقرا الصفحة")
    # توقيت الصفحة = أحدث برنامج بدأ، مقرب لأقرب ساعة لفوق
    zone = dt.timedelta(hours=-(-(max(x[2] for x in items) - now - dt.timedelta(minutes=5)).total_seconds() // 3600))
    ids = {c.get("xmltv_id"): c.get("site_id") for c in ET.parse("channels.xml").getroot() if c.get("site") == "elcinema.com"}
    deltas = []
    for ch, title, wall in items:
        real = int((wall - zone).timestamp() * 1000)
        same = [real - p["s"] for p in progs if ids.get(p["c"]) == ch and p["t"] == title]
        if same:
            d = min(same, key=abs)
            if abs(d) <= 14 * 3600000:
                deltas.append(d)
    if len(deltas) < 3:
        return print("تظبيط الوقت: مطابقات قليلة", len(deltas))
    shift = round(sorted(deltas)[len(deltas) // 2] / 900000) * 900000
    for p in progs:
        if p["c"] in ids:
            p["s"] += shift
            p["e"] += shift
    print("تظبيط الوقت:", shift / 3600000, "ساعة من", len(deltas), "مطابقة")
try:
    fix_times(progs)
except Exception as ex:
    print("تظبيط الوقت فشل:", ex)
for site in ("elcinema.com", "sat.tv", "bein.com"):
    got = {c.get("xmltv_id") for c in ET.parse("channels.xml").getroot() if c.get("site") == site}
    print(site, sum(p["c"] in got for p in progs), "برنامج")
progs.sort(key=lambda x: x["s"])
# بوسترات من TMDB (لو TMDB_KEY متضاف). بنقبل المطابقة التامة للاسم بس
def clean(t):
    t = re.sub(r"[\(\[].*?[\)\]]", "", t)
    t = re.sub(r"^\s*(فيلم|مسلسل)\s+|\s+(ح|الحلقة|الموسم|ج)\s*\d+.*$", "", t).casefold()
    t = re.sub(r"[أإآ]", "ا", t).replace("ة", "ه").replace("ى", "ي")
    return " ".join(re.sub(r"[^\w\s]|[\u064b-\u0652]", " ", t).split())
def poster(title, key):
    want = clean(title)
    for lang in ("ar", "en"):
        q = urllib.parse.urlencode({"api_key": key, "query": want, "language": lang})
        with urllib.request.urlopen("https://api.themoviedb.org/3/search/multi?" + q, timeout=20) as r:
            for x in json.load(r).get("results", []):
                names = [x.get(k) for k in ("title", "name", "original_title", "original_name")]
                if x.get("poster_path") and want in [clean(n) for n in names if n]:
                    return "https://image.tmdb.org/t/p/w185" + x["poster_path"]
    return ""
def add_posters(progs):
    key = os.environ.get("TMDB_KEY")
    if not key:
        return
    cache = {}
    for p in progs:
        if p["t"] not in cache:
            try:
                cache[p["t"]] = poster(p["t"], key)
            except Exception as ex:
                print("poster error:", type(ex).__name__)
                cache[p["t"]] = ""
        if cache[p["t"]]:
            p["img"] = cache[p["t"]]
add_posters(progs)

LEAGUES = {"egy.1": "الدوري المصري", "uefa.champions": "دوري أبطال أوروبا", "caf.champions": "دوري أبطال أفريقيا",
           "eng.1": "الدوري الإنجليزي", "esp.1": "الدوري الإسباني", "ita.1": "الدوري الإيطالي", "ger.1": "الدوري الألماني",
           "fra.1": "الدوري الفرنسي", "tur.1": "الدوري التركي", "ksa.1": "الدوري السعودي", "uefa.europa": "الدوري الأوروبي",
           "afc.champions": "دوري أبطال آسيا", "caf.confed": "الكونفدرالية الأفريقية", "eng.fa": "كأس إنجلترا",
           "esp.copa_del_rey": "كأس ملك إسبانيا", "ita.coppa_italia": "كأس إيطاليا", "caf.nations": "كأس أمم أفريقيا"}
def day_matches(slug, day):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day:%Y%m%d}"
    with urllib.request.urlopen(url, timeout=20) as r:
        events = json.load(r).get("events", [])
    out = []
    for e in events:
        teams = {c["homeAway"]: c for c in e["competitions"][0]["competitors"]}
        h, a = teams["home"], teams["away"]
        state = e["status"]["type"]["state"]
        out.append({"id": e.get("id", ""), "l": LEAGUES[slug], "h": h["team"]["displayName"], "a": a["team"]["displayName"],
                    "hl": h["team"].get("logo", ""), "al": a["team"].get("logo", ""),
                    "s": int(dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).timestamp() * 1000),
                    "score": "" if state == "pre" else f'{h.get("score", "")} - {a.get("score", "")}'})
    return out
# الدوري المصري مش متاح في ESPN، فبنجيبه من TheSportsDB (المفتاح المجاني: لحد 3 ماتشات لليوم، و30 طلب في الدقيقة)
def egypt_day(day):
    url = f"https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d={day:%Y-%m-%d}&l=4829"
    with urllib.request.urlopen(url, timeout=20) as r:
        events = json.load(r).get("events") or []
    out = []
    for e in events:
        if str(e.get("idLeague")) != "4829":
            continue
        when = e.get("strTimestamp") or f'{e["dateEvent"]}T{e.get("strTime") or "00:00:00"}'
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if not t.tzinfo:
            t = t.replace(tzinfo=dt.timezone.utc)
        hs, as_ = e.get("intHomeScore"), e.get("intAwayScore")
        out.append({"id": ("tsdb:" + str(e.get("idEvent"))) if e.get("idEvent") else "", "l": LEAGUES["egy.1"], "h": e["strHomeTeam"], "a": e["strAwayTeam"],
                    "hl": e.get("strHomeTeamBadge") or "", "al": e.get("strAwayTeamBadge") or "",
                    "s": int(t.timestamp() * 1000), "score": "" if hs is None or as_ is None else f"{hs} - {as_}"})
    return out
def egypt(today):
    found, error = [], ""
    for d in range(30):
        try:
            found += egypt_day(today + dt.timedelta(d))
        except Exception as ex:
            error = str(ex)
        time.sleep(2.1)
    return found, error
def matches():
    today = dt.datetime.now(dt.timezone.utc).date()
    jobs = [(slug, today + dt.timedelta(d)) for slug in LEAGUES if slug != "egy.1" for d in range(-3, 30)]
    found, errors, count = {}, {}, {slug: 0 for slug in LEAGUES}
    with ThreadPoolExecutor(8) as pool:
        futures = {pool.submit(day_matches, *j): j for j in jobs}
        for f in as_completed(futures):
            slug = futures[f][0]
            try:
                for x in f.result():
                    if (x["l"], x["h"], x["a"], x["s"]) not in found:
                        found[(x["l"], x["h"], x["a"], x["s"])] = x
                        count[slug] += 1
            except Exception as ex:
                errors[slug] = str(ex)
    extra, error = egypt(today)
    for x in extra:
        found[(x["l"], x["h"], x["a"], x["s"])] = x
    count["egy.1"] = len(extra)
    if error:
        errors["egy.1"] = error
    for slug in LEAGUES:
        print("matches:", slug, count[slug], errors.get(slug, ""))
    print(len(found), "ماتش")
    return sorted(found.values(), key=lambda x: x["s"])
# جداول الترتيب (للبطولات اللي ليها جدول بس)
TABLES = ["uefa.champions", "caf.champions", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "tur.1", "ksa.1",
          "uefa.europa", "afc.champions", "caf.confed"]
def table(slug):
    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{slug}/standings"
    with urllib.request.urlopen(url, timeout=20) as r:
        data = json.load(r)
    groups = []
    for g in data.get("children") or [data]:
        rows = []
        for e in (g.get("standings") or {}).get("entries", []):
            v = {x.get("name"): x.get("value") for x in e.get("stats", [])}
            n = lambda k: int(v.get(k) or 0)
            logos = e["team"].get("logos") or [{}]
            rows.append((n("rank"), [e["team"]["displayName"], logos[0].get("href", ""), n("gamesPlayed"), n("wins"),
                                     n("ties"), n("losses"), n("pointDifferential"), n("points")]))
        rows.sort(key=lambda x: (x[0] or 999, -x[1][7], -x[1][6]))
        if rows:
            groups.append({"g": g.get("name", "") if data.get("children") else "", "rows": [x[1] for x in rows]})
    return groups
def tables():
    out = {}
    for slug in TABLES:
        try:
            t = table(slug)
            if t:
                out[LEAGUES[slug]] = t
            print("table:", slug, sum(len(g["rows"]) for g in t))
        except Exception as ex:
            print("table:", slug, 0, ex)
    return out
# الهدافين
def scorers(slug):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/statistics"
    with urllib.request.urlopen(url, timeout=20) as r:
        stats = json.load(r).get("stats", [])
    for s in stats:
        if s.get("name") == "goalsLeaders":
            out = []
            for x in s.get("leaders", [])[:10]:
                a = x.get("athlete") or {}
                out.append([a.get("displayName", ""), (a.get("team") or {}).get("displayName", ""), int(x.get("value") or 0)])
            return out
    return []
def all_scorers():
    out = {}
    for slug in TABLES:
        try:
            t = scorers(slug)
            if t:
                out[LEAGUES[slug]] = t
            print("scorers:", slug, len(t))
        except Exception as ex:
            print("scorers:", slug, 0, ex)
    return out
now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
open("data.js", "w", encoding="utf-8").write("window.TV=" + json.dumps({"updated": now, "programs": progs, "matches": matches(), "leagues": list(LEAGUES.values()), "tables": tables(), "scorers": all_scorers()}, ensure_ascii=False) + ";")
print(len(progs), "برنامج")
