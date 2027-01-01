#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يدوّر على صفحات القنوات الناقصة في دليل السينما.كوم ويسجّل رقم الصفحة لو لقاه.

- بيقرا channels.js، وياخد القنوات اللي ملهاش رقم صفحة (site مش رقم).
- بيمسح أرقام صفحات دليل القنوات، وبيقرا اسم القناة من عنوان الصفحة.
- لو الاسم طابق قناة ناقصة، بيسجّل الرقم في channels.js (والسحب بعدها بياخد الجدول لو موجود).
"""
import json
import re
import sys
import time
import html
import urllib.request
import concurrent.futures

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
ID_RANGE = range(1100, 1460)


def norm(s):
    s = re.sub(r'^قناة\s+', '', s.strip())
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = s.replace('ة', 'ه').replace('ى', 'ي').replace('ـ', '')
    return re.sub(r'\s+', ' ', s).strip()


def page(i):
    try:
        r = urllib.request.Request(f"https://elcinema.com/tvguide/{i}/", headers={'User-Agent': UA})
        s = urllib.request.urlopen(r, timeout=20).read().decode('utf-8', 'replace')
        m = re.search(r'<title>دليل قناة ([^-]+?)\s*-', s)
        name = html.unescape(m.group(1)).strip() if m else ''
        blocks = len(re.split(r'(?=<div class="boxed-category-)', s)) - 1
        return (i, name, blocks)
    except Exception:
        return (i, '', 0)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'channels.js'
    src = open(path, encoding='utf-8').read()
    chans = json.loads(re.search(r'window\.CHANNELS=(\[.*\]);', src, re.S).group(1))
    missing = {norm(c['name']): c for c in chans if not str(c.get('site') or '').isdigit()}
    if not missing:
        print('كل القنوات عندها رقم صفحة')
        return 0
    print(f'{len(missing)} قناة بدون رقم صفحة، بندور عليهم…')
    found = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for i, name, blocks in ex.map(page, ID_RANGE):
            if not name:
                continue
            n = norm(name)
            if n in missing:
                found[n] = (i, name, blocks)
    if not found:
        print('مفيش صفحات جديدة')
        return 0
    changed = 0
    for n, (i, name, blocks) in found.items():
        c = missing[n]
        c['site'] = str(i)
        changed += 1
        print(f"  {c['name']} -> صفحة {i} ({blocks} برنامج)")
    if changed:
        lines = "window.CHANNELS=[\n" + ",\n".join(json.dumps(c, ensure_ascii=False) for c in chans) + "\n];\n"
        open(path, 'w', encoding='utf-8').write(lines)
        print(f'اتحدثت {changed} قناة')
    return 0


if __name__ == '__main__':
    sys.exit(main())
