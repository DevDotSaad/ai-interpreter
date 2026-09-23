# ADR 0002 — Urdu script is the canonical format; Roman Urdu is display-only

- **Status:** Accepted
- **Date:** 2026-09-23
- **PRD refs:** §17 (Urdu TTS via Azure ur-PK), §22.1 (translated voice to the user's headphones), §23 (transcript storage), §29 (benchmarks)

## Context

gemma2:2b failed to generate usable Urdu script (0/6, including a reply in
Hindi/Devanagari), which raised the question of whether the pipeline should
carry **Roman Urdu** — Urdu written in Latin letters — instead.

Two findings decide it.

**1. Roman output did not fix the model.** Asked for Roman Urdu with a prompt
containing no Urdu characters, gemma2:2b produced Roman in only 2 of 6 cases —
one of which was meaningless and leaked a markdown artifact. It answered in
Urdu script or Hindi the rest of the time. Roughly 1/6 usable. The failure is
model capability, not output format. Full results in
[`bench/RESULTS-gemma2-2b.md`](../../bench/RESULTS-gemma2-2b.md) §3c.

**2. The two conversions are not equally hard.**

| Direction | Difficulty |
|---|---|
| Urdu script → Roman | Largely mechanical: rules plus a small exceptions list |
| Roman → Urdu script | Hard: no standard orthography ("theek/thik/theak"), inconsistent vowels, collisions with embedded English. Needs a model, adds its own errors |

Azure's `ur-PK-UzmaNeural` / `ur-PK-AsadNeural` are trained on Urdu script and
there is no Roman Urdu locale, so TTS needs Urdu script. This is not only the
outgoing path: PRD §22.1 also plays translated voice to the user's own
headphones for incoming speech, which is exactly the direction Phase 1 builds.

## Decision

**Urdu script is the canonical representation** everywhere inside the product:
translation output, captions, transcript storage, TTS input, and the golden
benchmark set.

**Roman Urdu is a display option only**, rendered from Urdu script at the
caption layer if and when users want it. It is never the format the pipeline
stores, benchmarks, or feeds to TTS.

## Consequences

- Phase 1 captions cannot be "made to work" with a model that only manages
  Roman; a translation provider must produce correct Urdu script. This is part
  of why Phase 1 uses a cloud provider (see [ADR 0001](0001-defer-local-translation.md)).
- TTS in Phase 2 needs no conversion step, and no second translation pass.
- Transcript history (§23) stays in the script human reviewers and reference
  corpora use, so quality review and regression testing (§29) stay meaningful.
- A Roman display mode remains available later as a caption-layer feature, at
  the cost of a transliterator — in the tractable direction.
- **To verify in Phase 2, before relying on it:** send Roman text to an Azure
  ur-PK voice once and confirm it is mispronounced as expected. Two minutes
  with the Azure key, and it closes the assumption.
