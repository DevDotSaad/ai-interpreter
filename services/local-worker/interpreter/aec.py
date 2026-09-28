"""Acoustic echo cancellation on the microphone path.

The microphone hears our own translated voice coming out of the speakers, and
the old answer was to mute the microphone whenever a voice was playing. That
cost 138-328 blocks of real speech per call - about a third of what the user
said - and it is why speakers mode never reached its target. Cancelling is the
right answer: we synthesise the audio ourselves, so unlike a normal AEC we have
the reference signal exactly, sample for sample, with the time we started
playing it.

What this is: a partitioned block frequency-domain adaptive filter (PBFDAF) with
a normalised step size. 256-sample blocks at 16 kHz, 32 partitions, so the
filter spans 512 ms. That length is deliberate - it covers the whole 114-450 ms
speaker-to-microphone delay Phase 0 measured plus the reverb after it, so no
separate bulk-delay estimator is needed and there is nothing to get wrong when
the device latency changes.

Two things it must not do, both of which a naive NLMS does:
  - diverge when the user talks over our playback (double talk). The step size
    is scaled down when the microphone carries much more energy than the echo
    estimate can account for, which is what near-end speech looks like.
  - touch the signal when nothing is playing. With no reference there is no
    echo, adaptation is frozen and the block is passed through untouched.

It reports ERLE so the caller can tell whether it is working. On a machine whose
driver already cancels - this one suppresses by 44.5 dB before we ever see it -
there is nothing left to remove, and the honest output is "no echo present".
"""

from __future__ import annotations

import threading

import numpy as np

BLOCK = 256                  # 16 ms at 16 kHz
FFT = 2 * BLOCK
BINS = FFT // 2 + 1
PARTITIONS = 32              # 32 * 16 ms = 512 ms of filter
MU = 0.5                     # normalised step size
POWER_FLOOR = 1e-7           # below this the reference is silence, not audio
GEIGEL_T = 0.5               # a microphone peak above half the reference peak is
                             # the user talking. 0.5 assumes at least 6 dB of
                             # speaker-to-microphone loss, which is true of every
                             # arrangement short of a mic touching the speaker -
                             # this machine measures 44.5 dB of it.
REF_RATE = 16000


class Reference:
    """What we played, on the capture clock, so the canceller can line it up.

    A ring buffer rather than a queue of clips: the microphone arrives in blocks
    whose timestamps do not align with clip boundaries, and the canceller needs
    "the reference for the 16 ms starting at t" with no gaps between clips.
    """

    def __init__(self, seconds: float = 30.0, rate: int = REF_RATE):
        self.rate = rate
        self.n = int(seconds * rate)
        self.buf = np.zeros(self.n, dtype=np.float32)
        self.t0: float | None = None          # capture time of buf[0]
        self._lock = threading.Lock()

    def add(self, audio: np.ndarray, t_start: float) -> None:
        """Record `audio` (mono, 16 kHz) as having started playing at t_start."""
        with self._lock:
            if self.t0 is None:
                # Anchor the timeline a second back, so a microphone block
                # timestamped slightly before our own playout time still lands.
                self.t0 = t_start - 1.0
            self._write(audio, t_start)

    def _write(self, audio: np.ndarray, t_start: float) -> None:
        i = int(round((t_start - self.t0) * self.rate))
        if i >= self.n or i + len(audio) <= 0:
            # A clip landing entirely outside the window means a long silence
            # since the last one - a call that sat idle. Re-anchor on it; what
            # the buffer held is far too old to cancel anything now.
            self.buf[:] = 0.0
            self.t0 = t_start - 1.0
            i = self.rate
        if i < 0:
            audio = audio[-i:]
            i = 0
        if i + len(audio) > self.n:
            # Slide the window forward, keeping the most recent half.
            shift = min(i + len(audio) - self.n + self.n // 2, self.n)
            self.buf[:self.n - shift] = self.buf[shift:]
            self.buf[self.n - shift:] = 0.0
            self.t0 += shift / self.rate
            i -= shift
            if i < 0:
                audio = audio[-i:]
                i = 0
            if i + len(audio) > self.n:
                audio = audio[:max(0, self.n - i)]
        if len(audio):
            self.buf[i:i + len(audio)] += audio.astype(np.float32)

    def at(self, ts: float, count: int) -> np.ndarray:
        """`count` reference samples starting at capture time `ts`. Zeros if unknown."""
        with self._lock:
            if self.t0 is None:
                return np.zeros(count, dtype=np.float32)
            i = int(round((ts - self.t0) * self.rate))
            if i + count <= 0 or i >= self.n:
                return np.zeros(count, dtype=np.float32)
            out = np.zeros(count, dtype=np.float32)
            a, b = max(i, 0), min(i + count, self.n)
            out[a - i:b - i] = self.buf[a:b]
            return out


class EchoCanceller:
    """PBFDAF. Feed it (microphone block, reference block); get the residual."""

    def __init__(self, partitions: int = PARTITIONS, mu: float = MU):
        self.K = partitions
        self.mu = mu
        self.W = np.zeros((self.K, BINS), dtype=np.complex128)
        self.X = np.zeros((self.K, BINS), dtype=np.complex128)
        self._prev_ref = np.zeros(BLOCK, dtype=np.float64)
        self.power = np.full(BINS, 1e-6)
        # Reference peak over the filter's own span, for the double-talk test.
        self._ref_peaks = np.zeros(self.K)
        self._peak_i = 0
        # Smoothed cross-spectrum between the reference and the residual, for
        # answering "is there still echo in what I am handing on?".
        # A rolling window of what we played and what we passed on, for the
        # lag search in residual_echo(). 2 s is four times the filter span.
        hist = 2 * REF_RATE
        self._res_hist = np.zeros(hist)
        self._ref_hist = np.zeros(hist)
        self._hist_i = 0
        self._hist_n = 0
        # Running totals for ERLE, over blocks where a reference was present.
        self.mic_energy = 0.0
        self.residual_energy = 0.0
        self.blocks_with_echo = 0
        self.blocks_frozen = 0
        self.blocks_doubletalk = 0
        self.blocks_reverted = 0

    def residual_echo(self) -> float:
        """Is a delayed copy of what we played still in what we hand on? 0 to 1.

        This is the number that decides whether the gate has to step in, and it
        is NOT the same question as ERLE. ERLE is low both when the canceller is
        failing AND when there was no echo to begin with - on this machine the
        driver already suppresses by 44.5 dB, so there is nothing left to remove
        and ERLE sits near zero while everything is fine. Gating on ERLE would
        put back exactly the microphone mute this replaced.

        Measured by cross-correlating the residual against the reference over the
        filter's whole span and taking the best lag. Searching lags is the point:
        the first version compared the two at the same block index, which for an
        echo arriving 180 ms later is comparing unrelated audio, and it scored an
        echo that was not being cancelled at all as 0.13.

        Near-end speech does not correlate with our own reference at any lag, so
        the user talking cannot trip it.
        """
        n = min(self._hist_n, len(self._res_hist))
        if n < 4 * BLOCK:
            return 0.0
        r = self._recent(self._res_hist, n)
        x = self._recent(self._ref_hist, n)
        if not x.any() or not r.any():
            return 0.0
        r = r - r.mean()
        x = x - x.mean()
        size = 1 << int(np.ceil(np.log2(2 * n)))
        cc = np.fft.irfft(np.fft.rfft(r, size) * np.conj(np.fft.rfft(x, size)), size)
        norm = float(np.sqrt(np.sum(r * r) * np.sum(x * x))) + 1e-20
        span = min(self.K * BLOCK, size)
        return float(np.max(np.abs(cc[:span])) / norm)

    def _recent(self, buf: np.ndarray, n: int) -> np.ndarray:
        """The newest n samples out of a ring buffer."""
        i = self._hist_i
        if i >= n:
            return buf[i - n:i]
        return np.concatenate([buf[len(buf) - (n - i):], buf[:i]])

    def _remember(self, residual: np.ndarray, ref: np.ndarray) -> None:
        i, L = self._hist_i, len(self._res_hist)
        end = i + BLOCK
        if end <= L:
            self._res_hist[i:end] = residual
            self._ref_hist[i:end] = ref
        else:
            k = L - i
            self._res_hist[i:] = residual[:k]
            self._ref_hist[i:] = ref[:k]
            self._res_hist[:end - L] = residual[k:]
            self._ref_hist[:end - L] = ref[k:]
        self._hist_i = end % L
        self._hist_n = min(self._hist_n + BLOCK, L)

    def erle_db(self) -> float | None:
        """Echo return loss enhancement, or None if there was never any echo."""
        if self.blocks_with_echo == 0 or self.residual_energy <= 0:
            return None
        return float(10 * np.log10(self.mic_energy / self.residual_energy))

    def process(self, mic: np.ndarray, ref: np.ndarray) -> np.ndarray:
        """One BLOCK of microphone audio, with the reference that reached it."""
        if len(mic) != BLOCK or len(ref) != BLOCK:
            raise ValueError(f"expected {BLOCK}-sample blocks, got {len(mic)}/{len(ref)}")
        d = mic.astype(np.float64)
        x = ref.astype(np.float64)

        # Nothing playing, and nothing playing in the previous block either: no
        # echo to cancel. Do not adapt, and hand the audio back untouched.
        quiet = (float(np.mean(x * x)) < POWER_FLOOR
                 and float(np.mean(self._prev_ref ** 2)) < POWER_FLOOR)
        if quiet:
            self._prev_ref = x
            self.blocks_frozen += 1
            return mic

        # Overlap-save: this block's spectrum covers the previous and current
        # reference blocks, which is what makes the linear convolution correct.
        Xn = np.fft.rfft(np.concatenate([self._prev_ref, x]), FFT)
        self._prev_ref = x
        self.X[1:] = self.X[:-1]
        self.X[0] = Xn

        Y = np.einsum("kb,kb->b", self.W, self.X)
        y = np.fft.irfft(Y, FFT)[BLOCK:]              # the echo estimate
        e = d - y                                     # the residual

        mic_p = float(np.dot(d, d))
        est_p = float(np.dot(y, y))
        res_p = float(np.dot(e, e))

        # Double talk, by Geigel's test: the loudest sample in this microphone
        # block against the loudest reference sample still inside the filter's
        # reach. An echo cannot be louder than what produced it, so a microphone
        # peak above half the reference peak is the user, not the room.
        #
        # Deliberately NOT based on the echo estimate. The first version was, and
        # it deadlocked: with W at zero the estimate is zero, so every block
        # looked like pure near-end speech, so the step size went to zero and the
        # filter never learned anything at all - ERLE 0.0 dB for a whole call.
        # Geigel depends only on the two signals, so there is nothing to
        # bootstrap. A warm-up that adapted blind instead was worse: it learned
        # the user's voice into the filter and cut near-end correlation to 0.75.
        self._ref_peaks[self._peak_i] = float(np.max(np.abs(x)))
        self._peak_i = (self._peak_i + 1) % self.K
        ref_peak = float(np.max(self._ref_peaks))
        doubletalk = float(np.max(np.abs(d))) > GEIGEL_T * ref_peak
        if doubletalk:
            self.blocks_doubletalk += 1
        scale = 0.0 if doubletalk else 1.0

        E = np.fft.rfft(np.concatenate([np.zeros(BLOCK), e]), FFT)
        if scale > 0.0:
            self.power = 0.9 * self.power + 0.1 * (np.abs(Xn) ** 2)
            self.W += (self.mu * scale) * np.conj(self.X) * E / (self.power * self.K + 1e-9)

        # Last line of defence. If subtracting made the block louder, the filter
        # is wrong about this block - during warm-up over double talk it can be -
        # and the honest thing is to hand back what the microphone heard. The
        # gate this replaces lost speech outright; a bad filter must not.
        if res_p > mic_p:
            self._remember(d, x)
            self.blocks_reverted += 1
            self.mic_energy += mic_p
            self.residual_energy += mic_p
            self.blocks_with_echo += 1
            return mic

        self._remember(e, x)
        self.mic_energy += mic_p
        self.residual_energy += res_p
        self.blocks_with_echo += 1
        return e.astype(np.float32)


class MicCleaner:
    """Block-aligns an arbitrary microphone stream onto the canceller.

    The capture side delivers 100 ms blocks; the filter wants 256 samples. This
    holds the remainder between calls so no sample is dropped or repeated, which
    would break the very alignment the whole thing depends on.
    """

    def __init__(self, reference: Reference, **kw):
        self.ref = reference
        self.aec = EchoCanceller(**kw)
        self._tail = np.zeros(0, dtype=np.float32)
        self._tail_ts = 0.0

    def process(self, mic: np.ndarray, ts: float) -> tuple[np.ndarray, float]:
        """Returns (cleaned audio, capture timestamp of its first sample)."""
        if self._tail.size == 0:
            self._tail_ts = ts
        buf = np.concatenate([self._tail, mic.astype(np.float32)])
        out_ts = self._tail_ts
        n_full = len(buf) // BLOCK
        outs = []
        for i in range(n_full):
            blk = buf[i * BLOCK:(i + 1) * BLOCK]
            t = out_ts + (i * BLOCK) / REF_RATE
            outs.append(self.aec.process(blk, self.ref.at(t, BLOCK)))
        self._tail = buf[n_full * BLOCK:]
        self._tail_ts = out_ts + (n_full * BLOCK) / REF_RATE
        if not outs:
            return np.zeros(0, dtype=np.float32), out_ts
        return np.concatenate(outs), out_ts

    def erle_db(self) -> float | None:
        return self.aec.erle_db()
