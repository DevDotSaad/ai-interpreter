"""Number retention for the shipping languages, through the shipping path.

mt_convo.py measured the raw engines, which is the right way to compare models
but not the right way to decide whether a language is safe to ship: the product
puts name masking, digit repair and the repetition guard around every
translation, and those are what actually protect a price on a call.

So this runs the same 40 call sentences through `interpreter.translate.Translator`
- the real object, with the real protections and the real per-pair engine
routing - and reports how many protected spans survive.

French is the reference. It is the only language that has met the end-to-end bar
in both directions, so a new language retaining at least as much as French is
the comparison that means something.

    python convo_protect_check.py
    python convo_protect_check.py --langs de,pt
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "services" / "local-worker"))

from argos_masked_bench import protected_of, survived      # noqa: E402
from mt_convo import SOURCES                               # noqa: E402

REFERENCE = "fr"
RESULTS = HERE / "results-mt-expansion"


def run(lang: str) -> dict:
    from interpreter.translate import Translator, engine_for

    tr = Translator(allow_review=True)
    kept = lost = 0
    lost_examples = []
    times = []
    warnings = 0

    for s in SOURCES:
        t0 = time.perf_counter()
        out = tr.translate(s, "en", lang)
        times.append((time.perf_counter() - t0) * 1000)
        if out.warnings:
            warnings += 1
        k, l = survived(s, out.text)
        kept += len(k)
        lost += len(l)
        if l:
            lost_examples.append({"src": s, "out": out.text, "lost": l})

    total = kept + lost
    return {
        "pair": f"en->{lang}",
        "engine": engine_for("en", lang),
        "n": len(SOURCES),
        "spans": total,
        "kept": kept,
        "lost": lost,
        "kept_pct": round(100 * kept / total, 1) if total else None,
        "ms_median": round(statistics.median(times)),
        "sentences_with_warnings": warnings,
        "lost_examples": lost_examples[:5],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="fr,de,pt")
    args = ap.parse_args()
    langs = [l.strip() for l in args.langs.split(",") if l.strip()]
    if REFERENCE not in langs:
        langs.insert(0, REFERENCE)

    rows = []
    for lang in langs:
        try:
            rows.append(run(lang))
        except Exception as e:  # noqa: BLE001
            print(f"  en->{lang}  FAILED {type(e).__name__}: {e}")
            rows.append({"pair": f"en->{lang}",
                         "error": f"{type(e).__name__}: {e}"})

    ref = next((r for r in rows if r["pair"] == f"en->{REFERENCE}"), None)
    bar = ref.get("kept_pct") if ref and "error" not in ref else None

    print()
    print(f"{'pair':10}{'engine':9}{'spans kept':>12}{'%':>8}{'ms':>7}"
          f"{'vs fr':>9}")
    for r in rows:
        if "error" in r:
            print(f"{r['pair']:10}  ERROR {r['error'][:50]}")
            continue
        verdict = ""
        if bar is not None and r["pair"] != f"en->{REFERENCE}":
            verdict = "PASS" if r["kept_pct"] >= bar else "BELOW"
        print(f"{r['pair']:10}{r['engine']:9}"
              f"{str(r['kept']) + '/' + str(r['spans']):>12}"
              f"{r['kept_pct']:8.1f}{r['ms_median']:7d}{verdict:>9}")

    RESULTS.mkdir(parents=True, exist_ok=True)
    dest = RESULTS / "convo-protect.json"
    dest.write_text(json.dumps({"reference": REFERENCE, "bar_pct": bar,
                                "rows": rows}, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"\nwrote {dest}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
