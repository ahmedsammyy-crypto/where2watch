#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
elcinema_to_data.py — build data.js (window.TV) for "Where 2 Watch" from elcinema.com.

What it does
------------
elcinema.com/tvguide/<site>/ is the public source for the Arab TV grid. Every channel
page holds a rolling window of ~3.5 days that starts roughly 1-2 hours before "now".
This script reads the channel ids + elcinema site ids from channels.js, downloads one
page per channel, and writes data.js in the shape index.html expects:

    window.TV = {"updated": <ms>, "programs": [{"c": channelId, "t": title,
                                               "s": startMs, "e": endMs}, ...], ...}

Timezone trap (this is why the old data.js showed wrong times)
--------------------------------------------------------------
elcinema prints TV times on a clock that runs 7 hours BEHIND Egypt wall clock
(20:49 in Cairo is printed as 13:49 on their pages). Proof: Egyptian programme names
that carry their own airtime all line up exactly after +7h:
    "نشرة الثالثة"        printed 08:00  -> 15:00  (the 3 o'clock news)
    "نشرة السادسة"        printed 11:00  -> 18:00  (the 6 o'clock news)
    "برنامج التاسعة"      printed 14:00  -> 21:00  (the 9 o'clock programme)
    "صباح الخير يا مصر"   printed 00:00-03:00 -> 07:00-10:00 (morning show)
So every scraped time gets +7h to become Egypt time (EET, UTC+2).

Usage
-----
    python3 scripts/elcinema_to_data.py [channels.js] [data.js]

    # optional: keep the raw pages for debugging
    python3 scripts/elcinema_to_data.py --dump-dir /tmp/elc_raw

Environment
-----------
    TMDB_KEY   optional TMDB API key. When set, titles without a poster get looked up
               on TMDB and cached in posters.json (max 60 new lookups per run).

Football extras already inside data.js (matches, leagues, tables, scorers) and the
programmes of channels elcinema does not carry (beIN Sports, Baraem …) are preserved.
"""

import datetime
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

EET = datetime.timezone(datetime.timedelta(hours=2))
SHIFT_HOURS = 7          # elcinema clock -> Egypt wall clock
REQUEST_DELAY = 0.8      # seconds between channel pages
KEEP_OLD_HOURS = 6       # keep non-scraped channels' programmes that ended recently
TMDB_BUDGET = 60         # max new poster lookups per run

# channels.js leaves the site id empty for these, but elcinema does carry them
EXTRA_SITES = {
    "MBC3.ae@SD": "1241",                  # إم بي سي 3
    "CartoonNetworkArabic.ae@SD": "1242",  # كرتون نتورك بالعربية
}

MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5,
          "يونيو": 6, "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9,
          "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}

DATE_RE = re.compile(
    r'(السبت|الأحد|الاثنين|الإثنين|الثلاثاء|الأربعاء|الخميس|الجمعة)\s+(\d{1,2})\s+'
    r'(يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)')
TIME_RE = re.compile(r'(\d{1,2}):(\d{2})\s*(صباحًا|صباحا|مساءً|مساء)')
DUR_RE = re.compile(r'\[(\d+)\s*دقيقة\]')
BLOCK_SPLIT = re.compile(r'(?=<div class="boxed-category-)')
SKIP_TITLES = {"مفضل", "ذكرني", "إشتراك", "اشتراك", "اقرأ المزيد", "تقييمك"}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")


def clean(s):
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s).replace('\u00a0', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def fetch(url, tries=3, timeout=45):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept-Language': 'ar,en;q=0.8',
    })
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:                      # noqa: BLE001 - retry anything network
            last = e
            time.sleep(2 + 3 * i)
    raise last


def resolve_year(day, month, today):
    """Pick the year that puts the section label closest to today."""
    for y in (today.year, today.year + 1, today.year - 1):
        try:
            d = datetime.date(y, month, day)
        except ValueError:
            continue
        if abs((d - today).days) <= 60:
            return d
    return datetime.date(today.year, month, day)


def parse_channel(raw, today):
    """Return [(start_eet, end_eet, title), ...] for one elcinema channel page."""
    start = raw.find('class="row tvgrid"')
    grid = raw[start:] if start >= 0 else raw
    parts = re.split(r'<div class=" dates">\s*(.*?)\s*</div>', grid, flags=re.S)
    sections = []
    if len(parts) > 1:
        for k in range(1, len(parts), 2):
            sections.append((clean(parts[k]), parts[k + 1]))
    else:
        sections.append(("", grid))

    blocks, anchor, day_off, prev_min = [], None, 0, None
    for label, body in sections:
        m = DATE_RE.search(label)
        if m and anchor is None:
            anchor = resolve_year(int(m.group(2)), MONTHS[m.group(3)], today)
        for block in BLOCK_SPLIT.split(body):
            if 'boxed-category-' not in block[:40]:
                continue
            tm = TIME_RE.search(block)
            if not tm:
                continue
            hh, mm, mer = int(tm.group(1)), int(tm.group(2)), tm.group(3)
            if hh == 12:
                hh = 0
            if mer.startswith('مساء'):
                hh += 12
            mins = hh * 60 + mm
            # a time that goes backwards means the page crossed midnight
            if prev_min is not None and mins < prev_min - 1:
                day_off += 1
            prev_min = mins

            title = ""
            for chunk in re.findall(r'<li[^>]*>(.*?)</li>', block, re.S):
                txt = clean(chunk)
                if not txt or TIME_RE.search(txt) or DUR_RE.search(txt):
                    continue
                if txt in SKIP_TITLES or txt.startswith('تقييمك'):
                    continue
                if re.fullmatch(r'[\d.,]+', txt):
                    continue
                title = txt
                break
            dm = DUR_RE.search(block)
            blocks.append([day_off, mins, title or "بدون عنوان",
                           int(dm.group(1)) if dm else None])

    if anchor is None or not blocks:
        return []

    for i, p in enumerate(blocks):                   # fill missing durations
        if p[3]:
            continue
        if i + 1 < len(blocks):
            gap = (blocks[i + 1][0] - p[0]) * 1440 + blocks[i + 1][1] - p[1]
            p[3] = gap if 0 < gap <= 300 else 30
        else:
            p[3] = 30

    out = []
    for day_off2, mins, title, dur in blocks:
        disp = (datetime.datetime(anchor.year, anchor.month, anchor.day, tzinfo=EET)
                + datetime.timedelta(days=day_off2, minutes=mins))
        s = disp + datetime.timedelta(hours=SHIFT_HOURS)
        out.append((s, s + datetime.timedelta(minutes=dur), title))
    return out


def load_channels(path):
    src = open(path, encoding='utf-8').read()
    m = re.search(r'window\.CHANNELS\s*=\s*(\[.*\])\s*;?\s*$', src, re.S)
    return json.loads(m.group(1))


def load_old(path):
    try:
        src = open(path, encoding='utf-8').read()
        m = re.search(r'window\.TV\s*=\s*(\{.*\})\s*;?\s*$', src, re.S)
        return json.loads(m.group(1))
    except Exception:                                # noqa: BLE001
        return {}


def load_posters(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:                                # noqa: BLE001
        return {}


def save_posters(path, posters):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(posters, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write("\n")


def tmdb_lookup(key, title):
    """Search TMDB (movies + tv, Arabic) for a poster. Returns url or '' if none."""
    q = urllib.parse.quote(title)
    url = (f"https://api.themoviedb.org/3/search/multi?api_key={key}"
           f"&language=ar&include_adult=false&query={q}")
    try:
        data = json.loads(fetch(url, tries=1, timeout=20))
    except Exception:                                # noqa: BLE001
        return None
    for r in data.get('results', []):
        if r.get('poster_path') and r.get('media_type') in ('movie', 'tv'):
            return "https://image.tmdb.org/t/p/w185" + r['poster_path']
    return ""


def main():
    args = [a for a in sys.argv[1:]]
    dump_dir = None
    if '--dump-dir' in args:
        i = args.index('--dump-dir')
        dump_dir = args[i + 1]
        del args[i:i + 2]
        os.makedirs(dump_dir, exist_ok=True)

    ch_path = args[0] if args else 'channels.js'
    out_path = args[1] if len(args) > 1 else 'data.js'
    poster_path = os.path.join(os.path.dirname(os.path.abspath(out_path)), 'posters.json')

    now = datetime.datetime.now(EET)
    today = now.date()

    chans = load_channels(ch_path)
    sites = {}
    for c in chans:
        site = str(c.get('site') or '')
        if site.isdigit():
            sites[c['id']] = site
    for cid, site in EXTRA_SITES.items():
        sites.setdefault(cid, site)

    programs, report, failed = [], {}, []
    for cid, site in sites.items():
        try:
            raw = fetch(f"https://elcinema.com/tvguide/{site}/")
            if dump_dir:
                with open(os.path.join(dump_dir, f"{site}.html"), 'w', encoding='utf-8') as f:
                    f.write(raw)
            rows = parse_channel(raw, today)
        except Exception as e:                       # noqa: BLE001
            failed.append(cid)
            report[cid] = f"FETCH FAILED: {e}"
            continue
        if not rows:
            failed.append(cid)
            report[cid] = "no guide data on elcinema"
            continue
        for s, e, t in rows:
            programs.append({"c": cid, "t": t,
                             "s": int(s.timestamp() * 1000),
                             "e": int(e.timestamp() * 1000)})
        report[cid] = f"{len(rows):3d} progs  {rows[0][0]:%d %H:%M} -> {rows[-1][1]:%d %H:%M}"
        time.sleep(REQUEST_DELAY)

    if not programs:
        print("FATAL: nothing scraped, leaving data.js untouched", file=sys.stderr)
        return 1

    # keep the programmes of channels elcinema does not cover (sports feed etc.)
    old = load_old(out_path)
    cutoff = int((now - datetime.timedelta(hours=KEEP_OLD_HOURS)).timestamp() * 1000)
    kept = [p for p in old.get('programs', [])
            if p['c'] not in sites and p.get('e', 0) > cutoff]
    if kept:
        report["__kept_from_old__"] = f"{len(kept)} progs on {len({p['c'] for p in kept})} channels"
    programs.extend(kept)

    # posters (optional): reuse the cache, add a few TMDB lookups per run
    posters = load_posters(poster_path)
    for p in old.get('programs', []):                # seed the cache from older data
        if p.get('img') and p['t'].strip() not in posters:
            posters[p['t'].strip()] = p['img']
    key = os.environ.get('TMDB_KEY', '').strip()
    if key:
        todo = []
        for p in programs:
            t = p['t'].strip()
            if t not in posters and t not in todo:
                todo.append(t)
        for t in todo[:TMDB_BUDGET]:
            res = tmdb_lookup(key, t)
            if res is not None:
                posters[t] = res
                time.sleep(0.15)
    if posters:
        save_posters(poster_path, posters)
        for p in programs:
            img = posters.get(p['t'].strip())
            if img:
                p['img'] = img

    programs.sort(key=lambda p: (p['s'], p['c']))
    tv = {"updated": int(now.timestamp() * 1000), "programs": programs}
    for extra in ('matches', 'leagues', 'tables', 'scorers'):
        if extra in old:
            tv[extra] = old[extra]

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write("window.TV=" + json.dumps(tv, ensure_ascii=False,
                                          separators=(', ', ': ')) + ";\n")

    live = {p['c'] for p in programs if p['s'] <= tv['updated'] < p['e']}
    print(json.dumps(report, ensure_ascii=False, indent=1), file=sys.stderr)
    print(f"wrote {out_path}: {len(programs)} programmes, "
          f"{len({p['c'] for p in programs})} channels, {len(live)} live now, "
          f"{sum(1 for p in programs if p.get('img'))} with poster", file=sys.stderr)
    if failed:
        print(f"WARNING: {len(failed)} channel(s) without data: {', '.join(failed)}",
              file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())