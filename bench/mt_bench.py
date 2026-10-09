"""Translation benchmark for the language-expansion decision (step 2).

Scores every candidate translator on the same held-out sentences, in both
directions, for eight languages, and records what each one costs: latency per
sentence on this CPU and size on disk.

WHY FLORES AND NOT A CONVERSATIONAL SET. chrF and BLEU need references, and a
reference I wrote myself would quietly reward whichever model phrases things the
way I do. FLORES-200 devtest is professionally translated, covers all nine
languages here including Urdu with the same sentences, and is held out of the
training data of the models under test - which Tatoeba and OpenSubtitles, the
obvious conversational corpora, are not: they are inside OPUS, which is what
Opus-MT and Argos are trained on, so scoring on them would hand those two a
score they have not earned. The cost of that choice is register: FLORES is
written prose, not speech. Latency and robustness on real call sentences are
measured separately by mt_convo.py, which needs no references.

WHAT IS COMPARED. 40 sentences per direction, taken at a stride of 25 through
the 1012-sentence devtest file (indices 0, 25, 50 ... 975) so they come from ~40
different source documents rather than two or three. The same 40 for every
engine and every language, because FLORES is sentence-aligned across all of
them.

Latency is wall clock per sentence with the model already resident and warm, one
sentence at a time - which is how the live pipeline calls a translator, so
batching would flatter the numbers in a way the product can never cash in. The
first sentence is translated and discarded before timing starts.

Engines are run one at a time, in their own process, because this machine has
7.6 GB of RAM and the larger candidates do not fit alongside each other.
Results are written per engine, so a run that dies does not lose the rest.

Usage:
    python mt_bench.py --engine opusmt
    python mt_bench.py --engine argos --langs fr,es
    python mt_bench.py --engine nllb --max-sentences 10
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import pathlib
import statistics
import sys
import time

HERE = pathlib.Path(__file__).parent
CACHE = HERE.parent / ".mtcache"
RESULTS = HERE / "results-mt-expansion"

# FLORES-200 devtest, extracted from the official tarball.
FLORES_DEFAULT = pathlib.Path(
    os.environ.get("FLORES_DIR", "")
) if os.environ.get("FLORES_DIR") else None

# our code -> FLORES-200 code
FLORES_CODE = {
    "en": "eng_Latn",
    "fr": "fra_Latn",
    "es": "spa_Latn",
    "ar": "arb_Arab",
    "hi": "hin_Deva",
    "ur": "urd_Arab",
    "de": "deu_Latn",
    "pt": "por_Latn",
    "zh": "zho_Hans",
}
LANGS = ["fr", "es", "ar", "hi", "ur", "de", "pt", "zh"]

STRIDE = 25
N_SENTENCES = 40
INDICES = [i * STRIDE for i in range(N_SENTENCES)]

# how many CPU threads to give the translator: leave one for the OS, same rule
# the live worker uses
THREADS = max(1, (os.cpu_count() or 2) - 1)


# ----------------------------------------------------------------------------
# test data


def flores_dir() -> pathlib.Path:
    env = os.environ.get("FLORES_DIR")
    if env and pathlib.Path(env).exists():
        return pathlib.Path(env)
    raise SystemExit(
        "set FLORES_DIR to the directory holding the .devtest files "
        "(flores200_dataset/devtest)"
    )


def sentences(code: str) -> list[str]:
    path = flores_dir() / f"{FLORES_CODE[code]}.devtest"
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) != 1012:
        raise SystemExit(f"{path.name}: expected 1012 lines, found {len(lines)}")
    return [lines[i] for i in INDICES]


def directions(langs: list[str]) -> list[tuple[str, str]]:
    out = []
    for l in langs:
        out.append(("en", l))
        out.append((l, "en"))
    return out


# ----------------------------------------------------------------------------
# scoring


def score(hyps: list[str], refs: list[str], tgt: str) -> dict:
    from sacrebleu.metrics import BLEU, CHRF

    # chrF2: character 6-grams, beta 2, no word n-grams. Script-agnostic, which
    # is why it is the primary number here - BLEU's default tokeniser has no
    # idea what to do with Devanagari or Perso-Arabic.
    chrf = CHRF(word_order=0)
    tok = "zh" if tgt == "zh" else "13a"
    bleu = BLEU(tokenize=tok)
    return {
        "chrf2": round(chrf.corpus_score(hyps, [refs]).score, 2),
        "bleu": round(bleu.corpus_score(hyps, [refs]).score, 2),
        "bleu_tokenize": tok,
    }


def dir_size(path: pathlib.Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


# ----------------------------------------------------------------------------
# engines


class Engine:
    name = "?"
    licence = "?"

    def covers(self, src: str, tgt: str) -> bool:
        return True

    def load(self, src: str, tgt: str) -> None:
        pass

    def unload(self) -> None:
        pass

    def size(self, src: str, tgt: str) -> int:
        return 0

    def translate(self, text: str, src: str, tgt: str) -> str:
        raise NotImplementedError


class Argos(Engine):
    """The current default. Already installed for ar/es/fr/hi/ur; de/pt/zh are
    downloaded on demand from the Argos index."""

    name = "argos"
    licence = "MIT or CC0 (engine); models carry no licence file"

    def __init__(self) -> None:
        import argostranslate.package
        import argostranslate.translate

        self.pkg = argostranslate.package
        self.at = argostranslate.translate
        self._installed = {
            (p.from_code, p.to_code) for p in self.pkg.get_installed_packages()
        }

    def _ensure(self, src: str, tgt: str) -> bool:
        if (src, tgt) in self._installed:
            return True
        try:
            self.pkg.update_package_index()
            avail = self.pkg.get_available_packages()
            match = next(
                (p for p in avail if p.from_code == src and p.to_code == tgt), None
            )
            if match is None:
                return False
            print(f"    downloading argos {src}->{tgt} ...", flush=True)
            self.pkg.install_from_path(match.download())
            self._installed.add((src, tgt))
            return True
        except Exception as e:  # noqa: BLE001
            print(f"    argos {src}->{tgt} unavailable: {type(e).__name__}: {e}")
            return False

    def covers(self, src: str, tgt: str) -> bool:
        return self._ensure(src, tgt)

    def size(self, src: str, tgt: str) -> int:
        root = pathlib.Path.home() / ".local/share/argos-translate/packages"
        for meta in root.glob("*/metadata.json"):
            d = json.loads(meta.read_text(encoding="utf-8"))
            if d.get("from_code") == src and d.get("to_code") == tgt:
                return dir_size(meta.parent)
        return 0

    def translate(self, text: str, src: str, tgt: str) -> str:
        return self.at.translate(text, src, tgt)


class CT2(Engine):
    """Anything we run through CTranslate2 int8 on CPU.

    beam_size=1 for every CT2 engine. That is the setting a real-time caller can
    afford, and holding it constant is the only way the latency column means
    anything across models.
    """

    beam_size = 1
    max_decoding_length = 256

    def __init__(self) -> None:
        self.tr = None
        self.tok = None
        self._loaded_for = None

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        raise NotImplementedError

    def hf_id(self, src: str, tgt: str) -> str:
        raise NotImplementedError

    # Some candidates cannot be converted here at all. Converting loads the
    # model in fp32 first - 1.9 GB for M2M-100, 2.4 GB for NLLB, ~12 GB for
    # MADLAD-3b - and this machine has 7.6 GB total with the desktop using most
    # of it, so the converter died on a 16 MB allocation. Where a public int8
    # conversion exists it is downloaded instead. That is fine for a benchmark;
    # anything we actually shipped would be converted from the official weights
    # ourselves rather than trusted from a third-party re-upload.
    ct2_repo: str | None = None

    def _convert(self, src: str, tgt: str) -> pathlib.Path:
        out = self.model_dir(src, tgt)
        if (out / "model.bin").exists():
            return out
        hf = self.hf_id(src, tgt)
        out.parent.mkdir(parents=True, exist_ok=True)

        if self.ct2_repo:
            print(f"    downloading pre-converted {self.ct2_repo} ...", flush=True)
            from huggingface_hub import snapshot_download

            snapshot_download(self.ct2_repo, local_dir=str(out))
        else:
            print(f"    converting {hf} -> int8 ...", flush=True)
            from ctranslate2.converters import TransformersConverter

            TransformersConverter(hf, copy_files=[]).convert(
                str(out), quantization="int8", force=True
            )

        # The tokeniser comes from the original repo either way: it is a few MB
        # of sentencepiece, nothing like the model, and it is the authoritative
        # one for the vocabulary the model was trained with.
        if not (out / "tok").exists():
            from transformers import AutoTokenizer

            AutoTokenizer.from_pretrained(hf).save_pretrained(str(out / "tok"))
        return out

    def load(self, src: str, tgt: str) -> None:
        key = self._key(src, tgt)
        if self._loaded_for == key:
            return
        self.unload()
        import ctranslate2
        from transformers import AutoTokenizer

        d = self._convert(src, tgt)
        self.tok = AutoTokenizer.from_pretrained(str(d / "tok"))
        self.tr = ctranslate2.Translator(
            str(d), device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=THREADS,
        )
        self._loaded_for = key

    def _key(self, src: str, tgt: str):
        return (src, tgt)

    def unload(self) -> None:
        self.tr = None
        self.tok = None
        self._loaded_for = None
        gc.collect()

    def size(self, src: str, tgt: str) -> int:
        d = self.model_dir(src, tgt)
        return dir_size(d / "model.bin") or dir_size(d)

    def _source_tokens(self, text: str, src: str, tgt: str) -> list[str]:
        return self.tok.convert_ids_to_tokens(self.tok.encode(text))

    def _target_prefix(self, src: str, tgt: str):
        return None

    def translate(self, text: str, src: str, tgt: str) -> str:
        toks = self._source_tokens(text, src, tgt)
        prefix = self._target_prefix(src, tgt)
        res = self.tr.translate_batch(
            [toks],
            target_prefix=[prefix] if prefix else None,
            beam_size=self.beam_size,
            max_decoding_length=self.max_decoding_length,
        )
        hyp = res[0].hypotheses[0]
        if prefix:
            hyp = hyp[len(prefix):]
        return self.tok.decode(
            self.tok.convert_tokens_to_ids(hyp), skip_special_tokens=True
        )


class OpusMT(CT2):
    """One small model per direction. Apache-2.0 except en-de, en-pt and zh-en,
    which are CC-BY-4.0 - still fine to ship, with attribution."""

    name = "opusmt"
    licence = "Apache-2.0 / CC-BY-4.0 per pair"

    # pairs with no dedicated model need a specific one
    SPECIAL = {
        ("en", "pt"): "Helsinki-NLP/opus-mt-tc-big-en-pt",
        ("pt", "en"): "Helsinki-NLP/opus-mt-ROMANCE-en",
    }
    # tc-big-en-pt is multi-target and requires a language token
    PREFIX_TOKEN = {("en", "pt"): ">>por<<"}

    def hf_id(self, src: str, tgt: str) -> str:
        if (src, tgt) in self.SPECIAL:
            return self.SPECIAL[(src, tgt)]
        return f"Helsinki-NLP/opus-mt-{src}-{tgt}"

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        return CACHE / "opusmt" / f"{src}-{tgt}"

    def _source_tokens(self, text: str, src: str, tgt: str) -> list[str]:
        token = self.PREFIX_TOKEN.get((src, tgt))
        if token:
            text = f"{token} {text}"
        return self.tok.convert_ids_to_tokens(self.tok.encode(text))


class M2M100(CT2):
    name = "m2m100_418m"
    licence = "MIT"
    ct2_repo = "jncraton/m2m100_418M-ct2-int8"

    def hf_id(self, src: str, tgt: str) -> str:
        return "facebook/m2m100_418M"

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        return CACHE / "m2m100_418m"

    def _key(self, src: str, tgt: str):
        return "single"

    def _source_tokens(self, text: str, src: str, tgt: str) -> list[str]:
        self.tok.src_lang = src
        return self.tok.convert_ids_to_tokens(self.tok.encode(text))

    def _target_prefix(self, src: str, tgt: str):
        return [self.tok.lang_code_to_token[tgt]]


class NLLB(CT2):
    """CC-BY-NC-4.0. Quality ceiling only - never ships."""

    name = "nllb200_600m_distilled"
    licence = "CC-BY-NC-4.0 (NON-COMMERCIAL, ceiling only)"
    ct2_repo = "JustFrederik/nllb-200-distilled-600M-ct2-int8"

    def hf_id(self, src: str, tgt: str) -> str:
        return "facebook/nllb-200-distilled-600M"

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        return CACHE / "nllb200_600m"

    def _key(self, src: str, tgt: str):
        return "single"

    def _source_tokens(self, text: str, src: str, tgt: str) -> list[str]:
        self.tok.src_lang = FLORES_CODE[src]
        return self.tok.convert_ids_to_tokens(self.tok.encode(text))

    def _target_prefix(self, src: str, tgt: str):
        return [FLORES_CODE[tgt]]


class Madlad(CT2):
    """Apache-2.0 but 3B parameters. Expected to be disqualified by this
    machine's 7.6 GB of RAM rather than by quality; measured to find out."""

    name = "madlad400_3b"
    licence = "Apache-2.0"
    ct2_repo = "SoybeanMilk/madlad400-3b-mt-ct2-int8_float16"

    def hf_id(self, src: str, tgt: str) -> str:
        return "google/madlad400-3b-mt"

    def model_dir(self, src: str, tgt: str) -> pathlib.Path:
        return CACHE / "madlad400_3b"

    def _key(self, src: str, tgt: str):
        return "single"

    def _source_tokens(self, text: str, src: str, tgt: str) -> list[str]:
        return self.tok.convert_ids_to_tokens(self.tok.encode(f"<2{tgt}> {text}"))


ENGINES = {
    "argos": Argos,
    "opusmt": OpusMT,
    "m2m100": M2M100,
    "nllb": NLLB,
    "madlad": Madlad,
}


# ----------------------------------------------------------------------------
# the run


def run_direction(eng: Engine, src: str, tgt: str, limit: int) -> dict:
    srcs = sentences(src)[:limit]
    refs = sentences(tgt)[:limit]

    eng.load(src, tgt)

    # warm: first sentence translated and thrown away, so model load and any
    # lazy allocation stay out of the timings
    eng.translate(srcs[0], src, tgt)

    hyps, times = [], []
    for s in srcs:
        t0 = time.perf_counter()
        out = eng.translate(s, src, tgt)
        times.append((time.perf_counter() - t0) * 1000)
        hyps.append(out)

    row = {
        "pair": f"{src}->{tgt}",
        "n": len(srcs),
        "ms_median": round(statistics.median(times)),
        "ms_mean": round(statistics.fmean(times)),
        "ms_p95": round(sorted(times)[max(0, int(len(times) * 0.95) - 1)]),
        "size_mb": round(eng.size(src, tgt) / 2**20, 1),
        **score(hyps, refs, tgt),
    }
    row["samples"] = [
        {"src": srcs[i], "hyp": hyps[i], "ref": refs[i]} for i in (0, 1, 2)
    ]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True, choices=sorted(ENGINES))
    ap.add_argument("--langs", default=",".join(LANGS))
    ap.add_argument(
        "--pairs",
        help="explicit directions, e.g. en-fr,fr-en. Overrides --langs. Exists "
             "because Argos never frees a model it has loaded, so on a 7.6 GB "
             "machine it has to be driven one direction per process.",
    )
    ap.add_argument("--max-sentences", type=int, default=N_SENTENCES)
    args = ap.parse_args()

    if args.pairs:
        todo = [tuple(p.strip().split("-")) for p in args.pairs.split(",") if p.strip()]
    else:
        todo = directions([l.strip() for l in args.langs.split(",") if l.strip()])

    eng = ENGINES[args.engine]()
    RESULTS.mkdir(parents=True, exist_ok=True)
    dest = RESULTS / f"{eng.name}.json"

    # merge into whatever a previous process already measured, so a
    # one-direction-per-process run builds up one complete file
    out = {
        "engine": eng.name,
        "licence": eng.licence,
        "threads": THREADS,
        "beam_size": getattr(eng, "beam_size", "library default"),
        "sentences": args.max_sentences,
        "test_set": f"FLORES-200 devtest, stride {STRIDE} from index 0",
        "rows": [],
        "skipped": [],
    }
    if dest.exists():
        try:
            prev = json.loads(dest.read_text(encoding="utf-8"))
            keep = {f"{s}->{t}" for s, t in todo}
            out["rows"] = [r for r in prev.get("rows", []) if r["pair"] not in keep]
            out["skipped"] = [
                s for s in prev.get("skipped", []) if s["pair"] not in keep
            ]
        except Exception:  # noqa: BLE001
            pass

    for src, tgt in todo:
        label = f"{src}->{tgt}"
        if not eng.covers(src, tgt):
            print(f"  {label:9} SKIPPED (no model)")
            out["skipped"].append({"pair": label, "why": "no model available"})
            continue
        try:
            row = run_direction(eng, src, tgt, args.max_sentences)
        except Exception as e:  # noqa: BLE001
            print(f"  {label:9} FAILED {type(e).__name__}: {e}")
            out["skipped"].append(
                {"pair": label, "why": f"{type(e).__name__}: {e}"}
            )
            dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
            continue
        print(
            f"  {label:9} chrF2 {row['chrf2']:5.2f}  BLEU {row['bleu']:5.2f}  "
            f"{row['ms_median']:5d} ms  {row['size_mb']:7.1f} MB",
            flush=True,
        )
        out["rows"].append(row)
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")

    eng.unload()
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nwrote {dest}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
