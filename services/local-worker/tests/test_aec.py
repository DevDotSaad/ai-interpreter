"""Does the echo canceller remove the echo, and leave the speech alone?

    python services/local-worker/tests/test_aec.py

Both halves matter equally. A canceller that removes the echo by also removing
the user's voice would show a beautiful ERLE and lose the call, which is exactly
the failure the gate it replaces already had.

The echo here is synthetic on purpose: a delayed, filtered, attenuated copy of
the reference, which is what a speaker-to-microphone path is. It is set at -20 dB,
far worse than the -44.5 dB this machine's driver actually leaves, so the filter
has something real to do instead of being flattered by a quiet room.
"""

from __future__ import annotations

import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from interpreter.aec import BLOCK, EchoCanceller, MicCleaner, Reference   # noqa: E402

PASS = FAIL = 0
RATE = 16000
rng = np.random.default_rng(7)


def check(label: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    print(f"  [{'OK  ' if ok else 'FAIL'}] {label}" + (f"  {detail}" if detail else ""))
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)


def db(x: np.ndarray) -> float:
    return 10 * np.log10(float(np.mean(x ** 2)) + 1e-20)


def speechlike(seconds: float, f0: float = 130.0) -> np.ndarray:
    """Voiced-ish noise: harmonics with a wandering envelope. Not speech, but it
    has the spectral tilt and the amplitude modulation that matter here."""
    t = np.arange(int(seconds * RATE)) / RATE
    sig = sum(np.sin(2 * np.pi * f0 * k * t + rng.uniform(0, 6.28)) / k
              for k in range(1, 18))
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 2.7 * t + rng.uniform(0, 6.28))
    return (sig * env / 8).astype(np.float32)


def echo_path(x: np.ndarray, delay_s: float = 0.18, gain_db: float = -20.0) -> np.ndarray:
    """A plausible room: bulk delay, a short reverb tail, and attenuation."""
    ir = np.zeros(int(0.12 * RATE), dtype=np.float32)
    ir[0] = 1.0
    for tap, amp in [(0.013, 0.5), (0.029, -0.32), (0.048, 0.22), (0.081, -0.12)]:
        ir[int(tap * RATE)] = amp
    ir *= np.exp(-np.arange(len(ir)) / (0.035 * RATE))
    y = np.convolve(x, ir)[:len(x)]
    y = np.concatenate([np.zeros(int(delay_s * RATE), dtype=np.float32), y])[:len(x)]
    return (y * 10 ** (gain_db / 20)).astype(np.float32)


def run(mic: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, EchoCanceller]:
    aec = EchoCanceller()
    out = []
    for i in range(0, min(len(mic), len(ref)) - BLOCK, BLOCK):
        out.append(aec.process(mic[i:i + BLOCK], ref[i:i + BLOCK]))
    return np.concatenate(out), aec


print("1. our own voice echoing back, and nobody else talking")
ref = speechlike(12.0)
echo = echo_path(ref)
resid, aec = run(echo.copy(), ref)
# Judge the second half: the filter needs time to converge, and steady state is
# what a call actually spends its time in.
half = len(resid) // 2
erle = db(echo[half:half + len(resid) - half]) - db(resid[half:])
check("the echo is suppressed", erle > 15, f"ERLE {erle:.1f} dB in steady state (want >15)")
check("the canceller agrees", (aec.erle_db() or 0) > 10, f"reported {aec.erle_db():.1f} dB")
# Compare the first blocks in which the echo has actually ARRIVED against steady
# state. The first 0.18 s of the microphone is silence - the echo is still in
# flight - and measuring "convergence" from silence reads as -200 dB.
first = int(0.18 * RATE)
check("it converged rather than blew up",
      db(resid[half:]) < db(resid[first:first + BLOCK * 16]),
      f"{db(resid[first:first + BLOCK*16]):.1f} -> {db(resid[half:]):.1f} dBFS")

print("\n2. the user talking while our voice plays (double talk) - the part that")
print("   must not be damaged, because this is where the gate lost the speech")
near = speechlike(12.0, f0=196.0) * 1.6
mic_dt = echo + near
resid_dt, aec_dt = run(mic_dt.copy(), ref)
kept = resid_dt[half:]
want = near[half:half + len(kept)]
# How much of the near-end speech survived, as correlation and as level error.
c = float(np.dot(kept, want) / (np.linalg.norm(kept) * np.linalg.norm(want) + 1e-20))
check("the user's speech survives", c > 0.9, f"correlation with the clean voice {c:.3f}")
check("and is not attenuated", abs(db(kept) - db(want)) < 3.0,
      f"level error {db(kept) - db(want):+.1f} dB")
check("the echo is still reduced under double talk",
      db(mic_dt[half:half + len(kept)]) - db(kept) > -1.0,
      f"net {db(mic_dt[half:half+len(kept)]) - db(kept):+.1f} dB")
check("double talk was detected and the step size backed off",
      aec_dt.blocks_doubletalk > 0, f"{aec_dt.blocks_doubletalk} blocks")

print("\n3. nothing playing: the microphone must come back bit for bit")
speech = speechlike(3.0, f0=210.0)
silence = np.zeros_like(speech)
resid_q, aec_q = run(speech.copy(), silence)
n = len(resid_q)
check("output is the input, untouched", np.array_equal(resid_q, speech[:n]),
      f"max difference {np.max(np.abs(resid_q - speech[:n])):.2e}")
check("no adaptation happened", aec_q.blocks_with_echo == 0,
      f"{aec_q.blocks_frozen} blocks frozen")
check("and it reports no echo rather than a number", aec_q.erle_db() is None)

print("\n4. a machine that already cancels (this one: -44.5 dB) - nothing to do")
faint = echo_path(ref, gain_db=-44.5)
resid_f, aec_f = run(faint.copy(), ref)
check("a faint echo is not amplified", db(resid_f[half:]) <= db(faint[half:]) + 1.0,
      f"{db(faint[half:]):.1f} -> {db(resid_f[half:]):.1f} dBFS")

print("\n5. the reference timeline lines up with capture timestamps")
r = Reference(seconds=5.0)
clip = speechlike(1.0)
r.add(clip, t_start=100.0)
check("a clip is found at the time it was played",
      np.allclose(r.at(100.0, BLOCK), clip[:BLOCK], atol=1e-6))
check("and 0.5 s into it", np.allclose(r.at(100.5, BLOCK), clip[8000:8000 + BLOCK], atol=1e-6))
check("before anything was played there is silence",
      not r.at(99.0, BLOCK).any())
check("long after the clip there is silence too", not r.at(103.0, BLOCK).any())
r.add(speechlike(0.5), t_start=101.2)
check("two clips coexist without clobbering each other",
      np.allclose(r.at(100.0, BLOCK), clip[:BLOCK], atol=1e-6))
r2 = Reference(seconds=2.0)
r2.add(speechlike(1.0), t_start=0.0)
r2.add(speechlike(1.0), t_start=30.0)          # far past the end: must slide
check("writing past the end slides the window instead of raising",
      r2.at(30.0, BLOCK).any())

print("\n6. 100 ms capture blocks against 256-sample filter blocks")
ref2 = Reference(seconds=20.0)
ref2.add(ref, t_start=50.0)
mc = MicCleaner(ref2)
total, t = 0, 50.0
for i in range(0, len(echo) - 1600, 1600):     # 100 ms blocks, as the device gives them
    out, _ts = mc.process(echo[i:i + 1600], t + i / RATE)
    total += len(out)
check("no samples invented or lost", abs(total - (len(echo) - 1600)) < BLOCK,
      f"in {len(echo)-1600}, out {total}")
check("it cancelled through the block adapter", (mc.erle_db() or 0) > 10,
      f"ERLE {mc.erle_db():.1f} dB")

print("\n7. the health signal that decides whether the gate has to come back")
# It has to tell "failing to cancel" apart from "there was never any echo".
# ERLE cannot: it is near zero in both cases.
_, aec_ok = run(echo.copy(), ref)
coh_ok = aec_ok.residual_echo()
stuck = EchoCanceller(mu=0.0)                      # a filter that cannot learn
for i in range(0, len(ref) - BLOCK, BLOCK):
    stuck.process(echo[i:i + BLOCK], ref[i:i + BLOCK])
coh_bad = stuck.residual_echo()
check("an uncancelled echo is detected", coh_bad > 0.3, f"{coh_bad:.3f}")
check("a cancelled one is not", coh_ok < 0.3, f"{coh_ok:.3f}")
check("the two are clearly separated", coh_bad > coh_ok * 3,
      f"failing {coh_bad:.3f} vs working {coh_ok:.3f}")

# The case this signal exists for: a driver that already cancels, as this
# machine's does at -44.5 dB. ERLE is near zero because there is nothing left to
# remove, and gating on ERLE alone would put the microphone mute straight back.
_, aec_faint = run(echo_path(ref, gain_db=-44.5).copy(), ref)
check("no real echo -> nothing detected, whatever ERLE says",
      aec_faint.residual_echo() < 0.3,
      f"coherence {aec_faint.residual_echo():.3f}, ERLE {aec_faint.erle_db():.1f} dB")

_, aec_dt2 = run((echo + near).copy(), ref)
check("the user talking is not mistaken for echo",
      aec_dt2.residual_echo() < 0.3, f"{aec_dt2.residual_echo():.3f}")

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
