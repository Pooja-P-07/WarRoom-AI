"""Single configurable LLM client with deterministic fallback when unconfigured or in demo mode."""

import json
import logging
from typing import Any, Optional

import httpx

from backend.config import get_settings

logger = logging.getLogger("warroom.llm")


def call_structured_llm(system_prompt: str, user_prompt: str, max_tokens: int = 900) -> Optional[dict[str, Any]]:
    """Call the single configured OpenAI-compatible LLM and return parsed JSON, or None in demo/offline mode."""
    settings = get_settings()
    if settings.demo_mode or not settings.llm_configured:
        return None

    base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
    model = settings.llm_model or "gpt-4o-mini"

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "max_tokens": max_tokens,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception as exc:
        logger.warning("LLM call failed (%s); using deterministic agent logic.", exc)
        return None
