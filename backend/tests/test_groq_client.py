"""The LLM client refuses clearly (no network call) when the server has no key."""
import asyncio
import dataclasses

import pytest

from app.core import config
from app.services import groq_client


def test_missing_key_raises_llm_unavailable(monkeypatch):
    monkeypatch.setattr(config, "settings", dataclasses.replace(config.settings, groq_api_key=""))
    client = groq_client.GroqClient()

    async def call():
        try:
            await client.chat("openai/gpt-oss-120b", "system", "user")
        finally:
            await client.http.aclose()

    with pytest.raises(groq_client.LLMUnavailable):
        asyncio.run(call())


def test_settings_repr_hides_secrets():
    s = dataclasses.replace(config.settings, groq_api_key="gsk_secret_value", hydradb_token="tok_secret")
    assert "gsk_secret_value" not in repr(s) and "tok_secret" not in repr(s)
