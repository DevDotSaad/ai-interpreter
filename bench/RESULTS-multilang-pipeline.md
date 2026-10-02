# Every launch language through the real pipeline

Measured 2026-10-01. Two runs per language, headphones mode, on the rig the
French two-way test established: the far end played to the speakers and captured
by the WASAPI loopback, our side fed in as the microphone from a file, and
**CABLE Output recorded for the whole run** — byte for byte what a call app
would have sent as its microphone.

## What is different from the French two-way test, and why it matters

The French baseline used three minutes of **real** French speech. There is no
recording of a real Spanish, Hindi, Arabic or Urdu speaker in this repo, so every
language here — French included — was re-measured from **Piper-synthesised**
speech reading the six golden phrases of PRD §29, cycled to twenty utterances.

That is a weaker test than real speech, and it is the same weaker test for all
of them, which is what makes these numbers comparable **to each other** and not
to the earlier French figure. The non-English sentences were authored by a
machine and have had no native-speaker pass; they are the *input*, so an error in
them is scored against the transcriber unfairly.

## The runs

| pair | run | incoming captions | outgoing captions | on the cable | echo captions | latency median | word accuracy |
|---|---|---|---|---|---|---|---|
| fr ⇄ en | 1 | 18 / 20 | 20 | **18 / 20** | 0 | 6956 ms | 24.5 % |
| fr ⇄ en | 2 | 16 / 20 | 20 | **20 / 20** | 0 | 5346 ms | 20.6 % |
| en → es | 1 | — | 20 | **18 / 20** | 0 | 4378 ms | — |
| en → es | 2 | — | 20 | **15 / 20** | 0 | 4319 ms | — |
| ar ⇄ en | 1 | 13 / 20 | 20 | **13 / 20** | 0 | 8200 ms | 8.5 % |
| ar ⇄ en | 2 | 14 / 20 | 20 | **13 / 20** | 0 | 7994 ms | 15.4 % |
| hi ⇄ en | 1 | 5 / 20 | 21 | not scorable | 0 | 9518 ms | 0.8 % |
| hi ⇄ en | 2 | 5 / 20 | 20 | not scorable | 0 | 9200 ms | 0.8 % |
| ur ⇄ en | — | no run possible | — | — | — | — | — |

"On the cable" is how many of the twenty sentences an independent transcription
of the recording could find. Queue overflow was 0 on every run.

## Four things these runs established

### 1. Spanish cannot be run as a pair at all

`es→en` is refused as a defective model, and the worker exits at startup rather
than pretend otherwise — so the Spanish runs are outgoing-only, which is exactly
what the product supports. Outgoing reached 18 and 15 of 20; the second run is
below the bar, so Spanish is **Partial**, not verified.

### 2. Hindi incoming does not work, and the reason is the script

Whisper returns Hindi in **Perso-Arabic** script. The Argos `hi→en` model is
trained on Devanagari, so it receives something it cannot read and emits
nonsense. Five of twenty sentences were captioned at all, and those five were
unusable; one was a hallucination of boilerplate ("Website Designed by RCS
mail…") on silence. `hi→en` is now refused.

Hindi **outgoing** is a different story: recognisable Hindi does reach the cable.
It could not be scored, and the failure was in the measurement, not the product —

- matching the cable transcript against the Devanagari we sent scores 0,
  because Whisper writes the same words in a different script;
- Whisper's `translate` task is too lossy to use as a referee — it drops
  **French** from 18/20 to 13/20;
- putting both sides through the same Whisper distortion — re-synthesising each
  sent sentence and transcribing it identically — gave **11 of 21** on one run
  and **0 of 20** on the other, from identical audio. The method is not stable
  enough to publish a number from.

So Hindi outgoing is listed as unscored rather than given a figure.

### 3. Urdu has no voice

Translation models exist in both directions and both are wrong:

| | |
|---|---|
| `en→ur` | "The client said the deployment must be pushed to AWS by Friday" → "پushed into a clay pot" (AWS became کوزہ, a clay pot) |
| `ur→en` | "The Creek said the Club would have to be constitucted to the Friday." |

There is also no Piper voice for Urdu, so nothing can be spoken to the far end
even if the translation were right. Selecting it used to raise a bare `KeyError`
from `VOICES[lang]`; that is now a stated error.

### 4. Duplex runs slower than real time on this machine

With both directions live, sentences arrived roughly every 18 s while the input
fed one every 5.3 s, and the worker emitted `behind` 39 times in one French run.
Latency medians are 4.3–9.5 s against a 3 s target. Nothing was dropped — queue
overflow was 0 everywhere, and the backlog drains — but the far end waits.

This is also what broke the first attempt at these runs: `--seconds` counts from
worker **start**, and loading Whisper, Argos and Piper takes 23–118 s, so a run
sized to the audio stopped the worker less than a minute after it began
listening. The harness now records until the pipeline has drained.

## Verdict

| pair | verdict | why |
|---|---|---|
| French ⇄ English | **Verified** | 18 and 20 of 20 on the cable, both directions, no echo, voice available |
| English → Spanish | **Partial** | outgoing only; 15 of 20 on the second run is below the bar |
| Arabic ⇄ English | **Partial** | 13 of 20 both runs, and word accuracy 8.5–15.4 % against French's 20.6–24.5 % — more than five points below |
| English → Hindi | **Partial** | outgoing only and unscored; `hi→en` refused |
| Urdu ⇄ English | **Not yet** | no voice, and the translation is wrong in both directions |

Echo captions were 0 on every run, which is what headphones mode should give.
Speakers mode was not re-run per language; the French speakers-mode figures in
`RESULTS-two-way.md` still stand.

## Hindi: the Devanagari prompt does not fix it (2026-10-03)

Whisper is already told `language="hi"` — the forcing was never missing. Seeding
`initial_prompt` with a line of Devanagari was tried on the same 20-utterance
Hindi audio:

| | Devanagari chars | Perso-Arabic chars | segments |
|---|---|---|---|
| `language="hi"`, no prompt | 0 | 422 | 16 |
| `language="hi"`, Devanagari prompt | 162 | 368 | 13 |

The prompt moves some of the output into Devanagari and leaves most of it in
Perso-Arabic, so the result is a mix of two scripts rather than a fix. The
Devanagari it does produce does not match the input either: the first reference
sentence is `मुझे भूख लगी है।` and what came back was
`चे ऴोक गी है। अपिनं में और नमर्शोनिय…`.

Translating the segments anyway, with the refusal bypassed, gives what garbage
input always gives Argos — `TwoAlarsentaOTHon Divischetarattaksтвие following a
four-way`, `Tel:0086-0933-86551122`, `© Copyright - 2010-2019 : All Rights
Reserved.` One segment shows the real problem plainly: Whisper heard the first
sentence correctly and wrote it as `ھاں مجھے بھوگ لگی ہے` — right words, wrong
script — and Argos answered with a copyright notice.

The prompt did not leak into the output on quiet audio, which was the risk worth
checking. It simply does not work. **`hi→en` stays refused**, and the reason in
PAIR_STATUS now says the prompt was tried.
