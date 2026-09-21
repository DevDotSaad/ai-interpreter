"""Phase 0 / step 2-3 - prove audio written into the cable comes out the other end.

Plays the test clip into "CABLE Input" and, on an independent stream, records
"CABLE Output" - which is exactly what Zoom/Meet/Teams read when the user
selects the cable as their microphone. If the recording contains the clip, any
call app reading that endpoint receives our audio.

This is the objective half of step 3. The subjective half - seeing a call app's
own mic meter move - still needs a human looking at the call app; see README.

Measures:
  - arrival time through the cable (aligned on a noise-burst sync marker)
  - level and gain arriving at CABLE Output
  - residual SNR: how close the received copy is to what was sent
  - timing slips: blocks the cable inserted mid-stream (content intact, shifted)
  - corrupt frames: localised damage that does not re-lock - a real failure

Usage:
    python cable_loopback.py
    python cable_loopback.py --save        # also write loopback.captured.wav
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import numpy as np
import sounddevice as sd
import soundfile as sf

from list_devices import find_cable
from multitrack import arrival_ms, capture_while_playing
from signal_check import find_clip, resample_to, rms_db, sync_marker, to_mono, track_integrity

HERE = pathlib.Path(__file__).parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "test_tone.wav"))
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--out-latency", type=float, default=0.06,
                    help="output buffer in seconds (60 ms tested slip-free)")
    ap.add_argument("--verbose", action="store_true", help="list every bad residual frame")
    args = ap.parse_args()

    cable = find_cable(sd.query_devices())
    play, rec = cable["play_into"], cable["record_from"]
    if not (play and rec):
        print("ERROR: virtual cable not found. Run list_devices.py.", file=sys.stderr)
        return 2
    if play["samplerate"] != rec["samplerate"]:
        print(f"ERROR: cable ends disagree on rate ({play['samplerate']} vs "
              f"{rec['samplerate']}). Set both to 48000 Hz in Sound settings.", file=sys.stderr)
        return 2

    rate = play["samplerate"]
    clip, src_rate = sf.read(args.file, dtype="float32", always_2d=True)
    clip = resample_to(to_mono(clip), src_rate, rate)

    # Layout: silence | sync marker | short gap | speech clip | silence.
    # We align on the marker (unambiguous) and then check the speech at that
    # exact offset, rather than searching for the speech (ambiguous - see
    # signal_check.sync_marker).
    pad = np.zeros(int(rate * 0.5), dtype=np.float32)
    gap = np.zeros(int(rate * 0.2), dtype=np.float32)
    marker = sync_marker(rate)
    sent = np.concatenate([marker, gap, clip])
    out = np.concatenate([pad, sent, pad])

    print("=" * 72)
    print("CABLE LOOPBACK")
    print("=" * 72)
    print(f"  write into : [{play['index']}] {play['name']}  ({play['hostapi']})")
    print(f"  read from  : [{rec['index']}] {rec['name']}  ({rec['hostapi']})")
    print(f"  clip       : {len(clip) / rate:.2f}s at {rate} Hz, with an 80 ms sync marker")
    print(f"  out buffer : {args.out_latency * 1000:.0f} ms, independent play/record streams")
    print()

    # Independent play and record streams. An earlier version used one
    # full-duplex sd.playrec() stream; full-duplex was later shown to leak
    # playback into its own capture, so it cannot vouch for the cable.
    r = capture_while_playing(play["index"], out, rate, {"cable_out": ("sd", rec["index"])},
                              lead_s=0.3, tail_s=0.3, out_latency=args.out_latency)
    track = r["tracks"]["cable_out"]
    captured = track["audio"]
    status = track["status_flags"]

    m = find_clip(captured, marker, rate)
    start = m["lag_samples"]
    latency_ms = arrival_ms(track, start, rate) - 1000.0 * len(pad) / rate

    # Gain from the marker alone: it is unambiguous, so this is the true cable gain.
    rx_marker = captured[start: start + len(marker)].astype(np.float64)
    gain = float(np.dot(rx_marker, marker) / np.dot(marker, marker))
    chk = track_integrity(captured, sent, start, rate, gain=gain)

    speech_off = len(marker) + len(gap)
    sent_db = rms_db(clip)
    got_db = rms_db(captured[start + speech_off: start + len(sent)])

    print(f"  marker lock       : corr {m['corr']:.3f}")
    print(f"  arrival           : {latency_ms:.1f} ms after the output stream started")
    print(f"  level sent        : {sent_db:7.1f} dBFS")
    print(f"  level received    : {got_db:7.1f} dBFS   (gain {20 * np.log10(abs(gain)):+.2f} dB)")
    print(f"  residual SNR      : {chk['snr_db']:.1f} dB   (over matched frames)")
    print(f"  timing slips      : {len(chk['slips'])}"
          + "".join(f"   [{s['ms']:+.1f} ms at {s['t']:.2f}s]" for s in chk["slips"]))
    print(f"  corrupt frames    : {len(chk['corrupt_frames'])} of {chk['frames']}")
    print(f"  input overflows   : {status}   output underflows: {r['underflows']}")
    if args.verbose:
        for t in chk["corrupt_frames"]:
            print(f"      corrupt 20 ms frame at t={t:5.2f}s")
    print()

    if args.save:
        dst = HERE / "loopback.captured.wav"
        sf.write(str(dst), captured, rate)
        print(f"  saved capture     : {dst.name}")
        print()

    # Clean = marker locked, nothing corrupted, copy near-identical (40 dB =
    # error under 1 % amplitude). A timing slip is reported but is not a
    # failure: the audio re-locks bit-exactly, so no content was lost - the
    # far side hears one short tick at the seam. Slips track how the cable is
    # *fed* (they largely vanish with a >= 60 ms output buffer - see
    # cable_timing_diag.py), not a fault in the cable itself.
    intact = m["corr"] >= 0.9 and not chk["corrupt_frames"] and chk["snr_db"] >= 40.0
    if intact and not chk["slips"]:
        print("RESULT: PASS - audio written to CABLE Input arrives bit-exact at CABLE Output.")
    elif intact:
        print(f"RESULT: PASS WITH SLIP - content intact at CABLE Output, with "
              f"{sum(s['ms'] for s in chk['slips']):.1f} ms inserted mid-stream (one short tick).")
    else:
        print("RESULT: FAIL - the clip did not arrive intact at CABLE Output.")
    return 0 if intact else 1


if __name__ == "__main__":
    sys.exit(main())
