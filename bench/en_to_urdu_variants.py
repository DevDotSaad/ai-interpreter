"""English -> Urdu in two output formats: Urdu script vs Roman Urdu.

Phase 1 shows Urdu captions of English speech, so this is Phase 1's direction.
gemma2:2b scored 0/6 producing Urdu script, including one reply that came back
in Hindi/Devanagari. This asks whether Roman Urdu ("yeh theek hai") avoids the
script failures - and separates that question from vocabulary/content errors,
which a change of script cannot fix.

Script detection is automatic (Urdu / Devanagari / Latin), so "answered in the
wrong script" is caught rather than eyeballed. Meaning still needs human review.

Usage:
    python en_to_urdu_variants.py
    python en_to_urdu_variants.py --model gemma2:2b --target roman
"""

from __future__ import annotations

import argparse
import sys

from translate_bench import SHORT_PROMPT, clean, ollama_chat

# English sources = the reference translations of the golden phrases, so this
# exercises the same content as phrases_ur_en.json in the opposite direction.
CASES = [
    ("I am hungry.", []),
    ("My phone number is 0300 1234567.", ["0300", "1234567"]),
    ("Are you free tomorrow?", []),
    ("The client said the deployment must be pushed to AWS by Friday.", ["AWS", "Friday"]),
    ("We will send a revised quotation of $27,450.", ["27,450"]),
    ("Let's schedule the meeting tomorrow at 5:30 PM Pakistan time.", ["5:30"]),
]

TARGETS = {
    "urdu": "Urdu",
    # Deliberately contains no Urdu characters at all. An earlier version showed
    # an Urdu-script counter-example inside the instruction, which risked
    # priming the model to answer in that script - the exact failure being
    # measured. Examples here are Roman only.
    "roman": ("Roman Urdu: Urdu written using only English letters, like "
              "\"yeh theek hai\", \"mujhe bhookh lagi hai\", \"kya aap kal free hain\". "
              "Use only English letters and digits"),
}


def scripts_in(text: str) -> dict:
    urdu = sum(1 for c in text if "؀" <= c <= "ۿ")
    deva = sum(1 for c in text if "ऀ" <= c <= "ॿ")
    latin = sum(1 for c in text if c.isascii() and c.isalpha())
    return {"urdu": urdu, "devanagari": deva, "latin": latin}


def wrong_script(counts: dict, target: str) -> str:
    """Empty string = the output is in the script we asked for."""
    if counts["devanagari"]:
        return "contains Hindi/Devanagari"
    if target == "urdu":
        return "" if counts["urdu"] else "no Urdu script"
    return "contains Urdu script" if counts["urdu"] else ("" if counts["latin"] else "no Latin letters")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma2:2b")
    ap.add_argument("--target", default="both", choices=("urdu", "roman", "both"))
    args = ap.parse_args()

    targets = ["urdu", "roman"] if args.target == "both" else [args.target]
    for target in targets:
        print("=" * 78)
        print(f"ENGLISH -> {'URDU SCRIPT' if target == 'urdu' else 'ROMAN URDU'}   ({args.model})")
        print("=" * 78)
        clean_script = 0
        times = []
        for i, (src, expect) in enumerate(CASES, 1):
            r = ollama_chat(args.model, "", SHORT_PROMPT.format(
                src="English", tgt=TARGETS[target], text=src))
            out = clean(r["raw"])
            counts = scripts_in(out)
            bad = wrong_script(counts, target)
            missing = [e for e in expect if e.lower() not in out.lower()]
            times.append(r["total_s"])
            if not bad:
                clean_script += 1
            flag = "OK  " if (not bad and not missing) else "FAIL"
            print(f"[{flag}] {i}. {src}")
            print(f"         -> {out}")
            if bad:
                print(f"         !! WRONG SCRIPT: {bad}  {counts}")
            if missing:
                print(f"         !! MISSING {missing}")
            print(f"         {r['ttft_s']:.2f}s to first word, {r['total_s']:.2f}s total")
        print(f"\n  script correct in {clean_script}/{len(CASES)}   "
              f"latency min {min(times):.2f}s / median {sorted(times)[len(times) // 2]:.2f}s "
              f"/ max {max(times):.2f}s")
        print("  (meaning and vocabulary still need human review - script checks cannot see those)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
