"""Step 4: one full two-way run, for one language, on one translator.

This is ml_run.py with the translator made switchable, so the same rig that
produced the French and multi-language numbers can be pointed at a different
engine without a fork. Everything that decides the result is unchanged: the far
end is played to the SPEAKERS and captured by the WASAPI loopback, our side is
fed in as a microphone file, and the proof is the CABLE Output recording - byte
for byte what a call app would send as its microphone.

Headphones mode, because the bar is >=18/20 and that is the headphone target.

WHAT THE FLAG CHANGES, AND WHAT IT DOES NOT. INTERPRETER_MT_ENGINE picks the
engine. Masking, digit repair and the repetition guard still run, so a figure
that survives here survived the product's own protections, not just the model.

THE ONE ASYMMETRY, STATED ON PURPOSE. PAIR_STATUS refuses es->en and hi->en as
measured-broken. The Argos arm keeps that gate, because that is the product's
real behaviour and the reason Spanish has only ever run outgoing-only. The
Opus-MT arm sets INTERPRETER_MT_IGNORE_STATUS=1, because the whole question is
whether a different engine fixes the pair the gate exists for. So Spanish runs
outgoing-only on Argos and duplex on Opus-MT. That is not a flaw in the
comparison - it is the comparison.

  usage: e2e_run.py <engine> <lang> <run>
         e2e_run.py opusmt es 1
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import threading
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
PY_EXE = str(REPO / "phase0/.venv/Scripts/python.exe")
OUT = REPO / "test-output"
RESULTS = HERE / "results-mt-expansion"

ENGINE = sys.argv[1]
LANG = sys.argv[2]
RUN = sys.argv[3] if len(sys.argv) > 3 else "1"
TAG = f"{ENGINE}-{LANG}{RUN}"

def _resolve_devices() -> tuple[int, int]:
    """Find the two devices by what they are, not by where they sat last time.

    The first attempt at this sweep hardcoded 16 and 17, which is how the
    earlier French runs were written. Eleven of twenty runs then died with
    "Invalid number of channels": a USB audio device was plugged in partway
    through, every index after it shifted, and 17 stopped being the cable and
    became an output with no input channels at all.

    The far end has to be played to whatever Windows currently calls the
    default output, because the worker captures incoming audio with
    get_default_wasapi_loopback() - playing to a different output would leave
    the incoming half silent while looking like a pipeline failure.
    """
    import sounddevice as sd

    if os.environ.get("CABLE_OUT_DEV"):
        cable = int(os.environ["CABLE_OUT_DEV"])
    else:
        cable = None
        for i, d in enumerate(sd.query_devices()):
            api = sd.query_hostapis(d["hostapi"])["name"]
            if ("CABLE Output" in d["name"] and "WASAPI" in api
                    and d["max_input_channels"] >= 2):
                cable = i
                break
        if cable is None:
            sys.exit("no WASAPI 'CABLE Output' with 2 input channels found")

    if os.environ.get("SPEAKERS_DEV"):
        speakers = int(os.environ["SPEAKERS_DEV"])
    else:
        speakers = sd.default.device[1]

    print(f"[devices] far end -> [{speakers}] {sd.query_devices(speakers)['name']}"
          f"   cable <- [{cable}] {sd.query_devices(cable)['name']}", flush=True)
    return speakers, cable


SPEAKERS, CABLE_OUT_DEV = _resolve_devices()

# ENGINE can be:
#   "default"  use the product's own per-pair routing (PAIR_ENGINE). This is
#              what a shipping verification run wants, and the only mode whose
#              numbers describe what a user would get.
#   "argos" / "opusmt"  force that engine everywhere, for an A/B.
#
# The gate: a forced engine is allowed to attempt pairs PAIR_STATUS refuses,
# because that is how we find out whether it fixes them. A "default" run keeps
# the gate, because the point is to measure the product as configured.
IGNORE_STATUS = ENGINE not in ("argos", "default")

sys.path.insert(0, str(REPO / "services" / "local-worker"))
from interpreter.translate import PAIR_STATUS           # noqa: E402

# Duplex when the incoming half is not refused. Read from PAIR_STATUS rather
# than a hardcoded list, so un-breaking a pair is picked up automatically -
# Spanish incoming was refused when this harness was written and is not now.
_incoming_state = PAIR_STATUS.get((LANG, "en"), ("unknown", ""))[0]
DUPLEX = IGNORE_STATUS or _incoming_state != "broken"

FAREND = OUT / f"farend_{LANG}.wav"
ENGLISH = OUT / "our_side_english.wav"
if not FAREND.exists():
    sys.exit(f"missing {FAREND}")

play_s = sf.info(str(FAREND)).duration if DUPLEX else 0.0
ours_s = sf.info(str(ENGLISH)).duration

# The duplex pipeline runs slower than real time on this machine, so a run is
# over when the pipeline has drained, not when the audio file ends.
MIN_WINDOW = max(play_s, ours_s) + 30
DRAIN_S = 50
HARD_CAP = 560
RUN_S = int(HARD_CAP + 600)              # safety net; we stop it ourselves

env = dict(os.environ)
env["INTERPRETER_MT_DIR"] = str(REPO / ".mtcache" / "opusmt")
if ENGINE != "default":
    # Only a forced arm sets the override; a "default" run leaves it unset so
    # the worker routes through PAIR_ENGINE exactly as an installed copy would.
    env["INTERPRETER_MT_ENGINE"] = ENGINE
if IGNORE_STATUS:
    env["INTERPRETER_MT_IGNORE_STATUS"] = "1"

args = [PY_EXE, str(REPO / "services/local-worker/run_worker.py"),
        "--direction", "both" if DUPLEX else "outgoing",
        "--out-from", "en", "--out-to", LANG,
        "--mic-file", str(ENGLISH), "--seconds", str(RUN_S),
        "--force-endpoint", "headphones"]
if DUPLEX:
    args += ["--from", LANG, "--to", "en"]

ev: list[dict] = []
proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8",
                        errors="replace", bufsize=1, env=env)
threading.Thread(target=lambda: [ev.append(json.loads(l)) for l in proc.stdout
                                 if l.strip().startswith("{")], daemon=True).start()
err: list[str] = []
threading.Thread(target=lambda: [err.append(l) for l in proc.stderr], daemon=True).start()

t0 = time.time()
while not any(e.get("state") == "listening" for e in ev) and time.time() - t0 < 420:
    if proc.poll() is not None:
        print(f"[{TAG}] worker exited before listening (rc={proc.returncode})")
        for l in err[-10:]:
            print("     ", l.rstrip())
        (RESULTS / f"e2e-{TAG}.json").write_text(
            json.dumps({"engine": ENGINE, "lang": LANG, "run": RUN,
                        "failed": "worker exited before listening",
                        "stderr": err[-10:]}, ensure_ascii=False),
            encoding="utf-8")
        sys.exit(1)
    time.sleep(0.5)
print(f"[{TAG}] listening after {time.time()-t0:.0f}s "
      f"({'duplex' if DUPLEX else 'outgoing only'}, engine={ENGINE})", flush=True)

frames = []
stream = sd.InputStream(device=CABLE_OUT_DEV, samplerate=48000, channels=2,
                        dtype="float32", blocksize=4800,
                        callback=lambda ind, n, t, s: frames.append(ind.copy()))
stream.start()
rec_started = time.time()
player = None
if DUPLEX:
    print(f"[{TAG}] recording; {play_s:.0f}s of {LANG} to the speakers", flush=True)
    player = subprocess.Popen([PY_EXE, str(REPO / "phase0/player.py"),
                               "--device", str(SPEAKERS), "--file", str(FAREND)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
else:
    print(f"[{TAG}] recording; outgoing only, {ours_s:.0f}s of English", flush=True)

last_caption_at = time.time()
seen = 0
while True:
    time.sleep(10)
    caps = [e for e in ev if e.get("type") == "caption"]
    if len(caps) > seen:
        seen = len(caps)
        last_caption_at = time.time()
    el = time.time() - rec_started
    if int(el) % 40 < 11:
        print(f"  t+{int(el):>3}s  "
              f"in={sum(1 for c in caps if c['direction']=='incoming')}"
              f" out={sum(1 for c in caps if c['direction']=='outgoing')}", flush=True)
    if el > HARD_CAP:
        print(f"  [{TAG}] hard cap at {int(el)}s", flush=True)
        break
    if el > MIN_WINDOW and time.time() - last_caption_at > DRAIN_S:
        print(f"  [{TAG}] drained: no caption for {DRAIN_S}s", flush=True)
        break

if player and player.poll() is None:
    player.terminate()
time.sleep(20)          # let the cable finish playing what is queued
stream.stop()
stream.close()

audio = np.concatenate(frames) if frames else np.zeros((1, 2), dtype=np.float32)
sf.write(OUT / f"cable_{TAG}.wav", audio, 48000, subtype="PCM_16")
mono = audio.mean(axis=1)
print(f"[{TAG}] proof WAV {len(mono)/48000:.0f}s  rms "
      f"{20*np.log10(np.sqrt(np.mean(mono**2))+1e-12):.1f} dBFS", flush=True)

try:
    proc.stdin.write(json.dumps({"cmd": "stop"}) + chr(10))
    proc.stdin.flush()
except OSError:
    print(f"[{TAG}] worker had already exited on its own timer")
for _ in range(60):
    if any(e.get("state") == "stopped" for e in ev):
        break
    time.sleep(0.5)
try:
    proc.wait(timeout=30)
except Exception:  # noqa: BLE001
    proc.terminate()

RESULTS.mkdir(parents=True, exist_ok=True)
(RESULTS / f"e2e-{TAG}.json").write_text(
    json.dumps({"engine": ENGINE, "lang": LANG, "run": RUN,
                "duplex": DUPLEX, "ignore_status": IGNORE_STATUS,
                "events": ev}, ensure_ascii=False),
    encoding="utf-8")
caps = [e for e in ev if e.get("type") == "caption"]
print(f"[{TAG}] wrote e2e-{TAG}.json  events={len(ev)}  captions={len(caps)}  "
      f"final={any(e.get('state')=='stopped' for e in ev)}", flush=True)
