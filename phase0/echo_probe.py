"""Phase 0 / step 4 - measure the echo-loop risk.

The PRD (s14 "Audio echo/loop", s22.3) treats echo as a top product risk: if
translated voice we generate gets re-captured and re-translated, the session
degrades into a feedback loop. Before building the pipeline we need to know
*which* echo path is actually dangerous, because the mitigations differ.

  Path A - CABLE.    We write TTS into "CABLE Input" (outgoing voice to the
                     call). Does it reach the real microphone?
  Path B - SPEAKERS. PRD s22.1 plays translated voice to the user's own
                     output. If that is the laptop speakers, does the mic hear it?

Method - and why it is this elaborate. Earlier versions of this probe gave
wrong answers three different ways, each caught and fixed:
  - speech-vs-speech correlation mistook a person talking for our clip
  - sd.play() silently stopped a concurrent sd.rec(), recording zeros
  - one full-duplex sd.playrec() stream leaked playback into its own capture
So now:
  - detection uses a frequency sweep, which correlates with nothing but itself
  - playback happens in a SEPARATE PROCESS (player.py) - nothing shared
  - three independent tracks record at once: the mic, CABLE Output, and a
    WASAPI loopback tap of the speakers. The tap tells us whether the laptop
    speakers actually rendered anything, which identifies the route:

      mic hears it + speaker tap hears it  -> played by these laptop speakers
      mic hears it + speaker tap silent    -> some OTHER route (another device,
                                              or a render path the tap cannot see)
      mic does not hear it                 -> clean

The speech clip rides along after the sweep, and each mic capture is saved so
transcribe_captures.py can answer the question that matters: would STT
re-transcribe what leaked?

Usage:
    python echo_probe.py
    python echo_probe.py --runs 3
    python echo_probe.py --mic N --speakers N    # indices from list_devices.py
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import numpy as np
import sounddevice as sd
import soundfile as sf

from list_devices import find_cable, wasapi_twin
from multitrack import _SdTrack, arrival_ms, capture_while_subprocess_plays
from signal_check import find_clip, probe_chirp, resample_to, rms_db, to_mono

HERE = pathlib.Path(__file__).parent

# Our sweep counts as heard when it correlates well above what the quiet room
# produces by chance AND arrives at a physically plausible delay.
DETECT_FLOOR = 0.08
DETECT_X_CHANCE = 3.0
PLAUSIBLE_MS = (0.0, 1500.0)


def voiced_end(x: np.ndarray, rate: int, floor_db: float = -50.0) -> int:
    """Index just past the last voiced 10 ms frame (TTS files carry trailing silence)."""
    hop = int(rate * 0.010)
    for t in range(len(x) - hop, 0, -hop):
        if rms_db(x[t: t + hop]) > floor_db:
            return t + hop
    return len(x)


def tail_ms(cap: np.ndarray, end: int, rate: int, floor_db: float) -> float:
    """How long after `end` the capture stays more than 3 dB above the room floor."""
    hop = int(rate * 0.010)
    t = end
    while t + hop <= len(cap):
        if rms_db(cap[t: t + hop]) <= floor_db + 3.0:
            return 1000.0 * (t - end) / rate
        t += hop
    return 1000.0 * (len(cap) - end) / rate


def heard(track: dict, probe: np.ndarray, rate: int, chance: float) -> dict:
    m = find_clip(track["audio"], probe, rate)
    arr = arrival_ms(track, m["lag_samples"], rate)
    ok = (m["corr"] >= max(DETECT_FLOOR, DETECT_X_CHANCE * chance)
          and PLAUSIBLE_MS[0] <= arr <= PLAUSIBLE_MS[1])
    return {"corr": m["corr"], "arrival_ms": arr, "lag": m["lag_samples"], "heard": ok}


def run_path(name, out_dev, devs, rate, probe, clip, gap, baseline_db, chance, save_as):
    signal = np.concatenate([probe, gap, clip])
    r = capture_while_subprocess_plays(out_dev, signal, rate, {
        "mic": ("sd", devs["mic"]),
        "cable_out": ("sd", devs["cable_out"]),
        "speakers": ("loopback", None),
    })
    tr = r["tracks"]
    mic, cab, spk = (heard(tr[k], probe, rate, chance if k == "mic" else 0.02)
                     for k in ("mic", "cable_out", "speakers"))

    # Save the mic capture from the moment playback started, for transcription.
    start = max(0, int(-tr["mic"]["start_rel_s"] * rate))
    sf.write(str(HERE / save_as), tr["mic"]["audio"][start:], rate)

    speech_off = len(probe) + len(gap)
    shift = mic["lag"] + speech_off if mic["heard"] else start + speech_off
    level = rms_db(tr["mic"]["audio"][shift: shift + voiced_end(clip, rate)])

    print(f"    cable out   : sweep {cab['corr']:.3f}" +
          (f" at {cab['arrival_ms']:5.0f} ms" if cab["heard"] else "  (not present)"))
    print(f"    speaker tap : sweep {spk['corr']:.3f}" +
          (f" at {spk['arrival_ms']:5.0f} ms" if spk["heard"] else "  (laptop speakers silent)"))
    print(f"    mic         : sweep {mic['corr']:.3f}" +
          (f" at {mic['arrival_ms']:5.0f} ms" if mic["heard"] else "  (not heard)") +
          f"   (room chance {chance:.3f})")
    print(f"    mic level   : {level:7.1f} dBFS during speech   ({level - baseline_db:+.1f} dB vs room)")

    info = {"mic": mic, "cable": cab, "speakers": spk, "level_delta": level - baseline_db,
            "file": save_as}
    if not mic["heard"]:
        print(f"    verdict     : clean")
        return False, info

    if spk["heard"]:
        route = "laptop speakers"
        acoustic = mic["arrival_ms"] - spk["arrival_ms"]
        info["render_to_mic_ms"] = acoustic
        print(f"    route       : {route} - mic hears it {acoustic:.0f} ms after they render it")
    else:
        route = "not the laptop speakers (tap silent) - another device or a hidden render path"
        print(f"    route       : {route}")
    info["route"] = route
    # The tail can only be timed when the leak stands clearly above the room;
    # otherwise the "tail" is buried in room noise and would read as 0 ms.
    if level - baseline_db >= 6.0:
        tail = tail_ms(tr["mic"]["audio"], mic["lag"] + speech_off + voiced_end(clip, rate),
                       rate, baseline_db)
        info["tail_ms"] = tail
        print(f"    room tail   : {tail:.0f} ms after the last word until the mic is back"
              f" within 3 dB of the room")
    else:
        print(f"    room tail   : not measurable - the leak is not >= 6 dB above room noise")
    print(f"    verdict     : BLEED DETECTED")
    return True, info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "test_tone.wav"))
    ap.add_argument("--mic", type=int, default=None)
    ap.add_argument("--speakers", type=int, default=None)
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()

    clip_path = pathlib.Path(args.file)
    if not clip_path.exists():
        print(f"ERROR: {clip_path} not found. Run make_test_audio.py first.", file=sys.stderr)
        return 1

    cable = find_cable(sd.query_devices())
    if not (cable["play_into"] and cable["record_from"]):
        print("ERROR: virtual cable not found. Run list_devices.py.", file=sys.stderr)
        return 2
    devs = {
        "mic": args.mic if args.mic is not None else wasapi_twin(sd.default.device[0], "in"),
        "speakers": args.speakers if args.speakers is not None else wasapi_twin(sd.default.device[1], "out"),
        "cable_in": cable["play_into"]["index"],
        "cable_out": cable["record_from"]["index"],
    }
    rate = int(sd.query_devices(devs["mic"])["default_samplerate"])

    raw, src = sf.read(str(clip_path), dtype="float32", always_2d=True)
    clip = resample_to(to_mono(raw), src, rate)
    probe = probe_chirp(rate)
    gap = np.zeros(int(rate * 0.3), dtype=np.float32)

    print("=" * 72)
    print("PHASE 0 ECHO PROBE  (cross-process playback, independent streams)")
    print("=" * 72)
    for k in ("mic", "speakers", "cable_in", "cable_out"):
        print(f"  {k:9}: [{devs[k]}] {sd.query_devices(devs[k])['name']}")
    print()

    summary = {"A": [], "B": []}
    for n in range(1, args.runs + 1):
        if args.runs > 1:
            print(f"----- run {n} of {args.runs} -----")
        print("[1/3] Room baseline - nothing playing ...")
        t = _SdTrack(devs["mic"], rate)
        t.start()
        sd.sleep(3000)
        base = t.stop()
        sf.write(str(HERE / "baseline.captured.wav"), base, rate)
        baseline_db = rms_db(base)
        chance = find_clip(base, probe, rate)["corr"]
        print(f"    room level  : {baseline_db:7.1f} dBFS, sweep chance match {chance:.3f}")
        print()
        print("[2/3] Path A - CABLE: play into the virtual cable, listen on the real mic.")
        summary["A"].append(run_path("A", devs["cable_in"], devs, rate, probe, clip, gap,
                                     baseline_db, chance, "echo_pathA.captured.wav"))
        print()
        print("[3/3] Path B - SPEAKERS: play through the speakers, listen on the real mic.")
        summary["B"].append(run_path("B", devs["speakers"], devs, rate, probe, clip, gap,
                                     baseline_db, chance, "echo_pathB.captured.wav"))
        print()

    print("=" * 72)
    print("RESULT")
    print("=" * 72)
    for path, label in (("A", "Path A (cable)   "), ("B", "Path B (speakers)")):
        hits = [info for bled, info in summary[path] if bled]
        print(f"  {label}: heard by the mic in {len(hits)} of {len(summary[path])} run(s)")
        for info in hits:
            extra = (f", render->mic {info['render_to_mic_ms']:.0f} ms"
                     if "render_to_mic_ms" in info else "")
            print(f"      arrival {info['mic']['arrival_ms']:.0f} ms, "
                  f"{info['level_delta']:+.1f} dB over room{extra}; route: {info['route']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
