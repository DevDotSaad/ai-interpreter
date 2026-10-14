"""Record several inputs at once while playing a signal on one output.

This is the measurement instrument for Phase 0, and it exists because two
simpler approaches produced wrong answers during testing:

  1. sounddevice's convenience calls (sd.play / sd.rec) share one global
     stream: calling sd.play() silently *stops* a running sd.rec(). A "play
     into the cable while recording the mic" test built that way recorded
     ~0.2 s of mic and then zeros - and reported that silence as "no echo".

  2. sd.playrec() with the mic as input and the cable as output opens one
     full-duplex WASAPI stream across two unrelated devices. In testing, the
     mic side of that stream contained our playback signal even while a tap on
     the speakers showed they were silent - so the stream itself, not the room,
     was the source. Unfit for measuring leakage between those two devices.

Here every input and the output get their own explicit stream object, so none
can stop or contaminate another. Each track records the wall-clock time it
started, so arrival delays can be compared across tracks.

Track kinds:
  ("sd", device_index)   - a normal WASAPI input via sounddevice
  ("loopback", None)     - what the default speakers are rendering, via
                           PyAudioWPatch WASAPI loopback (the same capture path
                           an earlier project used for system audio)
"""

from __future__ import annotations

import threading
import time

import numpy as np
import sounddevice as sd


class _SdTrack:
    def __init__(self, device: int, rate: int):
        info = sd.query_devices(device)
        self.channels = min(2, int(info["max_input_channels"])) or 1
        self.blocks: list[np.ndarray] = []
        self.t0: float | None = None
        self.status_flags = 0
        self.stream = sd.InputStream(device=device, samplerate=rate, channels=self.channels,
                                     dtype="float32", callback=self._cb, blocksize=480)

    def _cb(self, indata, frames, time_info, status):
        if self.t0 is None:
            # Wall-clock time of the *first sample* in this block.
            self.t0 = time.perf_counter() - frames / self.stream.samplerate
        if status:
            self.status_flags += 1
        self.blocks.append(indata.copy())

    def start(self):
        self.stream.start()

    def stop(self) -> np.ndarray:
        self.stream.stop()
        self.stream.close()
        x = np.concatenate(self.blocks) if self.blocks else np.zeros((0, self.channels), np.float32)
        return x.mean(axis=1)


class _LoopbackTrack:
    """WASAPI loopback of the default render device.

    WASAPI delivers *no packets* while nothing is rendering, rather than
    packets of silence. A read loop therefore sees gaps in time, not zeros, and
    a naive concatenation compresses real time. We timestamp each block and
    re-insert the missing silence so the track stays on the wall clock.
    """

    def __init__(self, rate: int):
        import pyaudiowpatch as pyaudio
        self._pa = pyaudio.PyAudio()
        lb = self._pa.get_default_wasapi_loopback()
        self.name = lb["name"]
        self.rate = int(lb["defaultSampleRate"])
        if self.rate != rate:
            raise RuntimeError(f"loopback runs at {self.rate} Hz, expected {rate}")
        self.channels = int(lb["maxInputChannels"])
        self._blocks: list[tuple[float, np.ndarray]] = []
        self.t0: float | None = None
        self._stream = self._pa.open(format=pyaudio.paInt16, channels=self.channels,
                                     rate=self.rate, input=True,
                                     input_device_index=lb["index"],
                                     frames_per_buffer=480,
                                     stream_callback=self._cb)

    def _cb(self, in_data, frames, time_info, status):
        import pyaudiowpatch as pyaudio
        now = time.perf_counter()
        a = np.frombuffer(in_data, dtype=np.int16).reshape(-1, self.channels)
        self._blocks.append((now - frames / self.rate, a.mean(axis=1).astype(np.float32) / 32768.0))
        return (None, pyaudio.paContinue)

    def start(self):
        self.t0 = time.perf_counter()
        self._stream.start_stream()

    def stop(self) -> np.ndarray:
        self._stream.stop_stream()
        self._stream.close()
        self._pa.terminate()
        end = time.perf_counter()
        out = np.zeros(int((end - self.t0) * self.rate) + self.rate, dtype=np.float32)
        for t, a in self._blocks:
            i = int(round((t - self.t0) * self.rate))
            if 0 <= i < len(out):
                n = min(len(a), len(out) - i)
                out[i: i + n] = a[:n]
        return out


def capture_while_playing(out_device: int, signal: np.ndarray, rate: int,
                          tracks: dict[str, tuple], lead_s: float = 0.4,
                          tail_s: float = 1.5, out_latency="low",
                          callback_output: bool = False) -> dict:
    """Start every track, play `signal` (mono) on out_device, keep recording
    for tail_s, then stop. Returns per-track audio, each track's start time
    relative to the moment playback began (negative = started earlier), and
    how many output underflows occurred.

    Underflows are counted because they masquerade as a cable fault: when the
    writer misses a deadline, PortAudio pads the output with silence, so every
    later sample arrives late - which looks exactly like the cable "inserting"
    audio. On a loaded, low-RAM machine this happens with small buffers.

    callback_output=True feeds the output from PortAudio's own audio thread
    (pull model) instead of blocking writes from a Python thread (push model),
    to test whether the writer thread is what misses deadlines.
    """
    made = {}
    for name, (kind, dev) in tracks.items():
        made[name] = _SdTrack(dev, rate) if kind == "sd" else _LoopbackTrack(rate)
    for t in made.values():
        t.start()
    time.sleep(lead_s)

    out_ch = int(sd.query_devices(out_device)["max_output_channels"])
    block = np.repeat(signal.astype(np.float32)[:, None], out_ch, axis=1)
    underflows = 0

    if callback_output:
        pos = [0]
        cb_flags = [0]
        done = threading.Event()

        def feed(outdata, frames, time_info, status):
            if status.output_underflow:
                cb_flags[0] += 1
            n = min(frames, len(block) - pos[0])
            outdata[:n] = block[pos[0]: pos[0] + n]
            outdata[n:] = 0
            pos[0] += n
            if pos[0] >= len(block):
                done.set()

        out = sd.OutputStream(device=out_device, samplerate=rate, channels=out_ch,
                              dtype="float32", latency=out_latency, callback=feed)
        out.start()
        t_play = time.perf_counter()
        done.wait(timeout=len(block) / rate + 10)
        underflows = cb_flags[0]
    else:
        out = sd.OutputStream(device=out_device, samplerate=rate, channels=out_ch,
                              dtype="float32", latency=out_latency)
        out.start()
        # Reference point for every arrival figure: when the output stream started.
        # (Not start + out.latency: the buffer is empty at start, so the first
        # samples leave sooner than the nominal buffer size - measured, not assumed.)
        t_play = time.perf_counter()
        chunk = rate // 10                       # write 100 ms at a time to localise underflows
        for i in range(0, len(block), chunk):
            underflows += bool(out.write(block[i: i + chunk]))
    time.sleep(tail_s)
    out.stop()
    out.close()

    result = {"t_play": t_play, "underflows": underflows,
              "out_latency_ms": 1000.0 * out.latency, "tracks": {}}
    for name, t in made.items():
        audio = t.stop()
        result["tracks"][name] = {"audio": audio, "start_rel_s": (t.t0 or t_play) - t_play,
                                  "status_flags": getattr(t, "status_flags", 0)}
    return result


def capture_while_subprocess_plays(out_device: int, signal: np.ndarray, rate: int,
                                   tracks: dict[str, tuple], tail_s: float = 1.5,
                                   out_latency: float = 0.06) -> dict:
    """Like capture_while_playing, but the signal is played by player.py in a
    separate process, so nothing in this process can leak into the recording.

    start_rel_s here is relative to the moment the player's stream *started*.
    """
    import pathlib
    import subprocess
    import sys
    import tempfile

    import soundfile as sf

    here = pathlib.Path(__file__).parent
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        wav = f.name
    sf.write(wav, signal.astype(np.float32), rate)

    made = {name: (_SdTrack(dev, rate) if kind == "sd" else _LoopbackTrack(rate))
            for name, (kind, dev) in tracks.items()}
    for t in made.values():
        t.start()
    try:
        p = subprocess.run([sys.executable, str(here / "player.py"), "--device", str(out_device),
                            "--file", wav, "--latency", str(out_latency)],
                           capture_output=True, text=True, timeout=120)
        time.sleep(tail_s)
    finally:
        audio = {name: t.stop() for name, t in made.items()}
        pathlib.Path(wav).unlink(missing_ok=True)

    line = next((l for l in p.stdout.splitlines() if l.startswith("T_PLAY")), None)
    if line is None:
        raise RuntimeError(f"player failed: {p.stderr.strip()[-400:]}")
    t_play = float(line.split()[1])
    return {"t_play": t_play,
            "tracks": {name: {"audio": audio[name], "start_rel_s": (t.t0 or t_play) - t_play,
                              "status_flags": getattr(t, "status_flags", 0)}
                       for name, t in made.items()}}


def arrival_ms(track: dict, lag_samples: int, rate: int) -> float:
    """Convert a lag inside a track into ms after playback began."""
    return 1000.0 * (track["start_rel_s"] + lag_samples / rate)
