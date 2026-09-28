# Audio wiring: echo, latency and the usage row

Measured 2026-09-28 on the dev laptop (i7-10610U, 4c/8t, 7.6 GB).

## What was run

Four minutes of **real human French** — the France 24 recording followed by the
BFM Business one — replayed through the speakers so the WASAPI loopback hears
it the way it hears a call, with **Speak aloud ON**. That last part is the
point: our English voice plays on the same speakers the loopback is capturing,
which is the echo condition.

**This was a replay, not a Zoom call.** The echo path being tested is entirely
local — our own TTS returning through our own capture — and a call app adds a
network hop rather than a new path. Confirmation inside an actual meeting still
needs a second device; see the end of this file.

## Echo: our own voice was not re-captured

| | |
|---|---|
| blocks of our own TTS dropped by the gate | **1,100** |
| captions that echo our own previous output | **0** |
| queue overflow | 74 blocks |

The gate is not idle: 1,100 blocks is about 110 seconds of audio suppressed
because our own voice was playing when it was captured. **The echo path is
real; the gate is what stops it reaching the transcriber.**

Detection method, since "no echo" is easy to claim: our TTS is English and
Whisper was pinned to French, so our own voice returning would surface as a
caption whose *source* text is really our previous *output*. Every caption was
compared against the three before it by word overlap, with a 50% threshold.
Nothing crossed it — the highest was far below.

## Latency, per segment

Thirteen segments, all spoken aloud. Medians exclude one outlier, explained
below.

| | median | range |
|---|---|---|
| speech end → caption shown | **2.9 s** | 1.6 – 4.8 s |
| — of which transcription | 1.6 s | 1.2 – 3.0 s |
| — of which translation | 0.36 s | 0.13 – 0.74 s |
| caption → voice out | **0.77 s** | 0.25 – 3.2 s |

That puts a typical segment at roughly **3.7 s from the end of their sentence
to our voice**, against the PRD's 1–3 s target (§13) — over it, and honestly so.

### The outlier

Segment 13 of 13 took **51 s to transcribe 11.3 s of audio** (RTF 4.51). Every
other segment ran at RTF 0.13–0.49. It is the last one, closing as the player
was terminated and the worker began shutting down, so CPU contention at
teardown is the likely cause — but that is a guess, and one sample. If it
recurs mid-call it matters a great deal, so it is worth watching rather than
averaging away.

Model loading is paid once at startup and is not in these figures: Whisper
2.5 s, Piper 2.7 s, Argos 11.6 s.

## The usage row

```
session_seconds    311.372      <- conversation time, what the customer sees
billable_seconds    99.2        <- audio actually processed, internal only
utterances_in       13
direction          incoming     source fr -> target en
estimated_cost      0.0         processing_mode  local
```

311 s against 99 s of processed audio: the same 3:1 shape ADR 0005 was written
around, on a real run.

## Pause, measured separately

| | |
|---|---|
| captions in the 35 s before pausing | 2 |
| captions in the 40 s **paused** | **0** |
| captions in the 38 s after resuming | 4 |
| usage row | `session_seconds 105.9` against ~154 s of wall clock |

The paused time is excluded from the billed conversation time, which was the
condition ADR 0004 set for calling Pause real.

## Still needs a person at the machine

- **A Zoom meeting with a second device joined**, Zoom's microphone set to
  CABLE Output, speakers at a normal call level. That confirms the far end
  hears the translated voice and that a call app's own echo cancellation does
  not interfere with ours.
- **A real French speaker**, rather than a replay, to confirm transcription
  quality on live speech rather than broadcast audio.
