# Phase 0 results

Measured 2026-09-22 on the dev laptop (i7-10610U, 7.6 GB RAM, Realtek audio
with Waves MaxxAudio, VB-Audio Virtual Cable). Output on Speakers (Realtek),
mic = Realtek Microphone Array. Speaker volume was 23 % for most of the session
and **11 %** for the last runs (changed mid-session); mic 82 %. Free RAM
175–585 MB. See README.md for method and the measurement pitfalls that were hit
and fixed along the way — several early numbers in the session log were wrong
for those reasons and are superseded by what is below.

## Status

| Step | Result |
|---|---|
| 1. Cable installed and detected | **PASS** |
| 2. Generated audio into the cable, arrives intact | **PASS** |
| 3. A call app selects CABLE Output as its mic | **NOT DONE — needs a human** (see below) |
| 4. Echo behaviour measured | **DONE** — both echo paths are real; one was caused by the laptop's own mic processing |

Phase 0 is not complete until step 3 is confirmed in Zoom.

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
| Sweep test (every echo run) | CABLE Output matched the sweep at 0.987–1.000 |
| What Whisper hears at CABLE Output | **100 %** of the test phrase, identical to the source clip |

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
period, which is the writer missing periods on a loaded, low-RAM machine — not
a cable fault.

## 4. A call app selects CABLE Output as its mic — NOT DONE

- The objective equivalent passes: an independent WASAPI capture of CABLE
  Output — exactly what Zoom opens — receives the audio bit-exact, and Whisper
  transcribes it 100 %.
- A browser test page (`web/mic_check.html`, uses `getUserMedia` like Google
  Meet) was built, but the in-app browser used for automation blocks microphone
  access by design, so it could not run here.
- Zoom is installed but needs a person at the screen. Steps are in the Phase 0
  handoff.

## 5. Echo behaviour

`echo_probe.py` (sweep detection, separate-process playback, three
independent tracks) plus `mic_path_diag.py`.

### Path B — speakers → mic: REAL, physical

| | |
|---|---|
| Heard by the mic | every run across the session (≥ 11 cross-process runs), sweep match 0.22–0.50 vs chance 0.02–0.10 |
| Still heard with the mic in exclusive mode | yes (0.15–0.17) — it is sound in the room, not processing |
| Speaker render → mic | **114 ms** with a freshly reset mic chain; **296–376 ms** before the reset (see Path A) |
| Room tail | not measurable here — room noise varied between −42 and −62 dBFS across runs |

### Path A — cable → mic: REAL, but produced by the laptop's own mic processing

Audio played **only** into the cable reached the mic ~450–550 ms later
(sweep match up to 0.54, up to +17 dB over room), intermittently across the
session. What that route was **not**:

- not the laptop speakers — a WASAPI loopback tap showed them digitally silent every time
- not another device in a call — no process was capturing CABLE Output, checked while audio was playing (the session lister's positive control passes)
- not an in-process measurement artifact — it reproduced with playback in a separate process

What points at the shared-mode mic processing chain (driver effects / echo
canceller — Waves MaxxAudio, Realtek and Intel SST are installed):

- its strength did not change when speaker volume went from 23 % to 11 %
- it behaved adaptively: 6 cable-only runs in a row decayed 0.330 → 0.130;
  two speaker runs brought it back to ~0.22–0.25
- it **vanished immediately after the mic was opened once in exclusive mode**
  (which restarts that chain), and the ~250 ms of extra mic latency vanished
  at the same moment; it stayed gone in all 5 shared-mode runs after that

Which component did it is not proven, and it may drift back over time.

## 6. Would STT re-transcribe the leak?

`transcribe_captures.py`, faster-whisper `base` int8 on CPU:

| Capture | VAD on | VAD off |
|---|---|---|
| reference clip | 100 % | 100 % |
| quiet room | no text | no text |
| **Path A leak (before reset)** | **47 %** — "box jumps over the lazy dog. Phase zero and go test. RR777." | **60 %** |
| Path B leak, 23 % volume | no text | no text |
| **Path B leak, 11 % volume, +12.9 dB over room** | no text | **hallucination** — "As soon as the rain is formed, it's time for the decorations." |
| Path A after reset (clean) | no text | no text |
| CABLE Output | 100 % | 100 % |

So the echo loop is real in both forms: a leak can come back as recognisable
re-transcribed speech, or as a fluent hallucinated sentence nobody said. Both
would be translated and spoken into the call.

Performance: `base` ran at RTF 0.16–0.36 on clean audio (3–6× faster than
real time), but **1.2–1.7 on echo-only captures with VAD off** — Whisper
retries hard on garbage. VAD gating matters for CPU as well as correctness.

---

## What this means for Phase 2

1. **Outgoing voice path works.** VB-Cable carries our audio bit-exact into
   what call apps read. No plan change needed.
2. **Feed the cable from a callback, on one persistent stream** opened at
   session start and fed silence when idle, with a 22–60 ms buffer. That moves
   the stream-open slip into silence and removes nearly all mid-stream slips.
   Expect an occasional ~10 ms tick on loaded machines; confirm audibility
   through a real Zoom call in Phase 2.
3. **Never let our own generated audio reach outgoing STT.** Gate the
   outgoing (mic) STT while any translated TTS is playing, in either
   direction, and hold the gate at least ~600 ms after it stops (worst
   observed arrival ~550 ms). Keep VAD on. This is PRD §22.3 as a hard
   requirement, not a nice-to-have.
4. **Do not trust the OS/driver mic processing on the real mic.** On this
   laptop it added ~250 ms of latency and injected cable audio into the mic.
   Evaluate capturing the real mic with processing bypassed (WASAPI RAW mode,
   or exclusive mode — viable because call apps read CABLE Output, not the
   real mic) and doing echo control ourselves; we hold the exact TTS signal,
   so we have a perfect reference. Trade-off to measure: bypassing also drops
   noise suppression/beamforming that may help Whisper.
5. **Recommend headphones**, and make the PRD §8 "Audio Test" screen run this
   sweep check at setup — it detects both echo routes in ~20 s.
6. Latency budget contributions measured so far: cable ~80–100 ms
   (first sample), plus the output buffer in steady state.
