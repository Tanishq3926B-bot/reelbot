"""Reelbot v2: stronger hook, on-screen hook text, fast cuts, looping ending, US audience.
Gemini (script) + edge-tts (voice) + Pixabay (footage) + FFmpeg (edit)."""
import os, json, re, time, random, asyncio, subprocess, pathlib, requests
import edge_tts

TEST = os.getenv("OFFLINE_TEST") == "1"          # offline self-test, no internet services
NICHE = os.getenv("NICHE") or "mind-blowing science and human body facts"
VOICE = os.getenv("VOICE", "en-US-AndrewNeural")  # other US options: en-US-ChristopherNeural, en-US-AvaNeural
RATE = os.getenv("RATE", "+8%")                   # a slightly faster voice keeps people watching
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MODELS = [MODEL, "gemini-3.1-flash-lite", "gemini-3.8-flash"]   # backups if Google is busy
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "")
BAD_TAGS = ("green screen", "greenscreen", "chroma", "alpha channel")
W, H = 1080, 1920

OUT = pathlib.Path("output"); OUT.mkdir(exist_ok=True)
TMP = pathlib.Path("tmp"); TMP.mkdir(exist_ok=True)
HIST = pathlib.Path("history.json")


def run(cmd):
    subprocess.run(cmd, check=True)


# ------------------------------------------------------------------ script
def gemini_json(prompt):
    r = None
    for model in MODELS:
        for attempt in range(3):
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": GEMINI_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json"}},
                timeout=90)
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(15 * (attempt + 1))
                continue
            break
        if r.ok:
            break
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip())


CANNED = {
    "title": "Your stomach acid can melt metal",
    "hook_text": "YOUR STOMACH CAN MELT METAL",
    "narration": ("Your stomach acid can dissolve metal. It is strong enough to eat through a razor blade. "
                  "So why doesn't it eat you? Every few days, your stomach lining rebuilds itself completely. "
                  "That thin layer is the only thing standing between you and your own acid. "
                  "Which is why your stomach acid can dissolve metal."),
    "description": "Your stomach is a chemistry lab. Would you trust yours with a razor blade?",
    "hashtags": ["facts", "science", "shorts", "body", "usa"],
    "keywords": ["acid", "stomach", "metal", "laboratory", "microscope", "cells", "doctor", "water", "science"],
}


def get_script():
    if TEST:
        return CANNED
    history = json.loads(HIST.read_text()) if HIST.exists() else []
    prompt = f"""You write viral YouTube Shorts scripts for a US audience (American English; miles, Fahrenheit and dollars; US pop-culture references welcome).
Niche: {NICHE}
Goal: make as many viewers as possible NOT swipe away in the first 3 seconds, and watch to the end.
Write ONE script that takes 20-28 seconds to speak (60-75 words in total, never fewer than 60).

HOOK RULES (most important):
- The very first sentence is the hook: 6-12 words, starting with the single most shocking fact or a direct question. No greetings, no "Did you know", no "Today we", no "Hey guys".
- Use one proven pattern: a surprising claim, a specific number, a "you have been doing X wrong" callout, or a curiosity gap that is only answered near the end.
- The second sentence adds an even stronger detail. Never give background before the payoff starts.
- Short punchy sentences (max 12 words each), present tense, speak directly to "you".
- Keep one answer back until near the end (an open loop). Facts must be true and checkable. No medical advice, no made-up claims.
- The LAST sentence must flow naturally back into the first sentence, so the video loops smoothly when it replays.
  Do NOT say subscribe, follow, like, or thanks for watching.
Do NOT repeat these earlier topics: {history[-60:]}

Return ONLY JSON with these keys:
"title": curiosity title, max 60 characters, no hashtags, it must say the same thing as the hook and match what the video really shows (no exaggerated comparisons the script does not support)
"hook_text": the hook as 3-7 words of on-screen text, ALL CAPS, max 38 characters
"narration": the full spoken script, starting with the hook sentence
"description": one intriguing line, then a question viewers can answer in the comments
"hashtags": 5 strings without # (mix broad ones like facts and shorts with topic ones)
"keywords": 9 English stock-footage search terms (1-3 words each), one for each part of the script in order. Each term must be a CONCRETE, filmable thing that matches what is being said at that moment (for example "human eye close up", "brain scan", "city traffic"), never an abstract idea. Prefer real-world footage such as people, nature, space, laboratories and cities; avoid pets, cartoons and 3D characters. The FIRST term must match the hook sentence and have movement"""
    data = gemini_json(prompt)
    history.append(data["title"])
    HIST.write_text(json.dumps(history, indent=1))
    return data


# ------------------------------------------------------------------ audio
def duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(p)]).strip())


async def make_voice(text):
    raw = TMP / ("voice_raw.wav" if TEST else "voice_raw.mp3")
    words = []
    if TEST:
        run(["espeak-ng", "-v", "en-us", "-s", "165", "-w", str(raw), text])
        toks = text.split()
        total, chars, t = duration(raw), sum(len(w) for w in toks), 0.0
        for w in toks:
            d = total * len(w) / chars
            words.append((w, t, t + d)); t += d
    else:
        comm = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
        with open(raw, "wb") as f:
            async for ch in comm.stream():
                if ch["type"] == "audio":
                    f.write(ch["data"])
                elif ch["type"] == "WordBoundary":
                    s = ch["offset"] / 1e7
                    words.append((ch["text"], s, s + ch["duration"] / 1e7))
    # cut the silence at the start so the first word plays in the very first frame
    s0 = max(0.0, words[0][1] - 0.04)
    voice = TMP / "voice.m4a"
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{s0:.3f}", "-i", str(raw), "-c:a", "aac", "-b:a", "160k", str(voice)])
    words = [(w, a - s0, b - s0) for w, a, b in words]
    return voice, words


def ass_t(t):
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def make_captions(words, hook_text, total, per=3):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,86,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,7,2,2,60,60,560,1
Style: Hook,DejaVu Sans,98,&H0000E6FF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,9,3,8,60,60,260,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = [f"Dialogue: 1,{ass_t(0)},{ass_t(min(2.8, total - 0.2))},Hook,,0,0,0,,{{\\fad(0,250)}}{hook_text.replace('{', '').replace('}', '')}"]
    chunks = [words[i:i + per] for i in range(0, len(words), per)]
    for i, ch in enumerate(chunks):
        start = 0.0 if i == 0 else ch[0][1]
        end = chunks[i + 1][0][1] if i + 1 < len(chunks) else ch[-1][2] + 0.3
        txt = " ".join(w[0] for w in ch).upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{ass_t(start)},{ass_t(end)},Default,,0,0,0,,{txt}")
    (TMP / "captions.ass").write_text(head + "\n".join(lines), encoding="utf-8")


# ------------------------------------------------------------------ footage
def fetch_clip(keyword, idx, used):
    if TEST:
        path = TMP / f"raw{idx}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
             f"testsrc2=size=1080x1920:rate=30,hue=h={idx * 40}", "-t", "6", "-pix_fmt", "yuv420p", str(path)])
        return path
    r = requests.get("https://pixabay.com/api/videos/",
                     params={"key": PIXABAY_KEY, "q": keyword[:100], "per_page": 20, "safesearch": "true"}, timeout=60)
    r.raise_for_status()
    hits = r.json().get("hits", [])
    hits = [h for h in hits if h["id"] not in used
            and not any(w in h.get("tags", "").lower() for w in BAD_TAGS)]
    if not hits:
        return None
    pick = random.choice(hits[:8])
    used.add(pick["id"])
    v = pick["videos"]
    url = next((v[s]["url"] for s in ("large", "medium", "small") if v.get(s, {}).get("url")), None)
    if not url:
        return None
    path = TMP / f"raw{idx}.mp4"
    with requests.get(url, stream=True, timeout=180) as resp:
        resp.raise_for_status()
        with open(path, "wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
    return path


# ------------------------------------------------------------------ main
def main():
    data = get_script()
    print("Topic:", data["title"], "| Hook:", data["narration"].split(".")[0])
        voices = [VOICE, VOICE, VOICE, "en-US-ChristopherNeural", "en-US-AvaNeural"]
    for attempt, name in enumerate(voices):
        globals()["VOICE"] = name
        try:
            voice, words = asyncio.run(make_voice(data["narration"]))
            break
        except Exception as e:
            print(f"Voice try {attempt + 1} failed: {e}")
            if attempt == len(voices) - 1:
                raise
            time.sleep(20 * (attempt + 1))
    dur = duration(voice)
    make_captions(words, data["hook_text"], dur)

    used, clips = set(), []
    for i, kw in enumerate(data["keywords"][:10]):
        p = fetch_clip(kw, i, used)
        if p:
            clips.append(p)
    if not clips:
        clips.append(fetch_clip("nature", 99, used))
    seg = (dur + 0.3) / len(clips)          # many short clips = fast cuts = fewer swipe-aways
    print(f"{len(clips)} clips, {seg:.1f}s each, voice {dur:.1f}s")

    norm = []
    for i, c in enumerate(clips):
        o = TMP / f"seg{i}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(c), "-t", f"{seg:.2f}",
             "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(o)])
        norm.append(o)
    (TMP / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in norm))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(TMP / "list.txt"),
         "-c", "copy", str(TMP / "joined.mp4")])
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "joined.mp4"), "-i", str(voice),
         "-vf", f"ass={TMP / 'captions.ass'}", "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-shortest", str(OUT / "reel.mp4")])

    tags = " ".join("#" + t.replace(" ", "") for t in data["hashtags"])
    meta = {"title": data["title"][:90], "caption": f'{data["description"]}\n\n{tags}', "tags": data["hashtags"]}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print("Done:", round(dur, 1), "seconds")


if __name__ == "__main__":
    main()
