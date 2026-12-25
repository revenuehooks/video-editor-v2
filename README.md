# Video Editor V2

Turns a video of you talking into a colourful picture reel, 1080 × 1920, ready to post. You talk, and each idea gets its own pastel set: you're cut out of your room, a real photo or object appears for the thing you just said, and the big word lands as you say it. Silences are cut, and quiet sound effects are added.

<a href="examples/demo.mp4"><img src="examples/demo.gif" width="270" alt="A reel made with this skill. A person talks on bright pastel sets, and a camera, a gift, balloons, a treasure chest and a watering can appear as they are mentioned."></a>

[Watch it with sound](examples/demo.mp4) (15 seconds).

It's a skill for [Claude Code](https://claude.com/claude-code). Claude plans the scenes, finds the pictures and shows you both. It builds the video once you say yes.

## What you need

- A Mac with an M-series chip, on **macOS 26 or newer**. It uses the Mac's own speech recognition and cut-out tools, so it can't run on Windows, Linux or an older Mac.
- Claude Code, with your own Claude plan. The skill itself is free, and nothing else needs an account or a key.
- About 1.5 GB of free space, plus about 40 MB for every 15 seconds of video.

The cutting, the cut-outs and the sound are all done on your Mac. Claude reads the words you say, and looks at still pictures from the video to check its work.

## Set it up

Open Claude Code and paste this:

```
Install the skill from https://github.com/revenuehooks/video-editor-v2 into ~/.claude/skills/video-editor-v2, then follow "First time only" in its SKILL.md. Explain each step in plain words.
```

Then start a new Claude Code session, so it finds the skill.

To do it by hand instead, install [Homebrew](https://brew.sh), then run these one at a time in Terminal:

```
xcode-select --install
brew install ffmpeg node python
git clone https://github.com/revenuehooks/video-editor-v2 ~/.claude/skills/video-editor-v2
cd ~/.claude/skills/video-editor-v2/engine
npm ci
python3 -m venv .venv
.venv/bin/python -m pip install -r ../requirements.txt
```

If the first line says the tools are already installed, carry on.

## Use it

In Claude Code, say something like:

```
Use video editor v2 on ~/Downloads/my-video.MOV
```

Claude shows you the words, the scenes and the pictures before it builds anything. A 15-second video then takes a few minutes. Changing a word, a colour or a picture afterwards is quicker.

## For a good result

- Film upright (9:16), head and shoulders, with a plain wall behind you and your hands in the picture.
- Talk about things people can picture, and say the key words clearly.
- 15 to 30 seconds works best.

## Good to know

- You can't hear a mistake in a still picture, and neither can Claude. Listen to the video before you post it.
- Pictures come from [Unsplash](https://unsplash.com/license) and Wikimedia Commons, or are your own. Each video comes with a `credits.txt`. Some Commons pictures must be credited when you post.
- It has been used in English. The Mac can also hear Spanish, French, German, Italian, Portuguese, Japanese, Korean and Chinese, but those are untested. The Futura font may not have every letter.

## Licence

[MIT](LICENSE) for this skill. Free to use, change and share, with no warranty.

It draws the video with [Remotion](https://www.remotion.dev), which has [its own licence](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md): free for individuals, non-profits and companies of up to 3 people. Bigger companies need to buy one. The sound effects are [Kenney's Impact Sounds](https://kenney.nl/assets/impact-sounds) (CC0).

Made by [Revenue Hooks](https://revenuehooks.com).
