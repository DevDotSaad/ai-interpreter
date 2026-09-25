"""Upload buffered usage records to Supabase, as the signed-in user.

Separate from the worker on purpose (ADR 0004): the process that touches audio
holds no credentials, and this one touches no audio. It is the only place in the
stack that talks to the network.

The access token comes from the environment, never from a file in the repo and
never on the command line, where it would land in shell history and process
listings.

    set SUPABASE_ACCESS_TOKEN=...   &&  python sync_usage.py
    python sync_usage.py --dry-run          # show what would be sent

Exit codes: 0 all sent (or nothing to send), 1 some failed, 2 not configured.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from interpreter import usage  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent.parent


def load_env() -> tuple[str, str]:
    """Supabase URL and anon key, from the environment or the repo's .env."""
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_ANON_KEY")
    env_file = REPO / ".env"
    if (not url or not key) and env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if k.strip() == "SUPABASE_URL" and not url:
                url = v
            elif k.strip() == "SUPABASE_ANON_KEY" and not key:
                key = v
    return (url or "").rstrip("/"), key or ""


def user_id_from(token: str) -> str | None:
    """The 'sub' claim. Read locally rather than round-tripping to /auth/v1/user:
    the server checks the signature on every request anyway, so trusting this to
    address the row costs nothing - a forged id simply fails the RLS check."""
    try:
        part = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return claims.get("sub")
    except Exception:
        return None


def post(url: str, key: str, token: str, row: dict) -> tuple[bool, str]:
    body = json.dumps(row).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/rest/v1/usage_records", data=body, method="POST",
        headers={"apikey": key, "Authorization": f"Bearer {token}",
                 "Content-Type": "application/json", "Prefer": "return=minimal"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status in (200, 201, 204), f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        detail = e.read(300).decode("utf-8", "replace")
        # 23505 is the (user_id, session_id) unique constraint: this session is
        # already billed, so a retry is a success, not a failure.
        if e.code == 409 or '"23505"' in detail:
            return True, "already recorded"
        return False, f"HTTP {e.code} {detail[:160]}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--usage-dir", default=None)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    root = pathlib.Path(args.usage_dir) if args.usage_dir else None
    pending = usage.pending_records(root)
    if not pending:
        print(json.dumps({"type": "sync", "state": "nothing_pending", "sent": 0}))
        return 0

    if args.dry_run:
        for p in pending:
            rec = json.loads(p.read_text(encoding="utf-8"))
            print(json.dumps({"type": "sync", "state": "would_send",
                              "session_id": rec["session_id"],
                              "billable_seconds": rec["billable_seconds"]}))
        return 0

    url, key = load_env()
    token = os.environ.get("SUPABASE_ACCESS_TOKEN", "")
    if not url or not key:
        print(json.dumps({"type": "sync", "state": "not_configured",
                          "message": "SUPABASE_URL / SUPABASE_ANON_KEY not set"}))
        return 2
    if not token:
        print(json.dumps({"type": "sync", "state": "not_signed_in",
                          "message": "no SUPABASE_ACCESS_TOKEN; sign in first",
                          "pending": len(pending)}))
        return 2
    uid = user_id_from(token)
    if not uid:
        print(json.dumps({"type": "sync", "state": "bad_token"}))
        return 2

    sent = failed = 0
    for path in pending:
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(json.dumps({"type": "sync", "state": "unreadable",
                              "file": path.name, "message": str(e)}))
            failed += 1
            continue
        row["user_id"] = uid
        ok, detail = post(url, key, token, row)
        if ok:
            usage.mark_sent(path, root)
            sent += 1
        else:
            failed += 1
        print(json.dumps({"type": "sync", "state": "sent" if ok else "failed",
                          "session_id": row.get("session_id"), "detail": detail}))

    print(json.dumps({"type": "sync", "state": "done", "sent": sent, "failed": failed,
                      "pending": len(usage.pending_records(root))}))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
