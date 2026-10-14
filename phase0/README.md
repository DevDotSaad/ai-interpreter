# Phase 0 — de-risk the outgoing audio path

Phase 0 exists to answer one question before any pipeline code is written:
**can we put generated audio into a call as if it were a microphone, and does
doing so create an echo loop?**

This is the one part of the PRD with no equivalent in the earlier project, so it is
tested in isolation first.

## Results

See [RESULTS.md](RESULTS.md) for the measured numbers and what they mean for
Phase 2. This file covers how to run everything.

## Setup

```bash
cd phase0
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install PyAudioWPatch          # speaker loopback tap
.venv\Scripts\python.exe -m pip install -r requirements-stt.txt # only for transcribe_captures.py
```

VB-Audio Virtual Cable must be installed (admin + reboot):
<https://vb-audio.com/Cable/> → run `VBCABLE_Setup_x64.exe` as administrator →
Install Driver → reboot.

## Scripts, in the order to run them

| Step | Script | What it answers |
|---|---|---|
| 1 | `list_devices.py` | Is the cable installed? Which WASAPI endpoints are its two ends? |
| 2 | `make_test_audio.py` | Generates `test_tone.wav` with Windows SAPI — no API key, no download |
| 3 | `cable_loopback.py` | Does audio written to CABLE Input arrive intact at CABLE Output? |
| 3b | `cable_timing_diag.py` | Does that audio arrive with timing slips, and what output buffer prevents them? |
| 3c | `web/mic_check.html` | Can a real call-app API (browser `getUserMedia`, as Google Meet uses) open CABLE Output as its mic? |
| 4 | `echo_probe.py` | Does our generated audio reach the real mic — via the cable, via the speakers? |
| 4b | `transcribe_captures.py` | If it leaks, does faster-whisper actually turn the leak into text? |
| 4c | `mic_path_diag.py` | Is the laptop's own mic processing creating an echo path? (resets it as a side effect — read its docstring) |

Helpers: `signal_check.py` (level, correlation, sync signals, integrity
tracking), `multitrack.py` (independent-stream recorder), `player.py`
(separate-process player).

### The naming trap

The cable is a virtual sound card. **CABLE Input** is a *playback* device — the
app writes translated voice into it. **CABLE Output** is a *recording* device —
Zoom/Meet/Teams select it as their microphone. Two ends of one pipe.

## Method notes — read before trusting any number

Measuring audio leakage turned out to be easy to get wrong. Each of these gave a
confidently wrong answer during Phase 0 before being caught:

1. **Failed playback reads as "no echo".** If the output stream never starts,
   the mic records a quiet room. Every probe now checks that playback actually
   happened, and treats "mic got quieter than baseline" as *inconclusive*.
2. **Speech-vs-speech correlation.** SAPI voices are nearly monotone, so speech
   shifted by one pitch period (~11.7 ms) correlates almost perfectly. That
   caused false "corrupted" verdicts on a perfect copy, and it also let a
   person talking in the room pass as our clip. Detection now uses a noise
   burst or a frequency sweep, which correlate with nothing but themselves.
3. **`sd.play()` stops a running `sd.rec()`.** sounddevice's convenience
   functions share one global stream, so a "record the mic while playing"
   test recorded ~0.2 s and then zeros, and reported that as clean.
4. **Full-duplex `sd.playrec()` across two devices contaminates its own
   capture.** With mic-in / cable-out in one stream, the mic side contained our
   playback while a tap on the speakers showed they were silent. Every
   measurement now uses independent streams (`multitrack.py`), and the echo
   probe plays from a **separate process** (`player.py`).
5. **PortAudio's default ~22 ms output buffer causes timing slips** when feeding
   the cable on this machine, and PortAudio reports no underflow when it
   happens. Buffer size is now an explicit parameter everywhere.

Every capture is saved as `*.captured.wav` (gitignored) so results can be
listened to, not just read.
