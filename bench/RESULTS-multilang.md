# Argos translation per language — 2026-09-24

Urdu is out of scope for now. This covers the rest of the PRD §11 launch set:
Hindi, Arabic, Spanish, French — both directions, same six golden phrases.

Reproduce: `python bench/multilang_bench.py`

**Caveat on the source material:** the non-English sentences were written by
Claude and need native-speaker review. They are the *input* for the X→English
direction, so an error there would be scored against the translator unfairly.

## Summary

| Language | direction | spans kept (raw → repaired) | max repetition | median | verdict |
|---|---|---|---|---|---|
| Hindi | en→hi | 4/5 → 4/5 | 0.33 | 0.17 s | usable |
| Hindi | hi→en | 5/5 → 5/5 | 0.33 | 0.26 s | usable |
| Arabic | en→ar | 2/5 → 2/5 | 0.50 | 0.20 s | weak — see §2 |
| Arabic | ar→en | 4/5 → **5/5** | 0.50 | 0.19 s | **good** |
| Spanish | en→es | 4/5 → **5/5** | 0.50 | 0.34 s | **very good** |
| Spanish | es→en | 0/5 → 0/5 | **1.00** | 23.65 s | **BROKEN** |
| French | en→fr | 3/5 → 3/5 | 0.50 | 0.51 s | good (see §4) |
| French | fr→en | 4/5 → **5/5** | 0.50 | 0.36 s | **very good** |

## 1. Hindi — usable both ways

**English → Hindi** (0.17 s median): four of six are clean.

| In | Out | Review |
|---|---|---|
| I am hungry. | मैं भूखा हूँ। | correct |
| My phone number is 0300 1234567. | मेरा फ़ोन नंबर 0300 1234567 है। | correct, digits intact |
| Are you free tomorrow? | क्या आप कल **मुफ्त** हैं? | wrong sense — "free of charge" |
| …pushed to AWS by Friday. | …शुक्रवार तक **एडब्ल्यूएस** को धकेल दिया जाना चाहिए। | AWS transliterated; a product name should stay Latin |
| …revised quotation of $27,450. | हम $27,450 के संशोधित उद्धरण भेजेंगे। | correct |
| …meeting tomorrow at 5:30 PM… | **Let's अनुसूची the बैठक** कल 5:30 बजे पाकिस्तान समय. | **half-translated** — English words left in |

**Hindi → English** (0.26 s median): all spans survive.

| In | Out | Review |
|---|---|---|
| मुझे भूख लगी है। | I am hungry. | correct |
| मेरा फ़ोन नंबर 0300 1234567 है। | My phone number is 0300 1234567. | correct |
| क्या आप कल खाली हैं? | Are you **empty yesterday**? | wrong — "खाली" as empty; "कल" is genuinely ambiguous (yesterday/tomorrow) in Hindi |
| क्लाइंट ने कहा…AWS पर पुश करनी है। | The client said that the deployment has to push on AWS by Friday. | correct |
| हम $27,450 का संशोधित कोटेशन भेजेंगे। | We will send revised quotations of $27,450. | correct |
| मीटिंग कल शाम 5:30 बजे… | **Meetings keep Pakistan in time at 5:30 pm yesterday.** | broken |

**~4/6 each way.** Good enough to build on, not good enough to launch on
without a quality pass.

## 2. Arabic — strong into English, weak out of it

**Arabic → English is the best non-French result in this run** (≈5/6): "Are you
free tomorrow?", "The client said that the deployment to AWS should be up by
Friday", "Let us schedule the meeting tomorrow at 5:30 p.m. Pakistan time" all
correct.

**English → Arabic has one serious defect:**

> "…pushed to **AWS** by Friday" → "…إلى **دائرة الأسلحة النووية** بحلول يوم الجمعة"

`AWS` was translated as **"the nuclear weapons department"**. That is not a
formatting slip; it changes the meaning of a business sentence entirely, and it
is exactly the class of error the glossary protection exists for.

Two other en→ar flags are **probably my checker, not the translator**, and need
native review: `$27,450` appears as `450 27` and `5:30` as `5: 30` in the
logical string. Arabic is right-to-left with left-to-right digit runs, so these
may well render correctly on screen. Bidi text cannot be judged by substring
matching — flagged, not counted as proven corruption.

## 3. Spanish — excellent one way, completely broken the other

**English → Spanish is the best result in the whole run**, effectively 6/6:
"Tengo hambre.", "¿Estás libre mañana?", "El cliente dijo que el despliegue
debe ser empujado a AWS para el viernes.", "$27,450" intact.

**Spanish → English is unusable.** Every input produces the same degenerate
loop:

```
Hola.                          → mainstremainstremainstremainstre… (22.3 s)
Buenos días.                   → mainstremainstremainstremainstre… (12.9 s)
Madrid es la capital de España.→ mainstremainstremainstremainstre… ( 8.3 s)
```

Repetition ratio **1.00**, 8–41 s per sentence, zero content. Confirmed on
simple sentences outside the golden set, so it is the package, not the input.
`es→en` **v1.9 is the only version in the Argos index** — there is no older
release to fall back to.

This also validates the repetition guard proposed earlier: 1.00 against 0.33–0.50
for healthy output, so a threshold near 0.45 catches it cleanly.

## 4. French — the strongest pair overall

**French → English** ≈6/6, all spans intact. **English → French** is also
≈6/6 by human review; its "3/5 spans" score is a checker artifact, because the
model localises correctly:

| Expected literal | Model output | Judgement |
|---|---|---|
| `$27,450` | `27 450 $` | correct French formatting (space separator, trailing symbol) |
| `5:30 PM` | `17h30` | correct French 24-hour format |

Both are what a French speaker should see. The lesson for the product: **number
"preservation" must be locale-aware** — byte-identical is the wrong test once
the target language has its own conventions.

## 5. What this means

| Language | Incoming (X→en) | Outgoing (en→X) | Build on it? |
|---|---|---|---|
| **French** | very good | very good | **yes** |
| **Spanish** | **broken** | very good | outgoing only |
| **Hindi** | usable (~4/6) | usable (~4/6) | yes, with a quality pass |
| **Arabic** | good (~5/6) | weak — AWS mistranslated | needs glossary protection first |

- **French is the natural first language** to build and demo on: both
  directions are solid and fast.
- **Spanish is half a product.** You could speak to a Spanish speaker but not
  understand them. Either find another es→en route or treat Spanish as
  outgoing-only and say so.
- **Hindi works** but both directions leave English words untranslated in
  places and mis-sense "free"/"खाली". Fine for development, needs review before
  launch.
- **Arabic needs the glossary** applied to en→ar before it can be trusted:
  translating AWS into "nuclear weapons department" in a business call is worse
  than an awkward sentence.
- **Latency is a non-issue everywhere except the broken pair**: 0.17–0.51 s per
  sentence, all local, all free.
