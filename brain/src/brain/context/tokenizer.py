"""Tier A's `/tokenize` as a `TokenCounter`, for the startup alignment.

vLLM 0.28.0 serves POST {root}/tokenize on the root app, not under /v1
(`bench/03/logs/preconditions.md`, step 4). The messages form is the one
used, because it is the form the turn is sent in: chat template applied, the
turn's own `chat_template_kwargs`, no generation prompt appended. The field
to read is `count`.

**And the `tools` field, since task 12's closing additions.** This model's
chat template renders the tool definitions at the *head* of the system
message, before the merged system content, so a prefix counted without them
is not the prefix the turn sends: measured on 2026-09-06 the two token
streams diverge at index 3 and the tools text costs 1,436 tokens, prepended
(`docs/results/12-brain-slice-3.md`, "Prefix warm with tools"). `/tokenize`
accepts `tools` -- `TokenizeChatRequest` on this box's `/openapi.json` carries
it as `list[ChatCompletionToolsParam] | None`, "A list of tools the model may
call" -- so the counter takes the registry's rendered specs and the alignment
seals the boundary of the prompt the engine actually sends. A falsy value
omits the field entirely, which is the no-tools prompt.

Called once, at startup, before the event loop carries turns; a blocking
client is the honest shape for that and keeps the aligner testable with a
plain callable. It is also called off the event loop by the runtime realign
(`brain.app.Brain.realign_and_rewarm`, on a worker thread) and by the 04:00
rebuild.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import httpx

TOKENIZE_TIMEOUT_S = 120.0


def tier_a_counter(base_url: str, model: str, *, api_key: str | None = None,
                   enable_thinking: bool = False,
                   tools: Sequence[Mapping[str, Any]] | None = None,
                   timeout: float = TOKENIZE_TIMEOUT_S):
    """A `TokenCounter` that asks Tier A how many tokens a system message is.

    `base_url` is the server root (e.g. ``http://127.0.0.1:8000``), not the
    OpenAI ``/v1`` base.

    `tools` is `ToolRegistry.specs()` -- the same list the warm and every
    interactive turn send. With it, the count is the whole templated system
    message including the tool definitions the template puts first, which is
    what the block alignment has to land on. Without it (`None`, or an empty
    list) the field is omitted and the count is the no-tools prompt, which is
    what a brain with an empty registry sends.
    """
    url = base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    # Rendered once: the specs are a fixed list for the life of this counter,
    # and every call must send byte-identical JSON or the counts would not be
    # comparable to each other.
    rendered = [dict(spec) for spec in tools] if tools else None

    def count(text: str) -> int:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": text}],
            "add_generation_prompt": False,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if rendered:
            # `gateway._body`'s own rule: a falsy `tools` is no field at all,
            # never `[]`.
            body["tools"] = rendered
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=body, headers=headers)
        response.raise_for_status()
        return int(response.json()["count"])

    return count
