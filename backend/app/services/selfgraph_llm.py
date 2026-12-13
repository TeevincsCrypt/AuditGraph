"""SelfGraph LLMClient backed by Groq's JSON mode.

SelfGraph calls `generate(system=, user=, output=Model)` once per extraction pass and chunk with its own prompts.
litellm's forced tool calling is unreliable with some Groq-hosted models, so we ask for a JSON object that matches
SelfGraph's response model (schema embedded in the prompt) and validate it with that model.
"""

from __future__ import annotations

import json
import re

from app.services.groq_client import GroqClient

_shared: GroqClient | None = None


def _client() -> GroqClient:
    global _shared
    if _shared is None:
        _shared = GroqClient()
    return _shared


class GroqJSONLLM:
    def __init__(self, model: str, max_tokens: int = 4000) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    async def generate(self, *, system: str, user: str, output):
        schema = json.dumps(output.model_json_schema())
        sys_prompt = (f"{system}\n\nRespond with ONE JSON object that validates against this JSON Schema "
                      f"(include every required array, even if empty):\n{schema}")
        last = None
        for _ in range(3):
            res = await _client().chat(self.model, sys_prompt, user, max_tokens=self.max_tokens, json_mode=True,
                                       reasoning_effort="low")
            self.usage["calls"] += 1
            self.usage["prompt_tokens"] += res.prompt_tokens
            self.usage["completion_tokens"] += res.completion_tokens
            if res.error:
                last = RuntimeError(res.error)
                continue
            text = res.text
            try:
                return output.model_validate(json.loads(text))
            except Exception as exc:  # noqa: BLE001
                m = re.search(r"\{.*\}", text, re.S)
                if m:
                    try:
                        return output.model_validate(json.loads(m.group(0)))
                    except Exception as exc2:  # noqa: BLE001
                        last = exc2
                        continue
                last = exc
        raise RuntimeError(f"Groq JSON extraction failed: {last}")
