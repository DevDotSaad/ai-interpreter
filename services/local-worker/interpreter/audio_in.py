"""Capture the meeting audio and the microphone at once.

The system-audio half is the piece carried over from SalesCoach, because it is
the part that is genuinely hard on Windows and it already works: PyAudioWPatch
opens the default render endpoint as a WASAPI *loopback* input, which is what
the other participant's voice arrives on.

Both sources are converted to the 16 kHz mono float32 that Whisper wants, using
the same chain SalesCoach used (int16 -> mono downmix -> polyphase resample).
"""

from __future__ import annotations

import queue
import threading
import time

import numpy as np
from scipy.signal import resample_poly

TARGET_RATE = 16000


def _to_16k_mono(raw: bytes, channels: int, rate: int) -> np.ndarray:
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if channels > 1:
        a = a.reshape(-1, channels).mean(axis=1)
    if rate != TARGET_RATE:
        from math import gcd
        g = gcd(int(rate), TARGET_RATE)
        a = resample_poly(a, TARGET_RATE // g, int(rate) // g)
    return (a / 32768.0).astype(np.float32)


class _Source(threading.Thread):
    """Common plumbing: read a WASAPI stream, publish 16 kHz mono blocks."""

    def __init__(self, name: str, out: queue.Queue):
        super().__init__(daemon=True)
        self.name_ = name
        self.out = out
        self._stop = threading.Event()
        self.error: str | None = None
        self.device_name = ""
        self.level_db = -120.0

    def stop(self) -> None:
        self._stop.set()

    def _open(self, pa):
        raise NotImplementedError

    def run(self) -> None:
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        stream = None
        try:
            info = self._open(pa)
            rate, channels, index = int(info["defaultSampleRate"]), int(info["maxInputChannels"]), info["index"]
            self.device_name = info["name"]
            chunk = max(256, int(rate * 0.1))
            stream = pa.open(format=pyaudio.paInt16, channels=channels, rate=rate,
                             input=True, input_device_index=index, frames_per_buffer=chunk)
            while not self._stop.is_set():
                raw = stream.read(chunk, exception_on_overflow=False)
                block = _to_16k_mono(raw, channels, rate)
                rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
                self.level_db = 20 * np.log10(rms) if rms > 1e-6 else -120.0
                self.out.put((self.name_, time.perf_counter(), block))
        except Exception as e:                       # surfaced, never swallowed
            self.error = f"{type(e).__name__}: {e}"
        finally:
            try:
                if stream is not None:
                    stream.stop_stream()
                    stream.close()
            except Exception:
                pass
            pa.terminate()


class SystemAudio(_Source):
    """The other participant: a loopback of whatever the speakers are playing."""

    def __init__(self, out: queue.Queue):
        super().__init__("system", out)

    def _open(self, pa):
        return pa.get_default_wasapi_loopback()


class Microphone(_Source):
    """The user's own voice. Captured in Phase 1 for level only - transcribing
    it is the outgoing direction, which is Phase 2."""

    def __init__(self, out: queue.Queue, device_index: int | None = None):
        super().__init__("mic", out)
        self.device_index = device_index

    def _open(self, pa):
        if self.device_index is not None:
            return pa.get_device_info_by_index(self.device_index)
        return pa.get_default_input_device_info()
