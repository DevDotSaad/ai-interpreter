"""Local TTS benchmark: Piper vs Coqui, per language.

"Does it sound intelligible" cannot be asserted from a transcript alone, so
this measures it two ways and leaves the third to a human:

  1. INTELLIGIBILITY (objective proxy): synthesize a known sentence, transcribe
     the audio with faster-whisper, and compare to the input. If STT can read
     it back, a listener almost certainly can. Reported as word recovery and
     word error rate.
  2. LATENCY: synthesis time, and the real-time factor (synthesis time / audio
     duration). Below 1.0 means it generates faster than it plays, which is
     what a live interpreter needs.
  3. NATURALNESS: not measurable here. Every clip is saved to
     bench/tts_samples/ so it can be listened to.

Caveat worth keeping in mind when reading the numbers: Whisper `base` is itself
weaker in Hindi and Arabic than in English, so a low score is not proof the
voice is bad. The engine-vs-engine comparison within one language is the sound
part; cross-language absolutes are not.

Usage:
    python tts_bench.py --engine piper
    python tts_bench.py --engine coqui --langs es,fr
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys
import time
import wave

HERE = pathlib.Path(__file__).parent
SAMPLES = HERE / "tts_samples"
PIPER_VOICES = HERE / "voices" / "piper"

# One voice per language. Medium quality is Piper's usual production choice.
PIPER = {
    "en": "en_US-lessac-medium.onnx",
    "hi": "hi_IN-pratham-medium.onnx",
    "ar": "ar_JO-kareem-medium.onnx",
    "es": "es_ES-davefx-medium.onnx",
    "fr": "fr_FR-siwis-medium.onnx",
}

# Coqui has no dedicated Hindi or Arabic model - only the multilingual XTTS,
# which is ~1.8 GB and needs torch. Recorded here so the gap is explicit.
# Whisper picks a script for Hindi audio and often chooses Urdu, which makes a
# Devanagari reference score ~0% no matter how good the voice is. An anchor
# sentence in the target script fixes it - with the `small` model; `base` was
# not reliable enough even with the anchor.
SCRIPT_ANCHOR = {
    "hi": "यह वाक्य हिंदी में देवनागरी लिपि में लिखा गया है।",
    "ar": "هذه الجملة مكتوبة باللغة العربية.",
}

COQUI = {
    "en": "tts_models/en/ljspeech/vits",
    "es": "tts_models/es/css10/vits",
    "fr": "tts_models/fr/css10/vits",
}


_UROMAN = None


def romanize(text: str) -> str:
    """Map any script to Latin so a transcript can be compared with its source.

    Needed because Whisper transcribes Hindi audio in Urdu script often enough
    to wreck the comparison: Hindi and Urdu are the same spoken language, so
    the model picks a script and Devanagari-vs-Arabic scoring then reads 0%
    even when the audio was perfect. Romanising both sides removes the script
    from the question and leaves the sounds, which is what is being measured.
    """
    global _UROMAN
    if not any(ord(c) > 0x3FF for c in text):
        return text
    if _UROMAN is None:
        import uroman as ur
        _UROMAN = ur.Uroman()
    return _UROMAN.romanize_string(text)


def words(text: str, drop_numbers: bool = True) -> list[str]:
    """Comparable tokens. Numbers are dropped by default: TTS correctly speaks
    '0300' as words, Whisper writes those words, and the reference holds digits
    - so a correct system always scores a mismatch there. Number handling is
    reported separately instead of being folded into the error rate.
    """
    toks = re.findall(r"[^\W_]+", romanize(text).lower(), flags=re.UNICODE)
    return [t for t in toks if not (drop_numbers and any(ch.isdigit() for ch in t))]


def wer(ref: list[str], hyp: list[str]) -> float:
    """Word error rate by edit distance."""
    if not ref:
        return 0.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1] / len(ref)


def recovery(ref: list[str], hyp: list[str]) -> float:
    pool, hit = list(hyp), 0
    for w in ref:
        if w in pool:
            pool.remove(w)
            hit += 1
    return hit / len(ref) if ref else 0.0


def synth_piper(lang: str, text: str, out_path: pathlib.Path) -> float:
    from piper import PiperVoice
    global _PIPER_CACHE
    try:
        _PIPER_CACHE
    except NameError:
        _PIPER_CACHE = {}
    if lang not in _PIPER_CACHE:
        _PIPER_CACHE[lang] = PiperVoice.load(str(PIPER_VOICES / PIPER[lang]))
    voice = _PIPER_CACHE[lang]
    t0 = time.perf_counter()
    with wave.open(str(out_path), "wb") as wav:
        voice.synthesize_wav(text, wav)
    return time.perf_counter() - t0


def synth_coqui(lang: str, text: str, out_path: pathlib.Path) -> float:
    from TTS.api import TTS
    global _COQUI_CACHE
    try:
        _COQUI_CACHE
    except NameError:
        _COQUI_CACHE = {}
    if lang not in _COQUI_CACHE:
        _COQUI_CACHE[lang] = TTS(COQUI[lang], progress_bar=False)
    tts = _COQUI_CACHE[lang]
    t0 = time.perf_counter()
    tts.tts_to_file(text=text, file_path=str(out_path))
    return time.perf_counter() - t0


def duration_of(path: pathlib.Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="piper", choices=("piper", "coqui"))
    ap.add_argument("--langs", default="en,hi,ar,es,fr")
    ap.add_argument("--model", default="small",
                    help="faster-whisper model for the read-back; 'base' mis-scripts Hindi")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    SAMPLES.mkdir(exist_ok=True)
    data = json.loads((HERE / "phrases_multi.json").read_text(encoding="utf-8"))
    # Sentences 1, 2, 4, 6: plain, digits, product name, time.
    PICK = [0, 1, 3, 5]
    texts = {"en": [data["english"][i] for i in PICK]}
    for code, lang in data["languages"].items():
        texts[code] = [lang["phrases"][i] for i in PICK]

    from faster_whisper import WhisperModel
    print(f"loading faster-whisper '{args.model}' for the read-back check ...")
    stt = WhisperModel(args.model, device="cpu", compute_type="int8")
    synth = synth_piper if args.engine == "piper" else synth_coqui
    table = COQUI if args.engine == "coqui" else PIPER

    results = {}
    for lang in [c.strip() for c in args.langs.split(",")]:
        if lang not in table:
            print(f"\n=== {lang}: {args.engine} has no model for this language - SKIPPED ===")
            results[lang] = {"supported": False}
            continue
        print(f"\n{'=' * 78}\n{args.engine.upper()}  {lang}  ({table[lang]})\n{'=' * 78}")
        # Warm-up: the first call loads the model, which would otherwise be
        # charged to the first sentence's latency (2.93s vs 0.56s on English).
        try:
            synth(lang, "warm up", SAMPLES / f"_warmup_{args.engine}_{lang}.wav")
        except Exception as e:
            print(f"  (warm-up failed: {str(e)[:100]})")
        recs, wers, rtfs, secs = [], [], [], []
        for i, text in enumerate(texts[lang]):
            out = SAMPLES / f"{args.engine}_{lang}_{i}.wav"
            try:
                took = synth(lang, text, out)
            except Exception as e:
                print(f"  [FAIL] {text[:50]} -> synthesis error: {str(e)[:120]}")
                continue
            dur = duration_of(out)
            segs, _ = stt.transcribe(str(out), language=lang, beam_size=1,
                                     initial_prompt=SCRIPT_ANCHOR.get(lang),
                                     condition_on_previous_text=False)
            heard = " ".join(s.text.strip() for s in segs).strip()
            ref, hyp = words(text), words(heard)
            rec, err = recovery(ref, hyp), wer(ref, hyp)
            src_digits = re.findall(r"\d+", text)
            spoken_ok = all(d in re.sub(r"[^\d]", "", heard) for d in src_digits) if src_digits else None
            recs.append(rec); wers.append(err); rtfs.append(took / max(dur, 1e-6)); secs.append(took)
            print(f"  said : {text}")
            print(f"  heard: {heard}")
            digit_note = ("" if spoken_ok is None
                          else "  digits read back exactly" if spoken_ok
                          else "  digits verbalised (expected)")
            print(f"         recovery {rec * 100:.0f}%  WER {err * 100:.0f}%{digit_note}  "
                  f"{took:.2f}s synth for {dur:.1f}s audio (RTF {took / max(dur, 1e-6):.2f})  -> {out.name}")
        if recs:
            results[lang] = {"supported": True, "model": table[lang],
                             "recovery": statistics.mean(recs), "wer": statistics.mean(wers),
                             "rtf": statistics.mean(rtfs), "synth_s": statistics.mean(secs)}
            print(f"\n  mean recovery {results[lang]['recovery'] * 100:.0f}%   "
                  f"mean WER {results[lang]['wer'] * 100:.0f}%   mean RTF {results[lang]['rtf']:.2f}")
        else:
            results[lang] = {"supported": True, "failed": True}

    print(f"\n{'=' * 78}\nSUMMARY  ({args.engine})\n{'=' * 78}")
    print(f"  {'lang':<6} {'recovery':>9} {'WER':>7} {'RTF':>7}  model")
    for lang, r in results.items():
        if not r.get("supported"):
            print(f"  {lang:<6} {'n/a':>9} {'n/a':>7} {'n/a':>7}  (no model in this engine)")
        elif r.get("failed"):
            print(f"  {lang:<6} {'FAILED':>9}")
        else:
            print(f"  {lang:<6} {r['recovery'] * 100:>8.0f}% {r['wer'] * 100:>6.0f}% "
                  f"{r['rtf']:>7.2f}  {r['model']}")
    print("\n  RTF below 1.0 = generates faster than real time. Clips are in bench/tts_samples/.")

    if args.json_out:
        pathlib.Path(args.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        print(f"\nwrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
