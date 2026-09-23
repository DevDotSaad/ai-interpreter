# Local TTS: Piper vs Coqui — 2026-09-24

Reproduce: `python bench/tts_bench.py --engine piper` / `--engine coqui`
Clips are kept in `bench/tts_samples/` for listening.

## Method, and what it can and cannot tell you

Three things matter for a live interpreter, and only two are machine-measurable:

1. **Intelligibility** — synthesize a known sentence, transcribe the audio with
   faster-whisper, compare. If STT can read it back, a listener can. Reported
   as word recovery and WER.
2. **Latency** — real-time factor (synthesis time ÷ audio duration). Under 1.0
   means it generates faster than it plays.
3. **Naturalness** — not measurable here. The clips are saved; judge by ear.

Two corrections were made to the instrument before these numbers were trusted,
both of which had inverted a conclusion:

- **Whisper `base` transcribed Hindi audio in Urdu script**, scoring a
  perfectly intelligible voice at 6%. Hindi and Urdu are the same spoken
  language, so the model picks a script. Fixed with `small` plus a Devanagari
  anchor prompt; the same sentence then reads back as `मुझे बूक लगी है`.
- **Model load was charged to the first sentence** (2.93 s vs 0.56 s on
  English). Fixed with a warm-up call.

Known limitations of the numbers: WER is inflated for Hindi and Arabic because
TTS correctly *speaks* "0300 1234567" as words while the reference holds
digits, so recovery is the fairer metric there. And Whisper is itself weaker in
Hindi and Arabic than in English, so cross-language absolutes mean less than
the engine-vs-engine comparison within one language.

## Piper

| lang | voice | recovery | WER | RTF |
|---|---|---|---|---|
| en | en_US-lessac-medium | **98%** | 5% | 0.20 |
| es | es_ES-davefx-medium | **98%** | 2% | 0.22 |
| fr | fr_FR-siwis-medium | **95%** | 6% | 0.21 |
| ar | ar_JO-kareem-medium | 82% | 138%* | 0.23 |
| hi | hi_IN-pratham-medium | 60% | 89%* | 0.23 |

\* inflated by number verbalisation, as above.

Digits are spoken correctly, and read back exactly in English, Spanish and
French. Piper also ships tashkeel (Arabic diacritisation) in-process, which
matters because undiacritised Arabic is ambiguous to a synthesiser.

## Coqui

| lang | model | recovery | WER | RTF | note |
|---|---|---|---|---|---|
| en | en/ljspeech/vits | **FAILED** | — | — | needs `espeak-ng` installed as a system binary |
| es | es/css10/vits | 57% | 43% | 0.24 | |
| fr | fr/css10/vits | 59% | 44% | 0.35 | |
| hi | — | n/a | n/a | n/a | **no dedicated model exists** |
| ar | — | n/a | n/a | n/a | **no dedicated model exists** |

### Three defects, one of them disqualifying

**1. It silently drops numbers.** The es/fr VITS models have no digits in their
vocabulary:

```
Character '0' not found in the vocabulary. Discarding it.
```

This is not a warning about formatting — the digits are never spoken. Confirmed
by duration, which cannot be argued with:

| sentence | Piper | Coqui |
|---|---|---|
| Spanish phone number | 5.1 s | **2.1 s** |
| French phone number | 5.8 s | **2.1 s** |
| (control) product-name sentence | 4.7 s | 4.9 s |

The control sentence matches; only the number sentence collapses. A caller
would hear "Mi número de teléfono es…" and then nothing. For a product whose
own benchmark requires phone numbers and prices to survive (PRD §29), that is
disqualifying on its own.

**2. No Hindi or Arabic.** Only the multilingual XTTS covers them, at ~1.8 GB
plus torch — not viable on a machine with a few hundred MB free, and heavy
anywhere.

**3. It needs system binaries.** English failed outright for want of
`espeak-ng` installed at OS level, and the install needed four dependency
repairs (`torchaudio`, pinning `transformers<5`, `torchcodec`) before it would
import at all. Piper needed none of that: pip install, download a voice, run.
For a product that ships to end users, that difference is a deployment cost,
not a footnote.

## Recommendation: Piper for every language

Not arbitrary — it wins on each axis that matters here:

| criterion | Piper | Coqui |
|---|---|---|
| Intelligibility (es) | **98%** | 57% |
| Intelligibility (fr) | **95%** | 59% |
| Speaks numbers | **yes** | **no — silently dropped** |
| Hindi / Arabic | **yes** | no |
| English | **98%** | needs a system binary |
| Install | pip + a 63 MB voice | torch stack + system espeak-ng |
| RTF | 0.20–0.23 | 0.24–0.35 |

Coqui is not recommended for any language in this stack as configured. Its
dedicated models are unusable for numbers, and XTTS — the route that would
cover Hindi and Arabic and probably sound better — is too heavy for the target
hardware. If a language ever appears that Piper lacks and Coqui covers well,
re-test it then; keep the engine behind an interface so that stays cheap.

English is Coqui's untested case rather than a failure: installing `espeak-ng`
would likely make it work. It was not installed because Piper already scores
98% in English, so nothing hinged on it.

## Combined picture: translation + voice

Pairing this with `RESULTS-multilang.md`:

| Language | Incoming (X→en) | Outgoing (en→X) | Voice (Piper) | Status |
|---|---|---|---|---|
| **French** | very good | very good | 95% | **ready to build on** |
| **Spanish** | **broken** | very good | 98% | outgoing only |
| **Hindi** | usable ~4/6 | usable ~4/6 | 60% | usable, needs a quality pass |
| **Arabic** | good ~5/6 | weak (AWS mistranslated) | 82% | needs glossary protection |
| English | pivot | pivot | 98% | ready |

The gaps are all in **translation**, not voice. Piper is production-viable in
all five languages today; Argos is the component that decides which languages
the product can actually launch with.
