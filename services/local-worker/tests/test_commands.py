"""Checks for the stdin command channel, runnable without audio or models.

    python services/local-worker/tests/test_commands.py
"""

from __future__ import annotations

import io
import pathlib
import queue
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from interpreter.commands import CommandChannel  # noqa: E402
from interpreter import usage  # noqa: E402

FAILURES: list[str] = []


def check(name: str, got, want) -> None:
    ok = got == want
    print(f"  [{'OK  ' if ok else 'FAIL'}] {name}")
    if not ok:
        print(f"           got  {got!r}\n           want {want!r}")
        FAILURES.append(name)


class FakePipeline:
    """Just enough pipeline for the channel to talk to."""

    def __init__(self, **caps):
        self._running = True
        self.paused = False
        self.q = queue.Queue()
        self.stopped = False
        self.languages = ("fr", "en")
        self.direction = "incoming"
        self.allow_langs = caps.get("allow_langs", True)
        self.allow_direction = caps.get("allow_direction", True)
        self.usage = usage.UsageRecorder(direction="incoming", root=None)

    def set_paused(self, on):
        self.paused = bool(on)
        if self.paused:
            self.usage.pause()
        else:
            self.usage.resume()
        return True

    def request_stop(self):
        self.stopped = True
        self._running = False

    def set_languages(self, src, tgt):
        if not src or not tgt:
            return False, "from and to are both required"
        if not self.allow_langs:
            return False, "pair refused"
        self.languages = (src, tgt)
        return True, ""

    def set_direction(self, d):
        if d not in ("incoming", "outgoing", "both"):
            return False, "direction must be incoming, outgoing or both"
        if not self.allow_direction:
            return False, "no cable in this session"
        self.direction = d
        return True, ""


def channel(pipe, lines=""):
    out = []
    return CommandChannel(pipe, out.append, stream=io.StringIO(lines)), out


print("a command is applied and acknowledged")
p = FakePipeline()
c, out = channel(p)
ack = c.handle('{"cmd": "pause"}')
check("paused", p.paused, True)
check("acked ok", (ack["type"], ack["cmd"], ack["ok"]), ("ack", "pause", True))
check("ack was emitted, not just returned", out[-1]["cmd"], "pause")
c.handle('{"cmd": "resume"}')
check("resumed", p.paused, False)

print("\npause is idempotent")
p = FakePipeline()
c, _ = channel(p)
c.handle('{"cmd": "pause"}')
c.handle('{"cmd": "pause"}')
check("still paused, still ok", (p.paused, c.handle('{"cmd": "pause"}')["ok"]), (True, True))

print("\nstop asks the loop to finish")
p = FakePipeline()
c, _ = channel(p)
c.handle('{"cmd": "stop"}')
check("stop requested", p.stopped, True)
check("loop flag cleared", p._running, False)

print("\nlanguages and direction")
p = FakePipeline()
c, _ = channel(p)
c.handle('{"cmd": "set_languages", "from": "ar", "to": "en"}')
check("pair changed", p.languages, ("ar", "en"))
ack = c.handle('{"cmd": "set_languages", "from": "ar"}')
check("incomplete pair refused", ack["ok"], False)
check("and says why", "required" in ack["detail"], True)
ack = c.handle('{"cmd": "set_direction", "direction": "sideways"}')
check("nonsense direction refused", ack["ok"], False)
c.handle('{"cmd": "set_direction", "direction": "both"}')
check("valid direction applied", p.direction, "both")

print("\na refusal is a refusal, not a silent no-op")
p = FakePipeline(allow_direction=False)
c, _ = channel(p)
ack = c.handle('{"cmd": "set_direction", "direction": "outgoing"}')
check("refused", ack["ok"], False)
check("reason carried", ack["detail"], "no cable in this session")
check("direction unchanged", p.direction, "incoming")

print("\nrubbish on stdin cannot take down a call")
p = FakePipeline()
c, _ = channel(p)
check("not json", c.handle("hello")["ok"], False)
check("json but not an object", c.handle("[1,2,3]")["ok"], False)
check("unknown command", c.handle('{"cmd": "selfdestruct"}')["detail"], "unknown command")
check("blank line ignored", c.handle("   "), {})
check("pipeline untouched", (p.paused, p.stopped), (False, False))

print("\nthe meter stops while paused")
p = FakePipeline()
c, _ = channel(p)
time.sleep(0.25)
c.handle('{"cmd": "pause"}')
before = p.usage.elapsed()
time.sleep(0.45)
after_paused = p.usage.elapsed()
check("clock frozen while paused", round(after_paused - before, 1), 0.0)
c.handle('{"cmd": "resume"}')
time.sleep(0.25)
check("and runs again after resume", p.usage.elapsed() > after_paused, True)
check("paused time excluded", p.usage.elapsed() < 0.9, True)

print("\nthe reader thread applies a stream of commands")
p = FakePipeline()
c, out = channel(p, '{"cmd": "pause"}\n{"cmd": "set_direction", "direction": "both"}\n')
c.start()
for _ in range(50):
    if p.direction == "both":
        break
    time.sleep(0.02)
check("both commands landed", (p.paused, p.direction), (True, "both"))
check("both acked", len([o for o in out if o.get("type") == "ack"]), 2)

print()
if FAILURES:
    print(f"{len(FAILURES)} check(s) failed: {FAILURES}")
    sys.exit(1)
print("all checks passed")
