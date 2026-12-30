# Shorts Maker

Turn raw phone clips into one captioned vertical video, ready for YouTube Shorts, Reels or TikTok.

I drive a forklift at a warehouse, and I'm not a trained programmer. I built this with Claude so I could make videos for my channel, Forklift to Freedom, without paying for another editing app. This is a small, cleaned-up version of the setup I use for my own Shorts.

**What it does**

- Writes out what you said in each take, so you can pick the best one
- Joins your clips and trims the dead air at the start and end of each
- Adds captions that pop up as you talk
- Raises the volume, because phone clips are usually too quiet

**What it doesn't do:** pick your best take for you, add music, or post anything. It never changes your original clips.

## Before you start

It's been tested on a Mac. You'll need to be okay with typing a few commands. You can copy and paste all of them.

1. **Open the Terminal app.** Press Command + Space, type `Terminal`, press Return.
2. **Install Homebrew** (it installs other tools for you) from [brew.sh](https://brew.sh), if you don't have it.
3. **Install the two tools this needs:**
   ```bash
   brew install ffmpeg node
   ```
4. **Get this project.** Click the green **Code** button on this page, then **Download ZIP**. Double-click the ZIP to open it.
5. **Go to the folder.** Type `cd ` (with a space after it), drag the folder into the Terminal window, press Return.
6. **Install the caption engine:**
   ```bash
   npm install
   ```
7. **Get a free Groq key.** Groq turns your speech into text. Sign up at [console.groq.com](https://console.groq.com), create an API key, then run this and paste your key after the `=`:
   ```bash
   cp .env.example .env && open -e .env
   ```
   The key is like a password. Don't share it or put it in a video.
8. **Check that it all worked:**
   ```bash
   python3 shorts.py check
   ```

## Make a Short

Film a few takes holding your phone upright, then get them onto your computer.

**1. Read your takes**
```bash
python3 shorts.py transcribe take1.MOV take2.MOV
```

**2. Join the good ones, in order**
```bash
python3 shorts.py stitch hook.MOV story.MOV ending.MOV -o stitched.mp4
```

**3. Add captions and fix the sound**
```bash
python3 shorts.py render stitched.mp4 -o short.mp4
```

Tip: instead of typing a file name, drag the clip into the Terminal window.

Only have one take? Skip straight to step 3. **Watch the whole thing before you post it.** The captions can mishear names.

## Make it yours

Open `settings.json`:

- `highlight`: words that show up in color
- `corrections`: words it keeps getting wrong, and what they should be
- `highlightColor`: the color, as a hex code

## Where your video goes

The video stays on your computer. The **sound** from your clips is sent to Groq to be turned into text, so don't use it on anything private.

## For developers

```bash
npm test            # caption tests, no key or internet needed
npm run typecheck
```

`shorts.py` does the cutting, text and sound. `src/Short.tsx` draws the captions with Remotion.

## License

The code here is MIT, so use it however you like. It relies on [Remotion](https://www.remotion.dev/docs/license), which has its own license: free for individuals and small companies, paid for larger ones.
