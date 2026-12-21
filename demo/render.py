"""SmartPay demo — render + composite. Slides -> webm (ffmpeg), narration -> mp3 (edge-tts),
mux video track (all slides concatenated with exact measured durations) + audio track (all mp3s
concatenated by ffmpeg concat demuxer, copied to AAC in the final mp4 pass). Loop strategy:
  1. Render each slide to png (Pillow)
  2. Generate each narration to mp3 (edge-tts) and measure duration (mutagen)
  3. Loop each png for (mp3_length + margin) seconds at 30fps -> per-slide webm (no audio)
  4. Concat all webm (yuv420p, 30fps) -> video_1080p.webm (seamless)
  5. Concat all mp3 (with the same per-clip margin) -> audio_full.mp3
  6. Mux with ffmpeg -shortest -> H.264 + AAC out.mp4 (faststart)
"""
import asyncio, os, shutil, subprocess, sys
from pathlib import Path

import edge_tts
from mutagen.mp3 import MP3
from PIL import Image, ImageDraw, ImageFont

from content import SLIDES

W, H, FPS = 1920, 1080, 30
PAD = 96
ROOT = Path(__file__).resolve().parent
TMP = ROOT / "build_tmp"
OUT = ROOT / "smartpay_demo.mp4"
VOICE = os.environ.get("DEMO_VOICE", "en-US-BrianNeural")
MARGIN = 0.45

COL = {"ink": (233,238,246), "muted": (150,163,184), "accent": (122,162,255),
       "good": (56,189,120), "bad": (242,105,105)}
MUT = (150,163,184); BG = (11,16,24); PANEL=(20,28,41); LINE=(46,58,78)
FONT = "/System/Library/Fonts/Helvetica.ttc"
FONTB = "/System/Library/Fonts/Helvetica.ttc"

def F(size, bold=False):
    return ImageFont.truetype(FONT if not bold else FONTB, size, index=1 if bold else 0)

def wrap(d, text, f, maxw):
    words = text.split(); out=[]; cur=""
    for w in words:
        t=(cur+" "+w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur=t
        else:
            out.append(cur); cur=w
    if cur: out.append(cur)
    return out or [""]

def run(cmd):
    print("  > " + " ".join(cmd) + (" …" if len(cmd) > 8 else ""), flush=True)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-3000:])
        sys.exit(f"failed ({cmd[0]}): rc={r.returncode}")
    return r

def has(n): return shutil.which(n) is not None

def slide_png(s, path: Path):
    img = Image.new("RGB", (W,H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0,0,W,118], fill=PANEL)
    d.text((PAD,40), s["kicker"], fill=(210,220,240), font=F(30,True), anchor="lm")
    d.line([(PAD,118),(W-PAD,118)], fill=LINE, width=2)
    ty = 150
    d.text((PAD,ty), s["title"], fill=(255,255,255), font=F(72,True))
    ty += 84
    sf = F(30)
    for ln in wrap(d, s["subtitle"], sf, W-2*PAD)[:2]:
        d.text((PAD,ty), ln, fill=MUT, font=sf); ty += 38
    ty += 18
    val_x = PAD + 530; val_max = W - val_x - PAD
    rows = s["rows"]
    y = ty
    gap = min(70, max(18, ((H - y - 140)) // max(len(rows),1)))
    vf = F(31); lf = F(31,True)
    for label, value, color, *sub in rows:
        d.text((PAD, y+2), label, fill=MUT, font=lf)
        vlines = wrap(d, value, vf, val_max)
        for i, vn in enumerate(vlines[:2]):
            d.text((val_x, y + i*40), vn, fill=COL[color], font=vf)
        if sub and sub[0]:
            sfont = F(22)
            for i, sn in enumerate(wrap(d, sub[0], sfont, val_max)[:1]):
                d.text((val_x, y + len(vlines)*40 + 4), sn, fill=MUT, font=sfont)
        y += max(gap, len(vlines)*40 + 24)
    d.line([(PAD, H-96),(W-PAD, H-96)], fill=LINE, width=2)
    d.text((PAD, H-70), s["footer"], fill=(120,132,150), font=F(26))
    d.text((W-PAD, H-70), "SMARTPAY · STELLAR · TESTNET", fill=(90,100,118), font=F(22), anchor="rm")
    img.save(path, "PNG")

async def tts(metas):
    for m in metas:
        await edge_tts.Communicate(m["narration"], VOICE, rate="+6%").save(
            str(TMP / f"{m['key']}.mp3"))

def mp3_dur(p): return MP3(str(p)).info.length

def build():
    if not has("ffmpeg"):
        sys.exit("ffmpeg not on PATH — `brew install ffmpeg` first")
    TMP.mkdir(parents=True, exist_ok=True)
    metas = [dict(key=s["key"], png=str(TMP/f"{s['key']}.png"), narration=s["narration"]) for s in SLIDES]
    for m in metas:
        slide_png([s for s in SLIDES if s["key"]==m["key"]][0], Path(m["png"]))
    asyncio.run(tts(metas))
    for m in metas:
        m["dur"] = mp3_dur(TMP/f"{m['key']}.mp3") + MARGIN
        print(f"  {m['key']}: {m['dur']:.2f}s")
    for m in metas:
        webm = TMP/f"{m['key']}.webm"
        run(["ffmpeg","-y","-framerate",str(FPS),"-loop","1","-t",f"{m['dur']:.3f}",
             "-i",m["png"],"-vf","scale=1920:1080:flags=bicubic,format=yuv420p",
             "-preset","veryfast","-crf","22","-an",str(webm)])
        m["webm"] = str(webm)
    vlist = TMP/"v.txt"; alist = TMP/"a.txt"
    vlist.write_text("\n".join(f"file '{m['webm']}'" for m in metas))
    alist.write_text("\n".join(f"file '{TMP / (m['key'] + '.mp3')}'" for m in metas))
    audio = TMP/"audio.mp3"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(alist),"-c","copy",str(audio)])
    vid = TMP/"vid.webm"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(vlist),
         "-c:v","libx264","-preset","veryfast","-crf","22",str(vid)])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg","-y","-i",str(vid),"-i",str(TMP/"audio.mp3"),
         "-c:v","copy","-c:a","aac","-b:a","192k","-shortest",
         "-movflags","+faststart",str(OUT)])
    print(f"\nDone -> {OUT}")

if __name__ == "__main__":
    build()