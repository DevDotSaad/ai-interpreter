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
import os
import re
import threading
import time
import wave
from io import BytesIO

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

# Hold the loopback gate this long after playback ends.
#
# Was 0.6 s, on the strength of Phase 0's 114-450 ms figure - but that figure is
# the SPEAKER-TO-MICROPHONE acoustic path, and the loopback is not that path. The
# loopback captures the system mix digitally, so its lag is buffer latency.
# Measured directly (bench/RESULTS-latency.md): a 1.000 s tone came back as
# 1.060 s, three trials, identical - a 60 ms tail. The other 540 ms was the far
# end's speech being discarded every time we spoke, for nothing.
#
# 0.15 s is 2.5x the measured tail, which leaves room for block granularity and
# jitter without paying for a room that is not in the signal path.
GATE_TAIL_S = 0.15

# The MICROPHONE side is the one that really does cross a room: 114-450 ms
# direct path (Phase 0), then reverb. It stays at 0.3 s, and it is now LONGER
# than the loopback tail rather than shorter - which is the right way round, and
# was the wrong way round while the loopback figure was borrowed from the
# acoustic measurement. It also almost never applies any more: the echo is
# cancelled instead, and this gate is a fallback for a measured failure.
MIC_GATE_TAIL_S = 0.3

# Speaking rate, as a multiple of the voice's natural pace.
SPEAK_RATE = 1.1             # always a little brisk: a call is not an audiobook
SPEAK_RATE_BUSY = 1.2        # when translations are queueing behind each other
SPEAK_RATE_MAX = 1.25        # hard ceiling; past this it stops sounding human
QUEUE_HURRY_CLIPS = 2        # clips already waiting before we speed up

# Where a sentence may be broken so the first piece can start playing while the
# rest is still being synthesised. Only at punctuation that already marks a pause
# in speech, so the seam is inaudible - never mid-phrase.
CLAUSE_SPLIT = re.compile(r"(?<=[,;:])\s+")

class UnsupportedVoice(RuntimeError):
    pass


# One voice per shipping language. Every entry here has a dataset licence that
# permits commercial use, read on 2026-10-09 and recorded in bench/LICENSES.md.
#
# en_US-lessac was removed: its dataset is the Blizzard 2013 Lessac corpus, which
# is licensed for research only, to a named licensee, with each download manually
# approved. en_US-ljspeech is public domain and measured the same speed
# (RTF 0.16) and a comparable round trip (CER 0.05) in bench/tts_check.py.
#
# fr_FR-siwis, es_ES-davefx and ar_JO-kareem were each finetuned FROM lessac, so
# the same question reaches them; siwis (CC-BY-4.0) and davefx (CC0) have clean
# dataset licences of their own, and Arabic is untouched by this change and
# remains unshipped.
VOICES = {
    "en": "en_US-ljspeech-medium.onnx",   # public domain
    "fr": "fr_FR-siwis-medium.onnx",      # CC-BY-4.0
    "es": "es_ES-davefx-medium.onnx",     # CC0
    "de": "de_DE-thorsten-medium.onnx",   # CC0
    "pt": "pt_BR-faber-medium.onnx",      # CC0
    "hi": "hi_IN-pratham-medium.onnx",    # CC-BY-NC-SA-4.0 - NOT shipped; hi is
    "ar": "ar_JO-kareem-medium.onnx",     # UNCLEAR - NOT shipped; see PAIR_STATUS
}

# Benchmark-only additions, as "lang=file.onnx,lang=file.onnx".
#
# The language-expansion benchmark needs to speak languages this product does
# not ship a voice for - Urdu above all. Those voices are not added to the map
# above on purpose: every Urdu voice found has an UNCLEAR licence
# (bench/LICENSES.md), so putting one in the shipping map would quietly make it
# shippable. An env var keeps the experiment possible and the product unchanged.
#
#   INTERPRETER_EXTRA_VOICES=ur=ur_PK-aegis_female-medium.onnx
#
# NOTHING THAT SHIPS SETS THIS. It is set only from a bench harness shell, so an
# installed copy of this worker has no Urdu voice and cannot acquire one by
# accident. Verified by grep across the repo.
_extra = os.environ.get("INTERPRETER_EXTRA_VOICES", "").strip()
if _extra:
    for item in _extra.split(","):
        if "=" in item:
            lang, filename = item.split("=", 1)
            VOICES[lang.strip()] = filename.strip()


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

    def write(self, mono: np.ndarray, rate: int) -> tuple[float, float]:
        """Queue mono audio, resampling to the device rate.

        Returns (wait_s, total_s): how long until THIS clip starts being played,
        and how long until the queue is empty. The two were one number, returned
        after appending, which meant it already contained this clip's own
        duration - so every "audible latency" figure built on it was inflated by
        a whole sentence of French, about 3 s. They are separate now because they
        answer different questions: the gate needs the total, and the latency
        measurement needs the wait.
        """
        if rate != self.rate:
            g = np.gcd(int(rate), self.rate)
            mono = resample_poly(mono, self.rate // g, int(rate) // g)
        mono = np.clip(mono.astype(np.float32), -1.0, 1.0)
        with self._lock:
            wait = self._queued / self.rate
            self._buf.append(mono)
            self._queued += len(mono)
            return wait, self._queued / self.rate

    def pending_clips(self) -> int:
        """How many whole clips are still waiting to be played."""
        with self._lock:
            return len(self._buf)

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
                 monitor_device: int | None = -1, on_played=None):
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
        # Called with (audio, rate, t_start) for every clip that will be audible
        # in the room. This is the echo canceller's reference signal: because we
        # synthesise our own output, it is exact rather than estimated, which is
        # what makes cancelling the echo preferable to muting the microphone.
        self.on_played = on_played
        # A language with no voice is a KeyError here otherwise, which reaches
        # the user as a bare traceback. Urdu is the live case: it has
        # translation models in both directions and no Piper voice at all.
        if lang not in VOICES:
            raise UnsupportedVoice(
                f"There is no voice for '{lang}', so it cannot be spoken. "
                f"Voices exist for: {', '.join(sorted(VOICES))}.")
        path = voices_dir / VOICES[lang]
        if not path.exists():
            raise FileNotFoundError(
                f"Piper voice for '{lang}' not found at {path}. "
                f"Download it from https://huggingface.co/rhasspy/piper-voices")
        self.voice = PiperVoice.load(str(path))
        self._lock = threading.Lock()
        self.busy_until = 0.0
        self.last_error: str | None = None

    def _length_scale(self) -> float:
        """Piper's length_scale: below 1.0 is faster speech.

        The far end hears us late mostly because the previous sentence is still
        playing - the cable plays clips in order and two cannot be spoken at
        once. Shortening the audio shortens the queue, so the speed is raised
        when clips are stacking up and left alone when they are not.

        Capped at 1.25x. Past that the French stops sounding like a person, and a
        translation nobody can follow is not a latency win.
        """
        speed = SPEAK_RATE
        if self.out is not None and self.out.pending_clips() >= QUEUE_HURRY_CLIPS:
            speed = SPEAK_RATE_BUSY
        return 1.0 / min(speed, SPEAK_RATE_MAX)

    def synthesize(self, text: str) -> tuple[np.ndarray, int, float]:
        """Returns (audio float32 mono, sample rate, synthesis ms)."""
        from piper.config import SynthesisConfig
        t0 = time.perf_counter()
        buf = BytesIO()
        cfg = SynthesisConfig(length_scale=self._length_scale())
        with wave.open(buf, "wb") as wav:
            self.voice.synthesize_wav(text, wav, syn_config=cfg)
        buf.seek(0)
        with wave.open(buf, "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            frames = wav.readframes(wav.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        return audio, rate, (time.perf_counter() - t0) * 1000

    def say_streaming(self, text: str) -> dict:
        """Queue the first clause as soon as it exists, then the rest.

        The far end starts hearing the sentence after one clause has been
        synthesised instead of all of it. The TRANSLATION is still done on the
        whole sentence first, which is the important difference from splitting
        earlier in the chain: translating clause by clause was measured at 0.98
        median fidelity, but it dropped "Premierement" from one sentence outright
        and shifted register in another, and an interpreter that quietly loses
        words is worse than one that is 200 ms slower.

        Only worth doing on the cable, which has a queue to put clips into.
        """
        if self.out is None or not text.strip():
            return self.say(text)
        parts = CLAUSE_SPLIT.split(text.strip())
        parts = [p for p in parts if p.strip()]
        if len(parts) < 2:
            return self.say(text)

        first_wait = None
        total_s = synth_ms = 0.0
        for part in parts:
            try:
                audio, rate, ms = self.synthesize(part)
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"
                return {"spoken": False, "error": self.last_error}
            wait, total = self.out.write(audio, rate)
            if first_wait is None:
                first_wait = wait
            total_s += len(audio) / rate
            synth_ms += ms
            if self.monitor_device != -1:
                threading.Thread(
                    target=lambda a=audio, r=rate: sd.play(a, samplerate=r,
                                                           device=self.monitor_device,
                                                           blocking=True),
                    daemon=True).start()
                self._played(audio, rate, time.perf_counter())
            self.busy_until = max(self.busy_until,
                                  time.perf_counter() + total + GATE_TAIL_S)
        return {"spoken": True, "seconds": total_s, "synth_ms": synth_ms,
                "wait_s": round(first_wait or 0.0, 2), "queued_s": round(total, 2),
                "clauses": len(parts),
                "rtf": synth_ms / 1000 / max(total_s, 1e-6)}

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
            wait, total = self.out.write(audio, rate)
            if self.monitor_device != -1:
                threading.Thread(
                    target=lambda: sd.play(audio, samplerate=rate,
                                           device=self.monitor_device, blocking=True),
                    daemon=True).start()
                # Only the monitor puts this clip in the room; the cable itself
                # is a digital path to the call app and no microphone hears it.
                self._played(audio, rate, time.perf_counter())
            # The gate has to cover the whole queue, this clip included.
            self.busy_until = max(self.busy_until,
                                  time.perf_counter() + total + GATE_TAIL_S)
            return {"spoken": True, "seconds": duration, "synth_ms": synth_ms,
                    # wait_s is what the far end actually waits before hearing
                    # this sentence start. queued_s is the whole queue, kept for
                    # the gate and for seeing when the cable is falling behind.
                    "wait_s": round(wait, 2), "queued_s": round(total, 2),
                    "rtf": synth_ms / 1000 / max(duration, 1e-6)}

        # Open the gate before the first sample is played, not after.
        self.busy_until = max(self.busy_until, time.perf_counter() + duration + GATE_TAIL_S)
        # This one goes to the user's own output, so it is in the room unless
        # they are wearing headphones. Handed to the canceller either way: if it
        # is not audible there is nothing to correlate with and nothing happens,
        # and that is cheaper than being wrong about which it was.
        self._played(audio, rate, time.perf_counter())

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

    def _played(self, audio: np.ndarray, rate: int, t_start: float) -> None:
        """Tell the canceller what is about to be audible, and when.

        t_start is when we hand the clip over, which is slightly EARLIER than the
        first sample actually leaves the speaker - device latency sits in
        between. Early is the safe direction: the adaptive filter spans 512 ms
        and simply learns the delay, whereas a reference that arrived late would
        be asking it to cancel something it has not been given yet.
        """
        if self.on_played is None:
            return
        try:
            self.on_played(audio, rate, t_start)
        except Exception as e:                  # never break playback over this
            self.last_error = f"{type(e).__name__}: {e}"

    def gate_open(self) -> bool:
        """True while our own voice may still be reaching the capture path."""
        return time.perf_counter() < self.busy_until

    def close(self) -> None:
        if self.out is not None:
            self.out.close()
