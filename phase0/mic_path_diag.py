"""Phase 0 diagnostic - is the laptop's own mic processing creating an echo path?

During Phase 0, audio played ONLY into the virtual cable showed up in the real
microphone ~450 ms later, while a loopback tap proved the laptop speakers were
silent and no app was reading the cable. Evidence that it came from the
shared-mode mic processing chain (driver effects / echo canceller), not the room:

  - its strength did not change when speaker volume was halved
  - it behaved adaptively: it decayed over back-to-back cable-only runs and
    came back after speaker playback retrained things (mode: adapt)
  - it vanished - together with ~250 ms of extra mic latency - right after the
    mic was opened once in WASAPI exclusive mode, which forces Windows to
    restart that processing chain (mode: bypass)

Modes (all playback runs in a separate process):
  adapt   6x cable-only, 2x speakers, 3x cable-only; watch the cable leak
  bypass  cable playback with the mic captured shared vs exclusive
  pathb   speaker playback with the mic captured shared vs exclusive

NOTE: opening the mic in exclusive mode resets its processing chain as a side
effect. Run `adapt` first if you want to observe the drifted state.

Usage:
    python mic_path_diag.py adapt|bypass|pathb
"""
import sys, time, numpy as np, sounddevice as sd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import multitrack
from multitrack import _SdTrack, capture_while_subprocess_plays, arrival_ms
from list_devices import find_cable
from signal_check import probe_chirp, find_clip

RATE, MIC, SPK = 48000, 18, 16
cab = find_cable(sd.query_devices())
CABLE_IN = cab["play_into"]["index"]
probe = probe_chirp(RATE)
sig = np.concatenate([probe, np.zeros(RATE // 2, np.float32)])

class ExclusiveTrack(_SdTrack):
    """Mic in WASAPI exclusive mode: bypasses the Windows audio engine and its
    processing objects (APOs) - e.g. Waves/Realtek effects."""
    def __init__(self, device, rate):
        last = None
        for ch in (2, 4, 1):
            for dt in ("int16", "int32", "float32"):
                try:
                    self.channels = ch; self.blocks = []; self.t0 = None; self.status_flags = 0
                    self._dt = dt
                    self.stream = sd.InputStream(device=device, samplerate=rate, channels=ch, dtype=dt,
                                                 callback=self._cb, blocksize=480,
                                                 extra_settings=sd.WasapiSettings(exclusive=True))
                    self.fmt = f"{ch}ch {dt}"
                    return
                except Exception as e:
                    last = e
        raise RuntimeError(f"exclusive mode unavailable: {last}")
    def _cb(self, indata, frames, time_info, status):
        if self.t0 is None:
            self.t0 = time.perf_counter() - frames / self.stream.samplerate
        x = indata.astype(np.float32)
        if self._dt == "int16": x /= 32768.0
        elif self._dt == "int32": x /= 2147483648.0
        self.blocks.append(x)

def once(out_dev, exclusive=False):
    orig = multitrack._SdTrack
    if exclusive:
        multitrack._SdTrack = ExclusiveTrack
    try:
        r = capture_while_subprocess_plays(out_dev, sig, RATE, {"mic": ("sd", MIC)}, tail_s=1.2)
    finally:
        multitrack._SdTrack = orig
    t = r["tracks"]["mic"]
    m = find_clip(t["audio"], probe, RATE)
    return m["corr"], arrival_ms(t, m["lag_samples"], RATE)

mode = sys.argv[1] if len(sys.argv) > 1 else ""
if mode == "adapt":
    plan = ["A"] * 6 + ["B"] * 2 + ["A"] * 3
    for i, p in enumerate(plan, 1):
        c, a = once(CABLE_IN if p == "A" else SPK)
        print(f"  {i:2d}. Path {p}: mic sweep match {c:.3f} at {a:5.0f} ms", flush=True)
elif mode == "bypass":
    try:
        probe_track = ExclusiveTrack(MIC, RATE); print(f"  exclusive format: {probe_track.fmt}"); probe_track.stream.close()
    except Exception as e:
        print(f"  {e}"); sys.exit(1)
    for i in range(1, 4):
        for excl in (False, True):
            c, a = once(CABLE_IN, exclusive=excl)
            print(f"  round {i} Path A, mic {'EXCLUSIVE' if excl else 'shared   '}: sweep match {c:.3f} at {a:5.0f} ms", flush=True)
        c, a = once(SPK)   # keep the canceller trained between rounds
        print(f"  round {i} Path B (retrain), mic shared   : sweep match {c:.3f} at {a:5.0f} ms", flush=True)
elif mode == "pathb":
    for i in range(1, 3):
        for excl in (False, True):
            c, a = once(SPK, exclusive=excl)
            print(f"  round {i} Path B, mic {'EXCLUSIVE' if excl else 'shared   '}: sweep match {c:.3f} at {a:5.0f} ms", flush=True)
else:
    print(__doc__)
    sys.exit(2)
