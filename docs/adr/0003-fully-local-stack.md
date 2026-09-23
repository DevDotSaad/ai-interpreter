# ADR 0003 — Fully local, free stack; no cloud APIs in the default path

- **Status:** Accepted
- **Date:** 2026-09-24
- **Decided by:** product owner, as the target architecture — not a dev-time shortcut
- **PRD refs:** §16–17 (stack, model plan), §18–19 (processing modes, routing), §25 (privacy), §29 (benchmarks)

## Decision

Every stage of the pipeline runs locally, for development **and in production**:

| Stage | Choice |
|---|---|
| Transcription | local Whisper (`faster-whisper`, `base` multilingual, int8) |
| Translation | local Argos Translate (the engine LibreTranslate wraps) + digit repair |
| Voice output | local **Piper** — see the update below; Coqui was tested and rejected |

No OpenAI, Gemini or Azure in the default path. **No API key is needed anywhere
in the pipeline.** This supersedes the cloud-default position in
[ADR 0001](0001-defer-local-translation.md).

Cloud remains available as the PRD's Auto-mode fallback for weak devices
(§18–19), to be added in a later phase if genuinely needed — not now, and not
as the default.

## Why this is viable

Measured, not assumed:

- **Whisper `base`** runs at RTF 0.10–0.36 on this laptop — 3–10× faster than
  real time (`phase0/RESULTS.md`).
- **Argos** translates in **0.08–0.28 s** per sentence, 10–30× faster than a
  cloud round trip, in little RAM, fully offline
  (`bench/RESULTS-libretranslate.md`).
- **Number corruption is fixed.** Digit repair preserves every phone number,
  price and time: 5/5 English→Urdu, 4/5 Urdu→English (the one loss is the
  product name `AWS`, not a number) — `bench/RESULTS-argos-masking.md`.
- **Prompt injection is structurally impossible.** An NMT engine has no
  instruction channel; it translated every probe instead of obeying, where
  gemma2:2b obeyed every time and only the cloud LLMs resisted.

It also removes three problems the cloud path had: free-tier quotas of 20
requests/model/day, repeated 503s, and conversation audio leaving the machine
(§25 privacy).

## Known risk, accepted with eyes open

**Argos Urdu→English quality is poor** — about 2 of 6 golden phrases usable,
producing sentences like "We will send the album to the album 27,450 mm" even
with numbers correctly preserved. English→Urdu is materially better (~4/6).

Phase 1 is the **incoming** direction (English speech → Urdu captions), which
is Argos's better direction, so Phase 1 is not blocked.

Phase 2 is the **outgoing** direction (Urdu speech → English voice), which is
the weak one. Before Phase 2 ships, one of these has to happen:

1. a better local ur→en model is found and benchmarked on the same golden set;
2. outgoing quality is accepted as degraded, and the product says so; or
3. cloud is enabled for the outgoing direction only, under the PRD's existing
   Auto-mode routing.

This is recorded now so it is a scheduled decision rather than a Phase 2
surprise.

## Update 2026-09-24 — Piper is the TTS engine; Coqui is rejected

Both were benchmarked per language (`bench/RESULTS-tts.md`). Piper wins on
every axis that matters, so "whichever covers a language better" resolves to
Piper everywhere rather than a per-language split:

| | Piper | Coqui |
|---|---|---|
| Intelligibility (es / fr) | **98% / 95%** | 57% / 59% |
| Speaks numbers | **yes** | **no — silently dropped from the audio** |
| Hindi / Arabic | **yes** (3 and 2 voices) | no dedicated model; XTTS only (~1.8 GB + torch) |
| English | **98%** | fails without `espeak-ng` installed at OS level |
| Install | pip + a 63 MB voice | torch stack, plus 4 dependency repairs, plus a system binary |
| RTF | 0.20–0.23 | 0.24–0.35 |

The disqualifier is numbers: Coqui's es/fr models have no digits in their
vocabulary (`Character '0' not found in the vocabulary. Discarding it.`), so a
phone number is simply never spoken — the Spanish clip runs 2.1 s against
Piper's 5.1 s for the same sentence. PRD §29 requires numbers to survive.

Keep TTS behind an interface anyway, so a future language Piper lacks can be
served by another engine without rework.

## Consequences

- No secrets in the desktop app, no provider accounts, no per-minute cost, and
  no usage metering needed for translation — which simplifies PRD §12 pricing
  and §23's `usage_records` considerably.
- "Local / Privacy mode" (§18) stops being a premium tier and becomes the
  default; conversation audio and text never leave the device.
- The provider interface (`bench/providers.py`) stays, because the router still
  needs a second route for the weak-device case later.
- Benchmarks are now fully reproducible offline — no quota, no congestion, no
  drifting `-latest` aliases.
- TTS (Piper/Coqui) is not yet benchmarked. Urdu voice quality and latency need
  the same golden-set treatment before Phase 2, and neither is proven yet.
