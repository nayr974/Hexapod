"""Tier A's `/tokenize` as a `TokenCounter`, for the startup alignment.

vLLM 0.28.0 serves POST {root}/tokenize on the root app, not under /v1
(`bench/03/logs/preconditions.md`, step 4). The messages form is the one
used, because it is the form the turn is sent in: chat template applied, the
turn's own `chat_template_kwargs`, no generation prompt appended. The field
to read is `count`.

Called once, at startup, before the event loop carries turns; a blocking
client is the honest shape for that and keeps the aligner testable with a
plain callable.
"""

from __future__ import annotations

import httpx

TOKENIZE_TIMEOUT_S = 120.0


def tier_a_counter(base_url: str, model: str, *, api_key: str | None = None,
                   enable_thinking: bool = False,
                   timeout: float = TOKENIZE_TIMEOUT_S):
    """A `TokenCounter` that asks Tier A how many tokens a system message is.

    `base_url` is the server root (e.g. ``http://127.0.0.1:8000``), not the
    OpenAI ``/v1`` base.
    """
    url = base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    def count(text: str) -> int:
        body = {
            "model": model,
            "messages": [{"role": "system", "content": text}],
            "add_generation_prompt": False,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=body, headers=headers)
        response.raise_for_status()
        return int(response.json()["count"])

    return count
