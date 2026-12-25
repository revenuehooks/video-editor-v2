#!/usr/bin/env python3
"""Video Editor v2 — step 1: cut silences, make the 1080x1920 30 fps working copy, transcribe.

usage: .venv/bin/python scripts/prep.py <input video> <job-name> [--threshold-db N] [--min-silence 0.20] [--pad 0.06] [--model large-v3]
run from the engine folder. Writes public/jobs/<job>/:
  cut.mp4        working copy, silences removed, 1080x1920 at 30 fps
  words.json     word timings on the CUT timeline (transcribed from the cut audio, so they are exact)
  transcript.txt sentence lines with [start-end] seconds, for planning beats
  frame.jpg      a frame from the middle, to check where the face sits

Speed: cut points are snapped to the 30 fps frame grid, so the cut audio can be made (in ~1 s) straight from the
source and transcribed WHILE the video is cut. Speech runs on macOS's own on-device model (scripts/speech.py), and the
video stays on the Mac's media engine from decode to encode, in two halves at once (it has room for two, not three).
"""
import argparse, json, os, subprocess, sys, time, wave
import numpy as np
import speech

ap = argparse.ArgumentParser()
ap.add_argument('src'); ap.add_argument('job')
ap.add_argument('--threshold-db', type=float, default=None, help='silence threshold; default = noise floor (10th percentile) + 10 dB')
ap.add_argument('--min-silence', type=float, default=0.20)
ap.add_argument('--pad', type=float, default=0.06, help='seconds of air kept on each side of a cut')
ap.add_argument('--locale', default='en_US', help='spoken language, e.g. en_IN, es_ES (Apple engine)')
ap.add_argument('--whisper', metavar='MODEL', help='transcribe with this faster-whisper model instead (must already be on disk)')
a = ap.parse_args()

T0 = time.time()
log = lambda m: print(f'[{time.time() - T0:5.1f}s] {m}', flush=True)
job = os.path.join('public', 'jobs', a.job)
os.makedirs(job, exist_ok=True)
run = lambda *c: subprocess.run(c, check=True)
FPS = 30  # the edit's time grid (cuts, words, beats); the picture itself runs at RATE

# 0. shape and speed of the source decide the output: its short side (1080 -> 1x, 2160 -> 2x) and 60 fps if it has it
v = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,avg_frame_rate:stream_side_data=rotation', '-of', 'json', a.src]))['streams'][0]
rot = next((int(x['rotation']) for x in v.get('side_data_list', []) if 'rotation' in x), 0)
W, H = (v['height'], v['width']) if rot % 180 else (v['width'], v['height'])
num, den = map(int, v['avg_frame_rate'].split('/'))  # phones record at a variable rate: r_frame_rate can be nonsense
RATE = 30  # the edit is 30 fps: a 60 fps source is sampled down here so lips stay on the grid
K = RATE // FPS
CW, CH = 1080, 1920

# 1. loudness per 10 ms on the first audio track
wav = os.path.join(job, 'src16.wav')
run('ffmpeg', '-v', 'error', '-y', '-i', a.src, '-map', '0:a:0', '-ac', '1', '-ar', '16000', wav)
w = wave.open(wav); hop = 160
d = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float); d = d[:(len(d) - 1) // hop * hop].reshape(-1, hop)
db = (20 * np.log10((np.sqrt((d ** 2).mean(1)) + 1e-9) / 32768)).tolist()
floor = sorted(db)[len(db) // 10]
th = a.threshold_db if a.threshold_db is not None else floor + 10
N = len(db); T = N * 0.01

# 2. silent runs -> keep segments
sil = []; i = 0
while i < N:
    if db[i] <= th:
        j = i
        while j < N and db[j] <= th: j += 1
        if (j - i) * 0.01 >= a.min_silence or i == 0 or j == N: sil.append((i * 0.01, j * 0.01))
        i = j
    else: i += 1
keep = []; t = 0.0
for s0, s1 in sil:
    a0 = s0 + a.pad if s0 > 0 else 0; b0 = s1 - a.pad if s1 < T else s1
    if a0 > t: keep.append([t, a0])
    t = max(t, b0)
if t < T: keep.append([t, T])
keep = [k for k in keep if k[1] - k[0] > 0.10]
# snap to whole frames: every segment then has the same length in video and audio, so nothing drifts
keep = [(round(s0 * FPS), round(s1 * FPS)) for s0, s1 in keep]
# the sound can outlast the picture: stop at the last video frame
vd = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', a.src]).decode().strip().strip(',')
last = int(float(vd) * FPS) if vd not in ('', 'N/A') else 10 ** 9
keep = [(f0, min(f1, last)) for f0, f1 in keep if min(f1, last) > f0]
frames = sum(f1 - f0 for f0, f1 in keep)
log(f'noise floor {floor:.1f} dB, threshold {th:.1f} dB -> {len(keep)} segments, {T:.1f}s -> {frames / FPS:.2f}s')

# both streams are cut on the same timeline: video by frame index from its first frame, audio offset by any start gap
def st(sel):
    v = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', sel, '-show_entries', 'stream=start_time', '-of', 'csv=p=0', a.src]).decode().split()
    try: return float(v[0])
    except (IndexError, ValueError): return 0.0
sv, sa = st('v:0'), st('a:0'); aoff = sv - min(sv, sa)  # ffmpeg starts the earliest stream at 0

# 3a. cut audio: AAC for the working copy + 16 kHz mono for whisper (~1 s, straight from the source)
fca = ''.join(f'[0:a:0]atrim={f0 / FPS + aoff:.6f}:{f1 / FPS + aoff:.6f},asetpts=PTS-STARTPTS,'
              f'afade=t=in:d=0.008,afade=t=out:st={max(0, (f1 - f0) / FPS - 0.01):.4f}:d=0.01[a{k}];'
              for k, (f0, f1) in enumerate(keep))
fca += ''.join(f'[a{k}]' for k in range(len(keep))) + f'concat=n={len(keep)}:v=0:a=1,asplit[aa][aw];[aw]aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono[w]'
fcap = os.path.join(job, 'afilter.txt'); open(fcap, 'w').write(fca)
caud = os.path.join(job, 'cut_audio.m4a'); cw = os.path.join(job, 'cut16.wav')
run('ffmpeg', '-v', 'error', '-y', '-i', a.src, '-/filter_complex', fcap,
    '-map', '[aa]', '-c:a', 'aac', '-b:a', '192k', caud, '-map', '[w]', cw)
log('cut audio')

# 3b. cut video in the background, two halves at once. Upright 9:16 footage never leaves the GPU; anything else (other
#     shapes need a crop) is scaled on the CPU.
TURN = {0: '', -90: 'transpose_vt=clock,', 90: 'transpose_vt=cclock,'}
gpu = rot in TURN and W * 16 == H * 9
half, acc, halves = frames // 2, 0, ([], [])
for f0, f1 in keep:
    m = min(f1, max(f0, f0 + half - acc)); acc += f1 - f0
    if m > f0: halves[0].append((f0, m))
    if f1 > m: halves[1].append((m, f1))

def cut_half(k, gpu):
    ks = halves[k]; base = ks[0][0]
    sel = '+'.join(f'between(n,{(f0 - base) * K},{(f1 - base) * K - 1})' for f0, f1 in ks)
    fit = f'{TURN[rot]}scale_vt=w={CW}:h={CH}' if gpu else f'scale={CW}:{CH}:force_original_aspect_ratio=increase:flags=bicubic,crop={CW}:{CH},format=yuv420p'
    fp = os.path.join(job, f'vfilter{k}.txt'); open(fp, 'w').write(f"[0:v]fps={RATE}{':start_time=0:round=down' if base else ''},select='{sel}',setpts=N/{RATE}/TB,{fit}[v]")
    # phone clocks drift against the grid: start half a frame early and round down, which is the same as rounding to the nearest
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-hwaccel', 'videotoolbox', *(['-hwaccel_output_format', 'videotoolbox_vld', '-display_rotation', '0'] if gpu else []),
                             '-ss', f'{base / FPS + aoff - (0.5 / RATE if base else 0):.6f}', '-t', f'{(ks[-1][1] - base) / FPS + 0.1:.6f}', '-i', a.src, '-/filter_complex', fp,
                             '-map', '[v]', '-an', '-c:v', 'h264_videotoolbox', '-q:v', '75', '-g', '15', os.path.join(job, f'cut_video{k}.mp4')])  # q75 >= x264 crf 18
venc = [cut_half(k, gpu) for k in range(2) if halves[k]]

# 4. transcribe the cut audio (runs while the video is being cut), then again in short windows: a full pass smooths over
#    stumbles ("so so I" -> "So I"), a short one hears them. Where the two differ, print both.
spans, t0 = [], 0
acc = 0
for f0, f1 in keep:
    acc += f1 - f0
    if acc - t0 >= 5 * FPS or acc == frames: spans.append((t0 / FPS, acc / FPS)); t0 = acc
words, *close = speech.transcribe(cw, [(0, frames / FPS)] + ([] if a.whisper else spans), a.locale, a.whisper)
lines, cur = [], []
for x in words:
    cur.append(x)
    if x is words[-1] or (len(cur) >= 5 and x['w'][-1] in '.?!') or len(cur) >= 18:
        lines.append(f"[{cur[0]['s']:.2f}-{cur[-1]['e']:.2f}] " + ' '.join(y['w'] for y in cur)); cur = []
doubts = speech.differences(words, [x for c in close for x in c])
json.dump(words, open(os.path.join(job, 'words.json'), 'w'))
open(os.path.join(job, 'transcript.txt'), 'w').write('\n'.join(lines) + '\n')
log('transcribed')

for k, p in enumerate(venc):
    if p.wait():
        if not gpu: sys.exit('video cut failed')
        log('GPU cut failed, redoing this half on the CPU')
        if cut_half(k, False).wait(): sys.exit('video cut failed')
cutv = [os.path.join(job, f'cut_video{k}.mp4') for k in range(len(venc))]
lst = os.path.join(job, 'halves.txt'); open(lst, 'w').write(''.join(f"file 'cut_video{k}.mp4'\n" for k in range(len(venc))))
cut = os.path.join(job, 'cut.mp4')
run('ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-i', lst, '-i', caud, '-map', '0:v', '-map', '1:a', '-c', 'copy', '-movflags', '+faststart', cut + '.tmp.mp4')
os.replace(cut + '.tmp.mp4', cut)
got = int(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', cut]).decode().strip().strip(','))
if abs(got - frames * K) > 2: sys.exit(f'video has {got} frames, expected {frames * K}')
log('video cut')
run('ffmpeg', '-v', 'error', '-y', '-ss', f'{frames / FPS / 2:.2f}', '-i', cut, '-frames:v', '1', '-vf', 'scale=540:960', os.path.join(job, 'frame.jpg'))
for f in (wav, cw, fcap, lst, caud, *cutv, *(os.path.join(job, f'vfilter{k}.txt') for k in range(len(venc)))): os.remove(f)

log(f'cut {frames / FPS:.2f}s, {len(words)} words -> {job}/words.json')
print(f'source {W}x{H} at {num / max(1, den):.2f} fps -> 1080x1920 at 30 fps')
if W * 16 != H * 9: print('NOTE not a 9:16 source: the middle was cropped out. Look at frame.jpg; if the speaker is off-centre, crop the source around them first.')
print('\n'.join(lines))
shaky = sum(x['p'] < 0.5 for x in words) / max(1, len(words))
if shaky > 0.06: print(f'\nWARN the speech model was unsure of {shaky:.0%} of the words (clear English: ~3%): probably mixed or another language. Ask the user to correct the lines; do not guess.')
if doubts: print('\nCHECK BY EAR (full pass vs close-up; captions use the full pass):\n' + '\n'.join(doubts))
