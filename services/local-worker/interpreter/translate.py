"""Local translation via Argos, with the protections the benchmarks required.

Every language pair carries a measured status. Pairs that are known broken are
refused with a reason rather than silently producing garbage - the Spanish
es->en package returns "mainstremainstre..." for every input, including "Hola.",
and there is no other version in the Argos index.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import protect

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
    ("en", "es"): ("review",
                   "Spanish outgoing reached 18 and 15 of 20 sentences on the cable "
                   "across two runs; the second is below the bar."),
    ("es", "en"): ("broken",
                   "The Spanish->English model is defective: it returns a repeating "
                   "loop for every input. Spanish is supported outgoing only."),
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
                  "hi": "Hindi", "ar": "Arabic", "ur": "Urdu"}

# Output whose most repeated token exceeds this share is degenerate, not a
# translation. Healthy output measured 0.33-0.50; the broken pair hits 1.00.
REPETITION_LIMIT = 0.45


class UnsupportedPair(RuntimeError):
    pass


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
        if state == "broken":
            raise UnsupportedPair(reason)
        if state == "unknown" and not self.allow_review:
            raise UnsupportedPair(reason)
        if (src, tgt) in self._checked:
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
        import argostranslate.translate as at

        t0 = time.perf_counter()
        warnings: list[str] = []

        masked, names = protect.mask_names(text, self.glossary)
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
