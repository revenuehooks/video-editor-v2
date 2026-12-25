#!/usr/bin/env python3
"""Video Editor v2 — check the plan, work out every time and position, make missing cutouts, render, add sound, verify.

usage: .venv/bin/python scripts/render.py <job> [--check] [--draft] [--out FILE.mp4] [--sheet DIR]
  --check  only read the plan and print the scene table (a second; run it before showing the plan to the user)
  --draft  half size, to look at quickly
Reads  public/jobs/<job>/plan.json, words.json, photos/.  Writes build.json, sheet.jpg (one frame per scene) and
cuts.jpg (8 frames in a row across each cut) into the job folder, and the video to --out. plan.json is described in SKILL.md.
"""
import argparse, difflib, json, math, os, re, subprocess, sys
from PIL import ImageFont
os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1'); sys.dont_write_bytecode = True

ap = argparse.ArgumentParser(); ap.add_argument('job'); ap.add_argument('--check', action='store_true'); ap.add_argument('--draft', action='store_true'); ap.add_argument('--out'); ap.add_argument('--sheet')
a = ap.parse_args()
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
J = os.path.join('public', 'jobs', a.job); P = lambda *n: os.path.join(J, *n)
FPS, IN_ZOOM = 30, .86          # IN_ZOOM: scenes start at 86% size (src/Edit.tsx), so pictures must reach past the screen
EDGE_L, EDGE_R, EDGE_B = 540 - 540 / IN_ZOOM - 8, 540 + 540 / IN_ZOOM + 8, 960 + 960 / IN_ZOOM + 8
errors, warns = [], []
FUT = '/System/Library/Fonts/Supplemental/Futura.ttc'; MED, BOLD = (ImageFont.truetype(FUT, 200, index=i) for i in (0, 2))
norm = lambda s: re.sub(r"[^\w']", '', s.lower().replace('’', "'"))

def width(text, font, spacing):   # em
    t = text.upper(); return font.getlength(t) / 200 + spacing * len(t)
def fit(text, font, spacing, most, room=950):   # 950 px still fits after the slow 6% push
    return min(most, math.floor(room / max(.1, width(text, font, spacing))))

# 1. plan + words
plan, words = json.load(open(P('plan.json'))), json.load(open(P('words.json')))
sets = json.load(open('src/sets.json'))
cut_frames = int(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', P('cut.mp4')]).decode().strip().strip(','))
r0 = round(plan.get('range', [0, 0])[0] * FPS)
r1 = min(cut_frames, round(plan['range'][1] * FPS)) if 'range' in plan else min(cut_frames, round((words[-1]['e'] + .12) * FPS))
spoken = [w for w in words if r0 <= (w['s'] + w['e']) / 2 * FPS < r1 and norm(w['w'])]
hold = round(plan.get('hold', .4) * FPS); total = r1 - r0 + hold
fr = lambda t: max(0, round(t * FPS) - r0)

# 2. match what the scenes say to what was spoken, word by word, in order
scenes, pos = [], 0
for i, sc in enumerate(plan['scenes']):
    tag = f"scene {i + 1} \"{sc['say']}\""; parts = {'before': [], 'big': [], 'after': [], 'plaque': []}; where = 'before'; first = None; big_end = 0
    for tok in re.findall(r'\*[^*]+\*|\([^)]*\)|\||[^\s*()|]+', sc['say']):
        if tok == '|': where = 'plaque'; continue
        star, quiet = tok[0] == '*', tok[0] == '('
        if star and parts['big']: errors.append(f'{tag}: only one *big* phrase per scene')
        for w in tok.strip('*()').split():
            if not norm(w): continue
            if pos >= len(spoken) or norm(spoken[pos]['w']) != norm(w):
                said = ' '.join(x['w'] for x in spoken[pos:pos + 6]) or '(nothing left)'
                sys.exit(f'ERROR {tag}: expected "{w}" but the voice says "{said}" at {spoken[pos]["s"] if pos < len(spoken) else r1 / FPS:.2f}s.\n      Write every spoken word in order; put words you do not want on screen in (brackets); fix mishearings in words.json.')
            x = spoken[pos]; pos += 1; first = x if first is None else first
            if star: big_end = fr(x['e'])
            if not quiet: parts['big' if star else where].append([w.rstrip('.,;:') or w, fr(x['s'])])
        if star and where == 'before': where = 'after'
    if first is None: sys.exit(f'ERROR {tag}: no words')
    start = 0 if i == 0 else fr(sc['from']) if 'from' in sc else fr(first['s']) - 1
    scenes.append({'sc': sc, 'tag': tag, 'parts': parts, 'from': start, 'big_end': big_end})
if pos < len(spoken): sys.exit(f"ERROR words after the last scene are not in the plan: \"{' '.join(x['w'] for x in spoken[pos:pos + 12])}\"")
for i, s in enumerate(scenes): s['dur'] = (scenes[i + 1]['from'] if i + 1 < len(scenes) else total) - s['from']

# 3. checks on the plan
speaker_t = 0
for i, s in enumerate(scenes):
    sc, d, tag = s['sc'], s['dur'] / FPS, s['tag']; kind = sc.get('kind', 'speaker')
    if s['dur'] < 8: errors.append(f'{tag}: only {d:.2f}s long')
    elif d < .7: warns.append(f'{tag}: {d:.2f}s is too short to read; join it to a neighbour')
    if d > 3.4: warns.append(f'{tag}: {d:.1f}s without a new picture; split it')
    if kind not in ('speaker', 'photo', 'card'): errors.append(f'{tag}: unknown kind {kind}')
    if sc.get('set') not in sets: errors.append(f"{tag}: set must be one of {', '.join(sets)}")
    if i and sc.get('set') == scenes[i - 1]['sc'].get('set'): warns.append(f'{tag}: same colour as the scene before')
    if sc.get('action', 'slam') not in ('slam', 'strike', 'plain'): errors.append(f"{tag}: unknown action {sc['action']}")
    if 'action' in sc and not s['parts']['big']: errors.append(f'{tag}: action needs a *big* word')
    if kind == 'photo' and not a.check and not os.path.exists(P('photos', f"{sc.get('photo')}.json")): errors.append(f"{tag}: photo {sc.get('photo')} not made yet (scripts/photo.py)")
    if kind == 'speaker': speaker_t += s['dur']
if speaker_t < .25 * total: warns.append(f'the speaker is on screen {speaker_t / total:.0%} of the time; aim for at least 25%')
if scenes[0]['sc'].get('kind', 'speaker') != 'speaker': warns.append('open on the speaker, so viewers see who is talking')
if scenes[-1]['sc'].get('kind', 'speaker') != 'speaker': warns.append('ends on a picture: ending on the speaker in the first scene\'s colour makes the reel loop')
used = [s['sc']['photo'] for s in scenes if s['sc'].get('photo')]
for p in {p for p in used if used.count(p) > 1}: warns.append(f'photo {p} is used {used.count(p)} times')

print(f'{total / FPS:.1f}s, {len(scenes)} scenes, speaker on screen {speaker_t / total:.0%}')
for i, s in enumerate(scenes): print(f"{i + 1:>3} {s['from'] / FPS:6.2f}s {s['dur'] / FPS:4.1f}s  {s['sc'].get('kind', 'speaker'):8}{s['sc'].get('set', '?'):9}{(s['sc'].get('photo') or s['sc'].get('framing', '')):16}{s['sc']['say']}")
for w in warns: print('WARN ', w)
for e in errors: print('ERROR', e)
if errors: sys.exit(1)
if a.check: sys.exit()

# 4. speaker cutouts for the frames that need them
import cutout, sound, speech
need = {min(cut_frames - 1, r0 + s['from'] + k) for s in scenes if s['sc'].get('kind', 'speaker') == 'speaker' for k in range(s['dur'])}
meta = cutout.cutouts(J, need) if need else {}

# 5. layout
med = lambda v: sorted(v)[len(v) // 2]
def layout(i, s):
    sc, parts, F = s['sc'], s['parts'], s['from']; kind = sc.get('kind', 'speaker'); rel = lambda ws: [[w, max(0, f - F)] for w, f in ws]
    o = {'from': F, 'dur': s['dur'], 'first': i == 0, 'last': i == len(scenes) - 1, 'kind': kind, 'set': sc['set'], 'lines': []}
    y = 290 if kind != 'card' else 760
    def small(ws, most):
        nonlocal y
        text = ' '.join(w for w, _ in ws); size = fit(text, MED, .08, most, 900)
        if size < 50 and len(ws) > 2:   # too long for one line: two lines
            h = len(ws) // 2; small(ws[:h], most); small(ws[h:], most); return
        o['lines'].append({'words': rel(ws), 'y': y, 'size': size}); y += round(size * 1.35)
        if size < 50: warns.append(f"{s['tag']}: small text is only {size}px high; shorten the line")
    if kind == 'speaker' and parts['before'] and parts['big'] and parts['after'] and not parts['plaque']: parts['plaque'], parts['after'] = parts['after'], []
    if parts['before']: small(parts['before'], 88 if parts['big'] else 100)
    elif parts['big']: y -= 25
    bigsize = 0
    if parts['big']:
        text = ' '.join(w for w, _ in parts['big']); bigsize = fit(text, BOLD, -.01, 215)
        if bigsize < 95: warns.append(f"{s['tag']}: big word is only {bigsize}px high; use a shorter phrase")
        at = parts['big'][0][1] - F; o['big'] = {'text': text, 'at': max(0, at), 'end': max(at + 4, min(s['big_end'] - F - 2, s['dur'] - 8)), 'y': y, 'size': bigsize, 'action': sc.get('action', 'slam')}
        y += round(bigsize * 1.07)
    if parts['after']: small(parts['after'], 92)
    if parts['plaque']:
        size = fit(' '.join(w for w, _ in parts['plaque']), MED, .08, 72, 820); o['plaque'] = {'words': rel(parts['plaque']), 'y': 1440, 'size': size}
    onpic = bool(parts['big']) and not parts['after']      # the subject may cover the feet of a big word: depth
    if kind == 'speaker':
        fs = [meta[f] for f in range(r0 + F, r0 + F + s['dur']) if f in meta]; faces = [m['face'] for m in fs if m['face']]
        close = sc.get('framing', 'close' if parts['big'] else 'medium') == 'close'; o['backdrop'] = sc.get('backdrop', 'arches' if close else 'disc')
        top = sorted(m['top'] for m in fs)[len(fs) // 10]
        if faces: fw, fx = med([f[2] for f in faces]), med([f[0] + f[2] / 2 for f in faces])
        else: fw, fx = 420, 540; warns.append(f"{s['tag']}: no face found, speaker placed by default")
        L, R, B = (0, 1080, 1928) if i == 0 else (EDGE_L, EDGE_R, EDGE_B); tl, tr = any(m['left'] for m in fs), any(m['right'] for m in fs)
        want = (560 if close else 490) / fw; k = max(want, (R - L) / 1080 if tl and tr else 0); hair = min(640, max(520, y + 25))
        k = max(k, (B - hair) / max(200, 1920 - top)); k = min(k, max(2.4, (R - L) / 1080)); x = 540 - fx * k
        if tl: x = min(x, L)
        if tr: x = max(x, R - 1080 * k)
        o['discY'] = max(1010, y + 545)
        o['speaker'] = {'src0': r0 + F, 'srcMax': cut_frames - 1, 'x': round(x), 'y': round(hair - top * k), 'w': round(1080 * k)}
        if faces:
            chin = hair + (med([f[1] + f[3] for f in faces]) - top) * k
            if 'plaque' in o: o['plaque']['y'] = round(min(1560, max(1440, chin + 50)))   # never over the mouth
            if chin > 1600: warns.append(f"{s['tag']}: the chin sits at {chin:.0f} px, under Instagram's caption; the speaker is very close to the camera")
        if k > 1.9: warns.append(f"{s['tag']}: speaker enlarged {k:.1f}x, will look soft (they are small in the footage)")
    elif kind == 'photo':
        m = json.load(open(P('photos', f"{sc['photo']}.json"))); w, h = m['w'], m['h']; z = sc.get('zoom', 1); o['backdrop'] = sc.get('backdrop', 'arches')
        top = y - round(bigsize * .17) if onpic else y + 25; bottom = 1420 if 'plaque' in o else 1600
        if m['framed']:
            k = min(920 / w, (bottom - y - 40) / h) * z; o['photo'] = {'src': f"{sc['photo']}.webp", 'x': round(540 - w * k / 2), 'y': round(max(y + 40, (y + bottom - h * k) / 2)), 'w': round(w * k), 'framed': True}
        else:
            t = m['touch']; L, R = EDGE_L, EDGE_R
            if t['bottom']: k = max(min(1000 / w, 1.5), (EDGE_B - top) / h)
            else: k = min(1000 / w, (bottom - top) / h)
            if t['left'] and t['right']: k = max(k, (R - L) / w)
            k *= z; base = top + h * k; x = 540 - w * k * sc.get('x', .5)
            if t['left']: x = min(x, L)
            if t['right']: x = max(x, R - w * k)
            if t['left'] and x > L + 1 or t['right'] and x + w * k < R - 1: warns.append(f"{s['tag']}: photo edge will show at the side; raise zoom")
            if t['bottom'] and base < EDGE_B - 1: warns.append(f"{s['tag']}: photo's cut-off bottom will show; raise zoom")
            if t['top']: warns.append(f"{s['tag']}: the subject is cut off flat at the top of its photo; pick another picture or remake it with --whole")
            if not t['bottom'] and base < 1380: top += round(1380 - base); base = 1380
            o['photo'] = {'src': f"{sc['photo']}.webp", 'x': round(x), 'y': round(top), 'w': round(w * k)}
            if not t['bottom'] and sc.get('table', True): o['photo']['table'] = round(base - .16 * h * k)
            if k > 1.6: warns.append(f"{s['tag']}: photo enlarged {k:.1f}x, will look soft")
    else: o['backdrop'] = sc.get('backdrop', 'arches')
    return o
n0 = len(warns); build = {'job': a.job, 'frames': total, 'scenes': [layout(i, s) for i, s in enumerate(scenes)]}
json.dump(build, open(P('build.json'), 'w'), indent=1)
for w in warns[n0:]: print('WARN ', w)

# 6. picture and sound at the same time
bundle = subprocess.check_output(['node', 'scripts/bundle.mjs']).decode().strip().splitlines()[-1]
vid, wav, out = P('silent.mp4'), P('mix.wav'), os.path.abspath(a.out or P('draft.mp4' if a.draft else 'final.mp4'))
v = subprocess.Popen(['npx', 'remotion', 'render', bundle, 'Edit', vid, f"--props={P('build.json')}", '--muted', '--crf=16', '--color-space=bt709', '--concurrency=5', '--log=error', *(['--scale=0.5'] if a.draft else [])])
sound.mix(P('cut.mp4'), r0 / FPS, total / FPS, (r1 - r0) / FPS, build, wav)
if v.wait(): sys.exit('render failed')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', vid, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', out], check=True)

# 7. look and listen
sh = a.sheet or J; os.makedirs(sh, exist_ok=True); n = len(scenes); cols = min(n, 6)
pick = '+'.join(f"eq(n,{s['from'] + (s['dur'] - 2 if s['last'] else max(1, s['dur'] - 6))})" for s in build['scenes'])
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-vf', f"select='{pick}',scale=320:-2,tile={cols}x{math.ceil(n / cols)}", '-frames:v', '1', os.path.join(sh, 'sheet.jpg')], check=True)
if n > 1:
    cs = [s['from'] for s in build['scenes'][1:]][:8]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-vf', f"select='{'+'.join(f'between(n,{c - 3},{c + 4})' for c in cs)}',scale=200:-2,tile=8x{len(cs)}", '-frames:v', '1', os.path.join(sh, 'cuts.jpg')], check=True)
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', out, '-vf', 'blackdetect=d=0.03:pic_th=0.98', '-af', 'ebur128=peak=true:framelog=quiet', '-f', 'null', '-'], capture_output=True, text=True).stderr
if 'black_start' in r: print('WARN black frames in the video')
print('loudness', re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1], 'LUFS, peak', re.findall(r'Peak:\s+(-?[\d.]+)', r)[-1], 'dB')
chk = P('check.wav')
for f, ss, t in ((out, 0, total / FPS), (P('cut.mp4'), r0 / FPS, (r1 - r0) / FPS)):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{ss:.3f}', '-t', f'{t:.3f}', '-i', f, '-vn', '-ac', '1', '-ar', '16000', chk], check=True)
    got = [norm(x['w']) for x in speech.transcribe(chk, [(0, t)], plan.get('locale', 'en_US'))[0]]
    if f == out: mixed = got
def understood(heard):   # positions of the planned words the speech model recognised
    return {i + k for i, _, n in difflib.SequenceMatcher(None, want, heard, False).get_matching_blocks() for k in range(n)}
want = [norm(x['w']) for x in spoken]; bare = understood(got); lost = bare - understood(mixed); unclear = [want[i] for i in range(len(want)) if i not in bare]
print('CHECK the effects cover: ' + ', '.join(want[i] for i in sorted(lost)) if lost else 'the effects cover no words')
if unclear: print('CHECK said unclearly in the recording itself, confirm with the user: ' + ', '.join(unclear))
for f in (chk, vid): os.remove(f)
cf = P('photos', 'credits.json')
if os.path.exists(cf): c = json.load(open(cf)); open(P('credits.txt'), 'w').write('\n'.join(f'- {c[p]}' for p in dict.fromkeys(used) if p in c) + '\n- Sound effects: Impact Sounds by Kenney (kenney.nl), CC0\n')
print(f'done {out} ({total / FPS:.1f}s, {"540x960 draft" if a.draft else "1080x1920"}, 30 fps)\nlook at {sh}/sheet.jpg and {sh}/cuts.jpg')
