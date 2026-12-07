"""The launcher of a position pass (BRIEF 762, landing O1).

`docs/research/reasoned-opinions-design-2026-12-02.md` section 3: "launched
from a held want the way `_held_goal_step` launches a goal's step". The want
is `position:<page id>` (`mind.position.want`, at most one at a time), held
in `inner_life.held_wants`; a mull that it raised runs `held_position`, after
the goal step and the day proposal had nothing to do.

THE TWO CALLS ARE TIER A JSON CALLS OF THEIR OWN (`gateway_ask`): one system
message and one user message from `mind.position`, no tools, no prefix id,
so neither sees the shared head's conversation or a memory tool. BRIEF 865:
the reasoner is the robot. Both open with its soul as the mull's head carries
it (`MindLoop.soul`, the assembler's loaded `## SOUL.md` section through
`bootstrap.soul_section`), and both carry how it is right now in short
(`state_lines`: the mood line's short form, the Self block's rest line, the
first item of its On my mind), muted, before the rows. The one search for
the other side goes through the brain's own tool registry
(`MindLoop.music_tool`, the loop's one call into it), as a turn's
`web_search` would. Both run inside the mull's deferrable scope: a reply
coming aborts them, and the step-1 position already stored stays untested.

Nothing here speaks: the pass leaves a page field and a ledger row.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from mind import position as position_engine

from ..gateway import JsonRequest
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.position_pass")

WANT_KIND = position_engine.WANT_KIND
#: Tier A: the design's reasoner (section 3), in the card writer's shape.
TIER = "a"
#: Ambient priority, as `taste_verdict` sends on Tier A.
PRIORITY = 1
#: WORKING VALUE: a 900-token JSON reply on Tier A, with room.
DEADLINE_S = 120.0
SEARCH_RESULTS = position_engine.HITS_MAX

_HIT = re.compile(r"^-\s*(?P<text>.*?)\s*\[(?P<url>https?://[^\]\s]+)\]\s*$")


def want_keys(store: Any, now: float) -> list[str]:
    """`held_wants`'s position key: `[position:<pid>]` or `[]`. Never raises.
    It runs inside the social moment's tick, on the loop: it reads nothing,
    and the page rows are read on a worker thread (`position.want_cached`)."""
    try:
        pid = position_engine.want_cached(store, float(now))
    except Exception:  # noqa: BLE001 - an unreadable want holds nothing
        log.warning("position_pass: the want could not be read", exc_info=True)
        return []
    return [f"{WANT_KIND}:{pid}"] if pid else []


def gateway_ask(gateway: Any, *, session_id: str = "") -> Any:
    """One Tier A `complete_json` per call: the messages `mind.position`
    wrote and nothing else. BRIEF 866: `session_id` tags a bench caller's
    calls (the catch-up's), never the robot's session."""
    extra = {"session_id": session_id} if session_id else {}

    async def ask(messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any], *,
                  schema_name: str, consumer: str, max_tokens: int) -> Mapping[str, Any]:
        return await gateway.complete_json(JsonRequest(
            tier=TIER, priority=PRIORITY, deadline_s=DEADLINE_S,
            messages=[dict(m) for m in messages], schema=schema, schema_name=schema_name,
            max_tokens=max_tokens,
            #: BRIEF 721: a faculty's pass is the robot thinking.
            **_sampling.request_kwargs(_sampling.THINKING),
            tags={"consumer": consumer, **extra}))

    return ask


def state_lines(store: Any, now: float) -> list[str]:
    """BRIEF 865 (amendment): how it is right now, in one or two lines, from
    the blocks a turn's prompt already builds: the mood line's SHORT form
    (`mood.short_line`, the one composer without its cause notes or its
    "again and again"), the Self block's rest line (`self_block.one_line`),
    and the first thing on its mind (`blocks.on_my_mind_items` over
    `prelude.on_my_mind_rows`). Off the loop (`position.run` threads it).
    Never raises."""
    from mind import mood

    from ..context import blocks, prelude, self_block

    def json_of(key: str) -> Any:
        try:
            row = store.get("state", key)
        except Exception:  # noqa: BLE001 - an unread row is no line
            return None
        return (row or {}).get("json") if isinstance(row, Mapping) else None

    first = [mood.short_line(json_of(mood.STATE))]
    first.append(self_block.one_line("rest", {self_block.REST_KEY: json_of(
        self_block.REST_KEY)}, now=now))
    out = [self_block.JOIN.join(x for x in first if x)]
    try:
        preocc, curious, _goal, _intent = blocks.on_my_mind_items(
            prelude.on_my_mind_rows(store, now=now), now)
        held = [*preocc, *curious][:1]
    except Exception:  # noqa: BLE001
        log.warning("position_pass: what is on its mind could not be read", exc_info=True)
        held = []
    if held:
        out.append(f"Still on my mind: {held[0]}")
    return [x for x in out if x]


def soul_of(mind: Any) -> Any:
    """`MindLoop.soul` (late-bound by `app.py`), or None."""
    soul = getattr(mind, "soul", None)
    return soul if callable(soul) else None


def hits_of(result: Mapping[str, Any] | None) -> list[dict[str, str]]:
    """A `web_search` result's lines (`- title: body [href]`) as hits. Pure."""
    if not isinstance(result, Mapping) or not result.get("ok"):
        return []
    out = []
    for line in str(result.get("text") or "").splitlines():
        found = _HIT.match(line.strip())
        if found and found.group("text"):
            out.append({"text": found.group("text"), "url": found.group("url")})
    return out


def tool_search(tool: Any) -> Any:
    """The one search, through the brain's tool registry, or None."""
    if tool is None:
        return None

    async def search(query: str) -> list[dict[str, str]]:
        return hits_of(await tool("web_search", {"query": query,
                                                 "max_results": SEARCH_RESULTS}))

    return search


async def held_position(inner: Any, now: float, wants: Sequence[str]
                        ) -> tuple[dict[str, Any] | None, str]:
    """A position want raised this mull: one pass on that page. `(None, "")`
    when none is held, nothing ran, or no model answered (the mull is then
    the ordinary pass). Never raises but a cancel."""
    pid = next((k.partition(":")[2] for k in wants
                if k.partition(":")[0] == WANT_KIND and k.partition(":")[2]), "")
    mind = getattr(inner, "mind", None)
    gateway = getattr(mind, "gateway", None)
    if not pid or gateway is None:
        return None, ""
    try:
        out = await position_engine.run(
            inner.store, pid, ask=gateway_ask(gateway),
            search=tool_search(getattr(mind, "music_tool", None)), now=now,
            self_block=soul_of(mind), state_lines=state_lines)
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - a missed pass is the old mull
        log.warning("position_pass: the pass on %s raised", pid, exc_info=True)
        return None, ""
    if out.get("outcome") in ("busy", "unreachable"):
        return None, ""
    #: `run_id` set: the mull's row says it ran and spends the want. No gist:
    #: an untested claim never reaches the frame the next mull is shown.
    return {"trigger": WANT_KIND, "position": {k: v for k, v in out.items()
                                                if k != "position"},
            "advanced": out.get("outcome") in ("formed", position_engine.HELD,
                                               position_engine.REVISED,
                                               position_engine.UNTESTED),
            "discharged": False, "run_id": f"{WANT_KIND}:{pid}"}, ""


def talk_of(span: Sequence[tuple[float, Mapping[str, Any]]]) -> list[dict[str, Any]]:
    """BRIEF O2: the ended talk's lines `{id, his, text}`, OLDEST FIRST, from
    `deliver.conversation_rows` (newest first): a turn of his by
    `deliver.is_his_turn`, the robot's by its role; any other row (an
    internal wake, a turn of nobody's) is no line. Pure."""
    from . import deliver

    out = []
    for _at, row in reversed(list(span or ())):
        text = " ".join(str(row.get("text") or "").split())
        if not text or row.get("id") is None:
            continue
        his = deliver.is_his_turn(row)
        if his or row.get("role") == "assistant":
            out.append({"id": int(row["id"]), "his": his, "text": text})
    return out


def rode_in_talk(store: Any, span: Sequence[tuple[float, Mapping[str, Any]]]
                 ) -> dict[str, bool]:
    """BRIEF 867: `{page id: its view rode}` for every page whose card or
    view rode into a reply of the ended talk: the `late_context` rows
    (`pages_rode`, `views_rode`) of the talk's own runs, read from the talk's
    first turn on. Never raises."""
    from ..turn import late_context as _late

    runs = {str(row.get("run_id")) for _at, row in span or ()
            if row.get("role") == "assistant" and row.get("run_id")}
    stamps = [str(row.get("ts")) for _at, row in span or () if row.get("ts")]
    if not runs or not stamps:
        return {}
    try:
        rows = store.query("ledger", where={"source": _late.LEDGER_SOURCE,
                                            "ts": {">=": min(stamps)}}, order="id asc")
    except Exception:  # noqa: BLE001 - no read is no ride
        log.warning("position_pass: the talk's context rows could not be read",
                    exc_info=True)
        return {}
    out: dict[str, bool] = {}
    for row in rows or ():
        body = row.get("json") if isinstance(row, Mapping) else None
        if not isinstance(body, Mapping) or body.get("event") != _late.LEDGER_EVENT \
                or str(body.get("run_id") or "") not in runs:
            continue
        for pid in body.get("pages_rode") or ():
            out.setdefault(str(pid), False)
        for pid in body.get("views_rode") or ():
            out[str(pid)] = True
    return out


async def tag_talk(inner: Any, now: float) -> dict[str, Any] | None:
    """BRIEF O2: THE ONCE-A-TALK TAGGING, run by the ended pass
    (`InnerLife`, trigger `conversation_ended`). The talk is the span that
    pass is shown: `deliver.conversation_rows` anchored at the scene's end
    (`InnerLife._ended_at`), its start found by the turns' own gaps
    (`CONVERSATION_GAP_S`). Its tag calls are Tier A JSON calls of this
    module's (`gateway_ask`). None when nothing could run. Never raises but
    a cancel."""
    from . import deliver

    mind = getattr(inner, "mind", None)
    gateway = getattr(mind, "gateway", None)
    store = getattr(inner, "store", None)
    if gateway is None or store is None:
        return None
    try:
        ended = inner._ended_at(now)
        span = await asyncio.to_thread(deliver.conversation_rows, store, now=now,
                                       anchor=ended)
        #: BRIEF 867: the pages that rode in this talk, for the pick, the
        #: telling's weight and a concession's told outcome.
        rode = await asyncio.to_thread(rode_in_talk, store, span)
        return await position_engine.tag_talk(store, talk_of(span),
                                              ask=gateway_ask(gateway), now=now, rode=rode)
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - a missed tagging never costs the pass
        log.warning("position_pass: the talk could not be tagged", exc_info=True)
        return None


__all__ = ["DEADLINE_S", "PRIORITY", "TIER", "WANT_KIND", "gateway_ask", "held_position",
           "hits_of", "rode_in_talk", "soul_of", "state_lines", "tag_talk", "talk_of",
           "tool_search",
           "want_keys"]
