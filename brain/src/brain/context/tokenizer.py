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
(`docs/results/12-brain-slice-3.md`, "Prefix warm with tools"). **That 1,436
was a SEVEN-tool registry and the head grows with it**: the same head is 2,165
through this endpoint and 2,170 rendered from the engine's own template at
nine tools, both 2026-10-14 (task 172, both boxes). Which is why this counter
counts the specs it is handed instead of carrying a number. `/tokenize`
accepts `tools` -- `TokenizeChatRequest` on this box's `/openapi.json` carries
it as `list[ChatCompletionToolsParam] | None`, "A list of tools the model may
call" -- so the counter takes the registry's rendered specs and the alignment
seals the boundary of the prompt the engine actually sends. A falsy value
omits the field entirely, which is the no-tools prompt. The 400-fallback's
calibration probe is the one body that deliberately omits it even when the
counter has tools -- it is measured against the plain `prompt` form, which
cannot carry tools, and a difference taken across that mismatch subtracts the
tool block from every count (`_calibrate`, task 46, 2026-09-18).

**And `enable_thinking`, since task 40's 2026-09-17 measurement.** The same
fault as `tools`, one field over: with the flag on, this model's template
prepends `"Reasoning effort is set to xhigh. Please think carefully through
the task, ..."` at the *head* of the system message, and with it off that line
does not exist at all. Measured through this endpoint on gx10-1 at
2026-09-17 22:17:54Z, and the number is **+38 tokens, not the +36 first
reported**: 38 at the head, minus 2 at the tail, because the generation prompt
is `<think>\n\n</think>\n\n` with the flag off and `<think>\n` with it on.
36 is the NET shift of a turn (generation prompt included); 38 is what this
counter's form (`add_generation_prompt=False`) sees, constant over a 40-word
and an 8,900-token system message.

**AND ON THIS ENGINE IT CANCELS, which is the thing to know before trusting
this field to move a boundary.** Qwen3.8-Flash-Next answers 400 to the
system-only form, so the task-28 fallback below is the live path: it appends
an empty user turn and subtracts a calibrated overhead, and that overhead is
measured THROUGH THE SAME FLAG. Measured 2026-09-17 22:18:39Z: overhead 10
with thinking off, 48 with it on, and the count returned for the same text is
10 either way. So passing the flag here is the correct prompt to count and
changes no padding on gx10-1; on an engine that accepts the system-only form
(every one before task 28) the +38 is real and uncancelled, which is the case
this argument is for. What the flag DOES move on this box is the real prompt:
the whole prefix sits 38 tokens further in, so the seal lands 48 tokens past a
block boundary where it used to land 10 past one -- a bounded one-block cost
that the aligner cannot see, and a separate piece of work from this one.

The default stays `False`, which is what every caller that does not think
sends; `Brain.prefix_token_counter` passes `config.thinking`, so the
alignment, the prefix warm and the turn all count and send one prompt.

Called once, at startup, before the event loop carries turns; a blocking
client is the honest shape for that and keeps the aligner testable with a
plain callable. It is also called off the event loop by the runtime realign
(`brain.app.Brain.realign_and_rewarm`, on a worker thread) and by the 04:00
rebuild.

BRIEF 616: EVERY CALLER IS ON A WORKER THREAD, and the 04:00 rebuild was not:
`prelude._realign` called `assembler.align` on the loop, which held it 297 ms
in `_post` at 11:00:00Z on 11-24. It now measures through
`assembler.prepare_prelude` on `asyncio.to_thread` and installs on the loop.
And the counter carries `prompt_key`, the rendering it counts (url, model,
thinking flag, tools), which `PrefixAligner.align` stamps on its seal
(`AlignedPrefix.counted_by`): a count of that seal's own text by a counter of
the same rendering is its recorded length, and `seal_history` reads it there
instead of POSTing it again.
"""

from __future__ import annotations

import functools
import hashlib
import json
import ssl
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from .align import refuse_without_user_turn, seal_user_turn

TOKENIZE_TIMEOUT_S = 120.0


@functools.lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    """BRIEF 488 (3): the one SSL context every counter's client verifies with.

    `httpx.Client()` builds a fresh context (`ssl.create_default_context` plus
    the CA bundle) on every construction, and `_post` builds a client per
    POST -- up to ten an alignment. The loop watch's first live boot (gx10-1,
    2026-11-15T06:47:24Z, 2062 ms held) sampled the loop inside exactly that
    call. The context is httpx's own default (`create_ssl_context()`, same
    verification, same `trust_env`), built once for the process and shared:
    an `SSLContext` is safe to share across threads.
    """
    return httpx.create_ssl_context()


def tier_a_counter(base_url: str, model: str, *, api_key: str | None = None,
                   enable_thinking: bool = False,
                   tools: Sequence[Mapping[str, Any]] | None = None,
                   timeout: float = TOKENIZE_TIMEOUT_S,
                   caller: str = "the prefix count (tier_a_counter)"):
    """A `TokenCounter` that asks Tier A how many tokens a system message is.

    `base_url` is the server root (e.g. ``http://127.0.0.1:8000``), not the
    OpenAI ``/v1`` base.

    `enable_thinking` is the turn's own `chat_template_kwargs.enable_thinking`
    and must be the value the turn will actually be sent with: the template
    renders a +38-token reasoning preamble at the head of the system message
    when it is true, and on THIS engine the 400-fallback's calibrated overhead
    cancels it exactly (module docstring, both measured 2026-09-17). `False` is
    the default because it is what a brain with `BRAIN_THINKING=0` sends.

    `tools` is `ToolRegistry.specs()` -- the same list the warm and every
    interactive turn send. With it, the count is the whole templated system
    message including the tool definitions the template puts first, which is
    what the block alignment has to land on. Without it (`None`, or an empty
    list) the field is omitted and the count is the no-tools prompt, which is
    what a brain with an empty registry sends.

    `caller` is the name `align.refuse_without_user_turn`'s WARNING carries if
    a body ever leaves without the seal's user turn (brief 417).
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
    # Flash-Next answers 400 "No user query found in messages." to it, which
    # silently disabled prefix alignment on that engine -- the brain logged one
    # warning and served an unaligned prefix.
    #
    # Task 28's fix sent the system-only body FIRST and fell back on its 400:
    # append the empty user turn, subtract its constant overhead, calibrated
    # once against this same endpoint. BRIEF 417: that first body was a jinja2
    # traceback in the engine log for every counter built (one per seal, two
    # at every boot), so the probe is gone and every count body carries the
    # aligner's own seal user turn (`align.SEAL_USER_TURN`) from the start.
    #
    # THE COUNT IS UNCHANGED ON THIS ENGINE: the fallback body WAS the body
    # that answered every live count, and the overhead is calibrated exactly as
    # it was, so `count()` still returns the prefix's tokens (tools head
    # included) without the wrapper -- the number the seal pads to a 1,600
    # multiple. On an engine that ACCEPTS the system-only form the count now
    # leaves out that form's system wrapper too (a few tokens, constant), the
    # same quantity this engine's count has always left out.
    state: dict[str, Any] = {"overhead": None}

    def _body(text: str, *, with_tools: bool = True,
              after: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
        #: BRIEF 583: `after` is the conversation's tail, between the system
        #: message and the seal's user turn, so a count lands the system AND
        #: the tail on a block boundary (`ContextAssembler.pad_tail`).
        messages: list[dict[str, Any]] = [{"role": "system", "content": text},
                                          *(dict(m) for m in after), seal_user_turn()]
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "add_generation_prompt": False,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if rendered and with_tools:
            # `gateway._body`'s own rule: a falsy `tools` is no field at all,
            # never `[]`.
            #
            # `with_tools=False` belongs to the calibration probe and to
            # nothing else (`_calibrate`, and the reason is there). Every body
            # that answers a `count()` carries the tools, which is the whole
            # point of this counter.
            body["tools"] = rendered
        return body

    def _post(body: dict[str, Any]) -> httpx.Response:
        if "messages" in body:
            # BRIEF 417: refused in the brain, never sent (one WARNING).
            refuse_without_user_turn(body["messages"], caller=caller)
        with httpx.Client(timeout=timeout, verify=_ssl_context()) as client:
            return client.post(url, json=body, headers=headers)

    def _calibrate() -> int:
        """Tokens the wrapper adds, measured on this engine, not assumed.

        Takes one non-trivial probe two ways: through the chat form used above
        but WITHOUT the tools, and through the plain `prompt` form, whose count
        is the bare text. The difference is the whole constant overhead --
        system wrapper plus the empty user turn -- and nothing else.

        **LIKE WITH LIKE, AND THE COMPARAND DECIDES WHICH LIKE** (task 46,
        2026-09-18). Until this fix the probe went through `_body`, which
        attaches `tools` to every body it builds, while the plain `prompt`
        form has no `tools` field to carry at all: the difference therefore
        swallowed the whole tool block, and `count()` subtracted it from every
        real count. Measured through this endpoint on gx10-1 with the live
        registry's specs (n=4 `/tokenize` calls, this probe text):
        chat+empty-user+tools **2,116**, chat+empty-user without tools **20**,
        the bare prompt **10**, and the system-only form answers 400. So the
        old difference was **2,106** where the wrapper costs **10**, and every
        count ran **2,096 low** -- exactly the size of the tool block.

        The tools come OFF the probe rather than onto the comparand because
        the plain form cannot carry them, and, more to the point, because of
        what the subtraction is for: the `count()` below DOES send the tools
        and must keep them in its answer. They are the head of the templated
        system message (module docstring, task 12), part of the prefix the
        block alignment has to land on; only the system wrapper and the empty
        user turn are the artefact of asking.

        A DIFFERENCE-OF-TWO-CHAT-PROBES METHOD WAS TRIED FIRST AND IS WRONG:
        it assumes tokens(t+t) == 2*tokens(t), and on this tokenizer "x" and
        "xx" are both a single token, so it returned 11 where the true overhead
        is 10. Measured against the engine rather than reasoned about.

        If the plain form is unavailable the overhead stays 0 and counts carry
        it: wrong by a constant, but visibly and identically for every call,
        which is better than a silently wrong calibration.
        """
        probe = "The quick brown fox jumps over the lazy dog."
        chat = int(_post(_body(probe, with_tools=False)).json()["count"])
        body = {"model": model, "prompt": probe, "add_special_tokens": False}
        try:
            plain_response = _post(body)
            plain_response.raise_for_status()
            bare = int(plain_response.json()["count"])
        except Exception:
            return 0
        return max(0, chat - bare)

    def _count(text: str, after: Sequence[Mapping[str, Any]] = ()) -> int:
        if state["overhead"] is None:
            # Calibrate once per counter, before the first count -- the order
            # task 28's fallback ran in, less the refused probe ahead of it.
            state["overhead"] = _calibrate()
        response = _post(_body(text, after=after))
        response.raise_for_status()
        return int(response.json()["count"]) - int(state["overhead"])

    def count(text: str) -> int:
        return _count(text)

    def with_after(after: Sequence[Mapping[str, Any]]):
        """BRIEF 583: this counter with `after` rendered after the system
        message: the same calibration, the same tools, the same name."""
        frozen = [dict(m) for m in after]

        def tail_count(text: str) -> int:
            return _count(text, frozen)

        tail_count.tokenizer_id = model  # type: ignore[attr-defined]
        return tail_count

    count.with_after = with_after  # type: ignore[attr-defined]
    # BRIEF 616: what this counter renders, as one key: two counters with the
    # same key count the same text the same. `tail_count` renders a tail as
    # well and carries none, so nothing it counts is read as a known length.
    count.prompt_key = hashlib.sha256(json.dumps(  # type: ignore[attr-defined]
        [url, model, bool(enable_thinking), rendered], sort_keys=True,
        default=str).encode()).hexdigest()

    # BRIEF 405: the tokenizer this counter asks, by the engine's model name.
    # `align.filler_for` measures the filler once per name and reads it back
    # on every later seal; a counter without the attribute (a test's stub) is
    # never measured.
    count.tokenizer_id = model  # type: ignore[attr-defined]
    return count
