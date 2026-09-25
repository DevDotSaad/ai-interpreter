"""Checks for utterance segmentation, runnable without any model or audio.

These exist because of a live run on continuous French that collapsed into a
stream of 0.4s fragments. Every test that existed at the time passed, because
they all fed one isolated clip and then stopped - which is precisely the case
the bug could not occur in.

The VAD is injected rather than real: these check the segmenting logic, not
Silero's judgement, and a scripted detector keeps them deterministic and fast.
Silero's actual behaviour on real audio is measured in bench/RESULTS-vad.md.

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


def scripted(audio: np.ndarray) -> np.ndarray:
    """Stand-in for Silero: loud frames are speech, silent ones are not."""
    frames = audio.reshape(-1, stt.FRAME)
    return (np.abs(frames).max(axis=1) > 0.01).astype(np.float32)


def check(name: str, got, want) -> None:
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        print(f"           got  {got!r}")
        print(f"           want {want!r}")
        FAILURES.append(name)


def feed(seg, blocks, clock, block=SPEECH):
    cuts = []
    for _ in range(blocks):
        out = seg.push(block, clock)
        if out is not None:
            cuts.append(out)
        clock += BLOCK_S
    return cuts, clock


def fresh():
    return stt.Segmenter(detector=scripted), 100.0


print("continuous speech is not cut mid-sentence")
seg, clock = fresh()
cuts, clock = feed(seg, 60, clock)                     # 6s of unbroken speech
check("no utterance emitted", len(cuts), 0)

print("\na real pause closes the utterance")
seg, clock = fresh()
cuts, clock = feed(seg, 30, clock)                     # 3s of speech
check("nothing yet", len(cuts), 0)
cuts2, clock = feed(seg, 10, clock, block=SILENCE)     # then 1s of silence
check("one utterance", len(cuts2), 1)
check("covers the speech, not the silence",
      2.9 <= cuts2[0].seconds <= 3.5, True)

print("\nthe wall clock must NOT be used while audio is backed up")
# The regression. The consumer is 5s behind, so blocks arrive stamped in the
# past while perf_counter() has run ahead. Judged on the wall clock that looks
# like 5s of silence and cuts a fragment out of continuous speech; judged on
# the capture clock it is what it is - someone still talking.
seg, capture_t = fresh()
cuts, capture_t = feed(seg, 20, capture_t)             # 2s of speech so far
wall_t = capture_t + 5.0                               # consumer 5s behind
check("capture clock keeps the utterance open", seg.tick(capture_t), None)
check("wall clock would cut it", seg.tick(wall_t) is not None, True)

print("\nsub-second fragments are discarded, not translated")
seg, clock = fresh()
cuts, clock = feed(seg, 3, clock)                      # 0.3s - too short
cuts2, clock = feed(seg, 4, clock, block=SILENCE)      # scored, then quiet
check("nothing emitted", len(cuts) + len(cuts2), 0)
check("dropped once the speaker has clearly stopped",
      seg.tick(clock + stt.FRAGMENT_TIMEOUT_S), None)
check("and counted", seg.discarded_fragments, 1)

print("\nshort but complete utterances still get through")
seg, clock = fresh()
cuts, clock = feed(seg, 7, clock)                      # 0.7s: under MIN_SPEECH_S
cuts2, clock = feed(seg, 4, clock, block=SILENCE)
check("not cut by an ordinary pause", len(cuts) + len(cuts2), 0)
out = seg.tick(clock + stt.FRAGMENT_TIMEOUT_S)         # ...but they did stop
check("emitted once they clearly stopped", out is not None, True)
check("nothing discarded", seg.discarded_fragments, 0)

print("\npause-free speech is cut at the ceiling, and nothing is lost")
seg, clock = fresh()
cuts, clock = feed(seg, 200, clock)                    # 20s without a pause
check("cut at least once", len(cuts) >= 1, True)
check("no utterance exceeds the ceiling",
      all(c.seconds <= stt.MAX_UTTERANCE_S + 0.1 for c in cuts), True)
check("the remainder seeds the next utterance, not discarded",
      seg._start is not None, True)

print("\nthe ceiling cut lands on the quietest moment available")
# 11s of speech, a 0.3s breath, then more speech. A blind cut would slice at
# exactly 12.0s, mid-word; the VAD lets it land in the gap instead.
seg, clock = fresh()
cuts_a, clock = feed(seg, 110, clock)                  # 0 - 11.0s speech
cuts_b, clock = feed(seg, 3, clock, block=SILENCE)     # 11.0 - 11.3s breath
cuts_c, clock = feed(seg, 20, clock)                   # 11.3s+ speech again
cuts = cuts_a + cuts_b + cuts_c
check("exactly one ceiling cut", len(cuts), 1)
check("cut at the breath, not at 12.0s",
      11.0 <= cuts[0].seconds <= 11.4, True)

print("\nutterances carry the level and VAD confidence the gate needs")
# Whisper invents fluent sentences from room tone, so the pipeline refuses to
# ask it about audio that is too quiet or that the VAD never believed. Those
# two numbers have to survive the cut, measured over the speech frames only.
seg, clock = fresh()
cuts, clock = feed(seg, 30, clock)                     # 3s at amplitude 0.1
cuts2, clock = feed(seg, 10, clock, block=SILENCE)
u = cuts2[0]
check("level measured on the speech, not the trailing silence",
      -21.0 <= u.level_db <= -19.0, True)
check("VAD confidence carried", u.speech_prob, 1.0)

# The case that matters: a VAD that says "speech" on audio far too quiet to be
# any. That is what reaches Whisper and comes back as an invented sentence, so
# the level has to be reported honestly even when the detector is confident.
QUIET = np.full(int(TARGET_RATE * BLOCK_S), 0.0005, dtype=np.float32)   # about -66 dBFS
def credulous(audio):                      # believes anything that is not digital zero
    return (np.abs(audio.reshape(-1, stt.FRAME)).max(axis=1) > 0).astype(np.float32)
seg = stt.Segmenter(detector=credulous)
cuts, clock = feed(seg, 30, 100.0, block=QUIET)
cuts2, clock = feed(seg, 10, clock, block=SILENCE)
check("a confident VAD does not hide a quiet level",
      bool(cuts2) and cuts2[0].level_db < -60.0, True)

print()
if FAILURES:
    print(f"{len(FAILURES)} check(s) failed: {FAILURES}")
    sys.exit(1)
print("all checks passed")
