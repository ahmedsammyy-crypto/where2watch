# بيحوّل guide.xml (جدول القنوات) لملف data.js اللي الموقع بيقراه
import json, os, sys, re, datetime as dt
import urllib.parse, urllib.request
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
progs.sort(key=lambda x: x["s"])
# بوسترات من TMDB (لو TMDB_KEY متضاف). بنقبل المطابقة التامة للاسم بس
def clean(t):
    return re.sub(r"^(فيلم|مسلسل)\s+|\s*[\(\[].*?[\)\]]|\s+(ح|الحلقة)\s*\d+$", "", t).strip().casefold()
def poster(title, key):
    q = urllib.parse.urlencode({"api_key": key, "query": clean(title), "language": "ar"})
    with urllib.request.urlopen("https://api.themoviedb.org/3/search/multi?" + q, timeout=20) as r:
        for x in json.load(r).get("results", []):
            names = [x.get(k) for k in ("title", "name", "original_title", "original_name")]
            if x.get("poster_path") and clean(title) in [clean(n) for n in names if n]:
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

now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
open("data.js", "w", encoding="utf-8").write("window.TV=" + json.dumps({"updated": now, "programs": progs}, ensure_ascii=False) + ";")
print(len(progs), "برنامج")
