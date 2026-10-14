"""Capture the meeting audio and the microphone at once.

The system-audio half is the piece carried over from an earlier project, because it is
the part that is genuinely hard on Windows and it already works: PyAudioWPatch
opens the default render endpoint as a WASAPI *loopback* input, which is what
the other participant's voice arrives on.

Both streams share ONE PyAudio instance and run in PortAudio's own callback
mode. Two earlier designs crashed the process with an access violation
(0xC0000005):
  - a PyAudio instance per source, created from that source's own thread -
    PortAudio's global init is not thread-safe;
  - blocking read() in reader threads - shutdown then closes a stream while a
    thread is still parked inside read().
Callbacks avoid both: nothing is created off-thread, and stopping is a plain
stop_stream() from the caller with no thread to unblock.

Audio is converted to the 16 kHz mono float32 Whisper wants, using the same
chain that project used (int16 -> mono downmix -> polyphase resample).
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


class SimulatedRoom:
    """Adds a plausible speaker-to-microphone echo to a file-based microphone.

    TEST INFRASTRUCTURE, and it exists because of a trap. The two-way test feeds
    our side in from a WAV, and that WAV contains no echo at all - so simply
    removing the microphone gate would score a perfect run while proving nothing
    about echo cancellation. Every block of it would have been believed.

    So the file gets a synthetic room: the exact audio we played, delayed, run
    through a short reverb tail, and attenuated. The default -20 dB is far worse
    than reality on this machine - the driver's own cancellation leaves our
    playback 44.5 dB down at the microphone - which is the point. The canceller
    should be measured against a hostile room, not a flattering one.
    """

    def __init__(self, reference, gain_db: float = -20.0, delay_s: float = 0.18,
                 rate: int = TARGET_RATE):
        self.reference = reference
        self.rate = rate
        self.delay_s = delay_s
        ir = np.zeros(int(0.12 * TARGET_RATE), dtype=np.float32)
        ir[0] = 1.0
        for tap, amp in [(0.013, 0.5), (0.029, -0.32), (0.048, 0.22), (0.081, -0.12)]:
            ir[int(tap * TARGET_RATE)] = amp
        ir *= np.exp(-np.arange(len(ir)) / (0.035 * TARGET_RATE))
        self.ir = ir * (10 ** (gain_db / 20))

    def echo(self, ts: float, count: int) -> np.ndarray:
        """The echo arriving in the `count` samples starting at capture time ts."""
        L = len(self.ir)
        need = count + L - 1
        start = ts - self.delay_s - (L - 1) / TARGET_RATE
        n16 = int(round(need * TARGET_RATE / self.rate)) + 1
        x = self.reference.at(start, n16)
        if not x.any():
            return np.zeros(count, dtype=np.float32)
        y = np.convolve(x, self.ir)[L - 1:]
        if self.rate != TARGET_RATE:
            g = np.gcd(int(self.rate), TARGET_RATE)
            y = resample_poly(y, self.rate // g, TARGET_RATE // g)
        out = np.zeros(count, dtype=np.float32)
        out[:min(count, len(y))] = y[:count]
        return out


class FileSource:
    """Feed a WAV into the pipeline as if it were a capture device.

    For two-way testing without two machines. The microphone cannot be used to
    simulate someone talking - Windows' echo cancellation removes anything
    coming from our own speakers - and the virtual cable cannot either, because
    the outgoing voice is written to that same cable and would be mixed into
    the very recording the test exists to inspect. A file is the only source
    that is genuinely separate from both.

    Paced to wall clock rather than pushed at once: the segmenter judges
    silence on capture timestamps, and a file dumped in one go would arrive as
    a single instant with no gaps in it at all.
    """

    def __init__(self, out: queue.Queue, path, name: str = "mic", rate: int = TARGET_RATE,
                 room=None):
        self.out = out
        self.path = str(path)
        self.name = name
        self.rate = rate
        # A SimulatedRoom, when the test wants the microphone to actually hear
        # our own speakers. Without it this source is echo-free, which would let
        # a broken echo canceller pass.
        self.room = room
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.finished = False

    def start(self) -> None:
        import soundfile as sf
        audio, rate = sf.read(self.path, dtype="int16", always_2d=True)
        self.rate = int(rate)
        self.channels = audio.shape[1]
        self._audio = audio
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        block = max(1, int(self.rate * 0.1))
        started = time.perf_counter()
        for i in range(0, len(self._audio), block):
            if self._stop.is_set():
                break
            chunk = self._audio[i:i + block]
            # Sleep until this block's real playout time, so timestamps carry
            # the same spacing a device would have given them.
            due = started + (i / self.rate)
            delay = due - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            ts = time.perf_counter()
            if self.room is not None:
                # Mix in the echo of our own playback, as a room would. Done
                # here rather than pre-rendered because what we play depends on
                # what the far end said, which is not known until the run.
                mono = chunk.reshape(-1, self.channels).mean(axis=1) if self.channels > 1 \
                    else chunk.reshape(-1).astype(np.float32)
                mixed = mono.astype(np.float32) / 32768.0 + self.room.echo(ts, len(mono))
                chunk = (np.clip(mixed, -1.0, 1.0) * 32767).astype(np.int16)
                self.channels = 1
            try:
                self.out.put_nowait((self.name, ts,
                                     chunk.tobytes(), self.channels, self.rate))
            except queue.Full:
                pass                    # same shedding rule as a real device
        self.finished = True

    def stop(self) -> None:
        self._stop.set()


class Capture:
    """Owns the PyAudio instance and both input streams."""

    def __init__(self, out: queue.Queue, want_mic: bool = True,
                 mic_index: int | None = None, want_system: bool = True):
        self.out = out
        self.want_mic = want_mic
        self.want_system = want_system
        self.mic_index = mic_index
        self._pa = None
        self._streams: list = []
        self.devices: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.overflow_blocks = 0

    def _open(self, pyaudio, info, name: str) -> None:
        rate = int(info["defaultSampleRate"])
        channels = int(info["maxInputChannels"])
        chunk = max(256, int(rate * 0.1))

        def callback(in_data, frame_count, time_info, status, _n=name,
                     _c=channels, _r=rate):
            # Kept deliberately light: timestamp and hand off. Conversion and
            # resampling happen on the consumer side.
            item = (_n, time.perf_counter(), in_data, _c, _r)
            try:
                self.out.put_nowait(item)
            except queue.Full:
                # Never block: this is PortAudio's own thread, and stalling it
                # makes the driver drop audio instead - silently, and worse.
                # Shed the OLDEST block; the newest is the one still worth
                # captioning. An unbounded queue is what let a slow consumer
                # exhaust memory and kill the process.
                try:
                    self.out.get_nowait()
                except queue.Empty:
                    pass
                self.overflow_blocks += 1
                try:
                    self.out.put_nowait(item)
                except queue.Full:
                    pass
            return (None, pyaudio.paContinue)

        stream = self._pa.open(format=pyaudio.paInt16, channels=channels, rate=rate,
                               input=True, input_device_index=info["index"],
                               frames_per_buffer=chunk, stream_callback=callback)
        self._streams.append(stream)
        self.devices[name] = info["name"]

    def start(self) -> None:
        import pyaudiowpatch as pyaudio
        self._pa = pyaudio.PyAudio()

        if self.want_system:
            try:
                self._open(pyaudio, self._pa.get_default_wasapi_loopback(), "system")
            except Exception as e:
                self.errors["system"] = f"{type(e).__name__}: {e}"

        if self.want_mic:
            try:
                info = (self._pa.get_device_info_by_index(self.mic_index)
                        if self.mic_index is not None
                        else self._pa.get_default_input_device_info())
                self._open(pyaudio, info, "mic")
            except Exception as e:
                self.errors["mic"] = f"{type(e).__name__}: {e}"

        for s in self._streams:
            s.start_stream()

    def stop(self) -> None:
        for s in self._streams:
            try:
                s.stop_stream()
                s.close()
            except Exception:
                pass
        self._streams.clear()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None

    def reader_errors(self) -> dict[str, str]:
        return dict(self.errors)
