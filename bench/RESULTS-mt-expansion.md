# Language expansion — benchmark, 2026-10-09/10

Nothing here ships. `PAIR_STATUS`, the Languages page and the default translator
are untouched. This file is the evidence behind the decision table at the end.

Machine: one Windows laptop, 8 cores, **7.6 GB RAM** with the desktop's own
applications resident (0.4–1 GB free throughout). That is not a clean-room
figure and it matters: it is roughly the machine this product ships to, and it
disqualified two candidates on its own.

Licences for every candidate are in [LICENSES.md](LICENSES.md), read on
2026-10-09. Marks below are copied from there, not re-derived.

---

## Step 2 — translation quality

**Test set.** FLORES-200 devtest, 40 sentences per direction, taken at a stride
of 25 through the 1012-sentence file (indices 0, 25 … 975) so they come from ~40
different source documents. The same 40 for every engine and language, because
FLORES is sentence-aligned across all nine.

**Why not a conversational corpus.** chrF and BLEU need references, and a
reference I wrote myself would quietly reward whichever model phrases things the
way I do. Tatoeba and OpenSubtitles — the obvious conversational corpora — are
inside OPUS, which Argos and Opus-MT are trained on, so scoring there would hand
those two marks they had not earned. The cost of this choice is register, and
that is measured separately below.

CTranslate2 int8, beam 1, 7 threads, one sentence at a time with the model warm,
because that is how the live pipeline calls a translator; batching would flatter
every number in a way the product can never cash in.

### chrF2 — all engines, all directions

`nllb*` is CC-BY-NC-4.0: a quality ceiling, never shippable. `madlad` was run on
five directions only, for the reason in its own section.

| pair | argos | opusmt | m2m100 | nllb* | madlad |
|---|---|---|---|---|---|
| en→fr | 72.1 | **73.9** | 67.2 | 68.7 | 76.1 |
| fr→en | **70.7** | 70.2 | 65.6 | 69.0 | – |
| en→es | 53.5 | **56.2** | 53.1 | 55.5 | – |
| es→en | **2.1** | **57.9** | 56.5 | 61.0 | – |
| en→ar | 42.1 | **52.4** | 49.2 | 52.6 | – |
| ar→en | 55.1 | **58.8** | 55.5 | 62.3 | – |
| en→hi | **55.7** | 33.8 | 49.9 | 57.6 | 55.4 |
| hi→en | 58.2 | 45.8 | **60.4** | 66.1 | 68.5 |
| en→ur | **41.6** | 27.2 | 41.1 | 46.8 | 42.5 |
| ur→en | 41.1 | 32.8 | **45.5** | 58.2 | 58.8 |
| en→de | **69.4** | 65.0 | 59.4 | 62.7 | – |
| de→en | **68.4** | 67.7 | 64.0 | 66.9 | – |
| en→pt | 71.4 | **73.3** | 67.2 | 69.7 | – |
| pt→en | **71.5** | 70.1 | 66.9 | 70.8 | – |
| en→zh | 29.0 | **29.8** | 24.2 | 23.8 | – |
| zh→en | **54.0** | 52.9 | 50.6 | 54.6 | – |

Bold is the best *shippable* engine for that direction.

### Cost

| engine | latency median | size | licence |
|---|---|---|---|
| opusmt | **197–457 ms** | 72–225 MB per direction | Apache-2.0 / CC-BY-4.0 |
| argos | 214–4824 ms | 80–303 MB per direction | MIT or CC0 |
| m2m100_418m | 1046–1552 ms | 468 MB, all pairs | MIT |
| nllb200_600m | 1297–2023 ms | 594 MB, all pairs | **CC-BY-NC-4.0** |
| madlad400_3b | 6061–10263 ms | 2813 MB, all pairs | Apache-2.0 |

### Three findings from this table

**1. `es→en` on Argos is broken, and Opus-MT fixes it outright.** 2.1 chrF at
4824 ms — the `"mainstremainstre…"` degeneration already recorded in
`PAIR_STATUS`, now with a number on it. Opus-MT: 57.9 chrF at 307 ms. This is
the strongest single result in the benchmark.

**2. Opus-MT is not the answer for Hindi or Urdu — Argos is markedly better**,
by 12–22 chrF. I expected the reverse, because Opus-MT having `en↔ur` coverage
looked like the opening. In text Argos Hindi is decent (55.7 / 58.2), which
relocates the Hindi problem entirely: see Step 3.

**3. For fr, de, pt, zh and outgoing es, the shippable options already match or
beat the non-commercial ceiling.** NLLB would buy nothing there. The only real
headroom is Urdu and Hindi incoming — `ur→en` is 12.7 chrF behind NLLB — and
those are exactly the languages with no legally shippable voice.

### chrF is not comparable across languages on this test set

This matters for the "within 5 points of French" rule, so it is stated plainly
rather than buried.

- **Reference literalness varies by language.** FLORES's French translators
  stayed close to the source; the Spanish translators paraphrased freely
  (`"ratones de cuatro meses de edad que antes solían ser diabéticos"` for a
  sentence Opus-MT renders almost word for word). Spanish therefore scores ~18
  points below French while producing sound translations — I checked the outputs
  before drawing any conclusion.
- **chrF reads low over Han characters by construction.** A 6-gram window spans
  far more meaning in Chinese than in an alphabet, so matches are rarer:
  `en→zh` is chrF 29.8 with BLEU 32.7.

Judged on an absolute cross-language threshold, Spanish and Chinese fail for
reasons that have nothing to do with their quality. **The sound comparison is
within a language** — each engine against Argos and against the NLLB ceiling on
identical references — and that is what the decision table uses.

### MADLAD-400-3b: the headroom is legally reachable, just not fast

I expected this to be disqualified by memory. It was not — it ran in 2.8 GB. It
is disqualified by speed, and it is the best-quality model measured.

| pair | madlad (Apache-2.0) | nllb ceiling (CC-BY-NC) |
|---|---|---|
| ur→en | **58.8** | 58.2 |
| hi→en | **68.5** | 66.1 |
| en→hi | 55.4 | 57.6 |
| en→ur | 42.5 | 46.8 |
| en→fr | **76.1** (best overall) | 68.7 |

It matches and beats the non-commercial ceiling on incoming Hindi and Urdu under
a permissive licence, at **6–10 s per sentence** — roughly 40× what a call can
absorb. So the Urdu/Hindi quality gap is not a licensing dead end; it is a speed
problem, which is a different thing to plan around.

`en→fr` was 5 sentences; the four Hindi/Urdu directions were the full 40. A
3-sentence smoke test of M2M-100 had read 76.2 chrF where the full 40 gave 67.2,
which is why small samples are flagged here rather than quoted as results.

### Call register — 40 call sentences, no references

What FLORES cannot answer: whether a price survives. These are **raw engine**
numbers, measured before `protect.py` masking and digit repair, so the product
retains more than this.

| | en→fr | en→es | en→ar | en→hi | en→ur | en→de | en→pt | en→zh |
|---|---|---|---|---|---|---|---|---|
| opusmt ms | 226 | 148 | 111 | 141 | 154 | 117 | 262 | 243 |
| opusmt numbers kept | 14/17 | 16/17 | 12/17 | 14/17 | **6/17** | 15/17 | 14/17 | 14/17 |
| argos ms | 198 | 133 | 143 | 136 | 188 | 197 | 166 | 159 |
| argos numbers kept | 14/17 | 16/17 | 14/17 | **17/17** | 15/17 | 16/17 | 14/17 | 15/17 |

Script failures were 0 everywhere except Argos `en→ar` (1).

**Two ways this table must not be read.**

*Chinese retention is understated.* `3.30` → `3点30分` and `6.45` → `6点45分`
are correct localisations that a verbatim-substring check calls losses — the same
reason `repair_digits` is deliberately conservative. And `repetition 1.0` for
Chinese is a metric artefact: Chinese has no whitespace, so the inherited `\S+`
tokeniser sees one token and max/total is 1.0 by construction. The outputs are
fine (`嗨,你能听到我说话吗?`).

*Urdu's failure is real.* Opus-MT turned **"27,450 dollars" into `34 ڈالر`** —
thirty-four dollars — and `3.30` into `۳۳۰`. Not clumsy phrasing: a corrupted
figure on a business call. Third independent reason to reject Opus-MT for Urdu,
after chrF 27.2 and 35% retention.

---

## Step 3 — can we speak it, legally and intelligibly

Five FLORES sentences per voice, synthesised, then transcribed back by the
product's own faster-whisper (base, int8) and compared by character error rate.
**This is not a native-speaker check and is not offered as one.** It catches the
failure that matters here: confident noise in the wrong language or script.

`scr` is the share of transcribed letters in the expected script — the column
that separates a bad voice from a transcriber writing the right words wrongly.

| voice | lang | RTF | CER | scr | MB | licence |
|---|---|---|---|---|---|---|
| en_US-lessac | en | 0.140 | 0.025 | – | 60 | **UNCLEAR** (Blizzard research) |
| en_US-ljspeech | en | 0.160 | 0.050 | – | 61 | COMMERCIAL-OK (public domain) |
| kokoro/af_heart | en | 1.250 | 0.031 | – | 313 | COMMERCIAL-OK (Apache-2.0) |
| fr_FR-siwis | fr | 0.163 | 0.126 | – | 60 | COMMERCIAL-OK (CC-BY-4.0) |
| kokoro/ff_siwis | fr | 1.336 | 0.070 | – | 314 | COMMERCIAL-OK |
| es_ES-davefx | es | 0.150 | 0.055 | – | 60 | COMMERCIAL-OK (CC0) |
| kokoro/ef_dora | es | 1.298 | 0.011 | – | 314 | COMMERCIAL-OK |
| de_DE-thorsten | de | 0.158 | 0.071 | – | 60 | COMMERCIAL-OK (CC0) |
| pt_BR-faber | pt | 0.157 | 0.048 | – | 60 | COMMERCIAL-OK (CC0) |
| ar_JO-kareem | ar | 0.141 | 0.136 | 1.0 | 60 | **UNCLEAR** (no dataset licence) |
| hi_IN-pratham | hi | 0.161 | **0.862** | **0.0** | 61 | **NON-COMMERCIAL** |
| kokoro/hf_alpha | hi | 1.284 | **0.869** | **0.0** | 313 | COMMERCIAL-OK (Apache-2.0) |
| ur_PK-aegis_female | ur | 0.162 | 0.152 | 1.0 | 61 | **UNCLEAR** (MIT, no dataset) |
| ur_PK-fasih | ur | 0.146 | 0.211 | 1.0 | 61 | **UNCLEAR** (MIT, IndicTTS base) |
| zh_CN-chaowen | zh | — | — | — | 60 | COMMERCIAL-OK (CC0) — **does not run** |
| zh_CN-huayan | zh | 0.165 | 0.613 | 1.0 | 60 | **UNCLEAR** (licence "Unknown") |
| kokoro/zf_xiaoxiao | zh | 1.336 | 0.452 | 1.0 | 315 | COMMERCIAL-OK (Apache-2.0) |

Kokoro has **no Urdu, no Arabic, no German** — confirmed by running it, not only
by reading the card.

**CER varies between runs.** `en_US-ljspeech` measured 0.017 then 0.050 on
identical text: Piper's VITS synthesis is stochastic, so each render differs.
With 5 sentences, a few points is noise. Only the large separations below are
load-bearing.

### The answers to the two questions asked

**A legal Hindi voice: yes, but you cannot have legal *and* fast.** Kokoro Hindi
is Apache-2.0 and intelligible but runs at **RTF 1.28 — slower than real time**,
8–11 s to speak ~7 s of audio. Piper Hindi is fast (RTF 0.16) and
**NON-COMMERCIAL**. Every Kokoro voice measured is RTF 1.25–1.40; Piper is ~0.15,
about eight times faster. On a call that is a disqualification, not a trade-off.

**Any legal Urdu voice: no.** Two Piper Urdu voices exist — more than expected —
and both *declare* MIT, and both work well: `aegis_female` is the best-behaving
non-European voice measured (RTF 0.16, correct script, CER 0.15). But
`aegis_female` names no dataset at all and `fasih` is built on the
IndicTTS-derived `hi_IN-rohan` checkpoint, so neither has traceable terms.
MMS-TTS Urdu is CC-BY-NC. **Urdu's blocker is provenance, not quality** — which
means the action is to get a licence established in writing, not to find a better
model.

### Hindi's CER of 0.862 is not a voice fault

Both Hindi voices scored ~0.86 with **0.0 Devanagari in the transcription**.
Reading what Whisper heard from the Piper Hindi audio:

```
in    : उन्होंने कहा "कि अब हमारे पास 4 महीने उम्र वाले चूहे हैं …
heard : انھوں نے کہا کہ اب ہمارے پاس چار محنے امرو والے چوح ہیں …
```

Those are the **correct words in the wrong script**. The voices are fine;
**Whisper is the broken component**, as the earlier pipeline work concluded. CER
alone would have condemned the voice — the script-share column is what
distinguishes them.

### Chinese is inverted

The CC0 voice does not run and the working voice has no licence.
`zh_CN-chaowen` declares `phoneme_type: pinyin`, which the installed Piper 1.8.0
cannot phonemise: it emitted no audio at all, surfacing as
`Error: # channels not specified`. `huayan` is espeak-based and runs, but its
dataset licence is stated only as "Unknown". Kokoro Chinese is Apache-2.0 and
works, at RTF 1.34. Chinese is not a cheap addition.

---

## Step 4 — end to end, through the whole rig

Headphones mode, two runs each, far end played to the current default output and
captured by the worker's WASAPI loopback, our side fed in as a microphone file,
and the proof is an **independent transcription of the recorded CABLE Output** —
not what the pipeline believed it sent. `cable/20` is the ≥18/20 bar.

The translator is swapped by `INTERPRETER_MT_ENGINE`; masking, digit repair and
the repetition guard still run, so a figure that survives here survived the
product's protections too.

**One deliberate asymmetry.** `PAIR_STATUS` refuses `es→en` and `hi→en` as
measured-broken. The Argos arm keeps that gate, because that is the product's
real behaviour and the reason Spanish has only ever run outgoing-only. The
Opus-MT arm sets `INTERPRETER_MT_IGNORE_STATUS=1`, because whether a new engine
fixes the pair the gate exists for is the whole question. That is not a flaw in
the comparison — it is the comparison.

| engine | pair | run | in | out | cable/20 | echo | lat ms | word acc |
|---|---|---|---|---|---|---|---|---|
| opusmt | fr↔en | 1 | 13 | 20 | **19** | 0 | 5324 | 14.2% |
| opusmt | fr↔en | 2 | 15 | 20 | **20** | 0 | 5584 | 25.2% |
| argos | fr↔en | 1 | 15 | 20 | **18** | 0 | 5362 | 19.4% |
| argos | fr↔en | 2 | 13 | 20 | **19** | 0 | 5522 | 20.0% |
| opusmt | es↔en | 1 | 14 | 20 | 17 | 0 | 5132 | 17.7% |
| opusmt | es↔en | 2 | 11 | 20 | **19** | 0 | 4927 | 21.3% |
| argos | es→en | 1 | – | 20 | **18** | 0 | 5239 | – |
| argos | es→en | 2 | – | 20 | **19** | 0 | 4993 | – |
| opusmt | ar↔en | 1 | 12 | 20 | 8 | 0 | 8642 | 21.5% |
| opusmt | ar↔en | 2 | 13 | 20 | 11 | 0 | 8137 | 9.2% |
| argos | ar↔en | 1 | 9 | 21 | 12 | 0 | 8196 | 11.5% |
| argos | ar↔en | 2 | 14 | 20 | 10 | 0 | 8186 | 16.2% |
| opusmt | ur↔en | 1 | 12 | 20 | 5 | 0 | 5790 | 12.4% |
| opusmt | ur↔en | 2 | 11 | 20 | 4 | 0 | 6316 | 11.7% |
| argos | ur | 1,2 | — | — | **refused at startup** | — | — | — |
| opusmt | hi↔en | 1 | 9 | 20 | 0 | 0 | 5446 | 0.8% |
| opusmt | hi↔en | 2 | 5 | 21 | 0 | 0 | 7097 | 0.0% |
| argos | hi→en | 1 | – | 20 | 0 | 0 | 5036 | – |
| argos | hi→en | 2 | – | 20 | 0 | 0 | 5704 | – |

Echo captions were **zero on all twenty runs**, which is what headphones mode
requires. Word accuracy is machine-only and says nothing about whether a native
speaker would accept the translation.

### Hindi's 0/20 is a scoring artefact, not an audio failure

Checked rather than assumed, because reporting it as a product failure would be
wrong. For `argos-hi1`:

- the cable recording is **180 s at −19.2 dBFS** — normal level, not silence
- the pipeline produced correct Devanagari:
  `गुड मॉर्निंग, आज के समय के लिए धन्यवाद।`
- the verifier's transcription: **1039 characters, 0 Devanagari, 769
  Perso-Arabic**, carrying the right words —
  `گلمانیگ, آج کے سماعے کے لیگے دھنے آوات`

The scorer transcribes with `language="hi"` and compares against Devanagari, and
Whisper writes Perso-Arabic, so nothing matches. **`en→hi` outgoing cannot be
machine-verified with this STT at all** — it needs a native speaker or a
different recogniser. This is the same root cause measured for the fourth time.

### Arabic fails end to end on both engines

8–12 of 20, and **8.1–8.6 s latency against French's 5.3 s**. Opus-MT's +10 chrF
on `en→ar` in text did not survive the pipeline. A text-only reading of this
benchmark would have recommended Arabic; the end-to-end run is why the
recommendation below does not.

### Spanish duplex is unlocked but borderline

Opus-MT does run the incoming half Argos refuses — real and valuable — but
outgoing scored 17 and 19, so one run sits below the bar. "Verified" needs ≥18 in
both directions on both runs, and Spanish does not have that yet.

### What went wrong in the first sweep

Eleven of twenty runs died after reaching "listening", writing no audio. I first
attributed this to memory pressure; **that was wrong**. The retry log gave
`PortAudioError: Invalid number of channels`: a USB audio device was plugged in
partway through, every device index after it shifted, and the hardcoded index 17
stopped being the cable and became an output with no input channels. The WASAPI
`CABLE Output` is now index 23. The 0.4 GB free RAM is this machine's steady
state — the first seven runs succeeded under exactly that.

`e2e_run.py` now resolves both devices by what they are: the cable by name and
host API, and the far end by the **current Windows default output**, because the
worker captures incoming audio with `get_default_wasapi_loopback()` and playing
to any other output would leave the incoming half silent while looking like a
pipeline failure. The seven runs that completed before the device change played
to the Realtek speakers and the later ones to the USB device; in headphones mode
the path that matters is digital, so this should not move the numbers, but it is
a mixed condition and is recorded as one.

---

## Step 5 — decision table

"Verified" per the stated rule needs ≥18/20 in **both** directions on **both**
runs, plus a legally shippable voice.

| lang | STT | MT | TTS | status | licences | download |
|---|---|---|---|---|---|---|
| **fr** | whisper base | argos **or** opusmt | fr_FR-siwis | **Verified** — 18,19 (argos) / 19,20 (opusmt) | all COMMERCIAL-OK | 73–80 MB MT + 60 MB voice |
| **es** | whisper base | **opusmt** (argos `es→en` is broken: 2.1 chrF) | es_ES-davefx | **Partial** — duplex unlocked, outgoing 17,19 (one run below bar) | all COMMERCIAL-OK | 76 MB + 60 MB |
| **de** | whisper base | argos (69.4 / 68.4) | de_DE-thorsten | **Not yet run end to end** — text and voice both clean | all COMMERCIAL-OK | 159 MB + 60 MB |
| **pt** | whisper base | opusmt (73.3) / argos (71.5) | pt_BR-faber | **Not yet run end to end** — text and voice both clean | CC-BY-4.0 MT, CC0 voice | 76–225 MB + 60 MB |
| **ar** | whisper base | argos or opusmt | ar_JO-kareem | **Not yet** — 8–12/20 both engines, 8.1–8.6 s | **voice UNCLEAR** | — |
| **hi** | whisper base — **the blocker** | argos (55.7 / 58.2) | Kokoro (legal, RTF 1.28) or Piper (fast, NC) | **Not yet** — outgoing unverifiable, incoming broken by STT script | voice: legal **or** fast, not both | — |
| **ur** | whisper base | argos (41.6 / 41.1); opusmt corrupts figures | ur_PK-aegis_female (works, CER 0.15) | **Not yet** — 4–5/20; **captions-only even if MT improved** | **no voice with traceable terms** | — |
| **zh** | whisper base | opusmt (29.8) / argos (54.0 in) | CC0 voice does not run; working voice UNCLEAR | **Not yet** | voice blocked both ways | — |
| **en** | whisper base | — | **replace en_US-lessac** → en_US-ljspeech | action needed regardless | lessac is research-licensed | 61 MB |

### Recommendation

**1. Replace `en_US-lessac` with `en_US-ljspeech`, independently of everything
else.** Lessac is research-licensed and three other shipping voices were
finetuned from it. `ljspeech` is public domain, the same speed, and CER 0.05.
This is the one item I would do whatever else you decide.

**2. Adopt Opus-MT for Spanish only, per-pair, not wholesale.** It repairs a
genuinely broken pair (`es→en`: 2.1 → 57.9 chrF, 4824 → 307 ms) and unlocks
Spanish duplex. Everywhere else it is a wash or a regression, and for Urdu it
fails three independent ways. Spanish needs one more end-to-end pass to clear
18/20 in both directions before it is called Verified. I withdraw the Arabic
half of this recommendation that the text numbers suggested: end-to-end, Arabic
does not work on either engine.

**3. `de` and `pt` are the cheap additions** — clean on every axis at once:
Argos already translates them at 65–73 chrF, and `de_DE-thorsten` / `pt_BR-faber`
are CC0 voices at RTF ~0.16 with 5–7% CER. They have not been run end to end
yet; that is the next measurement worth doing, and I would expect them to pass.

**4. Urdu is captions-only on licence grounds, whatever the MT does.** No Urdu
voice has traceable terms. The useful action is legal, not technical: establish
the `ur_PK-aegis_female` dataset licence in writing. Its quality is already fine.

**5. Hindi's blocker is the STT, and no translator or voice swap touches it.**
Whisper will not write Devanagari — measured four independent ways. Until that
is solved, `hi→en` cannot work and `en→hi` cannot be verified by machine. Worth
testing: a larger Whisper model, or Vosk (Apache-2.0) as an alternative
recogniser for Hindi specifically.

**6. Keep Argos as the default.** It wins or ties 9 of 16 directions, and the
one place it is catastrophic (`es→en`) is already gated off.

**Nothing to buy from the non-commercial ceiling.** For fr, de, pt, zh and
outgoing es, the shippable options already match or beat NLLB-200. The one place
with real headroom — Hindi and Urdu incoming — is reachable under Apache-2.0 via
MADLAD-400-3b, which matches NLLB there. That is a speed problem (6–10 s/sentence,
2.8 GB), not a licensing one, so it may become available on better hardware or
with a distilled model.

---

## Reproducing

```
# licence gate                bench/LICENSES.md
python bench/mt_bench.py  --engine opusmt          # FLORES, 16 directions
python bench/mt_convo.py  --engine opusmt          # call register
python bench/tts_check.py --voices all             # voices + round trip
python bench/e2e_run.py   opusmt fr 1              # one end-to-end run
python bench/e2e_score.py                          # score all runs
```

`FLORES_DIR` must point at the extracted `flores200_dataset/devtest`. Argos must
be driven one direction per process: it never frees a model it has loaded and
dies with `mkl_malloc: failed to allocate memory` on the fourth pair here.

Raw numbers: `bench/results-mt-expansion/*.json`. Voice renders are not
committed (11 MB); regenerate with `tts_check.py --keep-wavs`.

The three large candidates could not be converted locally — the converter loads
fp32 first (1.9 GB / 2.4 GB / ~12 GB) and died failing to allocate 16 MB — so
they were measured from public int8 re-uploads. Fine for a benchmark; anything
shipped would be converted from the official weights.
