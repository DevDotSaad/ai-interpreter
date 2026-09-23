# Protecting numbers and names through Argos — 2026-09-24

Goal: stop the number corruption that blocked local Argos as the default
translator (PRD §29 makes phone numbers, prices, dates and names a benchmark
requirement). Same six golden phrases, both directions, script only.

Reproduce: `python bench/argos_masked_bench.py`

## Verdict

**Numbers are fixed.** Every phone number, price and time survived intact in
both directions using digit repair.

**One thing masking cannot fix, and it is not numbers:** the Urdu→English
model still produces broken sentences. That is a separate defect, described in
§4, and it matters for Phase 2, not Phase 1.

| direction | raw | mask | **repair** |
|---|---|---|---|
| English → Urdu | 2/5 (40%) | 3/5 (60%) | **5/5 (100%)** |
| Urdu → English | 0/5 (0%) | 1/5 (20%) | **4/5 (80%)** |

The single loss in Urdu→English is the product name `AWS`, not a number. Every
numeric span survived in both directions.

## 1. Why masking alone does not work

Masking replaces each protected span with a marker, translates, and puts the
originals back — correct by construction, *if the marker survives*. It does not
survive Urdu→English. Ten marker shapes were tested, then ten more:

| marker | en→ur | ur→en | what came back from ur→en |
|---|---|---|---|
| `X0` / `X1` | survives | **lost** | "X1 and X1" — the two markers collapsed into one |
| `ZQX0` | survives | **lost** | `ZXXX`, `YXX` |
| `NUM0` | survives | **lost** | `NUT-0`, `NUT1` |
| `#0#` | survives | **lost** | `#07`, `1.11` |
| `①` / `②` | lost | **lost** | "1" and "2" — translated semantically |
| `ZED`, `Alpha`, `Xylo`, `ABCD` | lost | **lost** | `L.B.`, `Club`, `XT`, `3.1` |

This is the same root cause as the digit corruption: the ur→en model mangles
any token it does not recognise. There is no marker to hide behind.

## 2. What does work: repair after translation

Translate the text untouched, then overwrite the digit spans in the output with
the source's digit spans, in order. It never disturbs the translation, and when
the span counts do not match it **refuses and reports** rather than guessing an
alignment — a wrong number is worse than a flagged one.

| Source | Raw output | After repair |
|---|---|---|
| میرا فون نمبر 0300 1234567 ہے | My phone number **078** is **12366**. | My phone number **0300** is **1234567**. |
| ہم ریوائزڈ کوٹیشن 27,450 ڈالرز کا بھیجیں گے | … album **27-050 mm**. | … album **27,450** mm. |
| My phone number is 0300 1234567. | میرا فون نمبر **0200 123667** ہے۔ | میرا فون نمبر **0300 1234567** ہے۔ |
| We will send a revised quotation of $27,450. | ہم **27،450** کی … | ہم **$27,450** کی … |

Two details that only measurement would have caught:

- Argos localises "27,450" to "27**،**450" with the **Urdu comma** (U+060C).
  The span regex has to accept it, or a perfectly good number is scored as
  broken and the repair is refused.
- `5:30 PM` must **not** be protected as one span. The model correctly renders
  "PM" as پی ایم, so reinserting the source span produced "5:30 PM پی ایم".
  Protect the digits; let the word translate. `AM`/`PM` are likewise excluded
  from acronym protection, for the same reason `Friday` is.

## 3. Repetition loops — confined to out-of-scope input

The `hum hum hum …` degeneration appeared with romanized Urdu, which is now out
of scope. Re-measured, with the largest share of the output taken by any single
repeated token:

| input | worst repeat ratio |
|---|---|
| Urdu script (in scope) | **0.33** — and that is "I" in "I get hungry.", a three-word sentence |
| romanized Urdu (out of scope) | **0.67** — `k k free?`, `hum hum hum …` |

Script-only input produced no loops in any phrase. A guard at ~0.45 separates
the two cleanly and costs nothing, and is worth keeping as cheap insurance
against out-of-distribution audio.

## 4. What is still broken: Urdu → English sentences

Numbers now survive, but they land inside sentences that are not usable:

| Source | After repair |
|---|---|
| میرا فون نمبر 0300 1234567 ہے | "My phone number 0300 is 1234567." — numbers right, word order wrong |
| کلائنٹ نے کہا ڈیپلائمنٹ Friday تک AWS پر پش کرنی ہے | "Coline said to have to do on the SSSA until the FA." — **AWS destroyed**, meaning lost |
| ہم ریوائزڈ کوٹیشن 27,450 ڈالرز کا بھیجیں گے | "We will send the **album to the album** 27,450 mm." |
| میٹنگ کل 5:30 PM پاکستان ٹائم پر رکھ لیں | "**Friday per total:**5:30 PMP on Pakistan Time." |

About **2 of 6** usable by human review, unchanged by the number fix. The
English→Urdu direction is materially better (~4/6) and is now number-safe.

**Direction matters more than it looks:**

- **Phase 1 is incoming** — the other person speaks English, the user reads
  Urdu captions. That is **English → Urdu**, the good direction.
- **Phase 2 is outgoing** — the user speaks Urdu, the other side hears English.
  That is **Urdu → English**, the direction above.

So local Argos is fit for Phase 1 and is a real risk for Phase 2.

## 5. Recommended pipeline configuration

1. **Strategy: `repair`**, not `mask`. Better results, and it never alters the
   translation.
2. **Flag, do not guess.** When span counts disagree, the segment is marked
   unreliable rather than silently repaired — surface it, and prefer showing
   the original number.
3. **Keep a repetition guard** at ~0.45 on the output.
4. **Product names remain unprotected in ur→en.** `AWS` became "SSSA". The
   glossary approach works in en→ur; for the other direction there is no
   mechanism, so a glossary-based post-check (did a known term vanish?) is the
   only cheap option.
5. **Re-benchmark before Phase 2.** The outgoing direction needs either a
   better ur→en model, or a decision to accept degraded outgoing quality.
