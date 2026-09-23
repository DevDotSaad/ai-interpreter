"""Does masking make Argos safe for numbers and names? (PRD §29)

Runs the six golden phrases through Argos three ways - raw, masked, and
digit-repair - in both directions, and checks whether every number, price,
time and product name in the source appears intact in the output.

The check is deliberately strict and literal: for each protected span in the
source, is that exact string present in the translation? Day names are not
checked, because translating "Friday" is correct.

Usage:
    python argos_masked_bench.py
    python argos_masked_bench.py --direction en2ur
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

from masking import find_spans, translate_protected
from providers import argos_translate

HERE = pathlib.Path(__file__).parent

EN_SOURCES = [
    "I am hungry.",
    "My phone number is 0300 1234567.",
    "Are you free tomorrow?",
    "The client said the deployment must be pushed to AWS by Friday.",
    "We will send a revised quotation of $27,450.",
    "Let's schedule the meeting tomorrow at 5:30 PM Pakistan time.",
]


def protected_of(text: str) -> list[str]:
    return [v for _, _, v in find_spans(text)]


def survived(source: str, output: str) -> tuple[list[str], list[str]]:
    """Which protected spans of the source appear verbatim in the output."""
    kept, lost = [], []
    for value in protected_of(source):
        # An Urdu thousands comma is a legitimate localisation of "27,450".
        variants = {value, value.replace(",", "،"), value.replace(",", "")}
        (kept if any(v in output for v in variants) else lost).append(value)
    return kept, lost


def run(direction: str, sources: list[str], src: str, tgt: str) -> dict:
    print("=" * 78)
    print(f"{direction}   ({src} -> {tgt})")
    print("=" * 78)
    rows = []
    for strategy in ("raw", "mask", "repair"):
        kept_n = lost_n = 0
        times, notes = [], []
        print(f"\n--- strategy: {strategy} ---")
        for text in sources:
            r = translate_protected(argos_translate, text, src, tgt, strategy)
            kept, lost = survived(text, r["text"])
            kept_n += len(kept)
            lost_n += len(lost)
            times.append(r["total_s"])
            flag = "OK  " if not lost else "FAIL"
            print(f"[{flag}] {text}")
            print(f"        -> {r['text']}")
            if strategy == "mask" and r["items"]:
                print(f"        sent: {r['sent']}")
            if lost:
                print(f"        !! LOST {lost}")
            for p in r["problems"]:
                print(f"        !! {p}")
                notes.append(p)
        total = kept_n + lost_n
        pct = 100.0 * kept_n / total if total else 100.0
        print(f"\n    protected spans kept: {kept_n}/{total} ({pct:.0f}%)   "
              f"median {statistics.median(times):.2f}s")
        rows.append({"strategy": strategy, "kept": kept_n, "total": total,
                     "pct": pct, "median_s": statistics.median(times),
                     "notes": notes})
    print()
    return {"direction": direction, "rows": rows}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--direction", default="both", choices=("en2ur", "ur2en", "both"))
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    phrases = json.loads((HERE / "phrases_ur_en.json").read_text(encoding="utf-8"))["phrases"]
    ur_sources = [p["urdu"] for p in phrases]

    results = []
    if args.direction in ("en2ur", "both"):
        results.append(run("ENGLISH -> URDU", EN_SOURCES, "en", "ur"))
    if args.direction in ("ur2en", "both"):
        results.append(run("URDU -> ENGLISH", ur_sources, "ur", "en"))

    print("=" * 78)
    print("SUMMARY - protected spans surviving (numbers, money, times, product names)")
    print("=" * 78)
    print(f"  {'direction':<18} {'raw':>12} {'mask':>12} {'repair':>12}")
    for res in results:
        cells = {r["strategy"]: f"{r['kept']}/{r['total']} ({r['pct']:.0f}%)" for r in res["rows"]}
        print(f"  {res['direction']:<18} {cells['raw']:>12} {cells['mask']:>12} {cells['repair']:>12}")

    if args.json_out:
        pathlib.Path(args.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        print(f"\nwrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
