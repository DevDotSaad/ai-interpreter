"""Checks for usage metering, runnable without models, audio or network.

    python services/local-worker/tests/test_usage.py
"""

from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from interpreter import usage  # noqa: E402

FAILURES: list[str] = []


def check(name: str, got, want) -> None:
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        print(f"           got  {got!r}")
        print(f"           want {want!r}")
        FAILURES.append(name)


root = pathlib.Path(tempfile.mkdtemp(prefix="usage-test-"))
try:
    print("a session with nothing in it is not billed")
    r = usage.UsageRecorder(direction="incoming", root=root)
    check("no file written", r.flush(), None)
    check("nothing pending", usage.pending_records(root), [])

    print("\na session that did work is written once, atomically")
    r = usage.UsageRecorder(direction="both", root=root)
    r.add("incoming", 4.5, "fr", "en")
    r.add("incoming", 3.25, "fr", "en")
    r.add("outgoing", 2.0, "en", "fr")
    path = r.flush()
    check("file written", path is not None and path.exists(), True)
    check("one pending record", len(usage.pending_records(root)), 1)
    check("no stray temp files", list((root / "pending").glob("*.tmp")), [])

    rec = json.loads(path.read_text(encoding="utf-8"))
    check("billable seconds are the audio processed", rec["billable_seconds"], 9.75)
    check("utterances counted per direction",
          (rec["utterances_in"], rec["utterances_out"]), (2, 1))
    check("direction recorded", rec["direction"], "both")
    check("local processing costs nothing", rec["estimated_cost"], 0.0)
    check("provider recorded", rec["provider"], "local")
    check("language pair recorded", (rec["source_lang"], rec["target_lang"]), ("fr", "en"))

    print("\nno conversation content is ever written")
    text = path.read_text(encoding="utf-8")
    for leak in ("source_text", "translated_text", "transcript", "audio"):
        check(f"no {leak!r} field", leak in text, False)

    print("\nzero and negative durations are ignored")
    r = usage.UsageRecorder(direction="incoming", root=root)
    r.add("incoming", 0, "fr", "en")
    r.add("incoming", -3, "fr", "en")
    check("still nothing to bill", r.flush(), None)

    print("\nsync moves a record out of pending, and keeps it")
    pending = usage.pending_records(root)
    usage.mark_sent(pending[0], root)
    check("pending is empty", usage.pending_records(root), [])
    check("kept for reconciliation", len(list((root / "sent").glob("*.json"))), 1)

    print("\nmetering never takes down a call")
    r = usage.UsageRecorder(direction="incoming", root=pathlib.Path("\0bad"))
    r.add("incoming", 5.0, "fr", "en")
    check("an unwritable directory returns None instead of raising", r.flush(), None)

    print("\nsessions get distinct ids")
    a = usage.UsageRecorder(direction="incoming", root=root)
    b = usage.UsageRecorder(direction="incoming", root=root)
    check("ids differ", a.session_id != b.session_id, True)
finally:
    shutil.rmtree(root, ignore_errors=True)

print()
if FAILURES:
    print(f"{len(FAILURES)} check(s) failed: {FAILURES}")
    sys.exit(1)
print("all checks passed")
