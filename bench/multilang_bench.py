"""Argos translation quality per language, both directions (PRD §29).

Same six golden phrases as the Urdu work, in each launch language. For every
language and direction it measures:

  - protected spans surviving  (numbers, prices, times, product names), raw and
    after digit repair - the fix that made Urdu numbers safe
  - script correctness         (Devanagari / Arabic / Latin as appropriate)
  - repetition ratio           (the degeneration mode found with out-of-scope
                                input: "hum hum hum ...")
  - latency                    per sentence, model resident

Meaning is not machine-checkable: every output is printed so a speaker of the
language can judge, which PRD §29 makes the primary gate.

Usage:
    python multilang_bench.py
    python multilang_bench.py --langs hi,es
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys

from argos_masked_bench import protected_of, survived
from masking import translate_protected
from providers import argos_translate

HERE = pathlib.Path(__file__).parent

SCRIPT_RANGES = {
    "deva": ("ऀ", "ॿ"),
    "arab": ("؀", "ۿ"),
}


def script_counts(text: str) -> dict:
    out = {name: sum(1 for c in text if lo <= c <= hi) for name, (lo, hi) in SCRIPT_RANGES.items()}
    out["latn"] = sum(1 for c in text if c.isascii() and c.isalpha())
    return out


def script_ok(text: str, want: str) -> str:
    c = script_counts(text)
    if want == "latn":
        if c["deva"] or c["arab"]:
            return "non-Latin script in a Latin language"
        return "" if c["latn"] else "no letters"
    if not c[want]:
        return f"no {want} script"
    other = [k for k in SCRIPT_RANGES if k != want and c[k]]
    return f"mixed with {other[0]}" if other else ""


def repetition(text: str) -> float:
    toks = re.findall(r"\S+", text.lower())
    if not toks:
        return 0.0
    counts: dict[str, int] = {}
    for t in toks:
        counts[t] = counts.get(t, 0) + 1
    return max(counts.values()) / len(toks)


def run_direction(title, sources, src, tgt, want_script, expects=None) -> dict:
    print("=" * 78)
    print(title)
    print("=" * 78)
    summary = {}
    for strategy in ("raw", "repair"):
        kept = lost = 0
        times, reps, bad_scripts, rows = [], [], 0, []
        for i, text in enumerate(sources):
            r = translate_protected(argos_translate, text, src, tgt, strategy)
            out = r["text"]
            k, l = survived(text, out)
            kept += len(k)
            lost += len(l)
            times.append(r["total_s"])
            reps.append(repetition(out))
            bad = script_ok(out, want_script)
            bad_scripts += bool(bad)
            rows.append((text, out, l, bad, r["problems"]))
            if strategy == "repair":
                flag = "OK  " if not (l or bad) else "FAIL"
                print(f"[{flag}] {text}")
                print(f"        -> {out}")
                if l:
                    print(f"        !! LOST {l}")
                if bad:
                    print(f"        !! SCRIPT: {bad}")
                for p in r["problems"]:
                    print(f"        !! {p}")
        total = kept + lost
        summary[strategy] = {
            "kept": kept, "total": total,
            "pct": 100.0 * kept / total if total else 100.0,
            "median_s": statistics.median(times), "max_rep": max(reps),
            "bad_scripts": bad_scripts, "n": len(sources),
        }
    s = summary["repair"]
    print(f"\n  spans kept: raw {summary['raw']['kept']}/{summary['raw']['total']} -> "
          f"repair {s['kept']}/{s['total']}   script issues {s['bad_scripts']}/{s['n']}   "
          f"max repetition {s['max_rep']:.2f}   median {s['median_s']:.2f}s\n")
    return summary


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="hi,ar,es,fr")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    data = json.loads((HERE / "phrases_multi.json").read_text(encoding="utf-8"))
    english = data["english"]
    results = {}

    for code in [c.strip() for c in args.langs.split(",")]:
        lang = data["languages"][code]
        name, want = lang["name"], lang["script"]
        results[code] = {
            "name": name,
            f"en2{code}": run_direction(f"ENGLISH -> {name.upper()}  (en -> {code})",
                                        english, "en", code, want),
            f"{code}2en": run_direction(f"{name.upper()} -> ENGLISH  ({code} -> en)",
                                        lang["phrases"], code, "en", "latn"),
        }

    print("=" * 78)
    print("SUMMARY   (spans = numbers/prices/times/product names surviving, after repair)")
    print("=" * 78)
    print(f"  {'language':<12} {'direction':<12} {'spans raw':>10} {'spans repaired':>15} "
          f"{'script':>8} {'max rep':>8} {'median':>8}")
    for code, res in results.items():
        for key in (f"en2{code}", f"{code}2en"):
            raw, rep = res[key]["raw"], res[key]["repair"]
            print(f"  {res['name']:<12} {key:<12} "
                  f"{raw['kept']}/{raw['total']:<8} {rep['kept']}/{rep['total']:<13} "
                  f"{rep['n'] - rep['bad_scripts']}/{rep['n']:>6} {rep['max_rep']:>8.2f} "
                  f"{rep['median_s']:>7.2f}s")
    print("\n  Meaning and fluency need a speaker of each language - see the outputs above.")

    if args.json_out:
        pathlib.Path(args.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        print(f"\nwrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
