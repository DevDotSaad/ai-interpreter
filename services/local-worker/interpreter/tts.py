"""Local voice output via Piper, with the echo gate Phase 0 showed is required.

The gate is not optional here. Phase 1 listens to the *system audio loopback*,
which carries whatever the speakers are playing - including our own translated
voice. Without gating, the app hears itself, transcribes itself, translates
itself, and speaks again. Phase 0 measured the leak arriving 114-450 ms after
playback depending on the machine's audio state, so the gate holds for
GATE_TAIL_S after the audio finishes.
"""

from __future__ import annotations

import collections
import threading
import time
import wave
from io import BytesIO

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

# Hold the gate this long after playback ends. Phase 0's worst observed
# speaker->mic arrival was ~550 ms; 0.6 s covers it with a little margin.
GATE_TAIL_S = 0.6

# The MICROPHONE side gets a shorter tail than the loopback side. The loopback
# hears the speakers directly and needs the full margin; the microphone hears
# them across a room, where the direct path arrives in 114-450 ms (Phase 0) and
# what follows is reverb well below the level gate. Every millisecond of this
# is speech the user said and we threw away, so it is worth being tight.
MIC_GATE_TAIL_S = 0.3

VOICES = {
    "en": "en_US-lessac-medium.onnx",
    "fr": "fr_FR-siwis-medium.onnx",
    "es": "es_ES-davefx-medium.onnx",
    "hi": "hi_IN-pratham-medium.onnx",
    "ar": "ar_JO-kareem-medium.onnx",
}


class PersistentOut:
    """One long-lived callback-driven output stream, fed silence when idle.

    This is what Phase 0 concluded the virtual cable needs, and it is not
    interchangeable with sd.play(). Measured over 20 s runs of noise into the
    cable: blocking writes slipped in 5 of 6 runs at a 60 ms buffer, inserting
    silence so everything after arrived late (audible as a tick). A callback on
    one stream, opened at session start and fed zeros between utterances, put
    the only slips at stream-open - where there is nothing but silence to slip.
    PortAudio reported zero underflows throughout, so its own flag cannot be
    used to detect this.

    The cable also refuses Piper's 22.05 kHz in WASAPI shared mode, so audio is
    resampled to the device rate on the way in.
    """

    def __init__(self, device: int | None, rate: int = 48000, channels: int = 2,
                 latency: float = 0.06):
        self.rate = rate
        self.channels = channels
        self._buf: collections.deque[np.ndarray] = collections.deque()
        self._pos = 0
        self._queued = 0                      # frames not yet handed to the device
        self._lock = threading.Lock()
        self.stream = sd.OutputStream(
            device=device, samplerate=rate, channels=channels, dtype="float32",
            latency=latency, callback=self._callback)
        self.stream.start()

    def _callback(self, out, frames, time_info, status):
        out.fill(0.0)                          # silence is the default, always
        written = 0
        with self._lock:
            while written < frames and self._buf:
                chunk = self._buf[0]
                take = min(frames - written, len(chunk) - self._pos)
                out[written:written + take, :] = chunk[self._pos:self._pos + take, None]
                written += take
                self._pos += take
                self._queued -= take
                if self._pos >= len(chunk):
                    self._buf.popleft()
                    self._pos = 0

    def write(self, mono: np.ndarray, rate: int) -> float:
        """Queue mono audio, resampling to the device rate. Returns seconds queued."""
        if rate != self.rate:
            g = np.gcd(int(rate), self.rate)
            mono = resample_poly(mono, self.rate // g, int(rate) // g)
        mono = np.clip(mono.astype(np.float32), -1.0, 1.0)
        with self._lock:
            self._buf.append(mono)
            self._queued += len(mono)
            return self._queued / self.rate

    def pending_s(self) -> float:
        with self._lock:
            return self._queued / self.rate

    def close(self) -> None:
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass


class Speaker:
    """Synthesises with Piper and plays to an output device.

    `busy_until` is the contract with the capture side: while now < busy_until,
    incoming audio must be discarded.
    """

    def __init__(self, voices_dir, lang: str = "en", device: int | None = None,
                 persistent: bool = False, device_rate: int = 48000,
                 monitor_device: int | None = -1):
        from piper import PiperVoice
        self.voices_dir = voices_dir
        self.lang = lang
        self.device = device
        # Persistent mode is for the virtual cable (see PersistentOut). The
        # speakers are fine with a stream per utterance and Phase 1 proved it,
        # so that path is left exactly as it was.
        self.out = PersistentOut(device, rate=device_rate) if persistent else None
        # A confidence monitor: the same audio also played where the user can
        # hear it, so they know what the far end is getting. -1 means none;
        # None means the system default output. The clip is synthesised once
        # and played twice.
        self.monitor_device = monitor_device
        path = voices_dir / VOICES[lang]
        if not path.exists():
            raise FileNotFoundError(
                f"Piper voice for '{lang}' not found at {path}. "
                f"Download it from https://huggingface.co/rhasspy/piper-voices")
        self.voice = PiperVoice.load(str(path))
        self._lock = threading.Lock()
        self.busy_until = 0.0
        self.last_error: str | None = None

    def synthesize(self, text: str) -> tuple[np.ndarray, int, float]:
        """Returns (audio float32 mono, sample rate, synthesis ms)."""
        t0 = time.perf_counter()
        buf = BytesIO()
        with wave.open(buf, "wb") as wav:
            self.voice.synthesize_wav(text, wav)
        buf.seek(0)
        with wave.open(buf, "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            frames = wav.readframes(wav.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        return audio, rate, (time.perf_counter() - t0) * 1000

    def say(self, text: str, blocking: bool = False) -> dict:
        """Synthesise and play. Extends the echo gate for the whole duration."""
        if not text.strip():
            return {"spoken": False}
        try:
            audio, rate, synth_ms = self.synthesize(text)
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return {"spoken": False, "error": self.last_error}

        duration = len(audio) / rate

        if self.out is not None:
            # Hand it to the running stream. The gate has to cover whatever is
            # still queued ahead of this clip, not just this clip.
            queued = self.out.write(audio, rate)
            if self.monitor_device != -1:
                threading.Thread(
                    target=lambda: sd.play(audio, samplerate=rate,
                                           device=self.monitor_device, blocking=True),
                    daemon=True).start()
            self.busy_until = max(self.busy_until,
                                  time.perf_counter() + queued + GATE_TAIL_S)
            return {"spoken": True, "seconds": duration, "synth_ms": synth_ms,
                    "queued_s": round(queued, 2),
                    "rtf": synth_ms / 1000 / max(duration, 1e-6)}

        # Open the gate before the first sample is played, not after.
        self.busy_until = max(self.busy_until, time.perf_counter() + duration + GATE_TAIL_S)

        def _play():
            with self._lock:
                try:
                    sd.play(audio, samplerate=rate, device=self.device, blocking=True)
                except Exception as e:
                    self.last_error = f"{type(e).__name__}: {e}"

        if blocking:
            _play()
        else:
            threading.Thread(target=_play, daemon=True).start()
        return {"spoken": True, "seconds": duration, "synth_ms": synth_ms,
                "rtf": synth_ms / 1000 / max(duration, 1e-6)}

    def gate_open(self) -> bool:
        """True while our own voice may still be reaching the capture path."""
        return time.perf_counter() < self.busy_until

    def close(self) -> None:
        if self.out is not None:
            self.out.close()
