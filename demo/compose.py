"""Composite the existing slides + narration into the final MP4.

Reads build_tmp/<key>.png (rendered here if missing) and build_tmp/<key>.mp3
(generated once by edge-tts CLI — reused, never regenerated here).

Pipeline:
  1. Render any missing slide PNGs (Pillow)
  2. Per slide: loop the PNG for (mp3_duration + MARGIN) @30fps -> webm (no audio)
  3. concat demuxer: all webm -> vid.webm (video track, seamless)
  4. concat demuxer: all mp3  -> audio.mp3 (audio track)
  5. multiplex -> H.264 + AAC 192k, -shortest, +faststart -> smartpay_demo.mp4
"""
import os, shutil, subprocess, sys
from pathlib import Path

from mutagen.mp3 import MP3
from PIL import ImageFont  # noqa: F401  (required for render.py import side effects)

from content import SLIDES
from render import TMP, OUT, W, H, FPS, MARGIN, run  # noqa — reuse helpers

TMP.mkdir(parents=True, exist_ok=True)

def slide_metas():
    from render import slide_png
    metas = []
    for s in SLIDES:
        k = s["key"]
        png = TMP / f"{k}.png"
        mp3 = TMP / f"{k}.mp3"
        if not mp3.exists() or mp3.stat().st_size < 2000:
            sys.exit(f"missing narration {mp3} — stop (TTS was already generated once)")
        slide_png(s, png)                       # (re)render, idempotent
        dur = MP3(str(mp3)).info.length + MARGIN
        print(f"  {k}: {mp3.stat().st_size//1024} kB -> {dur:.2f}s", flush=True)
        metas.append(dict(key=k, dur=dur))
    return metas

def main():
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not on PATH (add /Users/apple/pinokio/bin/miniforge/bin)")
    metas = slide_metas()
    for m in metas:
        webm = TMP / f"{m['key']}.webm"
        run(["ffmpeg","-y","-framerate",str(FPS),"-loop","1","-t",f"{m['dur']:.3f}",
             "-i",str(TMP/f"{m['key']}.png"),
             "-vf","scale=1920:1080:flags=bicubic,format=yuv420p",
             "-preset","veryfast","-crf","22","-an",str(webm)])
        m["webm"] = str(webm)
    (TMP/"v.txt").write_text("\n".join(f"file '{m['webm']}'" for m in metas))
    (TMP/"a.txt").write_text("\n".join(f"file '{TMP / (m['key'] + '.mp3')}'" for m in metas))
    audio = TMP/"audio.mp3"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(TMP/"a.txt"),"-c","copy",str(audio)])
    vid = TMP/"vid.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(TMP/"v.txt"),
         "-c:v","libx264","-preset","veryfast","-crf","22",str(vid)])
    run(["ffmpeg","-y","-i",str(vid),"-i",str(audio),
         "-c:v","copy","-c:a","aac","-b:a","192k","-shortest",
         "-movflags","+faststart",str(OUT)])
    size = OUT.stat().st_size // (1024*1024)
    print(f"\nDone -> {OUT}  ({size} MB)")

if __name__ == "__main__":
    main()