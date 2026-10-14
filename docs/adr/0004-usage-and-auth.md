# ADR 0004 — Usage metering and the auth model

- **Status:** Accepted
- **Date:** 2026-09-25
- **PRD refs:** §12 (pricing), §23 (`usage_records`), §25 (privacy)

## Context

The brief was to reuse the earlier project's `ai_usage` pattern. There isn't one. The
survey in [prior-project-reuse-report.md](../prior-project-reuse-report.md) found the
entire usage schema to be:

```sql
usage_sessions (app_user text, device text, started_at, ended_at)
```

Start and stop timestamps keyed on `os.userInfo().username` — no provider, no
cost, no mode, no per-direction split — and **no authentication at all**: the
desktop client held a Supabase **service-role** key, which can read and write
every row in the database regardless of policy. So Phase 3 is build-new, and
the one thing to carry over from the earlier project is the knowledge of what not to
repeat.

## Decisions

### 1. Bill audio processed, not session length

`billable_seconds` counts audio that was actually transcribed and translated.
Wall-clock session length is recorded separately as `session_seconds` and is
not billed.

Measured on a real session: **2.98 billable seconds against 90.6 seconds of
wall clock.** Billing the session would have charged thirty times over for
silence, and would charge a user who leaves the overlay running all day.
Processed audio is also what drives real cost the moment any cloud provider
enters the path, so the two stay aligned.

Audio the pipeline rejected — below the level gate, or discarded as an invented
sentence — is never billed. The user is not charged for work thrown away.

### 2. The worker holds no credentials

The process that touches audio never talks to Supabase. It writes one file per
session into a pending directory; a separate sync step attaches the signed-in
user and uploads.

- A session recorded offline is not lost, only unsent.
- A session run from the CLI is metered exactly like one from the overlay,
  because metering sits next to the code that knows the numbers.
- The attack surface that handles microphone audio has nothing worth stealing.

`session_id` is generated locally before anything is known about the user, and
`(user_id, session_id)` is unique, so a retried upload cannot bill twice.

### 3. Anon key plus row-level security, never service-role in the client

Every policy has to hold against a caller who has the anon key, because a
desktop client cannot keep a secret. Users may select and insert their own
rows; there is deliberately **no update or delete policy**, because a billing
record the user can rewrite is not a billing record.

### 4. Usage rows carry no conversation content

Durations, language codes, counts. No transcripts, no translations, no audio.
A row exists to show that a call was interpreted and that it cost nothing —
not to reconstruct what was said. This is what makes §25's privacy claim true
rather than aspirational, and it is enforced by a test that fails if a content
field ever appears in a record.

### 5. `estimated_cost` exists and is zero

The local stack costs nothing, and the column is there so that stays explicit
rather than implied. When the PRD's Auto-mode routing (§18–19) sends a weak
device to a cloud provider, `provider` and `estimated_cost` are already in
place to record it.


## Resolved — Pause stops the pipeline

Recorded here as a gap while the button was UI-only. It is not one any more.

The worker reads line-oriented JSON on stdin, the same shape it writes on
stdout, and `{"cmd":"pause"}` sets a flag the audio loop checks: blocks are
dropped rather than queued, nothing is transcribed, translated or spoken, and
both segmenters are reset so a sentence cut in half by a pause is not
transcribed as two fragments on resume. Resume drains whatever arrived while
paused, because it is stale by definition.

**The meter stops with it**, which was the condition set here for calling Pause
real: `UsageRecorder` tracks paused time and subtracts it, so
`session_seconds` is conversation time rather than wall clock. A call left
paused all afternoon does not bill for the afternoon.

The overlay only greys the dot once the worker has acknowledged the command. A
button that reports success the moment it is clicked would be the same lie in a
new place.

## Consequences

- Pricing (§12) can be built on a number that reflects work done rather than
  time elapsed.
- A dashboard can show usage per user without ever touching conversation data.
- Anyone reading a usage row learns nothing about the call.
- Self-tests are deliberately unmetered: `--selftest` is a diagnostic, and
  `stop()` — which flushes the record — is not part of that path.
