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

    # Task 28: some chat templates REFUSE a system-only message list. Qwen3.8-
    # Flash-Next answers 400 "No user query found in messages." to exactly the
    # body below, which silently disabled prefix alignment on that engine --
    # the brain logged one warning and served an unaligned prefix, and the cost
    # showed up as a slow TTFT that read as the model being slow.
    #
    # The fallback appends a MINIMAL EMPTY USER TURN and subtracts its constant
    # overhead, calibrated once against this same endpoint. It is only used when
    # the system-only form is rejected, so every engine that accepts the
    # original body keeps byte-identical behaviour and byte-identical counts.
    state: dict[str, Any] = {"needs_user": False, "overhead": 0}

    def _body(text: str, with_user: bool) -> dict[str, Any]:
        messages: list[dict[str, str]] = [{"role": "system", "content": text}]
        if with_user:
            messages.append({"role": "user", "content": ""})
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "add_generation_prompt": False,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if rendered:
            # `gateway._body`'s own rule: a falsy `tools` is no field at all,
            # never `[]`.
            body["tools"] = rendered
        return body

    def _post(body: dict[str, Any]) -> httpx.Response:
        with httpx.Client(timeout=timeout) as client:
            return client.post(url, json=body, headers=headers)

    def _calibrate() -> int:
        """Tokens the wrapper adds, measured on this engine, not assumed.

        Takes one non-trivial probe two ways: through the chat form used above,
        and through the plain `prompt` form, whose count is the bare text. The
        difference is the whole constant overhead -- system wrapper plus the
        empty user turn.

        A DIFFERENCE-OF-TWO-CHAT-PROBES METHOD WAS TRIED FIRST AND IS WRONG:
        it assumes tokens(t+t) == 2*tokens(t), and on this tokenizer "x" and
        "xx" are both a single token, so it returned 11 where the true overhead
        is 10. Measured against the engine rather than reasoned about.

        If the plain form is unavailable the overhead stays 0 and counts carry
        it: wrong by a constant, but visibly and identically for every call,
        which is better than a silently wrong calibration.
        """
        probe = "The quick brown fox jumps over the lazy dog."
        chat = int(_post(_body(probe, True)).json()["count"])
        body = {"model": model, "prompt": probe, "add_special_tokens": False}
        try:
            plain_response = _post(body)
            plain_response.raise_for_status()
            bare = int(plain_response.json()["count"])
        except Exception:
            return 0
        return max(0, chat - bare)

    def count(text: str) -> int:
        if not state["needs_user"]:
            response = _post(_body(text, False))
            if response.status_code != 400:
                response.raise_for_status()
                return int(response.json()["count"])
            # 400 here is the template refusing a system-only list. Switch once,
            # calibrate once, and never probe the rejected form again.
            state["needs_user"] = True
            state["overhead"] = _calibrate()
        response = _post(_body(text, True))
        response.raise_for_status()
        return int(response.json()["count"]) - int(state["overhead"])

    return count
