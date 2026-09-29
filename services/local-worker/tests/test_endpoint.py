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

_orig_read = ep.read          # the monkeypatching below replaces it

PASS = FAIL = 0


def wait_until(cond, timeout=5.0, step=0.02):
    """Poll until cond() is true. Timing tests that sleep a fixed amount pass on
    an idle machine and fail on a busy one, which wastes a real run chasing a
    failure that is not in the product."""
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return False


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

print("\nplug in, unplug, plug in again - the sequence that was broken")
# Unplugging was never noticed. Every poll failed with "CoInitialize has not been
# called" on the watcher's own thread, read() turned that into an endpoint with no
# form factor, and no form factor means speakers - so the detection froze at
# whatever the main thread had read at startup and never moved again.
SPK = ep.Endpoint(name="Speakers (Realtek(R) Audio)", form_factor=1, enumerator="INTELAUDIO")
HP = ep.Endpoint(name="Headphones (Realtek(R) Audio)", form_factor=3, enumerator="INTELAUDIO")
script = [SPK, SPK, HP, HP, HP, SPK, SPK, HP, HP]
ep.read = lambda: script.pop(0) if script else SPK
moves = []
w3 = ep.Watcher(on_change=lambda e: moves.append(e.kind), interval=0.02)
w3.start()
for _ in range(80):
    if len(moves) >= 3 or not script:
        break
    time.sleep(0.02)
time.sleep(0.15)
w3.stop()
check("three transitions seen, in order", moves[:3], ["headphones", "speakers", "headphones"])
check("no read was rejected", w3.failed_reads, 0)

print("\na read that FAILS must not be mistaken for a device change")
# This is the actual defect: a failed read has no form factor, and no form factor
# means speakers. Treating that as news would flip the echo guard on a COM hiccup.
ep.read = lambda: ep.Endpoint(error="OSError: CoInitialize has not been called")
flips, errs = [], []
w4 = ep.Watcher(on_change=flips.append, on_error=errs.append, interval=0.02)
w4.current = HP                                # we know we are on headphones
w4.start()
# Wait for the condition, not for a fixed duration. A flat sleep(0.3) passed on
# an idle machine and failed on a busy one - two checks went red while a browser
# and a dev server were running, which is a flaky test, not a finding.
wait_until(lambda: w4.failed_reads > 0)
w4.stop()
check("no change reported from failed reads", len(flips), 0)
check("the last known good value is kept", w4.current.kind, "headphones")
check("the failure is reported, once", len(errs), 1)
check("and it says what went wrong", "CoInitialize" in (errs[0] if errs else ""), True)
check("failures are counted", w4.failed_reads > 0, True)

print("\nreading from a plain thread initialises COM rather than failing quietly")
import threading as _th
ep.read = _orig_read
res = []
t = _th.Thread(target=lambda: res.append(ep.read()))
t.start(); t.join()
check("a background-thread read succeeds", res[0].error, None)
check("and returns a real form factor", isinstance(res[0].form_factor, int), True)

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
