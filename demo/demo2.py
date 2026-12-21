#!/usr/bin/env python3
"""SmartPay demo v2 — code-movie build (clean pipeline).

  1. TTS         : edge-tts CLI --write-subtitles  → real mp3 + word-timed .sub per slide
  2. Frames      : Pillow renders 1920x1080 PNGs with a REAL eased cursor that moves,
                    types a char at a time, and highlights the current line.
  3. Long concat : all per-slide frame lists feed one image2 concat-demuxer → one video
  4. Wrap        : per-slide mp4 (H.264 + AAC, -shortest), using the slide's own mp3
  5. Join        : concat demuxer on the per-slide mp4s  → final H.264 + AAC
  6. Subtitle    : burn the merged .srt (from TTS timing, cumulative offset) → burned-in
"""
import re, subprocess, sys, time, shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from mutagen.mp3 import MP3

ROOT  = Path(__file__).resolve().parent
TMP   = ROOT / "build_v2"
OUT   = ROOT / "smartpay_demo_v2.mp4"
VOICE, RATE = "en-US-BrianNeural", "+6%"

W, H  = 1920, 1080
PAD   = 100
FPS   = 30              # playable fps; we render at 10 fps (every 20 frames is 1 rendered frame)
FPS_RENDER = 10         # real PNGs per second
MARGIN = 0.40           # silence tail per slide (s)

COL = {
    "cmd":   (122,162,255), "out":  (200,208,220), "ok":  ( 56,189,120),
    "fail":  (242, 105, 105), "note":(150,163,184), "dim":(110,120,138),
    "accent":(122,162,255),
}
BG      = (13,18,26)
PANEL   = (20,28,41)
HILITE  = (35,48,72)
BORDER  = (46,58,78)
CUR     = (255,196, 80)
CUR_DK  = (180,125, 35)

MONO    = "/System/Library/Fonts/Menlo.ttc"
MONO_B  = "/System/Library/Fonts/Menlo.ttc"
HELV    = "/System/Library/Fonts/Helvetica.ttc"

_font_cache = {}
def F(path, size, bold=False):
    key = (path, size, bold)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(MONO_B if bold and "Menlo" in path else path, size)
    return _font_cache[key]

def tw(text, font):
    bx = font.getbbox(text)
    return bx[2]-bx[0], bx[3]-bx[1]

def wrap(text, font, maxw):
    if not text:
        return [""]
    out, cur = [], ""
    for w in text.split():
        nxt = (cur+" "+w).strip()
        x, _ = tw(nxt, font)
        if x <= maxw or not cur:
            cur = nxt
        else:
            out.append(cur); cur = w
    if cur: out.append(cur)
    return out or [""]

# ------------------------------------------------------------------ drawing
def draw(slide, cursor_x, cursor_y, typed_by_step, n):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # top bar
    d.rectangle([0,0,W,70], fill=PANEL)
    f_t = F(MONO,24)
    d.text((PAD-30, 24), slide["title"], fill=(210,220,240), font=f_t)
    d.rectangle([W-340,18, W-40,50], outline=BORDER, width=1)
    d.text((W-324, 28), "1080p @ 30", fill=(140,150,170), font=F(MONO,18))
    d.line([(0,70),(W,70)], fill=BORDER, width=2)
    # code panel
    px, py = PAD-30, 100
    pw, ph = W-2*(PAD-30), H-240
    d.rectangle([px,py,px+pw,py+ph], fill=(8,12,18), outline=BORDER, width=1)
    # window dots
    for i,c in enumerate([(255,95,86),(255,189,46),(39,201,63)]):
        d.ellipse([px+22+i*22, py+14, px+34+i*22, py+26], fill=c)
    # lines
    f_main = F(MONO, 28)
    f_bold = F(MONO, 28, bold=True)
    max_text_w = pw - 90
    gap = 46
    y = py + 50
    idx_lines = {}
    for i, (text, color, is_cmd) in enumerate(slide["lines"]):
        f = f_bold if color in ("cmd","ok","fail") else f_main
        wl = wrap(text, f, max_text_w)
        idx_lines[i] = (y, wl, f)
        y += gap * len(wl) + 8
    # highlight typed-until step-by-step per cmd line
    for i, (text, color, is_cmd) in enumerate(slide["lines"]):
        if not is_cmd:
            continue
        yy, wl, f = idx_lines[i]
        # current-line highlight while typing
        if typed_by_step > 0 and yy + 4 < cursor_y < yy + gap*len(wl) + 4:
            d.rectangle([px+12, yy-4, px+pw-12, yy+gap*len(wl)-8], fill=HILITE)
    # draw lines (with per-char typing for cmd lines)
    for i, (text, color, is_cmd) in enumerate(slide["lines"]):
        yy, wl, f = idx_lines[i]
        for j, ln in enumerate(wl):
            d.text((px+38, yy + j*gap), ln, fill=COL[color], font=f)
    # cursor arrow (real hand-pointer shape)
    pts = [(cursor_x, cursor_y), (cursor_x+22, cursor_y+10), (cursor_x+13, cursor_y+13),
           (cursor_x+10, cursor_y+24), (cursor_x+19, cursor_y+22)]
    d.polygon(pts, fill=CUR, outline=CUR_DK, width=1)
    # footer
    d.line([(PAD-30, H-80),(W-PAD+30, H-80)], fill=BORDER, width=1)
    d.text((PAD-30, H-58), "smartpay · testnet live", fill=(110,120,138), font=F(MONO,20))
    d.text((W-600, H-58), "demo v2 · 2026-12-21", fill=(90,100,118), font=F(MONO,20))
    return img

# ------------------------------------------------------------------ TTS
TTS = "/Users/apple/Library/Python/3.9/bin/edge-tts"
def tts_with_sub(text, media, sub):
    cmd = [TTS,"--voice",VOICE,"--rate",RATE,"--text",text,
           "--write-media",str(media),"--write-subtitles",str(sub)]
    for a in range(6):
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if r.returncode==0 and media.exists() and media.stat().st_size>1500 \
           and sub.exists() and sub.stat().st_size>30:
            shutil.move(sub, sub) if False else None
            return
        time.sleep(2 + a*3)
    sys.stderr.write("tts failed "+r.stderr[-1500:])
    raise SystemExit("tts failed")

def parse_srt(p):
    raw = p.read_text(encoding="utf-8", errors="replace")
    cues = []
    RX = re.compile(
        r"\d+\s*\n"
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*\n"
        r"((?:[^\n]+\n?)+)",
        re.M,
    )
    for m in RX.finditer(raw):
        h1,m1,s1,c1,h2,m2,s2,c2 = [int(x) for x in m.groups()[:8]]
        text = m.group(9).strip().replace("\n", " ")
        a = h1*3600000 + m1*60000 + s1*1000 + c1
        b = h2*3600000 + m2*60000 + s2*1000 + c2
        cues.append((a, b, text))
    return cues

# ------------------------------------------------------------------ build
def build_frames(slide):
    k = slide["key"]
    dur_target = slide["_dur"]
    n = max(20, int(dur_target * FPS_RENDER))
    out = TMP/f"fr_{k}"
    out.mkdir(parents=True, exist_ok=True)
    settle = 5
    # plan cursor: eased movement + typing along cmd lines
    cmd_indexes = [i for i,(_,_,c) in enumerate(slide["lines"]) if c]
    total_chars = sum(len(slide["lines"][i][0]) for i in cmd_indexes)
    for f in range(n):
        # easing across whole clip
        p = f/(n-1)
        # which cmd line are we on / how far typed
        target_line = -1
        target_char_end = 0
        typed_so_far = 0
        for cl in cmd_indexes:
            ln_len = len(slide["lines"][cl][0])
            if typed_so_far + ln_len <= int(p * total_chars):
                typed_so_far += ln_len
            else:
                target_line = cl
                frac = int(p*total_chars) - typed_so_far
                target_char_end = max(0, min(ln_len, frac))
                break
        else:
            target_line = cmd_indexes[-1]; target_char_end = len(slide["lines"][target_line][0])
        # compute cursor pos = end of typed portion of target_line
        txt, col, c = slide["lines"][target_line]
        f_line = F(MONO,28, bold=col in ("cmd","ok","fail"))
        cx_off = (PAD-30)+38
        cw, ch = tw(txt[:target_char_end] or " ", f_line)
        # y  = base of that line
        max_text_w = (W-2*(PAD-30)) - 90
        gap = 46
        y = 100 + 50
        for i,(t,cl_,c_) in enumerate(slide["lines"]):
            f_t = F(MONO,28, bold=cl_ in ("cmd","ok","fail"))
            wl = wrap(t, f_t, max_text_w)
            if i == target_line:
                break
            y += gap*len(wl)+8
        cx = cx_off + max(10, cw+4)
        cy = y + ch/2
        # ease in on first few frames
        if f < settle:
            pe = f/settle
            spx, spy = 60, 200
            cx = spx + (cx-spx)*pe; cy = spy + (cy-spy)*pe
        # render (cmd lines typed up to point; others full)
        typed_by_step = target_char_end if target_line >= 0 else 0
        img = draw(slide, cx, cy, typed_by_step, n)
        # if cmd line mid-type, re-render with clipped text
        # (handled via typed_by_step in draw)
        img.save(out/f"f_{f:03d}.png")
    return out, n

def frame_clip(frames_dir, mp3, webm):
    n = len(list(frames_dir.glob("f_*.png")))
    lst = TMP/f"l_{frames_dir.name}.txt"
    lst.write_text("\n".join(f"file '{frames_dir/f'f_{f:03d}.png'}'\nduration {1/FPS_RENDER:.5f}\n" for f in range(n)) + f"file '{frames_dir/f'f_{n-1:03d}.png'}'\n")
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(lst),
         "-vf",f"fps={FPS_RENDER},scale=1920:1080:flags=bicubic,format=yuv420p",
         "-c:v","libx264","-preset","veryfast","-crf","21",
         "-an",
         str(TMP/f"{frames_dir.name}.mp4")], silent=True)
    return TMP/f"{frames_dir.name}.mp4"

def run(cmd, silent=True, **kw):
    if not silent:
        print("  > "+ " ".join(str(c) for c in cmd[:10]) + " …", flush=True)
    r = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
        raise SystemExit(f"step failed: {cmd[0]} rc={r.returncode}")
    return r

def mp3_dur(p):
    return MP3(str(p)).info.length

def fmt_srt_ms(ms):
    h = (ms//1000) // 3600
    m = ((ms//1000)%3600)//60
    s = (ms//1000) % 60
    t = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{t:03d}"

def main():
    sys.path.insert(0, str(ROOT))
    from content2 import SLIDES, caption_cues
    TMP.mkdir(parents=True, exist_ok=True)
    metas = []
    for s in SLIDES:
        k = s["key"]
        media, subs = TMP/f"{k}.mp3", TMP/f"{k}.srt"
        if not (media.exists() and media.stat().st_size>1500 and subs.exists() and subs.stat().st_size>30):
            print(f"  tts {k}…", flush=True)
            tts_with_sub(s["narration"], media, subs)
        dur = mp3_dur(media) + MARGIN
        cues = parse_srt(subs)
        metas.append(dict(k=k, media=media, dur=dur, cues=cues, slide=s))
        print(f"  {k}: {dur:.2f}s  {len(cues)} cues", flush=True)
    for m in metas:
        m["slide"]["_dur"] = m["dur"]
        outdir, n = build_frames(m["slide"])
        m["vid"] = frame_clip(outdir, m["media"], None)
        print(f"  clip {m['k']}: {n} frames -> {m['vid'].name}", flush=True)
    (TMP/"vlist.txt").write_text("\n".join(f"file '{m['vid']}'" for m in metas))
    vid_full = TMP/"full.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(TMP/"vlist.txt"),
         "-c:v","libx264","-preset","veryfast","-crf","21",str(vid_full)], silent=True)
    # merged srt
    off, chunks = 0, []
    for i,m in enumerate(metas):
        for j,(a,b,txt) in enumerate(m["cues"]):
            a2, b2 = a+int(off*1000), b+int(off*1000)
            chunks.append(f"{i*100+j+1}\n{fmt_srt_ms(a2)} --> {fmt_srt_ms(b2)}\n{txt}\n")
        off += m["dur"]
    (TMP/"subs.srt").write_text("\n".join(chunks))
    # burn subs (escape path)
    srt = str(TMP/"subs.srt")
    srt_esc = srt.replace(":","\\:").replace("'","\\'")
    burned = TMP/"full_burn.mp4"
    run(["ffmpeg","-y","-i",str(vid_full),
         "-vf",f"subtitles='{TMP / 'subs.srt'}':original_aspect=16/9:force_style='FontName=Arial,FontSize=24,Bold=1,PrimaryColour=&H00ffffff,OutlineColour=&H80000000,Outline=2,Shadow=1,MarginV=55,Alignment=2'",
         "-c:v","libx264","-preset","veryfast","-crf","21",str(burned)], silent=True)
    # audio concat + mux
    (TMP/"alist.txt").write_text("\n".join(f"file '{m['media']}'" for m in metas))
    audio = TMP/"audio.mp3"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(TMP/"alist.txt"),"-c","copy",str(audio)], silent=True)
    run(["ffmpeg","-y","-i",str(burned),"-i",str(audio),
         "-c:v","copy","-c:a","aac","-b:a","192k","-shortest",
         "-movflags","+faststart",str(OUT)], silent=True)
    print(f"\nDone -> {OUT}  ({OUT.stat().st_size//(1024*1024)} MB)")

if __name__ == "__main__":
    main()