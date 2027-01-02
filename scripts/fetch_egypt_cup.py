import re,json,time,urllib.request,datetime,html
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"
def fetch(u):
    r=urllib.request.Request(u,headers={'User-Agent':UA,'Accept-Language':'ar,en;q=0.6'})
    return urllib.request.urlopen(r,timeout=30).read().decode('utf-8','replace')
def ld_events(s):
    out=[]
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', s, re.S):
        try: d=json.loads(m.group(1))
        except Exception: continue
        stack=[d]
        while stack:
            x=stack.pop()
            if isinstance(x,dict):
                if x.get('@type')=='SportsEvent': out.append(x)
                stack.extend(x.values())
            elif isinstance(x,list): stack.extend(x)
    return out
def logos(s):
    p={}
    for m in re.finditer(r'Photos/Team/Medium/(\d+)\.png"[^>]*>\s*<span>([^<]+)</span>', s):
        p[html.unescape(m.group(2)).strip()]='https://semedia.filgoal.com/Photos/Team/Medium/%s.png'%m.group(1)
    return p
def scores(s):
    out={}
    for m in re.finditer(r'data-match-id="(\d+)"(.*?)</li>', s, re.S):
        b=m.group(2)
        names=re.findall(r'<span>([^<]+)</span>', b)
        hs=re.search(r'class="home-score">(?:<text>\s*</text>)?\s*([\d-]+)', b)
        as_=re.search(r'class="away-score">([\d-]+)', b)
        stat=re.search(r'class="status[^"]*">\s*([^<]+)', b)
        if len(names)>=2 and hs and as_:
            h=html.unescape(names[0]).strip(); a=html.unescape(names[1]).strip()
            out[(h,a)]=dict(score=f"{hs.group(1).strip()} - {as_.group(1).strip()}", status=(stat.group(1).strip() if stat else ''))
    return out

# الشعارات: مابناخدهاش من صفحة اليوم (الربط فيها بيغلط) — بنجيبها من أسماء الفرق المعروفة عندنا
AR2EN = {
 "الأهلي":"Al Ahly", "الزمالك":"Zamalek", "بيراميدز":"Pyramids", "المصري":"Al Masry",
 "سموحة":"Smouha", "المقاولون العرب":"Al-Mokawloon al-Arab", "زد":"ZED",
 "سيراميكا كليوباترا":"Ceramica Cleopatra", "الجونة":"El Gouna", "القناة":"El Qanah",
 "بترول أسيوط":"Asyut Petroleum", "إنبي":"ENPPI", "الشرقية إنبي":"ENPPI",
 "طلائع الجيش":"Tala'ea El Gaish", "غزل المحلة":"Ghazl El Mahallah", "وادي دجلة":"Wadi Degla",
 "مودرن سبورت":"Modern Sport", "بتروجت":"Petrojet", "م.السـويس بتروجت":"Petrojet",
}
def norm_ar(x):
    x = (x or "").replace("\u0640", "")
    for ch in "أإآ":
        x = x.replace(ch, "ا")
    return " ".join(x.split())
def known_badges():
    """أسماء الفرق الإنجليزية -> شعارها من data.js (اللي راجعناه بصريًا)."""
    try:
        src = open("data.js", encoding="utf-8").read()
        m = re.search(r"window\.TV\s*=\s*(\{.*\})\s*;?\s*$", src, re.S)
        tv = json.loads(m.group(1))
    except Exception:
        return {}
    out = {}
    for x in tv.get("matches", []):
        if x.get("l") == "الدوري المصري":
            if x.get("h"): out[x["h"]] = x.get("hl") or ""
            if x.get("a"): out[x["a"]] = x.get("al") or ""
    return out

today=datetime.date.today()
logo_map={}; sc={}; cup={}
for off in range(-45,31):
    d=(today+datetime.timedelta(days=off)).isoformat()
    try: s=fetch(f"https://www.filgoal.com/matches?date={d}")
    except Exception as e:
        print('FAIL',d,type(e).__name__); continue
    logo_map.update(logos(s)); sc.update(scores(s))
    for ev in ld_events(s):
        desc=ev.get('description') or ''
        if 'كأس مصر' not in desc or 'سيدات' in desc: continue
        h=(ev.get('homeTeam') or {}).get('name'); a=(ev.get('awayTeam') or {}).get('name')
        m=re.search(r'كأس مصر\s*-\s*([^-]+)$', desc)
        cup[(h,a,ev.get('startDate'))]=dict(s=ev.get('startDate'),h=h,a=a,round=(m.group(1).strip() if m else ''),venue=((ev.get('location') or {}).get('name') or ''))
ms=[]
AR2EN_N={norm_ar(k):v for k,v in AR2EN.items()}
AR2EN_N.setdefault(norm_ar("م.السـويس بتروجت"), "Petrojet")
_BADGES=known_badges()
for k,v in sorted(cup.items(), key=lambda x:x[1]['s']):
    badges = globals().get('_BADGES') or {}
    v['hl']=badges.get(AR2EN_N.get(norm_ar(v['h']),''),'')
    v['al']=badges.get(AR2EN_N.get(norm_ar(v['a']),''),'')
    x=sc.get((v['h'],v['a'])) or {}
    v['score']=x.get('score',''); v['status']=x.get('status','')
    ms.append(v)
if len(ms) < 3:
    print('too few cup matches scraped, keeping the previous file'); raise SystemExit(0)
out={'updated':int(datetime.datetime.now(datetime.timezone.utc).timestamp()*1000),'source':'https://www.filgoal.com/championships/1711','matches':ms}
json.dump(out,open('media/eg-cup.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('cup matches',len(ms),'teams with logo',len(logo_map))
for m in ms: print(m['s'],m['h'],'×',m['a'],'|',m['round'],'|',m['score'] or '-',m['status'])
