"""Form-factor mapping for the output endpoint.

    python services/local-worker/tests/test_endpoint.py

This replaced a checkbox, so a wrong answer is silent: "headphones" on a machine
whose speakers are in the room disables the last-resort echo guard, and the far
end starts hearing our own translation come back. Every form factor Windows can
report is pinned here, including the ones we will never see.

Plugging a real headset in cannot be tested from here - that needs someone at
the machine - so what is tested is every value Core Audio can hand us, and that
a change is noticed.
"""

from __future__ import annotations

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from interpreter import endpoint as ep                                # noqa: E402

PASS = FAIL = 0


def check(label: str, got, want) -> None:
    global PASS, FAIL
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {label}" + ("" if ok else f"  got {got!r} want {want!r}"))
    PASS, FAIL = PASS + ok, FAIL + (not ok)


print("what is on your head, and what is in the room")
for code, name, kind in [
        (3, "Headphones", "headphones"),
        (5, "Headset", "headphones"),
        (1, "Speakers", "speakers"),
        (2, "LineLevel", "speakers"),
        (8, "SPDIF", "speakers"),
        (9, "HDMI", "speakers"),
        (0, "RemoteNetworkDevice", "speakers"),
        (6, "Handset", "speakers"),
        (7, "UnknownDigitalPassthrough", "speakers"),
        (10, "UnknownFormFactor", "speakers")]:
    e = ep.Endpoint(name="x", form_factor=code)
    check(f"{code:>2} {name:<26} -> {kind}", e.kind, kind)
    check(f"   ...names itself {name}", e.form_factor_name, name)

print("\nevery form factor is classified, none fall through")
check("the two sets cover 0-10", sorted(ep.ON_YOUR_HEAD | ep.IN_THE_ROOM), list(range(11)))
check("and do not overlap", sorted(ep.ON_YOUR_HEAD & ep.IN_THE_ROOM), [])

print("\nan endpoint we cannot read is treated as being in the room")
check("form_factor None -> speakers", ep.Endpoint(form_factor=None).kind, "speakers")
check("a nonsense code -> speakers", ep.Endpoint(form_factor=99).kind, "speakers")
check("a read failure carries its error", bool(ep.Endpoint(error="boom").error), True)

print("\nbluetooth is read from the enumerator, not the name")
check("BTHENUM headset -> bluetooth headphones",
      (lambda e: (e.bluetooth, e.kind))(ep.Endpoint(form_factor=5, enumerator="BTHENUM")),
      (True, "headphones"))
check("a bluetooth SPEAKER is still in the room",
      (lambda e: (e.bluetooth, e.kind))(ep.Endpoint(form_factor=1, enumerator="BTHENUM")),
      (True, "speakers"))
check("wired is not bluetooth", ep.Endpoint(form_factor=3, enumerator="INTELAUDIO").bluetooth, False)

print("\nthe event sent to the overlay says what it found")
e = ep.Endpoint(name="Jabra Evolve", form_factor=5, enumerator="BTHENUM")
check("event shape", e.as_event(),
      {"type": "endpoint", "kind": "headphones", "device": "Jabra Evolve",
       "form_factor": "Headset", "bluetooth": True})

print("\nswapping the endpoint is noticed")
seq = [ep.Endpoint(name="Speakers", form_factor=1),
       ep.Endpoint(name="Speakers", form_factor=1),
       ep.Endpoint(name="Headset", form_factor=5)]
ep.read = lambda: seq[min(len(seen), len(seq) - 1)] if False else seq.pop(0) if seq else last
last = ep.Endpoint(name="Headset", form_factor=5)
seen = []
w = ep.Watcher(on_change=seen.append, interval=0.05)
w.start()
time.sleep(0.45)
w.stop()
check("one change reported, not two", len(seen), 1)
check("and it is the headset", seen[0].kind if seen else None, "headphones")

print("\na callback that throws does not kill the watcher")
ep.read = lambda: ep.Endpoint(name=f"dev{time.time():.2f}", form_factor=1)
w2 = ep.Watcher(on_change=lambda _e: (_ for _ in ()).throw(RuntimeError("boom")), interval=0.05)
w2.start()
time.sleep(0.25)
alive = w2._thread.is_alive()
w2.stop()
check("watcher thread survived", alive, True)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
