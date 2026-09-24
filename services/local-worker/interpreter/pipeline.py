"""Phase 1 pipeline: meeting audio -> text -> translation -> captions + voice.

Incoming direction only (PRD §22.1). The microphone is captured so its level
can be shown and the device proven, but transcribing it is the outgoing
direction, which is Phase 2.

The echo gate is the part worth reading twice. We listen to the system-audio
loopback, which carries everything the speakers play - including the translated
voice this pipeline itself produces. Blocks captured while the gate is open are
dropped by *capture timestamp*, not by when they are processed, because
transcription runs behind the capture and a block captured during playback can
easily be dequeued after it.
"""

from __future__ import annotations

import queue
import time
from dataclasses import dataclass, field

import numpy as np

from .audio_in import TARGET_RATE, Capture, _to_16k_mono
from .stt import Segmenter, Transcriber, Utterance
from .translate import Translator, UnsupportedPair
from .tts import Speaker


# Blocks are ~100ms, so this is ~5s of audio in flight. The queue is bounded
# and drops its oldest block when full, because the alternative is what a live
# run actually did: transcription fell behind, the queue grew without limit,
# and the process died on `mkl_malloc: failed to allocate memory`. Shedding
# 100ms of audio is a far better failure than losing the session - and anything
# more than 5s behind is too late to caption usefully anyway.
QUEUE_MAX_BLOCKS = 50


@dataclass
class Config:
    src_lang: str = "fr"
    tgt_lang: str = "en"
    whisper_size: str = "base"
    speak: bool = True
    capture_mic: bool = True
    voices_dir: object = None
    output_device: int | None = None
    mic_device: int | None = None
    glossary: list[str] = field(default_factory=list)


class Pipeline:
    def __init__(self, cfg: Config, emit):
        self.cfg = cfg
        self.emit = emit
        self.q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX_BLOCKS)
        self.translator = Translator(glossary=cfg.glossary or None)
        self.segmenter = Segmenter()
        self.speaker: Speaker | None = None
        self.transcriber: Transcriber | None = None
        self.capture: Capture | None = None
        self.dropped_blocks = 0
        self._mic_level_at = 0.0
        self._system_level_at = 0.0
        self._running = False
        # Newest capture timestamp consumed. This, not the wall clock, is
        # "now" for the segmenter while there is still a backlog to work off.
        self._audio_clock = time.perf_counter()

    # ------------------------------------------------------------- lifecycle
    def prepare(self) -> None:
        """Load models and validate the language pair before opening any audio."""
        self.emit({"type": "status", "state": "starting",
                   "detail": f"{self.cfg.src_lang} -> {self.cfg.tgt_lang}"})
        self.translator.ensure_available(self.cfg.src_lang, self.cfg.tgt_lang)

        t0 = time.perf_counter()
        self.transcriber = Transcriber(self.cfg.whisper_size, language=self.cfg.src_lang,
                                       glossary=self.cfg.glossary or None)
        self.emit({"type": "status", "state": "model_loaded", "component": "whisper",
                   "ms": (time.perf_counter() - t0) * 1000})

        if self.cfg.speak:
            t0 = time.perf_counter()
            self.speaker = Speaker(self.cfg.voices_dir, self.cfg.tgt_lang,
                                   device=self.cfg.output_device)
            self.emit({"type": "status", "state": "model_loaded", "component": "piper",
                       "ms": (time.perf_counter() - t0) * 1000})

        # First translation in a process loads stanza (~4.7s measured); doing it
        # here keeps it off the user's first sentence, which then runs in ~0.2s.
        t0 = time.perf_counter()
        self.translator.translate("Bonjour.", self.cfg.src_lang, self.cfg.tgt_lang)
        self.emit({"type": "status", "state": "model_loaded", "component": "argos",
                   "ms": (time.perf_counter() - t0) * 1000})

        state, note = Translator.status(self.cfg.src_lang, self.cfg.tgt_lang)
        if note:
            self.emit({"type": "notice", "pair_status": state, "message": note})

    def start_audio(self) -> None:
        self.capture = Capture(self.q, want_mic=self.cfg.capture_mic,
                               mic_index=self.cfg.mic_device)
        self.capture.start()
        for name, device in self.capture.devices.items():
            self.emit({"type": "status", "state": "capturing", "component": name,
                       "device": device})
        for name, err in self.capture.reader_errors().items():
            self.emit({"type": "error", "component": name, "message": err})
        if "system" not in self.capture.devices:
            raise RuntimeError("system audio (WASAPI loopback) could not be opened")

    def stop(self) -> None:
        self._running = False
        if self.capture is not None:
            self.capture.stop()

    # -------------------------------------------------------------- main loop
    def run(self, seconds: float | None = None) -> None:
        self._running = True
        self.emit({"type": "status", "state": "listening"})
        started = time.perf_counter()
        while self._running:
            if seconds and time.perf_counter() - started > seconds:
                break
            try:
                name, ts, raw, channels, rate = self.q.get(timeout=0.25)
            except queue.Empty:
                self._close_pending()
                continue
            self._audio_clock = ts
            block = _to_16k_mono(raw, channels, rate)
            if name == "mic":
                self._on_mic(block, ts)
            else:
                self._on_system(block, ts)
            # Every iteration, not only when the queue drains: the microphone
            # keeps delivering blocks even when the system audio has gone
            # silent, so waiting for an empty queue would never close an
            # utterance while the mic is open.
            self._close_pending()
        self.emit({"type": "status", "state": "stopped",
                   "dropped_blocks_while_speaking": self.dropped_blocks,
                   "overflow_blocks": (self.capture.overflow_blocks
                                       if self.capture is not None else 0),
                   "discarded_fragments": self.segmenter.discarded_fragments})

    def _close_pending(self) -> None:
        """Cut a pending utterance once the far end has gone quiet.

        The time base is the whole subtlety here. While blocks are still
        queued we are working through the past, so silence has to be judged on
        the newest *capture* timestamp; the wall clock would count our own
        processing backlog as silence and cut mid-sentence. Only when the queue
        is empty has all captured audio been consumed, and the wall clock
        becomes the truth - which is the case this method exists for, since
        WASAPI loopback stops delivering packets entirely during silence.
        """
        if self.speaker is not None and self.speaker.gate_open():
            return
        now = time.perf_counter() if self.q.empty() else self._audio_clock
        pending = self.segmenter.tick(now)
        if pending is not None:
            self.emit({"type": "vad", "state": "utterance",
                       "seconds": round(pending.seconds, 2)})
            self.handle_utterance(pending)

    def _on_mic(self, block: np.ndarray, ts: float) -> None:
        # Phase 1 shows the level only; transcribing the mic is Phase 2.
        if ts - self._mic_level_at < 0.5:
            return
        self._mic_level_at = ts
        rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
        self.emit({"type": "mic_level",
                   "db": round(20 * np.log10(rms) if rms > 1e-6 else -120.0, 1)})

    def _on_system(self, block: np.ndarray, ts: float) -> None:
        # Echo gate, judged by when the audio was captured.
        if self.speaker is not None and ts < self.speaker.busy_until:
            self.dropped_blocks += 1
            self.segmenter.reset()
            return
        rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
        level = 20 * np.log10(rms) if rms > 1e-6 else -120.0
        if ts - self._system_level_at > 1.0:
            self._system_level_at = ts
            self.emit({"type": "system_level", "db": round(level, 1),
                       "speech_prob": round(self.segmenter.speech_prob, 2)})
        utterance = self.segmenter.push(block, ts)
        if utterance is not None:
            self.emit({"type": "vad", "state": "utterance", 
                       "seconds": round(utterance.seconds, 2)})
            self.handle_utterance(utterance)

    # ------------------------------------------------------------- one segment
    def handle_utterance(self, utt: Utterance) -> dict | None:
        heard_at = time.perf_counter()
        text, stt_ms = self.transcriber.transcribe(utt.audio)
        if not text:
            self.emit({"type": "vad", "state": "no_speech_recognised",
                       "seconds": round(utt.seconds, 2), "stt_ms": round(stt_ms)})
            return None

        try:
            tr = self.translator.translate(text, self.cfg.src_lang, self.cfg.tgt_lang)
        except UnsupportedPair as e:
            self.emit({"type": "error", "component": "translate", "message": str(e)})
            return None

        event = {
            "type": "caption",
            "direction": "incoming",
            "source_lang": self.cfg.src_lang,
            "target_lang": self.cfg.tgt_lang,
            "source_text": text,
            "translated_text": tr.text,
            "warnings": tr.warnings,
            "audio_seconds": round(utt.seconds, 2),
            "timing_ms": {"stt": round(stt_ms), "translate": round(tr.ms)},
        }

        if self.speaker is not None and tr.text:
            spoken = self.speaker.say(tr.text)
            event["timing_ms"]["tts"] = round(spoken.get("synth_ms", 0))
            event["spoken"] = spoken.get("spoken", False)
            if spoken.get("error"):
                self.emit({"type": "error", "component": "tts", "message": spoken["error"]})

        event["timing_ms"]["total_after_speech"] = round((time.perf_counter() - heard_at) * 1000)
        self.emit(event)
        return event

    # --------------------------------------------------------------- offline
    def process_wav(self, path) -> dict | None:
        """Run one file through the pipeline. Used by the self-test, so the
        chain can be proven without depending on live audio."""
        import soundfile as sf
        audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
        mono = audio.mean(axis=1)
        if rate != TARGET_RATE:
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(int(rate), TARGET_RATE)
            mono = resample_poly(mono, TARGET_RATE // g, int(rate) // g).astype(np.float32)
        now = time.perf_counter()
        return self.handle_utterance(Utterance(audio=mono, started_at=now, ended_at=now))
