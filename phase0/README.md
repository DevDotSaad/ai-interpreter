# Phase 0 — de-risk the outgoing audio path

Phase 0 exists to answer one question before any pipeline code is written:
**can we put generated audio into a call as if it were a microphone, and does
doing so create an echo loop?**

This is the one part of the PRD with no equivalent in SalesCoach, so it is
tested in isolation first.

## Status

| Step | State |
|---|---|
| 1. Install VB-Audio Virtual Cable | **Blocked — needs you.** Driver install requires admin + reboot. |
| 2. Play generated audio into the cable | Scripts written and working; untested against a cable that does not exist yet. |
| 3. Confirm a call app can select it as a mic | Waiting on step 1. |
| 4. Echo behaviour | Harness written. Path A blocked on step 1; Path B inconclusive so far (see below). |

## Setup

```bash
cd phase0
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Step 1 — install the virtual cable (you need to do this one)

This is a kernel audio driver: it needs an admin UAC prompt and a reboot, so it
is not something to automate from here.

1. Download from the vendor directly: <https://vb-audio.com/Cable/>
2. Unzip.
3. Right-click `VBCABLE_Setup_x64.exe` → **Run as administrator**.
4. Click *Install Driver*, accept the Windows driver prompt.
5. **Reboot.** The endpoints do not appear reliably until you do.

Then confirm it took:

```bash
.venv\Scripts\python.exe list_devices.py
```

Expected after install — two new endpoints:

- `CABLE Input (VB-Audio Virtual Cable)` — a **playback** device. We write TTS here.
- `CABLE Output (VB-Audio Virtual Cable)` — a **recording** device. Zoom reads its mic here.

The naming is genuinely confusing. The cable is a virtual sound card: its
*Input* is the jack you plug a source into, its *Output* is the jack a recorder
listens to. Two ends of one pipe.

Exit code `0` means both ends were found, `2` means not installed.

## Step 2 — generate a test clip

```bash
.venv\Scripts\python.exe make_test_audio.py
```

Uses the SAPI voices already on Windows, so Phase 0 needs no API key and no
third-party download. Writes `test_tone.wav` with a deliberately distinctive
phrase (`"...marker seven seven seven"`) so that a later transcript match is
unambiguous.

## Step 3 — play into the cable and check it in a call app

```bash
.venv\Scripts\python.exe play_to_device.py --cable --loop 5
```

While that loops, in Zoom (or Meet/Teams/Discord):

1. Settings → Audio → Microphone → select **CABLE Output (VB-Audio Virtual Cable)**
2. Watch the input level meter, or use Zoom's *Test Mic*.
3. The meter should move in time with the clip.

If the meter moves, the outgoing path works and Phase 2 has somewhere to send
TTS audio.

## Step 4 — echo probe

```bash
.venv\Scripts\python.exe echo_probe.py
```

Measures two separate echo paths against a room-noise baseline, because they
carry very different risk and very different fixes:

- **Path A — digital.** Play into the cable, record the real mic. Expected to be
  clean: they are separate Windows endpoints. If this ever shows bleed, some
  machine setting is routing output back into capture — `Stereo Mix`, or
  *Listen to this device*. This machine **does** expose a `Stereo Mix` endpoint,
  so it is worth confirming rather than assuming.

- **Path B — acoustic.** Play through the speakers, record the real mic. This is
  the path that actually bites: PRD s22.1 sends translated voice to the user's
  own output, and if that is on speakers, the mic hears it and re-translates it.

Useful flags: `--mic N`, `--speakers N` (indices from `list_devices.py`), and
`--skip-acoustic`.

### A note on trusting this script

An earlier version of the probe reported a confident "clean" for Path B when
playback had silently failed and the mic had simply recorded a quiet room. It
now distinguishes three outcomes rather than two:

- **clean** — audio demonstrably played, mic did not pick it up
- **BLEED DETECTED** — mic level rose ≥ 6 dB over baseline
- **INVALID / INCONCLUSIVE** — the stream errored, or the mic went *quieter*
  than baseline while audio was supposedly playing, meaning nothing was emitted

The third case is the important one. A false "no echo" here would propagate a
wrong assumption into Phase 2, where it is expensive to unpick.

## Result so far

Path B has been run three times on this machine and is **inconclusive**, not
clean. Cause: default output is a Bluetooth P9 headset at 25 % volume, and the
laptop speakers produced nothing the mic could measure (mic level came in
2–8 dB *below* the room baseline each time).

To get a real Path B answer, set Windows output to **Speakers (Realtek)**, raise
volume to a normal call level, disconnect or ignore the Bluetooth headset, and
re-run. That result is the one that decides whether "recommend headphones" is a
suggestion or a hard requirement.
