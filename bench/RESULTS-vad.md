# Segmentation: energy floor vs Silero VAD

Measured 2026-09-25 on the dev laptop (i7-10610U, 4c/8t, 7.6 GB).

## What was measured against what

120 seconds of **France 24's live French stream** — real human speech, not
synthesised — recorded once off the WASAPI loopback and then replayed
identically through the speakers for every run, using Phase 0's separate-process
`player.py`. Every configuration therefore heard byte-identical audio.

Input: −25.7 dBFS median, peak −6.5, no silent seconds.

| | A: original | B: capture clock | C: B + Silero |
|---|---|---|---|
| commit | `83152f8` | `09bf5f8` | `578318c` |
| utterances | 38 | 11 | 14 |
| **at the 0.4 s floor** | **37** | **0** | **0** |
| median length | 0.4 s | 12.0 s | **6.9 s** |
| audio captioned | 26.8 s | 119.5 s | 95.5 s |
| captions | 15 | 11 | 14 |
| discarded as degenerate | 10 | 1 | 2 |
| **usable captions** | **5** | **10** | **12** |
| "no speech recognised" | 23 | 0 | 0 |
| median STT | 5798 ms | 2032 ms | 2002 ms |
| peak RSS | 699 MB | 748 MB | 907 MB |
| queue overflow blocks | n/a | 0 | 152 |

Utterance lengths tell the story more plainly than the median does:

```
B:  12.0 12.0 12.0 10.0 12.0 12.0 12.0 12.0 12.0 12.0  1.5
C:   3.1  2.7  8.7  1.6 11.8  3.3  9.2  1.6 10.1 11.8  6.5  6.5  7.3 11.3
```

## A → B: the capture-clock fix

`_last_speech_at` was stamped when audio was **captured**; `tick()` was asked
for the wall clock at **processing** time. The difference between them is not
silence, it is the backlog. Once the consumer fell 0.6 s behind, every loop
iteration saw "0.6 s of silence" and cut a new minimum-length utterance out of
the middle of a sentence — which cost another transcription, which deepened the
backlog. 37 of 38 utterances came out at exactly the 0.4 s floor.

Fragments then degenerated downstream: a one-word source gives an NMT model no
context, so it loops, which is also the longest decode there is.

## B → C: Silero VAD

**Silero does not fix the 12 s ceiling, and the reasoning that led to adopting
it was wrong.** On this same recording:

| speech threshold | % speech | gaps ≥ 0.6 s | implied chunk |
|---|---|---|---|
| 0.30 | 93% | 2 | 40 s |
| 0.50 | 92% | 3 | 30 s |
| 0.70 | 90% | 3 | 30 s |
| 0.90 | 85% | 3 | 30 s |
| 0.95 | 82% | 5 | 20 s |

The energy floor found **four** gaps of 0.6 s or more; Silero finds **three**.
No threshold produces sentence-rate boundaries, because the speaker does not
pause — this clip is France 24's live voice-over interpretation of a UN
address, and a simultaneous interpreter talks continuously. The ceiling is a
property of the material, not of the detector. Any silence-based segmenter
meets the same wall.

What Silero did buy:

- **Better boundaries.** The ceiling cut is placed on the least-speech-like
  frame in the preceding 2 s instead of at exactly `MAX_UTTERANCE_S`, so cuts
  land on a breath rather than mid-word, and the remainder seeds the next
  utterance instead of being discarded. Median utterance dropped 12.0 s → 6.9 s
  and usable captions rose 10 → 12.
- **Robustness the floor could not have.** The floor is relative and blind to
  content: a constant-level tone or a music bed reads as speech, and because
  loopback capture is post-volume it needed an absolute backstop to stop the
  threshold drifting above the very speech it was meant to find. Neither
  failure applies to a model that classifies what the sound *is*.

Cost: Silero runs at RTF 0.003 offline, but in the streaming path it is called
every 8 frames with 16 warm-up frames replayed for state, so roughly 3× that.

## What these numbers do not establish

- **Memory.** Peak RSS was 699 / 748 / 907 MB across A / B / C, and two runs of
  *identical* B-generation code earlier measured 665 and 931 MB. Run-to-run
  variance is larger than any difference between configurations, so none of
  these peaks is attributable to a code change. The bounded queue is a safety
  property — unbounded growth is now impossible — not a measured memory saving.
- **Queue overflow.** 152 blocks in C looks like a Silero cost, but runs of the
  B-generation code measured 0, 59 and 169 on the same audio. Not attributable.
- **The reported `mkl_malloc` crash did not reproduce** in six runs.
- **Latency is still poor on pause-free audio.** A 6.9 s median utterance means
  a caption arrives about 7 s after the words were spoken. For turn-taking call
  audio — the actual product case — utterances should end on real pauses and
  this should be far better, but that is untested.

## Reproducing

```bash
python services/local-worker/run_worker.py --from fr --to en --no-speak --no-mic
```

The harness that produced the table (record the loopback once, replay it per
run, sample the process tree for RSS) is not committed; it lived in a scratch
directory. Note if rebuilding it: this repo's venv `python.exe` is a ~5 MB
launcher that runs the real interpreter as a **child**, so sampling the pid you
spawned reports a flat 4.9 MB no matter what the worker is doing.
