"""Local translation via Argos, with the protections the benchmarks required.

Every language pair carries a measured status. Pairs that are known broken are
refused with a reason rather than silently producing garbage - the Spanish
es->en package returns "mainstremainstre..." for every input, including "Hola.",
and there is no other version in the Argos index.
"""

from __future__ import annotations

import os
import pathlib
import time
from dataclasses import dataclass, field

from . import protect

# ---------------------------------------------------------------------------
# WHICH ENGINE DOES THE RAW TRANSLATION
#
# Argos is the default and stays the default. The flag exists so the language
# expansion benchmark can run the full rig - speech in, cable recording out -
# against a different translator without a fork, because a translator can only
# be judged on quality in text and then has to be judged again inside the
# pipeline, where masking, digit repair and the repetition guard all still
# apply. Everything around the engine is deliberately unchanged: the only thing
# a flag replaces is the one call that turns a masked source string into a
# masked target string.
#
# WHICH ENGINE TRANSLATES WHICH PAIR. Argos is the default for everything except
# the pairs listed below, and the list is short on purpose: Opus-MT was better
# than Argos on only a few directions and clearly worse on others
# (bench/RESULTS-mt-expansion.md).
#
# Spanish is the case that justifies a second engine at all. The Argos es->en
# model is defective - it returns a repeating loop for every input, measured at
# 2.1 chrF and 4824 ms a sentence - so Spanish shipped outgoing-only. Opus-MT
# translates the same 40 sentences at 57.9 chrF in 307 ms, which is what makes
# Spanish a two-way language.
#
# en->es also routes to Opus-MT (56.2 against Argos 53.5) so that both halves of
# a Spanish call come from one model rather than two with different habits.
PAIR_ENGINE: dict[tuple[str, str], str] = {
    ("en", "es"): "opusmt",
    ("es", "en"): "opusmt",
}
DEFAULT_ENGINE = "argos"

# Force one engine for every pair, ignoring the map above. Benchmark use only -
# this is how the two arms of the end-to-end comparison were run. Unset in
# production, where routing comes from PAIR_ENGINE.
#
#   INTERPRETER_MT_ENGINE=argos    force Argos everywhere
#   INTERPRETER_MT_ENGINE=opusmt   force Opus-MT everywhere
#   INTERPRETER_MT_DIR=...         where the Opus-MT models live
#                                  (default: <repo>/.mtcache/opusmt)
MT_ENGINE_OVERRIDE = os.environ.get("INTERPRETER_MT_ENGINE", "").strip().lower()


def engine_for(src: str, tgt: str) -> str:
    """The engine name that will translate this direction."""
    if MT_ENGINE_OVERRIDE:
        return MT_ENGINE_OVERRIDE
    return PAIR_ENGINE.get((src, tgt), DEFAULT_ENGINE)

# Benchmark-only escape hatch. PAIR_STATUS refuses pairs that were measured
# broken, which is correct for the product and wrong for an experiment whose
# whole question is whether a different engine fixes them. Set this only from a
# bench harness.
MT_IGNORE_STATUS = os.environ.get("INTERPRETER_MT_IGNORE_STATUS", "") == "1"

# Measured end to end in bench/RESULTS-multilang-pipeline.md: every pair below
# was run twice through the full rig - speech in, cable recording out - not
# judged on translated strings alone.
#
#   "ok"      every direction met the bar: >=18 of 20 sentences recoverable from
#             the cable recording, and a voice exists to speak them
#   "review"  it runs and produces audio, but it did not meet the bar, or no
#             native speaker has checked it. Usable, not certified.
#   "broken"  refuse. Either the model returns nonsense or there is no voice,
#             and pretending otherwise would put garbage on a real call.
PAIR_STATUS: dict[tuple[str, str], tuple[str, str]] = {
    ("fr", "en"): ("ok", ""),
    ("en", "fr"): ("ok", ""),
    # Spanish runs on Opus-MT, not Argos - see PAIR_ENGINE above. The Argos
    # es->en model is still defective; it is simply no longer in the path.
    # Measured on the shipping configuration, 2026-10-14: 20 and 20 of 20
    # sentences recoverable from the cable recording, echo 0 on both runs. That
    # is the best score any language has recorded here, French included.
    ("en", "es"): ("ok", ""),
    ("es", "en"): ("ok", ""),
    # German, measured on the shipping configuration 2026-10-14: 18 and 18 of
    # 20 on the cable, echo 0. It meets the bar, but it is the slowest pair that
    # does - 7.0 and 8.5 s against French's 5.3 - so it is worth watching rather
    # than assuming it behaves like French.
    ("en", "de"): ("ok", ""),
    ("de", "en"): ("ok", ""),
    # Portuguese did NOT meet the bar and is therefore not a shipping language:
    # 18 and 17 of 20 across two runs on 2026-10-14, and the bar is >=18 on
    # both. Everything else about it is clean - 71.4/71.5 chrF in text, a CC0
    # voice at RTF 0.16, 88% number retention - so this is one sentence short,
    # not a broken language. It stays refused until another pair of runs clears
    # the bar, and it is deliberately not promoted on the strength of being
    # close.
    ("en", "pt"): ("review",
                   "Portuguese outgoing reached 18 and 17 of 20 sentences on the "
                   "cable across two runs; the second is below the bar."),
    ("pt", "en"): ("review",
                   "Portuguese incoming has run end to end but the pair has not "
                   "cleared the bar in both runs; see en->pt."),
    ("hi", "en"): ("broken",
                   "Hindi incoming does not work on this stack. Whisper returns Hindi "
                   "in Perso-Arabic script, which the Devanagari-trained hi->en model "
                   "cannot read, so the English comes out as nonsense. Measured: 5 of "
                   "20 sentences captioned, and those unusable. Forcing language='hi' "
                   "was already in place; seeding a Devanagari initial_prompt was "
                   "tried on 2026-10-03 and left the output mixed between the two "
                   "scripts (162 Devanagari characters against 368 Perso-Arabic) "
                   "without making the English usable."),
    ("en", "hi"): ("review",
                   "Hindi outgoing puts recognisable Hindi on the cable, but it could "
                   "not be scored reliably: the same measurement gave 11 of 21 and "
                   "0 of 20 on two identical runs."),
    ("ar", "en"): ("review",
                   "Arabic reached 13 of 20 sentences on the cable in both runs, below "
                   "the bar, and numbers in particular came back wrong."),
    ("en", "ar"): ("review",
                   "English->Arabic needs the glossary; product names were mistranslated "
                   "without it. Measured at 13 of 20 on the cable."),
    ("ur", "en"): ("broken",
                   "The Urdu->English model returns nonsense: a test sentence came back "
                   "as \"The Creek said the Club would have to be constitucted\"."),
    ("en", "ur"): ("broken",
                   "There is no Urdu voice, so nothing can be spoken to the far end, and "
                   "the translation is wrong as well - \"pushed to AWS\" came back as "
                   "\"pushed into a clay pot\"."),
}

LANGUAGE_NAMES = {"en": "English", "fr": "French", "es": "Spanish",
                  "de": "German", "pt": "Portuguese",
                  "hi": "Hindi", "ar": "Arabic", "ur": "Urdu"}

# Output whose most repeated token exceeds this share is degenerate, not a
# translation. Healthy output measured 0.33-0.50; the broken pair hits 1.00.
REPETITION_LIMIT = 0.45


class UnsupportedPair(RuntimeError):
    pass


class _OpusMT:
    """Opus-MT through CTranslate2 int8, one small model per direction.

    beam_size=1, matching what a real-time caller can afford and what the text
    benchmark in bench/mt_bench.py timed, so the two sets of numbers describe
    the same configuration.
    """

    def __init__(self, root: pathlib.Path):
        self.root = root
        self._loaded: dict[tuple[str, str], tuple] = {}

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        return self.root / f"{src}-{tgt}"

    def available(self, src: str, tgt: str) -> bool:
        return (self.model_dir(src, tgt) / "model.bin").exists()

    def _load(self, src: str, tgt: str):
        key = (src, tgt)
        if key in self._loaded:
            return self._loaded[key]
        import ctranslate2
        from transformers import AutoTokenizer

        d = self.model_dir(src, tgt)
        tok = AutoTokenizer.from_pretrained(str(d / "tok"))
        tr = ctranslate2.Translator(
            str(d), device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=max(1, (os.cpu_count() or 2) - 1),
        )
        self._loaded[key] = (tr, tok)
        return self._loaded[key]

    def translate(self, text: str, src: str, tgt: str) -> str:
        tr, tok = self._load(src, tgt)
        toks = tok.convert_ids_to_tokens(tok.encode(text))
        res = tr.translate_batch([toks], beam_size=1, max_decoding_length=256)
        return tok.decode(
            tok.convert_tokens_to_ids(res[0].hypotheses[0]), skip_special_tokens=True
        )


def _mt_root() -> pathlib.Path:
    env = os.environ.get("INTERPRETER_MT_DIR")
    if env:
        return pathlib.Path(env)
    # services/local-worker/interpreter/translate.py -> repo root
    return pathlib.Path(__file__).resolve().parents[3] / ".mtcache" / "opusmt"


_OPUSMT: _OpusMT | None = None


def _engine(src: str, tgt: str) -> _OpusMT | None:
    """The engine object for this direction, or None when Argos is in charge."""
    global _OPUSMT
    name = engine_for(src, tgt)
    if name == "argos":
        return None
    if name != "opusmt":
        raise UnsupportedPair(f"unknown translation engine: {name!r}")
    if _OPUSMT is None:
        _OPUSMT = _OpusMT(_mt_root())
    return _OPUSMT


@dataclass
class Translation:
    text: str
    source_text: str
    src: str
    tgt: str
    warnings: list[str] = field(default_factory=list)
    repetition: float = 0.0
    ms: float = 0.0


class Translator:
    """Argos with name masking and digit repair applied around it."""

    def __init__(self, glossary: list[str] | None = None, allow_review: bool = True):
        self.glossary = glossary
        self.allow_review = allow_review
        self._checked: set[tuple[str, str]] = set()

    @staticmethod
    def status(src: str, tgt: str) -> tuple[str, str]:
        return PAIR_STATUS.get((src, tgt), ("unknown",
                                            "This language pair has not been benchmarked."))

    def ensure_available(self, src: str, tgt: str) -> None:
        state, reason = self.status(src, tgt)
        if not MT_IGNORE_STATUS:
            if state == "broken":
                raise UnsupportedPair(reason)
            if state == "unknown" and not self.allow_review:
                raise UnsupportedPair(reason)
        if (src, tgt) in self._checked:
            return
        engine = _engine(src, tgt)
        if engine is not None:
            if not engine.available(src, tgt):
                raise UnsupportedPair(
                    f"{engine_for(src, tgt)}: no model at "
                    f"{engine.model_dir(src, tgt)}")
            self._checked.add((src, tgt))
            return
        import argostranslate.package as pkg
        installed = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}
        if (src, tgt) not in installed:
            raise UnsupportedPair(
                f"No local model installed for {LANGUAGE_NAMES.get(src, src)} -> "
                f"{LANGUAGE_NAMES.get(tgt, tgt)}. Install it with argostranslate.")
        self._checked.add((src, tgt))

    def translate(self, text: str, src: str, tgt: str) -> Translation:
        self.ensure_available(src, tgt)

        t0 = time.perf_counter()
        warnings: list[str] = []

        masked, names = protect.mask_names(text, self.glossary)
        engine = _engine(src, tgt)
        if engine is not None:
            raw = engine.translate(masked, src, tgt)
        else:
            import argostranslate.translate as at

            raw = at.translate(masked, src, tgt)
        restored, lost = protect.unmask_names(raw, names)
        if lost:
            warnings.append(f"names lost in translation: {lost}")

        # Digit repair is conservative by design: when the counts disagree it
        # does nothing, which is what keeps legitimate localisation intact
        # (French "27 450 $" for "$27,450", "17h30" for "5:30 PM").
        final, problems = protect.repair_digits(text, restored)
        warnings.extend(problems)

        rep = protect.repetition_ratio(final)
        if rep >= REPETITION_LIMIT:
            warnings.append(f"output looks degenerate (repetition {rep:.2f}); discarding")
            final = ""

        state, reason = self.status(src, tgt)
        if state == "review" and reason:
            warnings.append(reason)

        return Translation(text=final, source_text=text, src=src, tgt=tgt,
                           warnings=warnings, repetition=rep,
                           ms=(time.perf_counter() - t0) * 1000)


def available_pairs() -> list[dict]:
    """What this installation can actually do, with its measured status."""
    import argostranslate.package as pkg
    out = []
    for p in pkg.get_installed_packages():
        state, reason = Translator.status(p.from_code, p.to_code)
        out.append({
            "from": p.from_code, "to": p.to_code,
            "from_name": LANGUAGE_NAMES.get(p.from_code, p.from_code),
            "to_name": LANGUAGE_NAMES.get(p.to_code, p.to_code),
            "status": state, "note": reason,
        })
    return out
