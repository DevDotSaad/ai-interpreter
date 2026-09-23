"""Checks for the number and name protection, runnable without any model.

    python services/local-worker/tests/test_protect.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from interpreter import protect  # noqa: E402

FAILURES: list[str] = []


def check(name: str, got, want) -> None:
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        print(f"           got  {got!r}")
        print(f"           want {want!r}")
        FAILURES.append(name)


print("names are masked and restored")
masked, items = protect.mask_names("Push it to AWS and tell the Zoom client.")
check("AWS and Zoom are replaced by markers", masked, "Push it to QZA and tell the QZB client.")
check("originals are remembered", items, ["AWS", "Zoom"])
restored, lost = protect.unmask_names("Poussez-le vers QZA et dites au client QZB.", items)
check("names come back", restored, "Poussez-le vers AWS et dites au client Zoom.")
check("nothing reported lost", lost, [])

print("\na name the model drops is reported, not silently missing")
_, lost = protect.unmask_names("Poussez-le vers le service.", ["AWS"])
check("loss is surfaced", lost, ["AWS"])

print("\nmarkers carry no digits, so digit repair cannot confuse them")
check("marker has no digit", any(c.isdigit() for c in masked), False)

print("\nday names are NOT protected - translating Friday is correct")
masked_day, items_day = protect.mask_names("Ship it by Friday.")
check("Friday untouched", masked_day, "Ship it by Friday.")
check("no items", items_day, [])

print("\nAM/PM is not treated as a product name")
masked_pm, items_pm = protect.mask_names("Meet at 5:30 PM.")
check("PM untouched", masked_pm, "Meet at 5:30 PM.")

print("\ndigits are repaired positionally")
fixed, problems = protect.repair_digits("My number is 0300 1234567.",
                                        "Mi número es 078 12366.")
check("digits restored in order", fixed, "Mi número es 0300 1234567.")
check("no problems", problems, [])

print("\nrepair refuses rather than guessing when the counts differ")
fixed2, problems2 = protect.repair_digits("We will send $27,450.", "Nous enverrons 27 450 $.")
check("output left alone", fixed2, "Nous enverrons 27 450 $.")
check("refusal is explained", len(problems2), 1)

print("\nthe Urdu thousands comma counts as one number, not two")
check("one span", len(protect.digit_spans("ہم 27،450 بھیجیں گے")), 1)

print("\ndegeneration is detectable")
check("healthy text scores low", round(protect.repetition_ratio("The client said hello"), 2), 0.25)
check("loop scores high", protect.repetition_ratio("hum hum hum hum hum") >= 0.45, True)

print()
if FAILURES:
    print(f"{len(FAILURES)} check(s) failed: {FAILURES}")
    sys.exit(1)
print("all checks passed")
