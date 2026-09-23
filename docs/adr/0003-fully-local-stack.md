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
| Voice output | local Piper / Coqui, whichever covers a language better |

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
