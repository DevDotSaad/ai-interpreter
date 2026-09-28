"""Control the running worker from its stdin.

One JSON object per line, mirroring the JSON-lines it already writes on stdout,
so the protocol is the same shape in both directions and a human can drive it
by typing:

    {"cmd": "pause"}
    {"cmd": "resume"}
    {"cmd": "set_languages", "from": "fr", "to": "en"}
    {"cmd": "set_direction", "direction": "both"}
    {"cmd": "stop"}

Every command is acknowledged on stdout as {"type": "ack", ...} - including
refusals, because a caller that gets silence cannot tell "done" from "the
worker is wedged".

One reader thread. stdin reads block, and doing that on the audio loop would
stall capture for as long as nobody typed anything.
"""

from __future__ import annotations

import json
import sys
import threading


class CommandChannel:
    """Reads commands from a stream and applies them to a pipeline."""

    def __init__(self, pipeline, emit, stream=None):
        self.pipeline = pipeline
        self.emit = emit
        self.stream = stream if stream is not None else sys.stdin
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        # Daemon thread on a blocking read: it never gets a clean shutdown, and
        # does not need one - it owns nothing but a parser.
        try:
            for line in self.stream:
                if not self.pipeline._running:
                    return
                self.handle(line)
        except Exception:
            return                      # stdin closed; the worker is exiting

    # --------------------------------------------------------------- commands
    def handle(self, line: str) -> dict:
        """Apply one line. Returns the ack, and never raises: a malformed
        command must not take down a call in progress."""
        text = (line or "").strip()
        if not text:
            return {}
        try:
            msg = json.loads(text)
            if not isinstance(msg, dict):
                raise ValueError("not an object")
        except Exception as e:
            return self._ack(None, False, f"could not parse: {type(e).__name__}")

        cmd = msg.get("cmd")
        try:
            if cmd == "pause":
                return self._ack(cmd, self.pipeline.set_paused(True))
            if cmd == "resume":
                return self._ack(cmd, self.pipeline.set_paused(False))
            if cmd == "stop":
                self.pipeline.request_stop()
                return self._ack(cmd, True)
            if cmd == "set_languages":
                ok, why = self.pipeline.set_languages(msg.get("from"), msg.get("to"))
                return self._ack(cmd, ok, why, src=msg.get("from"), tgt=msg.get("to"))
            if cmd == "set_direction":
                ok, why = self.pipeline.set_direction(msg.get("direction"))
                return self._ack(cmd, ok, why, direction=msg.get("direction"))
            return self._ack(cmd, False, "unknown command")
        except Exception as e:
            return self._ack(cmd, False, f"{type(e).__name__}: {e}")

    def _ack(self, cmd, ok: bool, detail: str = "", **extra) -> dict:
        ack = {"type": "ack", "cmd": cmd, "ok": bool(ok)}
        if detail:
            ack["detail"] = detail
        ack.update({k: v for k, v in extra.items() if v is not None})
        self.emit(ack)
        return ack
