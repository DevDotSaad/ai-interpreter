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

## Latency — and the "+ waiting on the cable" column was wrong

End of an English sentence → French audible on the cable, milliseconds:

| | pipeline (min / median / max) | ~~+ waiting on the cable = audible~~ |
|---|---|---|
| BEFORE | 1678 / 2222 / 3609 | ~~3438 / 4242 / 5279~~ |
| speakers r1 | 1877 / 5773 / 9617 | ~~4237 / 9065 / 12867~~ |
| speakers r2 | — / ~1900 / — | ~~— / 4596 / —~~ |
| headphones | 1545 / **1814** / 5723 | ~~3805 / 5162 / 9273~~ |

**The struck-through column is not a real measurement.** It added a "queue ahead
of this clip" figure that `PersistentOut.write()` returned *after* appending the
clip — so it already contained that clip's own duration, about 3 s of French. The
pipeline column is sound; the audible column was inflated by roughly a sentence,
and it was reported twice before I questioned it.

Corrected, the cable wait is **0 ms median** in every run. There was no queue and
nothing to attack there. See [RESULTS-latency.md](RESULTS-latency.md) for the fix
and the real figures, which are 2.4–3.3 s and almost entirely Whisper.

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

## Final: both modes, two runs each, echo cancelled rather than gated

The microphone gate is gone as a normal mechanism (see
[RESULTS-aec.md](RESULTS-aec.md)), the output device is detected rather than
configured, and four latency changes are in ([RESULTS-latency.md](RESULTS-latency.md)).

Speakers mode injects a **simulated -20 dB room echo** into the microphone file.
Without it the file is echo-free and deleting the gate would score a perfect run
while proving nothing. -20 dB is far more hostile than this machine's real
-44.5 dB path. Headphones mode injects none, because that is what headphones mean.

```
                                  speakersA  speakersB  headphonesA  headphonesB
  of 20 sentences, ON THE CABLE          18         17           20           20
  ECHO captions (must be 0)               0          0            0            0
  outgoing captions emitted              18         18           21           20
  incoming captions                      18         16           16           17
  queue overflow (blocks)                 0          0            0            0
  mic blocks muted by the gate           11         21            0            0
  endpoint detected                speakers   speakers   headphones   headphones
  AEC ERLE dB                           0.0        0.0          0.1          0.0
  AEC residual echo (gate >0.3)       0.342      0.095        0.004        0.081
  AEC double-talk blocks                311        270          107          210
  AEC reverted blocks                  1529       1595          727         1376
  language on the cable           fr p=0.99  fr p=1.00    fr p=0.99    fr p=0.99
  audible latency median ms            2808       2362         3097         3274
    of which pipeline                   2360       2342         2689         3028
    of which cable wait                    0          0            0            0
  clause clips queued                    12         12           12           12
  RTF median                           0.59       0.48         0.65         0.62
```

### Against the targets

| target | result |
|---|---|
| speakers: >= 18 of 20 on the cable, two consecutive runs | **missed** - 18, then 17 |
| speakers: zero echo captions, two consecutive runs | **met** - 0 and 0 |
| audible latency median <= 3 s, speakers | **met** - 2808 / 2362 ms |
| audible latency median <= 3 s, headphones | **missed** - 3097 / 3274 ms |
| never drop or merge sentences | **held** - no merges anywhere |

Headphones is 20 of 20 in both runs. Speakers is 17-18, and the one that missed
missed by a single sentence.

### Leakage: still none

All four recordings transcribed with no language forced:

| | speakersA | speakersB | headphonesA | headphonesB |
|---|---|---|---|---|
| detected language | fr 0.99 | fr 1.00 | fr 0.99 | fr 0.99 |
| English-only words on the cable | 0 | 0 | 0 | 0 |
| far-end French echoed back | 0/18 | 0/16 | 0/16 | 0/17 |

"English-only" is a word list chosen to exclude words French shares with English -
an earlier check flagged "documents", which appears in our own French translation.

### The recordings

```
test-output/cable_speakersA.wav      test-output/cable_headphonesA.wav
test-output/cable_speakersB.wav      test-output/cable_headphonesB.wav
test-output/cable_speakersnoaec.wav  (the ablation: canceller off)
```

## What this does not cover

- **Zoom's network hop.** Nothing here crosses a network; whether the far end
  receives what the cable carries is untested.
- **Zoom's own echo cancellation**, which sits between the cable and the far
  end and may process our synthesised voice in ways a human voice would not
  provoke — a TTS clip with no room tone is not what that algorithm expects.
- **A real human speaker.** Both sides here are recordings.
- **Latency under 3 s on headphones.** 3097 and 3274 ms; see
  [RESULTS-latency.md](RESULTS-latency.md). Speakers does meet it.
- **A real headset being plugged in.** The output device is now detected, and
  every form factor Core Audio can report is covered by tests, but the physical
  event needs someone at the machine.
- **A real acoustic echo.** Speakers mode's echo is injected into a file. The
  real path was measured separately at -44.5 dB on this machine
  ([RESULTS-aec.md](RESULTS-aec.md)), at 20% system volume, on one Realtek array.

## The clean re-run, 2026-10-03 — and what the language sweep was measuring

The multilanguage sweep reported French at 5.3–7.0 s with `behind` warnings, far
off the 2808 / 3274 ms this document records. Re-run on an idle machine with the
same harness, same audio, same headphones mode:

| | out caps | in caps | outgoing pipeline | outgoing audible | incoming caption | incoming voice | behind | overflow |
|---|---|---|---|---|---|---|---|---|
| run 1 | 20 | 16 | 2417 ms | **2626 ms** | **2555 ms** | **3142 ms** | 2 | 0 |
| run 2 | 21 | 17 | 3295 ms | **3572 ms** | **2664 ms** | **3404 ms** | 43 | 0 |

Median of the two: outgoing audible **3099 ms**, against **3041 ms** for the
original 2808 / 3274 pair. Nothing regressed. **The sweep's figures were load
artefacts** — those runs shared the machine with a cold Next server re-encoding
nine photographs through a WASM fallback encoder, and with the browser
automation that was driving it. Run 2 above shows the same effect in miniature:
43 `behind` warnings against run 1's 2, and a second of latency with it.

No bisect was needed, and no commit is at fault.

## Incoming was never timed before this

`total_after_speech` existed on incoming captions but it was measured *after*
the text had been handed to Piper, so the caption and the voice could not be
told apart. The pipeline now records both points:

- `caption_after_speech` — speech ends to the translation being ready
- `voice_after_speech` — speech ends to the audio reaching the output device

Worth knowing: the incoming caption event is still **emitted** after
synthesis, so in the shipped build the caption appears at `voice_after_speech`,
not at `caption_after_speech`. The 0.7 s between them is available to anyone who
moves the emit above the `speaker.say()` call.
