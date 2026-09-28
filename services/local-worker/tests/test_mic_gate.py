"""When is the microphone allowed to be silenced?

    python services/local-worker/tests/test_mic_gate.py

The answer used to be "whenever a voice is playing", which threw away 138-328
blocks of real speech per call - a third of what the user said. Now the echo is
cancelled instead, and muting the microphone is a last resort that only applies
when a real echo is measurably still getting through.

Three inputs decide it: what Core Audio says the output device is, whether the
monitor is on, and what the canceller reports about its own residual. Getting any
of them wrong is silent - either lost speech or the far end hearing itself - so
every combination is pinned here.
"""

from __future__ import annotations

import pathlib
import sys
import types

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from interpreter import endpoint as ep                                  # noqa: E402
from interpreter.pipeline import (AEC_MIN_BLOCKS, AEC_RESIDUAL_MAX,     # noqa: E402
                                 Config, Pipeline)
from interpreter.tts import GATE_TAIL_S, MIC_GATE_TAIL_S                # noqa: E402

PASS = FAIL = 0


def check(label: str, got, want) -> None:
    global PASS, FAIL
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {label}" + ("" if ok else f"  got {got!r} want {want!r}"))
    PASS, FAIL = PASS + ok, FAIL + (not ok)


class FakeSpeaker:
    """A Speaker that is mid-utterance, or not."""
    def __init__(self, busy: bool, now: float):
        self.busy_until = now + 1.0 + GATE_TAIL_S if busy else 0.0


class FakeAec:
    """Reports whatever residual echo the case under test needs."""
    def __init__(self, residual: float, blocks: int = AEC_MIN_BLOCKS + 10):
        self._r = residual
        self.blocks_with_echo = blocks

    def residual_echo(self) -> float:
        return self._r


def gated(*, headphones: bool, monitor: bool, cable_busy: bool, speaker_busy: bool,
          residual: float | None = 0.0, aec_blocks: int = AEC_MIN_BLOCKS + 10) -> bool:
    """True if a microphone block arriving now would be thrown away.

    residual=None means there is no canceller at all.
    """
    now = 1000.0
    p = Pipeline.__new__(Pipeline)                  # no devices, no models
    p.cfg = Config(direction="both", monitor=monitor, aec=residual is not None)
    p.emit = lambda _ev: None
    p._mic_level_at = now
    p.mic_dropped = 0
    p.endpoint = ep.Endpoint(name="x", form_factor=3 if headphones else 1)
    p.cable = FakeSpeaker(cable_busy, now)
    p.speaker = FakeSpeaker(speaker_busy, now)
    if residis := (residual is not None):
        p.cleaner = types.SimpleNamespace(
            aec=FakeAec(residual, aec_blocks),
            # Pass the audio through unchanged: this test is about the gate, and
            # the cancelling itself is measured in test_aec.py.
            process=lambda blk, ts: (blk, ts))
    else:
        p.cleaner = None
    assert residis or p.cleaner is None
    fed = []
    p.out_segmenter = types.SimpleNamespace(
        reset=lambda: None,
        push=lambda block, ts: fed.append(ts) and None,
        tick=lambda *a, **k: None)
    p._on_mic(np.zeros(1600, dtype=np.float32), now)
    return p.mic_dropped == 1 and not fed


print("a working canceller means the microphone is never silenced")
print("  (this is the whole point: speakers mode keeps the user's speech)")
check("speakers, incoming voice playing, echo cancelled",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True,
            residual=0.0), False)
check("speakers, monitor on, our own French playing, echo cancelled",
      gated(headphones=False, monitor=True, cable_busy=True, speaker_busy=True,
            residual=0.0), False)
check("residual just under the threshold is still fine",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True,
            residual=AEC_RESIDUAL_MAX - 0.01), False)

print("\na FAILING canceller brings the gate back, but only where sound carries")
check("speakers + incoming playing + residual echo -> gated",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True,
            residual=0.9), True)
check("headphones + incoming playing + residual echo -> NOT gated",
      gated(headphones=True, monitor=False, cable_busy=False, speaker_busy=True,
            residual=0.9), False)
check("cable playing, no monitor -> NOT gated (digital path, nobody hears it)",
      gated(headphones=True, monitor=False, cable_busy=True, speaker_busy=False,
            residual=0.9), False)
check("cable playing, monitor on -> gated (now it is in the room)",
      gated(headphones=True, monitor=True, cable_busy=True, speaker_busy=False,
            residual=0.9), True)

print("\nbefore anything has played there is no echo to judge, and no gate")
check("too few blocks, nothing playing -> open",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=False,
            residual=0.9, aec_blocks=0), False)
check("too few blocks, speaker playing -> still open, not gated on a guess",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True,
            residual=0.9, aec_blocks=0), False)

print("\nno canceller at all: the gate is all there is, as it was before")
check("speakers + incoming playing -> gated",
      gated(headphones=False, monitor=False, cable_busy=False, speaker_busy=True,
            residual=None), True)
check("headphones + incoming playing -> NOT gated",
      gated(headphones=True, monitor=False, cable_busy=False, speaker_busy=True,
            residual=None), False)

print("\nsilence on every output never gates, in any configuration")
for hp in (True, False):
    for mon in (True, False):
        for res in (0.0, 0.9, None):
            check(f"headphones={hp} monitor={mon} residual={res} -> open",
                  gated(headphones=hp, monitor=mon, cable_busy=False,
                        speaker_busy=False, residual=res), False)

print("\nthe two tails match the two paths, which are not the same path")
# The microphone really does hear us across a room: 114-450 ms direct, then
# reverb. The loopback does not - it takes the system mix digitally, and a 1 s
# tone measured 1.06 s coming back. So the microphone tail must be the LONGER of
# the two. It was the shorter one while the loopback figure was borrowed from the
# acoustic measurement, which cost 540 ms of the far end's speech every time we
# spoke.
check("the acoustic tail is longer than the digital one",
      MIC_GATE_TAIL_S > GATE_TAIL_S, True)
check("and the loopback tail still covers the 60 ms measured, with margin",
      GATE_TAIL_S >= 0.12, True)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
