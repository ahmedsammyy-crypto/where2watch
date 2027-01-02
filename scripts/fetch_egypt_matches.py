#!/usr/bin/env python3
"""تفاصيل ماتشات الدوري المصري وكاس مصر من FilGoal (API عام، من غير مفتاح)."""
import json, re, sys, time, datetime as dt, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept": "application/json", "Accept-Language": "ar"}
EET = dt.timezone(dt.timedelta(hours=2))
WANT = {"الدوري المصري", "كاس مصر"}


def get(url, timeout=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def load_targets():
    src = open("data.js", encoding="utf-8").read()
    m = re.search(r"window\.TV\s*=\s*(\{.*\})\s*;?\s*$", src, re.S)
    tv = json.loads(m.group(1))
    return [x for x in tv.get("matches", []) if x.get("l") in WANT]


def day_ids(day):
    try:
        html = get(f"https://www.filgoal.com/matches?date={day:%Y-%m-%d}")
    except Exception:
        return []
    out = []
    for m in re.finditer(r"/matches/(\d+)", html):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def details(mid):
    try:
        d = json.loads(get(f"https://api.filgoal.com/matches/details/{mid}"))
    except Exception:
        return None
    inf = d.get("info") or {}
    if "مصر" not in str(inf.get("ChampName", "")):
        return None
    acts = []
    for a in d.get("match_actions") or []:
        minute = a.get("ActionTime")
        for x in a.get("actions") or []:
            acts.append({"m": minute, "t": (x.get("actionName") or "").strip(),
                         "p": x.get("playerName") or "", "c": x.get("clubid")})
    def xi(key):
        return [{"n": p.get("AName") or "", "num": p.get("TshirtNumber") or "",
                 "pos": p.get("APosName") or ""} for p in (d.get(key) or [])]
    return {"id": int(mid), "champ": inf.get("ChampName", ""), "hcid": inf.get("club1Id"), "acid": inf.get("club2Id"),
            "h": inf.get("FClubName", ""), "a": inf.get("SClubName", ""),
            "hs": inf.get("FClubScoreResult"), "as": inf.get("SClubScoreResult"),
            "status": inf.get("MatchStatus", ""), "date": inf.get("FormattedDate", ""),
            "ts": int(inf.get("Date") or 0), "time": inf.get("Time", ""),
            "place": inf.get("Place", "") or "",
            "hc": inf.get("FACoachName", "") or "", "ac": inf.get("SACoachName", "") or "",
            "actions": acts, "xi": {"h": xi("teamAlineUps"), "a": xi("teamBlineUps")},
            "subs": {"h": xi("teamASubs"), "a": xi("teamBSubs")}}


def main():
    targets = load_targets()
    if not targets:
        print("مفيش ماتشات مصرية في data.js")
        return
    days = sorted({dt.datetime.fromtimestamp(t["s"] / 1000, EET).date() for t in targets})
    span = set()
    for d in days:
        for k in (-1, 0, 1):
            span.add(d + dt.timedelta(days=k))
    pool = []
    for d in sorted(span):
        for mid in day_ids(d):
            det = details(mid)
            if det:
                pool.append(det)
            time.sleep(0.15)
    print(f"FilGoal: {len(pool)} ماتش مصري")
    by_key, events = {}, []
    for t in targets:
        best, bestd = None, None
        for p in pool:
            if not p["ts"]:
                continue
            d = abs(p["ts"] / 1000 - t["s"] / 1000)
            if bestd is None or d < bestd:
                best, bestd = p, d
        if best and bestd is not None and bestd <= 3 * 3600:
            key = f'{t["h"]}|{t["a"]}'
            by_key[key] = best
            events.append({"key": key, "id": best["id"], "champ": best["champ"],
                           "h": best["h"], "a": best["a"], "hs": best["hs"], "as": best["as"],
                           "s": t["s"], "status": best["status"]})
    json.dump({"updated": int(time.time() * 1000), "by_key": by_key, "events": events},
              open("media/eg-matches.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"كتبت {len(by_key)} ماتش مصري بتفاصيله")


if __name__ == "__main__":
    main()
