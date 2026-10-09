"""The other half of step 2: call sentences, no references.

mt_bench.py scores quality against FLORES, which is written prose. This file
measures the things that decide whether a translator can carry a *call*, and
which need no reference translation at all:

  - latency per sentence on the register that actually ships - short turns,
    contractions, numbers, times, money, names
  - do the numbers survive        (a price or a time silently changed is worse
                                   than a clumsy sentence)
  - is the script right           (the Hindi failure that is already on record
                                   was a script failure, not a meaning failure)
  - does it degenerate            ("hum hum hum ...", the repetition mode found
                                   on out-of-scope input)

The checks are the ones already in this directory and already validated against
the Urdu and multi-language work: protected spans from argos_masked_bench,
script and repetition from multilang_bench. Engines come from mt_bench, so both
halves of step 2 drive exactly the same models at the same settings.

Usage:
    python mt_convo.py --engine opusmt
    python mt_convo.py --engine argos --langs hi,ur
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import time

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))

from argos_masked_bench import protected_of, survived   # noqa: E402
from mt_bench import ENGINES, LANGS, RESULTS            # noqa: E402
from multilang_bench import repetition, script_ok       # noqa: E402

# which script each target language should come out in
WANT_SCRIPT = {
    "fr": "latn", "es": "latn", "de": "latn", "pt": "latn",
    "ar": "arab", "ur": "arab",
    "hi": "deva",
    "zh": None,      # Han, which the latn/deva/arab test does not cover
}

# 40 sentences of call register: short turns, contractions, numbers, times,
# money, product and person names, and the half-sentences people actually say.
SOURCES = [
    "Hi, can you hear me okay?",
    "Sorry, you cut out for a second - could you say that again?",
    "Let's start with the budget and come back to timing.",
    "We're looking at 27,450 dollars for the first phase.",
    "Can we push the call to 3.30 on Thursday?",
    "I'll send the contract over this afternoon.",
    "That's not quite what I meant.",
    "So just to confirm, you need 500 units by the 14th?",
    "The invoice is dated March 2nd and it's still unpaid.",
    "Who's going to own this on your side?",
    "Honestly, that timeline worries me.",
    "We can do 15 percent off if you sign before the end of the quarter.",
    "Let me check with my colleague and get back to you.",
    "Is Sarah joining us today?",
    "The shipment left Rotterdam on Monday.",
    "It should arrive within 7 to 10 working days.",
    "No, the other way round - we pay on delivery.",
    "Could you repeat the account number, please?",
    "It's 4, 8, 2, 1, double 7.",
    "I'm afraid that's outside what we agreed.",
    "What happens if we miss the deadline?",
    "There's a 2 percent late fee after 30 days.",
    "Perfect, that works for us.",
    "Can you share your screen?",
    "I can't see anything yet.",
    "Let's take that offline and move on.",
    "The engineering team needs two more weeks.",
    "We've had the same problem with the Berlin office.",
    "My flight lands at 6.45 in the morning.",
    "Do you want me to bring the printed copies?",
    "I'd rather we decided that together.",
    "Roughly speaking, about a third of the orders.",
    "That's a hard no from legal, unfortunately.",
    "Give me one second, someone's at the door.",
    "Right, where were we?",
    "I think we're agreed on everything except the price.",
    "Send it to ahmed at northfield dot com.",
    "Thanks for being patient with the delay.",
    "Let's wrap up - I have another call at 11.",
    "Good talking to you, speak next week.",
]


def run_lang(eng, tgt: str) -> dict:
    eng.load("en", tgt)
    eng.translate(SOURCES[0], "en", tgt)   # warm, discarded

    times, outs = [], []
    kept_n = lost_n = 0
    lost_examples = []
    script_fails = []
    worst_rep = 0.0

    for s in SOURCES:
        t0 = time.perf_counter()
        out = eng.translate(s, "en", tgt)
        times.append((time.perf_counter() - t0) * 1000)
        outs.append(out)

        kept, lost = survived(s, out)
        kept_n += len(kept)
        lost_n += len(lost)
        if lost:
            lost_examples.append({"src": s, "out": out, "lost": lost})

        want = WANT_SCRIPT.get(tgt)
        if want:
            why = script_ok(out, want)
            if why:
                script_fails.append({"src": s, "out": out, "why": why})

        worst_rep = max(worst_rep, repetition(out))

    total_spans = kept_n + lost_n
    return {
        "pair": f"en->{tgt}",
        "n": len(SOURCES),
        "ms_median": round(statistics.median(times)),
        "ms_p95": round(sorted(times)[max(0, int(len(times) * 0.95) - 1)]),
        "ms_max": round(max(times)),
        "protected_spans": total_spans,
        "spans_kept": kept_n,
        "spans_lost": lost_n,
        "spans_kept_pct": round(100 * kept_n / total_spans, 1) if total_spans else None,
        "script_failures": len(script_fails),
        "worst_repetition": round(worst_rep, 3),
        "lost_examples": lost_examples[:4],
        "script_examples": script_fails[:4],
        "samples": [
            {"src": SOURCES[i], "out": outs[i]} for i in (0, 3, 8, 18, 36)
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, choices=sorted(ENGINES))
    ap.add_argument("--langs", default=",".join(LANGS))
    args = ap.parse_args()

    eng = ENGINES[args.engine]()
    out = {
        "engine": eng.name,
        "licence": eng.licence,
        "beam_size": getattr(eng, "beam_size", "library default"),
        "set": "40 call-register English sentences, en->xx, no references",
        "rows": [],
        "skipped": [],
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    dest = RESULTS / f"{eng.name}-convo.json"

    for tgt in [l.strip() for l in args.langs.split(",") if l.strip()]:
        if not eng.covers("en", tgt):
            out["skipped"].append({"pair": f"en->{tgt}", "why": "no model"})
            print(f"  en->{tgt:3} SKIPPED")
            continue
        try:
            row = run_lang(eng, tgt)
        except Exception as e:  # noqa: BLE001
            print(f"  en->{tgt:3} FAILED {type(e).__name__}: {e}")
            out["skipped"].append({"pair": f"en->{tgt}", "why": f"{type(e).__name__}: {e}"})
            continue
        pct = row["spans_kept_pct"]
        print(
            f"  en->{tgt:3} {row['ms_median']:5d} ms median  "
            f"numbers kept {row['spans_kept']}/{row['protected_spans']}"
            f"{'' if pct is None else f' ({pct}%)'}  "
            f"script fails {row['script_failures']}  "
            f"worst repetition {row['worst_repetition']}",
            flush=True,
        )
        out["rows"].append(row)
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")

    eng.unload()
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nwrote {dest}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
