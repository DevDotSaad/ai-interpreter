"""Record what was processed, on disk, before anything knows about the network.

The worker has no credentials and never talks to Supabase. It writes one file
per session into a pending directory; a separate sync step attaches the
signed-in user and uploads. That split is deliberate:

  - metering lives next to the thing that knows the numbers, so a session run
    from the CLI is billed exactly like one run from the overlay;
  - a session recorded on a train is not lost, it is just not uploaded yet;
  - the process that handles audio holds no secrets at all.

One file per session rather than an append-only log, because the only mutation
is "this one has been sent", and os.replace makes that atomic. A half-written
record cannot corrupt the ones around it.

Nothing about the conversation is written here: durations and language codes,
never transcripts.
"""

from __future__ import annotations

import json
import os
import pathlib
import platform
import tempfile
import time
import uuid
from datetime import datetime, timezone

APP_VERSION = "0.1.0"


def usage_dir() -> pathlib.Path:
    """Where sessions are buffered. INTERPRETER_USAGE_DIR overrides, for tests."""
    override = os.environ.get("INTERPRETER_USAGE_DIR")
    if override:
        return pathlib.Path(override)
    if os.name == "nt":
        base = pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home()))
        return base / "AIInterpreter" / "usage"
    return pathlib.Path.home() / ".local" / "share" / "ai-interpreter" / "usage"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class UsageRecorder:
    """Accumulates one session, then writes it once at the end.

    Written at the end rather than incrementally because a session is the
    billable unit: a partial row would either have to be updated (which the
    RLS policy deliberately forbids) or be billed twice on retry.
    """

    def __init__(self, direction: str, provider: str = "local",
                 processing_mode: str = "local", root: pathlib.Path | None = None):
        self.session_id = str(uuid.uuid4())
        self.direction = direction
        self.provider = provider
        self.processing_mode = processing_mode
        self.root = pathlib.Path(root) if root else usage_dir()
        self.started_at = _now_iso()
        self._t0 = time.perf_counter()
        self.billable_seconds = 0.0
        self.utterances = {"incoming": 0, "outgoing": 0}
        self.langs: dict[str, tuple[str, str]] = {}
        self.written: pathlib.Path | None = None
        # Paused time is not conversation time. ADR 0004 made this the
        # condition for Pause becoming real: the meter has to stop with it,
        # or a call left paused all afternoon bills for the afternoon.
        self._paused_at: float | None = None
        self._paused_total = 0.0

    def add(self, direction: str, seconds: float, src: str, tgt: str) -> None:
        """One utterance transcribed and translated. Rejected audio is not billed."""
        if seconds <= 0:
            return
        self.billable_seconds += float(seconds)
        self.utterances[direction] = self.utterances.get(direction, 0) + 1
        self.langs[direction] = (src, tgt)

    def pause(self) -> None:
        if self._paused_at is None:
            self._paused_at = time.perf_counter()

    def resume(self) -> None:
        if self._paused_at is not None:
            self._paused_total += time.perf_counter() - self._paused_at
            self._paused_at = None

    def elapsed(self) -> float:
        """Wall clock minus whatever was spent paused."""
        paused = self._paused_total
        if self._paused_at is not None:
            paused += time.perf_counter() - self._paused_at
        return max(0.0, (time.perf_counter() - self._t0) - paused)

    def record(self) -> dict:
        """The row as it will be uploaded, minus the user - that is bound at sync."""
        # Which pair to report when both directions ran: the incoming one, since
        # that is the language the user is listening to. The per-direction counts
        # carry the rest, and a future schema can split this into two rows.
        src, tgt = self.langs.get("incoming") or self.langs.get("outgoing") or (None, None)
        return {
            "session_id": self.session_id,
            "provider": self.provider,
            "processing_mode": self.processing_mode,
            "direction": self.direction,
            "source_lang": src,
            "target_lang": tgt,
            "billable_seconds": round(self.billable_seconds, 3),
            "session_seconds": round(self.elapsed(), 3),
            # Zero for the local stack, and the column exists so that stays
            # visible rather than implied. Cloud routing fills it in later.
            "estimated_cost": 0.0,
            "utterances_in": self.utterances.get("incoming", 0),
            "utterances_out": self.utterances.get("outgoing", 0),
            "device": platform.node(),
            "app_version": APP_VERSION,
            "started_at": self.started_at,
            "ended_at": _now_iso(),
        }

    def flush(self) -> pathlib.Path | None:
        """Write the session to the pending directory. Never raises: a metering
        failure must not take down a call that is otherwise working."""
        if self.billable_seconds <= 0 and not any(self.utterances.values()):
            return None                       # nothing happened; nothing to bill
        try:
            pending = self.root / "pending"
            pending.mkdir(parents=True, exist_ok=True)
            target = pending / f"{self.session_id}.json"
            fd, tmp = tempfile.mkstemp(dir=str(pending), suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.record(), f, ensure_ascii=False, indent=1)
            os.replace(tmp, target)           # atomic: readers see all or nothing
            self.written = target
            return target
        except Exception:
            return None


def pending_records(root: pathlib.Path | None = None) -> list[pathlib.Path]:
    p = (pathlib.Path(root) if root else usage_dir()) / "pending"
    return sorted(p.glob("*.json")) if p.exists() else []


def mark_sent(path: pathlib.Path, root: pathlib.Path | None = None) -> None:
    """Move an uploaded session out of pending, keeping it for reconciliation."""
    base = pathlib.Path(root) if root else usage_dir()
    sent = base / "sent"
    sent.mkdir(parents=True, exist_ok=True)
    os.replace(path, sent / path.name)
