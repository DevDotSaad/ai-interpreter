"""Turn a stream of audio blocks into utterances, then into text.

Segmentation is energy-based with an adaptive noise floor: the floor is learned
from the quietest recent audio, so it survives a noisy room and a quiet one
without a hand-tuned threshold. An utterance ends after enough trailing silence,
which is what makes the captions arrive sentence by sentence rather than
word by word.

Whisper's own VAD is left on as a second filter, because Phase 0 measured that
without it the model invents sentences from room noise ("I'm not sure if it's a
big one. It's not a big one...") and spends 1.2-1.7x real time doing it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .audio_in import TARGET_RATE

# An utterance must be at least this long to be worth transcribing, and is cut
# after this much trailing silence. 0.6s of silence is a natural sentence gap
# without feeling laggy.
MIN_SPEECH_S = 0.4
SILENCE_TO_CUT_S = 0.6
MAX_UTTERANCE_S = 12.0

# Speech is this far above the learned noise floor.
SPEECH_OVER_FLOOR_DB = 8.0


@dataclass
class Utterance:
    audio: np.ndarray
    started_at: float
    ended_at: float

    @property
    def seconds(self) -> float:
        return len(self.audio) / TARGET_RATE


class Segmenter:
    """Accumulates blocks, emits an Utterance when someone stops talking."""

    def __init__(self):
        self._buf: list[np.ndarray] = []
        self._started: float | None = None
        self._silence_s = 0.0
        self._floor_db = -60.0
        self._seen: list[float] = []

    def _update_floor(self, level_db: float) -> None:
        # Track the quietest fifth of recent blocks as the noise floor.
        self._seen.append(level_db)
        if len(self._seen) > 200:
            self._seen.pop(0)
        if len(self._seen) >= 20:
            self._floor_db = float(np.percentile(self._seen, 20))

    def push(self, block: np.ndarray, now: float) -> Utterance | None:
        rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
        level_db = 20 * np.log10(rms) if rms > 1e-6 else -120.0
        self._update_floor(level_db)
        block_s = len(block) / TARGET_RATE
        is_speech = level_db > self._floor_db + SPEECH_OVER_FLOOR_DB

        if is_speech:
            if self._started is None:
                self._started = now
            self._buf.append(block)
            self._silence_s = 0.0
        elif self._started is not None:
            self._buf.append(block)                   # keep the tail
            self._silence_s += block_s

        if self._started is None:
            return None

        spoken_s = sum(len(b) for b in self._buf) / TARGET_RATE
        if (self._silence_s >= SILENCE_TO_CUT_S and spoken_s >= MIN_SPEECH_S) \
                or spoken_s >= MAX_UTTERANCE_S:
            audio = np.concatenate(self._buf)
            started = self._started
            self.reset()
            return Utterance(audio=audio, started_at=started, ended_at=now)
        return None

    def reset(self) -> None:
        self._buf.clear()
        self._started = None
        self._silence_s = 0.0


class Transcriber:
    def __init__(self, model_size: str = "base", language: str | None = None):
        from faster_whisper import WhisperModel
        self.language = language
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray) -> tuple[str, float]:
        t0 = time.perf_counter()
        segments, _ = self.model.transcribe(
            audio, language=self.language, beam_size=1,
            vad_filter=True,                       # see module docstring
            condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, (time.perf_counter() - t0) * 1000
