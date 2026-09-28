"""Phase 1 local worker: French meeting audio in, English captions and voice out.

Speaks one event per line of JSON on stdout, which is what the Electron overlay
reads. Nothing else is printed to stdout, so the stream stays parseable; logs
go to stderr.

Modes:
  live        capture system audio + mic, caption continuously      (default)
  --selftest  run one WAV through STT -> translate -> TTS and exit
  --demo      play a French sentence through the speakers and caption it,
              which exercises the whole chain end to end on one machine
  --devices   list audio devices and installed language pairs, then exit

Examples:
  python run_worker.py --devices
  python run_worker.py --selftest sample_fr.wav
  python run_worker.py --demo "Bonjour, je m'appelle Marie."
  python run_worker.py --seconds 60
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
DEFAULT_VOICES = REPO / "bench" / "voices" / "piper"

sys.path.insert(0, str(HERE))
from interpreter.commands import CommandChannel             # noqa: E402
from interpreter.pipeline import Config, Pipeline           # noqa: E402
from interpreter.translate import Translator, available_pairs, UnsupportedPair  # noqa: E402


def emit(event: dict) -> None:
    event.setdefault("t", round(time.time(), 3))
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def log(msg: str) -> None:
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


def find_cable() -> tuple[int | None, int, str]:
    """Locate 'CABLE Input' on WASAPI - the endpoint we write the outgoing voice to.

    WASAPI specifically: Phase 0 measured ~2-3 ms device latency there against
    ~90 ms for the MME instance of the same endpoint. Returns (index, rate, name).
    The 16-channel variant is skipped; it is a different VB-Audio device.
    """
    import sounddevice as sd
    wasapi = next((i for i, a in enumerate(sd.query_hostapis())
                   if "WASAPI" in a["name"]), None)
    for i, d in enumerate(sd.query_devices()):
        if (d["max_output_channels"] > 0 and d["hostapi"] == wasapi
                and "CABLE INPUT" in d["name"].upper()):
            # sounddevice spells this default_samplerate; defaultSampleRate is
            # PyAudio's key, and this file talks to both libraries.
            return i, int(d["default_samplerate"]), d["name"]
    return None, 48000, ""


def list_devices() -> int:
    import pyaudiowpatch as pyaudio
    pa = pyaudio.PyAudio()
    try:
        lb = pa.get_default_wasapi_loopback()
        emit({"type": "device", "role": "system_audio", "name": lb["name"],
              "index": lb["index"], "rate": int(lb["defaultSampleRate"])})
    except Exception as e:
        emit({"type": "error", "component": "system_audio", "message": str(e)})
    try:
        mic = pa.get_default_input_device_info()
        emit({"type": "device", "role": "microphone", "name": mic["name"],
              "index": mic["index"], "rate": int(mic["defaultSampleRate"])})
    except Exception as e:
        emit({"type": "error", "component": "microphone", "message": str(e)})
    pa.terminate()

    idx, rate, name = find_cable()
    if idx is None:
        emit({"type": "error", "component": "cable",
              "message": "CABLE Input (VB-Audio Virtual Cable) not found on WASAPI. "
                         "The outgoing direction needs it; install VB-Audio Virtual Cable."})
    else:
        emit({"type": "device", "role": "cable_out", "name": name,
              "index": idx, "rate": rate})
    for pair in available_pairs():
        emit({"type": "language_pair", **pair})
    return 0


def demo(cfg: Config, text: str) -> int:
    """Simulate the far end: speak French through the speakers, and let the
    loopback capture it. Proves capture, STT, translation, captions and the
    echo gate in one run on a single machine."""
    from interpreter.tts import Speaker
    far_end = Speaker(cfg.voices_dir, cfg.src_lang, device=cfg.output_device)

    pipe = Pipeline(cfg, emit)
    pipe.prepare()
    pipe.start_audio()

    import threading
    def speak_soon():
        time.sleep(1.5)
        emit({"type": "demo", "state": "far_end_speaking", "text": text})
        far_end.say(text, blocking=True)
        emit({"type": "demo", "state": "far_end_done"})
    threading.Thread(target=speak_soon, daemon=True).start()

    pipe.run(seconds=cfg_seconds(text))
    pipe.stop()
    return 0


def demo_out(cfg: Config, text: str) -> int:
    """The outgoing chain on one machine: speak English through the SPEAKERS so
    the microphone hears it acoustically, exactly as it hears the user, and let
    the pipeline translate it into the cable.

    This is the closest a single machine gets to the real thing without a
    person talking: the audio genuinely travels through the room and the
    microphone, so mic gain, the segmenter and the gate are all exercised.
    """
    from interpreter.tts import Speaker
    me = Speaker(cfg.voices_dir, cfg.out_src_lang)      # our own voice, on the speakers

    pipe = Pipeline(cfg, emit)
    pipe.prepare()
    pipe.start_audio()

    import threading

    def speak_soon():
        time.sleep(2.0)
        emit({"type": "demo", "state": "user_speaking", "text": text})
        me.say(text, blocking=True)
        emit({"type": "demo", "state": "user_done"})

    threading.Thread(target=speak_soon, daemon=True).start()
    pipe.run(seconds=30.0 + len(text) / 10.0)
    if pipe.cable is not None:
        deadline = time.time() + 30
        while pipe.cable.out.pending_s() > 0.01 and time.time() < deadline:
            time.sleep(0.1)
        time.sleep(0.3)
    pipe.stop()
    return 0


def cfg_seconds(text: str) -> float:
    # Long enough for the far end to speak, be transcribed, translated, AND for
    # the English reply to play while we are still listening - otherwise the
    # echo gate never gets exercised and the demo proves less than it looks.
    return 35.0 + len(text) / 10.0


def main() -> int:
    # Force UTF-8 on both streams. Without this, Python picks the Windows
    # locale encoding (cp1252) when it has no console - which is exactly the
    # case under Electron - and writes "ça" as a single 0xE7 byte. Node decodes
    # the stream as UTF-8, that byte is not valid on its own, and every accented
    # French character reached the captions as U+FFFD: "c'est tout �a".
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="fr")
    ap.add_argument("--to", dest="tgt", default="en")
    ap.add_argument("--whisper", default="base")
    ap.add_argument("--voices", default=str(DEFAULT_VOICES))
    ap.add_argument("--direction", default="incoming",
                    choices=["incoming", "outgoing", "both"],
                    help="incoming: their voice -> your captions (Phase 1). "
                         "outgoing: your mic -> their language -> the virtual cable "
                         "(Phase 2). both: full duplex.")
    ap.add_argument("--out-from", dest="out_src", default="en",
                    help="language you speak (outgoing)")
    ap.add_argument("--out-to", dest="out_tgt", default="fr",
                    help="language the far end hears (outgoing)")
    ap.add_argument("--monitor", action="store_true",
                    help="also play the outgoing voice on your speakers, so you "
                         "can hear what the far end is getting")
    ap.add_argument("--mic-min-db", type=float, default=-50.0,
                    help="reject microphone audio quieter than this (dBFS) instead "
                         "of asking Whisper, which invents sentences from room tone")
    ap.add_argument("--min-speech-prob", type=float, default=None,
                    help="VAD confidence an utterance needs before Whisper is asked")
    ap.add_argument("--min-logprob", type=float, default=None,
                    help="discard Whisper output below this average log probability; raise it to be stricter about invented sentences, lower it if real speech is rejected")
    ap.add_argument("--force-endpoint", choices=("speakers", "headphones"), default=None,
                    help="override what Core Audio reports the output device to "
                         "be. For measurement only: the product detects this and "
                         "must never ask")
    ap.add_argument("--mic-echo-db", type=float, default=None,
                    help="with --mic-file, mix in a simulated room echo of our "
                         "own playback at this level. Test-only, and the reason "
                         "a two-way run measures cancellation rather than luck")
    ap.add_argument("--silence-to-cut", type=float, default=None,
                    help="trailing silence before an utterance is cut, seconds. "
                         "Pure latency: lower is faster but risks splitting "
                         "someone who pauses mid-sentence")
    ap.add_argument("--no-stream-clauses", action="store_true",
                    help="synthesise a whole translation before playing any of "
                         "it, instead of starting on its first clause")
    ap.add_argument("--no-aec", action="store_true",
                    help="turn off echo cancellation on the microphone path, to "
                         "measure what it is worth")
    ap.add_argument("--mic-file", default=None,
                    help="use a WAV as the microphone instead of a device "
                         "(two-way testing on one machine)")
    ap.add_argument("--mic-device", type=int, default=None,
                    help="PyAudio input index to use instead of the default mic")
    ap.add_argument("--cable-device", type=int, default=None,
                    help="output device index for the outgoing voice; "
                         "defaults to CABLE Input on WASAPI")
    ap.add_argument("--glossary", default="",
                    help="comma list of names and acronyms that will come up "
                         "(e.g. 'AWS,Azure,Kubernetes'). Biases Whisper towards "
                         "them AND protects them through translation.")
    ap.add_argument("--no-speak", action="store_true", help="captions only")
    ap.add_argument("--no-mic", action="store_true")
    ap.add_argument("--output-device", type=int, default=None)
    ap.add_argument("--seconds", type=float, default=None, help="stop after N seconds")
    ap.add_argument("--selftest", metavar="WAV", nargs="+",
                    help="one or more files; later ones show warm timings")
    ap.add_argument("--selftest-out", metavar="WAV", nargs="+",
                    help="run files through the OUTGOING chain and into the cable")
    ap.add_argument("--demo-out", metavar="TEXT", nargs="?",
                    const="Hello, can we move the meeting to three o'clock tomorrow?",
                    help="speak English through the speakers so the microphone hears "
                         "it, and translate it into the cable - the outgoing chain "
                         "end to end on one machine")
    ap.add_argument("--demo", metavar="TEXT", nargs="?", const="Bonjour, je m'appelle Marie.")
    ap.add_argument("--devices", action="store_true")
    ap.add_argument("--no-commands", action="store_true",
                    help="do not read commands from stdin (for piping audio in tests)")
    args = ap.parse_args()

    if args.devices:
        return list_devices()

    # The outgoing modes imply the outgoing direction; asking for both would be
    # redundant, and defaulting them to "incoming" would silently do nothing.
    if (args.selftest_out or args.demo_out is not None) and args.direction == "incoming":
        args.direction = "outgoing"

    cfg = Config(src_lang=args.src, tgt_lang=args.tgt, whisper_size=args.whisper,
                 speak=not args.no_speak, capture_mic=not args.no_mic,
                 voices_dir=pathlib.Path(args.voices), output_device=args.output_device,
                 glossary=[t.strip() for t in args.glossary.split(",") if t.strip()],
                 direction=args.direction, mic_device=args.mic_device,
                 mic_file=args.mic_file, force_endpoint=args.force_endpoint,
                 aec=not args.no_aec, mic_echo_db=args.mic_echo_db,
                 stream_clauses=not args.no_stream_clauses,
                 **({} if args.silence_to_cut is None else
                    {'silence_to_cut_s': args.silence_to_cut}),
                 monitor=args.monitor, mic_min_db=args.mic_min_db,
                 **({} if args.min_speech_prob is None else
                    {'min_speech_prob': args.min_speech_prob}),
                 **({} if args.min_logprob is None else
                    {'min_logprob': args.min_logprob}),
                 out_src_lang=args.out_src, out_tgt_lang=args.out_tgt)

    if cfg.do_outgoing:
        idx, rate, name = find_cable()
        cfg.cable_device = args.cable_device if args.cable_device is not None else idx
        cfg.cable_rate = rate
        if cfg.cable_device is None:
            emit({"type": "error", "component": "cable",
                  "message": "CABLE Input (VB-Audio Virtual Cable) not found on WASAPI. "
                             "Install it, or pass --cable-device with an output index."})
            return 2
        emit({"type": "status", "state": "cable", "device": name or cfg.cable_device,
              "index": cfg.cable_device, "rate": rate})

    try:
        if args.selftest:
            pipe = Pipeline(cfg, emit)
            pipe.prepare()
            ok = 0
            for i, wav in enumerate(args.selftest):
                emit({"type": "selftest", "file": pathlib.Path(wav).name,
                      "run": i + 1, "warm": i > 0})
                if pipe.process_wav(pathlib.Path(wav)) is not None:
                    ok += 1
                else:
                    emit({"type": "error", "component": "selftest",
                          "message": f"no speech recognised in {wav}"})
            return 0 if ok else 1
        if args.selftest_out:
            pipe = Pipeline(cfg, emit)
            pipe.prepare()
            ok = 0
            for i, wav in enumerate(args.selftest_out):
                emit({"type": "selftest", "direction": "outgoing",
                      "file": pathlib.Path(wav).name, "run": i + 1, "warm": i > 0})
                if pipe.process_wav(pathlib.Path(wav), outgoing=True) is not None:
                    ok += 1
                else:
                    emit({"type": "error", "component": "selftest",
                          "message": f"no speech recognised in {wav}"})
            # Let the cable stream drain before the process exits, or the last
            # clip is cut off mid-word.
            if pipe.cable is not None:
                deadline = time.time() + 30
                while pipe.cable.out.pending_s() > 0.01 and time.time() < deadline:
                    time.sleep(0.1)
                time.sleep(0.3)
                pipe.cable.close()
            return 0 if ok else 1
        if args.demo_out is not None:
            return demo_out(cfg, args.demo_out)
        if args.demo is not None:
            return demo(cfg, args.demo)

        pipe = Pipeline(cfg, emit)
        pipe.prepare()
        pipe.start_audio()
        # Commands arrive on stdin as JSON lines, the same shape this worker
        # writes on stdout. Started after the audio so a pause cannot land
        # before there is anything to pause.
        if not args.no_commands:
            CommandChannel(pipe, emit).start()
        try:
            pipe.run(seconds=args.seconds)
        except KeyboardInterrupt:
            pass
        finally:
            pipe.stop()
        return 0
    except UnsupportedPair as e:
        emit({"type": "error", "component": "translate", "message": str(e)})
        return 2
    except FileNotFoundError as e:
        emit({"type": "error", "component": "startup", "message": str(e)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
