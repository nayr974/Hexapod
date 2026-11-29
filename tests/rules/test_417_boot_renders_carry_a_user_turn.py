"""417: the boot renders no empty conversation.

Brief `docs/tasks/417-the-boot-renders-no-empty-conversation.md`. Serves
`docs/rules/turn-latency-invariants.md` (the warm and the seal).

THE FAULT (416's finding): the engine log carries a jinja2 traceback of about
25 lines, `jinja2.exceptions.TemplateError: No user query found in
messages.`, for every render the brain sends with no user turn. The boot's
renders were the prefix count (`tokenizer.tier_a_counter`), whose FIRST body
was the system-only form -- refused 400, traceback, then task 28's fallback --
once per counter built, which is once per seal at boot. The warm already
carried an empty user turn; it now carries the aligner's own constant, and
both refuse a body with no user turn before it is sent.

THE SEAL IS UNCHANGED, and `test_the_count_on_this_engine_is_the_count_it_was`
holds it: on an engine that refuses the system-only form (the live one), the
counter's answer was ALREADY the fallback's -- system + the empty user turn,
less the calibrated wrapper -- so sending that body first is byte-identical
to the body that answered every live count, and the subtraction is what keeps
the count on the prefix and not on the wrapper.
"""
from __future__ import annotations

import asyncio
import datetime
import json
import logging
import pathlib

import httpx
import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context.tokenizer import tier_a_counter
from brain.gateway import UsageDelta

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]


def _stub(monkeypatch, bodies: list[dict], *, refuse_system_only: bool,
          wrapper: int = 10) -> None:
    """`/tokenize`: one token a word; the chat form costs `wrapper` more, and
    (when `refuse_system_only`) a list with no user turn is the template's 400."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "prompt" in body:
            return httpx.Response(200, json={"count": len(body["prompt"].split())})
        messages = body["messages"]
        has_user = any(m.get("role") == "user" for m in messages)
        if refuse_system_only and not has_user:
            return httpx.Response(
                400, json={"error": {"message": "No user query found in messages."}})
        count = len(messages[0]["content"].split()) + len(body.get("tools") or [])
        return httpx.Response(200, json={"count": count + (wrapper if has_user else 5)})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda *a, **k: real_client(*a, **{**k, "transport": transport}))


# --------------------------------------------------------------- (1) refusal


def test_a_render_with_no_user_turn_is_refused_and_logged(caplog):
    from brain.context.align import NoUserTurnError, refuse_without_user_turn

    caplog.set_level(logging.WARNING)
    with pytest.raises(NoUserTurnError):
        refuse_without_user_turn([{"role": "system", "content": "x"}],
                                 caller="a test's render")
    lines = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(lines) == 1, "one WARNING per refusal"
    assert "a test's render" in lines[0].getMessage(), "it names the caller"
    # A tool result is not a user query to this template either.
    with pytest.raises(NoUserTurnError):
        refuse_without_user_turn(
            [{"role": "system", "content": "x"},
             {"role": "user", "content": "<tool_response>\n{}\n</tool_response>"}],
            caller="c")
    # ... and a list with the seal's own user turn passes, silently.
    from brain.context.align import SEAL_USER_TURN
    caplog.clear()
    refuse_without_user_turn([{"role": "system", "content": "x"}, dict(SEAL_USER_TURN)],
                             caller="c")
    assert not caplog.records


class _Gateway:
    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield UsageDelta(prompt_tokens=19_217, cached_tokens=19_200, completion_tokens=1)


def _brain(gateway, **cfg) -> Brain:
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url="", **cfg))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = gateway
    return brain


def test_a_warm_with_no_user_turn_is_refused_never_sent(caplog):
    """The warm path: a build that lost its user turn goes nowhere, and says
    so ONCE, naming the warm."""
    gateway = _Gateway()
    brain = _brain(gateway)
    real_build = brain.assembler.build

    def system_only(*a, **k):
        built = real_build(*a, **k)
        built.messages[:] = [m for m in built.messages if m.get("role") != "user"]
        return built

    brain.assembler.build = system_only
    caplog.set_level(logging.WARNING)
    result = asyncio.run(brain.warm_prefix())
    assert gateway.requests == [], "never sent"
    assert result["ok"] is False and "no user turn" in result["error"]
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warnings) == 1, warnings
    assert "warm_prefix" in warnings[0]


# ------------------------------------------- (1) the count and the warm carry it


#: The aligner's seal user turn, spelled out so these tests reproduce the
#: defect on the pre-417 code rather than failing on an import.
SEAL_TURN = {"role": "user", "content": ""}


def test_the_count_requests_each_carry_the_user_turn(monkeypatch):
    for refuse in (True, False):
        bodies: list[dict] = []
        with monkeypatch.context() as patch:
            _stub(patch, bodies, refuse_system_only=refuse)
            count = tier_a_counter("http://tier-a.test", "m", tools=[{"type": "function"}])
            count("one two three")
            count("a b")
        chats = [b for b in bodies if "messages" in b]
        assert chats, "the counter went through /tokenize"
        assert all(b["messages"][-1] == SEAL_TURN for b in chats), (
            f"refuse={refuse}: a count was sent with no user turn: "
            f"{[b['messages'] for b in chats]}")


def test_the_count_on_this_engine_is_the_count_it_was(monkeypatch):
    """The alignment invariant. On the live template (system-only refused,
    wrapper 10) the pre-417 counter answered words + tools through its
    fallback; the post-417 counter answers the same numbers, from the same
    body, with one request fewer (no 400 first)."""
    bodies: list[dict] = []
    _stub(monkeypatch, bodies, refuse_system_only=True)
    count = tier_a_counter("http://tier-a.test", "m", tools=[{"type": "function"}] * 23)
    assert count("one two three") == 3 + 23
    assert count("x " * 1577) == 1577 + 23  # 1600, a whole block
    assert not any(b for b in bodies if "messages" in b
                   and not any(m["role"] == "user" for m in b["messages"]))


def test_the_warm_request_carries_the_seals_user_turn():
    """Passed before 417 too: the warm already sent this turn (task 46).
    Kept so the warm and the count are held to the one turn."""
    gateway = _Gateway()
    brain = _brain(gateway)
    result = asyncio.run(brain.warm_prefix())
    assert result["ok"] is True
    assert gateway.requests[-1].messages[-1] == SEAL_TURN


# ------------------------------------------------- (2) /health.engine.boot_tracebacks


TRACEBACK = (
    "{at} (APIServer pid=1) ERROR [hf.py:797] An error occurred in `transformers` "
    "while applying chat template\n"
    "{at} (APIServer pid=1) ERROR [hf.py:797] Traceback (most recent call last):\n"
    "{at} (APIServer pid=1) ERROR [hf.py:797]     raise jinja2.exceptions.TemplateError(message)\n"
    "{at} (APIServer pid=1) ERROR [hf.py:797] jinja2.exceptions.TemplateError: "
    "No user query found in messages.\n")


def _log(boot: datetime.datetime) -> str:
    def at(s: float) -> str:
        return (boot + datetime.timedelta(seconds=s)).isoformat().replace("+00:00", "Z")
    return ("".join([
        f"{at(-30)} (APIServer pid=1) INFO the engine before the brain\n",
        TRACEBACK.format(at=at(-5)),       # before the brain: not its boot's
        TRACEBACK.format(at=at(3)),
        f"{at(4)} (APIServer pid=1) INFO POST /tokenize 200\n",
        TRACEBACK.format(at=at(41)),
        TRACEBACK.format(at=at(75)),       # after its first minute: not counted
    ]))


def test_boot_tracebacks_counts_the_engine_logs_jinja2_tracebacks_in_the_first_minute():
    from brain.engine_boot import read_boot_tracebacks

    boot = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    calls: list[list[str]] = []

    def run(argv, **kw):
        calls.append(argv)

        class R:
            stdout = _log(boot)
            stderr = ""
        return R()

    read = read_boot_tracebacks("qwen38-flash", boot, run=run)
    assert read["boot_tracebacks"] == 2
    assert calls and calls[0][:2] == ["docker", "logs"], "the engine's own docker log"
    assert "exec" not in calls[0]


def test_health_engine_boot_tracebacks(monkeypatch):
    brain = _brain(_Gateway(), engine_container="qwen38-flash")
    health = brain.health()
    assert health["engine"]["boot_tracebacks"] is None, "unread before the minute is up"
    boot = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    brain._boot_started_at = boot

    def run(argv, **kw):
        class R:
            stdout = _log(boot)
            stderr = ""
        return R()

    import brain.engine_boot as eb
    real = eb.read_boot_tracebacks
    monkeypatch.setattr(eb, "read_boot_tracebacks",
                        lambda c, b, **k: real(c, b, run=run))
    asyncio.run(brain._read_boot_tracebacks(wait_s=0))
    assert brain.health()["engine"]["boot_tracebacks"] == 2
