# Phase 0 results — final

Measured 2026-09-22 on the dev laptop (i7-10610U, 7.6 GB RAM, Realtek audio
with Waves MaxxAudio, VB-Audio Virtual Cable). Output on Speakers (Realtek),
mic = Realtek Microphone Array at 82 %. Speaker volume: 23 % for most of the
session, 11 % briefly, and **18 % (the user's normal call level) for the final
runs**. Free RAM 175–585 MB throughout.

See README.md for how to run everything, and its method notes for the
measurement pitfalls that were hit and fixed along the way. Several interim
numbers from the session were wrong for those reasons; this file supersedes
them.

## Status: complete

| Step | Result | How it was confirmed |
|---|---|---|
| 1. Cable installed and detected | **PASS** | `list_devices.py` |
| 2. Generated audio into the cable arrives intact | **PASS** | `cable_loopback.py`, sweep checks, Whisper at CABLE Output |
| 3. A call app selects CABLE Output as its mic | **PASS** | User, in Google Meet, twice: mic set to CABLE Output, level indicator moved in time with `play_to_device.py --cable --loop 10` |
| 4. Echo behaviour | **MEASURED** | Both echo paths exist; details and consequences below |

Nothing found in Phase 0 changes the plan. It adds hard requirements to
Phase 2 (end of this file).

---

## 1. Cable detection — PASS

| | |
|---|---|
| Play into | `[14] CABLE Input (VB-Audio Virtual Cable)` — WASAPI, 48 kHz, stereo |
| Record from | `[17] CABLE Output (VB-Audio Virtual Cable)` — WASAPI, 48 kHz, stereo |
| Why WASAPI | ~2–3 ms device latency vs ~90 ms for the MME instance of the same endpoint |

## 2. Audio written to the cable arrives intact — PASS

`cable_loopback.py`, independent play/record streams, 60 ms output buffer, 6 runs:

| | |
|---|---|
| Runs intact | **6 / 6**, 0 corrupt frames (of 401 × 20 ms each) |
| Bit-exact | 4 / 6 — residual SNR 59.2 dB (quantisation level) |
| With a timing slip | 2 / 6 — one ~11.5 ms insertion each, content otherwise bit-exact |
| First-sample arrival | 77–104 ms after the output stream starts |
| What Whisper hears at CABLE Output | **100 %** of the test phrase, in every transcription run |

## 3. Timing slips — and how Phase 2 must feed the cable

`cable_timing_diag.py`: 20 s of noise into the cable per run, delay tracked
every 100 ms. A slip = a block of silence inserted, so everything after
arrives late (heard as a short tick).

| Feeding method | Output buffer | Runs with slips | Slip pattern |
|---|---|---|---|
| blocking writes | 22 ms (default) | 4/5, 4/6 | ~5 per run, mostly +8 ms, one +80 ms stall |
| blocking writes | 60 ms | 1/5, 5/6 | ≤ 1 per run, 10–40 ms |
| blocking writes | 110 ms | 1/6 | one 10.7 ms |
| blocking writes | 210 ms | 1/5 | one 1.7 ms |
| **callback** | **22 ms** | **2/6** | **both at stream open (0.1–0.2 s), none mid-stream** |
| callback | 60 ms | 1/6 | two, at 2.3 s and 3.6 s |

PortAudio reported **zero underflows** in every case, so its flag cannot be
relied on to catch this. Slip sizes are whole multiples of WASAPI's 10 ms
period: the writer missing periods on a loaded, low-RAM machine, not a cable
fault. The measurement player itself uses blocking writes, and one slip landed
inside a sweep during the final echo runs (cable match 0.382 instead of ~1.0) —
the same effect.

## 4. A call app selects CABLE Output as its mic — PASS

- **Google Meet (user, twice):** microphone set to *CABLE Output (VB-Audio
  Virtual Cable)*, `play_to_device.py --cable --loop 10` running, Meet's mic
  level indicator moved in time with the audio both times.
- Objective equivalent: an independent WASAPI capture of CABLE Output — the
  same endpoint Meet opened — receives the audio bit-exact and Whisper
  transcribes it 100 %.
- Afterwards, the audio-session lister showed Chrome holding a session on
  CABLE Output — confirming the lister sees a browser reading the cable, which
  matters for §5.
- `web/mic_check.html` (a `getUserMedia` test page) is included for re-checks
  in any Chromium browser; it could not run in the automation browser, which
  blocks microphone access by design.

## 5. Echo behaviour

`echo_probe.py` (sweep detection, separate-process playback, three independent
tracks: mic, CABLE Output, speaker loopback tap) plus `mic_path_diag.py`.

### Path B — speakers → mic: REAL, physical, every time

| | |
|---|---|
| Heard by the mic | **12 of 13** echo-probe runs (all cross-process). The miss was at 11 % volume in a noisy room: sweep 0.126 against a threshold raised to 0.216 by room chance |
| At normal call volume (18 %) | **3 / 3**, sweep match 0.26–0.42 vs chance 0.03–0.08 |
| Loudness at 18 % | at room-noise level (−0.9 to +0.5 dB) — detectable only by correlation |
| Speaker render → mic | **113–115 ms** (reset mic chain); was 296–376 ms before the reset — see Path A |
| Still heard with the mic in exclusive mode | yes (0.15–0.17) — sound in the room, not processing |
| Room tail | not measurable here — the leak is not clearly above room noise |

### Path A — cable → mic: caused by the laptop's own mic processing

Audio played **only** into the cable reached the mic ~450–550 ms later (sweep
match up to 0.54, up to +17 dB over room), intermittently, for most of the
session. It was **not** the laptop speakers (the loopback tap showed them
digitally silent every time), **not** another device in a call (no process was
reading CABLE Output — checked while audio played), and **not** a measurement
artifact (it reproduced with playback from a separate process).

What points at the shared-mode mic processing chain (driver effects / echo
canceller; Waves MaxxAudio, Realtek and Intel SST are installed):

- its strength did not change when speaker volume went from 23 % to 11 %
- it behaved adaptively: 6 cable-only runs in a row decayed 0.330 → 0.130;
  two speaker runs brought it back to ~0.22–0.25
- it **vanished immediately after the mic was opened once in exclusive mode**
  (which restarts that chain), together with ~250 ms of extra mic latency

It has stayed gone since: **0 / 3 at normal call volume**, and clean in all 8
shared-mode runs after the reset. Which component caused it is not proven,
and the drifted state may return after a reboot or long uptime.

## 6. Would STT re-transcribe a leak?

`transcribe_captures.py`, faster-whisper `base` (multilingual) int8 on CPU:

| Capture | VAD on | VAD off |
|---|---|---|
| reference clip | 100 % | 100 % |
| quiet room (3 s) | no text | no text |
| **Path A leak, before the reset** | **47 %** — "box jumps over the lazy dog. Phase zero and go test. RR777." | **60 %** |
| Path A, no leak (after reset, 18 %) | no text | hallucination — "I'm not sure if it's a big one. It's not a big one. …" |
| Path B leak, 23 % | no text | no text |
| Path B leak, 11 % | no text | hallucination — "As soon as the rain is formed, it's time for the decorations." |
| **Path B leak, 18 % (normal call level)** | **no text** | **no text** |
| CABLE Output | 100 % | 100 % |

Reading this correctly:

- **Leaks do get re-transcribed.** The Path A leak came back with real content
  words. Translated and spoken, that is the echo loop the PRD warns about.
- **Speaker echo at normal call volume was not transcribed** in this room —
  but it reaches the mic every time, so it is one louder speaker, closer mic,
  or quieter room away from being transcribed.
- **With VAD off, Whisper hallucinates on plain room noise** — the "big one"
  sentence came from a capture with no leak in it. So the 11 % hallucination
  cannot be pinned on echo. VAD on produced no hallucination in any capture.

Performance: `base` ran at RTF 0.10–0.36 on these captures (3–10× faster than
real time), but 1.2–1.7 on some noise-only captures with VAD off — Whisper
retries hard on non-speech. VAD matters for CPU as well as correctness.

---

## What this means for Phase 2

1. **Outgoing voice path works.** VB-Cable carries our audio bit-exact into
   what call apps read, confirmed in Google Meet. No plan change.
2. **Feed the cable from a callback, on one persistent stream** opened at
   session start and fed silence when idle, with a 22–60 ms buffer. That moves
   the stream-open slip into silence and removes nearly all mid-stream slips.
   Expect an occasional ~10 ms tick on loaded machines; check audibility in a
   real call.
3. **Never let our own generated audio reach outgoing STT.** Gate the
   outgoing (mic) STT while any translated TTS is playing, in either
   direction, and hold the gate ~600 ms after it stops (worst observed arrival
   ~550 ms). PRD §22.3 as a hard requirement.
4. **VAD always on** for every STT stream (PRD §17 already specifies it):
   without it, Whisper invents sentences from room noise, and each one would be
   translated and spoken into the call.
5. **Do not trust the OS/driver mic processing on the real mic.** On this
   laptop it drifted into a state that added ~250 ms of latency and injected
   cable audio into the mic. Evaluate capturing the real mic with processing
   bypassed (WASAPI RAW mode, or exclusive mode — viable because call apps read
   CABLE Output, not the real mic) and doing echo control ourselves; we hold
   the exact TTS signal, so we have a perfect reference. Trade-off to measure:
   bypassing also drops noise suppression/beamforming that may help Whisper.
6. **Recommend headphones**, and make the PRD §8 "Audio Test" screen run this
   sweep check at setup — it detects both echo routes in ~20 s.
7. Latency budget contributions measured so far: cable ~80–100 ms (first
   sample), plus the output buffer in steady state; mic path +0 or +~250 ms
   depending on the processing-chain state above.
