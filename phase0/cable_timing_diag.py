"""Phase 0 diagnostic - does audio fed into the cable arrive with timing slips?

Plays continuous fixed-seed white noise into CABLE Input, records CABLE Output
on an independent stream, and re-measures the arrival delay in 100 ms windows.
Noise has no periodicity, so every window's delay is unambiguous (unlike speech
- see signal_check.sync_marker). The delay trace shows:

  - flat line          -> no slips
  - a step             -> a block of samples dropped (delay shrinks) or
                          inserted (delay grows) at that moment
  - a steady slope     -> the two ends run on different clocks (drift)

What it found on the dev machine: with PortAudio's default ~22 ms output
buffer, most 20 s streams pick up several +8 ms insertions (occasionally a
larger stall). A 60 ms buffer cuts that to roughly one insertion per 20 s,
each a whole number of 10 ms WASAPI periods - the signature of the writer
missing periods on a loaded machine, not of a fault in the cable. Results
for each feeding strategy are in RESULTS.md.

(An earlier version measured through one full-duplex sd.playrec() stream and
concluded "the cable inserts ~10 ms once per stream". Full-duplex was later
shown to contaminate captures; that conclusion was withdrawn.)

Usage:
    python cable_timing_diag.py                        # 6 s of noise, one run
    python cable_timing_diag.py --runs 5 --seconds 20
    python cable_timing_diag.py --out-latency 0.06     # output buffer in seconds
"""

from __future__ import annotations

import argparse
import sys

import numpy as np
import sounddevice as sd

from list_devices import find_cable
from multitrack import capture_while_playing
from signal_check import find_clip


def one_run(play: dict, rec: dict, seconds: float, window_ms: float, out_latency,
            callback_output: bool = False) -> dict:
    """Play noise into the cable and record CABLE Output on independent streams.

    Independent streams matter: an earlier version used one full-duplex
    sd.playrec() stream, and full-duplex was later shown to contaminate
    captures - so slips seen that way could not be pinned on the cable itself.
    """
    rate = play["samplerate"]
    rng = np.random.default_rng(7)
    noise = (0.1 * rng.standard_normal(int(rate * seconds))).astype(np.float32)
    r = capture_while_playing(play["index"], noise, rate,
                              {"cable_out": ("sd", rec["index"])}, lead_s=0.4, tail_s=0.6,
                              out_latency=out_latency, callback_output=callback_output)
    tr = r["tracks"]["cable_out"]
    cap = tr["audio"]

    # Lock on the first second, then track each window around the PREVIOUS
    # window's delay, so accumulated drift cannot walk out of the search range.
    delay = find_clip(cap, noise[: rate], rate)["lag_samples"]
    win = int(rate * window_ms / 1000)
    search = int(rate * 0.03)
    trace = []
    for start in range(0, len(noise) - win + 1, win):
        ref = noise[start: start + win]
        lo = max(0, delay + start - search)
        hi = min(len(cap), delay + start + win + search)
        if hi - lo < win:
            break
        m = find_clip(cap[lo:hi], ref, rate)
        if m["corr"] < 0.5:
            # Lost lock: a jump bigger than the narrow window (a scheduling
            # stall on a loaded machine can do this). Re-acquire over +-300 ms
            # before concluding the audio is actually gone.
            wide = int(rate * 0.3)
            lo = max(0, delay + start - wide)
            hi = min(len(cap), delay + start + win + wide)
            m = find_clip(cap[lo:hi], ref, rate)
        if m["corr"] >= 0.5:                 # only follow confident locks
            delay = lo + m["lag_samples"] - start
        trace.append((start / rate, lo + m["lag_samples"] - start, m["corr"]))
    return {"rate": rate, "trace": trace, "start_rel_s": tr["start_rel_s"],
            "underflows": r["underflows"], "overflows": tr["status_flags"],
            "out_latency_ms": r["out_latency_ms"]}


def summarise(trace, rate) -> tuple[list, str]:
    """Collapse the per-window delay trace into segments of constant delay."""
    segs = []
    lost = [t for t, d, c in trace if c < 0.5]
    trace = [(t, d, c) for t, d, c in trace if c >= 0.5]   # unlocked windows carry no delay info
    for t, d, c in trace:
        if segs and abs(d - segs[-1]["delay"]) <= 2:     # +-2 samples = same segment
            segs[-1]["end"] = t
            segs[-1]["min_corr"] = min(segs[-1]["min_corr"], c)
        else:
            segs.append({"start": t, "end": t, "delay": d, "min_corr": c})
    if not segs:
        return [], f"NO LOCK - the noise was never found in the capture ({len(lost)} windows)"
    if len(segs) == 1:
        verdict = "NO SLIP"
    else:
        steps = [segs[i + 1]["delay"] - segs[i]["delay"] for i in range(len(segs) - 1)]
        verdict = "SLIP x{}: ".format(len(steps)) + ", ".join(
            f"{'+' if s > 0 else ''}{s} smp ({1000 * s / rate:+.1f} ms) at {segs[i + 1]['start']:.1f}s"
            for i, s in enumerate(steps))
    if lost:
        verdict += f"  [{len(lost)} x 100 ms windows unmatched, first at {lost[0]:.1f}s]"
    return segs, verdict


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=6.0)
    ap.add_argument("--window-ms", type=float, default=100.0)
    ap.add_argument("--verbose", action="store_true", help="print each constant-delay segment")
    ap.add_argument("--out-latency", default="low", help="output buffering: low, high, or seconds")
    ap.add_argument("--callback", action="store_true",
                    help="feed output from PortAudio's audio thread instead of blocking writes")
    args = ap.parse_args()

    cable = find_cable(sd.query_devices())
    play, rec = cable["play_into"], cable["record_from"]
    if not (play and rec):
        print("ERROR: virtual cable not found.", file=sys.stderr)
        return 2

    print(f"cable: [{play['index']}] -> [{rec['index']}]  {play['samplerate']} Hz  "
          f"{args.seconds:.0f}s noise, {args.window_ms:.0f} ms windows, independent streams, "
          f"{'callback' if args.callback else 'blocking-write'} output")
    slipped = 0
    for n in range(1, args.runs + 1):
        lat = args.out_latency if args.out_latency in ("low", "high") else float(args.out_latency)
        r = one_run(play, rec, args.seconds, args.window_ms, lat, args.callback)
        segs, verdict = summarise(r["trace"], r["rate"])
        first_ms = 1000 * (r["start_rel_s"] + segs[0]["delay"] / r["rate"]) if segs else float("nan")
        print(f"  run {n}: out buffer {r['out_latency_ms']:.0f} ms, underflows {r['underflows']}, "
              f"input overflows {r['overflows']}, arrives {first_ms:.1f} ms -> {verdict}")
        if args.verbose:
            for s in segs:
                print(f"      {s['start']:5.1f}-{s['end']:5.1f}s  delay {s['delay']:+6d} smp "
                      f"({1000 * s['delay'] / r['rate']:+7.1f} ms)  min corr {s['min_corr']:.3f}")
        slipped += len(segs) > 1

    print(f"\n{slipped} of {args.runs} runs slipped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
