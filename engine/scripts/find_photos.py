#!/usr/bin/env python3
"""Video Editor v2 — gather free pictures and make a numbered contact sheet to choose from.

Unsplash (first choice; the ids come from its search page in the browser, see SKILL.md):
  .venv/bin/python scripts/find_photos.py <outdir> --unsplash "PAGEID photo-ID" ["PAGEID photo-ID" ...]
Wikimedia Commons (historic pictures; its search is often busy):
  .venv/bin/python scripts/find_photos.py <outdir> "query" ["query 2" ...]
Then download the ones you chose, large:
  .venv/bin/python scripts/find_photos.py <outdir> --get N [N ...]
"""
import html, json, os, re, subprocess, sys, time, urllib.parse
UA = 'photo-search-script/0.1'; out, rest = sys.argv[1], sys.argv[2:]; os.makedirs(out, exist_ok=True)
def get(url, to=None, pause=3):
    r = subprocess.run(['curl', '-sSL', '-m', '60', '-A', UA, '-w', '%{http_code}', '-o', to or f'{out}/r.json', url], capture_output=True, text=True); time.sleep(pause)
    if r.stdout != '200': print(f'  HTTP {r.stdout} {r.stderr.strip()}'); return None
    return to or json.load(open(f'{out}/r.json'))
rf = f'{out}/results.json'
if rest and rest[0] == '--get':
    R = json.load(open(rf))
    for n in map(int, rest[1:]):
        x = R[n]; to = f"{out}/{n}{x['ext']}"
        if get(x['big'], to): print(f"{to}  --credit '{x['credit']}'")
    sys.exit()
R = []
if rest and rest[0] == '--unsplash':
    for x in rest[1:]:
        page, pid = x.split(); base = f'https://images.unsplash.com/{pid}'
        if get(f'{base}?w=400&q=70&fm=jpg', f'{out}/t{len(R)}.jpg', .2): R.append({'title': page, 'ext': '.jpg', 'big': f'{base}?w=3000&q=88&fm=jpg', 'credit': f'unsplash.com/photos/{page}, Unsplash licence'})
    rest = []
strip = lambda s: html.unescape(re.sub(r'<[^>]+>', '', s)).strip()[:80]
for q in rest:
    d = get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(dict(action='query', format='json', generator='search', gsrsearch=f'filetype:bitmap {q}', gsrnamespace=6, gsrlimit=20, prop='imageinfo', iiprop='url|size|extmetadata', iiurlwidth=330, iiextmetadatafilter='LicenseShortName|Artist')))
    if not d or 'error' in d: print('  Commons is busy, stopping. Use Unsplash in the browser, or try again in a few minutes.'); break
    k = 0
    for p in sorted(d.get('query', {}).get('pages', {}).values(), key=lambda p: p['index']):
        i = p['imageinfo'][0]; m = i.get('extmetadata', {}); lic = m.get('LicenseShortName', {}).get('value', '?')
        if min(i['width'], i['height']) < 1000 or not re.match(r'(CC0|Public domain|CC BY( |$)|PD)', lic) or not i['url'].lower().endswith(('.jpg', '.jpeg', '.png')): continue
        name = p['title'][5:]; th = f'{out}/t{len(R)}.jpg'
        if k < 8 and get(i['thumburl'], th):
            by = strip(m.get('Artist', {}).get('value', 'unknown')).replace("'", '')
            R.append({'title': name, 'ext': os.path.splitext(name)[1].lower(), 'big': i['url'] if i['width'] <= 3840 else f'https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(name)}?width=3840', 'credit': f"{name.replace(chr(39), '')}, {by}, Wikimedia Commons, {lic}"}); k += 1
    print(f'{q}: {k} usable')
json.dump(R, open(rf, 'w'), indent=1)
if R:
    from PIL import Image, ImageDraw
    c = 6; S = Image.new('RGB', (c * 260, -(-len(R) // c) * 260), 'white'); D = ImageDraw.Draw(S)
    for n, x in enumerate(R):
        t = Image.open(f'{out}/t{n}.jpg').convert('RGB'); t.thumbnail((250, 250)); S.paste(t, (n % c * 260, n // c * 260)); D.rectangle((n % c * 260, n // c * 260, n % c * 260 + 34, n // c * 260 + 20), fill='black'); D.text((n % c * 260 + 5, n // c * 260 + 4), str(n), fill='white')
        print(n, x['title'][:100])
    S.save(f'{out}/sheet.jpg'); print(f'look at {out}/sheet.jpg')
