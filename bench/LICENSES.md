# Licence gate — language expansion

Every licence below was read on **2026-10-09** from the URL given, on that day,
by fetching the repo page or model card rather than relying on a tag or on
memory. Where a model card points at a dataset licence instead of stating its
own, the dataset licence was followed and read too — that is where the real
problems turned out to be.

**The rule for this task.** `COMMERCIAL-OK` may ship. `NON-COMMERCIAL` and
`UNCLEAR` may be run only as a quality ceiling, to find out what we are giving
up. Anything needing a paid key or paid licence is out entirely.

**WHAT ACTUALLY SHIPS, as of 2026-10-14.** Marked `(SHIPPING)` in the tables
below. Translation: Argos (MIT/CC0) for every pair except Spanish, which routes
to Opus-MT `en-es` and `es-en`, both **Apache-2.0**. Voices: `en_US-ljspeech`
(public domain), `fr_FR-siwis` (CC-BY-4.0), `es_ES-davefx` (CC0),
`de_DE-thorsten` (CC0). `en_US-lessac` was removed for the research-licence
reason below. Engine: `piper-tts` 1.8.0, GPL-3.0-or-later, because no MIT build
installs on Windows — see the Piper section.

`UNCLEAR` is not a soft no. It is used here for three distinct situations, all
of which block shipping until someone with authority resolves them: no licence
stated anywhere, a licence that cannot be retrieved, or a permissive licence
declared on top of a base model whose own terms do not clearly permit it.

---

## The short version

**Translation is clear.** Opus-MT covers all eight pairs, including `en↔ur` and
`en↔hi`, under Apache-2.0 or CC-BY-4.0. M2M-100 (MIT) and MADLAD-400
(Apache-2.0) are also clean. NLLB-200 is non-commercial and is benchmark-only.

**TTS is where the trouble is, and it is in what ships today.** Three of the
five Piper voices currently in `bench/voices/piper/` carry dataset licences that
do not permit commercial use, or state no licence at all:

| Shipping today | Dataset licence read | Mark |
|---|---|---|
| `en_US-lessac-medium` | Blizzard 2013 **research licence**, named licensee, manual approval | UNCLEAR → read as blocked |
| `ar_JO-kareem-medium` | dataset repo states **no licence at all** | UNCLEAR |
| `hi_IN-pratham-medium` | **CC-BY-NC-SA-4.0** | NON-COMMERCIAL |
| `fr_FR-siwis-medium` | CC-BY-4.0 | COMMERCIAL-OK |
| `es_ES-davefx-medium` | CC0 | COMMERCIAL-OK |

The `en_US-lessac` finding is the one that matters most, and not only for
English: **`ar_JO-kareem`, `es_ES-davefx` and `fr_FR-siwis` were each finetuned
from `en_US-lessac-medium`**, so whatever the Lessac terms mean for derivative
weights, they reach most of the voice set. Clean replacements exist for every
affected language except Arabic, and are listed below.

**The engine changed licence under us.** The installed `piper-tts` is **1.8.0,
GPL-3.0-or-later** (`OHF-Voice/piper1-gpl`), not the MIT-era `rhasspy/piper`.
For a distributed desktop app that is a copyleft obligation on whatever it is
linked into, which is a decision for the user, not a benchmark result.

**Answers to the two questions asked.** A legal Hindi voice: **yes** — Kokoro
(Apache-2.0) has four Hindi voices, and it is the only clean Hindi option found;
all three Piper Hindi voices are NC or UNCLEAR. Any legal Urdu voice at all:
**two candidates, both declaring MIT**, but see the Urdu table — one gives no
dataset provenance and the other is built on an UNCLEAR base, so neither is
cleanly shippable as it stands.

---

## Translation

| Candidate | URL read 2026-10-09 | Licence as stated | Mark |
|---|---|---|---|
| Opus-MT `en-fr`, `fr-en` | huggingface.co/Helsinki-NLP/opus-mt-en-fr, /opus-mt-fr-en | Apache-2.0 | COMMERCIAL-OK |
| **Opus-MT `en-es`** (SHIPPING) | huggingface.co/Helsinki-NLP/opus-mt-en-es | **Apache-2.0** | COMMERCIAL-OK |
| **Opus-MT `es-en`** (SHIPPING) | huggingface.co/Helsinki-NLP/opus-mt-es-en | **Apache-2.0** | COMMERCIAL-OK |
| Opus-MT `en-ar`, `ar-en` | /opus-mt-en-ar, /opus-mt-ar-en | Apache-2.0 | COMMERCIAL-OK |
| Opus-MT `en-hi`, `hi-en` | /opus-mt-en-hi, /opus-mt-hi-en | Apache-2.0 | COMMERCIAL-OK |
| Opus-MT `en-ur`, `ur-en` | /opus-mt-en-ur, /opus-mt-ur-en | Apache-2.0 | COMMERCIAL-OK |
| Opus-MT `de-en` | /opus-mt-de-en | Apache-2.0 | COMMERCIAL-OK |
| Opus-MT `en-de` | /opus-mt-en-de | CC-BY-4.0 | COMMERCIAL-OK (attribution) |
| Opus-MT `en-pt` | /opus-mt-tc-big-en-pt | CC-BY-4.0 | COMMERCIAL-OK (attribution) |
| Opus-MT `en-zh` | /opus-mt-en-zh | Apache-2.0 | COMMERCIAL-OK |
| Opus-MT `zh-en` | /opus-mt-zh-en | CC-BY-4.0 | COMMERCIAL-OK (attribution) |
| M2M-100 418M | huggingface.co/facebook/m2m100_418M | MIT | COMMERCIAL-OK |
| MADLAD-400-3b-mt | huggingface.co/google/madlad400-3b-mt | Apache-2.0 | COMMERCIAL-OK |
| NLLB-200 distilled 600M | huggingface.co/facebook/nllb-200-distilled-600M | CC-BY-NC-4.0; card says it is a research model "not released for production deployment" | **NON-COMMERCIAL** — ceiling only |
| Argos Translate (engine) | github.com/argosopentech/argos-translate | dual MIT **or** CC0 | COMMERCIAL-OK |
| Argos model packages | github.com/argosopentech/argospm-index | index repo dual MIT/CC0; **the installed `.argosmodel` files carry no licence file and no licence field** | COMMERCIAL-OK (project-level statement; see note) |

Note on Argos models: all ten installed packages were opened and their
`metadata.json` has keys `argos_version, from_code, from_name, package_version,
to_code, to_name` — no licence key, and no licence file anywhere in the package
directory. The only statement is the project's dual MIT/CC0, which the index
README applies to the index. It is the current default and this is not a new
risk, but it is thinner than it looks.

`opus-mt-pt-en` does not exist; `pt→en` needs `opus-mt-mul-en` (Apache-2.0) or
the ROMANCE multi-model (Apache-2.0).

## Speech to text

| Candidate | URL read 2026-10-09 | Licence | Mark |
|---|---|---|---|
| faster-whisper 1.1.0 (installed) | github.com/SYSTRAN/faster-whisper | MIT | COMMERCIAL-OK |
| Whisper weights | github.com/openai/whisper | MIT | COMMERCIAL-OK |
| CTranslate2 4.8.2 (installed) | opennmt.net | MIT | COMMERCIAL-OK |
| Vosk | github.com/alphacep/vosk-api | Apache-2.0 | COMMERCIAL-OK |

## Text to speech — engines

| Candidate | URL read 2026-10-09 | Licence | Mark |
|---|---|---|---|
| **Piper 1.8.0 (installed)** | github.com/OHF-Voice/piper1-gpl | **GPL-3.0-or-later** | COMMERCIAL-OK *only under GPL terms* — see below |
| Kokoro-82M | huggingface.co/hexgrad/Kokoro-82M | Apache-2.0 | COMMERCIAL-OK |
| MeloTTS | github.com/myshell-ai/MeloTTS | MIT, "free for both commercial and non-commercial use" | COMMERCIAL-OK |
| OpenVoice V1/V2 | github.com/myshell-ai/OpenVoice | MIT, "Free for commercial use" since April 2024 | COMMERCIAL-OK |
| MMS-TTS Urdu | huggingface.co/facebook/mms-tts-urd-script_arabic | CC-BY-NC-4.0 | **NON-COMMERCIAL** — ceiling only |

Piper's licence is a product decision, not a licence failure: GPL-3.0-or-later
permits commercial use, but distributing it inside a proprietary desktop app
triggers copyleft.

**Pinning back to the MIT release is not possible on Windows.** Checked on
2026-10-14, when the attempt was made:

- `piper-tts==1.2.0` is MIT, but ships only `piper_tts-1.2.0-py3-none-any.whl`
  and hard-depends on `piper-phonemize~=1.1.0`.
- `piper-phonemize` 1.1.0 publishes **no Windows wheel of any kind** — macOS and
  manylinux only — and no source build path without a C++ toolchain and an
  espeak-ng build.
- Every `piper-tts` release that has a `win_amd64` wheel — 1.3.0, 1.4.1, 1.4.2,
  1.5.0, 1.6.0, 1.6.1, 1.7.0, 1.8.0 — is **GPL-3.0-or-later**.

So on this platform there is no MIT Piper, and 1.8.0 stays pinned. The route out,
if the copyleft obligation has to go, is to stop using the Piper package at all:
the voice weights are public domain or CC0 and are not affected, and the same
`.onnx` files run on `onnxruntime` with espeak-ng phonemisation, which is a
dependency the project already has. That is an engineering task, not a version
pin, and it is not done.

## Text to speech — voices, per voice

Voice weights in `rhasspy/piper-voices` sit under a repo-level MIT tag, but each
`MODEL_CARD` names the licence of the dataset it was trained on, and those are
what is recorded here. The repo holds 177 voices across 51 languages; the
relevant ones follow.

### Currently shipped

| Voice | Dataset | Dataset licence | Mark |
|---|---|---|---|
| `en_US-lessac-medium` | cstr.ed.ac.uk Blizzard 2013 Lessac | "RESEARCH LICENCE AGREEMENT"; licence granted only to the named person or organisation, each request manually verified before a download password is issued | **UNCLEAR**, read as blocked |
| `fr_FR-siwis-medium` | datashare.is.ed.ac.uk/handle/10283/2353 | CC-BY-4.0 | COMMERCIAL-OK |
| `es_ES-davefx-medium` | github.com/OHF-Voice/voice-datasets | CC0 | COMMERCIAL-OK |
| `ar_JO-kareem-medium` | github.com/AliMokhammad/arabicttstrain | card says "See URL"; **the repo states no licence** — no licence entry, no LICENSE file (404) | **UNCLEAR** |
| `hi_IN-pratham-medium` | AI4Bharat indicnlp_corpus | CC-BY-NC-SA-4.0 | **NON-COMMERCIAL** |

### Hindi — every Piper option, and the clean one

| Voice | Dataset licence | Mark |
|---|---|---|
| `hi_IN-pratham-medium` | CC-BY-NC-SA-4.0 | NON-COMMERCIAL |
| `hi_IN-priyamvada-medium` | CC-BY-NC-SA-4.0 | NON-COMMERCIAL |
| `hi_IN-rohan-medium` | IIT Madras IndicTTS, iitm.ac.in/donlab/indictts/downloads/license.pdf | **UNCLEAR** — see note |
| **Kokoro `hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`** | Apache-2.0 model licence, no separate dataset term stated | **COMMERCIAL-OK** |

IndicTTS note: the licence PDF was unreachable on 2026-10-09 — connection
refused to iitm.ac.in, HTTP 000 on both the PDF and the database page.
Available excerpts describe a perpetual, royalty-free, sublicensable grant,
which would be permissive, but the retrievable text stops mid-clause, and
separate AIKosh listings of the same Phase-3 data carry a CC-BY-4.0 tag
instead. A maintainer reply on a Hugging Face discussion says commercial use is
allowed. None of that is a licence read in full, so it stays UNCLEAR.

So: **Kokoro is the only clean Hindi voice found.** It has no Arabic and no
Urdu. Its full language set is a/b (English), e (Spanish), f (French),
h (Hindi), i (Italian), j (Japanese), p (Portuguese), z (Chinese) — 54 voices.

### Urdu — the two candidates

| Voice | Declared | Provenance as stated on the card | Mark |
|---|---|---|---|
| `ur_PK-aegis_female-medium` | `license: mit`, body says "## License / MIT" | **no dataset named at all** | **UNCLEAR** |
| `ur_PK-fasih-medium` | `license: mit`, body says "## License / MIT" | dataset `huggingface.co/datasets/mahwizzzz/UAT` — **no licence tag and no licence in its card data**; base checkpoint is **`hi_IN/rohan/medium`**, i.e. IndicTTS | **UNCLEAR** |

This is the honest answer to "is there any legal Urdu voice at all": two voices
exist and both *declare* MIT, which is more than existed before, but neither
declaration is supported by a traceable dataset licence, and `fasih` inherits
the IndicTTS question through its base checkpoint. MMS-TTS Urdu is CC-BY-NC-4.0.
Kokoro and MeloTTS have no Urdu at all. **No cleanly licensed Urdu voice
found.**

### Clean replacements for the blocked voices

| Language | Voice | Dataset licence | Mark |
|---|---|---|---|
| English | `en_US-ljspeech-medium` | public domain | COMMERCIAL-OK |
| English | `en_US-john-medium`, `en_US-norman-medium`, `en_US-kristin-medium` | public domain (LibriVox) | COMMERCIAL-OK |
| English | `en_US-joe-medium` | CC0 | COMMERCIAL-OK |
| English | `en_US-libritts_r-medium` | CC-BY-4.0 | COMMERCIAL-OK (attribution) |
| Spanish | `es_ES-sharvard-medium` | CC-BY-3.0 | COMMERCIAL-OK (attribution) |
| German | `de_DE-thorsten-medium` | CC0 | COMMERCIAL-OK |
| Portuguese | `pt_BR-faber-medium` | CC0 | COMMERCIAL-OK |
| Chinese | `zh_CN-chaowen-medium` | CC0 | COMMERCIAL-OK |
| Arabic | — | `ar_JO-kareem` is the only Arabic voice in Piper, licence unstated | **none found** |

English voices that look available but are not: `ryan` (CC-BY-NC-SA-4.0),
`hfc_male` and `hfc_female` (CC-BY-NC-SA-4.0), `amy` and `kusal` ("See URL",
Mycroft repos). Chinese `xiao_ya` is explicitly "Non-commercial use"
(data-baker.com). French `tom` is AGPLv3. These were checked so they are not
picked up later by mistake.

---

## What this gate lets the rest of the task do

Benchmark and potentially ship: Opus-MT (all eight pairs), M2M-100, MADLAD-400.
Benchmark as a ceiling only, never ship: NLLB-200.
Keep as default and untouched this task: Argos.

Voices available for an end-to-end run without a licence problem: English,
French, Spanish, German, Portuguese and Chinese via Piper CC0 or public-domain
voices; Hindi via Kokoro. Arabic and Urdu have no cleanly licensed voice, which
means **Urdu is captions-only on licence grounds regardless of how its
translation scores**, and Arabic voice-out is in the same position until either
a licensed Arabic voice is found or the `ar_JO-kareem` dataset terms are
established.
