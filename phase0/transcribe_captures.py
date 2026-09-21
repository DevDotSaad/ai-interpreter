"""Phase 0 / step 4b - would the leaked audio actually be re-transcribed?

A level or correlation number says our audio reached the mic. What the echo
loop risk really depends on is whether the STT engine turns that leak into
text - because text is what gets re-translated and spoken again. So this runs
the saved captures through faster-whisper, the engine the product will use,
and checks how many words of the known test phrase come back out.

Each capture is transcribed twice:
  - with VAD   - how the live pipeline will run (silence is skipped)
  - without VAD - worst case, the raw capture

Inputs (written by make_test_audio.py / echo_probe.py / cable_loopback.py):
  test_tone.wav              the reference clip, as sent
  baseline.captured.wav      quiet room, nothing playing
  echo_pathA.captured.wav    mic while playing into the cable
  echo_pathB.captured.wav    mic while playing through the speakers
  loopback.captured.wav      CABLE Output - what a call app would receive

Usage:
    python -m pip install -r requirements-stt.txt     # once; downloads ~145 MB model on first run
    python transcribe_captures.py
    python transcribe_captures.py --model tiny
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
import time

import soundfile as sf

HERE = pathlib.Path(__file__).parent

FILES = [
    ("reference (as sent)", "test_tone.wav"),
    ("quiet room baseline", "baseline.captured.wav"),
    ("Path A: mic, cable playing", "echo_pathA.captured.wav"),
    ("Path B: mic, speakers playing", "echo_pathB.captured.wav"),
    ("CABLE Output (call app's view)", "loopback.captured.wav"),
]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def recovered(ref: list[str], got: list[str]) -> float:
    """Fraction of reference words that appear in the transcript (order-free)."""
    if not ref:
        return 0.0
    pool = list(got)
    hit = 0
    for w in ref:
        if w in pool:
            pool.remove(w)
            hit += 1
    return hit / len(ref)


def transcribe(model, path: pathlib.Path, vad: bool) -> tuple[str, float, float]:
    t0 = time.perf_counter()
    segs, _ = model.transcribe(str(path), language="en", beam_size=1, vad_filter=vad,
                               condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segs).strip()
    elapsed = time.perf_counter() - t0
    return text, elapsed, sf.info(str(path)).duration


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="base",
                    help="faster-whisper model; 'base' is the Phase 1 pick for this machine")
    args = ap.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("faster-whisper is not installed: pip install -r requirements-stt.txt", file=sys.stderr)
        return 2

    print(f"loading faster-whisper '{args.model}' (int8, CPU) ...")
    t0 = time.perf_counter()
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    print(f"loaded in {time.perf_counter() - t0:.1f}s\n")

    # Score against what Whisper hears in the clean clip, not the typed phrase:
    # that normalises formatting ("seven seven seven" vs "777") out of the score.
    ref_path = HERE / FILES[0][1]
    if not ref_path.exists():
        print(f"missing {ref_path.name} - run make_test_audio.py first", file=sys.stderr)
        return 1
    ref_words = words(transcribe(model, ref_path, vad=False)[0])
    print(f"reference words ({len(ref_words)}): {' '.join(ref_words)}\n")

    for label, name in FILES:
        path = HERE / name
        if not path.exists():
            print(f"[{label}]  (missing {name} - skipped)\n")
            continue
        print(f"[{label}]  {name}")
        for vad in (True, False):
            text, elapsed, dur = transcribe(model, path, vad)
            got = words(text)
            score = recovered(ref_words, got)
            tag = "VAD on " if vad else "VAD off"
            print(f"    {tag}: {score * 100:5.1f}% of test words recovered   "
                  f"(RTF {elapsed / max(dur, 1e-6):.2f}: {elapsed:.1f}s for {dur:.1f}s audio)")
            print(f"             \"{text[:160]}\"" if text else "             (no text)")
        print()
    print("RTF = processing time / audio duration. Below 1.0 keeps up with real time.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
