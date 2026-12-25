---
name: video-editor-v2
description: Edit a talking-head video into a Wes Anderson style picture reel - the speaker is cut out in warm natural colour, every idea gets its own full-screen pastel set with a real photo or object (tin robot, flamingo, chess king), big Futura words land exactly when they are spoken, fast push-through cuts and sound hits. Use when the user says "video editor v2", "Wes Anderson style", "photo scenes", "picture reel", or wants a colourful storytelling edit where words turn into pictures.
---

# Video Editor v2

One plan file per video says what is on screen; one command does the rest (timing, cutouts, layout, sound, checks).

All commands run from the `engine/` folder next to this file, usually `cd ~/.claude/skills/video-editor-v2/engine`. Everything for a video lives in `public/jobs/<job>/`.
Output is 1080×1920 at 30 fps.

### First time only
Needs an Apple silicon Mac on macOS 26 or newer. If `engine/node_modules` or `engine/.venv` is missing, set it up. Tell the user first: it downloads a few hundred MB, and takes about 1.2 GB once installed.
1. `sw_vers -productVersion` must say 26 or newer. If not, stop and say so: the speech recognition needs it.
2. `swiftc --version`. If missing, `xcode-select --install`, and wait for the user to finish that window.
3. `ffmpeg -version` (7.1 or newer), `node --version` (20 or newer), `python3 --version` (3.11 or newer). If any is missing or older, `brew install ffmpeg node python`; without `brew`, ask the user to install it from <https://brew.sh>.
4. In `engine/`: `npm ci`, then `python3 -m venv .venv && .venv/bin/python -m pip install -r ../requirements.txt`.

The first video is slower: two small Swift tools are compiled, the renderer fetches its own browser, and macOS may download its speech model for the language.

## Workflow

### 1. Prep
`.venv/bin/python scripts/prep.py "<video>" <job>` cuts the silences, makes the working copy and prints the transcript. Look at `frame.jpg`. Read any WARN / NOTE / CHECK BY EAR lines.

### 2. Clean the talk (before planning)
- Drop greetings, false starts and repeated takes: `.venv/bin/python scripts/trim.py <job> --start S --end E --cut A-B …` (times on the original prep timeline, full list every run). Compare its `heard` and `listed` lines.
- Fix mishearings in `words.json` (change `w`, keep the times). If you cannot tell what was said ("accelerate" or "escalate"?), ask; do not guess.
- For a long clip, suggest the strongest 15–30 s. `range` in the plan picks a part without cutting anything.

### 3. Plan the scenes
Write `public/jobs/<job>/plan.json`:
```json
{
  "range": [14.75, 29.47],
  "scenes": [
    {"say": "(and) what I am (basically) doing here", "kind": "speaker", "set": "pink"},
    {"say": "is building an *agent*", "kind": "photo", "photo": "robot", "set": "mustard"},
    {"say": "or the *commander* | in my business", "kind": "photo", "photo": "chess", "set": "teal"},
    {"say": "any *repetitive work*", "kind": "speaker", "set": "pink", "action": "strike"}
  ]
}
```
`say` holds **every spoken word, in order**; that is how scenes find their time. The tool stops if a word is missing or changed.

| In `say` | Meaning |
|---|---|
| `*word*` | the one big word or short phrase of the scene |
| `(word)` | spoken but not shown (fillers) |
| `\|` | words after it go on a cream label low on the screen |

| Field | Values |
|---|---|
| `kind` | `speaker` (cutout), `photo`, `card` (words only; use rarely) |
| `set` | `pink teal mustard coral rose mint wine`; change it every scene |
| `action` | `slam` (default), `strike` (crossed out: for what the speaker rejects), `plain` |
| `framing` | speaker: `medium` (on a disc) or `close`; picked for you |
| `photo` | the name given to photo.py |
| `x`, `zoom` | photo: which part sits in the middle (0–1, default .5) and size multiplier |
| `table` | `false` removes the table under a standing object |
| `from` | force a scene to start at this second (only if a cut feels early or late) |
| `backdrop` | `arches`, `disc`, `plain` |

Top level, optional: `range`, `hold` (seconds after the last word, default .4), `locale`.

**What makes it good**
- Ask "what would I *see* when they say this word?", never "which graphic fits?". "Guardrails" is a traffic cone, "edge cases" a red emergency phone, "out of the ordinary" a flamingo.
- One idea per scene, about 1–3 s. Give the big word to the noun or verb that carries the idea. Not every scene needs one.
- The speaker is on screen at least a quarter of the time. Open on them; close on them in the first scene's colour so it loops.
- Pictures must be true to what is said. Never invent numbers, logos or claims.

`.venv/bin/python scripts/render.py <job> --check` prints the scene table and problems in a second.

### 4. Find the pictures
Prefer **single objects with a clear outline, in colour, vintage or toy-like, uncropped**, at least 1500 px. Avoid recognisable people, logos and anything cut off at the top of the photo. Take only pictures with a free licence, never plain Google results. The user's own photos are best of all.

- **Unsplash** (first choice), in the browser: open `https://unsplash.com/s/photos/<query>?license=free`, wait 2–3 s, and run
  `[...document.querySelectorAll('a[href*="/photos/"] img[src*="images.unsplash.com/photo-"]')].slice(0,7).map(i=>i.closest('a').pathname.slice(-11)+' '+i.src.split('?')[0].split('/').pop()).join('\n')`
  Do all queries in one browser batch, then `.venv/bin/python scripts/find_photos.py <scratch>/ph --unsplash "PAGEID photo-ID" …`
- **Wikimedia Commons** (historic): `.venv/bin/python scripts/find_photos.py <scratch>/ph "query" …`. Its search is often busy; do not hammer it.
- Read `sheet.jpg`, choose, then `--get N …` downloads them and prints the credit.
- Make each layer: `.venv/bin/python scripts/photo.py <job> <file> --name robot --credit "…"`. Black-and-white photos need `--tint sepia|olive|khaki|rose|peach|teal|mustard`. `--crop` isolates one subject, `--whole` shows the picture in a frame. **Look at every `.preview.jpg`**: ragged edge, missing part or cut-off top → use another picture.

### 5. One approval, then build
Show the user together: the transcript fixes, the scene table (words → picture → colour) and the chosen pictures. Get a yes, or changes, before building. If it is their first video in this style, offer to build the first 5 s only (`range`).

`.venv/bin/python scripts/render.py <job> --out "<folder of the source>/<name>_v2.mp4"`

About 45 s for 6 s of video, 2–2.5 min for 15 s, up to 5 min for 26 s. Cutouts are kept, so a change to words, colours or pictures redoes in well under a minute per 15 s. Run it in the background for longer videos. `--draft` renders half size.

### 6. Check before handing over
Read `sheet.jpg` (each scene with all its words) and `cuts.jpg` (8 frames in a row over each cut). Then fix `plan.json` and rerun:
- a big word that cannot be read behind its picture → smaller `zoom`, other `x`, or a shorter word
- holes in hands or a rim of wall on the cutout; a face covered by a label
- two similar pictures or colours in a row
- every `WARN` line; `CHECK the effects cover` must be empty

`CHECK said unclearly` lists words that are muddy in the recording itself: confirm them with the user, because they are printed on screen.
You cannot hear the mix. Say so, and ask the user to judge it on their phone.
Hand over the video plus `credits.txt`. Offer to change pictures, colours or single words: those are quick.

## Good defaults
- **Quiet effects.** They sit well under the voice. "Quieter" / "louder" means changing `FX` in `scripts/sound.py` by 3 and rerunning.
- Build a story from the talk's best lines: join them with `trim.py` (hook first), rather than using one stretch as it is.
- Speed: search all pictures in one browser batch. While the cutouts render, check the picture scenes with a `--draft` of a copy of the job whose speaker scenes are `card`; delete the copy afterwards. Do not run more than two renders at once on a Mac with 8 GB of memory.

## Tips to give the user for the next recording
Script things people can picture. Speak the key words clearly. Vertical 9:16, head and shoulders with room on both sides, hands inside the frame, a plain wall, no headphones.

## If something breaks
- Fix the engine, not one video: positions come from the face box and the masks (`scripts/render.py` part 5), so a hand-tuned number for one clip will be wrong for the next.
- Scenes enter at 86% size. Anything cut off at a photo's or the footage's edge must reach past the screen (`EDGE_*` in render.py, mirrored by `IN_ZOOM` in `src/Edit.tsx`).
- Colours live in `src/sets.json` (`wall`, `arches` far → near, `ink` and `shade` for words, `strike`, `ring`, `disc`). Font: Futura, built into macOS, measured in render.py so words always fit.
- Delete `public/jobs/<job>/speaker/` to redo the cutouts. One job is about 40 MB per 15 s; remove old jobs when the user agrees.
- Sounds: `sfx/` is Kenney's Impact Sounds (CC0). Never use sounds taken from Instagram, CapCut or other apps.

`examples/bakery.plan.json` is a small made-up plan that shows every kind of scene.
