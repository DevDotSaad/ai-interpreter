"""Shared measurement helpers for Phase 0.

Loudness alone is a weak test for "did our clip end up in this recording?" - a
noisy room can push the level up with no clip present, and a quiet clip under
room noise can hide inside it. So alongside RMS level we cross-correlate the
recording against the exact clip we played. If the clip is present, there is a
sharp correlation peak at the delay it arrived with; if not, the best match is
no better than chance.
"""

from __future__ import annotations

import numpy as np


def rms_db(x: np.ndarray) -> float:
    """RMS of a float buffer in dBFS. Silence floors at -120."""
    if x.size == 0:
        return -120.0
    r = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20.0 * np.log10(r) if r > 1e-6 else -120.0


def to_mono(x: np.ndarray) -> np.ndarray:
    return x.mean(axis=1) if x.ndim > 1 else x


def resample_to(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Polyphase resample (same approach as the SalesCoach capture path)."""
    if src == dst:
        return x.astype(np.float32)
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(src, dst)
    return resample_poly(x.astype(np.float32), dst // g, src // g).astype(np.float32)


def find_clip(recording: np.ndarray, clip: np.ndarray, rate: int) -> dict:
    """Locate `clip` inside `recording` (both mono, same rate).

    Returns the delay of the best match and the Pearson correlation between the
    clip and the aligned slice of the recording. ~1.0 = an exact copy arrived,
    ~0.0 = nothing of the clip is there.
    """
    rec = recording.astype(np.float64)
    ref = clip.astype(np.float64)
    if len(rec) < len(ref):
        rec = np.pad(rec, (0, len(ref) - len(rec)))

    n = 1 << int(np.ceil(np.log2(len(rec) + len(ref))))
    xc = np.fft.irfft(np.fft.rfft(rec, n) * np.conj(np.fft.rfft(ref, n)), n)
    valid = xc[: len(rec) - len(ref) + 1]
    lag = int(np.argmax(np.abs(valid)))

    seg = rec[lag: lag + len(ref)]
    a, b = seg - seg.mean(), ref - ref.mean()
    denom = np.sqrt(np.sum(a * a) * np.sum(b * b))
    corr = float(np.sum(a * b) / denom) if denom > 0 else 0.0
    return {"lag_samples": lag, "lag_ms": 1000.0 * lag / rate, "corr": abs(corr)}


def sync_marker(rate: int, ms: float = 80.0, seed: int = 20260921) -> np.ndarray:
    """A fixed-seed white-noise burst to align on.

    Why not align on the speech itself: SAPI voices are close to monotone, so
    speech shifted by exactly one pitch period (~11.7 ms here) correlates almost
    as well as the true alignment. Whole-clip alignment on speech was observed
    to lock onto the wrong peak intermittently, reporting a perfectly good copy
    as corrupted. White noise has no periodicity, so its correlation has one
    sharp peak and the alignment is unambiguous.
    """
    rng = np.random.default_rng(seed)
    return (0.25 * rng.standard_normal(int(rate * ms / 1000))).astype(np.float32)


def probe_chirp(rate: int, f0: float = 300.0, f1: float = 6000.0,
                seconds: float = 1.0, amp: float = 0.3) -> np.ndarray:
    """Logarithmic sweep used to detect *our* audio in a microphone capture.

    Speech makes a poor detector - a person talking in the room correlates with
    a speech clip well enough to fake a "bleed" verdict. A sweep correlates
    sharply with itself and with nothing else (voices, hum, fans), survives the
    colouring of a laptop speaker, and - unlike steady white noise - is not
    something mic-array noise suppression tends to remove.
    """
    t = np.arange(int(rate * seconds)) / rate
    k = np.log(f1 / f0)
    sweep = np.sin(2 * np.pi * f0 * seconds / k * (np.exp(t * k / seconds) - 1))
    ramp = int(rate * 0.02)
    env = np.ones_like(sweep)
    env[:ramp] = np.linspace(0, 1, ramp)
    env[-ramp:] = np.linspace(1, 0, ramp)
    return (amp * sweep * env).astype(np.float32)


def _best_offset(cap: np.ndarray, ref: np.ndarray, center: int, search: int) -> int | None:
    """Capture index where `ref` sits within +-search of `center`, or None.

    Chooses the offset with the smallest residual energy, not the largest
    correlation. For a digital path only the exact alignment is bit-exact, so
    the minimum is sharp and unique - a pitch-period-shifted match can
    correlate well but still leaves a large residual. Returns None unless the
    best match is near-exact (residual >= 40 dB below the signal).
    """
    lo = max(0, center - search)
    hi = min(len(cap), center + search + len(ref))
    win = cap[lo:hi]
    if len(win) < len(ref):
        return None
    n = 1 << int(np.ceil(np.log2(len(win) + len(ref))))
    xc = np.fft.irfft(np.fft.rfft(win, n) * np.conj(np.fft.rfft(ref, n)), n)[: len(win) - len(ref) + 1]
    csum = np.concatenate([[0.0], np.cumsum(win * win)])
    energy_w = csum[len(ref):] - csum[: len(win) - len(ref) + 1]
    ref_e = float(np.dot(ref, ref))
    err = energy_w - 2 * xc + ref_e
    k = int(np.argmin(err))
    return lo + k if ref_e > 0 and err[k] <= 1e-4 * ref_e else None


def track_integrity(capture: np.ndarray, sent: np.ndarray, start: int, rate: int,
                    gain: float = 1.0, frame_ms: float = 20.0) -> dict:
    """Walk a received copy frame by frame, re-locking after timing slips.

    A virtual cable can insert a few ms of audio mid-stream while it regulates
    its buffer. A strict sample-aligned comparison then scores everything after
    the slip as garbage, even though the audio is intact - just shifted. This
    separates the two cases:

      slip     - after the bad frame, the audio re-locks bit-exactly at a new
                 offset. Content intact; one short glitch at the seam.
      corrupt  - no exact re-lock is possible. Content genuinely damaged.
    """
    cap, s = capture.astype(np.float64), sent.astype(np.float64) * gain
    frame = int(rate * frame_ms / 1000)
    search = int(rate * 0.030)
    seg = int(rate * 0.300)

    offset = start                     # capture index that sent[0] maps to
    slips, corrupt = [], []
    sig_e = res_e = 0.0
    compared = 0
    p = 0
    while p + frame <= len(s) and offset + p + frame <= len(cap):
        ref_f = s[p: p + frame]
        res_f = cap[offset + p: offset + p + frame] - ref_f
        compared += 1
        # Voiced frame: error must stay 20 dB under the signal.
        # Silent frame: nothing louder than -50 dBFS should appear from nowhere.
        if rms_db(res_f) <= max(rms_db(ref_f) - 20.0, -50.0):
            sig_e += float(np.dot(ref_f, ref_f))
            res_e += float(np.dot(res_f, res_f))
            p += frame
            continue

        q = p + frame                  # try to re-lock on what follows this frame
        ref = s[q: q + seg]
        k = _best_offset(cap, ref, offset + q, search) if len(ref) >= frame else None
        if k is not None and k - q != offset:
            slips.append({"t": p / rate, "samples": (k - q) - offset,
                          "ms": 1000.0 * ((k - q) - offset) / rate})
            offset = k - q             # the seam frame itself is the cost of the slip
        else:
            corrupt.append(p / rate)
        p += frame

    snr = 10 * np.log10(sig_e / res_e) if res_e > 0 else 120.0
    return {"frames": compared, "slips": slips, "corrupt_frames": corrupt, "snr_db": snr}
