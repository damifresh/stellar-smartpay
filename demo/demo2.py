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
TMP   = ROOT / "build_v3"
OUT   = ROOT / "smartpay_demo.mp4"
VOICE, RATE = "en-US-BrianNeural", "+0%"

W, H  = 1920, 1080
PAD   = 100
FPS   = 30              # playable fps; we render at 10 fps (every 20 frames is 1 rendered frame)
FPS_RENDER = 10         # real PNGs per second
MARGIN = 0.40           # silence tail per slide (s)
HOLD_T = 1.2             # s the caret holds on each command line
MOVE_T = 0.3             # s eased travel between command lines (3f @10fps)

COL = {
    "cmd":   (140,178,255), "out":  (200,208,220), "ok":  (56,189,120),
    "fail":  (242,105,105), "note":(150,163,184), "dim":(110,120,138),
    "accent":(140,178,255),
}
BG      = (13,18,26)
PANEL   = (20,28,41)
ACTIVE  = (38,50,74,120)
BORDER  = (46,58,78)
CARET   = (150,190,255)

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
def _p3(p):
    # unpack a 3-tuple to a 3-tuple (draw needs tuples, not lists/arrays)
    return (p[0], p[1], p[2])

# ------------------------------------------------------------------ subtitle
SUB_FONT   = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
SUB_COLOR = (255, 255, 255)
SUB_OUTLINE = (16, 20, 26)
SUB_SHADOW  = (16, 20, 26)
SUB_GAP   = 160            # px above frame bottom edge
SUB_W     = W - 200         # max text width before wrap

_sub_font_cache = {}
def sub_font(size=46):
    if size not in _sub_font_cache:
        try:
            _sub_font_cache[size] = ImageFont.truetype(SUB_FONT, size)
        except Exception:
            _sub_font_cache[size] = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", size)
    return _sub_font_cache[size]

def draw_subtitles(img, text, t_ms):
    """Burn-in captions. Returns img (already drawn on).
    Style: Arial Bold 46, white, 2px black outline, 1px shadow, centered,
    160px gap above the frame's bottom edge. Multi-line wrap at SUB_W px.
    """
    if not text:
        return img
    f = sub_font(46)
    d = ImageDraw.Draw(img)
    lines = wrap(text, f, SUB_W)
    # Line height = font ascent+descent + a small line gap.
    try:
        asc, desc = f.getmetrics()
    except Exception:
        asc, desc = 46, 12
    lh = asc + desc + 6
    total_h = lh * len(lines)
    # baseline of top line = H - SUB_GAP - (total_h - asc)  = H - SUB_GAP - desc*(len-1) - 6*(len-1)
    # Simpler: top_left_y for each line i = H - SUB_GAP - total_h + i*lh
    top_y0 = H - SUB_GAP - total_h
    for i, ln in enumerate(lines):
        x0, y0 = 0, top_y0 + i*lh
        # measure for horizontal centering
        try:
            lb, lt, lrb, lrt = f.getbbox(ln)
            lw = lrb - lb
        except Exception:
            lw = 0
        x = (W - lw) // 2 - lb
        # 1) shadow (offset +2 x, +2 y, slightly tinted)
        d.text((x+2, y0+2), ln, fill=SUB_SHADOW, font=f, stroke_width=2, stroke_fill=SUB_OUTLINE)
        # 2) outline pass (2px black outline)
        d.text((x,      y0), ln, fill=SUB_COLOR, font=f, stroke_width=2, stroke_fill=SUB_OUTLINE)
    return img

def draw(slide, focus_line, caret_x, caret_y, phase, n, subtitle_text="", t_ms=0):
    """phase in [0,1] = movement progress (0..1) for the caret easing.
       focus_line = index of the line the caret is resting on (or -1)."""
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
    # precompute line layout + y-position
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

    def _line_y(i):
        yy, wl, f = idx_lines[i]
        # vertical center of the line's text block
        return yy + (gap*len(wl))/2 - 4

    # 1) soft focused-line highlight bar (fade with phase for the *moving* step)
    #    Only the *currently-focused* cmd line shows the bar; the bar fades
    #    in during the first 30% of movement and holds for the rest.
    lines = slide["lines"]
    for i in range(len(lines)):
        text, color, is_cmd = lines[i]
        if not is_cmd:
            continue
        yy, wl, f = idx_lines[i]
        bar_h = gap*len(wl) - 8
        bar_top = yy - 4
        if i == focus_line:
            a = 1.0
            d.rectangle([px+14, bar_top, px+pw-14, bar_top+bar_h], outline=ACTIVE)
        # else: no highlight (single focused line at a time, clean look)

    # 2) draw all text lines
    for i, (text, color, is_cmd) in enumerate(lines):
        yy, wl, f = idx_lines[i]
        for j, ln in enumerate(wl):
            d.text((px+38, yy + j*gap), ln, fill=COL[color], font=f)

    # 3) caret — a short rounded rectangle that sits AT the caret_x/y (not an arrow)
    #    Width ~7px, height ~24px, outline in slightly darker tint for anti-alias softness.
    cx, cy = int(caret_x), int(caret_y)
    caretw, careth = 7, 24
    d.rounded_rectangle([cx-2, cy-careth//2, cx-2+caretw, cy+careth//2],
                        radius=3, fill=CARET, outline=(120,160,235))

    # footer
    d.line([(PAD-30, H-80),(W-PAD+30, H-80)], fill=BORDER, width=1)
    d.text((PAD-30, H-58), "smartpay · testnet live", fill=(110,120,138), font=F(MONO,20))
    d.text((W-620, H-58), "demo v3 · 2026-12-21", fill=(90,100,118), font=F(MONO,20))
    # burned-in subtitle (pasted on top, after the footer so it's readable)
    if subtitle_text:
        draw_subtitles(img, subtitle_text, t_ms)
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
def _smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t*t*(3.0 - 2.0*t)

def _ease_move(f, n, move_frames):
    """0..1 eased progress for a move that spans `move_frames` frames starting at frame 0."""
    return _smoothstep(f / move_frames)

def build_frames(slide):
    """Render one slide as frames.

    Cursor motion model (v3, professional):
      * The caret visits the slide's command lines (is_cmd) in order.
      * For each line: HOLD for HOLD_T seconds parked at end-of-line
        (focused line softly highlighted), then (all but last) a MOVE of
        MOVE_T seconds, smoothstep-eased, to the next command line.
      * Exactly one focused line at a time; no per-character flicker.
    """
    k = slide["key"]
    dur_target = slide["_dur"]
    n = max(20, int(dur_target * FPS_RENDER))
    out = TMP/f"fr_{k}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    lines = slide["lines"]
    cmd_indexes = [i for i, (t, c, is_c) in enumerate(lines) if is_c] or [0]

    # ---- line geometry (must match draw())
    f_main = F(MONO, 28)
    f_bold = F(MONO, 28, bold=True)
    max_text_w = (W - 2*(PAD-30)) - 90
    gap = 46
    y_of_line, wl_of_line, f_of_line = {}, {}, {}
    y = 100 + 50
    for i, (text, color, is_cmd) in enumerate(lines):
        f = f_bold if color in ("cmd","ok","fail") else f_main
        wl = wrap(text, f, max_text_w)
        y_of_line[i] = y
        wl_of_line[i] = wl
        f_of_line[i] = f
        y += gap*len(wl) + 8

    def line_center_y(i):
        return y_of_line[i] + (gap*len(wl_of_line[i]))/2 - 4

    def line_end_x(i):
        wl = wl_of_line[i]
        Wd, _ = tw(wl[-1] if wl else "", f_of_line[i])
        return (PAD-30) + 38 + Wd + 10

    # ---- build the per-frame plan: (kind, src, dst)
    HOLD_F = max(2, round(HOLD_T * FPS_RENDER))   # ~12f at 10fps
    MOVE_F = max(2, round(MOVE_T * FPS_RENDER))   # ~2f at 10fps
    plan = []
    for j, i in enumerate(cmd_indexes):
        plan += [("hold", i, i)] * HOLD_F
        if j < len(cmd_indexes) - 1:
            plan += [("move", i, cmd_indexes[j+1])] * MOVE_F
    # pad / clamp to exactly n frames
    if len(plan) < n:
        plan += plan[-1:] * (n - len(plan))
    plan = plan[:n]

    # ---- render
    # build a (start_ms, end_ms, text) lookup from the slide's caption cues
    cues = slide.get("_cues", [])  # absolute ms on this slide's local timeline [0..dur]
    for f in range(n):
        kind, src, dst = plan[f]
        focus = dst
        if kind == "hold":
            e = 0.0
            cx, cy = line_end_x(dst), line_center_y(dst)
        else:
            # block start = first consecutive move frame scanning backwards
            s = f
            while s - 1 >= 0 and plan[s-1][0] == "move":
                s -= 1
            e = _smoothstep((f - s + 1) / MOVE_F)
            sx, sy = line_end_x(src), line_center_y(src)
            dx, dy = line_end_x(dst), line_center_y(dst)
            cx = sx + (dx - sx) * e
            cy = sy + (dy - sy) * e
        # active subtitle cue at this frame's timestamp (local ms)
        t_ms = int(round(f * 1000.0 / FPS_RENDER))
        sub = ""
        for a, b, txt in cues:
            if a <= t_ms < b:
                sub = txt
                break
        img = draw(slide, focus, cx, cy, e, n, subtitle_text=sub, t_ms=t_ms)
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

import imageio_ffmpeg as _iif
FFMPEG_BIN = _iif.get_ffmpeg_exe()

def run(cmd, silent=True, **kw):
    if not silent:
        print("  > "+ " ".join(str(c) for c in cmd[:10]) + " …", flush=True)
    # replace any bare "ffmpeg" with the static binary path
    fixed = [FFMPEG_BIN if (str(c) == "ffmpeg") else str(c) for c in cmd]
    r = subprocess.run(fixed, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)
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

def fmt_ass_ms(ms):
    h = (ms//1000) // 3600
    m = ((ms//1000)%3600)//60
    s = (ms//1000) % 60
    t = ms % 1000
    return f"{h:d}:{m:02d}:{s:02d}.{t:03d}"

def ass_escape(t):
    return t.replace("{", "\\{").replace("}", "\\}").replace("\n", " ")

def write_ass(cues, duration_s, out):
    """Hand-written .ass: Arial 46, bold, black outline+shadow, bottom-center.
    cues = [(a_ms, b_ms, text), ...] in absolute timeline ms."""
    head = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Sub,Arial,46,&H00FFFFFF,&H000000FF,&H00101418,&HA0141A20,-1,0,0,0,100,100,0,0,1,2.4,1.2,2,40,40,260,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    body = []
    for a, b, txt in cues:
        # empty Name/Margins/Effect → inherit MarginV=160 from the style
        body.append(f"Dialogue: 0,{fmt_ass_ms(a)},{fmt_ass_ms(b)},Sub,,,,,,{ass_escape(txt)}")
    out.write_text("\n".join(head + body) + "\n", encoding="utf-8")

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
        audio_dur = mp3_dur(media)
        dur = audio_dur + MARGIN
        cues = parse_srt(subs)
        metas.append(dict(k=k, media=media, dur=dur, audio_dur=audio_dur, cues=cues, slide=s))
        print(f"  {k}: {dur:.2f}s  {len(cues)} cues", flush=True)
    for m in metas:
        m["slide"]["_dur"] = m["dur"]
        # cues whose (a,b) are absolute ms on the merged timeline — shift them
        # back to local slide coordinates [0..dur] so draw_frames can find the
        # active cue at frame-local time.
        # We keep the absolute ranges on slide; the per-render loop computes
        # t_ms = f/FPS_RENDER (seconds * 1000) and compares.
        # Because this slide is being rendered as its own clip with frames
        # starting at local t=0, we want local ms here; rebase by subtracting
        # the slide's offset on the merged timeline. The per-slide SRT we
        # already have is local to the slide, so we use those cues directly:
        m["slide"]["_cues"] = m["cues"]
        outdir, n = build_frames(m["slide"])
        m["vid"] = frame_clip(outdir, m["media"], None)
        print(f"  clip {m['k']}: {n} frames -> {m['vid'].name}", flush=True)
    (TMP/"vlist.txt").write_text("\n".join(f"file '{m['vid']}'" for m in metas))
    vid_full = TMP/"full.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(TMP/"vlist.txt"),
         "-c:v","libx264","-preset","veryfast","-crf","21",str(vid_full)], silent=True)
    # merged srt + absolute cue list for the .ass
    off, chunks, all_cues_abs = 0, [], []
    for i,m in enumerate(metas):
        for j,(a,b,txt) in enumerate(m["cues"]):
            a2, b2 = a+int(off*1000), b+int(off*1000)
            chunks.append(f"{i*100+j+1}\n{fmt_srt_ms(a2)} --> {fmt_srt_ms(b2)}\n{txt}\n")
            all_cues_abs.append((a2, b2, txt))
        # advance offset by raw audio duration only (exclude silent margin)
        off += m["audio_dur"]
    total_dur = off + sum(m["dur"] - m["audio_dur"] for m in metas)  # include margins for total duration if needed
    (TMP/"subs.srt").write_text("\n".join(chunks))
# subtitles are baked into the frame PNGs at render time (see draw_subtitles).
    # The ffmpeg subtitles filter is NOT used (MarginV bug in the static
    # ffmpeg 7.1 build via imageio-ffmpeg). SRT path renders, but .ass +
    # inline overrides silently render 0 pixels; safest is Pillow burn.
    burned = vid_full  # re-encode is skipped; frames already carry the caption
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