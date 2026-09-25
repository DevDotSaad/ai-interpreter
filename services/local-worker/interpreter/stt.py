"""Turn a stream of audio blocks into utterances, then into text.

Segmentation asks Silero VAD whether each 32 ms frame is speech, and ends an
utterance after enough trailing non-speech. Silero replaced an adaptive energy
floor, which had two failures the model does not share: it is blind to *what*
the sound is, so a constant-level tone or a music bed reads as speech; and it
is a relative measure, so it needed an absolute backstop to survive loopback
capture being post-volume.

What Silero does NOT fix is pause-free audio. Measured on 120s of broadcast
French, it finds three gaps of 0.6s or more - one fewer than the energy floor
did - because the speaker genuinely does not pause. No threshold changes that
(at 0.95 the audio is still 82% speech). Continuous speech is therefore cut at
MAX_UTTERANCE_S, and the value of the VAD there is that the cut can be placed
at the least-speech-like moment available rather than at an arbitrary sample.

Whisper's own VAD is left on as a second filter, because Phase 0 measured that
without it the model invents sentences from room noise ("I'm not sure if it's a
big one. It's not a big one...") and spends 1.2-1.7x real time doing it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .audio_in import TARGET_RATE

# An utterance is cut after this much trailing silence; 0.6s is a natural
# sentence gap without feeling laggy.
SILENCE_TO_CUT_S = 0.6
MAX_UTTERANCE_S = 12.0

# How much speech makes an utterance worth a Whisper call and a translation.
# Raised from 0.4s after a live run on continuous French: sub-second fragments
# ("et", "mais") carry no context, so the NMT model degenerates into a
# repetition loop on them, which is also the slowest decode path there is.
MIN_SPEECH_S = 1.0
# ...except once the far end has genuinely stopped. A 0.6s pause mid-speech
# should not cut a fragment, but 2s of quiet means the speaker really finished,
# so a short-but-complete utterance ("Oui, bien sur.") is emitted rather than
# stranded in the buffer. Anything shorter than this is discarded unheard.
FRAGMENT_TIMEOUT_S = 2.0
ABSOLUTE_MIN_S = 0.5

# Silero runs on 512-sample frames at 16 kHz - 32 ms each.
FRAME = 512
# Frames replayed before each batch purely to warm the model's recurrent state,
# whose outputs are then thrown away. faster-whisper's wrapper resets state on
# every call, so without this the first frames of each batch are scored cold.
VAD_WARMUP_FRAMES = 16
# Frames scored per call: the delay between capturing audio and knowing whether
# it was speech. 8 frames is 256 ms, against a VAD that runs at RTF 0.003.
VAD_BATCH_FRAMES = 8
# Hysteresis, matching faster-whisper's own defaults: harder to start a speech
# run than to continue one, so a brief dip mid-word does not end an utterance.
ONSET = 0.5
OFFSET = 0.35

# Audio kept either side of the detected speech, so the transcriber is not
# handed a clip that starts or ends mid-phoneme.
PRE_ROLL_S = 0.2
TAIL_S = 0.2
# When continuous speech hits the ceiling, look this far back for the quietest
# moment and cut there instead of mid-syllable.
CEILING_SEARCH_S = 2.0


@dataclass
class Utterance:
    audio: np.ndarray
    started_at: float
    ended_at: float

    @property
    def seconds(self) -> float:
        return len(self.audio) / TARGET_RATE


def _silero_detector():
    """Score frames with the Silero model faster-whisper already ships.

    Loaded lazily: constructing a Segmenter should not cost 0.6s before the
    pipeline has decided it is going to run at all.
    """
    model = None

    def detect(audio: np.ndarray) -> np.ndarray:
        nonlocal model
        if model is None:
            from faster_whisper.vad import get_vad_model
            model = get_vad_model()
        return np.asarray(model(audio.reshape(1, -1))[0]).reshape(-1)

    return detect


class Segmenter:
    """Accumulates audio, emits an Utterance when someone stops talking.

    Silence is measured on the WALL CLOCK, not by summing the duration of
    silent blocks. WASAPI loopback delivers no packets at all while nothing is
    playing, so when the far end stops talking the callback simply stops
    firing - and a block-counting segmenter waits forever for silence that
    never arrives. Call tick() regularly to close an utterance in that case.

    `detector` is injectable so the tests can script speech without loading a
    model or synthesising audio the VAD would have to be fooled by.
    """

    def __init__(self, detector=None):
        self._detect = detector or _silero_detector()
        self._stream = np.zeros(0, dtype=np.float32)
        self._probs: list[float] = []      # one per frame of _stream, from its start
        self._start: int | None = None     # sample index where the utterance began
        self._last_speech_end: int | None = None
        self._in_speech = False
        self._clock = 0.0
        self.discarded_fragments = 0
        self.speech_prob = 0.0

    # ------------------------------------------------------------- time base
    def _time_of(self, sample: int) -> float:
        """Capture time of a sample, from the newest block's timestamp."""
        return self._clock - (len(self._stream) - sample) / TARGET_RATE

    # ----------------------------------------------------------------- input
    def push(self, block: np.ndarray, now: float) -> Utterance | None:
        self._stream = np.concatenate([self._stream, block])
        self._clock = now

        ready = (len(self._stream) - len(self._probs) * FRAME) // FRAME
        if ready >= VAD_BATCH_FRAMES:
            self._score(ready)

        if self._start is None:
            self._trim_idle()
            return None
        if (len(self._stream) - self._start) / TARGET_RATE >= MAX_UTTERANCE_S:
            return self._cut_at_ceiling()
        return self.tick(now)

    def _score(self, n_new: int) -> None:
        first = len(self._probs)
        warm = min(VAD_WARMUP_FRAMES, first)
        chunk = self._stream[(first - warm) * FRAME:(first + n_new) * FRAME]
        probs = self._detect(chunk)[warm:]
        self._probs.extend(float(p) for p in probs)
        if len(probs):
            self.speech_prob = float(probs[-1])

        for i, p in enumerate(probs):
            frame = first + i
            speech = p > (OFFSET if self._in_speech else ONSET)
            self._in_speech = speech
            if speech:
                if self._start is None:
                    self._start = max(0, frame * FRAME - int(PRE_ROLL_S * TARGET_RATE))
                self._last_speech_end = (frame + 1) * FRAME

    # ----------------------------------------------------------------- output
    def tick(self, now: float) -> Utterance | None:
        """Close a pending utterance once the far end has been quiet long enough.

        Safe to call when no audio is arriving at all - which is exactly the
        case this exists for: WASAPI loopback stops delivering packets when
        nothing is playing, so the end of an utterance can only be noticed on
        the wall clock, never by counting silent frames that never arrive.

        `now` MUST be on the same time base as the `now` passed to push(),
        which is the *capture* timestamp. Passing the wall clock while audio is
        still queued measures silence plus the processing backlog, so as soon
        as the consumer falls 0.6s behind, every call cuts a new minimum-length
        utterance mid-sentence - which then costs more transcription, which
        deepens the backlog. A live run on continuous French collapsed into a
        stream of 0.4s fragments exactly this way. The caller owns this: see
        Pipeline._close_pending.
        """
        if self._start is None or self._last_speech_end is None:
            return None
        quiet_s = now - self._time_of(self._last_speech_end)
        spoken_s = (self._last_speech_end - self._start) / TARGET_RATE
        if quiet_s >= SILENCE_TO_CUT_S and spoken_s >= MIN_SPEECH_S:
            return self._cut(now)
        if quiet_s >= FRAGMENT_TIMEOUT_S:
            if spoken_s >= ABSOLUTE_MIN_S:
                return self._cut(now)            # short, but they did finish
            self.discarded_fragments += 1        # too little to mean anything
            self.reset()
        return None

    def _cut(self, now: float) -> Utterance:
        """Close at the end of speech, keeping a short tail for the transcriber."""
        end = min(len(self._stream),
                  self._last_speech_end + int(TAIL_S * TARGET_RATE))
        utt = Utterance(audio=self._stream[self._start:end].copy(),
                        started_at=self._time_of(self._start), ended_at=now)
        self.reset()
        return utt

    def _cut_at_ceiling(self) -> Utterance:
        """Continuous speech with no pause to cut on.

        Rather than slicing at exactly MAX_UTTERANCE_S - which lands mid-word
        and costs the transcriber both sides of the boundary - take the
        least-speech-like frame in the recent past. On pause-free audio this is
        a breath rather than a silence, but it is the best boundary available,
        and it is the one thing the VAD buys us on material like this.
        """
        end_frame = len(self._probs)
        earliest = self._start // FRAME + int(MIN_SPEECH_S * TARGET_RATE / FRAME)
        lo = max(earliest, end_frame - int(CEILING_SEARCH_S * TARGET_RATE / FRAME))
        if lo < end_frame:
            cut = (lo + int(np.argmin(self._probs[lo:end_frame])) + 1) * FRAME
        else:
            cut = len(self._stream)
        cut = min(max(cut, self._start + int(MIN_SPEECH_S * TARGET_RATE)),
                  len(self._stream))

        utt = Utterance(audio=self._stream[self._start:cut].copy(),
                        started_at=self._time_of(self._start),
                        ended_at=self._time_of(cut))
        # The speaker has not stopped, so the remainder seeds the next
        # utterance instead of being thrown away.
        self._start = cut
        self._last_speech_end = max(self._last_speech_end or cut, cut)
        self._trim(cut)
        return utt

    # ------------------------------------------------------------ bookkeeping
    def _trim(self, before: int) -> None:
        """Drop consumed audio, in whole frames so _probs stays aligned."""
        frames = before // FRAME
        if frames <= 0:
            return
        self._stream = self._stream[frames * FRAME:]
        del self._probs[:frames]
        if self._start is not None:
            self._start -= frames * FRAME
        if self._last_speech_end is not None:
            self._last_speech_end -= frames * FRAME

    def _trim_idle(self) -> None:
        """While nothing is being held, keep only enough audio for a pre-roll."""
        keep = int((PRE_ROLL_S + 1.0) * TARGET_RATE)
        if len(self._stream) > keep * 2:
            self._trim(len(self._stream) - keep)

    def reset(self) -> None:
        self._trim(len(self._stream))
        self._start = None
        self._last_speech_end = None
        self._in_speech = False


class Transcriber:
    """Whisper, optionally biased towards words we already know will come up.

    `glossary` becomes Whisper's initial_prompt, which is the one lever that
    reaches the acronym problem: digit repair and name masking correct what
    *translation* damages, but an acronym misheard as "A double VOS" is already
    wrong before translation sees it. Measured on both real and synthetic
    French, seeding the prompt fixed every case tried - "BSU" back to "BCE" on
    a human speaker, "A double VSDI" back to "AWS" on a Piper clip.

    It does NOT help long digit strings, and the prompt is a real risk on
    silence: Whisper will happily emit prompt text when it hears nothing, which
    is why it stays empty unless the caller supplies terms.
    """

    def __init__(self, model_size: str = "base", language: str | None = None,
                 glossary: list[str] | None = None):
        from faster_whisper import WhisperModel
        self.language = language
        self.prompt = ", ".join(glossary) + "." if glossary else None
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> tuple[str, float]:
        """`language` overrides the default, so one model serves both directions.

        Whisper base multilingual is ~150 MB resident; loading a second copy to
        transcribe the other side of the conversation would be pure waste on a
        machine with 175-585 MB free.
        """
        t0 = time.perf_counter()
        # Normalise before inference. Loopback level follows the user's speaker
        # volume, and Whisper transcribes a -60 dBFS signal far worse than the
        # same words at a healthy level.
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if 0 < peak < 0.7:
            audio = (audio * (0.7 / peak)).astype(np.float32)
        segments, _ = self.model.transcribe(
            audio, language=language or self.language, beam_size=1,
            vad_filter=True,                       # see module docstring
            condition_on_previous_text=False,
            initial_prompt=self.prompt)
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, (time.perf_counter() - t0) * 1000
