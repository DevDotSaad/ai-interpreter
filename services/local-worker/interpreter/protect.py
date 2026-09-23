"""Keep numbers and names intact across a translation.

Argos corrupts what it does not recognise. Two different failures, two
different fixes, because one mechanism cannot cover both:

  NUMBERS -> repair after translation.
      Overwrite the output's digit spans with the source's, in order. Never
      touches the translation itself, and refuses when the counts disagree
      rather than inventing an alignment. Measured: 5/5 en->ur, 4/5 ur->en,
      where raw managed 2/5 and 0/5 (bench/RESULTS-argos-masking.md).

  NAMES -> mask before translation.
      A dropped name has no position to restore into, so repair cannot help:
      "AWS" came back as "SSSA" in Urdu and as "the nuclear weapons
      department" (دائرة الأسلحة النووية) in Arabic. Replacing the name with a
      marker, translating, and putting it back is the only reliable route -
      where the marker survives, which is checked per language pair.

Markers deliberately contain no digits, so digit repair cannot mistake a marker
for a number.
"""

from __future__ import annotations

import re

# Digits from the scripts we support. The separator class includes the Arabic
# comma U+060C because Argos localises "27,450" to "27،450"; without it the
# span splits and a good number is scored as broken.
DIGITS = r"0-9٠-٩۰-۹"
NUMBER_RE = re.compile(rf"(?:[$£€₹]\s?)?[{DIGITS}]+(?:[.,:/\-،][{DIGITS}]+)*")

# Names that must survive untranslated. Day and month names are deliberately
# absent - rendering "Friday" as "vendredi" or جمعہ is correct.
DEFAULT_GLOSSARY = [
    "React Native", "Google Meet", "Microsoft Teams", "Google Drive",
    "AWS", "Azure", "Zoom", "Teams", "Discord", "Slack", "GitHub", "GitLab",
    "Docker", "Kubernetes", "Python", "JavaScript", "TypeScript", "Figma",
    "Salesforce", "HubSpot", "Stripe", "PayPal", "WhatsApp", "LinkedIn",
]

# Bare acronyms that are probably product or company names. AM/PM and friends
# are excluded: rendering "PM" as پی ایم is correct, and protecting it produced
# a duplicated "5:30 PM پی ایم".
ACRONYM_STOPLIST = {"AM", "PM", "OK", "TV", "US", "UK", "EU", "ID", "IT"}
ACRONYM_RE = re.compile(r"(?<![\w])[A-Z]{2,6}(?![\w])")

# Letter-indexed so the marker itself contains no digits.
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MARKER_RE = re.compile(r"\bQZ([A-Z])\b")


def _marker(i: int) -> str:
    return f"QZ{_ALPHABET[i % len(_ALPHABET)]}"


def find_names(text: str, glossary: list[str] | None = None) -> list[tuple[int, int, str]]:
    """Name spans to protect, left to right, without overlaps."""
    terms = glossary if glossary is not None else DEFAULT_GLOSSARY
    spans: list[tuple[int, int, str]] = []
    for term in sorted(terms, key=len, reverse=True):
        for m in re.finditer(rf"(?<![\w]){re.escape(term)}(?![\w])", text, flags=re.IGNORECASE):
            spans.append((m.start(), m.end(), m.group()))
    for m in ACRONYM_RE.finditer(text):
        if m.group() not in ACRONYM_STOPLIST:
            spans.append((m.start(), m.end(), m.group()))
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    out: list[tuple[int, int, str]] = []
    for s in spans:
        if not out or s[0] >= out[-1][1]:
            out.append(s)
    return out


def mask_names(text: str, glossary: list[str] | None = None) -> tuple[str, list[str]]:
    spans = find_names(text, glossary)
    items, parts, last = [], [], 0
    for start, end, value in spans:
        parts.append(text[last:start])
        parts.append(_marker(len(items)))
        items.append(value)
        last = end
    parts.append(text[last:])
    return "".join(parts), items


def unmask_names(text: str, items: list[str]) -> tuple[str, list[str]]:
    """Restore names. Returns (text, names that did not survive)."""
    lost = []
    for i, value in enumerate(items):
        marker = _marker(i)
        # Models sometimes change the case or glue punctuation on.
        pattern = re.compile(rf"{marker}", re.IGNORECASE)
        if not pattern.search(text):
            lost.append(value)
            continue
        text = pattern.sub(value.replace("\\", r"\\"), text, count=1)
    # Any marker we never planted, or planted twice, is noise - strip it.
    text = MARKER_RE.sub("", text).replace("  ", " ").strip()
    return text, lost


def digit_spans(text: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in NUMBER_RE.finditer(text)]


def repair_digits(source: str, translated: str) -> tuple[str, list[str]]:
    """Overwrite output digit spans with the source's, in order.

    Refuses when the counts differ: a wrong number is worse than a flagged one.
    Note this is intentionally NOT applied when the target language localises
    numbers differently (French "27 450 $", "17h30") - see translate.py.
    """
    src = digit_spans(source)
    out = digit_spans(translated)
    if not src:
        return translated, []
    if len(src) != len(out):
        return translated, [f"numbers not repairable: source has {len(src)} span(s) "
                            f"{[s[2] for s in src]}, output has {len(out)} {[o[2] for o in out]}"]
    parts, last = [], 0
    for (o_start, o_end, _), (_, _, value) in zip(out, src):
        parts.append(translated[last:o_start])
        parts.append(value)
        last = o_end
    parts.append(translated[last:])
    return "".join(parts), []


def repetition_ratio(text: str) -> float:
    """Largest share of the output taken by one repeated token.

    The Argos es->en package degenerates into "mainstremainstre..." for every
    input; healthy output sits at 0.33-0.50, that failure at 1.00.
    """
    toks = re.findall(r"\S+", text.lower())
    if not toks:
        return 0.0
    counts: dict[str, int] = {}
    for t in toks:
        counts[t] = counts.get(t, 0) + 1
    return max(counts.values()) / len(toks)
