"""Video Editor v2 — speech to text with word times, shared by prep.py and trim.py.

Default engine: macOS 26's own on-device SpeechTranscriber (runs on the Neural Engine; macOS fetches the
language once if it is missing), through
the small speech.swift tool, compiled once into node_modules/.cache. Whisper only runs when a model name is passed,
and only from disk: it never downloads.
"""
import difflib, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, BIN = os.path.join(HERE, 'speech.swift'), os.path.join(HERE, '..', 'node_modules', '.cache', 'video-editor-v2', 'speech')

def transcribe(wav, spans, locale='en_US', whisper=None):
    """-> one list of {w, s, e, p} per (start, end) span, times in seconds on the wav's own timeline"""
    if whisper:
        from faster_whisper import WhisperModel
        try: m = WhisperModel(whisper, device='cpu', compute_type='int8', local_files_only=True)
        except Exception: sys.exit(f'Whisper model {whisper} is not on this Mac (downloading it is the user\'s call: large-v3 is ~3 GB)')
        from faster_whisper.audio import decode_audio
        pcm = decode_audio(wav)
        return [[{'w': x.word.strip(), 's': round(x.start + t0, 3), 'e': round(x.end + t0, 3), 'p': round(x.probability, 2)}
                 for s in m.transcribe(pcm[int(t0 * 16000):int(t1 * 16000)], word_timestamps=True, language=locale[:2])[0] for x in s.words] for t0, t1 in spans]
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        subprocess.run(['swiftc', '-O', '-parse-as-library', SRC, '-o', BIN], check=True)
    r = subprocess.run([BIN, wav, locale, *(f'{t0:.3f}-{t1:.3f}' for t0, t1 in spans)], stdout=subprocess.PIPE)
    if r.returncode: sys.exit('speech recognition failed (see above)')
    return json.loads(r.stdout)

norm = lambda s: re.sub(r"[^\w']", '', s.lower())

def differences(full, close):
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [norm(x['w']) for x in full], [norm(x['w']) for x in close], autojunk=False).get_opcodes():
        if op == 'equal': continue
        say = lambda ws, i, j: ' '.join(x['w'] for x in ws[max(0, i - 2):j + 2])
        at = full[min(i1, len(full) - 1)]['s'] if full else 0
        out.append(f'  {at:6.2f}s  "{say(full, i1, i2)}"  vs  "{say(close, j1, j2)}"')
    return out
