#!/usr/bin/env python3
"""Video Editor v2 — turn one downloaded picture into a scene layer: crop, cut the subject out, tint it to the palette.

usage: .venv/bin/python scripts/photo.py <job> <picture> --name NAME --credit "title, site/URL, licence" [--tint natural] [--crop x0,y0,x1,y1] [--whole]
Writes public/jobs/<job>/photos/NAME.webp + NAME.json + NAME.preview.jpg (LOOK AT IT) and records the credit.
  --tint   natural (colour photos: warmed) | sepia olive khaki rose peach teal mustard (black-and-white photos, or to force one colour)
  --crop   fractions of the picture, e.g. .5,0,1,.9 — use it to isolate one subject
  --whole  keep the picture as it is, shown in a cream frame (also what happens when no subject is found)
"""
import argparse, json, os, subprocess, sys, tempfile
import cv2, numpy as np
from PIL import Image, ImageOps
from cutout import tool

TINTS = {'sepia': ['#3B2A2A', '#8A6A3C', '#D3AE6A', '#FBEBC8'], 'olive': ['#2F3528', '#6F7845', '#B3AE6C', '#F3E9C0'], 'khaki': ['#3A3A2A', '#85814C', '#C6B676', '#F6EAC4'],
         'rose': ['#7B2438', '#C4596B', '#F0A9A8', '#FFF0DE'], 'peach': ['#4A1E22', '#A9573F', '#E79F78', '#FCE3C4'], 'teal': ['#173F47', '#3F8890', '#8CC5C2', '#F2F7E6'], 'mustard': ['#5A2A12', '#B9771F', '#EBAF3F', '#FFF3DB']}
ap = argparse.ArgumentParser(); ap.add_argument('job'); ap.add_argument('src'); ap.add_argument('--name', required=True); ap.add_argument('--credit', required=True)
ap.add_argument('--tint', default='natural', choices=['natural', *TINTS]); ap.add_argument('--crop'); ap.add_argument('--whole', action='store_true')
a = ap.parse_args()
out = os.path.join('public', 'jobs', a.job, 'photos'); os.makedirs(out, exist_ok=True)
im = ImageOps.exif_transpose(Image.open(a.src)).convert('RGB')
if a.crop:
    c = [float(x) for x in a.crop.split(',')]; im = im.crop((round(c[0] * im.width), round(c[1] * im.height), round(c[2] * im.width), round(c[3] * im.height)))
if max(im.size) > 3400: im.thumbnail((3400, 3400), Image.LANCZOS)
with tempfile.TemporaryDirectory() as d:
    im.save(f'{d}/in.png'); r = 3 if a.whole else subprocess.run([tool(), 'photo', f'{d}/in.png', f'{d}/m.png']).returncode
    if r not in (0, 3): sys.exit('subject cutout failed')
    m = cv2.imread(f'{d}/m.png', 0) if r == 0 else None
x = np.asarray(im).astype(np.float32) / 255; g = x @ np.array([.299, .587, .114], np.float32)
sel = m > 200 if m is not None and (m > 200).any() else np.ones(g.shape, bool)
lo, hi = np.percentile(g[sel], [1, 99]); v = np.clip((g - lo) / max(.15, hi - lo), 0, 1); v = v * v * (3 - 2 * v) * .4 + v * .6
if a.tint == 'natural':
    if float(np.abs(x - g[..., None])[sel].mean()) < .015: print('NOTE this picture is black and white: pick a --tint')
    o = np.clip((v[..., None] + (x - g[..., None]) * 1.15) * [1.03, .985, .93] + [.02, .01, .01], 0, 1)
else:
    s = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in TINTS[a.tint]], np.float32) / 255
    o = np.dstack([np.interp(v, [0, .3, .62, 1], s[:, k]) for k in range(3)])
rgb = (o * 255).astype(np.uint8); meta = {'framed': m is None}
if m is None: img = Image.fromarray(rgb)
else:
    # tighten the edge a little so no rim of the old background shows, then trim to the subject
    e = max(3, round(max(im.size) / 700)) | 1; al = cv2.GaussianBlur(cv2.erode(m, np.ones((e, e), np.uint8), borderValue=255), (0, 0), 1.1)
    H, W = al.shape; ys, xs = np.nonzero(al > 128); t = 6
    meta['touch'] = {'left': bool(xs.min() < t), 'right': bool(xs.max() > W - t), 'top': bool(ys.min() < t), 'bottom': bool(ys.max() > H - t)}
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    img = Image.fromarray(np.dstack([rgb, al])).crop((x0, y0, x1, y1))
meta.update(w=img.width, h=img.height); img.save(f'{out}/{a.name}.webp', quality=92, method=3)
json.dump(meta, open(f'{out}/{a.name}.json', 'w'))
pv = Image.new('RGB', img.size, '#8CC5C2'); pv.paste(img, (0, 0), img if img.mode == 'RGBA' else None); pv.thumbnail((900, 900)); pv.save(f'{out}/{a.name}.preview.jpg')
cf = os.path.join(out, 'credits.json'); cr = json.load(open(cf)) if os.path.exists(cf) else {}
cr[a.name] = a.credit; json.dump(cr, open(cf, 'w'), indent=1)
print(f"{a.name}: {img.width}x{img.height}, {'framed whole picture' if m is None else 'cutout, reaches the picture edge at: ' + (', '.join(k for k, b in meta['touch'].items() if b) or 'none')}\nlook at {out}/{a.name}.preview.jpg")
if min(img.size) < 700: print('WARN small picture: it will look soft. Find a larger one.')
