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
for k,v in sorted(cup.items(), key=lambda x:x[1]['s']):
    v['hl']=logo_map.get(v['h'],''); v['al']=logo_map.get(v['a'],'')
    x=sc.get((v['h'],v['a'])) or {}
    v['score']=x.get('score',''); v['status']=x.get('status','')
    ms.append(v)
if len(ms) < 3:
    print('too few cup matches scraped, keeping the previous file'); raise SystemExit(0)
out={'updated':int(datetime.datetime.now(datetime.timezone.utc).timestamp()*1000),'source':'https://www.filgoal.com/championships/1711','matches':ms}
json.dump(out,open('media/eg-cup.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('cup matches',len(ms),'teams with logo',len(logo_map))
for m in ms: print(m['s'],m['h'],'×',m['a'],'|',m['round'],'|',m['score'] or '-',m['status'])
