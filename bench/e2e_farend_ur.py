"""Urdu far-end audio, built the same way as the other four languages.

build_farend.py made fr/es/hi/ar from the six golden phrases in
bench/phrases_multi.json, cycled to twenty utterances. Urdu was never built
because Urdu was refused before it got this far. Its six phrases already exist,
in Urdu script, in bench/phrases_ur_en.json - authored for the earlier Urdu
work - so this uses those and nothing new is invented.

The voice is ur_PK-aegis_female, which measured the best round trip of the two
Urdu voices in bench/results-mt-expansion/tts.json (CER 0.15 against fasih's
0.21). Its licence is UNCLEAR, so this audio is a test input only - it is the
far end of a benchmark, not something that ships.

Same shape as the others: 20 utterances, 2.4 s of silence between them, 48 kHz
mono, with the script written beside the WAV so the scorer knows what was said.
"""

from __future__ import annotations

import io
import json
import pathlib
import sys
import wave

import numpy as np
import soundfile as sf
from piper import PiperVoice

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent
VOICES = HERE / "voices" / "piper"
OUT = REPO / "test-output"

VOICE = "ur_PK-aegis_female-medium.onnx"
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
    bank = json.loads(
        (HERE / "phrases_ur_en.json").read_text(encoding="utf-8")
    )
    phrases = [p["urdu"] for p in bank["phrases"]]
    script = [phrases[i % len(phrases)] for i in range(UTTERANCES)]

    voice = PiperVoice.load(str(VOICES / VOICE))
    pieces, rate = [], None
    for text in script:
        audio, rate = say(voice, text)
        pieces.append(audio)
        pieces.append(np.zeros(int(rate * GAP_S), dtype="float32"))

    full = np.concatenate(pieces)
    if rate != TARGET_RATE:
        from scipy.signal import resample_poly

        full = resample_poly(full, TARGET_RATE, rate).astype("float32")

    wav = OUT / "farend_ur.wav"
    sf.write(str(wav), full, TARGET_RATE, subtype="PCM_16")
    (OUT / "farend_ur.json").write_text(
        json.dumps({"lang": "ur", "gap_s": GAP_S, "script": script,
                    "voice": VOICE,
                    "note": "test input only - voice licence is UNCLEAR"},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"wrote {wav}  {len(full)/TARGET_RATE:.1f}s  {UTTERANCES} utterances")


if __name__ == "__main__":
    main()
