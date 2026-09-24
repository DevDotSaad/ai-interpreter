"""Checks for utterance segmentation, runnable without any model or audio.

These exist because of a live run on continuous French that collapsed into a
stream of 0.4s fragments. Every test that existed at the time passed, because
they all fed one isolated clip and then stopped - which is precisely the case
the bug could not occur in.

    python services/local-worker/tests/test_segmenter.py
"""

from __future__ import annotations

import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from interpreter import stt  # noqa: E402
from interpreter.audio_in import TARGET_RATE  # noqa: E402

FAILURES: list[str] = []
BLOCK_S = 0.1
SPEECH = np.full(int(TARGET_RATE * BLOCK_S), 0.1, dtype=np.float32)
SILENCE = np.zeros(int(TARGET_RATE * BLOCK_S), dtype=np.float32)


def check(name: str, got, want) -> None:
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        print(f"           got  {got!r}")
        print(f"           want {want!r}")
        FAILURES.append(name)


def feed(seg, blocks, clock, block=SPEECH):
    """Push n blocks on a consistent capture clock; return (cuts, clock)."""
    cuts = []
    for _ in range(blocks):
        out = seg.push(block, clock)
        if out is not None:
            cuts.append(out)
        clock += BLOCK_S
    return cuts, clock


def fresh(clock=100.0):
    """A segmenter that has heard some background, as it always has in life.

    The noise floor is learned from the quietest recent block, so a segmenter
    fed nothing but constant-level tone puts its threshold 10 dB ABOVE that
    tone and detects no speech at all. Real capture always carries something
    quieter between phrases; priming here keeps the tests honest rather than
    letting them pass because nothing was ever detected.
    """
    seg = stt.Segmenter()
    _, clock = feed(seg, 3, clock, block=SILENCE)
    return seg, clock


print("continuous speech is not cut mid-sentence")
seg, clock = fresh()
cuts, clock = feed(seg, 60, clock)          # 6 seconds of unbroken speech
check("no utterance emitted", len(cuts), 0)

print("\na real pause closes the utterance")
seg, clock = fresh()
cuts, clock = feed(seg, 30, clock)          # 3s of speech
check("nothing yet", len(cuts), 0)
cuts2, clock = feed(seg, 10, clock, block=SILENCE)   # then 1s of silence
check("one utterance", len(cuts2), 1)
check("it is the speech, plus the tail", round(cuts2[0].seconds, 1), 3.7)

print("\nthe wall clock must NOT be used while audio is backed up")
# The regression. The consumer is 5s behind, so blocks arrive stamped in the
# past while perf_counter() has run ahead. Judged on the wall clock, this looks
# like 5s of silence and cuts a fragment out of continuous speech; judged on
# the capture clock, it is what it is - someone still talking.
seg, capture_t = fresh()
cuts, capture_t = feed(seg, 5, capture_t)   # 0.5s of speech so far
wall_t = capture_t + 5.0                    # consumer 5 seconds behind
check("capture clock keeps the utterance open", seg.tick(capture_t), None)
check("wall clock would cut it", seg.tick(wall_t) is not None, True)

print("\nsub-second fragments are discarded, not translated")
seg, clock = fresh()
cuts, clock = feed(seg, 3, clock)           # 0.3s - too short to mean anything
check("nothing emitted yet", len(cuts), 0)
check("still nothing after a short gap", seg.tick(clock + 1.0), None)
check("dropped once the speaker has clearly stopped",
      seg.tick(clock + stt.FRAGMENT_TIMEOUT_S), None)
check("and counted", seg.discarded_fragments, 1)

print("\nshort but complete utterances still get through")
seg, clock = fresh()
cuts, clock = feed(seg, 7, clock)           # 0.7s: under MIN_SPEECH_S...
check("not cut by an ordinary pause", seg.tick(clock + stt.SILENCE_TO_CUT_S), None)
out = seg.tick(clock + stt.FRAGMENT_TIMEOUT_S)   # ...but they did stop talking
check("emitted once they clearly stopped", out is not None, True)
check("nothing discarded", seg.discarded_fragments, 0)

print("\na long monologue is cut at the ceiling rather than growing forever")
seg, clock = fresh()
cuts, clock = feed(seg, 200, clock)         # 20s without a single pause
check("cut at least once", len(cuts) >= 1, True)
check("no utterance exceeds the ceiling",
      all(c.seconds <= stt.MAX_UTTERANCE_S + BLOCK_S for c in cuts), True)

print()
if FAILURES:
    print(f"{len(FAILURES)} check(s) failed: {FAILURES}")
    sys.exit(1)
print("all checks passed")
