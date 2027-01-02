import json, re, sys, time, urllib.request, html, os
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept-Language":"ar"}
OUT='media/titles.json'
st=json.load(open('/workspace/w2w/state.json',encoding='utf-8'))['works']
cur=json.load(open(OUT,encoding='utf-8')) if os.path.exists(OUT) else {}
budget=int(sys.argv[1]) if len(sys.argv)>1 else 90
start=time.time()
done=0
for title,path in st.items():
    if title in cur: continue
    if time.time()-start > budget: break
    try:
        h=urllib.request.urlopen(urllib.request.Request('https://elcinema.com'+path, headers=UA), timeout=20).read().decode('utf-8','replace')
        ar=re.search(r'<span[^>]*class="left notranslate"[^>]*dir="rtl"[^>]*>(.*?)</span>', h, re.S)
        en=re.search(r'<span[^>]*dir="ltr"[^>]*>(.*?)</span>', h, re.S)
        clean=lambda x: html.unescape(re.sub(r'<[^>]+>','',x)).strip() if x else ''
        cur[title]={'ar':clean(ar.group(1) if ar else ''),'en':clean(en.group(1) if en else '')}
        done+=1
    except Exception as e:
        cur.setdefault(title,{'ar':'','en':''})
    time.sleep(0.55)
json.dump(cur, open(OUT,'w',encoding='utf-8'), ensure_ascii=False)
have=sum(1 for v in cur.values() if v.get('ar'))
print('fetched',done,'total entries',len(cur),'with arabic',have,'of',len(st))
