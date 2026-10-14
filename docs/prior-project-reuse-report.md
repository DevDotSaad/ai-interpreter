# What is reusable from the earlier in-house project

Survey done before writing pipeline code, per the build brief. Nothing in the
the earlier project tree was modified — this was read-only.

## What was actually surveyed

| Path | What it is |
|---|---|
| `Desktop/EarlierProject-Install/test_both.py` | The Python STT sidecar (the important one) |
| `Desktop/EarlierProject-Install/overlay/` | Electron overlay, installer-shipped version |
| `C:\coach-overlay\` | Electron overlay, **newer** installed version (main.js 4.7 KB vs 2.6 KB) |
| `C:\coach-stt\listener.spec` | PyInstaller packaging spec for the sidecar |
| `Desktop/ai-sales-coach/ai-sales-coach/` | Next.js + Supabase web app |
| `Desktop/coach-overlay*`, `app-old/`, `app_OLD/` | Older duplicates, superseded |

The newest overlay lives in `C:\coach-overlay\`, not in the installer folder.
Anything copied forward should come from there.

---

## Directly reusable

### 1. WASAPI loopback system-audio capture — the single most valuable piece

`test_both.py` captures the other party's audio using `PyAudioWPatch`:

```python
lb = p.get_default_wasapi_loopback()
rate = int(lb["defaultSampleRate"]); ch = int(lb["maxInputChannels"])
stream = p.open(format=pyaudio.paInt16, channels=ch, rate=rate,
                input=True, input_device_index=lb["index"], ...)
```

This is the part that is genuinely hard to get right on Windows and it works.
Carry it over close to as-is. It maps directly onto PRD s22.1 (incoming
direction) with no conceptual change.

### 2. Simultaneous mic + system capture as two independent streams

Two separate recorders, one on the mic and one fed manually from the loopback
stream, running concurrently. This is exactly the two-direction shape the
interpreter needs — incoming (system audio) and outgoing (mic) — and it already
keeps the two sources separate, which PRD s22.3 requires for echo control
("Separate microphone input, system audio input and generated output devices").

### 3. The resample chain

```python
a = np.frombuffer(data, dtype=np.int16)
if ch > 1: a = a.reshape(-1, ch).mean(axis=1)      # downmix to mono
if rate != 16000: a = resample_poly(a.astype(np.float32), 16000, rate)
a = np.clip(a, -32768, 32767).astype(np.int16)
```

Correct and reusable verbatim. `resample_poly` is the right call — notably
better than the linear interpolation currently in the Phase 0 playback script,
which should be upgraded to this before Phase 2 pushes real TTS audio.

### 4. Electron overlay window configuration

From `C:\coach-overlay\main.js`:

```js
frame: false, transparent: true, alwaysOnTop: true
win.setContentProtection(true);                  // hidden from screen share
win.setAlwaysOnTop(true, 'screen-saver');        // stays above full-screen Zoom
win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
win.setPosition(sw - 420, 40);                   // top-right
```

Every line of this earns its place for a captions window. `setContentProtection(true)`
is especially worth keeping — it keeps the overlay out of screen shares, which
matters more for an interpreter than it did for a coach.

### 5. Sidecar process lifecycle

Spawn minimized, kill by image name on stop and on `before-quit`. The shape is
right and the `before-quit` cleanup is the kind of thing that is annoying to
remember later. Worth improving (see below) but the skeleton carries over.

### 6. PyInstaller packaging spec

`listener.spec` already solves the `collect_all` incantations for
`faster_whisper`, `ctranslate2` and `pyaudiowpatch`. These are exactly the
packages that fail to bundle cleanly by default. This saves real time at
install-packaging stage — keep it as a reference.

### 7. `contextBridge` preload pattern

Standard `contextIsolation: true` + explicit API surface. Fine as-is; just
replace the method list.

---

## Reusable only after meaningful change

### 1. The IPC transport must change

Today: the sidecar runs an HTTP server on `127.0.0.1:8765`, the overlay polls
`/transcript` every 800 ms and re-renders the last 40 lines.

That is fine for coaching hints. It is not fine here. PRD s20 FR-05 wants
partial text as the person is still speaking, and s24 specifies streaming event
types (`transcript.partial`, `transcript.final`, `translation.delta`). An
800 ms poll that returns a whole transcript blob cannot express partial-vs-final
and adds up to 800 ms of pure UI lag to a budget that is 1–3 s end to end.

Keep the idea of a local loopback channel; replace the mechanism with either
newline-delimited JSON over stdout/stdin, or a local WebSocket. Events should be
typed and incremental, not a polled blob.

### 2. STT configuration must change

`model="base.en", language="en"` is an **English-only** model. It cannot
transcribe Urdu — not badly, at all. Phase 1 needs the multilingual `base`
build. See `machine-profile.md` for why `base` and not larger.

### 3. Hard-coded absolute paths

`C:\coach-stt`, `C:\coach-overlay`, and a hard-coded Vercel URL are baked into
`main.js`. Fine for one machine; not fine for a product that installs on other
people's computers. Move to config resolved relative to the app, with the API
base read from environment/build config.

---

## Not reusable — has to be built new

### 1. There is no `ai_usage` table, and no cost metering

This is the biggest gap between what the brief assumed and what exists. The
entire usage schema in the earlier project is:

```sql
create table if not exists usage_sessions (
  id bigint generated always as identity primary key,
  app_user text,           -- free text, from os.userInfo().username
  device text,
  started_at timestamptz default now(),
  ended_at timestamptz
);
```

Session start and stop timestamps, and nothing else. No provider column, no
cost, no tokens, no processing mode, no per-direction split. I searched the
whole tree for `ai_usage`, `usage_records`, `estimated_cost` and `provider` —
no matches anywhere.

So the PRD s23 target:

```
usage_records: user_id, session_id, provider, processing_mode,
               billable_seconds, estimated_cost
```

is a from-scratch build, not an adaptation. It also needs something the earlier project
never had: idempotent commits, because PRD s30 requires that usage cannot be
double-counted after a reconnect or retry.

### 2. There is no authentication

No login page, no Supabase Auth usage, no RLS, no sessions. The web app calls
Supabase with the **service-role key** from server routes and identifies the
user by whatever `os.userInfo().username` returned on the desktop.

(To be clear on the security question: the key is correctly gitignored and not
committed. The issue is the design, not a leak.)

PRD s25 needs email/OAuth login, short-lived tokens, per-user authorization and
Row Level Security. All new.

### 3. All coaching logic — deliberately left behind

`say_next` / `mistake` / `missed` / stage detection, plus `/api/coach`,
`/api/prep`, `/api/objectives`, `/api/followup`, the `kb` and `train` pages, the
knowledge-base example store and the GoHighLevel webhook. Per the brief and PRD
s6.2 ("No CRM, sales coaching..."), none of this comes across.

### 4. Everything specific to this product does not exist yet

No translation of any kind, no TTS, no virtual microphone or audio output
routing, no provider abstraction, no model router, no fallback / retry /
circuit breaker, no processing-mode selection, no latency instrumentation.
the earlier project is a one-way listener; this product is a two-way pipeline. That
difference is most of the work.

### 5. The web app is a fresh scaffold

It is JavaScript, not TypeScript, and has no Tailwind — the stack calls for
Next.js + TypeScript + Tailwind. The only thing worth a second look is the
shape of the Supabase server-route calls, and even those change once real auth
exists.

---

## Summary

| Area | Verdict |
|---|---|
| System audio capture (WASAPI loopback) | **Reuse** — the highest-value carry-over |
| Dual mic + system capture | **Reuse** — already the right two-stream shape |
| Resample chain | **Reuse** verbatim |
| Electron overlay shell | **Reuse** — window flags are all correct |
| Sidecar spawn/kill lifecycle | **Reuse** skeleton |
| PyInstaller spec | **Reuse** as reference |
| Sidecar IPC (HTTP polling) | **Rework** — too slow, cannot express partials |
| STT model config | **Rework** — `base.en` cannot do Urdu |
| Hard-coded paths | **Rework** — not installable elsewhere |
| Usage / cost metering | **Build new** — only start/stop timestamps exist |
| Auth, RLS, accounts | **Build new** — none exists |
| Translation, TTS, virtual mic, router, fallback | **Build new** — none exists |
| Coaching logic | **Drop** — out of scope |
| Next.js app | **Re-scaffold** in TypeScript + Tailwind |
