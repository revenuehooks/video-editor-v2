#!/usr/bin/env python3
"""Video Editor v2 — trim a prepped job: drop a false start, cut a stumble, end on the last word.

usage: .venv/bin/python scripts/trim.py <job> [--start S] [--end E] [--cut A-B ...]
run from the engine folder. All times are seconds on the ORIGINAL prep timeline (transcript.orig.txt / words.orig.json).

Each run takes the FULL list of trims and rebuilds from the original, so to change one trim, rerun with all of them.
- First run keeps prep's output once as cut.orig.mp4 / words.orig.json / transcript.orig.txt (never overwritten).
- Video and audio are re-cut from cut.orig.mp4 (one re-encode, HDR tags kept), cut points snapped to whole frames.
- words.json is moved onto the new timeline. Trim BEFORE writing plan.json (its `range` is in cut seconds).
- Every join, the head and the tail are transcribed again: compare what the speech model hears with the words listed for it.
  Word edges are approximate: if a join swallows or leaves half a word, move that cut by a frame or
  two (a dip in loudness is the safest place) and rerun; fix words.json if a leftover word is listed but not heard.
"""
import argparse, json, os, shutil, subprocess, sys
import speech

ap = argparse.ArgumentParser()
ap.add_argument('job'); ap.add_argument('--start', type=float, default=0.0); ap.add_argument('--end', type=float, default=None)
ap.add_argument('--cut', action='append', default=[], help='A-B, seconds on the original timeline')
ap.add_argument('--locale', default='en_US'); ap.add_argument('--whisper', metavar='MODEL', help='check with this faster-whisper model instead (must already be on disk)')
a = ap.parse_args()
FPS = 30  # the edit's time grid; the picture runs at K times that (60 fps sources)
J = os.path.join('public', 'jobs', a.job)
P = lambda n: os.path.join(J, n)

# 1. originals, kept once
for cur, orig in (('cut.mp4', 'cut.orig.mp4'), ('words.json', 'words.orig.json'), ('transcript.txt', 'transcript.orig.txt')):
    if not os.path.exists(P(orig)):
        if not os.path.exists(P(cur)): sys.exit(f'missing {P(cur)}')
        shutil.copy2(P(cur), P(orig)); print(f'kept original {orig}')
src = P('cut.orig.mp4')
total = round(float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src]).decode()) * FPS)
K = round(eval(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate', '-of', 'csv=p=0', src]).decode().strip().strip(',')) / FPS)

# 2. keep segments in frames
fr = lambda t: max(0, min(total, round(t * FPS)))
cuts = sorted((fr(float(x.split('-')[0])), fr(float(x.split('-')[1]))) for x in a.cut)
keep, t = [], fr(a.start)
endf = fr(a.end) if a.end is not None else total
for c0, c1 in cuts:
    if c0 > t: keep.append((t, min(c0, endf)))
    t = max(t, c1)
if t < endf: keep.append((t, endf))
keep = [(f0, f1) for f0, f1 in keep if f1 > f0]
new_total = sum(f1 - f0 for f0, f1 in keep)

def to_new(t, keep):
    """original seconds -> new seconds; a time inside a removed range snaps to the next kept moment"""
    acc = 0
    for f0, f1 in keep:
        if t * FPS < f0: return acc / FPS
        if t * FPS < f1: return (acc + t * FPS - f0) / FPS
        acc += f1 - f0
    return acc / FPS

# 3. re-cut from the original
tags = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=color_space,color_transfer,color_primaries,color_range', '-of', 'json', src])
tags = json.loads(tags)['streams'][0]
sel = '+'.join(f'between(n,{f0 * K},{f1 * K - 1})' for f0, f1 in keep)
fc = ''
for k, (f0, f1) in enumerate(keep):
    d = (f1 - f0) / FPS
    fc += f'[0:a]atrim={f0 / FPS:.6f}:{f1 / FPS:.6f},asetpts=PTS-STARTPTS,afade=t=in:d=0.008,afade=t=out:st={max(0, d - 0.012):.4f}:d=0.012[a{k}];'
fc += ''.join(f'[a{k}]' for k in range(len(keep))) + f'concat=n={len(keep)}:v=0:a=1,asplit[aa][aw]'
color = []
for opt, key in (('-colorspace', 'color_space'), ('-color_trc', 'color_transfer'), ('-color_primaries', 'color_primaries'), ('-color_range', 'color_range')):
    if tags.get(key) and tags[key] != 'unknown': color += [opt, tags[key]]
# audio first (under a second), so the joins can be listened to while the video is still encoding
aud, wav, tmp = P('cut.trim.m4a'), P('check.wav'), P('cut.trim.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-filter_complex', fc, '-map', '[aa]', '-c:a', 'aac', '-b:a', '192k', aud, '-map', '[aw]', '-ac', '1', '-ar', '16000', wav], check=True)
venc = subprocess.Popen(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-hwaccel', 'videotoolbox', '-i', src, '-i', aud, '-filter_complex', f"[0:v]select='{sel}',setpts=N/{FPS * K}/TB[v]", '-map', '[v]', '-map', '1:a',
                         '-c:v', 'h264_videotoolbox', '-q:v', '80', '-g', '15', '-pix_fmt', 'yuv420p', *color, '-c:a', 'copy', '-movflags', '+faststart', tmp])

# 4. words and plan onto the new timeline
ow = json.load(open(P('words.orig.json')))
words = []
for x in ow:
    m = (x['s'] + x['e']) / 2
    if not any(f0 <= m * FPS < f1 for f0, f1 in keep): continue
    s, e = to_new(x['s'], keep), to_new(x['e'], keep)
    words.append({**x, 's': round(s, 3), 'e': round(max(e, s + 0.04), 3)})
json.dump(words, open(P('words.json'), 'w'))
lines, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) >= 14 or w is words[-1]: lines.append(f"[{cur[0]['s']:.2f}-{cur[-1]['e']:.2f}] " + ' '.join(x['w'] for x in cur)); cur = []
open(P('transcript.txt'), 'w').write('\n'.join(lines) + '\n')
print(f'{total / FPS:.2f}s -> {new_total / FPS:.2f}s, {len(keep)} segments, {len(words)} words')

# 5. listen again at every join, the head and the tail
joins, acc = [], 0
for f0, f1 in keep[:-1]: acc += f1 - f0; joins.append(acc / FPS)
checks = [('head', 0, min(3.5, new_total / FPS))] + [(f'join {j:.2f}s', max(0, j - 2.5), min(new_total / FPS, j + 2.5)) for j in joins] + [('tail', max(0, new_total / FPS - 3.5), new_total / FPS)]
for (name, t0, t1), got in zip(checks, speech.transcribe(wav, [(t0, t1) for _, t0, t1 in checks], a.locale, a.whisper)):
    heard = ' '.join(x['w'] for x in got)
    listed = ' '.join(w['w'] for w in words if t0 <= (w['s'] + w['e']) / 2 < t1)
    print(f'{name:>13} heard : {heard}\n{"":>13} listed: {listed}')
os.remove(wav)
if venc.wait(): sys.exit('video re-cut failed: cut.mp4 is unchanged but words.json is already trimmed; rerun the same command')
os.replace(tmp, P('cut.mp4')); os.remove(aud)
