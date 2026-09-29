# Can a different transcription model get us to 2 s?

Measured 2026-09-29. Bounded experiment: three candidates, offline benchmark
first, then the full two-way harness for anything that survived it.

**Result: nothing wins. The current model stays.**

## The candidates, and one that was already in place

| | |
|---|---|
| (a) faster-whisper `small` int8 | measured, rejected |
| (b) `base` int8 with `beam_size 1` | **already what we run** - no change available |
| (c) distil-whisper, French checkpoint | measured, rejected |

(b) is worth stating plainly: `stt.py` has passed `beam_size=1` since the model
was introduced. There was nothing to try.

## Offline, per utterance

Per utterance rather than per file, because that is how the pipeline calls it -
the audio is cut into sentences and each is a separate Whisper call, so timing a
105 s file in one go would measure something we never do. 21 utterances, 59 s of
speech, cut from the microphone file at the same 0.35 s silence threshold.

| | STT median | total | RTF | word accuracy |
|---|---|---|---|---|
| `base` int8 (current) | **1163 ms** | 25.1 s | **0.43** | 100.0% |
| `small` int8 | 4075 ms | 86.5 s | 1.47 | 98.9% |

`small` is 3.5x slower and **RTF 1.47 means it cannot keep up with real time** -
it would put back the backlog that moving transcription off the audio loop
removed.

**The accuracy column flatters `base` and should not be leaned on.** The
reference text was reconstructed from a previous `base` run, so `base` scores
100% by construction. It is the same reference for both models, which makes the
comparison directionally fair, but the honest reading is "no accuracy gain worth
having", not "`small` is 1.1 points worse". The decision rests on the speed
column, which needs no reference at all.

## (a) `small` on the real harness

Run anyway, twice, headphones mode - a prediction from an offline benchmark is
not a result.

```
                                  base A     base B    small S1   small S2
  of 20 sentences, ON THE CABLE       20         20          16         15
  ECHO captions                        0          0           0          0
  outgoing captions emitted           21         20          20         21
  incoming captions                   16         17          16         14
  queue overflow (blocks)              0          0           0          0
  audible latency median ms         3097       3274        6464       5806
  RTF median                        0.65       0.62        1.79       1.65
```

Against the acceptance bar - closest to 2 s, not below 19/20, not more than 2
points of accuracy - `small` fails two of the three: **15-16 of 20** against a
floor of 19, and **roughly double the latency**. Rejected.

## (c) distil-whisper, French

A French checkpoint does exist, in several distillations, including CTranslate2
conversions ready for faster-whisper: `bofenghuang/whisper-large-v3-french-distil-dec2`
through `-dec16`, and `Kelno/whisper-large-v3-french-distil-dec16-ct2`.

Two problems, one fatal before any measurement:

**It is French only.** The model card declares `language: fr`. Our pipeline runs
**one** model for both directions - French in, English out - and the English side
would have nothing to transcribe with. A second resident model is exactly what
`stt.py` refuses to do on a machine with 175-585 MB free.

Measured anyway, on three 4-second clips of real French:

| | load | STT for 12 s of audio | RTF |
|---|---|---|---|
| `base` int8 (current) | 1.6 s | 3.4 s | **0.28** |
| french distil dec16 ct2 | 212 s | 62.6 s | **5.22** |

**18.6x slower than what we run.** These are distillations of `large-v3`: fewer
decoder layers, but the same very large encoder, and on four CPU cores the
encoder is the bill.

It is worth recording that it transcribed *better*:

```
base    le caractère s'accrocent de la vie.
distil  Dieu ! Le caractère sacro-saint de la vie.
```

That is a real quality gap on real French, and it is the argument for the PRD's
Auto-mode routing rather than for a local model swap. Unusable here at RTF 5.22.

## Verdict

Keep `base` int8, `beam_size=1`. Nothing tested beats it on the number that
matters, and the one thing that transcribes French better costs 18x the compute
and cannot do English at all.

**Where the 3 s actually goes**, unchanged from
[RESULTS-latency.md](RESULTS-latency.md): Whisper is 1.3-1.7 s of a ~2.9 s
pipeline, the cable wait is 0 ms, and the remaining trims are small. Getting
under 2 s on this hardware is not a model-selection problem - every model that is
more accurate is slower, and the only faster one (`tiny`) trades away accuracy
this product cannot spare. It needs either different hardware or the PRD's
cloud routing for weak devices.
