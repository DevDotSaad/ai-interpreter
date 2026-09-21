"""Standalone player, run as a separate process by the measurement scripts.

Why a separate process: two in-process shortcuts gave contaminated results
during Phase 0 (see multitrack.py). Playing from another process guarantees
the recorder's streams share nothing with the player's.

Prints "T_PLAY <perf_counter>" when the output stream starts. On Windows
time.perf_counter() is QueryPerformanceCounter - system-wide - so the recorder
can compare it with its own timestamps.

Usage:
    python player.py --device 14 --file signal.wav [--wait 0.8] [--latency 0.06]
"""

from __future__ import annotations

import argparse
import sys
import time

import numpy as np
import sounddevice as sd
import soundfile as sf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", type=int, required=True)
    ap.add_argument("--file", required=True, help="mono WAV at the device's rate")
    ap.add_argument("--wait", type=float, default=0.8, help="seconds to wait before playing")
    ap.add_argument("--latency", type=float, default=0.06,
                    help="output buffer in seconds; 60 ms was the knee for slip-free "
                         "playback into the cable on the dev machine")
    args = ap.parse_args()

    sig, rate = sf.read(args.file, dtype="float32")
    ch = int(sd.query_devices(args.device)["max_output_channels"])
    out = sd.OutputStream(device=args.device, samplerate=rate, channels=ch,
                          dtype="float32", latency=args.latency)
    time.sleep(args.wait)
    out.start()
    t_play = time.perf_counter()
    out.write(np.repeat(sig[:, None], ch, axis=1))
    out.stop()
    out.close()
    print(f"T_PLAY {t_play:.6f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
