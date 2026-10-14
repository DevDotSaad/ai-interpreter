# Universal AI Interpreter

Real-time AI interpreter for online calls. Urdu ↔ English first.

You speak your language; the other person hears and reads the conversation in
theirs — as a layer over Zoom, Meet, Teams and Discord rather than a
replacement for them.

Built to `Universal_AI_Interpreter_PRD_SRS_v1.pdf`. This is a new, separate
codebase; an earlier in-house project is a read-only reference only.

## Stack

| Layer | Technology |
|---|---|
| Desktop | Electron + React + TypeScript |
| Local AI worker | Python sidecar: faster-whisper (STT), Argos (translation), Piper/Coqui (TTS) |
| Web + dashboard | Next.js + TypeScript + Tailwind |
| Backend | Supabase (Postgres + Auth) |
| Cloud AI | **none** — the pipeline is fully local and offline ([ADR 0003](docs/adr/0003-fully-local-stack.md)) |
| Deploy | Vercel (web) |

## Build order

| Phase | Scope | State |
|---|---|---|
| **0** | Virtual-cable outgoing audio path + echo behaviour | **Complete** — see [`phase0/RESULTS.md`](phase0/RESULTS.md) |
| 1 | Incoming direction: system audio → local STT → translation → captions + voice | **Pipeline proven on French** — quality pending real-voice verification ([DEFERRED](docs/DEFERRED.md)) |
| 2 | Outgoing direction: mic → STT → translation → TTS → virtual cable | Not started |
| 3 | Auth, usage/cost metering, processing modes, fallback, dashboard | Not started |
| 4 | Remaining PRD s6.1 MVP scope | Not started |

Out of scope throughout (PRD s6.2): voice cloning, macOS, browser extension,
official platform API integrations, CRM/summary features, fine-tuning, mobile.

## Layout

```
docs/
  machine-profile.md            hardware profile + local model sizing
  prior-project-reuse-report.md what carries over from the earlier project, what does not
  adr/                          architecture decision records (PRD s37)
  DEFERRED.md                   what is postponed, why, and what would unpark it
bench/
  phrases_ur_en.json            golden Urdu-English phrases (PRD s29)
  translate_bench.py            benchmark a translation provider on them
  en_to_urdu_variants.py        English -> Urdu script vs Roman Urdu
  providers.py                  one interface over local + cloud providers
  format_matrix.py              script/format compliance matrix
  RESULTS-gemma2-2b.md          local gemma2:2b benchmark
  RESULTS-gemini.md             Gemini benchmark
  RESULTS-libretranslate.md     LibreTranslate/Argos benchmark
  masking.py                    protect numbers/names across translation
  argos_masked_bench.py         does that protection actually hold?
  RESULTS-argos-masking.md      number-protection results
  multilang_bench.py            Argos per language, both directions
  RESULTS-multilang.md          Hindi/Arabic/Spanish/French translation results
  tts_bench.py                  Piper vs Coqui, intelligibility + latency
  RESULTS-tts.md                voice-engine comparison and recommendation
services/local-worker/          Phase 1 Python worker (STT, translation, TTS)
  README.md                     how to run it, and the design notes
  run_worker.py                 entry point; emits JSON-lines events
  setup_assets.py               fetches voices and language packages (run once)
  interpreter/protect.py        number repair + name masking
  interpreter/translate.py      Argos with per-pair measured status
  interpreter/pipeline.py       capture -> caption -> voice, with the echo gate
apps/desktop/                   Electron captions overlay
phase0/
  README.md                     how to run the Phase 0 probes, method notes
  RESULTS.md                    measured results and Phase 2 implications
  list_devices.py               enumerate audio endpoints, detect the cable
  make_test_audio.py            generate a test clip via Windows SAPI
  play_to_device.py             play a file into a chosen playback device
  cable_loopback.py             does audio written to the cable arrive intact?
  cable_timing_diag.py          timing slips vs how the cable is fed
  echo_probe.py                 does generated audio reach the real mic?
  transcribe_captures.py        would faster-whisper re-transcribe a leak?
  mic_path_diag.py              is the laptop's mic processing an echo path?
  web/mic_check.html            browser getUserMedia check on CABLE Output
```

## Start here

See [`phase0/README.md`](phase0/README.md).
