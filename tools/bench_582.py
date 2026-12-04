#!/usr/bin/env python3
"""BRIEF 582's bench: the conversation as messages, on the live engine's model.

What it does, and nothing else:

* (BRIEF 583) `583` is 582's shape with the tail pad and the tail's token
  bound (`BRAIN_TAIL_PAD=1`); `new` stays 582's (`BRAIN_TAIL_PAD=0`);
* builds every prompt with THE BRAIN'S OWN CODE (`ContextAssembler`,
  `HistorySource`, the per-turn seal) over a TEMPORARY store of its own, on
  session `bench-582`, for two shapes over one script: `baseline` (the pre-577
  shape, `BRAIN_CONVERSATION_SHAPE=system`) and `new` (582's, `messages`);
  `577` (the reverted shape, rebuilt here for comparison) is a third, opt-in;
* sends each turn to the engine the way `first_clause_hold` does (request 1
  aborted at the first clause, request 2 `continue_final_message`), offers the
  brain's tool specs and answers every call from a STUB (`stub_result`): no
  tool, no audio, no robot, no live session is ever touched;
* after each reply does what `Brain.per_turn_seal` does: seal the region when a
  line joined it (the engine's `/tokenize`), then one warm;
* renders, through the engine's own template (`/tokenize` + `/detokenize`),
  the exact prompt of every turn of his in the live window (default 11-22
  01:08-01:44Z, read from the live store opened `?mode=ro`) under each shape,
  and the continuation prompt after the reply's first clause;
* REPLAYS the live window (`render_live`): each turn of his there is sent
  under each shape from the live conversation exactly as it stood, so a shape
  is asked to answer the context 577 cut in, not only the bench's script;
* writes raw JSONL under `--out` and prints, per shape, the cut replies
  (finish `stop`, under 20 completion tokens, no terminal punctuation), the
  promised tool calls not made, and the uncached prompt tokens and TTFT of
  every turn's request 1.

Run from a plain copy of the repo, with the live venv:

    git archive w582 | tar -x -C /tmp/bench582
    cd /tmp/bench582
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
      /home/ryan/repos/Hexapod/.venv/bin/python tools/bench_582.py \\
      --engine http://127.0.0.1:18300 --out /tmp/bench582/out

Uncached prompt tokens are the engine's own `/metrics` counters
(`vllm:prefix_cache_queries_total - vllm:prefix_cache_hits_total`) read around
request 1 (an aborted stream carries no usage); a turn whose query delta is
not its own prompt's size had other traffic in the window and is flagged
`polluted`.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import statistics
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import httpx

SESSION = "bench-582"
#: Never written, never read for writing: the robot's sessions.
LIVE_SESSIONS = ("reachy", "reachy-iv")
LIVE_DB = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()
WRITER = "tools.bench_582"
CUT_TOKENS = 20
TERMINAL = tuple(".!?…\"')”’*")
TURN_GAP_S = 12.0
WARM_PASSES = 3
RUN_GAP_S = 900.0
DEFAULT_WINDOW = ("2026-11-22T01:08:00", "2026-11-22T01:44:59")
GREETING = "[EMOTION:happy] Back again. [LOOK:ryan]"

#: THE SCRIPT. Each run starts on a fresh store (a conversation after an idle
#: gap, the history empty), so the baseline region never reaches its ceiling
#: and no summary call is needed. `("robot", source, line)` is an unprompted
#: line written as the engine writes one (its note row, its reply, spoken);
#: `("his", words)` is a turn of his, generated; `("cut", words)` is a turn
#: of his whose reply his barge-in then cuts.
SCRIPT: list[list[tuple[str, ...]]] = [
    [("robot", "presence", GREETING), ("his", "Yes, robot."),
     ("his", "Not much, just got home. What have you been up to?"),
     ("his", "Anything interesting happen while I was out?"), ("his", "Okay."),
     ("his", "What do you think I should make for dinner?"), ("his", "Pasta it is."),
     ("his", "Yes.")],
    [("robot", "social", "[EMOTION:curious] Did you ever finish that book about the "
      "lighthouse keeper?"),
     ("his", "Yes, finally, last night."), ("his", "It was sad, honestly. The ending got me."),
     ("his", "Have you read anything good lately?"), ("his", "Tell me more about that."),
     ("his", "Hmm. Maybe."), ("his", "Okay, I'm going to make tea.")],
    [("his", "Hey robot, can you look up what the weather is going to be tomorrow in "
      "Vancouver?"),
     ("his", "Do I need an umbrella then?"),
     ("his", "Can you search for when the farmers market opens on Saturday?"),
     ("his", "Thanks."), ("his", "What was the temperature you said?"), ("his", "Okay, cool.")],
    [("cut", "Tell me about the history of the MoFi record label."),
     ("his", "Wait, sorry, what does MoFi stand for?"),
     ("cut", "Got it. Keep going."), ("his", "Sorry, I interrupted. What were you saying?"),
     ("his", "Okay."), ("his", "And who presses their records?")],
    [("robot", "social", "[EMOTION:curious] Hey. [LOOK:ryan]"), ("his", "What's up?"),
     ("his", "Oh yeah? Tell me."), ("his", "Ha, that's funny."),
     ("his", "What else is on your mind?"), ("his", "Okay, I need to get back to work.")],
    [("robot", "presence", "[EMOTION:happy] Hi Ryan. [LOOK:ryan]"), ("his", "yes"),
     ("his", "yeah"), ("his", "What time is it?"),
     ("his", "Can you search for a recipe for banana bread?"),
     ("his", "How long does it bake?"), ("his", "Thanks robot.")],
    [("his", "Good morning."), ("his", "Did you sleep well? Ha."),
     ("his", "What should we talk about?"),
     ("robot", "social", "[EMOTION:curious] Did you ever get the turntable belt replaced?"),
     ("his", "Yes, last week."), ("his", "It sounds better now."),
     ("his", "Can you look up how often you should replace one?"), ("his", "Okay.")],
    [("robot", "social", "Are you heading out later?"), ("his", "No."),
     ("his", "Why do you ask?"), ("his", "Maybe later, for groceries."),
     ("his", "What do you think I need?"), ("his", "Okay never mind."),
     ("his", "What's up with you today?")],
    [("cut", "Robot, tell me a long story about a lighthouse."),
     ("his", "Wait, stop. Shorter please."), ("his", "That's better."), ("his", "Yes."),
     ("his", "Search for lighthouses near Vancouver."), ("his", "Which one is closest?")],
    [("robot", "presence", GREETING), ("his", "Yes."), ("his", "Yes, robot."),
     ("his", "What's up?"), ("his", "Tell me something interesting."), ("his", "Huh."),
     ("his", "Goodnight robot.")],
]


# ------------------------------------------------------------------ the engine


class Engine:
    """The engine's HTTP surface, as the brain's gateway uses it. Bench calls
    carry `priority` (default 1, a warm's): his turns (0) are scheduled first."""

    def __init__(self, url: str, *, priority: int, sampling: Mapping[str, Any],
                 thinking: bool, timeout_s: float = 180.0) -> None:
        self.url = url.rstrip("/").removesuffix("/v1")
        self.http = httpx.Client(timeout=timeout_s)
        self.priority = priority
        self.sampling = dict(sampling)
        self.thinking = thinking
        self.model = self.models()[0]
        self.calls: dict[str, int] = {}

    def _count(self, kind: str) -> None:
        self.calls[kind] = self.calls.get(kind, 0) + 1

    def models(self) -> list[str]:
        body = self.http.get(f"{self.url}/v1/models").json()
        return [m["id"] for m in body.get("data", [])]

    def metrics(self) -> tuple[float, float] | None:
        """`(prefix cache queries, hits)` summed over the engine's series."""
        self._count("metrics")
        try:
            text = self.http.get(f"{self.url}/metrics").text
        except httpx.HTTPError:
            return None
        totals = {"queries": 0.0, "hits": 0.0}
        for line in text.splitlines():
            for key, name in (("queries", "vllm:prefix_cache_queries_total"),
                              ("hits", "vllm:prefix_cache_hits_total")):
                if line.startswith(name):
                    with contextlib.suppress(ValueError):
                        totals[key] += float(line.rsplit(" ", 1)[1])
        return totals["queries"], totals["hits"]

    def tokenize(self, messages: Sequence[Mapping[str, Any]] | None = None, *,
                 tools: Any = None, prompt: str | None = None,
                 continue_final: bool = False) -> list[int]:
        self._count("tokenize")
        body: dict[str, Any] = {"model": self.model}
        if prompt is not None:
            body.update(prompt=prompt, add_special_tokens=False)
        else:
            body.update(messages=list(messages or ()),
                        chat_template_kwargs={"enable_thinking": self.thinking},
                        add_generation_prompt=not continue_final)
            if continue_final:
                body["continue_final_message"] = True
            if tools:
                body["tools"] = list(tools)
        response = self.http.post(f"{self.url}/tokenize", json=body)
        response.raise_for_status()
        return list(response.json().get("tokens") or [])

    def detokenize(self, tokens: Sequence[int]) -> str:
        self._count("detokenize")
        response = self.http.post(f"{self.url}/detokenize",
                                  json={"model": self.model, "tokens": list(tokens)})
        response.raise_for_status()
        return str(response.json().get("prompt") or "")

    def chat(self, messages: Sequence[Mapping[str, Any]], *, tools: Any, max_tokens: int,
             continue_final: bool = False, abort_min_chars: int | None = None,
             kind: str = "turn", on_delta: Any = None) -> dict[str, Any]:
        """One streamed request. With `abort_min_chars`, the stream is closed on
        the delta that completes the first clause (the hold's request 1).
        `on_delta` (BRIEF 587) is handed each content delta as it arrives, the
        way the run engine hands it to the voice session."""
        from brain.turn.pacing import cut_at_first_clause

        self._count(kind)
        body: dict[str, Any] = {
            "model": self.model, "messages": list(messages), "stream": True,
            "stream_options": {"include_usage": True}, "max_tokens": max(1, int(max_tokens)),
            "priority": self.priority,
            "chat_template_kwargs": {"enable_thinking": self.thinking}, **self.sampling,
        }
        if continue_final:
            body.update(continue_final_message=True, add_generation_prompt=False)
        if tools:
            body["tools"] = list(tools)
        out: dict[str, Any] = {"text": "", "tool_calls": [], "finish": None, "usage": None,
                               "ttft_ms": None, "ms": None, "aborted": False, "deltas": 0}
        calls: dict[int, dict[str, Any]] = {}
        t0 = time.monotonic()
        with self.http.stream("POST", f"{self.url}/v1/chat/completions", json=body) as resp:
            if resp.status_code != 200:
                out["error"] = f"HTTP {resp.status_code}: {resp.read()[:400]!r}"
                return out
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                if chunk.get("usage"):
                    out["usage"] = chunk["usage"]
                for choice in chunk.get("choices") or ():
                    delta = choice.get("delta") or {}
                    if out["ttft_ms"] is None and (delta.get("content")
                                                   or delta.get("tool_calls")):
                        out["ttft_ms"] = round((time.monotonic() - t0) * 1000, 1)
                    if delta.get("content"):
                        out["text"] += delta["content"]
                        out["deltas"] += 1
                        if on_delta is not None:
                            on_delta(delta["content"])
                    for call in delta.get("tool_calls") or ():
                        slot = calls.setdefault(int(call.get("index") or 0),
                                                {"id": "", "name": "", "arguments": ""})
                        slot["id"] = call.get("id") or slot["id"]
                        fn = call.get("function") or {}
                        slot["name"] += fn.get("name") or ""
                        slot["arguments"] += fn.get("arguments") or ""
                    if choice.get("finish_reason"):
                        out["finish"] = choice["finish_reason"]
                if (abort_min_chars is not None and not calls
                        and cut_at_first_clause(out["text"], abort_min_chars)[0]):
                    out["aborted"] = True
                    break
        out["ms"] = round((time.monotonic() - t0) * 1000, 1)
        out["tool_calls"] = [calls[i] for i in sorted(calls)]
        return out


# ------------------------------------------------------------ tools, stubbed


def bench_tool_specs(store: Any) -> list[dict[str, Any]]:
    """The brain's tool specs, built the way `Brain.start` builds them, with
    nothing behind them: a family that will not build here is left out and
    named on stderr. The executors are never called (`stub_result`)."""
    from brain.tools import ToolRegistry
    from brain.tools.config import ToolsConfig
    from brain.tools.families import build_core_families

    registry = ToolRegistry()
    try:
        built = build_core_families(ToolsConfig.resolve(None), have_store=True,
                                    have_gateway=True, camera_look_ms=None)
    except Exception as exc:  # noqa: BLE001 - a bench reports and goes on
        print(f"tools: core families did not build ({exc})", file=sys.stderr)
        built = {}
    for name, tools in built.items():
        registry.register_family(name, tools)
    extras: list[tuple[str, Any]] = []
    with contextlib.suppress(Exception):
        from brain.tools.rest import build as build_rest

        extras.append(("rest", lambda: build_rest(lambda: None)))
    with contextlib.suppress(Exception):
        from brain.integrations.briefing import build_tools as build_briefing

        extras.append(("briefing", lambda: build_briefing(store)))
    for name, make in extras:
        try:
            registry.register_family(name, list(make()))
        except Exception as exc:  # noqa: BLE001
            print(f"tools: {name} did not build ({exc})", file=sys.stderr)
    return registry.specs() or []


def stub_result(name: str, arguments: str) -> str:
    """A harmless canned answer for any call. Nothing is executed."""
    lowered = name.lower()
    if "search" in lowered:
        return json.dumps({"ok": True, "results": [
            {"title": "Bench result", "url": "https://example.invalid/bench",
             "snippet": "Tomorrow: 9 degrees, light rain in the afternoon. Saturday "
                        "market opens 9 am. Banana bread bakes 60 minutes at 175 C. "
                        "Point Atkinson Lighthouse is the closest."}]})
    if "fetch" in lowered:
        return json.dumps({"ok": True, "text": "Bench page: nothing more to read."})
    if "camera" in lowered or "look" in lowered:
        return json.dumps({"ok": True, "description": "Ryan is at his desk with a mug."})
    return json.dumps({"ok": True, "note": "done"})


# ------------------------------------------------------------- the store side


class Clock:
    """The bench's virtual wall clock: every row's `ts` and every build's
    `now` come from it, so a run's gaps are the script's, not the engine's."""

    def __init__(self, start: float) -> None:
        self.now = start

    def iso(self) -> str:
        at = dt.datetime.fromtimestamp(self.now, dt.UTC)
        return at.isoformat(timespec="milliseconds").replace("+00:00", "Z")


@contextlib.contextmanager
def virtual_time(clock: Clock) -> Iterator[None]:
    from brain.store import store as store_mod

    real = store_mod.utcnow
    store_mod.utcnow = clock.iso
    try:
        yield
    finally:
        store_mod.utcnow = real


def open_temp_store(root: pathlib.Path, name: str) -> Any:
    from brain.store import Store

    path = (root / f"{name}.db").resolve()
    if path == LIVE_DB.resolve():
        raise SystemExit("refusing: the bench store would be the live store")
    return Store.open(path)


def his_row(store: Any, run: str, words: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "text": words,
                                  "source": "voice", "run_id": run, "speaker": "Ryan"},
                        writer=WRITER)


def robot_run(store: Any, run: str, source: str, line: str) -> int:
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "(bench: the directive)", "source": source,
                           "run_id": run}, writer=WRITER)
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": line, "run_id": run}, writer=WRITER)
    store.set_speech_outcome(turn_id, outcome="spoken", writer=WRITER)
    return turn_id


def as_json(value: Any) -> Any:
    """A column's JSON as the store takes it (an object, not its text)."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {"text": value}
    return value


def reply_rows(store: Any, run: str, text: str, calls: Sequence[Mapping[str, Any]],
               *, cut_at: int | None) -> int:
    """What `RunEngine._finalize` writes: the tool calls, the `tool_loop`
    row, the reply, and its speech outcome (with the cut point on a cut)."""
    from brain.row_keys import (
        TOOL_LOOP_CALLS,
        TOOL_LOOP_EVENT,
        TOOL_LOOP_EVENT_KEY,
        TOOL_LOOP_RUN_ID,
        TOOL_LOOP_SOURCE,
    )

    for call in calls:
        store.append("tool_calls", {"run_id": run, "name": call["name"],
                                    "arguments": as_json(call["arguments"]),
                                    "result": as_json(call["result"]), "ms": 1},
                     writer=WRITER)
    store.append("ledger", {"source": TOOL_LOOP_SOURCE, "json": {
        TOOL_LOOP_EVENT_KEY: TOOL_LOOP_EVENT, TOOL_LOOP_RUN_ID: run,
        "session_id": SESSION, TOOL_LOOP_CALLS: len(calls)}}, writer=WRITER)
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": text, "run_id": run}, writer=WRITER)
    outcome = "cut" if cut_at is not None else "spoken"
    store.set_speech_outcome(turn_id, outcome=outcome, writer=WRITER)
    if cut_at is not None:
        store.append("ledger", {"source": "gateway", "json": {
            "event": "speech_outcome_set", "turn_id": turn_id, "run_id": run,
            "outcome": "cut", "spoken_chars": int(cut_at)}}, writer=WRITER)
    return turn_id


# ----------------------------------------------------------------- the shapes


def make_assembler(args: argparse.Namespace, counter: Any) -> Any:
    from brain.context.assembly import ContextAssembler
    from brain.context.history import LAYOUT_PER_TURN, history_ceiling
    from brain.tools.camera import prompt_variables

    asm = ContextAssembler(pathlib.Path(args.prompts), block=args.block,
                           prompt_vars=prompt_variables(None), live=None, history=None,
                           history_max_blocks=history_ceiling(None, args.block),
                           history_layout=LAYOUT_PER_TURN)
    asm.align(counter)
    return asm


def attach(asm: Any, store: Any, shape: str) -> None:
    """A fresh store under the same aligned prefix: a new conversation."""
    from brain.context.assembly import LiveBlockSource
    from brain.context.history import HistorySource

    asm.live = LiveBlockSource(store)
    asm.history = (Hold577(store) if shape == "577"
                   else HistorySource(store, tail=shape in ("new", "583"),
                                      #: BRIEF 583: the tail's bound, about a block.
                                      tail_tokens=asm.block if shape == "583" else 0))
    asm.histories.clear()


def _hold577_class() -> Any:
    from brain.context import history as h

    class _Hold577(h.HistorySource):
        """577 (351abd244) as it was, for comparison: the tail held by its own
        bound (idle gap, arrival, 8 lines), tool runs and promises IN the
        tail, a cut line ending in a dash, the context in the system."""

        TAIL_MAX = 8

        def __init__(self, store: Any) -> None:
            super().__init__(store, tail=True)

        def hold_tail(self, history: Any, *, now: float | None = None,
                      held: Any = None) -> int:
            # 793's read-ahead `held` is not 577's: 577 read its own tail.
            try:
                rows = self.store.query("turns", where={
                    "session_id": history.session_id, "id": {">": int(history.boundary_seq)}},
                    order="id desc", limit=h.TAIL_SCAN)
            except Exception:  # noqa: BLE001
                return history.hold_from
            if not rows:
                return history.hold_from
            start = tail_start_577(list(reversed(rows)), now=time.time() if now is None
                                   else float(now), robot_label=history.robot_label)
            history.hold_from = max(history.hold_from, start, history.last_row_id + 1)
            return history.hold_from

        def tail(self, history: Any) -> list[Any]:
            lines = super().tail(history)
            return [h.TailLine(x.row_id, x.run_id, x.role,
                               x.content + ("—" if x.cut else ""), x.at, x.his,
                               source=x.source, cut=x.cut) for x in lines]

    return _Hold577


def Hold577(store: Any) -> Any:  # noqa: N802 - a class, made late
    return _hold577_class()(store)


def tail_start_577(rows: Sequence[Mapping[str, Any]], *, now: float, robot_label: str) -> int:
    """577's `tail_start` (351abd244), verbatim in its rules."""
    from brain.context import history as h
    from brain.row_keys import HIS_TURN_SOURCES

    newest = max(int(r.get("id") or 0) for r in rows)
    arrival = max((int(r.get("id") or 0) for r in rows if r.get("role") == "user"
                   and r.get("source") == h.PRESENCE_SOURCE), default=0)
    lines = h.tail_lines(rows, robot_label=robot_label)
    hand = 0
    for line in reversed(lines):
        if line.role == "assistant" or not line.his:
            break
        hand += 1
    body = lines[:len(lines) - hand] if hand else list(lines)
    ref = next((x.at for x in lines[len(body):] if x.at is not None), now)
    kept: list[Any] = []
    for line in reversed(body):
        if len(kept) >= 8 or line.row_id < arrival:
            break
        if line.at is not None and ref - line.at > h.TAIL_IDLE_S:
            break
        kept.append(line)
        if line.at is not None:
            ref = line.at
    kept.reverse()
    asked = {x.run_id for x in kept if x.role == "user" and x.run_id}
    his_runs = {str(r.get("run_id")) for r in rows if r.get("role") == "user"
                and r.get("run_id") and str(r.get("source") or "") in HIS_TURN_SOURCES}
    while kept and kept[0].role == "assistant" and kept[0].run_id in his_runs \
            and kept[0].run_id not in asked:
        kept.pop(0)
    if not kept:
        return newest + 1
    first = kept[0]
    note = min((int(r.get("id") or 0) for r in rows if first.run_id
                and str(r.get("run_id") or "") == first.run_id), default=first.row_id)
    return min(first.row_id, note)


def build(asm: Any, shape: str, words: str, now: float, *, sealed: bool = False) -> Any:
    """The request's messages for `shape`, from the brain's own assembler."""
    from brain.context.assembly import SYSTEM_CONTEXT_DELIM, SYSTEM_CONTEXT_SLOT
    from brain.context.blocks import render_tail

    built = asm.build(words, speaker="Ryan" if words else None, session_id=SESSION,
                      now=now, sealed_only=sealed)
    if shape != "577":
        return built.messages, built
    region = asm.histories.get(SESSION)
    system = built.messages[0]["content"]
    if sealed:
        return [{"role": "system", "content": system},
                {"role": "user", "content": ""}], built
    lines = asm.history.tail(region) if region is not None else []
    directive = next((b.text for b in built.slots if b.name == SYSTEM_CONTEXT_SLOT), "")
    if directive.strip():
        system += SYSTEM_CONTEXT_DELIM + directive.strip()
    context = render_tail([b for b in built.slots if b.name not in (SYSTEM_CONTEXT_SLOT, "user")])
    if lines and context:
        system += "\n\n--- this turn (context for my reply, not said aloud) ---\n" + context
    if not lines:
        return built.messages, built
    messages = [{"role": "system", "content": system},
                *({"role": x.role, "content": x.content} for x in lines),
                {"role": "user", "content": render_tail([b for b in built.slots
                                                         if b.name == "user"])}]
    return messages, built


def seal_and_warm(engine: Engine, asm: Any, shape: str, counter: Any, now: float,
                  tools: Any) -> dict[str, Any]:
    """`Brain.per_turn_seal`: seal if a line joined, then warm, repeated to a
    stable `cached_tokens` (at most three passes) as the brain's reseal and
    tail warms are (`warm_prefix(repeat=True)`, brief 488: one pass does not
    cache the block it ends in)."""
    out: dict[str, Any] = {"sealed": False, "passes": []}
    region = asm.refresh_history(SESSION, now=now)
    if region is not None and region.needs_reseal:
        asm.seal_history(SESSION, counter)
        out["sealed"] = True
    if shape == "583":
        #: BRIEF 583: `Brain.per_turn_seal` pads the system message so it and
        #: the tail through this reply end on a block boundary, then warms.
        out["pad"] = asm.pad_tail(SESSION, counter)
    messages, _ = build(asm, shape, "", now, sealed=True)
    previous = None
    for _ in range(WARM_PASSES):
        warm = engine.chat(messages, tools=tools, max_tokens=8, kind="warm")
        usage = warm.get("usage") or {}
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
        out["passes"].append({"prompt_tokens": usage.get("prompt_tokens"),
                              "cached_tokens": cached, "ms": warm.get("ms"),
                              "error": warm.get("error")})
        if warm.get("error") or cached is None or cached == previous:
            break
        previous = cached
    if shape == "583" and out["passes"] and not out["passes"][-1]["error"]:
        asm.confirm_tail_pad(SESSION)
    return out


# ------------------------------------------------------------------ one turn


def spoken(text: str) -> str:
    from brain.context.emotion_tags import strip_tags

    return re.sub(r"\s+", " ", strip_tags(text)).strip()


def generate(engine: Engine, messages: list[dict[str, Any]], tools: Any, *,
             min_chars: int, budget: int, hold: bool, on_delta: Any = None
             ) -> dict[str, Any]:
    """The hold path's two requests, then the tool loop on stubs. Every
    content delta of every request also goes to `on_delta` (BRIEF 587)."""
    before = engine.metrics()
    prompt_tokens = len(engine.tokenize(messages, tools=tools))
    r1 = engine.chat(messages, tools=tools, max_tokens=budget,
                     abort_min_chars=min_chars if hold else None, on_delta=on_delta)
    after = engine.metrics()
    requests = [r1]
    text = r1["text"]
    last = r1
    if r1["aborted"]:
        produced = len(engine.tokenize(prompt=text))
        last = engine.chat([*messages, {"role": "assistant", "content": text}], tools=tools,
                           max_tokens=max(1, budget - produced), continue_final=True,
                           on_delta=on_delta)
        requests.append(last)
        text += last["text"]
    executed: list[dict[str, Any]] = []
    convo: list[dict[str, Any]] = []
    mark = 0
    for iteration in range(3):
        if not last.get("tool_calls") or last.get("error"):
            break
        assistant = {"role": "assistant", "content": text[mark:], "tool_calls": [
            {"id": c["id"] or f"call_{iteration}_{i}", "type": "function",
             "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
            for i, c in enumerate(last["tool_calls"])]}
        convo.append(assistant)
        for call in assistant["tool_calls"]:
            result = stub_result(call["function"]["name"], call["function"]["arguments"])
            convo.append({"role": "tool", "tool_call_id": call["id"], "content": result})
            executed.append({"name": call["function"]["name"],
                             "arguments": call["function"]["arguments"], "result": result})
        mark = len(text)
        used = len(engine.tokenize(prompt=text)) if text else 0
        if on_delta is not None and text and not text[-1].isspace():
            on_delta(" ")
        last = engine.chat([*messages, *convo], tools=tools, max_tokens=max(1, budget - used),
                           on_delta=on_delta)
        requests.append(last)
        if last["text"] and text and not text[-1].isspace():
            text += " "
        text += last["text"]
    completion = len(engine.tokenize(prompt=text)) if text else 0
    words = spoken(text)
    from brain.context.history import opens_with_promise

    #: A reply of stage tags alone ("[EMOTION:happy] [LOOK:ryan]" to his
    #: "Okay.") is a wordless act the model chose, not a cut: the 583 run's
    #: two "cuts" were that. Counted apart as `wordless`.
    wordless = last.get("finish") == "stop" and bool(text.strip()) and not words
    cut = (last.get("finish") == "stop" and completion < CUT_TOKENS and bool(words)
           and not words.endswith(TERMINAL))
    queries = hits = None
    if before is not None and after is not None:
        queries, hits = after[0] - before[0], after[1] - before[1]
    uncached = None if queries is None else int(queries - hits)
    return {
        "text": text, "spoken": words, "finish": last.get("finish"),
        "completion_tokens": completion, "cut": bool(cut), "wordless": bool(wordless),
        "promise_unkept": bool(opens_with_promise(text) and not executed),
        "tool_calls": executed, "prompt_tokens": prompt_tokens,
        "uncached_tokens": uncached,
        "polluted": queries is None or abs(queries - prompt_tokens) > max(16, 0.02
                                                                         * prompt_tokens),
        "ttft_ms": r1.get("ttft_ms"),
        "requests": [{k: r.get(k) for k in ("finish", "usage", "ttft_ms", "ms", "aborted",
                                            "deltas", "error")} | {
            "text": r.get("text"), "tool_calls": r.get("tool_calls")} for r in requests],
        "error": next((r["error"] for r in requests if r.get("error")), None),
    }


def cut_point(text: str) -> int:
    """Where the bench's barge-in lands: a little past the first clause."""
    from brain.turn.pacing import cut_at_first_clause

    head, _rest = cut_at_first_clause(text)
    said = len(spoken(head or text))
    return max(1, min(len(spoken(text)) - 1, said + 12))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def wire_view(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Messages as written to the raw file: the system message by hash and
    size (it is the same 60 kB every turn), the rest verbatim."""
    out = []
    for m in messages:
        if m.get("role") == "system":
            out.append({"role": "system", "sha": sha(str(m.get("content"))),
                        "chars": len(str(m.get("content")))})
        else:
            out.append(dict(m))
    return out


def run_shape(engine: Engine, args: argparse.Namespace, shape: str, tools: Any,
              counter: Any, root: pathlib.Path, raw: Any, deadline: float,
              tts: Any = None) -> list[dict]:
    from brain.turn.pacing import PacingConfig

    min_chars = (args.first_min_chars if args.first_min_chars is not None
                 else PacingConfig().first_clause_min_chars)
    asm = make_assembler(args, counter)
    rows: list[dict[str, Any]] = []
    clock = Clock(time.time() - 6 * 3600)
    runs = SCRIPT[: args.runs] if args.runs else SCRIPT
    for r_index, script in enumerate(runs):
        clock.now += RUN_GAP_S
        store = open_temp_store(root, f"{shape}-run{r_index}")
        with virtual_time(clock):
            attach(asm, store, shape)
            for t_index, step in enumerate(script):
                if time.monotonic() > deadline:
                    print(f"[{shape}] time budget spent; stopping at run {r_index} "
                          f"step {t_index}", file=sys.stderr)
                    store.close()
                    return rows
                clock.now += TURN_GAP_S
                run = f"b{r_index}_{t_index}"
                if step[0] == "robot":
                    robot_run(store, run, step[1], step[2])
                    seal_and_warm(engine, asm, shape, counter, clock.now, tools)
                    continue
                kind, words = step[0], step[1]
                his_row(store, run, words)
                messages, _built = build(asm, shape, words, clock.now)
                #: BRIEF 587: the reply's speech, cut and synthesised as the
                #: driven session does, while the model streams it.
                speech = tts.begin(f"{shape}-r{r_index}.{t_index}", kind) if tts else None
                result = generate(engine, messages, tools, min_chars=min_chars,
                                  budget=args.max_tokens, hold=args.pacing == "hold",
                                  on_delta=speech.feed if speech else None)
                if speech is not None:
                    speech.terminal()
                clock.now += 4.0
                cut_at = cut_point(result["text"]) if kind == "cut" and result["text"] else None
                reply_rows(store, run, result["text"], result["tool_calls"], cut_at=cut_at)
                warm = seal_and_warm(engine, asm, shape, counter, clock.now, tools)
                row = {"shape": shape, "run": r_index, "step": t_index, "kind": kind,
                       "words": words, "barged_at_chars": cut_at, "warm": warm,
                       "roles": [m["role"] for m in messages], **result}
                if speech is not None:
                    row["tts"] = speech.wait(result)
                rows.append(row)
                raw.write(json.dumps({**row, "messages": wire_view(messages)}) + "\n")
                raw.flush()
                flag = " CUT" if result["cut"] else ""
                flag += " PROMISE-UNKEPT" if result["promise_unkept"] else ""
                if speech is not None:
                    flag += (f" tts_fb={row['tts'].get('tts_first_byte_ms')}ms"
                             f" rtf={row['tts'].get('clause0_rtf')}")
                print(f"[{shape}] r{r_index}.{t_index} uncached={result['uncached_tokens']} "
                      f"ttft={result['ttft_ms']}ms tok={result['completion_tokens']} "
                      f"{result['finish']}{flag}: {result['spoken'][:70]!r}", flush=True)
        store.close()
    return rows


# --------------------------------------------------------------- the renders


def read_live_window(path: pathlib.Path, window: tuple[str, str]) -> dict[str, list[dict]]:
    """The live window's rows, read through a `mode=ro` URI (SQLite refuses to
    write through it): `reachy`'s turns, their tool calls, their cut points."""
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        turns = [dict(r) for r in conn.execute(
            "select id, ts, session_id, role, text, speaker, source, run_id, speech_outcome "
            "from turns where session_id = 'reachy' and ts >= ? and ts <= ? order by id",
            window)]
        runs = sorted({t["run_id"] for t in turns if t["run_id"]})
        calls = []
        for run in runs:
            calls += [dict(r) for r in conn.execute(
                "select run_id, name, arguments, result from tool_calls where run_id = ?",
                (run,))]
        cuts = [dict(r) for r in conn.execute(
            "select ts, json from ledger where source = 'gateway' and "
            "json_extract(json, '$.event') = 'speech_outcome_set' and ts >= ? and ts <= ?",
            window)]
    finally:
        conn.close()
    return {"turns": turns, "tool_calls": calls, "cuts": cuts}


def render_prompt(engine: Engine, messages: list[dict[str, Any]], tools: Any, *,
                  continue_final: bool = False) -> str:
    return engine.detokenize(engine.tokenize(messages, tools=tools,
                                             continue_final=continue_final))


def render_live(engine: Engine, args: argparse.Namespace, tools: Any, counter: Any,
                root: pathlib.Path, out: pathlib.Path, shapes: Sequence[str], *,
                replay: Sequence[str] = (), raw: Any = None, min_chars: int = 0,
                deadline: float = float("inf")) -> list[dict[str, Any]]:
    """Every turn of his in the live window, as each shape would have sent it,
    through the engine's own template; and the continuation after the reply's
    first clause, which is the request whose `stop` 581 counted.

    THE REPLAY (shapes in `replay`): at each of those turns the shape's
    request is also SENT, from the live conversation exactly as it stood (the
    live rows, the live replies, the live promises and cut lines, never the
    model's new reply), so "does this shape cut where 577 cut live" is asked
    of the live context itself and not of the bench's script."""
    from brain.turn.pacing import cut_at_first_clause

    live = read_live_window(pathlib.Path(args.live_db).expanduser(), args.window)
    (out / "render").mkdir(parents=True, exist_ok=True)
    (out / "render" / "live-window.json").write_text(json.dumps(live, indent=1, default=str))
    turns = live["turns"]
    replies = {t["run_id"]: t for t in turns if t["role"] == "assistant" and t["run_id"]}
    index = []
    rows: list[dict[str, Any]] = []
    for shape in list(dict.fromkeys([*shapes, *replay])):
        asm = make_assembler(args, counter)
        store = open_temp_store(root, f"render-{shape}")
        clock = Clock(0.0)
        cuts = {}
        for entry in live["cuts"]:
            body = json.loads(entry["json"])
            if body.get("outcome") == "cut" and body.get("turn_id"):
                cuts[int(body["turn_id"])] = body.get("spoken_chars")
        with virtual_time(clock):
            attach(asm, store, shape)
            id_map: dict[int, int] = {}
            for row in turns:
                clock.now = dt.datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).timestamp()
                fields = {k: row[k] for k in ("role", "text", "speaker", "source", "run_id")
                          if row[k] is not None}
                his = row["role"] == "user" and row["source"] in ("voice", "web")
                if his:
                    #: His name, as the binder resolved it live (the temp store
                    #: has no bindings, so the raw tag would be his label).
                    fields["speaker"] = "Ryan"
                new_id = store.append("turns", {"session_id": SESSION, **fields}, writer=WRITER)
                id_map[row["id"]] = new_id
                if row["role"] == "assistant":
                    for call in live["tool_calls"]:
                        if call["run_id"] == row["run_id"]:
                            store.append("tool_calls", {
                                "run_id": call["run_id"], "name": call["name"],
                                "arguments": as_json(call["arguments"]),
                                "result": as_json(call["result"]), "ms": 1}, writer=WRITER)
                    if row["speech_outcome"]:
                        store.set_speech_outcome(new_id, outcome=row["speech_outcome"],
                                                 writer=WRITER)
                    if row["id"] in cuts and cuts[row["id"]] is not None:
                        store.append("ledger", {"source": "gateway", "json": {
                            "event": "speech_outcome_set", "turn_id": new_id,
                            "outcome": "cut", "spoken_chars": cuts[row["id"]]}},
                            writer=WRITER)
                    if shape in replay and time.monotonic() < deadline:
                        #: As the brain does after a reply: seal, pad, warm. Run
                        #: 583's replay skipped the warm, so every turn re-read
                        #: the block its unwarmed pad sat in (1664 uncached).
                        seal_and_warm(engine, asm, shape, counter, clock.now, tools)
                    else:
                        region = asm.refresh_history(SESSION, now=clock.now)
                        if region is not None and region.needs_reseal:
                            asm.seal_history(SESSION, counter)
                        if shape == "583":
                            asm.pad_tail(SESSION, counter)
                            asm.confirm_tail_pad(SESSION)
                    continue
                if not his:
                    continue
                messages, _built = build(asm, shape, row["text"] or "", clock.now)
                answer = replies.get(row["run_id"])
                said = (answer or {}).get("text") or ""
                if shape in replay and time.monotonic() < deadline:
                    result = generate(engine, messages, tools, min_chars=min_chars,
                                      budget=args.max_tokens, hold=args.pacing == "hold")
                    entry = {"shape": shape, "replay": True, "run": "live",
                             "step": row["id"], "kind": "his", "words": row["text"],
                             "live_reply": said, "roles": [m["role"] for m in messages],
                             **result}
                    rows.append(entry)
                    if raw is not None:
                        raw.write(json.dumps({**entry, "messages": wire_view(messages)}) + "\n")
                        raw.flush()
                    flag = " CUT" if result["cut"] else ""
                    flag += " PROMISE-UNKEPT" if result["promise_unkept"] else ""
                    print(f"[{shape} replay] {row['id']} tok={result['completion_tokens']}"
                          f"{flag}: {result['spoken'][:70]!r}", flush=True)
                if shape not in shapes:
                    continue
                name = f"{shape}-turn{row['id']}"
                (out / "render" / f"{name}.messages.json").write_text(
                    json.dumps(wire_view(messages), indent=1))
                text = render_prompt(engine, messages, tools)
                (out / "render" / f"{name}.prompt.txt").write_text(text)
                head = cut_at_first_clause(said)[0] or said
                if head:
                    cont = render_prompt(engine, [*messages, {"role": "assistant",
                                                              "content": head}],
                                         tools, continue_final=True)
                    (out / "render" / f"{name}.req2.txt").write_text(cont[-4000:])
                tail_at = text.find(messages[0]["content"][-200:]) if messages else -1
                (out / "render" / f"{name}.tail.txt").write_text(
                    text[tail_at:] if tail_at >= 0 else text[-6000:])
                index.append({"shape": shape, "turn_id": row["id"], "words": row["text"],
                              "reply": said, "reply_spoken": spoken(said),
                              "reply_cut_like": bool(said) and not spoken(said).endswith(
                                  TERMINAL),
                              "roles": [m["role"] for m in messages],
                              "prompt_tokens": len(engine.tokenize(messages, tools=tools))})
        store.close()
    with (out / "render" / "index.jsonl").open("w") as fh:
        for entry in index:
            fh.write(json.dumps(entry) + "\n")
    print(f"render: {len(index)} prompts under {out / 'render'}")
    return rows


# ------------------------------------------------------------------ the summary


def summarise(rows: list[dict[str, Any]], shape: str, *, replay: bool = False
              ) -> dict[str, Any]:
    mine = [r for r in rows if r["shape"] == shape and bool(r.get("replay")) == replay]
    clean = [r for r in mine if not r["polluted"] and r["uncached_tokens"] is not None]

    def stats(values: list[float]) -> dict[str, Any]:
        if not values:
            return {"n": 0}
        values = sorted(values)
        return {"n": len(values), "median": statistics.median(values),
                "mean": round(statistics.fmean(values), 1),
                "p90": values[min(len(values) - 1, int(0.9 * len(values)))],
                "max": values[-1]}

    return {
        "shape": shape + (" (live replay)" if replay else ""), "turns": len(mine),
        "cut": [f"r{r['run']}.{r['step']} {r['words']!r} -> {r['spoken']!r} "
                f"({r['completion_tokens']} tok)" for r in mine if r["cut"]],
        "wordless": [f"r{r['run']}.{r['step']} {r['words']!r} -> {r['text']!r}"
                     for r in mine if r.get("wordless")],
        "promise_unkept": [f"r{r['run']}.{r['step']} {r['spoken']!r}" for r in mine
                           if r["promise_unkept"]],
        "errors": [f"r{r['run']}.{r['step']} {r['error']}" for r in mine if r.get("error")],
        "uncached_tokens": stats([float(r["uncached_tokens"]) for r in clean]),
        "ttft_ms": stats([float(r["ttft_ms"]) for r in clean if r["ttft_ms"] is not None]),
        "polluted": sum(1 for r in mine if r["polluted"]),
        "per_turn": [(f"r{r['run']}.{r['step']}", r["uncached_tokens"], r["ttft_ms"])
                     for r in mine],
    }


def main(argv: Sequence[str] | None = None, *, tts: Any = None) -> int:
    """`tts` (BRIEF 587, `tools/bench_587.py`): a speech bench whose `begin`
    is called per scripted turn; its `summary(rows)` joins the summary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--engine", default="http://127.0.0.1:18300")
    parser.add_argument("--out", required=True)
    parser.add_argument("--shapes", default="baseline,new",
                        help="comma list of baseline, new (582), 583, 577")
    parser.add_argument("--render-shapes", default="baseline,577,new")
    parser.add_argument("--prompts", default=str(pathlib.Path(__file__).resolve().parents[1]
                                                 / "prompts"))
    parser.add_argument("--block", type=int, default=1600,
                        help="the engine's attention block (BRAIN_PREFIX_BLOCK)")
    parser.add_argument("--live-db", default=str(LIVE_DB))
    parser.add_argument("--window", nargs=2, default=list(DEFAULT_WINDOW),
                        metavar=("FROM_TS", "TO_TS"))
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--render-only", action="store_true")
    parser.add_argument("--no-replay", action="store_true",
                        help="render the live window without sending its turns")
    parser.add_argument("--runs", type=int, default=0, help="first N runs only (0: all)")
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--priority", type=int, default=1)
    parser.add_argument("--pacing", choices=("hold", "off"), default="hold")
    parser.add_argument("--first-min-chars", type=int, default=None)
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--top-p", type=float)
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--min-p", type=float)
    parser.add_argument("--presence-penalty", type=float)
    parser.add_argument("--max-minutes", type=float, default=25.0)
    args = parser.parse_args(argv)
    assert SESSION not in LIVE_SESSIONS
    out = pathlib.Path(args.out).expanduser().resolve()
    if LIVE_DB.parent.resolve() in (out, *out.parents):
        raise SystemExit("refusing: --out is inside the live store's directory")
    out.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.max_minutes * 60
    sampling = {k: v for k, v in (("temperature", args.temperature), ("top_p", args.top_p),
                                  ("top_k", args.top_k), ("min_p", args.min_p),
                                  ("presence_penalty", args.presence_penalty)) if v is not None}
    engine = Engine(args.engine, priority=args.priority, sampling=sampling,
                    thinking=args.thinking)
    from brain.context import tier_a_counter

    started = time.time()
    with tempfile.TemporaryDirectory(prefix="bench582-") as tmp:
        root = pathlib.Path(tmp)
        spec_store = open_temp_store(root, "specs")
        tools = bench_tool_specs(spec_store)
        spec_store.close()
        counter = tier_a_counter(engine.url, engine.model, tools=tools or None,
                                 enable_thinking=args.thinking)
        meta = {"engine": engine.url, "model": engine.model, "block": args.block,
                "tts": tts.meta() if tts is not None else None,
                "tools": [t.get("function", {}).get("name") for t in tools],
                "sampling": sampling, "thinking": args.thinking, "pacing": args.pacing,
                "priority": args.priority, "session": SESSION, "argv": sys.argv,
                "started": dt.datetime.now(dt.UTC).isoformat()}
        (out / "meta.json").write_text(json.dumps(meta, indent=1))
        print(f"engine {engine.url} model {engine.model}; {len(tools)} tool specs; "
              f"block {args.block}")
        from brain.turn.pacing import PacingConfig

        min_chars = (args.first_min_chars if args.first_min_chars is not None
                     else PacingConfig().first_clause_min_chars)
        shapes = [s for s in args.shapes.split(",") if s]
        rows: list[dict[str, Any]] = []
        with (out / "turns.jsonl").open("w") as raw:
            if not args.no_render:
                rows += render_live(engine, args, tools or None, counter, root, out,
                                    [s for s in args.render_shapes.split(",") if s],
                                    replay=[] if args.no_replay else shapes, raw=raw,
                                    min_chars=min_chars, deadline=deadline)
            if not args.render_only:
                for shape in shapes:
                    rows += run_shape(engine, args, shape, tools or None, counter, root,
                                      raw, deadline, tts=tts)
        blocks = [summarise(rows, s) for s in shapes]
        blocks += [summarise(rows, s, replay=True) for s in shapes
                   if any(r.get("replay") and r["shape"] == s for r in rows)]
        summary = {"shapes": blocks, "calls": engine.calls,
                   "minutes": round((time.time() - started) / 60, 2)}
        if tts is not None:
            summary["tts"] = tts.summary(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    for block in summary["shapes"]:
        print(f"\n== {block['shape']}: {block['turns']} turns, {len(block['cut'])} cut, "
              f"{len(block['wordless'])} wordless, "
              f"{len(block['promise_unkept'])} promises unkept, {block['polluted']} polluted")
        for line in block["cut"] + block["promise_unkept"] + block["errors"]:
            print(f"   {line}")
        print(f"   uncached tokens {block['uncached_tokens']}")
        print(f"   ttft ms         {block['ttft_ms']}")
    if tts is not None:
        print("\n== tts\n" + json.dumps(summary["tts"], indent=1))
    print(f"\ncalls {engine.calls}; {summary['minutes']} min; raw under {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
