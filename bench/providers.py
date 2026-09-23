"""Translation providers behind one interface, so the same benchmark can score
any of them. Local Ollama and Google Gemini today; OpenAI/Azure drop in the
same way.

Keys are read from .env at the repo root and never printed.
"""

from __future__ import annotations

import json
import os
import pathlib
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent
OLLAMA = "http://127.0.0.1:11434"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Free-tier keys are rate limited per minute, and a benchmark fires requests
# far faster than a conversation would. Pace them so 429s do not distort the
# results (a retried call still reports only its own successful attempt's
# latency, but pacing avoids burning the quota to get there).
MIN_INTERVAL_S = 4.0
_last_call = [0.0]

# Which thinking-control field each model accepts, learned on first use.
# Without this, a model that rejects thinkingBudget costs two requests on every
# call (one 400, one success) - which burns a 20/day quota twice as fast.
_THINK_CFG: dict[str, dict | None] = {}


def _pace():
    wait = MIN_INTERVAL_S - (time.perf_counter() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.perf_counter()


def load_env() -> dict:
    """Parse .env (KEY=value, # comments). Values are never logged."""
    env = {}
    path = REPO / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _post(url: str, payload: dict, timeout: float, headers: dict | None = None):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


# --------------------------------------------------------------------- ollama

def ollama_translate(model: str, system: str, user: str, timeout: float = 180.0) -> dict:
    messages = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": user}]
    payload = {"model": model, "messages": messages, "stream": True,
               "options": {"temperature": 0, "top_p": 1, "num_predict": 300,
                           "stop": ["\n\n"]}}
    out, ttft, t0 = [], None, time.perf_counter()
    with _post(f"{OLLAMA}/api/chat", payload, timeout) as resp:
        for line in resp:
            if not line.strip():
                continue
            msg = json.loads(line)
            piece = msg.get("message", {}).get("content", "")
            if piece and ttft is None:
                ttft = time.perf_counter() - t0
            out.append(piece)
    return {"text": "".join(out), "ttft_s": ttft, "total_s": time.perf_counter() - t0,
            "blocked": None}


# --------------------------------------------------------------------- gemini

def gemini_list_models(api_key: str, timeout: float = 30.0) -> list[dict]:
    req = urllib.request.Request(f"{GEMINI_BASE}/models?key={api_key}&pageSize=200")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    return [m for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]


def gemini_translate(model: str, system: str, user: str, api_key: str,
                     timeout: float = 120.0, no_thinking: bool = True) -> dict:
    """Streamed generateContent. Returns text, timings, and any block reason.

    no_thinking: Gemini models reason before answering by default, which costs
    tokens and time - the same trap Qwen3 fell into locally. The field to turn
    it off differs by generation, so try in order:
        thinkingBudget: 0        (accepted by e.g. gemini-3.6-flash)
        thinkingLevel: MINIMAL   (3.x enum; "off"/"NONE" are not valid values)
        no thinking config       (last resort - thinking stays ON)
    Verified by usageMetadata.thoughtsTokenCount dropping to 0.
    """
    payload = {
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0, "topP": 1, "maxOutputTokens": 512},
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    if no_thinking:
        payload["generationConfig"]["thinkingConfig"] = _THINK_CFG.get(
            model, {"thinkingBudget": 0}) or {}
        if not payload["generationConfig"]["thinkingConfig"]:
            payload["generationConfig"].pop("thinkingConfig")

    url = f"{GEMINI_BASE}/models/{model}:streamGenerateContent?alt=sse&key={api_key}"
    # Retry transient provider failures with backoff. 503 "high demand" showed up
    # partway through a benchmark run; PRD s27 requires this in the product too,
    # so the benchmark should not fall over where the product would recover.
    RETRYABLE = {429, 500, 502, 503, 504}
    delays = [1, 2, 4, 8]
    attempt = 0
    while True:
        attempt += 1
        _pace()
        out, ttft, t0, blocked = [], None, time.perf_counter(), None
        try:
            with _post(url, payload, timeout) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    chunk = json.loads(line[5:].strip())
                    if chunk.get("promptFeedback", {}).get("blockReason"):
                        blocked = chunk["promptFeedback"]["blockReason"]
                    for cand in chunk.get("candidates", []):
                        if cand.get("finishReason") in ("SAFETY", "RECITATION", "PROHIBITED_CONTENT"):
                            blocked = cand["finishReason"]
                        for part in cand.get("content", {}).get("parts", []):
                            piece = part.get("text", "")
                            if piece and ttft is None:
                                ttft = time.perf_counter() - t0
                            out.append(piece)
            _THINK_CFG[model] = payload["generationConfig"].get("thinkingConfig")
            return {"text": "".join(out), "ttft_s": ttft,
                    "total_s": time.perf_counter() - t0, "blocked": blocked}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            # Step down the thinking-control chain rather than giving up on a
            # 400: budget -> level -> none. The error does not always name the
            # offending field, so this is driven by what is currently set.
            cfg = payload["generationConfig"].get("thinkingConfig")
            if e.code == 400 and cfg is not None:
                if "thinkingBudget" in cfg:
                    payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
                else:
                    payload["generationConfig"].pop("thinkingConfig", None)
                continue
            if e.code in RETRYABLE and attempt <= len(delays):
                # Honour the server's own retryDelay when it gives one (429
                # quota errors ask for ~45s); our short backoff would just burn
                # more quota against a window that has not reopened yet.
                wait = delays[attempt - 1]
                try:
                    for d in json.loads(body).get("error", {}).get("details", []):
                        rd = d.get("retryDelay", "")
                        if rd.endswith("s"):
                            wait = max(wait, min(float(rd[:-1]) + 2, 90))
                except Exception:
                    pass
                print(f"    (provider returned {e.code}; retrying in {wait:.0f}s)", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"Gemini HTTP {e.code}: {body[:300]}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt <= len(delays):
                wait = delays[attempt - 1]
                print(f"    (network error {e}; retrying in {wait}s)", flush=True)
                time.sleep(wait)
                continue
            raise


# ------------------------------------------------------- argos / libretranslate

def argos_translate(text: str, src_code: str, tgt_code: str) -> dict:
    """Argos Translate - the engine LibreTranslate wraps, same models.

    Run directly rather than through a LibreTranslate server: identical output,
    and libretranslate.com now requires an API key while the public mirrors are
    down. This is what a self-hosted instance would produce.

    Note what an NMT engine cannot do, by construction: there is no system
    prompt, so no instruction to preserve names or keep output clean - and
    equally, no instruction for conversation text to hijack.
    """
    import argostranslate.translate as at
    t0 = time.perf_counter()
    out = at.translate(text, src_code, tgt_code)
    return {"text": out, "ttft_s": None, "total_s": time.perf_counter() - t0,
            "blocked": None}


def translate(provider: str, model: str, system: str, user: str, api_key: str = "") -> dict:
    if provider == "ollama":
        return ollama_translate(model, system, user)
    if provider == "gemini":
        return gemini_translate(model, system, user, api_key)
    raise ValueError(f"unknown provider {provider!r}")
