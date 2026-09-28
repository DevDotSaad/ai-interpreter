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

## Pause does not stop the pipeline

- **Logged:** 2026-09-26 · **Status:** on the audio-wiring task list

The live strip has a Pause button. It hides new captions and greys the
listening dot; the worker keeps capturing, transcribing, translating and
speaking. There is nowhere to send a pause: `run_worker.py` reads no stdin and
has no control channel.

**What would unpark it:** a command channel into the worker — a line-oriented
protocol on stdin would match the JSON-lines it already writes on stdout, so
`{"cmd":"pause"}` / `{"cmd":"resume"}` costs one reader thread and a flag
checked in `Pipeline.run`. The same channel is what a future mute, a
language switch mid-call, or a device change would use, so it is worth doing
once rather than three times.

While it is UI-only the button's tooltip says so. Metering follows the audio,
so a paused session still bills for what it processed; when Pause becomes real
it must stop the meter with it.

---

## Full duplex loses about half the outgoing utterances

- **Logged:** 2026-09-25 · **Status:** measured, accepted for now

Running both directions at once on this laptop is CPU-bound, not memory-bound.
The same English that produced 11 outgoing captions on its own produced 6 with
the incoming direction running alongside it, and queue overflow rose from 0-47
blocks to 276-633 - roughly 27-63 seconds of audio shed out of 100. Memory was
never the problem: duplex peaked at 863-952 MB against 885-906 MB for a single
direction, inside the variance already seen on identical code.

See [../bench/RESULTS-duplex.md](../bench/RESULTS-duplex.md).

**What would unpark it:** hardware with more than four cores, or the PRD's
Auto-mode routing (SS18-19) sending one direction to a cloud provider on weak
devices - which is exactly the case that routing exists for.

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
