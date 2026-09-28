# Cutting latency, and a measurement that was wrong

Measured 2026-09-28/29. Same rig as [RESULTS-two-way.md](RESULTS-two-way.md).

## First: every audible-latency figure before this was inflated

`PersistentOut.write()` returned the queue depth **after** appending the new
clip, so the number called "already queued ahead of this clip" actually included
the clip's own duration - about 3 s of French. Every "audible latency" in the
earlier rounds was overstated by roughly one sentence.

Corrected, the cable wait is **0 ms median** in every run. The cable was never
backed up; the queue-growth story in the previous results was an artefact of my
own metric. `write()` now returns `(wait, total)` - the wait for the latency
measurement, the total for the echo gate, which does need the clip included -
and captions carry `wait_s` and `spoken_seconds` so the sum is not a guess.

So audible latency is, in practice, pipeline latency.

## The four changes

### a. The gate tail: 0.6 s to 0.15 s

`GATE_TAIL_S` was 0.6 s on the strength of Phase 0's 114-450 ms figure. That
figure is the **speaker-to-microphone acoustic** path. The loopback is not that
path - it takes the system mix digitally, so its lag is buffer latency.

Measured: a 1.000 s tone played to the speakers came back on the loopback as
1.060 s. Three trials, identical.

```
trial 0: tone present 1.030s to 2.090s   tail beyond the tone:  60 ms
trial 1: tone present 1.030s to 2.090s   tail beyond the tone:  60 ms
trial 2: tone present 1.030s to 2.090s   tail beyond the tone:  60 ms
```

**60 ms, not 600.** The other 540 ms was the far end's speech being discarded
every time we spoke. 0.15 s is 2.5x the measured tail. The microphone tail stays
at 0.3 s, because that one really does cross a room - it is now the longer of the
two, which is the right way round and was not before.

Effect: incoming captions went from 12-13 to 16-21 per run.

### b. Speaking rate: 1.1x, 1.2x when clips are queued, capped 1.25x

Piper `length_scale`, inverted. Synthesis turned out to be **nondeterministic** -
the same sentence at the same setting came back between 4.145 s and 4.528 s - so
single measurements were useless and this needed repeats:

| speed | length_scale | three syntheses (s) | mean |
|---|---|---|---|
| 1.00x | 1.000 | 4.145 / 4.342 / 4.528 | 4.338 |
| 1.05x | 0.952 | 4.226 / 4.029 / 4.087 | 4.114 |
| 1.10x | 0.909 | 4.191 / 3.994 / 4.180 | 4.122 |
| 1.15x | 0.870 | 4.087 / 3.727 / 3.796 | 3.870 |
| 1.20x | 0.833 | 3.831 / 3.750 / 3.773 | 3.785 |
| 1.25x | 0.800 | 3.715 / 3.750 / 3.646 | 3.704 |

Monotonic in the mean: 1.1x is about -5%, 1.25x about -15%. Whisper's word
accuracy on the sped-up French went 97.3% at 1.0x to 94-95% at every faster
setting - a step, not a slope, and it does not worsen from 1.2x to 1.4x. That is
a machine proxy for intelligibility, not a human judgement, and it has not been
checked by a French speaker.

Since the cable wait turned out to be 0, this buys much less than it was meant
to: it was aimed at a queue that was not there.

### c. End-of-speech silence: 0.6 s to 0.35 s

Pure latency - the sentence is over and we are waiting to be sure. `MIN_SPEECH_S`
of 1.0 s still stops sub-second fragments reaching the translator, so the risk is
splitting someone who pauses mid-sentence, not the fragment storm that raising
it fixed originally. Segment counts rose rather than fragmenting: outgoing
captions per run went 16-17 to 18-21, and nothing was merged.

### d. Starting synthesis on the first clause - but not translation

The plan was to translate the first clause and start speaking it. Measured
against translating the whole sentence, clause-by-clause translation scored 0.98
median similarity, which sounds fine until you read the misses:

```
EN      First, does the export include historical documents?
whole   Premierement, l'exportation comprend-elle des documents historiques?
pieces   L'exportation comprend-elle des documents historiques?
```

"Premierement" is simply gone. Another sentence shifted register ("nous pouvons"
to "On peut"). And the gain was never going to be large: translation is ~200 ms
of a ~2900 ms pipeline, so the ceiling was a few hundred milliseconds.

So the translation stays whole and the **synthesis** is what streams: the
translated sentence is split at commas, colons and semicolons, and the first clip
is queued while the rest is still being synthesised. Same order of gain, no
fidelity cost, seams only where speech already pauses. 12 clause clips per run.

Effect on pipeline latency: none measurable (2974 ms before, 2981 ms after). What
it did change is how much reached the cable in the recording window - 15 to 18 of
20 - because smaller clips start playing sooner.

## Where the latency actually is

Pipeline median 2.3-3.0 s, and the parts are roughly:

| | |
|---|---|
| waiting to be sure the sentence ended (c) | 350 ms |
| Whisper | 1300-1700 ms |
| Argos | ~200 ms |
| Piper | ~400 ms |
| cable wait | **0 ms** |

Whisper is the cost. Nothing in a-d touches it, which is why the totals moved as
little as they did. Getting well under 3 s on both modes means a faster
transcription path - a smaller model, a quantised one, or not transcribing the
whole utterance from scratch each time - not more trimming around the edges.

## Against the targets

| target | result |
|---|---|
| audible latency median <= 3 s, speakers | **met** - 2808 / 2362 ms |
| audible latency median <= 3 s, headphones | **missed** - 3097 / 3274 ms |
| never drop or merge sentences | **held** - no merges; 20 of 20 sentences produced a caption on headphones |

Headphones is the slower of the two, by about 700 ms, which is the opposite of
what the physics would suggest. It is not the gate: headphones gated 0 blocks in
both runs. It is that headphones mode gets more work through - 20-21 outgoing
captions against 18 - so Whisper is busier, and Whisper is the bottleneck.
