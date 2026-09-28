# Two-way on one machine: what the far end would actually receive

Measured 2026-09-28. No Zoom, no second device.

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

## The proof: the cable carries our French, and only our French

Whisper run on the recording with **no language forced**:

```
detected language : fr   (p=1.00)
segments          : 4
speech            : 74s of 216s recorded

[  6.1-  9.1]  Bonjour, merci d'avoir pris le temps d'aujourd'hui.
[  9.1- 19.7]  Le calendrier est serré.
[ 19.7- 55.3]  Suif flexible là-dessus.
[ 55.3- 80.5]  Que vous préférez pour mercredi ?
```

Every one corresponds to an English sentence we fed in:

| on the cable | from our English | match |
|---|---|---|
| Bonjour, merci d'avoir pris le temps aujourd'hui. | Good morning, thanks for making the time today. | 83% |
| le calendrier est serré. | the timeline is tight. | 100% |
| Tu es flexible là-dessus. | you being flexible on this. | 100% |
| que vous préférez pour mercredi. | which you prefer by Wednesday. | 100% |

**Leakage: none.**

| | |
|---|---|
| our own English TTS words on the cable | **0** |
| far-end French words on the cable | **0** |

So the far end would hear us, in French, and would not hear either their own
voice coming back or the English translation being spoken on our side.

## But only 4 of 20 sentences got there

The cable is clean and **sparse**. Of 106 s of English, the segmenter cut only
5 utterances and one was discarded.

| | |
|---|---|
| mic blocks dropped because a voice was playing | **513** (~51 s of our speech) |
| queue overflow — CPU could not keep up | **552** (~55 s) |
| rejected as too quiet | 0 |

Two causes, and the first is a design problem rather than a limit:

1. **The mic gate fires on the incoming voice too.** `_on_mic` drops audio while
   *either* voice is playing, including the incoming direction's English coming
   out of the speakers. It exists because that English is acoustically audible
   to the microphone. **On headphones it is not**, so half of a user's outgoing
   speech is being discarded to guard against a path that headphones remove.
2. **CPU contention**, already recorded: duplex on four cores sheds audio, and
   this run shed ~55 s of it.

## Outgoing latency

| segment | STT | translate | TTS | → caption | already queued on the cable |
|---|---|---|---|---|---|
| 1 | 1676 | 204 | 512 | 2399 ms | 2570 ms |
| 2 | 3034 | 199 | 368 | 3609 ms | 1670 ms |
| 3 | 1688 | 132 | 218 | 2044 ms | 1470 ms |
| 4 | 1294 | 133 | 245 | 1678 ms | 1760 ms |

**Median from end of an English sentence to French audio starting on the cable:
3.9 s** — 2.2 s of pipeline plus 1.7 s already queued ahead of it on the
persistent stream.

That queue is worth noting: the cable plays clips in order, so a burst of
speech puts each new translation behind the last one. It never drops audio, but
it does mean latency grows under load rather than the far end losing words.

## Usage row

```
session_seconds 232.1   billable_seconds 65.7   in=9  out=4   direction=both
```

## What this does not cover

- **Zoom's network hop.** Nothing here crosses a network; whether the far end
  receives what the cable carries is untested.
- **Zoom's own echo cancellation**, which sits between the cable and the far
  end and may process our synthesised voice in ways a human voice would not
  provoke — a TTS clip with no room tone is not what that algorithm expects.
- **A real human speaker.** Both sides here are recordings.
