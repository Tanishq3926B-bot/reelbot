"""Zero-budget reel generator: Gemini (script) + edge-tts (voice) + Pexels (footage) + FFmpeg (edit)."""
import os, json, re, random, asyncio, subprocess, pathlib, requests
import edge_tts

NICHE = os.getenv("NICHE", "mind-blowing science facts")
VOICE = os.getenv("VOICE", "en-US-AndrewNeural")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PEXELS_KEY = os.environ["PEXELS_API_KEY"]

OUT = pathlib.Path("output"); OUT.mkdir(exist_ok=True)
TMP = pathlib.Path("tmp"); TMP.mkdir(exist_ok=True)
HIST = pathlib.Path("history.json")


def run(cmd):
    subprocess.run(cmd, check=True)


def get_script():
    history = json.loads(HIST.read_text()) if HIST.exists() else []
    prompt = f"""You write viral short-form vertical video scripts.
Niche: {NICHE}
Write ONE script for a 30-40 second video (about 85-100 words of narration).
Rules: first sentence is a strong hook, plain spoken English, no emojis, no stage directions,
end with a short call to follow. Do NOT repeat these earlier topics: {history[-50:]}
Return ONLY JSON with keys:
"title" (max 80 chars), "description" (1-2 sentences), "hashtags" (list of 5 strings without #),
"narration" (the spoken text), "keywords" (list of 6 short English stock-footage search terms, in story order)."""
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        headers={"x-goog-api-key": GEMINI_KEY},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}},
        timeout=90,
    )
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    data = json.loads(text)
    history.append(data["title"])
    HIST.write_text(json.dumps(history, indent=1))
    return data


async def make_voice(text):
    comm = edge_tts.Communicate(text, VOICE, boundary="WordBoundary")
    words = []
    with open(TMP / "voice.mp3", "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append((ch["text"], s, s + ch["duration"] / 1e7))
    return words


def ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def make_captions(words, per=3):
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,86,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,7,2,2,60,60,520,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = []
    chunks = [words[i:i + per] for i in range(0, len(words), per)]
    for i, ch in enumerate(chunks):
        start = ch[0][1]
        end = chunks[i + 1][0][1] if i + 1 < len(chunks) else ch[-1][2] + 0.3
        txt = " ".join(w[0] for w in ch).upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{txt}")
    (TMP / "captions.ass").write_text(head + "\n".join(lines), encoding="utf-8")


def audio_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", str(path)])
    return float(out.strip())


def fetch_clip(keyword, idx):
    r = requests.get("https://api.pexels.com/videos/search",
                     headers={"Authorization": PEXELS_KEY},
                     params={"query": keyword, "orientation": "portrait", "per_page": 6}, timeout=60)
    r.raise_for_status()
    vids = r.json().get("videos", [])
    if not vids:
        return None
    v = random.choice(vids[:5])
    files = sorted(v["video_files"], key=lambda x: x.get("height") or 0)
    good = [f for f in files if (f.get("height") or 0) >= 1280]
    f = good[0] if good else files[-1]
    path = TMP / f"raw{idx}.mp4"
    with requests.get(f["link"], stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(path, "wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
    return path


def main():
    data = get_script()
    print("Topic:", data["title"])
    words = asyncio.run(make_voice(data["narration"]))
    make_captions(words)
    dur = audio_duration(TMP / "voice.mp3")

    clips = []
    for i, kw in enumerate(data["keywords"]):
        p = fetch_clip(kw, i) or None
        if p:
            clips.append(p)
    if not clips:
        clips.append(fetch_clip("nature", 99))
    seg = (dur + 0.4) / len(clips)

    norm = []
    for i, c in enumerate(clips):
        o = TMP / f"seg{i}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(c), "-t", f"{seg:.2f}",
             "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(o)])
        norm.append(o)
    (TMP / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in norm))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(TMP / "list.txt"),
         "-c", "copy", str(TMP / "joined.mp4")])

    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "joined.mp4"), "-i", str(TMP / "voice.mp3"),
         "-vf", f"ass={TMP / 'captions.ass'}", "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-shortest", str(OUT / "reel.mp4")])

    tags = " ".join("#" + t.replace(" ", "") for t in data["hashtags"])
    meta = {"title": data["title"][:95],
            "caption": f'{data["description"]}\n\n{tags}',
            "tags": data["hashtags"]}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print("Done:", OUT / "reel.mp4")


if __name__ == "__main__":
    main()
