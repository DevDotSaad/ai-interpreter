# Full duplex: both directions at once

Measured 2026-09-25 on the dev laptop (i7-10610U, 4c/8t, 7.6 GB, 175–585 MB free).

## How it was fed

Both sides got real audio, identical across runs:

- **incoming** — the 120 s France 24 recording replayed through the speakers, so
  the WASAPI loopback hears it exactly as it would hear a call;
- **outgoing** — 100 s of English played into **CABLE Input**, with the worker's
  microphone pointed at **CABLE Output**. The room microphone cannot be used for
  this: Windows' capture-side echo cancellation removes anything coming from our
  own speakers (measured — Silero scored 0 of 312 frames as speech).

In the duplex runs the outgoing voice still went to the real cable, so our own
French came straight back round to that same microphone. That is deliberate: it
is the case the outgoing gate exists for, and nothing else exercises it.

| | A: incoming | B: outgoing | C: both (run 1 / run 2) |
|---|---|---|---|
| exit code | 0 | 0 | 0 / 0 |
| **peak RSS** | 906 MB | 885 MB | **952 / 863 MB** |
| RSS when listening | 717 MB | 772 MB | 788 MB |
| captions incoming | 6 | — | 7 / 7 |
| captions outgoing | — | **11** | **6 / 6** |
| median STT | 1748 ms | 1722 ms | 2063 ms |
| median end-to-end | 3412 ms | 2407 ms | 3059 ms |
| echo drops, system side | 438 | 0 | 432 / 372 |
| echo drops, mic side | 0 | 607 | 619 / 454 |
| **queue overflow blocks** | 47 | 0 | **276 / 633** |

## What this says

**Memory is not the constraint, and the prediction that it would be was wrong.**
Duplex peaked at 952 and 863 MB against 906 and 885 MB for the single
directions — inside the run-to-run variance already measured on identical code
(665–931 MB). It costs almost nothing because one Whisper model serves both
directions, with the language passed per utterance; duplex only adds a second
Piper voice (~63 MB) and a second segmenter.

**CPU is the constraint.** Queue overflow rose from 0–47 blocks to 276–633, or
roughly 27–63 seconds of audio shed out of 100. The visible cost is content:
the same English that produced **11 outgoing captions alone produced 6 in
duplex**, so about half the outgoing utterances are lost when both directions
compete for four cores. Incoming held up (6 → 7), which fits — it wins the race
because its utterances are longer and arrive less often.

**Both echo gates work.** The system-side gate dropped 372–438 blocks of our own
English coming back through the loopback; the mic-side gate dropped 454–619
blocks of our own French coming back round the cable. Nothing looped, and no run
translated its own output.

## What this does not cover

- **The acoustic leg of duplex is untested.** With a real microphone, the
  incoming direction's English plays on the speakers and the mic hears it
  through the air. The gate checks for it (`_on_mic` tests both speakers), but
  this rig cannot reproduce it — the digital microphone never hears the
  speakers, and the real one has echo cancellation removing exactly that signal.
  Windows' AEC works in our favour there, but it is unverified.
- **A real call.** Phase 0 proved Google Meet accepts CABLE Output as a
  microphone and this proves French audio arrives there, but the two have not
  been joined with someone on the far end.
