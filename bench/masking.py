"""Protect numbers and product names across an NMT translation.

Argos corrupts tokens it does not know: "0300 1234567" came back as
"078 ... 12366", and "$27,450" as "27-050 mm". PRD §29 makes phone numbers,
prices, dates and names a benchmark requirement, so they have to survive.

Two strategies, because one does not work in both directions:

  MASK    Replace each protected span with a marker, translate, put the
          originals back. Correct by construction - if the markers survive.
          Measured: markers survive en->ur, and do NOT survive ur->en (every
          shape tried came back mangled: X0/X1 collapsed to "X1 and X1",
          ZQX0 -> "ZXXX", (1) -> "1", ZED -> "L.B.").

  REPAIR  Translate untouched, then overwrite the digit spans in the output
          with the source's digit spans, in order. Needed where markers do not
          survive. Only valid when the counts match - otherwise we would be
          inventing an alignment, so it reports failure instead.

Neither strategy can fix a mistranslated *sentence*; they only protect the
literal spans inside it.
"""

from __future__ import annotations

import re

# Numbers, phone numbers, money, times, dates, optionally with a currency
# symbol in front. Two details learned from measurement:
#   - the separator class includes the Arabic comma U+060C, because Argos
#     localises "27,450" to "27،450"; without it the span splits in two and a
#     repair is refused for no good reason.
#   - AM/PM is deliberately NOT part of the span. Including it produced
#     "5:30 PM پی ایم" - the model correctly translates "PM", and reinserting
#     the source span then duplicates it.
DIGITS = r"0-9٠-٩۰-۹"          # ASCII + Arabic-Indic + Urdu digits
NUMBER_RE = re.compile(
    rf"(?:[$£€₹]\s?)?[{DIGITS}]+(?:[.,:/\-،][{DIGITS}]+)*",
)

# Names that must never be translated or transliterated. Day and month names
# are deliberately absent: turning "Friday" into جمعہ is correct.
GLOSSARY = [
    "React Native", "Google Meet", "Microsoft Teams", "LibreTranslate",
    "AWS", "Zoom", "Teams", "Discord", "GitHub", "API", "SDK", "URL", "PDF",
]

# Bare acronyms (AWS, SDK) that are not in the glossary yet. AM/PM and similar
# are excluded: rendering "PM" as پی ایم is correct localisation, and
# protecting it produced a duplicated "5:30 PM پی ایم".
ACRONYM_STOPLIST = {"AM", "PM", "A", "I", "OK", "TV", "US", "UK"}
ACRONYM_RE = re.compile(r"(?<![\w])[A-Z]{2,6}(?![\w])")

MARKER = "X{}"          # survives en->ur; see module docstring
MARKER_RE = re.compile(r"X(\d+)")


def find_spans(text: str) -> list[tuple[int, int, str]]:
    """Spans to protect, left to right, without overlaps."""
    spans: list[tuple[int, int, str]] = []
    for term in sorted(GLOSSARY, key=len, reverse=True):
        for m in re.finditer(rf"(?<![\w]){re.escape(term)}(?![\w])", text):
            spans.append((m.start(), m.end(), m.group()))
    for m in NUMBER_RE.finditer(text):
        spans.append((m.start(), m.end(), m.group()))
    for m in ACRONYM_RE.finditer(text):
        if m.group() not in ACRONYM_STOPLIST:
            spans.append((m.start(), m.end(), m.group()))

    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    out: list[tuple[int, int, str]] = []
    for s in spans:
        if not out or s[0] >= out[-1][1]:       # drop overlaps, keep the longest
            out.append(s)
    return out


def mask(text: str) -> tuple[str, list[str]]:
    """Return (masked text, originals in order)."""
    spans = find_spans(text)
    items, parts, last = [], [], 0
    for start, end, value in spans:
        parts.append(text[last:start])
        parts.append(MARKER.format(len(items)))
        items.append(value)
        last = end
    parts.append(text[last:])
    return "".join(parts), items


def unmask(text: str, items: list[str]) -> tuple[str, list[str]]:
    """Put originals back. Returns (text, problems)."""
    problems = []
    seen = {int(m.group(1)) for m in MARKER_RE.finditer(text)}
    for i in range(len(items)):
        if i not in seen:
            problems.append(f"marker {i} ({items[i]!r}) lost in translation")
    for i, value in enumerate(items):
        text = re.sub(rf"X{i}(?!\d)", value.replace("\\", r"\\"), text)
    return text, problems


def digit_spans(text: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in NUMBER_RE.finditer(text)]


def repair_digits(source: str, translated: str) -> tuple[str, list[str]]:
    """Overwrite the output's digit spans with the source's, in order.

    Used where markers do not survive. Refuses when the counts differ rather
    than guessing an alignment - a wrong number is worse than a flagged one.
    """
    src = digit_spans(source)
    out = digit_spans(translated)
    if not src:
        return translated, []
    if len(src) != len(out):
        return translated, [
            f"cannot repair: source has {len(src)} number span(s) "
            f"{[s[2] for s in src]}, output has {len(out)} {[o[2] for o in out]}"]
    parts, last = [], 0
    for (o_start, o_end, _), (_, _, value) in zip(out, src):
        parts.append(translated[last:o_start])
        parts.append(value)
        last = o_end
    parts.append(translated[last:])
    return "".join(parts), []


def translate_protected(translate_fn, text: str, src: str, tgt: str,
                        strategy: str) -> dict:
    """strategy: 'raw' | 'mask' | 'repair'."""
    if strategy == "mask":
        masked, items = mask(text)
        r = translate_fn(masked, src, tgt)
        restored, problems = unmask(r["text"], items)
        return {**r, "text": restored, "problems": problems,
                "sent": masked, "items": items}
    if strategy == "repair":
        r = translate_fn(text, src, tgt)
        fixed, problems = repair_digits(text, r["text"])
        return {**r, "text": fixed, "problems": problems, "sent": text, "items": []}
    r = translate_fn(text, src, tgt)
    return {**r, "problems": [], "sent": text, "items": []}
