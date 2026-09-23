# ADR 0001 — Defer local translation to Phase 3/4

- **Status:** **Superseded by [ADR 0003](0003-fully-local-stack.md) (2026-09-24)** — local Argos with digit repair is now the default translation path from Phase 1 onward, not a Phase 3/4 candidate. The reasoning below stands for *gemma2:2b*; it was the LLM route that failed, not the local route.
- **Date:** 2026-09-23
- **PRD refs:** §17 (model plan), §18–19 (processing modes, routing), §13 (latency), §29 (benchmarks), §25 (prompt injection)

## Context

The PRD offers local translation via Ollama + Qwen3 as the privacy/cost option,
with cloud NMT/LLM as fallback. The plan was to use the local route as the
development default so testing would not burn API credit.

Two findings make that impractical on the development machine:

1. **Behaviour.** `qwen3:4b` is the hybrid reasoning build with thinking on by
   default. Asked to translate a five-word Urdu phrase, it produced 30+ seconds
   of reasoning and had to be interrupted before answering. This is fixable —
   `/no_think` in the prompt, Ollama's `think: false`, or the dedicated
   non-thinking build `qwen3:4b-instruct-2507-q4_K_M` — so it is not the real
   blocker.
2. **Memory.** Any 4B model at q4 needs ~2.5 GB resident. The machine has
   7.6 GB total with 175–585 MB free in practice (see
   `docs/machine-profile.md`), alongside Whisper, Electron, a browser and the
   call app. It would page during a call, against a 1–3 s voice target (§13).

A local model that cannot run properly also cannot be benchmarked meaningfully
for Urdu quality (§29), so persisting would produce no usable evidence either.

## Decision

Phase 1 uses **cloud translation** behind a provider interface. **Local
translation is deferred to Phase 3/4** and will be benchmarked on hardware that
can host the model, not on this laptop.

The provider interface keeps a local adapter slot from the start, so enabling
local later is an adapter plus routing config, not a rework.

Development default: **OpenAI `gpt-4o-mini`** — strongest of the cheap options
on Urdu-English code-switching, which is the hardest launch case. **Azure
Translator (F0, 2M characters/month free)** is added in Phase 2, when an Azure
account is created anyway for Urdu-PK TTS; the two are then compared on the
golden phrases (§29) to choose the product default.

## Consequences

- The dev machine exercises the cloud path, which is what the router (§19) will
  send weak devices to anyway — useful dogfooding rather than a detour.
- API cost during development is real but negligible (fractions of a cent per
  test conversation). A spend limit should be set on the provider account.
- The local-vs-cloud Urdu quality comparison is postponed with the feature.
- "Local/Privacy mode" (§18) cannot be demonstrated on this machine; it needs a
  second test machine before it can be claimed in marketing (§11 rule: do not
  advertise untested capability).

## Update — gemma2:2b tested the same day

`gemma2:2b` (1.6 GB) *does* run on this machine, which overturned the original
"no local model fits" reasoning. It was benchmarked properly against the golden
phrases; full results in [`bench/RESULTS-gemma2-2b.md`](../../bench/RESULTS-gemma2-2b.md).

The decision stands, but for better reasons than memory:

| Finding | Detail |
|---|---|
| Output cleanliness | **Solved.** A strict prompt plus a `\n\n` stop sequence removes the unsolicited breakdown — 6/6 clean |
| Romanized Urdu | 6/6 correct |
| **Urdu script** (what Whisper actually produces) | **3/6 by human review** — one outright mistranslation, two dropped words |
| **Latency** | **3.4–6.7 s** per sentence with a usable prompt, against a 1–3 s target; ~28 tok/s prompt, ~6–7 tok/s output. Prompt caching only helps on identical repeats, so every new sentence pays full cost |
| **Prompt injection** | **Fails** in both scripts — obeys "ignore all previous instructions" |
| **English → Urdu** (Phase 1's own direction) | **0/6 by human review** — one reply came back in Hindi script, one leaked a code identifier into the caption |

The romanized result that prompted the reconsideration was measured on input
the pipeline will never see, in the direction Phase 1 does not use. On real
input the model is materially weaker, and in Phase 1's own direction
(English → Urdu captions) it is unusable.

So: local translation stays a Phase 3/4 feature, `gemma2:2b` stays a
*candidate* rather than a default, and the provider interface keeps its local
slot. Re-benchmark against the same golden set when revisited.

## Update 2 — LibreTranslate / Argos tested, 2026-09-23

An NMT engine rather than an LLM, and it overturns the *feasibility* half of
this ADR: Argos runs in **0.08–0.28 s** per sentence on this laptop (10–30×
faster than the cloud round trip), fully offline, free, in little RAM, and is
structurally immune to prompt injection. Local translation is therefore not
blocked by this machine after all.

It still does not become the default, for a different reason: **it corrupts
numbers** — "0300 1234567" came back as "078 … 12366" going one way and
"0200 123667" the other — and its Urdu→English output degrades into sentences
like "Coline said to have to do on the SSSA until the FA." PRD §29 makes phone
numbers, prices and dates a benchmark requirement.

That is a more tractable problem than gemma2:2b's, though: placeholder-masking
digits and product names before translation is standard NMT practice and
targets exactly this failure. Worth testing when local mode is built. Full
results: [`bench/RESULTS-libretranslate.md`](../../bench/RESULTS-libretranslate.md).

## Alternatives considered

| Option | Why not now |
|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` (non-thinking) | Fixes the reasoning delay but not the ~2.5 GB memory requirement |
| `qwen3:1.7b` | Fits in memory, but Urdu quality is unproven and likely weak; PRD §17 requires benchmarking before enabling local by default |
| Small dedicated NMT (MarianMT / Opus-MT, NLLB-200 distilled) | Fast and tiny on CPU, but NLLB-200 is released under a non-commercial licence (confirm before any product use), and Urdu quality still needs benchmarking. Worth revisiting in Phase 3/4 as the local route. |
