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

from .audio_in import TARGET_RATE, Microphone, SystemAudio
from .stt import Segmenter, Transcriber, Utterance
from .translate import Translator, UnsupportedPair
from .tts import Speaker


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
        self.q: queue.Queue = queue.Queue()
        self.translator = Translator(glossary=cfg.glossary or None)
        self.segmenter = Segmenter()
        self.speaker: Speaker | None = None
        self.transcriber: Transcriber | None = None
        self.sources: list = []
        self.dropped_blocks = 0
        self._mic_level_at = 0.0
        self._running = False

    # ------------------------------------------------------------- lifecycle
    def prepare(self) -> None:
        """Load models and validate the language pair before opening any audio."""
        self.emit({"type": "status", "state": "starting",
                   "detail": f"{self.cfg.src_lang} -> {self.cfg.tgt_lang}"})
        self.translator.ensure_available(self.cfg.src_lang, self.cfg.tgt_lang)

        t0 = time.perf_counter()
        self.transcriber = Transcriber(self.cfg.whisper_size, language=self.cfg.src_lang)
        self.emit({"type": "status", "state": "model_loaded", "component": "whisper",
                   "ms": (time.perf_counter() - t0) * 1000})

        if self.cfg.speak:
            t0 = time.perf_counter()
            self.speaker = Speaker(self.cfg.voices_dir, self.cfg.tgt_lang,
                                   device=self.cfg.output_device)
            self.emit({"type": "status", "state": "model_loaded", "component": "piper",
                       "ms": (time.perf_counter() - t0) * 1000})

        state, note = Translator.status(self.cfg.src_lang, self.cfg.tgt_lang)
        if note:
            self.emit({"type": "notice", "pair_status": state, "message": note})

    def start_audio(self) -> None:
        system = SystemAudio(self.q)
        system.start()
        self.sources.append(system)
        if self.cfg.capture_mic:
            mic = Microphone(self.q, self.cfg.mic_device)
            mic.start()
            self.sources.append(mic)
        time.sleep(0.6)                       # let the streams open and report
        for s in self.sources:
            if s.error:
                self.emit({"type": "error", "component": s.name_, "message": s.error})
            else:
                self.emit({"type": "status", "state": "capturing", "component": s.name_,
                           "device": s.device_name})

    def stop(self) -> None:
        self._running = False
        for s in self.sources:
            s.stop()

    # -------------------------------------------------------------- main loop
    def run(self, seconds: float | None = None) -> None:
        self._running = True
        self.emit({"type": "status", "state": "listening"})
        started = time.perf_counter()
        while self._running:
            if seconds and time.perf_counter() - started > seconds:
                break
            try:
                name, ts, block = self.q.get(timeout=0.25)
            except queue.Empty:
                continue
            if name == "mic":
                self._on_mic(block, ts)
                continue
            self._on_system(block, ts)
        self.emit({"type": "status", "state": "stopped",
                   "dropped_blocks_while_speaking": self.dropped_blocks})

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
        utterance = self.segmenter.push(block, ts)
        if utterance is not None:
            self.handle_utterance(utterance)

    # ------------------------------------------------------------- one segment
    def handle_utterance(self, utt: Utterance) -> dict | None:
        heard_at = time.perf_counter()
        text, stt_ms = self.transcriber.transcribe(utt.audio)
        if not text:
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
