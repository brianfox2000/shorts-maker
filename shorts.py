#!/usr/bin/env python3
"""Shorts Maker: turn raw phone clips into one captioned vertical video.

  python3 shorts.py check                         is everything installed?
  python3 shorts.py transcribe A.MOV B.MOV        read your takes, pick the best
  python3 shorts.py stitch A.MOV B.MOV -o all.mp4 join clips, trim the dead air
  python3 shorts.py render all.mp4 -o short.mp4   add captions, fix the volume

Needs ffmpeg, Node.js, and a free Groq API key (see README.md).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 30
WIDTH, HEIGHT = 1080, 1920
MODEL = "whisper-large-v3-turbo"
API = "https://api.groq.com/openai/v1/audio/transcriptions"

HEAD_PAD = 0.12      # seconds kept before the first word of a clip
TAIL_PAD = 0.28      # seconds kept after the last word of a clip
END_PAD = 0.7        # seconds kept after the last word of the whole video
WORDS_PER_LINE = 4
PAUSE = 0.45         # a pause this long starts a new caption
LUFS, PEAK, RANGE = -14.0, -1.5, 11.0   # loudness most video apps expect

FILLERS = {"um", "uh", "like", "kinda", "basically", "literally", "honestly"}
DEFAULTS = {"highlight": [], "corrections": {}, "highlightColor": "#fbbf24"}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffmpeg(*args):
    run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *args])


# ---------- settings and key ----------

def load_settings():
    path = os.path.join(HERE, "settings.json")
    settings = dict(DEFAULTS)
    if os.path.exists(path):
        with open(path) as f:
            settings.update(json.load(f))
    return settings


def find_key():
    if os.environ.get("GROQ_API_KEY"):
        return os.environ["GROQ_API_KEY"].strip()
    path = os.path.join(HERE, ".env")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                name, _, value = line.partition("=")
                if name.strip() == "GROQ_API_KEY":
                    return value.strip().strip("'\"") or None
    return None


def need_key():
    key = find_key()
    if not key:
        sys.exit("No Groq key found. Copy .env.example to .env and paste your key in it.")
    return key


# ---------- reading clips ----------

def probe(path):
    """Width and height as you see them, plus length in seconds.

    iPhones save an upright video sideways with a "rotate me" note attached,
    so width and height are swapped when that note says a quarter turn.
    """
    if not os.path.exists(path):
        sys.exit(f"Can't find this file: {path}")
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height:stream_side_data=rotation:format=duration",
        "-of", "json", path])
    info = json.loads(out)
    if not info.get("streams"):
        sys.exit(f"No video found in: {path}")
    stream = info["streams"][0]
    w, h = stream["width"], stream["height"]
    turn = next((int(s["rotation"]) for s in stream.get("side_data_list", [])
                 if "rotation" in s), 0)
    if abs(turn) % 180 == 90:
        w, h = h, w
    return w, h, float(info["format"]["duration"])


def fit_filter(w, h):
    """Fill a 9:16 frame, trimming whatever sticks out."""
    if w > h:
        print("  note: this clip is sideways, so the left and right get cropped")
    return (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},setsar=1")


def transcribe(path, key):
    """Every word with its start and end time. Sends the AUDIO ONLY to Groq."""
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = os.path.join(tmp, "audio.mp3")
        ffmpeg("-i", path, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", mp3)
        for _ in range(4):
            # The key goes in through stdin so it never shows in the process list.
            reply = run(["curl", "-sS", "-K", "-", API,
                         "-F", f"file=@{mp3}",
                         "--form-string", f"model={MODEL}",
                         "--form-string", "response_format=verbose_json",
                         "--form-string", "timestamp_granularities[]=word"],
                        input=f'header = "Authorization: Bearer {key}"\n',
                        capture_output=True, text=True).stdout
            try:
                data = json.loads(reply)
            except ValueError:
                sys.exit(f"Groq sent back something unexpected: {reply[:200]}")
            error = data.get("error")
            if not error:
                return data.get("words") or []
            if error.get("code") != "rate_limit_exceeded":
                sys.exit(f"Groq said no: {error.get('message', error)}")
            print("  Groq's free limit reached, waiting 20 seconds...")
            time.sleep(20)
    sys.exit("Still over Groq's free limit. Try again in a few minutes.")


# ---------- captions ----------

def bare(word):
    return re.sub(r"[^a-z0-9']", "", word.lower())


def correct(word, corrections):
    """Swap a word Whisper gets wrong, keeping its punctuation."""
    lead, core, trail = re.match(r"^(\W*)(.*?)(\W*)$", word, re.S).groups()
    return lead + corrections.get(core.lower(), core) + trail


def build_captions(words, end, settings):
    """Group words into short lines that break at pauses and sentence ends."""
    fixes = {"i": "I", "i'm": "I'm", "i've": "I've", "i'll": "I'll", "i'd": "I'd"}
    fixes.update({k.lower(): v for k, v in settings["corrections"].items()})
    highlight = {bare(w) for w in settings["highlight"]}

    lines, current = [], []
    for i, w in enumerate(words):
        current.append(w)
        last = i + 1 == len(words)
        pause = 0 if last else words[i + 1]["start"] - w["end"]
        if (last or len(current) >= WORDS_PER_LINE or pause > PAUSE
                or w["word"].strip().endswith((".", "!", "?"))):
            lines.append(current)
            current = []

    captions = []
    for i, line in enumerate(lines):
        start = round(line[0]["start"] * FPS)
        stop = round((lines[i + 1][0]["start"] if i + 1 < len(lines) else end) * FPS)
        text = [correct(w["word"].strip(), fixes) for w in line]
        captions.append({
            "from": start,
            "durationInFrames": max(stop - start, 6),
            "words": [{"text": t, "highlight": bare(t) in highlight} for t in text],
        })
    return captions


# ---------- sound ----------

def fix_volume(src, dst):
    """Phone clips are quiet. Measure the loudness, then raise it to match other videos."""
    target = f"loudnorm=I={LUFS}:TP={PEAK}:LRA={RANGE}"
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", src, "-af",
                          target + ":print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found = re.search(r"\{[^{}]*\"input_i\".*?\}", log, re.S)
    if not found or "inf" in json.loads(found.group(0))["input_i"]:
        print("  warning: couldn't measure the sound, so the volume was left alone")
        shutil.copy(src, dst)
        return
    m = json.loads(found.group(0))
    ffmpeg("-i", src, "-af",
           f"{target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
           f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
           f":offset={m['target_offset']}:linear=true",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", dst)
    print(f"  volume: {float(m['input_i']):.0f} -> {LUFS:.0f} LUFS")


# ---------- commands ----------

def cmd_check(_):
    ok = True
    for tool, why in (("ffmpeg", "cuts video"), ("ffprobe", "comes with ffmpeg"),
                      ("curl", "talks to Groq"), ("npx", "comes with Node.js")):
        found = shutil.which(tool)
        ok &= bool(found)
        print(f"{'ok     ' if found else 'MISSING'}  {tool} ({why})")
    installed = os.path.isdir(os.path.join(HERE, "node_modules", "remotion"))
    print(f"{'ok     ' if installed else 'MISSING'}  caption engine (run: npm install)")
    print(f"{'ok     ' if find_key() else 'MISSING'}  Groq key (goes in the .env file)")
    if not (ok and installed and find_key()):
        sys.exit("\nFix the MISSING lines above, then run this again.")
    print("\nYou're ready.")


def cmd_transcribe(a):
    key, results = need_key(), []
    for path in a.files:
        _, _, length = probe(path)
        words = [w["word"].strip() for w in transcribe(path, key)]
        fillers = sum(bare(w) in FILLERS for w in words)
        results.append((fillers, path))
        print(f"\n== {os.path.basename(path)}  ({length:.0f}s, {fillers} filler words)")
        print(" ".join(words) or "(no speech heard)")
    if len(results) > 1:
        print(f"\nFewest filler words: {os.path.basename(min(results)[1])}"
              "\nWatch it before you decide. The best take isn't always the cleanest.")


def cmd_stitch(a):
    key = need_key()
    fade = a.fade
    if not 0 <= fade <= TAIL_PAD:
        sys.exit(f"--fade must be between 0 and {TAIL_PAD}")
    with tempfile.TemporaryDirectory() as tmp:
        parts, lengths = [], []
        for i, path in enumerate(a.files):
            w, h, length = probe(path)
            words = transcribe(path, key)
            if not words:
                sys.exit(f"No speech heard in {path}. Leave it out and try again.")
            start = max(0.0, words[0]["start"] - HEAD_PAD)
            stop = min(length, words[-1]["end"] + TAIL_PAD)
            part = os.path.join(tmp, f"{i}.mp4")
            ffmpeg("-ss", f"{start:.3f}", "-i", path, "-t", f"{stop - start:.3f}",
                   "-vf", fit_filter(w, h) + f",fps={FPS}", "-c:v", "libx264",
                   "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac",
                   "-ar", "48000", "-ac", "2", "-b:a", "192k", part)
            parts.append(part)
            lengths.append(probe(part)[2])
            print(f"{os.path.basename(path)}: kept {start:.1f}s to {stop:.1f}s")
        if len(parts) == 1:
            shutil.copy(parts[0], a.output)
        else:
            join(parts, lengths, fade, a.output)
    print(f"\nDone: {a.output}\nNext: python3 shorts.py render {a.output} -o short.mp4")


def join(parts, lengths, fade, output):
    """Put clips end to end. The picture dissolves; the sound joins in the silence."""
    chain, n = [], len(parts)
    for i, length in enumerate(lengths):
        stop = length - (fade if i < n - 1 else 0)
        chain.append(f"[{i}:v]settb=1/{FPS},setpts=PTS-STARTPTS[p{i}]")
        chain.append(f"[{i}:a]apad,atrim=0:{stop:.4f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.015,afade=t=out:st={stop - 0.015:.4f}:d=0.015[a{i}]")
    chain.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[sound]")
    if fade:
        previous, at = "p0", lengths[0]
        for i in range(1, n):
            chain.append(f"[{previous}][p{i}]xfade=duration={fade}:offset={at - fade:.4f}[v{i}]")
            previous, at = f"v{i}", at + lengths[i] - fade
    else:
        previous = "v"
        chain.append("".join(f"[p{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]")
    inputs = [x for p in parts for x in ("-i", p)]
    ffmpeg(*inputs, "-filter_complex", ";".join(chain), "-map", f"[{previous}]",
           "-map", "[sound]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", output)


def cmd_render(a):
    if os.path.abspath(a.file) == os.path.abspath(a.output):
        sys.exit("Pick a different name for -o, so your original clip stays safe.")
    settings = load_settings()
    w, h, length = probe(a.file)
    end, captions = length, []
    if not a.no_captions:
        words = transcribe(a.file, need_key())
        if not words:
            sys.exit("No speech heard. Use --no-captions if that's on purpose.")
        end = min(length, words[-1]["end"] + END_PAD)
        captions = build_captions(words, end, settings)
        print(f"{len(words)} words, {len(captions)} captions")
    public = os.path.join(HERE, "public")
    os.makedirs(public, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, \
            tempfile.NamedTemporaryFile(suffix=".mp4", dir=public) as staged:
        ffmpeg("-i", a.file, "-t", f"{end:.3f}", "-vf", fit_filter(w, h) + f",fps={FPS}",
               "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", staged.name)
        props = os.path.join(tmp, "props.json")
        with open(props, "w") as f:
            json.dump({"video": os.path.basename(staged.name), "captions": captions,
                       "highlightColor": settings["highlightColor"],
                       "durationInFrames": round(end * FPS)}, f)
        print("Drawing the captions. This is the slow part...")
        raw = os.path.join(tmp, "raw.mp4")
        run(["npx", "remotion", "render", "src/index.tsx", "Short", raw,
             f"--props={props}", "--log=error"], cwd=HERE)
        fix_volume(raw, a.output)
    print(f"\nDone: {a.output}\nWatch it once with the sound on before you post. "
          "Captions can mishear names.")


def main():
    p = argparse.ArgumentParser(description="Turn raw phone clips into a captioned Short.")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="see what's installed and what's missing")
    c.set_defaults(go=cmd_check)
    c = sub.add_parser("transcribe", help="read your takes so you can pick one")
    c.add_argument("files", nargs="+")
    c.set_defaults(go=cmd_transcribe)
    c = sub.add_parser("stitch", help="join clips in order and trim the dead air")
    c.add_argument("files", nargs="+")
    c.add_argument("-o", "--output", default="stitched.mp4")
    c.add_argument("--fade", type=float, default=0.2,
                   help="seconds of soft dissolve between clips (0 = hard cut)")
    c.set_defaults(go=cmd_stitch)
    c = sub.add_parser("render", help="add captions and fix the volume")
    c.add_argument("file")
    c.add_argument("-o", "--output", default="short.mp4")
    c.add_argument("--no-captions", action="store_true")
    c.set_defaults(go=cmd_render)
    a = p.parse_args()
    try:
        a.go(a)
    except FileNotFoundError as e:
        sys.exit(f"Missing: {e.filename}. Run: python3 shorts.py check")
    except subprocess.CalledProcessError as e:
        sys.exit(f"{e.cmd[0]} stopped with an error. The message above says why.")


if __name__ == "__main__":
    main()
