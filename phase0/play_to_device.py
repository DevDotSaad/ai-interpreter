"""Phase 0 / step 2b - play an audio file into a chosen playback device.

This is the minimal version of what Phase 2 will do with real TTS output: take
audio the app generated and push it into the virtual cable, so that a calling
app reading "CABLE Output" as its microphone hears it.

Resampling note: the cable endpoint has its own native sample rate (usually
44100 or 48000). WAV files from SAPI are typically 16000/22050. sounddevice
will NOT resample for us, so we do a cheap linear resample here. Phase 2 should
use a proper polyphase resample (scipy.signal.resample_poly, the same call the
the earlier listener already used on the capture side) - linear is fine for a
routing smoke test but will audibly alias on real speech.

Usage:
    python play_to_device.py --list
    python play_to_device.py --cable                 # auto-pick CABLE Input
    python play_to_device.py --device 14             # explicit index
    python play_to_device.py --cable --loop 5        # repeat 5x (for echo probing)
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

from list_devices import find_cable

HERE = pathlib.Path(__file__).parent


def resample_linear(data: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Cheap linear resample. Adequate for a routing test, not for production."""
    if src_rate == dst_rate:
        return data
    n_dst = int(round(len(data) * dst_rate / src_rate))
    src_idx = np.linspace(0, len(data) - 1, num=n_dst)
    if data.ndim == 1:
        return np.interp(src_idx, np.arange(len(data)), data).astype(np.float32)
    cols = [np.interp(src_idx, np.arange(len(data)), data[:, c]) for c in range(data.shape[1])]
    return np.stack(cols, axis=1).astype(np.float32)


def fit_channels(data: np.ndarray, want: int) -> np.ndarray:
    """Force the clip to the channel count the device expects."""
    if data.ndim == 1:
        data = data[:, None]
    have = data.shape[1]
    if have == want:
        return data
    if have == 1:
        return np.repeat(data, want, axis=1)       # mono -> N
    if want == 1:
        return data.mean(axis=1, keepdims=True)    # N -> mono
    if have > want:
        return data[:, :want]
    pad = np.zeros((data.shape[0], want - have), dtype=data.dtype)
    return np.concatenate([data, pad], axis=1)


def resolve_device(args) -> int:
    if args.device is not None:
        return args.device
    if args.cable:
        cable = find_cable(sd.query_devices())
        if not cable["play_into"]:
            print("ERROR: no 'CABLE Input' playback endpoint found.", file=sys.stderr)
            print("       Install VB-Audio Virtual Cable, then re-run list_devices.py.",
                  file=sys.stderr)
            sys.exit(2)
        return cable["play_into"]["index"]
    return sd.default.device[1]  # system default playback


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "test_tone.wav"))
    ap.add_argument("--device", type=int, default=None, help="playback device index")
    ap.add_argument("--cable", action="store_true", help="auto-select the virtual cable")
    ap.add_argument("--loop", type=int, default=1, help="how many times to play")
    ap.add_argument("--gap", type=float, default=1.0, help="seconds of silence between loops")
    ap.add_argument("--list", action="store_true", help="list playback devices and exit")
    args = ap.parse_args()

    if args.list:
        for i, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] > 0:
                print(f"  [{i:>3}] {d['name']}  (out:{d['max_output_channels']})")
        return 0

    path = pathlib.Path(args.file)
    if not path.exists():
        print(f"ERROR: {path} not found. Run make_test_audio.py first.", file=sys.stderr)
        return 1

    data, src_rate = sf.read(str(path), dtype="float32", always_2d=True)
    device = resolve_device(args)
    info = sd.query_devices(device)
    dst_rate = int(info["default_samplerate"])
    channels = int(info["max_output_channels"])

    data = resample_linear(data, src_rate, dst_rate)
    data = fit_channels(data, channels)
    duration = len(data) / dst_rate

    print(f"file   : {path.name}  ({src_rate} Hz -> {dst_rate} Hz, {duration:.2f}s)")
    print(f"device : [{device}] {info['name']}  ({channels} ch)")
    print(f"loops  : {args.loop}")
    print()

    for n in range(1, args.loop + 1):
        print(f"  playing {n}/{args.loop} ... ", end="", flush=True)
        sd.play(data, samplerate=dst_rate, device=device, blocking=True)
        print("done")
        if n < args.loop:
            time.sleep(args.gap)

    print("\nPlayback finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
