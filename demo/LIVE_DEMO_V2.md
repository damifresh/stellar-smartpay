# SmartPay — Technical Demo (v2, narrative-with-cursor)

A **2:03, 1080p** walkthrough of the *working product* with a **real animated
cursor** replaying the live testnet flow and **word-timed burned-in subtitles**
driven by the exact `en-US-BrianNeural` narration. No AI video b-roll (no video
diffusion on this 8 GB Mac), no fake screens — every line is the **real, deployed**
contract's on-chain activity.

## What the video shows
1. **intro** — SmartPay: bounded, revocable, audit-logged spending for AI agents.
   Contract `CCMCI4DA2…MI6B` (testnet), wasm `2fcb6e27…ea65ef`, two-signer model.
2. **setup** — human (delegator) funds 1e9, delegates
   per-tx 100k / lifetime 1e6. Only the human can change policy.
3. **pay_ok** — agent signs **one** `pay()` (50 000). The **Soroban host** (not the
   agent) checks active → expiry → per-tx → lifetime → allowlist → balance. Succeeds.
4. **pay_rej** — agent tries 200 000 (2× cap). **`Error(Contract, #4) ExceedsPerTxLimit`**
   at simulation. No state written.
5. **revoke** — one cheap write flips `active := false`.
   The next pay fails with **`Error(Contract, #2) DelegationInactive`**.
6. **audit** — `audit_log(0,10)` returns the **real on-chain row**:
   `{agent, amount:50000, sequence:1, ts:1797873517}`. Append-only. Agent can't delete.
7. **explorer** — `lab.stellar.org/r/testnet/contract/CCMCI4DA2…MI6B`.
8. **outro** — repo, stack, "the code is in the repo, the evidence is on-chain."

Subtitles are burned in (Arial, 46 px, forced contrast around a black outline /
shadow). Each caption is timed from the **real** `--write-subtitles` output of
`edge-tts`, so the text lands on the spoken words.

## Artifact
- **`demo/smartpay_demo.mp4`** — 1920 × 1080, H.264 + AAC 192 k, 2:03, ~2.9 MB,
  faststart.
- **Audio** — `en-US-BrianNeural` (edge-tts, +6 %), one track per slide,
  concatenated.
- **Subtitles** — burned-in (no sidecar file needed for submission).

## Reproduce
```
# deps (already installed): edge-tts (CLI), Pillow, mutagen, ffmpeg
export PATH=/Users/apple/pinokio/bin/miniforge/bin:$PATH
cd demo
/usr/bin/python3 demo2.py
```

Pipeline (all local, no live screen capture):
1. `edge-tts --voice en-US-BrianNeural --rate +6% --write-subtitles`
   → real mp3 + real word-timed `.srt` per slide.
2. Pillow renders a **per-slide frame sequence** (one 1080p PNG every 0.1 s,
   ~120–170 per slide) with an eased **cursor** that moves between command lines,
   "types" char-by-char through the command line, and highlights the current line.
3. `ffmpeg` concat-demuxer (`-f concat` + `fps=10`) → per-slide H.264 clip.
4. `ffmpeg` concat-demuxer over the per-slide clips → one H.264 video track.
5. `ffmpeg subtitles=subs.ass` → burned-in captions (Arial-46, force_style,
   default outline / shadow, centered at 160 px above the bottom edge).
6. `ffmpeg -i full_burn.mp4 -i audio.mp3 -c:v copy -c:a aac -b:a 192k
   -shortest -movflags +faststart` → final MP4.

`content2.py` is the single source of truth (narration + slides + tx hashes).
`demo2.py` is the build script. `build_v2/` holds generated intermediates —
safe to delete and regenerate.

## Honest note
This is a **presentation** of the live, on-chain working product. It is
**not** a real-time screen-recording of the user clicking; it is a deterministic,
reproducible **code-movie** of the exact 8-step testnet flow (each of the
8 tx hashes on the slide maps to a real transaction, openable in the
explorer via `docs/LIVE.md` in the repo).