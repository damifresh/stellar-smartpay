# SmartPay — Technical Demo (How to Regenerate)

This folder builds the **`smartpay_demo.mp4`** you submit as the technical demo:
a 2:14, 1080p narration-driven walkthrough of the **live, deployed** contract.
No AI video b-roll (the build machine has no video-diffusion model) — instead every
slide surfaces **real on-chain evidence** from Stellar testnet, narrated by
`en-US-BrianNeural` (conversational, +6 %).

## The artifact
- **Output:** `demo/smartpay_demo.mp4` — 1920×1080, H.264 + AAC 192 k, ~3.4 MB, faststart.
- **Slide order:** hero → problem → solution → **prove** → tech → outro.
- **Voice:** `en-US-BrianNeural` via `edge-tts`, rate `+6 %`, one MP3 per slide.
- **Length:** measured per slide as `mp3_duration + 0.45 s`, concatenated.

## What the slides prove (all real, on-chain, testnet)
| # | Evidence | Value |
|---|----------|-------|
| — | Contract ID | `CCMCI4DA2PX2BD6AFY4XQU5NBVM7AWTTWI7NXEO5ES4JGPMXJLW4MI6B` |
| — | WASM SHA-256 | `2fcb6e27f6c527e2e9c5d9fdd98fbd684f1ab4084aae2b98dda2381214ea65ef` |
| 1 | Fund (1e9) | `1905e5f9…b679…` |
| 2 | Delegate | `49327886…7165…` |
| 3 | Allow recipient | `72f20b8b…08d6…` |
| 4 | Pay OK (50 000) | `04546081…9497…` |
| 5 | Pay over cap (200 000) | **rejected** — `Error(Contract, #4) ExceedsPerTxLimit` |
| 6 | Revoke | `005a2289…e6d9…` |
| 7 | Pay post-revoke (1 000) | **rejected** — `Error(Contract, #2) DelegationInactive` |
| 8 | Audit log (1 row) | `{agent, amount:50000, delegator, recipient, sequence:1, timestamp:1797873517}` |

The two **rejection** rows are the core of the pitch: the **Soroban host** — not the
agent's code — enforced the cap and the revocation, and the agent could not bypass it.

## Reproduce from scratch
Prereqs (macOS): `ffmpeg` on PATH, and a Python with `Pillow`, `mutagen`, `edge-tts`
(`pip install --user Pillow mutagen edge-tts`).

1. **Narration** (one-time, network): render via `edge-tts` CLI, e.g.
   `edge-tts --voice en-US-BrianNeural --rate +6% --text "<slide text>" --write-media build_tmp/<key>.mp3`
   for each key in [`content.py`](content.py). (The Python websocket API times out on
   the longer lines; the CLI with backoff is reliable.)
2. **Slides + mux** (offline):
   ```
   /usr/bin/python3 demo/compose.py
   ```
   It (re)renders every slide PNG, loops each PNG for `mp3_duration + 0.45 s` @ 30 fps,
   concatenates the video and the audio tracks, and multiplexes the final MP4
   (`-c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart`).

`compose.py` **never regenerates audio** — if an MP3 is missing it stops. To regenerate
the whole video, delete `build_tmp/*.mp3` and re-run step 1 first.

## Files
- **`content.py`** — single source of truth: 6 slides (kicker, title, subtitle, rows,
  footer) + the exact narration script for each, with the real tx hashes / contract id
  / wasm sha256 hardcoded from the live deploy.
- **`render.py`** — slide renderer (Pillow, 1920×1080) + shared ffmpeg helpers.
- **`compose.py`** — the build: reuses existing MP3s, renders missing PNGs, composites
  to the final MP4. This is the one to run.
- **`build_tmp/`** — generated intermediates (PNGs, MP3s, per-slide webm, concat lists).
  Safe to delete and regenerate; not committed.

## Editable, zero-placeholders
Every value in `content.py` is a real deployed value (no `<…>` placeholders). To change
the data, edit `content.py`, delete `build_tmp/*`, regenerate narration, and run `compose.py`.