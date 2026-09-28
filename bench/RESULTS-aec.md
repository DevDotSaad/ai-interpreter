# Cancelling the echo instead of muting the microphone

Measured 2026-09-28/29. Replaces the "I'm on headphones" setting, which is gone.

## The premise changed once it was measured

Before building a canceller, the question was how much of our own speaker output
actually reaches the microphone. Windows runs its own AEC on the capture path.

The first attempt at this measurement "found no echo" - because the playback had
**failed outright**. Realtek refuses Piper's 22.05 kHz in WASAPI shared mode, and
an unplayed clip is indistinguishable from perfect cancellation. So the second
attempt records the system loopback alongside the microphone and only believes the
microphone if the loopback proves the sound came out:

```
output endpoint : Speakers (Realtek(R) Audio)
system volume   : 20%  (left alone: the user's setting)

CONTROL   loopback vs reference: correlation 0.404 at 50 ms  -> it really played
MICROPHONE
  correlation 0.050        best-fit echo gain -44.5 dB
  Silero found 3 "utterances"; Whisper transcribed ''  (empty)
```

**44.5 dB down, and Whisper gets nothing from it.** The driver already does the
job on this machine.

Two limits on that number, both real: the system volume was at 20% and was not
changed (it is the user's setting), and this is one far-field Realtek array. A
louder setting would raise the echo roughly in proportion, and a different mic or
driver may not cancel at all. So the canceller is built anyway - the product has
to work on machines that do not do this for us.

## What was built

`interpreter/aec.py`: a partitioned block frequency-domain adaptive filter.
256-sample blocks at 16 kHz, 32 partitions, so the filter spans 512 ms - chosen to
cover the whole 114-450 ms acoustic delay plus reverb, so there is no separate
bulk-delay estimator to get wrong. Unlike a normal AEC the reference is exact: we
synthesise the audio ourselves, so `Speaker` hands the canceller the same samples
it sends to the device, with the time it sent them.

Neither `webrtc-audio-processing` nor `speexdsp` has a Windows wheel (checked:
both, plus `webrtc_audio_processing` and `speexdsp-python`, all "no matching
distribution"), and building them here would add a toolchain to the install. What
did install cleanly was `pycaw`/`comtypes`, used for the endpoint detection below.

Two bugs the tests caught before any of this ran on audio:

- **Cold-start deadlock.** The double-talk detector compared microphone energy
  against the echo *estimate*. With the filter at zero the estimate is zero, so
  every block looked like pure near-end speech, the step size went to zero, and
  the filter never learned anything: ERLE 0.0 dB for a whole run. Replaced with
  Geigel's test, which compares the two *signals* and so has nothing to
  bootstrap. A warm-up that adapted blind instead was worse - it learned the
  user's voice into the filter and cut near-end correlation to 0.75.
- **The wrong health signal.** The first residual detector compared reference and
  residual at the same block index. For an echo arriving 180 ms later that is
  comparing unrelated audio, and it scored a completely uncancelled echo at 0.13.
  Replaced with a cross-correlation that searches lags across the filter span.

Unit results (`test_aec.py`, 24 checks, synthetic echo at -20 dB - far more
hostile than the -44.5 dB measured):

| | |
|---|---|
| echo alone, steady state | **ERLE 39.0 dB** |
| user talking over it: their speech | correlation **0.997**, level error -0.1 dB |
| nothing playing | output is the input, bit for bit |
| health signal: uncancelled / cancelled / user talking | **0.898 / 0.048 / 0.056** |

## The gate is now a fallback with evidence behind it

The microphone gate survives only for a measured failure: residual echo above
0.3, after at least 1 s of our own audio has played. Deliberately **not** ERLE -
ERLE is near zero both when the canceller has failed and when there was never an
echo, so gating on it would restore the microphone mute on exactly the machines
that least need it.

## In a real duplex run

Two-way rig, speakers mode, with a **simulated -20 dB room echo injected into the
microphone**. That injection matters: the microphone is a file, so without it
there is no echo at all and simply deleting the gate would score a perfect run
while proving nothing.

| | canceller ON | canceller OFF | before all this (gating) |
|---|---|---|---|
| of 20 sentences, on the cable | **18** | 12 | 15, then 11 |
| echo captions | **0** | 0 | 0 |
| microphone blocks muted | **11** | 242 | 138-328 |
| audible latency median | **2808 ms** | 3540 ms | - |

**An honest caveat about the mechanism.** The filter's aggregate ERLE in these
duplex runs is 0.0 dB and it reverts 700-1600 blocks - it is *not* subtracting the
echo out. Under near-continuous double talk it correctly refuses to adapt, and
the safety net hands back the microphone audio untouched whenever subtracting
would make the block louder. What the canceller contributes in this scenario is
the *measurement*: residual echo comes out at 0.004-0.342, which is what lets the
gate stay shut. Remove it and the gate has no evidence, so it fires on every
playing block - hence 242 blocks and 12 of 20. The filter does cancel properly
when the echo is alone (39 dB above); it just is not the thing doing the work
here, because the injected echo already sits ~20 dB under the user's own voice.

## Detecting the output device instead of asking

`interpreter/endpoint.py` reads `PKEY_AudioEndpoint_FormFactor` from Core Audio
via pycaw. Headphones and Headset mean the sound is on someone's head; Speakers,
LineLevel, SPDIF and HDMI mean it is in the room. Anything unknown maps to
speakers, because guessing "headphones" disables a safety guard on a machine we
know nothing about. Bluetooth is read from the enumerator name, not the device
name, and a Bluetooth *speaker* is still in the room.

This machine reports `Speakers` (form factor 1, INTELAUDIO). Changes are noticed
by polling one property every 2 s rather than by implementing
`IMMNotificationClient`: it cannot deadlock the audio path, and 2 s of staleness
is shorter than the gate tail it controls.

The overlay shows the answer in the strip as text, with no control next to it.

**Not tested:** plugging a real headset in. That needs someone at the machine. The
33 mapping checks in `test_endpoint.py` cover every value Core Audio can return,
and a scripted swap proves a change is noticed once and that a throwing callback
does not kill the watcher - but the physical event is unverified.
