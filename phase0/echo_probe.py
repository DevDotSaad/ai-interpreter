"""Phase 0 / step 4 - measure the echo-loop risk.

The PRD (s14 "Audio echo/loop", s22.3) treats echo as a top product risk: if
translated voice we generate gets re-captured and re-translated, the session
degrades into a feedback loop. Before building the pipeline we need to know
*which* echo path is actually dangerous, because the mitigations are different.

There are two distinct paths, and they are NOT equally risky:

  Path A - DIGITAL bleed.
      We write TTS into "CABLE Input". Does that audio appear in the real
      microphone's capture stream?
      Expected: NO. They are separate Windows endpoints; nothing routes one to
      the other. If this ever shows bleed, the machine has a "listen to this
      device" or Stereo Mix setting enabled and the fix is configuration.

  Path B - ACOUSTIC bleed.
      Translated voice for the *user* is played to their speakers (PRD s22.1:
      "TTS -> User headphones"). The real mic is in the same room. Does the mic
      hear it?
      Expected: YES on speakers, NO (or far weaker) on headphones. This is the
      real risk, and it is why the PRD says "Recommend headphones".

This script measures both against a room-noise baseline, so the answer is a
number rather than an impression.

Usage:
    python echo_probe.py                 # runs baseline + Path A + Path B
    python echo_probe.py --skip-acoustic # baseline + Path A only (quiet room / no speakers)
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import threading
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

from list_devices import find_cable
from play_to_device import fit_channels, resample_linear

HERE = pathlib.Path(__file__).parent

# A capture is called "bleed" when it rises this far above the room-noise floor.
# 6 dB is a doubling in amplitude - comfortably outside normal noise drift, and
# well below the ~20 dB you see when a speaker is genuinely audible to the mic.
BLEED_DB_THRESHOLD = 6.0

# If the mic gets *quieter* than the baseline while we are supposedly playing
# audio out loud, the speaker almost certainly emitted nothing - muted, volume
# near zero, or the stream went to a different endpoint (a connected Bluetooth
# headset is the usual culprit). Reporting that as "no echo" would be a false
# pass, so it is called out as inconclusive instead.
NO_SIGNAL_DB_THRESHOLD = -1.0


def rms_db(x: np.ndarray) -> float:
    """RMS of a float32 buffer in dBFS. Silence floors at -120."""
    if x.size == 0:
        return -120.0
    r = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20.0 * np.log10(r) if r > 1e-6 else -120.0


def record(seconds: float, device: int, samplerate: int, channels: int) -> np.ndarray:
    buf = sd.rec(int(seconds * samplerate), samplerate=samplerate,
                 channels=channels, device=device, dtype="float32")
    sd.wait()
    return buf.mean(axis=1) if buf.ndim > 1 else buf


class Playback:
    """Plays on a worker thread and remembers whether the stream actually started.

    This matters more than it looks: if the endpoint refuses the stream (busy,
    exclusive-mode, or a WDM-KS quirk) then nothing is emitted, the mic records
    silence, and a naive probe happily reports "no echo". That is a false pass
    on the single most important question in Phase 0, so a failed playback must
    invalidate the measurement rather than quietly produce a clean verdict.
    """

    def __init__(self, data: np.ndarray, samplerate: int, device: int):
        self.error: Exception | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._args = (data, samplerate, device)
        self._thread.start()

    def _run(self):
        data, samplerate, device = self._args
        try:
            sd.play(data, samplerate=samplerate, device=device, blocking=True)
        except Exception as exc:
            self.error = exc

    def join(self, timeout: float = 2.0) -> bool:
        """Wait for playback; return True only if it genuinely played."""
        self._thread.join(timeout=timeout)
        return self.error is None


def play_async(data: np.ndarray, samplerate: int, device: int) -> Playback:
    return Playback(data, samplerate, device)


def prepare_clip(path: pathlib.Path, device: int):
    data, src_rate = sf.read(str(path), dtype="float32", always_2d=True)
    info = sd.query_devices(device)
    rate = int(info["default_samplerate"])
    data = fit_channels(resample_linear(data, src_rate, rate), int(info["max_output_channels"]))
    return data, rate, len(data) / rate


def verdict(level: float, baseline: float, played: bool, error, acoustic: bool = False) -> bool | None:
    """True = bleed, False = clean, None = measurement invalid."""
    delta = level - baseline
    if not played:
        print(f"    mic level   : {level:7.1f} dBFS   ({delta:+.1f} dB vs baseline)")
        print(f"    INVALID - playback never started, so the mic recorded silence.")
        print(f"              {error}")
        return None
    if acoustic and delta <= NO_SIGNAL_DB_THRESHOLD:
        print(f"    mic level   : {level:7.1f} dBFS   ({delta:+.1f} dB vs baseline)")
        print(f"    INCONCLUSIVE - mic got quieter while audio was supposedly playing,")
        print(f"                   so the speaker emitted nothing measurable. Check that")
        print(f"                   output is not routed to a headset, unmute, and raise")
        print(f"                   volume to a normal call level, then re-run.")
        return None
    bled = delta >= BLEED_DB_THRESHOLD
    mark = "BLEED DETECTED" if bled else "clean"
    print(f"    mic level   : {level:7.1f} dBFS   ({delta:+.1f} dB vs baseline)  -> {mark}")
    return bled


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "test_tone.wav"))
    ap.add_argument("--mic", type=int, default=None, help="mic device index (default: system default)")
    ap.add_argument("--speakers", type=int, default=None, help="speaker index (default: system default)")
    ap.add_argument("--skip-acoustic", action="store_true", help="skip the Path B speaker test")
    args = ap.parse_args()

    clip = pathlib.Path(args.file)
    if not clip.exists():
        print(f"ERROR: {clip} not found. Run make_test_audio.py first.", file=sys.stderr)
        return 1

    mic = args.mic if args.mic is not None else sd.default.device[0]
    speakers = args.speakers if args.speakers is not None else sd.default.device[1]
    mic_info = sd.query_devices(mic)
    mic_rate = int(mic_info["default_samplerate"])
    mic_ch = min(2, int(mic_info["max_input_channels"])) or 1

    cable = find_cable(sd.query_devices())
    cable_play = cable["play_into"]

    print("=" * 72)
    print("PHASE 0 ECHO PROBE")
    print("=" * 72)
    print(f"  mic      : [{mic}] {mic_info['name']}")
    print(f"  speakers : [{speakers}] {sd.query_devices(speakers)['name']}")
    print(f"  cable in : " + (f"[{cable_play['index']}] {cable_play['name']}"
                              if cable_play else "NOT INSTALLED"))
    print()

    # ---------------------------------------------------------------- baseline
    print("[1/3] Room-noise baseline - stay quiet for 3 seconds ...")
    baseline = rms_db(record(3.0, mic, mic_rate, mic_ch))
    print(f"    baseline    : {baseline:7.1f} dBFS")
    print()

    results = {}

    # ------------------------------------------------------ Path A: digital
    print("[2/3] Path A - DIGITAL: play into the virtual cable, listen on the real mic.")
    if not cable_play:
        print("    SKIPPED - virtual cable not installed.")
        results["digital"] = None
    else:
        data, rate, dur = prepare_clip(clip, cable_play["index"])
        print(f"    playing {dur:.1f}s into '{cable_play['name']}' while recording the mic ...")
        pb = play_async(data, rate, cable_play["index"])
        level = rms_db(record(dur + 0.3, mic, mic_rate, mic_ch))
        results["digital"] = verdict(level, baseline, pb.join(), pb.error)
    print()

    # ----------------------------------------------------- Path B: acoustic
    print("[3/3] Path B - ACOUSTIC: play through the speakers, listen on the real mic.")
    if args.skip_acoustic:
        print("    SKIPPED - --skip-acoustic was passed.")
        results["acoustic"] = None
    else:
        data, rate, dur = prepare_clip(clip, speakers)
        print(f"    playing {dur:.1f}s out loud while recording the mic ...")
        pb = play_async(data, rate, speakers)
        level = rms_db(record(dur + 0.3, mic, mic_rate, mic_ch))
        results["acoustic"] = verdict(level, baseline, pb.join(), pb.error, acoustic=True)
    print()

    # ------------------------------------------------------------- summary
    print("=" * 72)
    print("RESULT")
    print("=" * 72)

    d, a = results["digital"], results["acoustic"]

    if d is None and not cable_play:
        print("  Path A (digital) : NOT TESTED - install the virtual cable and re-run.")
    elif d is None:
        print("  Path A (digital) : INVALID - playback failed; result means nothing.")
    elif d:
        print("  Path A (digital) : BLEED - the cable is reaching the mic capture stream.")
        print("                     Check Sound > Recording > Microphone > Listen tab,")
        print("                     and disable 'Stereo Mix' / 'Listen to this device'.")
    else:
        print("  Path A (digital) : CLEAN - cable audio does not enter the mic stream.")
        print("                     Per-source routing alone prevents the digital loop.")

    if a is None and args.skip_acoustic:
        print("  Path B (acoustic): NOT TESTED - --skip-acoustic was passed.")
    elif a is None:
        print("  Path B (acoustic): INCONCLUSIVE - no measurable sound reached the mic.")
        print("                     Nothing was proven either way. Put output on the")
        print("                     laptop speakers at normal call volume and re-run.")
    elif a:
        print("  Path B (acoustic): BLEED - the mic hears what the speakers play.")
        print("                     This is the real echo risk. Mitigations required:")
        print("                       - recommend headphones (PRD s22.3)")
        print("                       - gate outgoing STT while translated TTS is playing")
        print("                       - tag generated audio and never feed it back to STT")
    else:
        print("  Path B (acoustic): CLEAN at this volume - but do not assume it is safe;")
        print("                     re-test at normal call volume before trusting it.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
