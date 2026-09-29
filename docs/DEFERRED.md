# Deferred log

Things intentionally postponed, so scope creep stays visible rather than
accidental (PRD §35). Each entry says what was measured, why it is parked, and
what would unpark it.

---

## Speech recognition mis-hears product names and digits

- **Logged:** 2026-09-24 · **Acronyms: resolved 2026-09-25.** Digits: still open.

### Settled: this is not a synthetic-voice artifact, and the glossary fixes it

Tested on 120 s of **real human French** — a BFM Business economics segment,
recorded off the loopback exactly like the France 24 clip — against the Piper
clips as a known-truth control.

The acronym failure reproduces on human speech: Whisper `base` rendered **BCE**
(a very common French acronym, in context-rich audio) as "**BSU**" in 2 of 5
occurrences. So "A double VOS" was never mainly about Piper's voice.

Seeding Whisper's `initial_prompt` with the glossary fixes it:

| | without prompt | with glossary prompt |
|---|---|---|
| real French (BCE ×5) | `BSU, BSU, BCE, BCE, BCE` | **`BCE ×5`** |
| synthetic (AWS) | "A double VSDI" | **"AWS"** |

This shipped as `--glossary` on the worker and the "Names" field in the
overlay, which feeds both Whisper's prompt *and* the existing name masking
through translation. In a live overlay run, all four spoken BCEs came through
correctly.

Caveat measured, not assumed: the prompt is weaker on short streaming chunks
than on a whole file. An earlier live run still produced "BSU" twice, because
each utterance is transcribed separately with less surrounding context.

### Still open: long digit strings

An 11-digit phone number was wrong in `base` *and* in `small`, and is unstable
across runs of the same clip — the same audio produced `0301,234,577`,
`03001,234,567` (correct) and `03012134567` on three runs. The glossary prompt
does not help and in one run made it worse. Short numbers are fine: `2`, `3,3`
and `2022` agreed between `base` and `small` on the real clip, and "2%" and
"3-3" came through the live pipeline intact.

Treat spoken phone numbers and account numbers as unreliable. Digit repair
cannot help, because it corrects what *translation* damages and this is wrong
before translation sees it.

- **Status of the original entry below:** superseded in part, kept for the
  measurements.

Whisper `base` — the model this hardware can run in real time — mis-hears
exactly the things PRD §29 makes a benchmark requirement:

| Spoken (French) | Whisper heard |
|---|---|
| "…poussé sur **AWS** d'ici **vendredi**" | "…sur **A double VOS** d'ici **entre 10**" |
| "…est le **0300 1234567**" | "…**L0301,234,577**" |

**This is not the translation problem, and the existing fixes cannot touch it.**
Digit repair and glossary masking correct what *translation* corrupts; here the
source text is already wrong before translation begins.

**Why it is parked:** `small` was measured and rejected — **RTF 1.3–1.6** on
this CPU, slower than real time, so unusable live, and it was no better on the
business sentence (it produced "A double vase" instead). There is no larger
model this machine can run in real time.

**What would unpark it:**
- real-voice French audio, since the failing clips are Piper-synthesised and a
  synthetic voice spelling "AWS" as French letters is an unusually hard input;
- hardware that runs `small` or `medium` under RTF 1.0;
- a post-STT correction pass — the glossary already knows the product names, so
  fuzzy-matching "A double VOS" back to "AWS" is plausible but unproven;
- `initial_prompt` seeded with the glossary, which biases Whisper's vocabulary
  and costs nothing at inference. Worth trying first.

---

## Memory ceiling under sustained load

- **Logged:** 2026-09-25 · **Status:** cause not fully isolated, may resurface under different load

A live 2-minute run died with `RuntimeError: mkl_malloc: failed to allocate
memory`. It has **not reproduced since** — six replays of the same 120 s
recording, across three code generations, all exited 0.

What was established: the capture queue is now bounded and sheds its oldest
block, so unbounded growth is structurally impossible. What was *not*
established is that the queue caused the crash. Peak RSS measured 665–931 MB
across runs of identical code, which is a wider spread than any difference
between configurations, so the queue bound bought a safety property rather than
a measured saving. Memory curves are sawtooth, not monotonic, which rules out a
leak and points at allocation churn in CTranslate2/MKL against the 175–585 MB
this machine has free.

**What would unpark it:** a reproduction. If it returns, the things to capture
are RSS at the moment of failure and which allocation failed — and note that
this venv's `python.exe` is a launcher, so the real interpreter is a *child*
process and must be sampled as a tree.

---

## Segmentation on pause-free audio

- **Logged:** 2026-09-25 · **Status:** understood and measured, not solved

Continuous speech with no pauses is cut at `MAX_UTTERANCE_S`, so a caption can
arrive ~7 s (median) after the words were spoken. This is not a VAD-accuracy
problem: on the same recording Silero finds three gaps of 0.6 s or more where
the energy floor found four, and at a 0.95 threshold the audio is still 82%
speech. The speaker genuinely does not pause. See
[../bench/RESULTS-vad.md](../bench/RESULTS-vad.md).

Note the test material is a hard case — a simultaneous interpreter on a live
news stream — and not the product's actual case, which is turn-taking call
audio with real gaps.

**What would unpark it:** measuring on real call audio first, to see whether
this matters at all there. If it does, segmenting on *text* rather than silence
(transcribe a longer window, split into sentences, translate per sentence) is
the approach that does not depend on the speaker pausing.

---

## No installer to download

- **Logged:** 2026-09-28 · **Status:** blocked on a published build

`/download` offers "Download for Windows" and there is nothing behind it. The
button is disabled and says "Installer available at launch" rather than 404ing,
and the dashboard's version links to `/download` instead of to a file.

The overlay builds and runs from source, but nothing packages it: no installer,
no code signing, no update feed, no hosted artefact. macOS is a stated non-goal
for the MVP (PRD §6.2) and is shown as coming rather than as a dead link.

**What would unpark it:** an Electron build pipeline producing a signed Windows
installer, somewhere to host it, and a version endpoint the page can read so
the number on `/download` is not hand-edited.

---

## Zoom checklist for launch

- **Logged:** 2026-09-28 · **Status:** needs a second device; everything local is measured

One line, to be run in a real meeting before launch: **join from a second
device, set Zoom's microphone to CABLE Output, speak both ways for two minutes,
and confirm the far end hears the translated voice and does not hear their own
words returned to them.**

Everything on this side is already measured
([../bench/RESULTS-two-way.md](../bench/RESULTS-two-way.md)): the cable carries
our French at p=1.00 with zero leakage of either the far end's audio or our own
English. What is untested is the network hop and Zoom's own echo cancellation,
which sits between the cable and the far end and may treat a synthesised voice
with no room tone differently from a human one.

---

## Full duplex gates the microphone against a path headphones remove

- **Logged:** 2026-09-28 · **Status:** RESOLVED 2026-09-29, and the setting is gone

The guard dropped 513 microphone blocks - about half of what the user said. It was
first fixed with an "I'm on headphones" checkbox. That checkbox has since been
**removed**: a product that needs a setting ticked before a demo on a big screen
with speakers works is not finished.

What replaced it:

- **The output device is detected.** `interpreter/endpoint.py` reads
  `PKEY_AudioEndpoint_FormFactor` from Core Audio. Headphones and Headset mean the
  sound is on someone's head; Speakers, LineLevel, SPDIF and HDMI mean it is in
  the room. Unknown maps to speakers, because guessing the other way disables a
  safety guard on an unknown machine. Shown in the strip as text, with no control.
- **The echo is cancelled, not gated.** `interpreter/aec.py`, a 512 ms partitioned
  block frequency-domain adaptive filter, using the audio we synthesised as an
  exact reference. The gate survives only for a measured failure: residual echo
  above 0.3.

Speakers mode went from 11-15 of 20 sentences to 17-18, with microphone blocks
muted falling from 138-328 to 11-21, and zero echo captions throughout. See
[../bench/RESULTS-aec.md](../bench/RESULTS-aec.md).

---

## Echo cancellation does not actually cancel under continuous double talk

- **Logged:** 2026-09-29 · **Status:** measured, works but not by the intended mechanism

In the duplex runs the filter reports **0.0 dB ERLE** and reverts 700-1600 blocks.
It is not subtracting the echo out. Under near-continuous double talk it correctly
refuses to adapt - adapting on the user's voice is how an AEC starts chewing holes
in the speech it exists to protect - and the safety net returns the microphone
audio untouched whenever subtracting would make a block louder.

What it contributes in that scenario is the *measurement*: residual echo comes out
at 0.004-0.342, which is what keeps the gate shut. The ablation is clear - turn
the canceller off and the gate has no evidence, fires on every playing block, and
the run drops to 12 of 20 with 242 blocks muted. The filter does cancel properly
when the echo is alone: 39 dB in the unit test.

So the result is right and the reason is not the one the design assumed. The
injected echo sits ~20 dB under the user's own voice, which is where it stops
mattering.

**What would unpark it:** a machine whose driver does *not* pre-cancel, where the
echo arrives loud enough to need real subtraction. This one suppresses by 44.5 dB
before we see anything, so it cannot exercise the filter honestly.

---

## Outgoing on speakers is 17-18 of 20, not 18 in both runs

- **Logged:** 2026-09-29 · **Status:** measured, one sentence short

Target was >= 18 of 20 on the cable in two consecutive runs. Got 18, then 17.
Every caption emitted reached the cable, so this is segmentation, not the gate -
the gate muted only 11 and 21 blocks. Headphones gets 20 of 20 in both runs.

**What would unpark it:** whatever splits or loses the remaining two or three
utterances on the microphone path. Worth comparing the outgoing segmenter's
decisions directly against the known sentence boundaries of the input WAV, which
is possible because our side of this test is a file.

---

## A faster transcription model does not exist for this machine

- **Logged:** 2026-09-29 · **Status:** measured, closed

Tested against the 2 s target: `small` int8, `base` with `beam_size 1`, and a
French distil-whisper checkpoint. Nothing beat what we run.

- `small` int8: RTF 1.47 against 0.43, and 15-16 of 20 sentences on the cable
  against 20. Cannot keep up with real time.
- `base` + `beam_size 1`: **already the configuration**; there was nothing to
  change.
- French distil (`large-v3` distillations, several exist in CTranslate2 form):
  RTF 5.22 against 0.28, and `language: fr` only, so it cannot serve the English
  direction that the same model has to transcribe.

Whisper is 1.3-1.7 s of a ~2.9 s pipeline and the cable wait is 0 ms, so the
remaining latency is transcription and nothing else. Every model tested that is
more accurate is slower; the only faster one is `tiny`, which trades away
accuracy this product cannot spare.

Worth recording: the French distil model transcribed real French visibly better
than `base` ("Le caractère sacro-saint de la vie" against "le caractère
s'accrocent de la vie"). That is an argument for the PRD's Auto-mode cloud
routing on weak devices (SS18-19), not for a local swap.

**What would unpark it:** hardware with more than four cores, or the cloud
routing path. See [../bench/RESULTS-whisper-models.md](../bench/RESULTS-whisper-models.md).

---

## Audible latency on headphones is 3.1-3.3 s, target was 3 s

- **Logged:** 2026-09-29 · **Status:** measured, bottleneck identified

Speakers meets it (2808 and 2362 ms). Headphones does not (3097 and 3274 ms), and
it is the slower mode because it gets *more* through - 20-21 outgoing captions
against 18 - so Whisper is busier.

Whisper is the whole story: 1300-1700 ms of a ~2900 ms pipeline. The four changes
that were made - gate tail, speaking rate, silence threshold, clause streaming -
trim the edges, and the edges are all that is left to trim. The cable wait is
0 ms.

**What would unpark it:** a faster transcription path. A smaller or more heavily
quantised model, or not re-transcribing the whole utterance from scratch each
time. See [../bench/RESULTS-latency.md](../bench/RESULTS-latency.md).

---

## "Outgoing latency is about 5 s to audible" was a measurement error

- **Logged:** 2026-09-28 · **Status:** WITHDRAWN 2026-09-29

This entry said the far end heard us about 5 s late, of which 3.3 s was waiting
for the previous French sentence to finish, and concluded that the cable queue was
the thing to attack.

**The queue was not there.** `PersistentOut.write()` returned the queue depth
*after* appending the new clip, so the number treated as "already queued ahead of
this clip" included the clip's own duration - about 3 s of French. Corrected, the
cable wait is **0 ms median** in every run since.

Nothing was wrong with the pipeline; the metric was wrong, and it had been
reported twice before anyone questioned it. `write()` now returns `(wait, total)`
and captions carry `wait_s` and `spoken_seconds` so the sum cannot be fudged.

The real figure is 2.4-3.3 s, it is almost entirely Whisper, and it is tracked in
"Audible latency on headphones is 3.1-3.3 s" above.

---

## Transcription occasionally takes far longer than the audio

- **Logged:** 2026-09-28 · **Status:** seen twice, cause not isolated

In a four-minute run, the last of thirteen segments took 51 s to transcribe
11.3 s of audio - RTF 4.51, against 0.13-0.49 for every other segment in the
same run. It closed as the audio source was terminated and the worker began
shutting down, so contention at teardown is the likely cause, but that is a
guess from one sample.

It matters because mid-call it would look like the app had stopped working.
It no longer costs audio: the capture queue holds 60 s and transcription is off
the audio loop, so falling behind adds latency instead of shedding speech.

Seen again on 2026-09-28, smaller: one two-way run spent 4122 ms median on
STT for 3.0 s utterances while an otherwise identical run spent 1191 ms on
utterances of exactly the same length. Whatever this is, it is not the
teardown contention guessed at above, and it costs latency rather than audio
now that the capture queue holds 60 s.

**What would unpark it:** seeing it again with timing around the Whisper call
itself, or a long run that never reproduces it. See
[../bench/RESULTS-audio-wiring.md](../bench/RESULTS-audio-wiring.md).

---

## Full duplex sheds audio when the CPU falls behind

- **Logged:** 2026-09-25 · **Status:** RESOLVED 2026-09-28

Running both directions at once on this four-core laptop was shedding 276-633
blocks - 27-63 s of audio out of 100 - and a two-way run lost 552. The cause was
not the core count. **Transcription was running on the audio loop**, so for the
1.2-4 s of every Whisper call nothing was draining the capture queue, which held
only 50 blocks (5 s).

Transcription now runs on its own worker thread fed by a queue, the capture
queue holds 600 blocks (60 s), and a depth of 4 or more emits a `behind` status
instead of dropping anything. Whisper gets `cpu_threads = cpu_count - 1`.

Overflow across four subsequent two-way runs: **0, 0, 0, 0**. RTF improved from
0.64 to 0.42 median. Memory was never the problem and still isn't.

The trade is latency instead of loss, which is the right way round but is not
free - see "Outgoing latency is about 5 s to audible". See
[../bench/RESULTS-two-way.md](../bench/RESULTS-two-way.md) and
[../bench/RESULTS-duplex.md](../bench/RESULTS-duplex.md).

---

## One spurious outgoing caption in duplex, seen once

- **Logged:** 2026-09-25 - **Status:** observed once, not reproduced

A duplex run driven through the overlay, with the real microphone live and
French playing on the speakers, produced one outgoing caption for a sentence
nobody said ("So, most of the time..."). Either room noise that passed the
confidence gates, or the far end's voice leaking into the microphone and being
translated back to them.

A dedicated 100 s run of exactly that configuration produced **zero** outgoing
captions, with 517 microphone blocks dropped by the echo gate, so the path is
mostly handled - by Windows' echo cancellation and by the gate together. But it
happened once, and in a real call it would mean the far end hearing their own
words returned to them in their own language.

**What would unpark it:** a reproduction. Headphones remove the acoustic path
entirely and are the recommendation for duplex until then.

---

## The acoustic leg of duplex is unverified

- **Logged:** 2026-09-25 · **Status:** blocked on hardware that cannot test it

With a real microphone, the incoming direction's English plays on the speakers
and the mic hears it through the air, which would make the app translate its
own output back to the far end. The gate checks for it - `_on_mic` tests both
speakers, not just the cable - but no rig here can reproduce it: a digital
microphone never hears the speakers, and the real one has Windows echo
cancellation removing exactly that signal. AEC works in our favour, but this is
reasoning, not a measurement.

**What would unpark it:** a real call, with the incoming direction speaking
while the microphone is live.

---

## Real-voice quality verification for French

- **Logged:** 2026-09-24 · **Status:** blocked on a French speaker

Phase 1 is **pipeline proven, quality pending real-voice verification**. Every
French clip tested so far was generated by Piper, so the numbers describe the
pipeline's mechanics, not its accuracy with human speech. The greeting sentence
transcribes and translates perfectly; the business and phone-number sentences
do not.

**What would unpark it:** a French speaker reading the golden phrases into a
real call, and a bilingual check of the captions.

---

## Spanish incoming (es→en)

- **Logged:** 2026-09-23 · **Status:** refused at runtime, with a reason

The Argos `es→en` package is defective — every input, including "Hola.",
returns the degenerate loop "mainstremainstre…". `v1.9` is the only version in
the index. The pipeline refuses the pair and explains why rather than emitting
garbage; Spanish is outgoing-only (`en→es`, which is the best pair measured).

**What would unpark it:** another `es→en` model (a later Argos release, or an
Opus-MT/MarianMT package wired behind the same provider interface).

---

## Hindi and English→Arabic quality

- **Logged:** 2026-09-24 · **Status:** usable with a warning attached

Both work but attach a warning to every caption. Hindi is ~4/6 on the golden
phrases in both directions and leaves English words untranslated in places.
`en→ar` needed glossary protection because "AWS" was translated as "the nuclear
weapons department"; the glossary now covers that, but the fix is unverified by
a native speaker.

**What would unpark it:** native-speaker review of the golden phrases and
outputs for each language.

---

## Urdu

- **Logged:** 2026-09-24 · **Status:** out of scope by decision, returns as its own phase

Set aside deliberately. The measurements that exist:
`ur→en` ~2/6 usable with numbers repaired, `en→ur` 0/6 on gemma2:2b, and Argos
`ur→en` produces broken sentences even when numbers survive. The language pair
stays installed and benchmarked so the work is not lost.

---

## Outgoing direction (Phase 2) and the virtual cable

- **Logged:** 2026-09-22 · **Status:** designed and de-risked, not built

Phase 0 proved the outgoing path end to end: audio written to CABLE Input
arrives bit-exact at CABLE Output, and Google Meet accepts it as a microphone.
The Phase 2 requirements are recorded in `phase0/RESULTS.md`: callback-driven
output on one persistent stream, a ≥ 60 ms buffer, and the echo gate that
Phase 1 already implements.

---

## Things the PRD defers that we have not touched

Listed so they stay visible: voice cloning, macOS, browser extension, official
Zoom/Meet/Teams API integrations, CRM and meeting-summary features,
fine-tuning, and mobile (PRD §6.2).
