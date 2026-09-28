"""Which playing voice is allowed to silence the microphone.

    python services/local-worker/tests/test_mic_gate.py

This is the gate that cost 513 of 1060 microphone blocks in the first two-way
run - about half of everything the user said. It has three inputs and getting
any of them wrong is either lost speech or a feedback loop, so each combination
is pinned here rather than left to a four-minute audio run to discover.

No audio devices, no models: the pipeline's _on_mic is driven directly with a
fake Speaker whose busy_until says a voice is playing right now.
"""

from __future__ import annotations

import pathlib
import sys
import types

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from interpreter.pipeline import Pipeline, Config           # noqa: E402
from interpreter.tts import GATE_TAIL_S, MIC_GATE_TAIL_S    # noqa: E402

PASS = FAIL = 0


def check(label: str, got, want) -> None:
    global PASS, FAIL
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {label}" + ("" if ok else f"  got {got!r} want {want!r}"))
    PASS, FAIL = PASS + ok, FAIL + (not ok)


class FakeSpeaker:
    """Stands in for a Speaker that is mid-utterance."""
    def __init__(self, busy: bool, now: float):
        # busy_until carries the full GATE_TAIL_S, as the real Speaker sets it.
        self.busy_until = now + 1.0 + GATE_TAIL_S if busy else 0.0


def gated(*, headphones: bool, monitor: bool, cable_busy: bool, speaker_busy: bool) -> bool:
    """True if a microphone block arriving now would be dropped."""
    now = 1000.0
    cfg = Config(direction="both", headphones=headphones, monitor=monitor)
    p = Pipeline.__new__(Pipeline)                  # no devices, no models
    p.cfg = cfg
    p.emit = lambda _ev: None
    p._mic_level_at = now                           # suppress the level emit
    p.mic_dropped = 0
    p.cable = FakeSpeaker(cable_busy, now)
    p.speaker = FakeSpeaker(speaker_busy, now)
    fed = []
    p.out_segmenter = types.SimpleNamespace(
        reset=lambda: None,
        push=lambda block, ts: fed.append(ts) or None,
        tick=lambda *a, **k: None)
    p._on_mic(np.zeros(1600, dtype=np.float32), now)
    return p.mic_dropped == 1 and not fed


print("the incoming English is in the room only when it is not on headphones")
check("speakers + incoming playing -> gated",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True), True)
check("headphones + incoming playing -> NOT gated",
      gated(headphones=True, monitor=False, cable_busy=False, speaker_busy=True), False)

print("\nour own French on the cable is not in the room unless monitored")
check("cable playing, no monitor -> NOT gated",
      gated(headphones=True, monitor=False, cable_busy=True, speaker_busy=False), False)
check("cable playing, monitor on -> gated",
      gated(headphones=True, monitor=True, cable_busy=True, speaker_busy=False), True)
check("cable playing, monitor on, speakers -> gated",
      gated(headphones=False, monitor=True, cable_busy=True, speaker_busy=False), True)

print("\nsilence on both outputs never gates, whatever the settings")
for hp in (True, False):
    for mon in (True, False):
        check(f"headphones={hp} monitor={mon} -> open",
              gated(headphones=hp, monitor=mon, cable_busy=False, speaker_busy=False), False)

print("\nthe microphone tail is shorter than the loopback tail")
check("MIC_GATE_TAIL_S < GATE_TAIL_S", MIC_GATE_TAIL_S < GATE_TAIL_S, True)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
