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
from interpreter.pipeline import Config, Pipeline           # noqa: E402
from interpreter.translate import Translator, available_pairs, UnsupportedPair  # noqa: E402


def emit(event: dict) -> None:
    event.setdefault("t", round(time.time(), 3))
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def log(msg: str) -> None:
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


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
    ap.add_argument("--demo", metavar="TEXT", nargs="?", const="Bonjour, je m'appelle Marie.")
    ap.add_argument("--devices", action="store_true")
    args = ap.parse_args()

    if args.devices:
        return list_devices()

    cfg = Config(src_lang=args.src, tgt_lang=args.tgt, whisper_size=args.whisper,
                 speak=not args.no_speak, capture_mic=not args.no_mic,
                 voices_dir=pathlib.Path(args.voices), output_device=args.output_device,
                 glossary=[t.strip() for t in args.glossary.split(",") if t.strip()])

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
        if args.demo is not None:
            return demo(cfg, args.demo)

        pipe = Pipeline(cfg, emit)
        pipe.prepare()
        pipe.start_audio()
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
