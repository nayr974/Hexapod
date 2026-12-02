"""BRIEF 711 (b): the one Tier B question, asked when a curiosity FIRST stands
on the agenda as a candidate to raise -- never when it is minted, never on the
voice path.

"Does it join something the robot already holds (an open topic, a goal, an
opinion, his page)?", 0 to 2 with one line of why, kept on the curiosity's
own row and in `mind.ask_worth` (`mind/worth.py`, `note_joins`), where the
gate's crossing reads it as a factor within `worth.JOINS_RANGE`. A low score
is never a veto. Part 1 found this one of its four questions carrying the
signal (Spearman 0.33 against his response, n 41; 0.49 on the curiosities
alone); the other three are not asked and no four-question scale is built.

Lives brain-side for `want_taste`'s reason: `mind` has no model client. ONE
call a tick (the inner life's minute), behind the speech hold. A failed call
is not an answer: nothing is kept and the next tick asks again.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from mind.common import read_state

from mind import worth

log = logging.getLogger(__name__)

TIER = "b"
PRIORITY = 1
DEADLINE_S = 8.0
#: BRIEF 721: sampled as JUDGING (`turn/sampling.py`, `TABLE`); no temperature of its own.
MAX_TOKENS = 120
CONSUMER = "ask_worth.joins"
#: How much of what it holds is shown beside the question.
HELD_SHOWN = 12
TEXT_CHARS = 200

SYSTEM = (
    "You judge one question a home robot wants to ask its owner, Ryan. Answer one "
    "thing only: does the question join something the robot ALREADY HOLDS -- an open "
    "topic it is thinking about, one of its goals, one of its opinions, or what it "
    "knows of Ryan? 2 = plainly builds on something listed; 1 = loosely; 0 = it stands "
    "alone (a stray glimpse or a stray phrase). Judge only from what is given. Name "
    "the numbered line it builds on, or 0 when none. Answer with one JSON object: "
    "{\"joins\": 0|1|2, \"line\": <number or 0>, \"why\": \"<one short line>\"}.")

SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "properties": {"joins": {"type": "integer", "enum": [0, 1, 2]},
                   #: BRIEF 726: the numbered held line it builds on, 0 for none.
                   "line": {"type": "integer", "minimum": 0},
                   "why": {"type": "string"}},
    "required": ["joins", "line", "why"]}


def held(store: Any, *, skip: str = "") -> dict[str, list[str]]:
    """What it already holds, as short lines: open topics (questions), goals,
    opinions, and its page on him. Never raises."""
    from mind import curiosity

    from . import want_taste

    out: dict[str, list[str]] = {"topics": [], "goals": [], "opinions": [], "him": []}
    try:
        #: BRIEF 726: a glimpse never joins a glimpse: an open row resting on
        #: the camera alone is not something it holds for this question.
        rows = [(k, r) for k, r in curiosity.open_rows(store) if k != skip]
        rows.sort(key=lambda kr: -float(kr[1].get("salience") or 0.0))
        for k, r in rows:
            if len(out["topics"]) >= HELD_SHOWN:
                break
            #: BRIEF 741b (3): nor its own line about what the camera saw.
            if not worth.camera_only(store, r, k) and not worth.own_line_seen(store, r):
                out["topics"].append(str(r.get("question") or "")[:TEXT_CHARS])
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the open topics were not read", exc_info=True)
    try:
        goals = read_state(store, "mind.goals") or {}
        out["goals"] = [str(g.get("title") or "")[:TEXT_CHARS]
                        for g in (goals.get("goals") or ())[:HELD_SHOWN] if isinstance(g, Mapping)]
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the goals were not read", exc_info=True)
    try:
        ops = want_taste.opinions(store)
        out["opinions"] = [str(v.get("target") or k)[:TEXT_CHARS]
                           for k, v in list(ops.items())[:HELD_SHOWN]]
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the opinions were not read", exc_info=True)
    try:
        people = read_state(store, "mind.people") or {}
        ryan = ((people.get("people") or {}).get("ryan") or {})
        facts = ryan.get("facts") or ryan.get("told") or ()
        out["him"] = [str(f.get("text") if isinstance(f, Mapping) else f)[:TEXT_CHARS]
                      for f in list(facts)[-HELD_SHOWN:]]
    except Exception:  # noqa: BLE001
        log.warning("ask worth: his page was not read", exc_info=True)
    return out


def numbered(holds: Mapping[str, Sequence[str]]) -> list[str]:
    """BRIEF 726: every held line in the order `user_message` numbers them."""
    return [x for name in ("topics", "goals", "opinions", "him")
            for x in (holds.get(name) or ()) if x]


def user_message(question: str, holds: Mapping[str, Sequence[str]]) -> str:
    count = [0]

    def block(name: str, lines: Sequence[str]) -> str:
        lines = [x for x in lines if x]
        out = []
        for x in lines:
            count[0] += 1
            out.append(f"{count[0]}. {x}")
        return f"{name}:\n" + ("\n".join(out) if out else "- (none)")

    return "\n\n".join([
        f"The question it wants to ask Ryan:\n\"{question}\"",
        "What it already holds:",
        block("Open topics it is thinking about", holds.get("topics") or ()),
        block("Its goals", holds.get("goals") or ()),
        block("Its opinions", holds.get("opinions") or ()),
        block("What it knows of Ryan", holds.get("him") or ())])


def read_reply(reply: Any) -> tuple[int, str] | None:
    if not isinstance(reply, Mapping):
        return None
    score = reply.get("joins")
    if isinstance(score, bool) or not isinstance(score, int) or score not in (0, 1, 2):
        return None
    return score, str(reply.get("why") or "")


def held_line(reply: Any, holds: Mapping[str, Sequence[str]]) -> str:
    """BRIEF 726: the held line the answer named, or "" (none, or a number
    out of range)."""
    n = reply.get("line") if isinstance(reply, Mapping) else None
    lines = numbered(holds)
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(lines):
        return ""
    return lines[n - 1]


async def score_new(store: Any, gateway: Any, *, now: float) -> dict[str, Any]:
    """THE TICK: the first curiosity on the agenda not yet asked, asked once.
    Every store read and write is off the loop. Never raises."""
    out: dict[str, Any] = {"scored": 0, "waiting": 0, "error": None}
    try:
        todo = await asyncio.to_thread(worth.unjoined, store)
        out["waiting"] = len(todo)
        if not todo or gateway is None:
            return out
        key, question = todo[0]
        holds = await asyncio.to_thread(held, store, skip=key)
        from ..gateway import JsonRequest
        from ..scheduler.hold import wait_to_start
        from ..turn import sampling as _sampling

        await wait_to_start(getattr(gateway, "ambient_hold", None))
        req = JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": user_message(question, holds)}],
            schema=SCHEMA, schema_name="ask_worth_joins", max_tokens=MAX_TOKENS,
            **_sampling.request_kwargs(_sampling.JUDGING), tags={"consumer": CONSUMER})
        reply = await asyncio.wait_for(gateway.complete_json(req), DEADLINE_S + 1.0)
        got = read_reply(reply)
        if got is None:
            out["error"] = "not an answer"
            return out
        await asyncio.to_thread(worth.note_joins, store, key, got[0], got[1], now=now,
                                held=held_line(reply, holds), question=question)
        out["scored"] = 1
    except Exception as exc:  # noqa: BLE001 - a judgement never costs the tick
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("ask worth: the joins call did not finish (%s)", exc)
    return out


__all__ = ["CONSUMER", "PRIORITY", "SCHEMA", "SYSTEM", "TIER", "held", "held_line", "numbered",
           "read_reply",
           "score_new", "user_message"]
