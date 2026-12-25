"""Video Editor v2 — cut the speaker out of cut.mp4 in natural warm colour. Used by render.py; only the frames that
speaker scenes show are made, and kept in jobs/<job>/speaker/NNNNN.webp (NNNNN = frame of cut.mp4) until cut.mp4 changes.

Two Vision masks are merged: the whole-subject mask is solid (keeps headphones, hands) but drags a rim of wall along;
the person mask has soft hair but holes. Levels are measured once per job, so brightness never flickers.
"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, '..', 'node_modules', '.cache', 'video-editor-v2')
CHUNK = 48

def tool():
    src, exe = os.path.join(HERE, 'matte.swift'), os.path.join(CACHE, 'matte')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src):
        os.makedirs(CACHE, exist_ok=True); subprocess.run(['swiftc', '-O', src, '-o', exe], check=True)
    return exe

def probe(video, key):
    return subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', f'stream={key}', '-of', 'csv=p=0', video]).decode().strip().strip(',')

def levels(video, exe, tmp):
    """black and white point of the speaker, from 5 frames spread over the clip"""
    n = int(probe(video, 'nb_frames')); d = tempfile.mkdtemp(dir=tmp); v = []
    try:
        for k in range(5):
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{(k + .5) * n / 5 / 30:.3f}', '-i', video, '-frames:v', '1', '-vf', 'scale=1080:1920', f'{d}/{k:05d}.bmp'], check=True)
        subprocess.run([exe, 'speaker', d], check=True, stdout=subprocess.DEVNULL)
        for k in range(5):
            m = cv2.imread(f'{d}/i_{k:05d}.png', 0)
            if m is not None: v.append(cv2.cvtColor(cv2.imread(f'{d}/{k:05d}.bmp'), cv2.COLOR_BGR2GRAY)[m > 200] / 255.)
    finally: shutil.rmtree(d)
    if not v: sys.exit('no person found in the footage')
    lo, hi = np.percentile(np.concatenate(v), [1.5, 98.5])
    hdr = probe(video, 'color_transfer') in ('arib-std-b67', 'smpte2084')  # HDR phone footage decodes flat and pale
    return {'lo': round(float(lo), 3), 'hi': round(float(max(hi, lo + .3)), 3), 'sat': 1.45 if hdr else 1.12}

def merge(job):
    d, n, out, L, face = job
    c = cv2.imread(f'{d}/{n}.bmp').astype(np.float32) / 255
    i, p = cv2.imread(f'{d}/i_{n}.png', 0), cv2.imread(f'{d}/p_{n}.png', 0)
    if i is None or p is None: i = i if i is not None else (p if p is not None else np.zeros(c.shape[:2], np.uint8)); p = p if p is not None else i
    f = lambda x: x.astype(np.float32) / 255
    core = f(cv2.GaussianBlur(cv2.erode(i, np.ones((15, 15), np.uint8)), (0, 0), 4))
    lim = f(cv2.GaussianBlur(cv2.dilate(i, np.ones((5, 5), np.uint8)), (0, 0), 2)); soft = f(p)
    # wall seen through a gap (headphones, an elbow): the person mask doubts it and its colour is the wall's
    small = cv2.resize(c, (270, 480), interpolation=cv2.INTER_AREA); o = (cv2.resize(cv2.dilate(i, np.ones((25, 25), np.uint8)), (270, 480)) < 10).astype(np.float32)
    w = cv2.GaussianBlur(o, (0, 0), 30); wall = cv2.GaussianBlur(small * o[..., None], (0, 0), 30) / np.maximum(w, 1e-3)[..., None]
    off = np.abs(c - cv2.resize(wall, (1080, 1920))).max(2); near, near2 = (1 - np.clip((off - t) / .08, 0, 1) for t in (.10, .17))
    gap = near * np.clip((.93 - soft) / .15, 0, 1) * (cv2.resize(w, (1080, 1920)) > .02)
    # a closed hole in the sharp mask is real but too small: let it grow over wall-coloured pixels around it
    q, lab, st, _ = cv2.connectedComponentsWithStats((i < 128).astype(np.uint8)); hole = np.zeros(i.shape, np.uint8)
    for j in range(1, q):
        x, yy, ww, hh, size = st[j]
        if 25 < size < 4000 and x > 0 and yy > 0 and x + ww < 1080 and yy + hh < 1920: hole[lab == j] = 1
    if hole.any(): gap = np.maximum(gap, np.maximum(hole, near2 * np.clip((.985 - soft) / .03, 0, 1) * cv2.dilate(hole, np.ones((61, 61), np.uint8))))
    core = core * (1 - cv2.GaussianBlur(gap, (0, 0), 1.2))
    a = np.maximum(core, np.minimum(np.clip((soft - .12) / .8, 0, 1), lim)) * (1 - cv2.GaussianBlur(gap, (0, 0), 1))
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY); y = np.clip((g - L['lo'] * .85) / (L['hi'] - L['lo'] * .85), 0, 1) * .97
    y = y * y * (3 - 2 * y) * .45 + y * .55
    k = np.ones_like(y)
    if face:  # bright wall caught between dark hairs: darken only the rim, only above the eyes, only if the hair is dark
        fx, fy, fw, fh = face; mid = fy + fh * .4
        hair = y[int(max(0, fy - fh * .25)):int(max(1, fy)), int(max(0, fx + fw * .2)):int(fx + fw * .8)]
        if hair.size and np.median(hair) < .35:
            band = np.clip((mid - np.arange(1920, dtype=np.float32)[:, None]) / 80, 0, 1) * np.clip(1 - core, 0, 1)
            k = 1 - band * (1 - np.minimum(1, .16 / np.maximum(y, .01)))
    o = (y[..., None] + (c - g[..., None]) * L['sat']) * k[..., None]
    o = np.clip(o * np.array([.93, .985, 1.03], np.float32) + np.array([.012, .008, .015], np.float32), 0, 1)
    rgba = np.dstack([o[..., ::-1], a]); Image.fromarray((rgba * 255).astype(np.uint8)).save(out + '.tmp', 'WEBP', quality=90, method=1); os.replace(out + '.tmp', out)
    solid = a > .5; ys = np.nonzero(solid.sum(1) > 25)[0]
    return n, {'face': face, 'top': int(ys[0]) if len(ys) else 0, 'left': bool(solid[:, :4].any()), 'right': bool(solid[:, -4:].any())}

def cutouts(jobdir, frames):
    """make the missing frames; returns {frame: {face, top, left, right}}"""
    video, out = os.path.join(jobdir, 'cut.mp4'), os.path.join(jobdir, 'speaker'); exe = tool()
    tmp = os.path.join(CACHE, 'tmp-' + os.path.basename(jobdir)); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)  # raw frames; a crash is cleaned up by the next run
    st = os.stat(video); key = f'{st.st_size}-{int(st.st_mtime)}-{int(os.path.getmtime(__file__))}-{int(os.path.getmtime(os.path.join(HERE, "matte.swift")))}'
    mf = os.path.join(out, 'meta.json'); meta = json.load(open(mf)) if os.path.exists(mf) else {}
    if meta.get('key') != key:
        shutil.rmtree(out, ignore_errors=True); os.makedirs(out); meta = {'key': key, 'levels': levels(video, exe, tmp), 'frames': {}}
    todo = [n for n in sorted(frames) if str(n) not in meta['frames']]
    runs = []
    for n in todo:
        if runs and n == runs[-1][-1] + 1 and len(runs[-1]) < CHUNK: runs[-1].append(n)
        else: runs.append([n])
    def masks(ns):
        d = tempfile.mkdtemp(dir=tmp)
        # half a frame early, so the first decoded frame is exactly ns[0]
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{max(0, (ns[0] - .5) / 30):.4f}', '-i', video, '-frames:v', str(len(ns)), '-vf', 'scale=1080:1920', '-fps_mode', 'passthrough', '-start_number', str(ns[0]), f'{d}/%05d.bmp'], check=True)
        r = subprocess.run([exe, 'speaker', d], check=True, capture_output=True, text=True).stdout
        return d, {l.split()[0]: [round(float(x), 1) for x in l.split()[1:]] for l in r.splitlines()}
    with ThreadPoolExecutor(2) as tp, ThreadPoolExecutor(4) as pp:
        # two chunks of masks at a time: more would fill memory and disk with raw frames
        for q in range(0, len(runs), 2):
            for (d, faces), ns in zip(tp.map(masks, runs[q:q + 2]), runs[q:q + 2]):
                for n, m in pp.map(merge, [(d, f'{n:05d}', os.path.join(out, f'{n:05d}.webp'), meta['levels'], faces.get(f'{n:05d}')) for n in ns if os.path.exists(f'{d}/{n:05d}.bmp')]): meta['frames'][str(int(n))] = m
                shutil.rmtree(d)
            json.dump(meta, open(mf, 'w')); print(f'  cutout {min(len(todo), sum(map(len, runs[:q + 2])))}/{len(todo)}', flush=True)
    shutil.rmtree(tmp)
    return {int(k): v for k, v in meta['frames'].items()}
