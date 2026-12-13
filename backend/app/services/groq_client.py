"""Minimal Groq (OpenAI-compatible) chat client (shared with the benchmark harness).

* Records prompt / completion / reasoning tokens and the HTTP latency of every call.
* A per-model sliding-window token limiter keeps us under Groq's tokens-per-minute cap; time spent waiting in
  our own limiter is recorded separately as `queue_seconds` and is NOT counted as system latency.
* 429 responses are retried after the server's retry-after.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections import deque
from dataclasses import dataclass

import httpx

GROQ_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1") + "/chat/completions"
TPM_LIMIT = int(os.getenv("GROQ_TPM_LIMIT", "7600"))  # free tier is 8000 TPM per model; keep headroom


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    latency_s: float
    queue_s: float
    model: str
    error: str | None = None


class _Limiter:
    def __init__(self, tpm: int) -> None:
        self.tpm = tpm
        self.window: deque[tuple[float, int]] = deque()
        self.lock = asyncio.Lock()

    async def acquire(self, tokens: int) -> float:
        start = time.monotonic()
        async with self.lock:
            while True:
                now = time.monotonic()
                while self.window and now - self.window[0][0] > 60:
                    self.window.popleft()
                used = sum(t for _, t in self.window)
                if used + tokens <= self.tpm or not self.window:
                    self.window.append((now, tokens))
                    return time.monotonic() - start
                await asyncio.sleep(max(0.5, 60 - (now - self.window[0][0]) + 0.1))

    def correct(self, estimated: int, actual: int) -> None:
        # replace the newest matching estimate with the real usage
        for i in range(len(self.window) - 1, -1, -1):
            if self.window[i][1] == estimated:
                self.window[i] = (self.window[i][0], actual)
                return


class LLMUnavailable(RuntimeError):
    """The server has no LLM key configured."""


class GroqClient:
    def __init__(self, timeout: float = 120.0) -> None:
        self.http = httpx.AsyncClient(timeout=timeout)
        self.limiters: dict[str, _Limiter] = {}
        from app.core.config import settings
        self.api_key = settings.groq_api_key

    def _limiter(self, model: str) -> _Limiter:
        return self.limiters.setdefault(model, _Limiter(TPM_LIMIT))

    async def chat(self, model: str, system: str, user: str, *, temperature: float = 0, max_tokens: int = 1000,
                   reasoning_effort: str | None = None, json_mode: bool = False) -> LLMResult:
        if not self.api_key:
            raise LLMUnavailable("GROQ_API_KEY is not set on the server; AI features are unavailable.")
        # Reserve a realistic completion budget, not the full max_tokens: real usage replaces the estimate afterwards.
        est = int((len(system) + len(user)) / 3.2) + min(max_tokens, 600)
        limiter = self._limiter(model)
        queue = await limiter.acquire(est)
        body: dict = {"model": model, "temperature": temperature, "max_completion_tokens": max_tokens,
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if reasoning_effort and model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = reasoning_effort
        if model.startswith("qwen/"):
            body["reasoning_effort"] = "none"  # judge: no hidden reasoning tokens
        last_err = None
        for attempt in range(8):
            t0 = time.monotonic()
            try:
                r = await self.http.post(GROQ_URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"})
            except httpx.HTTPError as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                await asyncio.sleep(2 * (attempt + 1))
                continue
            latency = time.monotonic() - t0
            if r.status_code == 429 or r.status_code >= 500:
                wait = float(r.headers.get("retry-after", 0) or 0) or 5 * (attempt + 1)
                last_err = f"HTTP {r.status_code}: {r.text[:200]}"
                if "tokens per day" in r.text or "TPD" in r.text or "requests per day" in r.text:
                    return LLMResult("", 0, 0, 0, latency, queue, model, error=f"daily limit: {r.text[:300]}")
                await asyncio.sleep(min(wait, 90))
                queue += min(wait, 90)
                continue
            if r.status_code == 400 and "reasoning_effort" in r.text and "reasoning_effort" in body:
                body.pop("reasoning_effort")
                continue
            if r.status_code != 200:
                return LLMResult("", 0, 0, 0, latency, queue, model, error=f"HTTP {r.status_code}: {r.text[:300]}")
            data = r.json()
            usage = data.get("usage") or {}
            pt, ct = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
            rt = int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0)
            limiter.correct(est, pt + ct)
            text = (data["choices"][0]["message"].get("content") or "").strip()
            return LLMResult(text, pt, ct, rt, latency, queue, model)
        return LLMResult("", 0, 0, 0, 0.0, queue, model, error=last_err or "retries exhausted")

    async def close(self) -> None:
        await self.http.aclose()


def cost_usd(cfg: dict, model: str, prompt_tokens: int, completion_tokens: int) -> float:
    price = cfg["pricing_usd_per_million_tokens"].get(model)
    if not price:
        return 0.0
    return prompt_tokens / 1e6 * price["input"] + completion_tokens / 1e6 * price["output"]
