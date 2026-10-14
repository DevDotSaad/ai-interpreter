# Local worker — Phases 1 and 2

Everything runs on this machine. No API keys, no accounts, no network calls.

```
incoming   system audio (WASAPI loopback) -> Whisper -> Argos -> captions
                                                            \-> Piper -> your speakers
outgoing   your microphone                -> Whisper -> Argos -> Piper -> CABLE Input
                                                                         (the far end's mic)
```

Pick one with `--direction incoming|outgoing|both`. One Whisper model serves
both directions — the language is passed per utterance, so the second direction
costs no extra resident memory, which matters on a machine with 175–585 MB
free.

## Install

From a fresh clone, in this order.

**1. Create the environment and install torch first.** Order matters:
`argostranslate` depends on **torch** (stanza uses it to split sentences), and
if pip resolves torch from PyPI it fetches the Windows wheel that bundles CUDA
— about 2.5 GB. The CPU build is 124 MB and is all this stack needs, so install
it explicitly before anything can pull the other one in:

```bash
py -m venv .venv
.venv/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

**2. Install the rest:**

```bash
.venv/Scripts/python.exe -m pip install -r services/local-worker/requirements.txt
```

**3. Fetch the models, voices and sample clips** — free, local, once only:

```bash
.venv/Scripts/python.exe services/local-worker/setup_assets.py --langs fr
```

That downloads the Piper voices into `bench/voices/piper/`, installs the Argos
language packages, and generates the French sample clips used by `--selftest`.
Whisper downloads itself on first use. The script is idempotent.

**Keep the clone path short on Windows.** Installing into a deeply nested
directory fails with `[WinError 206] The filename or extension is too long`
partway through, leaving a half-installed environment — some of these packages
(onnxruntime especially) have very long internal paths. Either clone somewhere
short like `C:/dev/ai-interpreter`, or enable Windows long-path support.

## Run it

Check what the machine offers — audio devices and which language pairs are
installed, each with its measured status:

```bash
python services/local-worker/run_worker.py --devices
```

Run one file through the whole chain (no live audio needed):

```bash
python services/local-worker/run_worker.py --selftest services/local-worker/samples/fr_business.wav
```

End-to-end on one machine: the worker speaks French through the speakers, the
loopback captures it, and the pipeline captions and speaks it back in English.
This also exercises the echo gate, because the English reply is playing into
the same loopback it is listening to:

```bash
python services/local-worker/run_worker.py --demo "Bonjour, je m'appelle Marie."
```

Live, for a real call — runs until Ctrl+C:

```bash
python services/local-worker/run_worker.py --from fr --to en --glossary "AWS,Azure,BCE"
```

`--glossary` is worth setting whenever acronyms or product names will come up.
It does two separate jobs: it biases Whisper towards those words (measured to
turn "A double VOS" back into "AWS", and "BSU" back into "BCE" on a human
speaker), and it masks them so translation cannot mangle them.

Add `--no-speak` for captions only. Worth doing when the far end never pauses —
a video rather than a call — because the echo gate drops incoming audio for as
long as our own voice is playing, and a video does not stop talking while it
plays. `--no-mic` skips microphone capture, which Phase 1 only uses for a level
meter.

### Outgoing (Phase 2) — you speak, the far end hears French

```bash
python services/local-worker/run_worker.py --direction outgoing --out-from en --out-to fr --monitor
```

Set the call app's microphone to **CABLE Output**; that is where the translated
voice arrives. `--monitor` also plays it on your speakers so you can hear what
they are getting. Run one file through the same chain without talking:

```bash
python services/local-worker/run_worker.py --selftest-out services/local-worker/samples/en_meeting.wav
```

Or through the overlay, which exposes all of this as UI:

```bash
cd apps/desktop && npm install && npm start
```

It probes the machine on load, so the language menu shows the pairs actually
installed with their measured status — `Spanish → English` appears as
*(unavailable)* and refuses to start, with the reason. The header shows the
loopback device it will listen to.

## Output

One JSON object per line on stdout; logs go to stderr so the stream stays
parseable. This replaces the earlier project's 800 ms HTTP poll — that could not express
partial-versus-final and added up to 800 ms of pure lag to a 1–3 s budget.

```json
{"type":"status","state":"listening"}
{"type":"caption","direction":"incoming","source_lang":"fr","target_lang":"en",
 "source_text":"Le client a dit ...","translated_text":"The client said ...",
 "warnings":[],"audio_seconds":4.9,"timing_ms":{"stt":980,"translate":120,"tts":640}}
{"type":"mic_level","db":-42.1}
{"type":"error","component":"tts","message":"..."}
```

## Design notes

**The echo gate is mandatory, not a refinement.** We listen to the system-audio
loopback, which carries everything the speakers play — including the translated
voice this worker produces. Without the gate the app hears itself and loops.
Blocks are dropped by *capture timestamp* rather than processing time, because
transcription runs behind capture, and the gate holds 0.6 s past the end of
playback (Phase 0 measured leak arrival at 114–450 ms depending on the machine's
audio state).

**The cable is fed from a callback on one persistent stream**, opened at start
and fed silence between utterances (`tts.PersistentOut`). This is not
interchangeable with `sd.play()`: Phase 0 measured blocking writes slipping in
5 of 6 twenty-second runs at a 60 ms buffer, inserting silence so everything
after arrived late. PortAudio reported zero underflows throughout, so its own
flag cannot detect it. The cable also refuses Piper's 22.05 kHz in WASAPI
shared mode, so audio is resampled to 48 kHz on the way in.

**The microphone array cancels echo, which defeats a single-machine acoustic
test.** Playing our own English through the speakers and expecting the mic to
hear it does not work here: measured, Silero scored **0 of 312 frames** as
speech and Whisper transcribed nothing, because Windows' capture-side echo
cancellation is removing exactly that signal. This is the feature working
correctly — it is also what stops the far end hearing themselves — but it means
the outgoing direction can only be verified with a real voice, or by pointing
`--mic-device` at a digital source.

**Whisper invents sentences from near-silence, so nothing quiet reaches it.**
Left alone it produces fluent, plausible English out of room tone — "Oh my
god!", "I'm not going to tell you what I'm going to do." — which the outgoing
direction would then speak to the far end as French. Three defences, each
measured rather than guessed:

1. an utterance below `--mic-min-db` (default −45 dBFS) or below the VAD
   confidence floor never reaches Whisper at all;
2. Whisper's own `no_speech_prob` and `avg_logprob` discard what still comes
   back looking invented, the way the translator discards a repetition loop;
3. every caption carries the numbers that let it through, so a leak can be
   diagnosed from the log instead of guessed at.

|  | real speech | invented from room noise |
|---|---|---|
| `speech_prob` | 0.95–0.98 synthetic, **0.83** on real broadcast French | 0.53–0.59 |
| `avg_logprob` | −0.24…−0.34 synthetic, **−0.79** on real broadcast French | −1.06…−1.35 |

Defaults are 0.75 and −0.85, inside that gap. **Real speech sits closer to the
line than synthetic speech does**, so if genuine sentences get rejected, relax
`--min-logprob` / `--min-speech-prob`; the rejection event names the number
that was short. This is deliberately biased toward silence: a missed sentence
is recoverable, a sentence nobody said is not.

**Language pairs carry their measured status** (`interpreter/translate.py`).
`es→en` is refused outright with an explanation, because that package returns a
repeating loop for every input, including "Hola." Spanish is outgoing-only.
Hindi and `en→ar` are allowed but attach a warning to every caption.

**Numbers and names are protected differently** because they fail differently:
digits are repaired positionally after translation, names are masked before it.
See `interpreter/protect.py`, and `tests/test_protect.py` for the cases.

**Whisper's VAD stays on.** Without it, Phase 0 measured the model inventing
sentences from room noise and spending 1.2–1.7× real time doing it.

**Segmentation runs on Silero VAD, and judges silence on the capture clock.**
The clock matters more than the detector: `tick()` must be given the newest
*capture* timestamp while audio is still queued, because the wall clock counts
the processing backlog as silence and cuts mid-sentence — which costs more
transcription and deepens the backlog. That bug turned continuous French into a
stream of 0.4 s fragments. Silero replaced an energy floor for robustness, not
for boundaries: on pause-free audio it finds *fewer* long gaps than the floor
did, and utterances are cut at `MAX_UTTERANCE_S` on the quietest frame
available. See [../../bench/RESULTS-vad.md](../../bench/RESULTS-vad.md).

## Status

**Phase 1 is complete and verified on real human French**, live through the
overlay: two recordings off the loopback (France 24 news, BFM Business
economics), captured, transcribed, translated and captioned. Known limits:
long spoken digit strings are unreliable, and audio where the speaker never
pauses is cut at a 12 s ceiling rather than on sentence boundaries. Both are in
[../../docs/DEFERRED.md](../../docs/DEFERRED.md).

## Measured on the dev machine (2026-09-24)

End-to-end, live, through the speaker loopback (`--demo`):

```
far end speaks French  ->  "Bonjour, je m'appelle Marie. Comment allez-vous aujourd'hui ?"
caption                ->  "Hello, my name is Marie. How are you today?"   (spoken)
timing                 ->  STT 1740 ms · translate 156 ms · TTS 598 ms · 2497 ms total
echo gate              ->  28 blocks dropped while our own voice was playing
```

Warm per-utterance latency is **~1.8–2.8 s** from end of speech to spoken
translation, which sits at the top of the PRD's 1–3 s target (§13). Model
loading is paid once at startup: Whisper ~2.5 s, Piper ~3.2 s, Argos ~10–15 s
(stanza). The Argos warm-up is deliberately done during startup so the first
real sentence costs ~0.2 s instead of ~10 s.

## Known limitations

- **STT is now the weak link, not translation.** `base` mis-hears "AWS" in
  French as "A double VOS", and turned "0300 1234567" into "L0301,234,577".
  Digit repair cannot help there: it fixes what translation corrupts, not what
  Whisper mis-hears. `small` was tested and rejected — it runs at **RTF 1.3–1.6**
  on this CPU, slower than real time, and was no better on the business sentence.
- **The test audio is synthetic.** These clips are Piper's French voice, not a
  human. A synthesised voice spelling out "AWS" as French letters is a harder
  and slightly unrealistic input; real speech may transcribe better. Needs a
  real French speaker to confirm.
- **Loopback capture is post-volume.** With system volume at 18 %, the captured
  signal sits around −58 dBFS. Utterances are peak-normalised before STT to
  compensate, but if the user mutes their speakers there is nothing to capture
  at all.
- **The microphone is captured but not transcribed.** That is Phase 2.

## If Electron fails to start

`npm install` can exit 0 while the Electron binary download silently fails,
leaving `node_modules/electron/dist` almost empty and no `path.txt`; the app
then dies with "Electron failed to install correctly". Either re-run
`node node_modules/electron/install.js`, or drop a matching Electron
distribution into `node_modules/electron/dist` and write `electron.exe` into
`node_modules/electron/path.txt`.
