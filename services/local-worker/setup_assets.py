"""Fetch everything the worker needs that is too large to keep in git.

Models and voices are deliberately not committed, so a fresh clone needs this
once. Everything it fetches is free and local; no accounts, no API keys.

  Piper voices      -> bench/voices/piper/           (~63 MB each)
  Argos packages    -> ~/.local/share/argos-translate (~65-285 MB each)
  Whisper model     -> the Hugging Face cache, on first use
  Sample clips      -> services/local-worker/samples/ (generated, not downloaded)

Idempotent: anything already present is left alone.

    python services/local-worker/setup_assets.py                # French only
    python services/local-worker/setup_assets.py --langs fr,es,hi
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import urllib.request
import wave

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
VOICES = REPO / "bench" / "voices" / "piper"
SAMPLES = HERE / "samples"
PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

# One voice per language; medium is Piper's usual production quality.
PIPER_VOICES = {
    "en": "en_US-lessac-medium",
    "fr": "fr_FR-siwis-medium",
    "es": "es_ES-davefx-medium",
    "hi": "hi_IN-pratham-medium",
    "ar": "ar_JO-kareem-medium",
}

# Sample clips for --selftest, spoken by the local voice for that language.
SAMPLE_TEXT = {
    "fr": {
        "fr_greeting": "Bonjour, je m'appelle Marie. Comment allez-vous aujourd'hui ?",
        "fr_business": "Le client a dit que le déploiement doit être poussé sur AWS d'ici vendredi.",
        "fr_number": "Mon numéro de téléphone est le 0300 1234567.",
    },
    # English clips drive the OUTGOING self-test: what we say, which the far
    # end should hear translated.
    "en": {
        "en_greeting": "Hello, my name is Marie. How are you today?",
        "en_business": "The client said the deployment must be pushed to production by Friday.",
        "en_meeting": "Can we move the meeting to three o'clock tomorrow afternoon?",
    },
}


def fetch_piper(langs: list[str]) -> None:
    VOICES.mkdir(parents=True, exist_ok=True)
    index = None
    for lang in langs:
        key = PIPER_VOICES.get(lang)
        if not key:
            print(f"  {lang}: no Piper voice configured - skipped")
            continue
        if (VOICES / f"{key}.onnx").exists():
            print(f"  {lang}: {key} already present")
            continue
        if index is None:
            print("  fetching the Piper voice index ...")
            index = json.loads(urllib.request.urlopen(PIPER_BASE + "voices.json", timeout=60).read())
        meta = index.get(key)
        if not meta:
            print(f"  {lang}: {key} is not in the Piper index - skipped")
            continue
        for rel in meta["files"]:
            if not (rel.endswith(".onnx") or rel.endswith(".onnx.json")):
                continue
            out = VOICES / pathlib.Path(rel).name
            t0 = time.perf_counter()
            urllib.request.urlretrieve(PIPER_BASE + rel, out)
            print(f"  {lang}: {out.name} {out.stat().st_size / 1e6:.0f} MB "
                  f"in {time.perf_counter() - t0:.0f}s")


def install_argos(langs: list[str]) -> None:
    import argostranslate.package as pkg
    pkg.update_package_index()
    available = {(p.from_code, p.to_code): p for p in pkg.get_available_packages()}
    installed = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}
    wanted = [(a, b) for lang in langs if lang != "en"
              for a, b in (("en", lang), (lang, "en"))]
    for key in wanted:
        if key in installed:
            print(f"  {key[0]}->{key[1]} already installed")
            continue
        p = available.get(key)
        if not p:
            print(f"  {key[0]}->{key[1]} NOT AVAILABLE in the Argos index")
            continue
        t0 = time.perf_counter()
        pkg.install_from_path(p.download())
        print(f"  {key[0]}->{key[1]} installed in {time.perf_counter() - t0:.0f}s")


def make_samples(langs: list[str]) -> None:
    from piper import PiperVoice
    SAMPLES.mkdir(parents=True, exist_ok=True)
    for lang in langs:
        clips = SAMPLE_TEXT.get(lang)
        if not clips:
            continue
        model = VOICES / f"{PIPER_VOICES[lang]}.onnx"
        if not model.exists():
            print(f"  {lang}: voice missing, cannot generate samples")
            continue
        voice = PiperVoice.load(str(model))
        for name, text in clips.items():
            out = SAMPLES / f"{name}.wav"
            if out.exists():
                print(f"  {out.name} already present")
                continue
            with wave.open(str(out), "wb") as w:
                voice.synthesize_wav(text, w)
            with wave.open(str(out), "rb") as w:
                dur = w.getnframes() / w.getframerate()
            print(f"  {out.name} {dur:.1f}s")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="fr",
                    help="comma list; 'en' voices are fetched automatically")
    ap.add_argument("--skip-samples", action="store_true")
    args = ap.parse_args()

    langs = [c.strip() for c in args.langs.split(",") if c.strip()]
    if "en" not in langs:
        langs.append("en")          # English is the pivot and the caption voice

    print("Piper voices")
    fetch_piper(langs)
    print("\nArgos language packages")
    install_argos(langs)
    if not args.skip_samples:
        print("\nSample clips")
        make_samples(langs)
    print("\nDone. Whisper downloads itself on first use.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
