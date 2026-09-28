# Two-way on one machine: what the far end would actually receive

Measured 2026-09-28. No Zoom, no second device. Five runs: one before the fixes
below, two on speakers, two on headphones.

## The rig, and why it is built this way

| | |
|---|---|
| far end | 3 min of real French played to the **speakers**, captured by the WASAPI loopback |
| our side | 2 min of synthesised English (20 sentences, 2.4 s gaps) fed in as the **microphone** |
| proof | **CABLE Output** recorded for the whole run — byte for byte what Zoom sends as its microphone |

Our side is a file, not a device, and that took two failed approaches to
establish:

- **The real microphone cannot hear our own speakers.** Windows' capture-side
  echo cancellation removes it — measured earlier at 0 of 312 frames scored as
  speech by Silero.
- **The virtual cable cannot carry it either.** "CABLE In 16ch" looked like a
  second independent path; it is the same cable. Probed with a control that had
  to show signal first, because an empty recording reads as silence and would
  have proved the opposite: audio into CABLE Input arrived at CABLE Output at
  −13.4 dBFS (rig works), and audio into CABLE In 16ch arrived at −12.7 dBFS
  (same cable). Feeding our English in there would have polluted the very
  recording the test exists to inspect.

Hence `--mic-file`: a WAV standing in for the microphone, paced to wall clock so
the timestamps carry the gaps a device would have given them.

## The three fixes measured here

1. **Transcription no longer runs on the audio loop.** A Whisper call takes
   1.2–4 s on this machine, and for all of it the loop was not draining the
   capture queue — which is how 552 blocks of somebody's speech were discarded.
   Transcription now runs on a dedicated worker thread fed by a queue; the
   capture queue holds 600 blocks (60 s) instead of 50, and depth ≥ 4 emits a
   `behind` status rather than dropping audio. Whisper also gets
   `cpu_threads = cpu_count − 1` instead of the default.
2. **An "I'm on headphones" setting** (overlay checkbox, persisted, default
   off; `--headphones` on the worker). When off, the microphone is still gated
   while the incoming English plays through the speakers, but with a 0.3 s tail
   instead of 0.6 s.
3. **The microphone is no longer gated against the cable.** Our French goes to
   the cable, which is a digital path to the call app and is not in the room, so
   a real microphone cannot hear it. That guard was costing real speech to
   prevent a loop that cannot happen. It now applies only when the monitor is
   on, which is the one case where our French is genuinely audible.

## What reached the cable

Counted by transcribing the proof recording independently and aligning it
against what the run logged sending. Alignment is ordered with a similarity
ratio, not substring search: the same `base` model mis-hears its own synthesised
French often enough ("Jean-Vérée, le calendrier" for "J'enverrai le calendrier
révisé") that a substring test understates what arrived.

| | BEFORE | speakers r1 | speakers r2 | headphones r1 | headphones r2 |
|---|---|---|---|---|---|
| **of 20 sentences, verified on the cable** | **4** | **15** | **11** | **20** | **20** |
| translations sent | 5 | 17 | 11 | 20 | 20 |
| incoming captions | 9 | 13 | 11 | 13 | 12 |
| queue overflow (blocks) | **552** | 0 | 0 | 0 | 0 |
| mic blocks dropped by the guard | 513 | 138 | 328 | **0** | **0** |
| system blocks dropped (echo gate) | 785 | 343 | — | 728 | 728 |
| `behind` warnings | 0 | 26 | 0 | 0 | 0 |

Against the targets set for this round:

| target | result |
|---|---|
| ≥ 18 of 20 with headphones | **met — 20/20, twice** |
| ≥ 12 of 20 with speakers | **not reliably met — 15, then 11** |
| outgoing latency median < 3 s | **not met — 5.2 s to audible** (1.8 s of it pipeline) |

**Queue overflow is gone**: 552 blocks → 0 in all four runs. No speech is
discarded for being behind any more; the cost is latency, which is what was
asked for.

**Speakers mode straddles its target.** Two identical runs gave 15 and 11. The
variance is timing coincidence: how much of the user's speech happens to fall
while the incoming English is playing differs per run (138 vs 328 blocks
gated), and on speakers that audio genuinely is in the room, so the guard is
correct to fire. 11 of 20 is below target and this should not be called passed.

## Latency

End of an English sentence → French audible on the cable, milliseconds:

| | pipeline (min / median / max) | + waiting on the cable = audible |
|---|---|---|
| BEFORE | 1678 / 2222 / 3609 | 3438 / **4242** / 5279 |
| speakers r1 | 1877 / 5773 / 9617 | 4237 / **9065** / 12867 |
| speakers r2 | — / ~1900 / — | — / **4596** / — |
| headphones | 1545 / **1814** / 5723 | 3805 / **5162** / 9273 |

Two numbers because they fail different things. **The pipeline meets the 3 s
target on headphones (1.8 s median).** The 3.3 s on top is the previous French
sentence still being spoken: the cable plays clips in order, and two sentences
cannot be spoken at once. French also takes longer to say than the English it
came from, so with 20 sentences back to back the queue stays full — 94 s of
French for 106 s of English input. That queue never loses a word, but it does
mean the far end hears us about 5 s late under continuous speech.

RTF across all segments (STT seconds per audio second): BEFORE median 0.64,
headphones 0.42, speakers 0.47 — except speakers r1 at 1.09.

**Unexplained:** speakers r1 spent 4122 ms median on STT for 3.0 s utterances,
while headphones spent 1260 ms for utterances of exactly the same length. Gating
cannot account for a 3.3× difference in identical work, and the repeat run came
in at 1191 ms. Same class as the 51 s STT outlier already in DEFERRED: real,
reproducible only sometimes, cause not isolated.

## Leakage: still none

Both recordings, transcribed with no language forced:

| | speakers | headphones |
|---|---|---|
| detected language | fr (p=0.99) | fr (p=0.99) |
| our own English translations on the cable | 0 | 0 |
| far-end French echoed back | 0 of 13 | 0 of 12 |

One marker word, "documents", matched in the headphones recording. It is the
same word in French and it appears in our own translation ("l'exportation
comprend-elle des documents historiques") — not leakage.

So the far end would hear us, in French, and would hear neither their own voice
coming back nor the English being spoken on our side.

## Usage row

```
headphones  session_seconds 242.8  billable_seconds 152.6  in=12  out=20  direction=both
speakers    session_seconds 269.4  billable_seconds 146.0  in=13  out=17  direction=both
```

## What this does not cover

- **Zoom's network hop.** Nothing here crosses a network; whether the far end
  receives what the cable carries is untested.
- **Zoom's own echo cancellation**, which sits between the cable and the far
  end and may process our synthesised voice in ways a human voice would not
  provoke — a TTS clip with no room tone is not what that algorithm expects.
- **A real human speaker.** Both sides here are recordings.
- **Latency under 3 s.** Not achieved to audible; see above.
