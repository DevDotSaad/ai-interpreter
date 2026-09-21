"""Phase 0 / step 2a - generate the test speech clip.

Phase 0 only needs *some* known speech to push through the cable. Rather than
downloading a canned MP3 from the internet, this uses the SAPI voices that ship
with Windows (System.Speech). That keeps Phase 0 free of any API key, any
account, and any third-party download - which matters because Phase 0 is
supposed to de-risk audio routing, not provider setup.

The phrase is deliberately distinctive so that when we later ask "did the mic
re-capture this?", a transcript match is unambiguous rather than a guess.

Usage:
    python make_test_audio.py                       # default phrase -> test_tone.wav
    python make_test_audio.py --text "hello there"  # custom phrase
    python make_test_audio.py --list-voices
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent

# Distinctive, easy for any STT to get right, and impossible to confuse with
# background chatter when we check whether the echo loop re-transcribed it.
DEFAULT_TEXT = (
    "The quick brown fox jumps over the lazy dog. "
    "Phase zero echo test, marker seven seven seven."
)

PS_LIST_VOICES = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | ForEach-Object {
    $i = $_.VoiceInfo
    "{0}  |  {1}  |  {2}" -f $i.Name, $i.Culture, $i.Gender
}
$s.Dispose()
"""

PS_SYNTH = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
{voice_line}
$s.Rate = {rate}
$s.SetOutputToWaveFile("{out}")
$s.Speak(@'
{text}
'@)
$s.Dispose()
"""


def run_ps(script: str) -> str:
    """Run a PowerShell snippet and return stdout, raising on failure."""
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"PowerShell failed:\n{proc.stderr.strip()}")
    return proc.stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default=DEFAULT_TEXT)
    ap.add_argument("--out", default=str(HERE / "test_tone.wav"))
    ap.add_argument("--voice", default=None, help="SAPI voice name (see --list-voices)")
    ap.add_argument("--rate", type=int, default=0, help="SAPI rate, -10..10")
    ap.add_argument("--list-voices", action="store_true")
    args = ap.parse_args()

    if args.list_voices:
        print(run_ps(PS_LIST_VOICES).strip() or "(no SAPI voices installed)")
        return 0

    out = pathlib.Path(args.out).resolve()
    voice_line = f'$s.SelectVoice("{args.voice}")' if args.voice else ""
    script = PS_SYNTH.format(
        voice_line=voice_line,
        rate=args.rate,
        out=str(out).replace("\\", "\\\\"),
        text=args.text,
    )
    run_ps(script)

    if not out.exists() or out.stat().st_size < 1024:
        print(f"FAILED - {out} was not written (or is empty).", file=sys.stderr)
        return 1

    print(f"OK  wrote {out}  ({out.stat().st_size:,} bytes)")
    print(f"    text: {args.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
