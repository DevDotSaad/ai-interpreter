"""Far-end audio for a new shipping language, built like the existing four.

build_farend.py made fr/es/hi/ar from authored translations of the six golden
phrases in phrases_multi.json. German and Portuguese have no authored
translations, so theirs are machine-translated here and the script is written
beside the WAV exactly as the others are.

THE CAVEAT THAT MATTERS, and it is the same one build_farend.py carries: the
far-end script is an INPUT. If a translation in it is clumsy, that is not
something the pipeline should be scored for - the transcriber is being asked to
recover whatever was said, and "sentences on the cable" counts the OUTGOING
direction, where the source is the fixed English script and nothing here touches
it. These sentences have had no native-speaker pass, which is why the incoming
word-accuracy column is machine scoring only and is reported as such.

    python e2e_farend_build.py de
    python e2e_farend_build.py pt
"""

from __future__ import annotations

import io
import json
import pathlib
import sys
import wave

import numpy as np
import soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "services" / "local-worker"))

from piper import PiperVoice                           # noqa: E402

VOICES = HERE / "voices" / "piper"
OUT = REPO / "test-output"
GAP_S = 2.4
UTTERANCES = 20
TARGET_RATE = 48000


def say(voice: PiperVoice, text: str):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        voice.synthesize_wav(text, w)
    buf.seek(0)
    data, rate = sf.read(buf, dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    return data, rate


def main() -> None:
    lang = sys.argv[1]
    from interpreter.tts import VOICES as SHIPPING_VOICES
    from interpreter.translate import Translator

    bank = json.loads((HERE / "phrases_multi.json").read_text(encoding="utf-8"))
    english = bank["english"]

    tr = Translator(allow_review=True)
    phrases = [tr.translate(s, "en", lang).text for s in english]
    for en, out in zip(english, phrases):
        print(f"  en: {en}")
        print(f"  {lang}: {out}")

    script = [phrases[i % len(phrases)] for i in range(UTTERANCES)]

    voice_file = SHIPPING_VOICES[lang]
    voice = PiperVoice.load(str(VOICES / voice_file))
    pieces, rate = [], None
    for text in script:
        audio, rate = say(voice, text)
        pieces.append(audio)
        pieces.append(np.zeros(int(rate * GAP_S), dtype="float32"))

    full = np.concatenate(pieces)
    if rate != TARGET_RATE:
        from scipy.signal import resample_poly

        full = resample_poly(full, TARGET_RATE, rate).astype("float32")

    wav = OUT / f"farend_{lang}.wav"
    sf.write(str(wav), full, TARGET_RATE, subtype="PCM_16")
    (OUT / f"farend_{lang}.json").write_text(
        json.dumps({"lang": lang, "gap_s": GAP_S, "script": script,
                    "voice": voice_file,
                    "note": "machine-translated from the six golden English "
                            "phrases; no native-speaker pass"},
                   ensure_ascii=False),
        encoding="utf-8")
    print(f"\nwrote {wav}  {len(full)/TARGET_RATE:.1f}s  {UTTERANCES} utterances")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
