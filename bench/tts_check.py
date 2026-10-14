"""Step 3: which languages can we actually speak, legally and intelligibly.

Two questions were asked, and the licence gate (bench/LICENSES.md) only answered
half of each:

  - is there a legal Hindi voice?  Kokoro is Apache-2.0 and has four Hindi
    voices, but a licence does not make a voice intelligible.
  - is there any legal Urdu voice at all?  Piper has two that declare MIT with
    untraceable datasets, and MMS-TTS Urdu is CC-BY-NC. Whether any of them can
    be understood is a separate matter.

So this measures three things per voice:

  SPEED          synthesis latency and real-time factor. A voice that takes
                 longer than the audio it produces cannot be used in a call,
                 whatever its licence says.
  INTELLIGIBILITY a round trip. The sentence is synthesised, then handed to the
                 same faster-whisper model the product uses, and the
                 transcription is compared with the text that went in. This is
                 not a native-speaker check and is not presented as one - it
                 catches the failure that matters most here, a voice that
                 produces confident noise in the wrong language or the wrong
                 script, which is exactly how the Hindi path already broke.
  SIZE           download cost per language.

Test sentences come from FLORES-200 devtest, so every language is speaking the
same five professionally written sentences and nothing is translated by me.

Usage:
    python tts_check.py --voices piper
    python tts_check.py --voices kokoro --langs hi
    python tts_check.py --voices all --keep-wavs
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import statistics
import sys
import time
import unicodedata

HERE = pathlib.Path(__file__).parent
VOICE_DIR = HERE / "voices" / "piper"
SAMPLE_DIR = HERE / "tts-samples"
RESULTS = HERE / "results-mt-expansion"

N_SENTENCES = 5
FLORES_INDICES = [0, 25, 50, 75, 100]

FLORES_CODE = {
    "en": "eng_Latn", "fr": "fra_Latn", "es": "spa_Latn", "ar": "arb_Arab",
    "hi": "hin_Deva", "ur": "urd_Arab", "de": "deu_Latn", "pt": "por_Latn",
    "zh": "zho_Hans",
}

# Piper voices worth measuring, with the licence mark from bench/LICENSES.md so
# a fast voice with a blocked licence cannot be mistaken for a candidate.
PIPER_VOICES = {
    # shipping today
    "en_US-lessac-medium":      ("en", "UNCLEAR (Blizzard 2013 research licence)"),
    "fr_FR-siwis-medium":       ("fr", "COMMERCIAL-OK (CC-BY-4.0)"),
    "es_ES-davefx-medium":      ("es", "COMMERCIAL-OK (CC0)"),
    "ar_JO-kareem-medium":      ("ar", "UNCLEAR (dataset states no licence)"),
    "hi_IN-pratham-medium":     ("hi", "NON-COMMERCIAL (CC-BY-NC-SA-4.0)"),
    # the Urdu question
    "ur_PK-fasih-medium":       ("ur", "UNCLEAR (declares MIT, base is IndicTTS)"),
    "ur_PK-aegis_female-medium": ("ur", "UNCLEAR (declares MIT, no dataset named)"),
    # clean replacements
    "en_US-ljspeech-medium":    ("en", "COMMERCIAL-OK (public domain)"),
    "de_DE-thorsten-medium":    ("de", "COMMERCIAL-OK (CC0)"),
    "pt_BR-faber-medium":       ("pt", "COMMERCIAL-OK (CC0)"),
    "zh_CN-chaowen-medium":     ("zh", "COMMERCIAL-OK (CC0)"),
    # espeak-based, so it actually runs on Piper 1.8.0 - but its dataset
    # licence is stated only as "Unknown", so it cannot ship as things stand.
    "zh_CN-huayan-medium":      ("zh", "UNCLEAR (dataset licence stated as Unknown)"),
}

# where each voice lives in rhasspy/piper-voices
PIPER_PATHS = {
    "en_US-lessac-medium": "en/en_US/lessac/medium",
    "en_US-ljspeech-medium": "en/en_US/ljspeech/medium",
    "fr_FR-siwis-medium": "fr/fr_FR/siwis/medium",
    "es_ES-davefx-medium": "es/es_ES/davefx/medium",
    "ar_JO-kareem-medium": "ar/ar_JO/kareem/medium",
    "hi_IN-pratham-medium": "hi/hi_IN/pratham/medium",
    "ur_PK-fasih-medium": "ur/ur_PK/fasih/medium",
    "ur_PK-aegis_female-medium": "ur/ur_PK/aegis_female/medium",
    "de_DE-thorsten-medium": "de/de_DE/thorsten/medium",
    "pt_BR-faber-medium": "pt/pt_BR/faber/medium",
    "zh_CN-chaowen-medium": "zh/zh_CN/chaowen/medium",
    "zh_CN-huayan-medium": "zh/zh_CN/huayan/medium",
}

# Kokoro: Apache-2.0. One voice per language it covers that we care about.
KOKORO_VOICES = {
    "hi": ("hf_alpha", "h"),
    "en": ("af_heart", "a"),
    "es": ("ef_dora", "e"),
    "fr": ("ff_siwis", "f"),
    "pt": ("pf_dora", "p"),
    "zh": ("zf_xiaoxiao", "z"),
}
# no Urdu, no Arabic, no German in Kokoro


def flores_dir() -> pathlib.Path:
    env = os.environ.get("FLORES_DIR")
    if env and pathlib.Path(env).exists():
        return pathlib.Path(env)
    raise SystemExit("set FLORES_DIR to the directory of .devtest files")


def sentences(lang: str) -> list[str]:
    lines = (flores_dir() / f"{FLORES_CODE[lang]}.devtest").read_text(
        encoding="utf-8"
    ).splitlines()
    return [lines[i] for i in FLORES_INDICES]


# ----------------------------------------------------------------------------
# scoring the round trip


def normalise(text: str) -> str:
    """Strip what a transcription cannot be expected to reproduce: case,
    punctuation, and whitespace runs. Unicode is NFC'd first so Devanagari and
    Perso-Arabic compare by character, not by composition accident."""
    text = unicodedata.normalize("NFC", text)
    text = "".join(
        c for c in text
        if not unicodedata.category(c).startswith("P")
        and not unicodedata.category(c).startswith("S")
    )
    return re.sub(r"\s+", " ", text).strip().lower()


def cer(ref: str, hyp: str) -> float:
    """Character error rate by edit distance, on normalised text."""
    r, h = normalise(ref), normalise(hyp)
    if not r:
        return 0.0 if not h else 1.0
    prev = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        cur = [i]
        for j, hc in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / len(r)


SCRIPT_RANGES = {
    "deva": (0x0900, 0x097F),
    "arab": (0x0600, 0x06FF),
    "han": (0x4E00, 0x9FFF),
}


def script_share(text: str, which: str) -> float:
    lo, hi = SCRIPT_RANGES[which]
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if lo <= ord(c) <= hi) / len(letters)


# ----------------------------------------------------------------------------
# engines


def fetch_piper(voice: str) -> pathlib.Path:
    """Download a voice from rhasspy/piper-voices if it is not already here."""
    onnx = VOICE_DIR / f"{voice}.onnx"
    if onnx.exists():
        return onnx
    import urllib.request

    path = PIPER_PATHS[voice]
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{path}"
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    for suffix in (".onnx", ".onnx.json"):
        url = f"{base}/{voice}{suffix}"
        dest = VOICE_DIR / f"{voice}{suffix}"
        print(f"    downloading {voice}{suffix} ...", flush=True)
        urllib.request.urlretrieve(url, dest)
    return onnx


def piper_rows(langs: list[str], keep: bool) -> list[dict]:
    from piper import PiperVoice, SynthesisConfig
    import wave

    rows = []
    for voice, (lang, licence) in PIPER_VOICES.items():
        if lang not in langs:
            continue
        try:
            onnx = fetch_piper(voice)
        except Exception as e:  # noqa: BLE001
            print(f"  {voice:28} DOWNLOAD FAILED {type(e).__name__}: {e}")
            rows.append({"voice": voice, "lang": lang, "licence": licence,
                         "error": f"download: {type(e).__name__}: {e}"})
            continue

        try:
            v = PiperVoice.load(str(onnx))
        except Exception as e:  # noqa: BLE001
            print(f"  {voice:28} LOAD FAILED {type(e).__name__}: {e}")
            rows.append({"voice": voice, "lang": lang, "licence": licence,
                         "error": f"load: {type(e).__name__}: {e}"})
            continue

        cfg = SynthesisConfig(length_scale=1.0)
        out_dir = SAMPLE_DIR / voice
        out_dir.mkdir(parents=True, exist_ok=True)
        times, audio_secs, wavs = [], [], []
        synth_error = None
        for i, text in enumerate(sentences(lang)):
            wav_path = out_dir / f"{i:02d}.wav"
            try:
                t0 = time.perf_counter()
                with wave.open(str(wav_path), "wb") as wf:
                    v.synthesize_wav(text, wf, syn_config=cfg)
                times.append((time.perf_counter() - t0) * 1000)
                with wave.open(str(wav_path)) as wf:
                    audio_secs.append(wf.getnframes() / wf.getframerate())
                wavs.append(wav_path)
            except Exception as e:  # noqa: BLE001
                # A voice that cannot speak one sentence must not take the
                # whole sweep down with it - zh_CN-chaowen does exactly this.
                synth_error = f"{type(e).__name__}: {e}"
                break

        if not times:
            print(f"  {voice:28} SYNTH FAILED {synth_error}")
            rows.append({"voice": voice, "lang": lang, "licence": licence,
                         "error": f"synthesize: {synth_error}"})
            del v
            continue

        row = _finish(voice, lang, licence, times, audio_secs, wavs,
                      onnx.stat().st_size, keep)
        if synth_error:
            row["partial"] = f"stopped after {len(times)} of {N_SENTENCES}: {synth_error}"
        rows.append(row)
        del v
    return rows


def kokoro_rows(langs: list[str], keep: bool) -> list[dict]:
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    rows = []
    for lang in langs:
        if lang not in KOKORO_VOICES:
            print(f"  kokoro has no {lang}")
            rows.append({"voice": f"kokoro/{lang}", "lang": lang,
                         "licence": "COMMERCIAL-OK (Apache-2.0)",
                         "error": "language not in Kokoro"})
            continue
        voice, code = KOKORO_VOICES[lang]
        try:
            pipe = KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M")
        except Exception as e:  # noqa: BLE001
            print(f"  kokoro/{voice:20} INIT FAILED {type(e).__name__}: {e}")
            rows.append({"voice": f"kokoro/{voice}", "lang": lang,
                         "licence": "COMMERCIAL-OK (Apache-2.0)",
                         "error": f"init: {type(e).__name__}: {e}"})
            continue

        out_dir = SAMPLE_DIR / f"kokoro-{voice}"
        out_dir.mkdir(parents=True, exist_ok=True)
        times, audio_secs, wavs = [], [], []
        for i, text in enumerate(sentences(lang)):
            wav_path = out_dir / f"{i:02d}.wav"
            t0 = time.perf_counter()
            chunks = [a for _, _, a in pipe(text, voice=voice)]
            dt = (time.perf_counter() - t0) * 1000
            if not chunks:
                continue
            audio = np.concatenate([np.asarray(c, dtype="float32") for c in chunks])
            sf.write(str(wav_path), audio, 24000)
            times.append(dt)
            audio_secs.append(len(audio) / 24000)
            wavs.append(wav_path)

        size = _kokoro_size()
        rows.append(_finish(f"kokoro/{voice}", lang,
                            "COMMERCIAL-OK (Apache-2.0)",
                            times, audio_secs, wavs, size, keep))
        del pipe
    return rows


def _kokoro_size() -> int:
    hub = pathlib.Path.home() / ".cache/huggingface/hub"
    total = 0
    for d in hub.glob("models--hexgrad--Kokoro-82M/**/*"):
        if d.is_file():
            total += d.stat().st_size
    return total


# ----------------------------------------------------------------------------
# the round trip


_WHISPER = None


def whisper():
    global _WHISPER
    if _WHISPER is None:
        from faster_whisper import WhisperModel

        _WHISPER = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER


def _finish(voice, lang, licence, times, audio_secs, wavs, size_bytes, keep):
    row = {
        "voice": voice,
        "lang": lang,
        "licence": licence,
        "n": len(times),
        "synth_ms_median": round(statistics.median(times)) if times else None,
        "audio_s_median": round(statistics.median(audio_secs), 2) if audio_secs else None,
        "size_mb": round(size_bytes / 2**20, 1),
    }
    if times and audio_secs:
        # real-time factor: synthesis seconds per second of speech. Under 1.0
        # means it can keep up with speech; the pipeline needs well under.
        rtf = [t / 1000 / a for t, a in zip(times, audio_secs) if a > 0]
        row["rtf_median"] = round(statistics.median(rtf), 3)

    # round trip through the product's own STT
    m = whisper()
    refs = sentences(lang)
    cers, hyps = [], []
    for wav, ref in zip(wavs, refs):
        segs, _ = m.transcribe(str(wav), language=lang, beam_size=1)
        hyp = " ".join(s.text for s in segs).strip()
        hyps.append(hyp)
        cers.append(cer(ref, hyp))
    if cers:
        row["roundtrip_cer_median"] = round(statistics.median(cers), 3)
        row["roundtrip_cer_worst"] = round(max(cers), 3)
    row["roundtrip"] = [
        {"text": refs[i], "heard": hyps[i], "cer": round(cers[i], 3)}
        for i in range(len(hyps))
    ][:3]

    want = {"hi": "deva", "ur": "arab", "ar": "arab", "zh": "han"}.get(lang)
    if want and hyps:
        row["heard_script_share"] = round(
            statistics.fmean(script_share(h, want) for h in hyps), 3
        )

    print(
        f"  {voice:28} synth {row['synth_ms_median']} ms  "
        f"RTF {row.get('rtf_median')}  "
        f"round-trip CER {row.get('roundtrip_cer_median')}  "
        f"{row['size_mb']} MB   [{licence}]",
        flush=True,
    )
    if not keep:
        for w in wavs[2:]:
            w.unlink(missing_ok=True)
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", default="all", choices=["piper", "kokoro", "all"])
    ap.add_argument("--langs", default="en,fr,es,ar,hi,ur,de,pt,zh")
    ap.add_argument("--keep-wavs", action="store_true")
    args = ap.parse_args()

    langs = [l.strip() for l in args.langs.split(",") if l.strip()]
    out = {"sentences": N_SENTENCES,
           "test_set": f"FLORES-200 devtest indices {FLORES_INDICES}",
           "stt": "faster-whisper base int8, beam 1 - the product's own STT",
           "rows": []}

    if args.voices in ("piper", "all"):
        print("--- Piper ---")
        out["rows"] += piper_rows(langs, args.keep_wavs)
    if args.voices in ("kokoro", "all"):
        print("--- Kokoro ---")
        out["rows"] += kokoro_rows(langs, args.keep_wavs)

    RESULTS.mkdir(parents=True, exist_ok=True)
    dest = RESULTS / "tts.json"

    # Merge with what earlier runs measured: Piper and Kokoro are driven in
    # separate processes because they cannot both be resident here, so each run
    # must add to the table rather than replace it.
    if dest.exists():
        try:
            prev = json.loads(dest.read_text(encoding="utf-8"))
            fresh = {r["voice"] for r in out["rows"]}
            out["rows"] = [
                r for r in prev.get("rows", []) if r["voice"] not in fresh
            ] + out["rows"]
        except Exception:  # noqa: BLE001
            pass

    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nwrote {dest} ({len(out['rows'])} voices)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
