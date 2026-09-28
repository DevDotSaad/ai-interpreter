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
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from .audio_in import TARGET_RATE, Capture, FileSource, _to_16k_mono
from .stt import LOGPROB_MIN, MIN_SPEECH_PROB, Segmenter, Transcriber, Utterance
from .translate import Translator, UnsupportedPair
from .usage import UsageRecorder
from .tts import GATE_TAIL_S, MIC_GATE_TAIL_S, Speaker


# Blocks are ~100ms. This was 50 - five seconds - back when transcription ran
# ON this queue's consumer: the loop stopped draining for the 1.6-3s a Whisper
# call takes, five seconds filled, and speech was dropped. Transcription now
# runs on its own thread, so the loop drains continuously and this is headroom
# for a burst rather than a budget that is spent every utterance.
#
# Still bounded, because unbounded growth is how the process died once. But at
# 60s it takes a catastrophe to reach, and reaching it now emits a warning
# rather than quietly losing words.
QUEUE_MAX_BLOCKS = 600

# Utterances waiting to be transcribed. Unbounded on purpose: speech that has
# already been segmented must never be thrown away for being inconvenient. If
# this grows, latency grows - which is the honest failure.
WORK_QUEUE_WARN = 4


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
    # Phase 2, the outgoing direction: our microphone, translated into the far
    # end's language, spoken into the virtual cable they hear as a microphone.
    direction: str = "incoming"              # incoming | outgoing | both
    out_src_lang: str = "en"
    out_tgt_lang: str = "fr"
    cable_device: int | None = None
    cable_rate: int = 48000
    monitor: bool = False
    # How loud an utterance must be before it is worth asking Whisper about.
    # Separate per source, because they live at different levels: a microphone
    # that hears you speak sits far above its room floor, while loopback
    # capture is post-volume and legitimately runs at -58 dBFS with the user's
    # speakers at 18%. Whisper invents fluent sentences from room tone, so this
    # is what stops fake speech reaching the far end.
    # -45 was tuned in a quiet room and measured almost nothing on a real
    # speaker: their genuine speech landed at -44 dBFS while noise-triggered
    # false utterances here measured -45.2 and -46.1, so the two populations
    # overlapped and the level gate was rejecting real sentences for no gain.
    # The logprob filter is what actually catches hallucinations.
    # A WAV standing in for the microphone, for two-way tests on one machine.
    # "I am on headphones": the incoming voice is no longer in the room, so
    # the microphone cannot hear it and the acoustic guard is pure loss. The
    # CABLE gate always stays - that path is digital and does not care what the
    # user is wearing.
    headphones: bool = False
    mic_file: str | None = None
    mic_min_db: float = -50.0
    system_min_db: float = -70.0
    # Tunable, because real speech sits closer to these than clean synthetic
    # speech does: a France 24 clip measured avg_logprob -0.79 and VAD
    # confidence 0.83 against defaults of -0.85 and 0.75. If real sentences
    # get rejected, the event says which number was short.
    min_speech_prob: float = MIN_SPEECH_PROB
    min_logprob: float = LOGPROB_MIN

    @property
    def do_incoming(self) -> bool:
        return self.direction in ("incoming", "both")

    @property
    def do_outgoing(self) -> bool:
        return self.direction in ("outgoing", "both")


class Pipeline:
    def __init__(self, cfg: Config, emit):
        self.cfg = cfg
        self.emit = emit
        self.q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX_BLOCKS)
        self.translator = Translator(glossary=cfg.glossary or None)
        self.segmenter = Segmenter()
        self.out_segmenter = Segmenter() if cfg.do_outgoing else None
        self.speaker: Speaker | None = None
        self.cable: Speaker | None = None
        self.mic_dropped = 0
        self.file_source = None
        # Cut utterances wait here for transcription. The audio loop puts
        # them in and goes straight back to draining audio.
        self.work: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        # Metering lives here, next to the numbers, so a CLI session is billed
        # exactly like one started from the overlay. It holds no credentials.
        self.usage = UsageRecorder(direction=cfg.direction)
        self.transcriber: Transcriber | None = None
        self.capture: Capture | None = None
        self.dropped_blocks = 0
        self._mic_level_at = 0.0
        self._system_level_at = 0.0
        self._running = False
        # Newest capture timestamp consumed. This, not the wall clock, is
        # "now" for the segmenter while there is still a backlog to work off.
        self._audio_clock = time.perf_counter()
        # Real pause: audio is discarded rather than queued, so resuming does
        # not replay whatever was said while the user thought it was off.
        self.paused = False

    # ------------------------------------------------------------- lifecycle
    def prepare(self) -> None:
        """Load models and validate the language pairs before opening any audio."""
        pairs = []
        if self.cfg.do_incoming:
            pairs.append((self.cfg.src_lang, self.cfg.tgt_lang))
        if self.cfg.do_outgoing:
            pairs.append((self.cfg.out_src_lang, self.cfg.out_tgt_lang))
        self.emit({"type": "status", "state": "starting", "direction": self.cfg.direction,
                   "detail": " · ".join(f"{a} -> {b}" for a, b in pairs)})
        for a, b in pairs:
            self.translator.ensure_available(a, b)

        t0 = time.perf_counter()
        self.transcriber = Transcriber(
            self.cfg.whisper_size,
            language=self.cfg.src_lang if self.cfg.do_incoming else self.cfg.out_src_lang,
            glossary=self.cfg.glossary or None, min_logprob=self.cfg.min_logprob)
        self.emit({"type": "status", "state": "model_loaded", "component": "whisper",
                   "ms": (time.perf_counter() - t0) * 1000})

        if self.cfg.do_incoming and self.cfg.speak:
            t0 = time.perf_counter()
            self.speaker = Speaker(self.cfg.voices_dir, self.cfg.tgt_lang,
                                   device=self.cfg.output_device)
            self.emit({"type": "status", "state": "model_loaded", "component": "piper",
                       "ms": (time.perf_counter() - t0) * 1000})

        if self.cfg.do_outgoing:
            # The far end's voice, on a persistent callback stream into the
            # cable - see PersistentOut for why it cannot be sd.play().
            t0 = time.perf_counter()
            self.cable = Speaker(self.cfg.voices_dir, self.cfg.out_tgt_lang,
                                 device=self.cfg.cable_device, persistent=True,
                                 device_rate=self.cfg.cable_rate,
                                 monitor_device=None if self.cfg.monitor else -1)
            self.emit({"type": "status", "state": "model_loaded", "component": "piper_cable",
                       "ms": (time.perf_counter() - t0) * 1000,
                       "voice": self.cfg.out_tgt_lang, "device": self.cfg.cable_device})

        # First translation in a process loads stanza (~4.7s measured); doing it
        # here keeps it off the user's first sentence, which then runs in ~0.2s.
        t0 = time.perf_counter()
        for a, b in pairs:
            self.translator.translate("Bonjour." if a == "fr" else "Hello.", a, b)
        self.emit({"type": "status", "state": "model_loaded", "component": "argos",
                   "ms": (time.perf_counter() - t0) * 1000})

        for a, b in pairs:
            state, note = Translator.status(a, b)
            if note:
                self.emit({"type": "notice", "pair_status": state, "message": note,
                           "pair": f"{a}->{b}"})

    def start_audio(self) -> None:
        # Outgoing needs the microphone whether or not the level meter was asked
        # for; incoming-only does not need to hold the loopback open.
        # A file standing in for the microphone replaces the device entirely,
        # so nothing real is opened and nothing acoustic can leak into it.
        want_mic_device = (self.cfg.capture_mic or self.cfg.do_outgoing) and not self.cfg.mic_file
        self.capture = Capture(self.q, want_mic=want_mic_device,
                               mic_index=self.cfg.mic_device,
                               want_system=self.cfg.do_incoming)
        self.capture.start()
        if self.cfg.mic_file:
            self.file_source = FileSource(self.q, self.cfg.mic_file, name="mic")
            self.file_source.start()
            self.capture.devices["mic"] = f"file: {self.cfg.mic_file}"

        for name, device in self.capture.devices.items():
            self.emit({"type": "status", "state": "capturing", "component": name,
                       "device": device})
        for name, err in self.capture.reader_errors().items():
            self.emit({"type": "error", "component": name, "message": err})
        if self.cfg.do_incoming and "system" not in self.capture.devices:
            raise RuntimeError("system audio (WASAPI loopback) could not be opened")
        if self.cfg.do_outgoing and not self.cfg.mic_file and "mic" not in self.capture.devices:
            raise RuntimeError("microphone could not be opened, so there is "
                               "nothing to translate outbound")

    def stop(self) -> None:
        self._running = False
        if self.file_source is not None:
            self.file_source.stop()
        written = self.usage.flush()
        if written is not None:
            self.emit({"type": "usage", "state": "recorded",
                       "path": str(written), **self.usage.record()})
        if self.capture is not None:
            self.capture.stop()
        if self.cable is not None:
            self.cable.close()          # the persistent stream outlives utterances

    # -------------------------------------------------------------- main loop
    def run(self, seconds: float | None = None) -> None:
        self._running = True
        self._worker = threading.Thread(target=self._work_loop, daemon=True)
        self._worker.start()
        self.emit({"type": "status", "state": "listening"})
        started = time.perf_counter()
        while self._running:
            if seconds and time.perf_counter() - started > seconds:
                break
            try:
                name, ts, raw, channels, rate = self.q.get(timeout=0.25)
            except queue.Empty:
                if not self.paused:
                    self._close_pending()
                continue
            self._audio_clock = ts
            if self.paused:
                # Drop it on the floor. Not buffered, not transcribed, not
                # spoken, not billed - the microphone is live at the OS level
                # but nothing here listens to it, which is what Pause has to
                # mean to someone with another person in the room.
                continue
            block = _to_16k_mono(raw, channels, rate)
            if name == "mic":
                self._on_mic(block, ts)
            else:
                self._on_system(block, ts)
            # Every iteration, not only when the queue drains: the microphone
            # keeps delivering blocks even when the system audio has gone
            # silent, so waiting for an empty queue would never close an
            # utterance while the mic is open.
            if not self.paused:
                self._close_pending()
        # Let the queued utterances finish: they are speech that was already
        # captured, and dropping them at the end is the same loss by a later name.
        if self._worker is not None:
            deadline = time.perf_counter() + 30
            while not self.work.empty() and time.perf_counter() < deadline:
                time.sleep(0.1)
            self._worker.join(timeout=5)
        self.emit({"type": "status", "state": "stopped",
                   "dropped_blocks_while_speaking": self.dropped_blocks,
                   "overflow_blocks": (self.capture.overflow_blocks
                                       if self.capture is not None else 0),
                   "discarded_fragments": self.segmenter.discarded_fragments,
                   "mic_blocks_dropped_while_speaking": self.mic_dropped})



    # ------------------------------------------------------- the work thread
    def _submit(self, kind: str, utt: Utterance) -> None:
        """Queue an utterance for transcription and return immediately.

        The audio loop must not transcribe. A Whisper call takes 1.6-3s on this
        machine, and for all of it the loop is not draining the capture queue -
        which is exactly how 552 blocks of somebody's speech got dropped in the
        two-way test. Handing off costs a thread and buys the loop back.
        """
        self.work.put((kind, utt))
        depth = self.work.qsize()
        if depth >= WORK_QUEUE_WARN:
            # Latency is growing rather than words being lost. Say so.
            self.emit({"type": "status", "state": "behind", "waiting": depth})

    def _work_loop(self) -> None:
        while True:
            try:
                kind, utt = self.work.get(timeout=0.2)
            except queue.Empty:
                if not self._running:
                    return
                continue
            try:
                if kind == "out":
                    self.handle_outgoing(utt)
                else:
                    self.handle_utterance(utt)
            except Exception as e:
                # One bad utterance must not end the call.
                self.emit({"type": "error", "component": "transcribe",
                           "message": f"{type(e).__name__}: {e}"})

    # ----------------------------------------------------------- commands
    def set_paused(self, on: bool) -> bool:
        """Stop or restart processing. Idempotent."""
        on = bool(on)
        if on == self.paused:
            return True
        self.paused = on
        if on:
            # Nothing half-formed survives a pause: a sentence cut in two by it
            # would be transcribed as two fragments on resume.
            self.segmenter.reset()
            if self.out_segmenter is not None:
                self.out_segmenter.reset()
            self.usage.pause()
        else:
            self.usage.resume()
            # Whatever arrived while paused is stale by definition.
            drained = 0
            while True:
                try:
                    self.q.get_nowait()
                    drained += 1
                except queue.Empty:
                    break
            self._audio_clock = time.perf_counter()
        self.emit({"type": "status", "state": "paused" if on else "listening",
                   "paused": on})
        return True

    def request_stop(self) -> None:
        self._running = False

    def set_languages(self, src: str | None, tgt: str | None) -> tuple[bool, str]:
        """Change the incoming pair mid-session, if the new one is usable."""
        if not src or not tgt:
            return False, "from and to are both required"
        if (src, tgt) == (self.cfg.src_lang, self.cfg.tgt_lang):
            return True, ""
        try:
            self.translator.ensure_available(src, tgt)
        except UnsupportedPair as e:
            return False, str(e)        # refuse and keep running on the old pair
        self.cfg.src_lang, self.cfg.tgt_lang = src, tgt
        if self.transcriber is not None:
            self.transcriber.language = src
        if self.cfg.do_incoming and self.speaker is not None and self.speaker.lang != tgt:
            try:
                self.speaker = Speaker(self.cfg.voices_dir, tgt,
                                       device=self.cfg.output_device)
            except Exception as e:
                return False, f"no voice for {tgt}: {e}"
        self.segmenter.reset()
        return True, ""

    def set_direction(self, direction: str | None) -> tuple[bool, str]:
        """incoming / outgoing / both, without restarting the process.

        Refused rather than half-applied when the new direction needs hardware
        or a voice this session did not open: switching to outgoing with no
        cable would look like it worked and then silently translate into
        nothing.
        """
        if direction not in ("incoming", "outgoing", "both"):
            return False, "direction must be incoming, outgoing or both"
        if direction == self.cfg.direction:
            return True, ""
        wants_out = direction in ("outgoing", "both")
        wants_in = direction in ("incoming", "both")
        if wants_out and self.cable is None:
            return False, "this session did not open the cable; restart to translate outbound"
        if wants_out and self.out_segmenter is None:
            return False, "this session did not open the microphone for outbound audio"
        if wants_in and self.capture is not None and "system" not in self.capture.devices:
            return False, "this session did not open system audio"
        self.cfg.direction = direction
        self.segmenter.reset()
        if self.out_segmenter is not None:
            self.out_segmenter.reset()
        return True, ""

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
        now = time.perf_counter() if self.q.empty() else self._audio_clock

        if self.out_segmenter is not None and not any(
                s is not None and s.gate_open() for s in (self.cable, self.speaker)):
            pending = self.out_segmenter.tick(now)
            if pending is not None:
                self.emit({"type": "vad", "state": "utterance", "direction": "outgoing",
                           "seconds": round(pending.seconds, 2)})
                self._submit("out", pending)

        if self.speaker is not None and self.speaker.gate_open():
            return
        pending = self.segmenter.tick(now)
        if pending is not None:
            self.emit({"type": "vad", "state": "utterance",
                       "seconds": round(pending.seconds, 2)})
            self._submit("in", pending)

    def _on_mic(self, block: np.ndarray, ts: float) -> None:
        if ts - self._mic_level_at >= 0.5:
            self._mic_level_at = ts
            rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
            self.emit({"type": "mic_level",
                       "db": round(20 * np.log10(rms) if rms > 1e-6 else -120.0, 1)})

        if self.out_segmenter is None or not self.cfg.do_outgoing:
            return

        # The outgoing gate, and it has to consider BOTH voices. Our French
        # going into the cable is the obvious one. The other is the incoming
        # direction's English coming out of the speakers, which this same
        # microphone hears acoustically - without that, running both directions
        # at once makes the app translate its own output back to the far end.
        # Judged on capture time, like the incoming gate, because transcription
        # runs behind capture (PRD 22.3, Phase 0 measured 114-450 ms leak).
        guards = []
        # Our French goes to the CABLE, which is a digital path to the call app
        # and is not in the room - a real microphone cannot hear it. It only
        # becomes audible when the user turns the monitor on, and only then
        # does it need to gate anything. Gating on it unconditionally cost 320
        # blocks of real speech in the two-way test for a loop that cannot
        # happen. (If someone points --mic-device at CABLE Output they have
        # wired the mic to our own output and should expect a loop.)
        if self.cfg.monitor:
            guards.append((self.cable, MIC_GATE_TAIL_S))
        # The incoming voice IS in the room, over speakers.
        if not self.cfg.headphones:
            guards.append((self.speaker, MIC_GATE_TAIL_S))
        for spk, tail in guards:
            if spk is None:
                continue
            # busy_until already carries GATE_TAIL_S; trim it back to the
            # shorter microphone tail.
            until = spk.busy_until - (GATE_TAIL_S - tail)
            if ts < until:
                self.mic_dropped += 1
                self.out_segmenter.reset()
                return

        utterance = self.out_segmenter.push(block, ts)
        if utterance is not None:
            self.emit({"type": "vad", "state": "utterance", "direction": "outgoing",
                       "seconds": round(utterance.seconds, 2)})
            self._submit("out", utterance)

    def _on_system(self, block: np.ndarray, ts: float) -> None:
        if not self.cfg.do_incoming:
            return                      # direction switched away mid-session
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
            self._submit("in", utterance)

    # ------------------------------------------------------------- one segment
    def _believable(self, utt: Utterance, floor_db: float, direction: str) -> bool:
        """Reject before Whisper ever sees it.

        Two independent reasons to disbelieve an utterance: it is quieter than
        anything that source produces when someone is really talking, or the
        VAD was never confident it was speech. Either one on its own is enough,
        because the cost of being wrong is the far end hearing a sentence
        nobody said.
        """
        if utt.level_db >= floor_db and utt.speech_prob >= self.cfg.min_speech_prob:
            return True
        self.emit({"type": "vad", "state": "rejected_too_quiet",
                   "direction": direction, "seconds": round(utt.seconds, 2),
                   "level_db": round(utt.level_db, 1), "floor_db": floor_db,
                   "speech_prob": round(utt.speech_prob, 2),
                   "min_speech_prob": self.cfg.min_speech_prob})
        return False

    def handle_outgoing(self, utt: Utterance) -> dict | None:
        """Our microphone -> the far end's language -> the virtual cable.

        Same chain as incoming, with the ends swapped and the voice written to
        the cable instead of the speakers, so a call app reading CABLE Output
        as its microphone hears the translation rather than us.
        """
        heard_at = time.perf_counter()
        src, tgt = self.cfg.out_src_lang, self.cfg.out_tgt_lang
        if not self._believable(utt, self.cfg.mic_min_db, "outgoing"):
            return None
        heard = self.transcriber.transcribe(utt.audio, language=src)
        text, stt_ms = heard.text, heard.ms
        if not text:
            self.emit({"type": "vad", "state": "no_speech_recognised",
                       "direction": "outgoing", "seconds": round(utt.seconds, 2),
                       "stt_ms": round(stt_ms), "no_speech_prob": heard.no_speech_prob,
                       "avg_logprob": heard.avg_logprob, "discarded": heard.dropped})
            return None

        try:
            tr = self.translator.translate(text, src, tgt)
        except UnsupportedPair as e:
            self.emit({"type": "error", "component": "translate", "message": str(e)})
            return None

        event = {
            "type": "caption",
            "direction": "outgoing",
            "source_lang": src, "target_lang": tgt,
            "source_text": text, "translated_text": tr.text,
            "warnings": tr.warnings,
            "audio_seconds": round(utt.seconds, 2),
            "confidence": {"level_db": round(float(utt.level_db), 1),
                           "speech_prob": round(float(utt.speech_prob), 2),
                           "no_speech_prob": heard.no_speech_prob,
                           "avg_logprob": heard.avg_logprob},
            "timing_ms": {"stt": round(stt_ms), "translate": round(tr.ms)},
        }
        self.usage.add("outgoing", utt.seconds, src, tgt)
        if self.cable is not None and tr.text:
            spoken = self.cable.say(tr.text)
            event["timing_ms"]["tts"] = round(spoken.get("synth_ms", 0))
            event["spoken"] = spoken.get("spoken", False)
            event["queued_s"] = spoken.get("queued_s")
            if spoken.get("error"):
                self.emit({"type": "error", "component": "cable", "message": spoken["error"]})
        event["timing_ms"]["total_after_speech"] = round((time.perf_counter() - heard_at) * 1000)
        self.emit(event)
        return event

    def handle_utterance(self, utt: Utterance) -> dict | None:
        heard_at = time.perf_counter()
        if not self._believable(utt, self.cfg.system_min_db, "incoming"):
            return None
        heard = self.transcriber.transcribe(utt.audio)
        text, stt_ms = heard.text, heard.ms
        if not text:
            self.emit({"type": "vad", "state": "no_speech_recognised",
                       "seconds": round(utt.seconds, 2), "stt_ms": round(stt_ms),
                       "no_speech_prob": heard.no_speech_prob,
                       "avg_logprob": heard.avg_logprob, "discarded": heard.dropped})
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
            "confidence": {"level_db": round(float(utt.level_db), 1),
                           "speech_prob": round(float(utt.speech_prob), 2),
                           "no_speech_prob": heard.no_speech_prob,
                           "avg_logprob": heard.avg_logprob},
            "timing_ms": {"stt": round(stt_ms), "translate": round(tr.ms)},
        }

        self.usage.add("incoming", utt.seconds, self.cfg.src_lang, self.cfg.tgt_lang)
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
    def process_wav(self, path, outgoing: bool = False) -> dict | None:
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
        # Measure the level so a self-test exercises the same gate live audio
        # meets. The VAD confidence is taken on trust: the caller named this
        # file, so something is meant to be in it.
        rms = float(np.sqrt(np.mean(mono * mono))) if mono.size else 0.0
        utt = Utterance(audio=mono, started_at=now, ended_at=now,
                        level_db=20 * np.log10(rms) if rms > 1e-9 else -120.0,
                        speech_prob=1.0)
        return self.handle_outgoing(utt) if outgoing else self.handle_utterance(utt)
