"""Phase 0 / step 1 - enumerate Windows audio endpoints and report virtual-cable status.

Run this before and after installing VB-Audio Virtual Cable. It answers three
questions the rest of Phase 0 depends on:

  1. Is a virtual cable installed at all?
  2. Which device index is "CABLE Input"  (a PLAYBACK device - we write TTS into it)?
  3. Which device index is "CABLE Output" (a RECORDING device - Zoom reads its mic from it)?

The naming is confusing on purpose, so be careful: from Windows' point of view
the cable is a virtual sound card. Its *Input* is the jack you plug a source
into (so the app writes there), and its *Output* is the jack a recorder listens
to (so Zoom listens there). They are two ends of the same pipe.

Usage:
    python list_devices.py
    python list_devices.py --json      # machine-readable, used by the other scripts
"""

from __future__ import annotations

import argparse
import json
import sys

import sounddevice as sd

# Substrings that identify a virtual cable endpoint. VB-Audio names its
# endpoints "CABLE Input (VB-Audio Virtual Cable)" / "CABLE Output (...)".
# Voicemeeter is listed too because some users already have it and it provides
# the same capability - we do not require it, but we should recognise it.
VIRTUAL_HINTS = ("cable", "vb-audio", "voicemeeter", "virtual audio")


def describe(index: int, dev: dict, default_in: int, default_out: int) -> str:
    tags = []
    if dev["max_input_channels"] > 0:
        tags.append(f"in:{dev['max_input_channels']}")
    if dev["max_output_channels"] > 0:
        tags.append(f"out:{dev['max_output_channels']}")
    if index == default_in:
        tags.append("DEFAULT-IN")
    if index == default_out:
        tags.append("DEFAULT-OUT")
    hostapi = sd.query_hostapis(dev["hostapi"])["name"]
    return f"  [{index:>3}] {dev['name']}  ({hostapi})  [{', '.join(tags)}]"


def find_cable(devices) -> dict:
    """Return the playback ('input' end) and capture ('output' end) of the cable."""
    play_into = None   # we PLAY into this -> "CABLE Input", has output channels
    record_from = None  # Zoom/we RECORD from this -> "CABLE Output", has input channels

    for i, d in enumerate(devices):
        name = d["name"].lower()
        if not any(h in name for h in VIRTUAL_HINTS):
            continue
        # "CABLE Input" is a playback endpoint -> exposes output channels.
        if "cable input" in name and d["max_output_channels"] > 0 and play_into is None:
            play_into = {"index": i, "name": d["name"], "channels": d["max_output_channels"],
                         "samplerate": int(d["default_samplerate"])}
        # "CABLE Output" is a recording endpoint -> exposes input channels.
        if "cable output" in name and d["max_input_channels"] > 0 and record_from is None:
            record_from = {"index": i, "name": d["name"], "channels": d["max_input_channels"],
                           "samplerate": int(d["default_samplerate"])}

    return {"play_into": play_into, "record_from": record_from}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON only")
    args = ap.parse_args()

    devices = sd.query_devices()
    try:
        default_in, default_out = sd.default.device
    except Exception:
        default_in = default_out = -1

    cable = find_cable(devices)
    virtual_named = [
        {"index": i, "name": d["name"]}
        for i, d in enumerate(devices)
        if any(h in d["name"].lower() for h in VIRTUAL_HINTS)
    ]

    if args.json:
        json.dump({"cable": cable, "virtual_endpoints": virtual_named}, sys.stdout, indent=2)
        print()
        return 0 if (cable["play_into"] and cable["record_from"]) else 2

    print("=" * 72)
    print("ALL AUDIO DEVICES")
    print("=" * 72)
    for i, d in enumerate(devices):
        print(describe(i, d, default_in, default_out))

    print()
    print("=" * 72)
    print("VIRTUAL CABLE STATUS")
    print("=" * 72)
    if not virtual_named:
        print("  NOT INSTALLED - no virtual-cable endpoint found.")
        print("  Phase 0 cannot complete until VB-Audio Virtual Cable is installed.")
        return 2

    ok = True
    if cable["play_into"]:
        c = cable["play_into"]
        print(f"  PLAY INTO   -> [{c['index']}] {c['name']}")
        print(f"                 (the app writes translated TTS here)")
    else:
        print("  PLAY INTO   -> MISSING ('CABLE Input' playback endpoint not found)")
        ok = False

    if cable["record_from"]:
        c = cable["record_from"]
        print(f"  RECORD FROM -> [{c['index']}] {c['name']}")
        print(f"                 (select this as the microphone inside Zoom/Meet/Teams)")
    else:
        print("  RECORD FROM -> MISSING ('CABLE Output' recording endpoint not found)")
        ok = False

    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
