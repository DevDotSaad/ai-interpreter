"""Score the step-4 end-to-end runs, both engines, five languages.

Same four numbers as the multi-language work, and each still says what it
measures:

  sentences on the cable /20  what an INDEPENDENT transcription of the recorded
                              CABLE Output finds - not what the pipeline thinks
                              it sent. The only number a far-end listener would
                              agree with, and the one the >=18/20 bar is about.
  echo captions               incoming captions that are really our own English
                              coming back. Headphones mode, so this should be
                              zero; anything else means the incoming path is
                              hearing our outgoing voice.
  latency median              outgoing pipeline time plus the wait already
                              queued on the cable, in ms.
  word accuracy               how much of the known far-end script the
                              transcriber recovered, word for word. Machine
                              scoring only. It says nothing about whether a
                              native speaker would accept the translation, and
                              for Hindi it is known to be measuring the wrong
                              thing: Whisper writes Hindi in Perso-Arabic, so
                              the words can be right and the characters wrong.

Spanish on Argos is outgoing-only by design - es->en is refused as broken - so
its incoming columns are blank rather than zero. On Opus-MT it runs duplex,
which is the point of the comparison.

    python e2e_score.py
"""

from __future__ import annotations

import difflib
import json
import pathlib
import re
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "test-output"
RESULTS = HERE / "results-mt-expansion"

# "default" is the shipping configuration: no engine override, so the
# worker routes through PAIR_ENGINE as an installed copy would.
ENGINES = ("default", "opusmt", "argos")
LANGS = ("fr", "es", "de", "pt", "ar", "hi", "ur")
RUNS = ("1", "2", "3", "4")   # Spanish got a second pair after the es->en fix

WORD = re.compile(r"[^\W_]+", re.UNICODE)


def words(t: str) -> list[str]:
    return WORD.findall((t or "").lower())


def accuracy(ref: list[str], hyp: list[str]) -> float:
    if not ref:
        return 0.0
    sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    return sum(b.size for b in sm.get_matching_blocks()) / len(ref) * 100


def findable(sentence: str, haystack: str) -> bool:
    core = sentence.lower().strip(" .!?؟،")
    if len(core) < 4:
        return False
    if core[:24] in haystack:
        return True
    m = difflib.SequenceMatcher(None, core, haystack, autojunk=False)
    return m.find_longest_match().size >= max(12, len(core) * 0.6)


_model = None


def transcribe(wav: pathlib.Path, lang: str):
    global _model
    if not wav.exists():
        return None
    from faster_whisper import WhisperModel

    if _model is None:
        _model = WhisperModel("base", device="cpu", compute_type="int8")
    segs, _ = _model.transcribe(str(wav), beam_size=5, language=lang)
    return " ".join(s.text for s in segs).lower()


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="",
                    help="comma list of tags to score, e.g. default-es3. "
                         "Everything else is kept from the existing file - "
                         "re-transcribing 20+ recordings to add one row is "
                         "half an hour of Whisper for no new information.")
    args = ap.parse_args()
    only = {t.strip() for t in args.only.split(",") if t.strip()}

    english = json.loads(
        (OUT / "our_side_english.json").read_text(encoding="utf-8")
    )["script"]
    english_words = {w for s in english for w in words(s) if len(w) > 3}

    rows = []
    for engine in ENGINES:
        for lang in LANGS:
            script = json.loads(
                (OUT / f"farend_{lang}.json").read_text(encoding="utf-8")
            )["script"]
            ref_words = [w for s in script for w in words(s)]
            for run in RUNS:
                tag = f"{engine}-{lang}{run}"
                if only and tag not in only:
                    continue
                jf = RESULTS / f"e2e-{tag}.json"
                if not jf.exists():
                    continue
                doc = json.loads(jf.read_text(encoding="utf-8"))
                if doc.get("failed"):
                    rows.append(dict(engine=engine, lang=lang, run=run,
                                     failed=doc["failed"]))
                    print(f"  {tag:16} FAILED {doc['failed']}")
                    continue
                ev = doc["events"]
                duplex = doc.get("duplex", True)

                caps = [e for e in ev if e.get("type") == "caption"]
                inc = [c for c in caps if c.get("direction") == "incoming"]
                outg = [c for c in caps if c.get("direction") == "outgoing"]
                stopped = next((e for e in ev if e.get("state") == "stopped"), {})

                echo = 0
                for c in inc:
                    w = set(words(c.get("source_text", "")))
                    if w and len(w & english_words) / max(1, len(w)) > 0.5:
                        echo += 1

                lat = [c["timing_ms"]["total_after_speech"]
                       + int(c.get("queued_s", 0) * 1000)
                       for c in outg if "timing_ms" in c]

                hyp_words = [w for c in inc for w in words(c.get("source_text", ""))]
                acc = accuracy(ref_words, hyp_words) if duplex else None

                on_cable = transcribe(OUT / f"cable_{tag}.wav", lang)
                sent = [c.get("translated_text", "") for c in outg]
                hits = sum(1 for s in sent if on_cable and findable(s, on_cable))

                refusals = sum(1 for e in ev if e.get("type") == "unsupported"
                               or e.get("state") == "unsupported")
                rows.append(dict(engine=engine, lang=lang, run=run,
                                 inc=len(inc), out=len(outg), cable=hits,
                                 echo=echo,
                                 lat=round(statistics.median(lat)) if lat else None,
                                 acc=round(acc, 1) if acc is not None else None,
                                 duplex=duplex, refusals=refusals,
                                 overflow=stopped.get("overflow_blocks", "?")))

    print()
    print(f"{'engine':9}{'pair':9}{'run':>4}{'in':>5}{'out':>5}{'cable/20':>10}"
          f"{'echo':>6}{'lat ms':>8}{'word acc':>10}")
    for r in rows:
        if r.get("failed"):
            print(f"{r['engine']:9}{r['lang']:9}{r['run']:>4}   FAILED {r['failed'][:40]}")
            continue
        acc = f"{r['acc']:8.1f}%" if r["acc"] is not None else "        -"
        pair = r["lang"] + ("<->en" if r["duplex"] else "  ->en")
        print(f"{r['engine']:9}{pair:9}{r['run']:>4}"
              f"{(r['inc'] if r['duplex'] else '-'):>5}{r['out']:>5}"
              f"{r['cable']:>10}{r['echo']:>6}{str(r['lat']):>8}{acc:>10}")

    dest = RESULTS / "e2e-scores.json"
    if only and dest.exists():
        # Keep rows this invocation did not re-score. Re-transcribing twenty
        # recordings to add one is half an hour of Whisper for no new fact.
        prev = json.loads(dest.read_text(encoding="utf-8"))
        fresh = {(r["engine"], r["lang"], r["run"]) for r in rows}
        rows = [r for r in prev
                if (r["engine"], r["lang"], r["run"]) not in fresh] + rows
    dest.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {dest} ({len(rows)} runs)")


if __name__ == "__main__":
    main()
