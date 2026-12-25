"""Video Editor v2 — voice + effects. Hits land on the big words, whooshes on the cuts, all measured against the voice so
words stay clear. Hits: Kenney Impact Sounds (CC0); whooshes and booms are generated here."""
import os, re, subprocess
import numpy as np
SR = 48000; SFX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sfx')
FX = -8  # dB on every effect; lower = quieter
db = lambda x: 10 ** (x / 20)
rms = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9) if len(x) else -90.

def load(*args):
    b = subprocess.run(['ffmpeg', '-v', 'error', *args, '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True, check=True).stdout
    return np.frombuffer(b, 'f4').astype(float)

def whoosh(d, peak, f0, f1, seed=7):
    n = int(d * SR); t = np.arange(n) / n; x = np.random.default_rng(seed).standard_normal(n); env = np.where(t < peak, (t / peak) ** 2.2, ((1 - t) / (1 - peak)) ** 1.6)
    k = 1 - np.exp(-2 * np.pi * (f0 + (f1 - f0) * env) / SR); y = np.zeros(n); l = h = 0.
    for i in range(n): l += k[i] * (x[i] - l); h += k[i] * .25 * (l - h); y[i] = l - h
    y *= env; return y / np.abs(y).max()

def boom(d=.5):
    t = np.arange(int(d * SR)) / SR; return np.sin(2 * np.pi * np.cumsum(46 + 70 * np.exp(-t * 22)) / SR) * np.exp(-t * 7)

def mix(video, start, dur, voice_end, build, out):
    N = int(dur * SR); v = load('-ss', f'{start:.4f}', '-t', f'{voice_end:.4f}', '-i', video, '-vn')[:N]
    f = int(.02 * SR); v[:f] *= np.linspace(0, 1, f); f *= 2; v[-f:] *= np.linspace(1, 0, f); v = np.pad(v, (0, N - len(v)))
    # even out the talk: quiet stretches come up to 4 dB, never down
    talk = rms(v[np.abs(v) > db(-45)]); hop = int(.4 * SR); pts = np.arange(0, N, hop)
    gain = [np.clip(talk - 2 - rms(v[max(0, p - hop):p + hop]), 0, 4) if rms(v[max(0, p - hop):p + hop]) > talk - 14 else 0 for p in pts]
    v *= db(np.interp(np.arange(N), pts, gain)); v *= db(-16 - talk)
    fx = np.zeros((N, 2))
    def put(x, t, below, pan=0.):
        """place x so its first 0.25 s sits `below` dB under the voice playing at that moment (or the average, in a pause)"""
        i = int(max(0, t) * SR); x = x[:max(0, N - i)]
        if not len(x): return
        w = int(.25 * SR); here = rms(v[i:i + w]); ref = here if here > -30 else -19; x = x * db(ref - below - rms(x[:w]))
        fx[i:i + len(x), 0] += x * (1 - max(0, pan)); fx[i:i + len(x), 1] += x * (1 + min(0, pan))
    ws = whoosh(.42, .6, 300, 2600); hits = [load('-i', os.path.join(SFX, f)) for f in ('impactPunch_heavy_000.ogg', 'impactWood_heavy_000.ogg', 'impactPunch_heavy_001.ogg')]; k = 0
    for s in build['scenes']:
        t0 = s['from'] / 30
        if not s['first']: put(ws, t0 - .25, 13, (-.2, .2)[k % 2])
        b = s.get('big')
        if b and b['action'] != 'plain':
            t = t0 + b['at'] / 30 + .02; put(hits[k % 3], t, 13); put(boom(), t, 10); k += 1
            if b['action'] == 'strike': e = t0 + b['end'] / 30; put(whoosh(.2, .7, 800, 6000), e, 12)
    if dur - voice_end > .25: put(load('-i', os.path.join(SFX, 'impactPlate_heavy_000.ogg')), voice_end + .04, 3); put(boom(.36), voice_end + .04, 1)
    fx *= db(FX); m = v[:, None] + fx; f = int(.06 * SR); m[-f:] *= np.linspace(1, 0, f)[:, None]
    raw = m.astype('f4').tobytes(); inp = ['-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-']
    r = subprocess.run(['ffmpeg', '-hide_banner', *inp, '-af', 'ebur128=framelog=quiet', '-f', 'null', '-'], input=raw, capture_output=True).stderr.decode()
    m *= db(-14 - float(re.findall(r'I:\s+(-?[\d.]+) LUFS', r)[-1])); c = .72; q = np.abs(m); m = np.where(q > c, np.sign(m) * (c + (.88 - c) * np.tanh((q - c) / (.88 - c))), m)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inp, '-c:a', 'pcm_s16le', out], input=m.astype('f4').tobytes(), check=True)
