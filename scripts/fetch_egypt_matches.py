#!/usr/bin/env python3
"""تفاصيل ماتشات الدوري المصري من SofaScore عبر متصفح (الـAPI محجوب على السيرفر)."""
import json, sys, time
from playwright.sync_api import sync_playwright

TOURNAMENT = 808          # Egyptian Premier League
OUT = "media/eg-matches.json"
LAST_N = 12               # آخر كام ماتش ناخد تفاصيلهم
NEXT_N = 12

JS = """
async ([tid, sid, ids]) => {
  const get = async u => { const r = await fetch(u, {headers:{Accept:"application/json"}}); if(!r.ok) return null; return await r.json(); };
  const out = {events:[]};
  const last = await get(`/api/v1/unique-tournament/${tid}/season/${sid}/events/last/0`);
  const next = await get(`/api/v1/unique-tournament/${tid}/season/${sid}/events/next/0`);
  const evs = [...((last||{}).events||[]), ...((next||{}).events||[])];
  out.events = evs.map(e => ({id:e.id, h:e.homeTeam.name, a:e.awayTeam.name,
    hs:(e.homeScore||{}).current, as:(e.awayScore||{}).current,
    s:(e.startTimestamp||0)*1000, st:(e.status||{}).type, round:((e.roundInfo||{}).round)||null}));
  out.details = {};
  for (const id of ids) {
    const [ev, inc, lu, st] = await Promise.all([
      get(`/api/v1/event/${id}`), get(`/api/v1/event/${id}/incidents`),
      get(`/api/v1/event/${id}/lineups`), get(`/api/v1/event/${id}/statistics`)]);
    if (!ev || !ev.event) continue;
    const E = ev.event;
    const d = {venue:(E.venue||{}).name||"", ref:(E.referee||{}).name||"",
               round:((E.roundInfo||{}).round)||null, status:((E.status||{}).description)||""};
    d.incidents = ((inc||{}).incidents||[]).filter(i=>/goal|card/i.test(i.incidentType||""))
      .map(i=>({m:(i.time||0)+(i.addedTime?("+"+i.addedTime):""), p:(i.player||{}).name||"",
                t:i.incidentClass||"", side:i.isHome?"h":"a"}));
    const team = t => t ? {f:t.formation||"", xi:(t.players||[]).filter(p=>p.substitute===false).map(p=>p.player.name), coach:(t.coach||{}).name||""} : null;
    d.lineups = {h:team((lu||{}).home), a:team((lu||{}).away)};
    const g = ((st||{}).statistics||[])[0];
    d.stats = g ? g.groups.flatMap(x=>x.statisticsItems).map(s=>({n:s.name, h:s.home, a:s.away})) : [];
    out.details[id] = d;
  }
  return out;
}
"""

def main():
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-blink-features=AutomationControlled","--no-sandbox"])
        ctx = b.new_context(locale="ar-EG",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width":1366,"height":900})
        pg = ctx.new_page()
        pg.goto("https://www.sofascore.com/football", wait_until="domcontentloaded", timeout=60000)
        time.sleep(4)
        for attempt in range(3):
            probe = pg.evaluate("""async () => {
                const r = await fetch('/api/v1/sport/football/events/live', {headers:{Accept:'application/json'}});
                return r.status; }""")
            print("probe status:", probe, flush=True)
            if probe == 200:
                break
            time.sleep(6)
            pg.reload(wait_until="domcontentloaded")
        seasons = pg.evaluate("""async (tid) => {
            const r = await fetch(`/api/v1/unique-tournament/${tid}/seasons`, {headers:{Accept:"application/json"}});
            return r.ok ? await r.json() : null; }""", TOURNAMENT)
        if not seasons or not seasons.get("seasons"):
            print("مفيش مواسم من SofaScore"); sys.exit(0)
        sid = seasons["seasons"][0]["id"]
        base = pg.evaluate(JS, [TOURNAMENT, sid, []])
        evs = base.get("events") or []
        fin = [e for e in evs if e.get("hs") is not None][-LAST_N:]
        ids = [e["id"] for e in fin]
        full = pg.evaluate(JS, [TOURNAMENT, sid, ids])
        data = {"updated": int(time.time()*1000), "events": full.get("events") or [], "details": full.get("details") or {}}
        json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"كتبت {len(data['events'])} ماتش و{len(data['details'])} تفاصيل في {OUT}")
        b.close()

if __name__ == "__main__":
    main()
