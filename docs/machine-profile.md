# Development machine profile

Measured on 2026-09-21 from the machine this repo is being built on. This drives
the Phase 1 local-model sizing decision, so it is recorded rather than assumed.

## Hardware

| Item | Value |
|---|---|
| CPU | Intel Core i7-10610U — 4 cores / 8 threads, 1.8 GHz base |
| CPU class | 15 W mobile U-series (thermally limited under sustained load) |
| RAM | 7.6 GB total (7792 MB visible) |
| GPU | Intel UHD Graphics (integrated) — **no dedicated GPU, no CUDA** |
| OS | Windows 11 Pro, build 10.0.26200, 64-bit |

Free physical memory measured mid-session: **~305 MB**. The machine is close to
fully committed during normal use, which is the binding constraint below.

## Audio endpoints

| Role | Device |
|---|---|
| Default input | Microphone Array (Realtek) |
| Default output | Headphones (P9) — **Bluetooth** |
| Also present | Speakers (Realtek), Headset (P9) hands-free |
| Also present | `Stereo Mix (Realtek HD Audio Stereo input)` — a digital loopback endpoint |
| Virtual cable | **not installed** |

Two things here matter for the product:

- The default output is a **Bluetooth** headset. Bluetooth adds roughly
  100–200 ms of its own latency on top of the pipeline, which eats into the
  PRD's 1–3 s voice target (s13). Latency benchmarks must be recorded against a
  wired output, with Bluetooth measured separately as its own case.
- A **Stereo Mix** endpoint exists. If a user ever enables it, it creates a
  digital path from output back into capture — exactly the echo loop PRD s22.3
  warns about. The echo probe checks for this.

## Audio path measurements (Phase 0)

Measured after VB-Audio Virtual Cable was installed, output on Speakers
(Realtek) at 23 % volume, mic at 82 %.

| Item | Value |
|---|---|
| Host API to use | **WASAPI** — ~2–3 ms device latency at 48 kHz. MME reports ~90 ms at 44.1 kHz and truncates device names. WDM-KS refuses streams. |
| Cable endpoints | `CABLE Input` [14] / `CABLE Output` [17], WASAPI, 48 kHz stereo |
| System-audio capture | PyAudioWPatch WASAPI loopback works here (`Speakers (Realtek) [Loopback]`, 48 kHz) — the SalesCoach capture path carries over |
| Laptop speaker → mic | **114 ms** with a freshly reset mic processing chain; **296–376 ms** after it had been running a while. The air gap is ~1 ms; the rest is this laptop's audio processing. |
| Mic processing | Waves MaxxAudio + Realtek + Intel SST. Its shared-mode chain drifted into a state that added ~250 ms latency *and* injected cable audio into the mic; opening the mic in exclusive mode reset it. Details: `phase0/RESULTS.md` §5. |
| Free RAM during tests | 175–585 MB — scheduling stalls are plausible and show up in the timing tests |

For echo gating, size the hold time to the worst case observed (~550 ms
arrival), not the best: an outgoing-STT gate that closes too early lets the
tail of our own translated voice get transcribed.

## What this implies for local models

No CUDA means `faster-whisper` runs on CPU with `int8`, using CTranslate2. On 4
cores at 1.8 GHz, the realistic options are:

| Model | Disk (int8) | RAM in use | Verdict on this machine |
|---|---|---|---|
| `tiny` | ~75 MB | ~0.4 GB | Fast enough, but Urdu accuracy is poor. Fallback only. |
| `base` | ~145 MB | ~0.6 GB | **Recommended starting point for Phase 1.** |
| `small` | ~480 MB | ~1.3 GB | Likely near or past real time here. Benchmark before use. |
| `medium` | ~1.5 GB | ~3.2 GB | Not viable — too slow, and RAM is already tight. |
| `large-v3` | ~3.1 GB | ~6 GB+ | Not viable. |

Note the model must be the **multilingual** build, not the `.en` build. The
SalesCoach listener uses `base.en`, which cannot transcribe Urdu at all.

### The RAM conflict worth naming early

The intended dev setup wants, at the same time: faster-whisper (~0.6 GB),
Ollama running Qwen3 (~2.5–3.5 GB for a 4B at q4), Electron (~0.4 GB), a
browser, and Zoom (~0.5 GB). That totals roughly 7–8 GB against 7.6 GB
installed, with ~305 MB currently free.

**Resolved 2026-09-23:** tested and abandoned for this machine. `qwen3:4b`
spent 30+ seconds reasoning about a five-word phrase (it is the hybrid
thinking build), and even the non-thinking
`qwen3:4b-instruct-2507-q4_K_M` needs ~2.5 GB resident against ~355 MB free.
Local translation is deferred to Phase 3/4 and will be benchmarked on other
hardware — see [ADR 0001](adr/0001-defer-local-translation.md). Phase 1 uses
cloud translation.

This is a development-machine constraint, not a product constraint — the PRD's
routing rules (s19) already send weak devices to cloud, and this machine
legitimately classifies as one. Keep Whisper at `base` here and do not scale
it up.
