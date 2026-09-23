"""Local voice output via Piper, with the echo gate Phase 0 showed is required.

The gate is not optional here. Phase 1 listens to the *system audio loopback*,
which carries whatever the speakers are playing - including our own translated
voice. Without gating, the app hears itself, transcribes itself, translates
itself, and speaks again. Phase 0 measured the leak arriving 114-450 ms after
playback depending on the machine's audio state, so the gate holds for
GATE_TAIL_S after the audio finishes.
"""

from __future__ import annotations

import threading
import time
import wave
from io import BytesIO

import numpy as np
import sounddevice as sd

# Hold the gate this long after playback ends. Phase 0's worst observed
# speaker->mic arrival was ~550 ms; 0.6 s covers it with a little margin.
GATE_TAIL_S = 0.6

VOICES = {
    "en": "en_US-lessac-medium.onnx",
    "fr": "fr_FR-siwis-medium.onnx",
    "es": "es_ES-davefx-medium.onnx",
    "hi": "hi_IN-pratham-medium.onnx",
    "ar": "ar_JO-kareem-medium.onnx",
}


class Speaker:
    """Synthesises with Piper and plays to an output device.

    `busy_until` is the contract with the capture side: while now < busy_until,
    incoming audio must be discarded.
    """

    def __init__(self, voices_dir, lang: str = "en", device: int | None = None):
        from piper import PiperVoice
        self.voices_dir = voices_dir
        self.lang = lang
        self.device = device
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
