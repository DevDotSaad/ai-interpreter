# Local worker — Phase 1

Everything runs on this machine. No API keys, no accounts, no network calls.

```
system audio (WASAPI loopback)  ->  Whisper  ->  Argos  ->  captions
                                                      \->  Piper -> your speakers
microphone                      ->  level only (transcribing it is Phase 2)
```

## Install

```bash
phase0/.venv/Scripts/python.exe -m pip install -r services/local-worker/requirements.txt
```

One wrinkle worth knowing: `argostranslate` pulls in **torch** (stanza uses it
to split sentences). The default PyPI wheel for Windows bundles CUDA and is
~2.5 GB; the CPU-only build is a fraction of that and is all this stack needs:

```bash
phase0/.venv/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Piper voices are expected in `bench/voices/piper/`. Language packages for Argos
are installed through `argostranslate.package` (see `bench/` for the script
used).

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

Live, for a real call:

```bash
python services/local-worker/run_worker.py --seconds 120
```

Or through the overlay: `cd apps/desktop && npm install && npm start`.

## Output

One JSON object per line on stdout; logs go to stderr so the stream stays
parseable. This replaces SalesCoach's 800 ms HTTP poll — that could not express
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

**Language pairs carry their measured status** (`interpreter/translate.py`).
`es→en` is refused outright with an explanation, because that package returns a
repeating loop for every input, including "Hola." Spanish is outgoing-only.
Hindi and `en→ar` are allowed but attach a warning to every caption.

**Numbers and names are protected differently** because they fail differently:
digits are repaired positionally after translation, names are masked before it.
See `interpreter/protect.py`, and `tests/test_protect.py` for the cases.

**Whisper's VAD stays on.** Without it, Phase 0 measured the model inventing
sentences from room noise and spending 1.2–1.7× real time doing it.
