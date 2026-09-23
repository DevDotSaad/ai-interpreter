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

# Speech is this far above the learned noise floor...
SPEECH_OVER_FLOOR_DB = 10.0
# ...but never below this absolute level. Two reasons this bound is needed:
# loopback capture is POST-VOLUME, so a user at 18% speaker volume yields
# audio around -60 dBFS; and a percentile-based floor is unstable in the first
# seconds, which once put the threshold at -35 dB and silently swallowed every
# utterance. Loopback silence is digital silence (-120 dBFS), so a fixed bound
# well above that is safe.
ABSOLUTE_FLOOR_DB = -75.0


@dataclass
class Utterance:
    audio: np.ndarray
    started_at: float
    ended_at: float

    @property
    def seconds(self) -> float:
        return len(self.audio) / TARGET_RATE


class Segmenter:
    """Accumulates blocks, emits an Utterance when someone stops talking.

    Silence is measured on the WALL CLOCK, not by summing the duration of
    silent blocks. WASAPI loopback delivers no packets at all while nothing is
    playing, so when the far end stops talking the callback simply stops
    firing - and a block-counting segmenter waits forever for silence that
    never arrives. Call tick() regularly to close an utterance in that case.
    """

    def __init__(self):
        self._buf: list[np.ndarray] = []
        self._started: float | None = None
        self._last_speech_at = 0.0
        self._floor_db = -60.0
        self._seen: list[float] = []

    @property
    def floor_db(self) -> float:
        return self._floor_db

    def _update_floor(self, level_db: float) -> None:
        # The floor is the quietest recent block, not a percentile: percentiles
        # drift upward while someone is talking, which raises the threshold
        # above the very speech it is meant to detect.
        self._seen.append(level_db)
        if len(self._seen) > 300:                 # ~30 s of history
            self._seen.pop(0)
        self._floor_db = float(np.min(self._seen))

    def push(self, block: np.ndarray, now: float) -> Utterance | None:
        rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
        level_db = 20 * np.log10(rms) if rms > 1e-6 else -120.0
        self._update_floor(level_db)
        block_s = len(block) / TARGET_RATE
        threshold = max(self._floor_db + SPEECH_OVER_FLOOR_DB, ABSOLUTE_FLOOR_DB)
        is_speech = level_db > threshold

        if is_speech:
            if self._started is None:
                self._started = now
            self._buf.append(block)
            self._last_speech_at = now
        elif self._started is not None:
            self._buf.append(block)                   # keep the tail

        if self._started is None:
            return None
        if sum(len(b) for b in self._buf) / TARGET_RATE >= MAX_UTTERANCE_S:
            return self._cut(now)
        return self.tick(now)

    def tick(self, now: float) -> Utterance | None:
        """Close a pending utterance once the far end has been quiet long enough.

        Safe to call when no audio is arriving at all - which is exactly the
        case this exists for: WASAPI loopback stops delivering packets when
        nothing is playing, so the end of an utterance can only be noticed on
        the wall clock, never by counting silent blocks that never arrive.
        """
        if self._started is None:
            return None
        quiet_s = now - self._last_speech_at
        spoken_s = sum(len(b) for b in self._buf) / TARGET_RATE
        if quiet_s >= SILENCE_TO_CUT_S and spoken_s >= MIN_SPEECH_S:
            return self._cut(now)
        return None

    def _cut(self, now: float) -> Utterance:
        audio = np.concatenate(self._buf)
        started = self._started
        self.reset()
        return Utterance(audio=audio, started_at=started, ended_at=now)

    def reset(self) -> None:
        self._buf.clear()
        self._started = None
        self._last_speech_at = 0.0


class Transcriber:
    def __init__(self, model_size: str = "base", language: str | None = None):
        from faster_whisper import WhisperModel
        self.language = language
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray) -> tuple[str, float]:
        t0 = time.perf_counter()
        # Normalise before inference. Loopback level follows the user's speaker
        # volume, and Whisper transcribes a -60 dBFS signal far worse than the
        # same words at a healthy level.
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if 0 < peak < 0.7:
            audio = (audio * (0.7 / peak)).astype(np.float32)
        segments, _ = self.model.transcribe(
            audio, language=self.language, beam_size=1,
            vad_filter=True,                       # see module docstring
            condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, (time.perf_counter() - t0) * 1000
