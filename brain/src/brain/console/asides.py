"""BRIEF 691: the chat log shows how lively the talk is and what it thought of adding.

His words: "I'd like to see the liveliness score or followup log in the console
chat log". Three quiet lines, each drawn under the turn or reply it is about:

`liveliness` (632's `social.engagement` rows)
    after a turn of HIS, the level after it -- the number, a small bar, which
    way it moved and why, in the level's own words (contentful and quick; an
    acknowledgement; a command; a miss; "not now"; a volunteered line spent
    some). A turn that leaves it unchanged at baseline shows nothing.
`afterthought` (646/660's `gateway` `afterthought` rows)
    after a REPLY, the after-reply check when it answered anything but none:
    its kind, the words it bears on, and what became of it -- said, and how
    long after the reply (the follow-up's own `social.act` row, 690's
    outcome); recorded only (a kind that is not live); dropped and why (660's
    `afterthought.dropped` row, or the check's own outcome). `none` is a faint
    mark on the reply's own line.
`remark` (the `social.act` row of a spoken rung)
    a topic turn at a lull (a spoken act at `pause_after_speech`, which is a
    wordless opening unless 632's lull made it a full one) or an unprompted
    remark: what it was, the item it rested on, and 690's outcome in words when
    one was decided and not heard. An afterthought's own follow-up is not one:
    it is the `afterthought` line's "said".

**THREE DEPTHS, ONE SHAPE** (`entry`): `line` (the words drawn), `fields`
(what the line was made from) and `rows` (the stored rows themselves). One
function builds an entry for the live push (`events.asides_tap`) and the load
(`asides`, on `/api/mind/inner_life`), so a page opened later reads the same
lines from the store.

**PLACED BY ROW ID, NEVER BY ARRIVAL.** Each entry names `turn_id`, the
`turns` row it is drawn under, and `id`, the ledger row that orders it among
the others under that turn. The page places it there whenever it arrives, and
holds one whose turn is not drawn yet.

**SESSION-SCOPED.** Each entry carries `session_id`, the session of the turn
it is drawn under (`events.event_session` reads it, so the stream's own scope
applies); an entry whose session cannot be named is not published, and the
load keeps the conversation's only, so no `bench-*` session leaks in.

NO WRITER WAS EDITED: every word here is read off rows the writers already
wrote (`tests/rules/test_691_*` holds the writers unchanged).
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger("brain.console.asides")

LIVELINESS_EVENT = "liveliness"
AFTERTHOUGHT_EVENT = "afterthought"
REMARK_EVENT = "remark"
#: The stream's names for the three lines, in the order the brief gives them.
ASIDE_EVENTS = (LIVELINESS_EVENT, AFTERTHOUGHT_EVENT, REMARK_EVENT)

#: The rows each line is read from: `(ledger source, json event)`. Spelled
#: here so the tap needs no writer imported on the writer's thread; the test
#: holds each equal to its writer's constant.
ENGAGEMENT_SOURCE, ENGAGEMENT_EVENT = "social", "social.engagement"
CHECK_SOURCE, CHECK_EVENT = "gateway", "afterthought"
DROP_EVENT = "afterthought.dropped"
#: BRIEF 693b: an offer's end (`afterthought.SETTLED_EVENT`), how and why.
SETTLED_EVENT = "afterthought.settled"
#: BRIEF 693c: the decider's verdict per offer (`rows.AFTERTHOUGHT_DECISION`).
DECISION_EVENT = "social.afterthought"
ACT_SOURCE, ACT_EVENT = "social", "social.act"
#: `agenda.AFTERTHOUGHT_ORIGIN`: the origin of an afterthought's follow-up.
AFTERTHOUGHT_ORIGIN = "afterthought"
#: `rows.OPENING_PAUSE_AFTER_SPEECH`: wordless unless 632's lull opened it.
LULL_OPENING = "pause_after_speech"
#: `rows.RUNG_WORDS`, `rows.RUNG_OPEN`: the spoken rungs.
SPOKEN_RUNGS = (4, 5)

#: The rows a tap or a load reads, bounded.
CHECK_SCAN = 200
ACT_SCAN = 200
LOAD_MAX = 400
#: Quoted words are kept to this many characters.
QUOTE_CHARS = 120
#: The small bar: this many cells.
BAR_CELLS = 8
#: A rise whose tempo factor came out at least this is "quick" (632's tempo:
#: 1.5 at 3 s or sooner, 1.0 at 15 s or later; 1.25 is about 9 s).
QUICK_TEMPO = 1.25

# ------------------------------------------------------------ the level's words

#: What his turn answered (`engagement.CTX_*`), as a person says it.
_CONTEXT_WORDS = {
    "unprompted": "he started it",
    "volunteered": "answering what it brought up",
    "follow_up": "answering its question",
    "his_task": "inside his own task",
    "reply": "",
}
_MISS_WORDS = {
    "volunteered": "a miss: a brush-off to what it brought up",
    "follow_up": "a miss: no real answer to its question",
    "absent": "a miss: no answer came",
}
_ZERO_WORDS = {
    "told_silent": "“not now”",
    "barge_in_stop": "he cut its line off",
    "muted": "muted",
    "resting": "resting",
}
_REFINED_WORDS = {"liked": "he took it well, so it was lifted",
                  "disliked": "it landed badly, so the rise was taken back"}


def bar(level: Any) -> str:
    """The small bar: `BAR_CELLS` cells, filled to the level. PURE."""
    v = max(0.0, min(1.0, float(level or 0.0)))
    full = int(round(v * BAR_CELLS))
    return "▰" * full + "▱" * (BAR_CELLS - full)


def tempo_of(body: Mapping[str, Any]) -> float | None:
    """The tempo factor a rise was made with, read back from its own row.

    `engagement.rise`: `gained = BASE_RISE x tempo x prompt x (1 + m) x (1 +
    W x t / (1 + t)) x (1 - before)`, with `m` and `t` the momentum and trace
    BEFORE the rise. The row carries `before`, `delta` and the momentum and
    trace AFTER it (`m + 1`, `t + delta`), so the product is the row's own
    evidence, recomputed with the module's own figures. None for a row that
    is not a rise, or that the cap at 1.0 bent. PURE."""
    from mind import engagement as e

    if body.get("move") != e.RISE:
        return None
    try:
        before = float(body["before"])
        delta = float(body["delta"])
        m_before = float(body["momentum"]) - 1.0
        t_before = float(body["trace"]) - delta
    except (KeyError, TypeError, ValueError):
        return None
    if before >= 1.0 or float(body.get("level") or 0.0) >= 1.0 or m_before < 0.0:
        return None
    unit = (e.BASE_RISE * (1.0 + m_before)
            * (1.0 + e.REENGAGE_W * t_before / (1.0 + max(0.0, t_before))))
    if unit <= 0.0:
        return None
    factor = delta / ((1.0 - before) * unit)
    if body.get("why") == e.CTX_UNPROMPTED:
        factor /= e.UNPROMPTED
    return round(factor, 3)


def liveliness_why(body: Mapping[str, Any]) -> str:
    """Why the level moved, in the level's own words. PURE."""
    move = str(body.get("move") or "")
    why = str(body.get("why") or "")
    if move == "rise":
        tempo = tempo_of(body)
        said = "contentful and quick" if tempo is not None and tempo >= QUICK_TEMPO \
            else "contentful"
        ctx = _CONTEXT_WORDS.get(why, "")
        return said + (", " + ctx if ctx else "")
    if move == "neutral":
        if why == "command":
            return "a command"
        if why == "his_task":
            return "an acknowledgement inside his own task"
        return "an acknowledgement"
    if move == "miss":
        said = _MISS_WORDS.get(why, "a miss")
        if float(body.get("level") or 0.0) <= 0.0 < float(body.get("before") or 0.0):
            said += "; the second in a row, back to nothing"
        return said
    if move == "zero":
        return _ZERO_WORDS.get(why, why or "zeroed")
    if move == "spend":
        return "a volunteered line spent some"
    if move == "refined":
        return _REFINED_WORDS.get(why, "refined by how it landed")
    return move or "moved"


def liveliness_line(body: Mapping[str, Any]) -> str | None:
    """The line for one `social.engagement` row, or None when the level was at
    baseline and stayed there. PURE."""
    try:
        before = float(body.get("before") or 0.0)
        level = float(body.get("level") or 0.0)
    except (TypeError, ValueError):
        return None
    delta = level - before
    if before <= 0.0 and level <= 0.0:
        return None
    if abs(delta) < 0.0005:
        way = "="
    else:
        way = ("↑ +" if delta > 0 else "↓ −") + f"{abs(delta):.2f}"
    return f"liveliness {level:.2f} {bar(level)} {way} · {liveliness_why(body)}"


def liveliness_fields(body: Mapping[str, Any]) -> dict[str, Any]:
    return {"move": body.get("move"), "why": body.get("why"), "who": body.get("who"),
            "before": body.get("before"), "level": body.get("level"),
            "delta": body.get("delta"), "tempo": tempo_of(body),
            "momentum": body.get("momentum"), "trace": body.get("trace"),
            "turn_id": body.get("turn_id"), "run_id": body.get("run_id")}


# ----------------------------------------------------------- the after-reply check

#: `afterthought` outcomes that end an offer without a word, as a person says
#: them. `offered` and `raised_held` wait on their follow-up; `not_live` is
#: recorded only.
_CHECK_FATE = {
    "withdrawn": "dropped: he spoke first",
    "expired": "dropped: its moment passed",
    "nobody_in_view": "dropped: nobody was in view",
    "resting": "dropped: it was resting",
    "conversation_closed": "dropped: the conversation had closed",
    "aborted": "dropped: cut off by his turn",
    "failed": "the check failed",
    #: BRIEF 693 (c).
    "restates_him": "dropped: it only restated what he said",
}
#: 660's drop reasons (`afterthought.DROP_*`), as a person says them.
_DROP_WORDS = {
    "empty": "nothing was left of it",
    "tag_alone": "it was a tag alone",
    "greeting": "it was a greeting",
    "farewell": "it was a farewell",
    "repeat": "it repeated the reply",
    "third_person": "it spoke of him in the third person",
}
#: 690's words outcomes (`social_views.WORDS_OUTCOME_WORDS`, the one spelling).


def _outcome_words() -> Mapping[str, str]:
    from .social_views import WORDS_OUTCOME_WORDS

    return WORDS_OUTCOME_WORDS


def _quote(text: Any) -> str:
    plain = " ".join(str(text or "").split())
    if len(plain) > QUOTE_CHARS:
        plain = plain[: QUOTE_CHARS - 1].rstrip() + "…"
    return plain


def _epoch(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def check_fate(check: Mapping[str, Any], *, dropped: Mapping[str, Any] | None = None,
               act: Mapping[str, Any] | None = None, delay_s: float | None = None) -> str:
    """What became of a check's yes, in plain words. PURE.

    `dropped` is 660's `afterthought.dropped` row for its follow-up, `act` the
    follow-up's own `social.act` row, `delay_s` from the reply's end to the
    follow-up's line."""
    outcome = str(check.get("outcome") or "")
    if outcome == "not_live":
        would = str(check.get("would_drop") or "")
        return "recorded only" + (f" (it would have been dropped: {_DROP_WORDS.get(would, would)})"
                                  if would else "")
    if outcome in _CHECK_FATE:
        return _CHECK_FATE[outcome]
    if dropped is not None:
        reason = str(dropped.get("reason") or "")
        return "dropped: " + _DROP_WORDS.get(reason, reason or "unsaid")
    if act is not None:
        said = str(act.get("outcome") or "")
        if said == "spoken" or (not said and act.get("delivered") is True):
            if delay_s is None:
                return "said"
            if delay_s < 0.05:
                return "said before the reply had ended"
            return f"said {delay_s:.1f} s after the reply"
        words = _outcome_words().get(said, said) if said else "it was not heard"
        why = str(act.get("unspeakable") or "")
        return "not said: " + words + (f" ({why})" if why else "")
    if outcome == "raised_held":
        return "raised as an item it already held, not said yet"
    if outcome == "offered":
        return "offered, not said yet"
    return outcome or "?"


def reply_cost_words(check: Mapping[str, Any]) -> str:
    """BRIEF 693b (2): an addition's reply term in words ("after a 15.3 s
    reply its bar is +9.4"), or "" when the row carries none. PURE."""
    seconds, cost = check.get("reply_s"), check.get("reply_cost")
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) \
            or not isinstance(cost, (int, float)) or isinstance(cost, bool):
        return ""
    return f"after a {float(seconds):.1f} s reply its bar is +{float(cost):.1f}"


def afterthought_line(check: Mapping[str, Any], fate: str) -> str | None:
    """The line for one check, or None for a check that did not answer (no
    kind) or answered none (a faint mark instead). PURE. BRIEF 693b: an
    addition's line says what the reply's seconds added to its bar."""
    kind = str(check.get("kind") or "")
    if not kind or kind == "none":
        return None
    bears = _quote(check.get("bears_on") or "")
    on = f" on “{bears}”" if bears else ""
    cost = reply_cost_words(check)
    #: BRIEF 693c: why the mute did not hold a correction of its own reply.
    exempt = str(check.get("mute_exempt") or "")
    return (f"after the reply · {kind.replace('_', ' ')}{on} · {fate}"
            + (f" · {cost}" if cost else "") + (f" · {exempt}" if exempt else ""))


# ----------------------------------------------------------------- the remarks


def remark_line(act: Mapping[str, Any]) -> str | None:
    """The line for one spoken rung's `social.act` row, or None for a row that
    is not one (a wordless rung) or is an afterthought's follow-up. PURE."""
    try:
        rung = int(act.get("rung") or 0)
    except (TypeError, ValueError):
        return None
    if rung not in SPOKEN_RUNGS or str(act.get("origin") or "") == AFTERTHOUGHT_ORIGIN:
        return None
    what = remark_what(act)
    want = _quote(act.get("want") or "")
    origin = str(act.get("origin") or "")
    on = (f" · on “{want}”" if want else "") + (f" ({origin})" if origin else "")
    heard = remark_heard(act)
    return what + on + (f" · not heard: {heard}" if heard else "")


def remark_what(act: Mapping[str, Any]) -> str:
    if str(act.get("opening") or "") == LULL_OPENING:
        return "a topic turn at a lull"
    if str(act.get("kind") or "") == "open":
        return "an unprompted opening line"
    return "an unprompted remark"


def remark_heard(act: Mapping[str, Any]) -> str:
    """690's outcome in words when one was decided and not heard; "" when it
    was heard."""
    outcome = str(act.get("outcome") or "")
    if outcome == "spoken" or (not outcome and act.get("delivered") is True):
        return ""
    words = _outcome_words().get(outcome, outcome) if outcome else "it was not delivered"
    why = str(act.get("unspeakable") or "")
    return words + (f" ({why})" if why else "")


# ------------------------------------------------------------ the store's half


def _json(row: Mapping[str, Any] | None) -> dict[str, Any]:
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else {}


def _stored(row: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {"id": row.get("id"), "ts": row.get("ts"), "source": row.get("source"),
            "json": _json(row)}


def _query(store: Any, table: str, **kw: Any) -> list[dict[str, Any]]:
    try:
        return list(store.query(table, **kw) or ())
    except Exception:  # noqa: BLE001 - a line not drawn is never a fault of the turn
        log.debug("asides: %s could not be read", table, exc_info=True)
        return []


def _turn(store: Any, turn_id: Any) -> dict[str, Any] | None:
    if not isinstance(turn_id, int) or isinstance(turn_id, bool):
        return None
    found = _query(store, "turns", where={"id": turn_id}, limit=1)
    return found[0] if found else None


def _run_turns(store: Any, run_id: Any) -> list[dict[str, Any]]:
    if not run_id:
        return []
    return _query(store, "turns", where={"run_id": str(run_id)}, order="id asc", limit=8)


def _run_turn(store: Any, run_id: Any, role: str) -> dict[str, Any] | None:
    rows = [t for t in _run_turns(store, run_id) if t.get("role") == role]
    return rows[-1] if rows else None


def _turn_at(store: Any, session: str | None, ts: Any) -> dict[str, Any] | None:
    """The newest turn of `session` written at or before `ts`."""
    if not session or not isinstance(ts, str):
        return None
    found = _query(store, "turns", where={"session_id": session, "ts": {"<=": ts}},
                   order="id desc", limit=1)
    return found[0] if found else None


def _live_session() -> str | None:
    try:
        from mind.interests import live_session

        return live_session()
    except Exception:  # noqa: BLE001
        return None


def _entry(event: str, *, row: Mapping[str, Any], key: str, anchor: Mapping[str, Any] | None,
           line: str | None, fields: Mapping[str, Any], rows: Sequence[Any],
           faint: bool = False, session: str | None = None) -> dict[str, Any] | None:
    if anchor is None or (line is None and not faint):
        return None
    sid = str(anchor.get("session_id") or session or "")
    if not sid:
        return None
    return {"event": event, "id": row.get("id"), "ts": row.get("ts"), "key": key,
            "session_id": sid, "turn_id": anchor.get("id"),
            "line": line, "faint": bool(faint), "fields": dict(fields),
            "rows": [r for r in (_stored(x) for x in rows) if r is not None]}


def liveliness_entry(store: Any, row: Mapping[str, Any]) -> dict[str, Any] | None:
    """One `social.engagement` row as its entry, under his turn (`turn_id`); a
    spend under the volunteered line it spent for; a refinement under his turn
    of the run it refined; an absent miss, the mute and rest under the newest
    turn of the conversation then."""
    body = _json(row)
    if body.get("event") != ENGAGEMENT_EVENT:
        return None
    line = liveliness_line(body)
    if line is None:
        return None
    anchor = _turn(store, body.get("turn_id"))
    if anchor is None and body.get("run_id"):
        role = "assistant" if body.get("move") == "spend" else "user"
        anchor = (_run_turn(store, body.get("run_id"), role)
                  or _run_turn(store, body.get("run_id"), "assistant"))
    if anchor is None:
        anchor = _turn_at(store, _live_session(), row.get("ts"))
    return _entry(LIVELINESS_EVENT, row=row, key=f"lv:{row.get('id')}", anchor=anchor,
                  line=line, fields=liveliness_fields(body), rows=[row])


def _checks(store: Any) -> list[dict[str, Any]]:
    return _query(store, "ledger", where={"source": CHECK_SOURCE, "event": CHECK_EVENT},
                  order="id desc", limit=CHECK_SCAN)


def _check_for(store: Any, ref: str) -> dict[str, Any] | None:
    """The newest check of the reply run `ref`, or the one whose offer is the
    agenda item `ref`."""
    for r in _checks(store):
        body = _json(r)
        if str(body.get("run_id") or "") == ref or str(body.get("agenda_id") or "") == ref:
            return r
    return None


def _drop_for(store: Any, reply_run: str) -> dict[str, Any] | None:
    for r in _query(store, "ledger", where={"source": CHECK_SOURCE, "event": DROP_EVENT},
                    order="id desc", limit=CHECK_SCAN):
        if str(_json(r).get("for_run") or "") == reply_run:
            return r
    return None


def _settled_for(store: Any, agenda_id: str) -> dict[str, Any] | None:
    """BRIEF 693b: the `afterthought.settled` row of an offer that ended
    unsaid (withdrawn or expired), or None."""
    if not agenda_id:
        return None
    for r in _query(store, "ledger", where={"source": CHECK_SOURCE, "event": SETTLED_EVENT},
                    order="id desc", limit=CHECK_SCAN):
        body = _json(r)
        if str(body.get("agenda_id") or "") == agenda_id and body.get("outcome") != "told":
            return r
    return None


def _mute_exempt_for(store: Any, agenda_id: str) -> str:
    """BRIEF 693c: the decider's reason a correction of its own reply was not
    held by the mute (`social.afterthought`'s `mute_exempt`), or ""."""
    if not agenda_id:
        return ""
    for r in _query(store, "ledger", where={"source": ACT_SOURCE, "event": DECISION_EVENT},
                    order="id desc", limit=CHECK_SCAN):
        body = _json(r)
        if str(body.get("agenda_id") or "") == agenda_id and body.get("mute_exempt"):
            return str(body["mute_exempt"])
    return ""


def _follow_up_for(store: Any, check: Mapping[str, Any]) -> dict[str, Any] | None:
    """The follow-up's own `social.act` row: an afterthought origin whose cause
    is the reply's run (its item's `event_id`) or the check's agenda item."""
    body = _json(check)
    refs = {str(body.get("run_id") or ""), str(body.get("agenda_id") or "")} - {""}
    for r in _query(store, "ledger", where={"source": ACT_SOURCE, "event": ACT_EVENT},
                    order="id desc", limit=ACT_SCAN):
        if int(r.get("id") or 0) <= int(check.get("id") or 0):
            break
        act = _json(r)
        if str(act.get("origin") or "") != AFTERTHOUGHT_ORIGIN:
            continue
        cause = act.get("cause") if isinstance(act.get("cause"), Mapping) else {}
        if str(cause.get("source") or "") in refs:
            return r
    return None


def _delay(reply: Mapping[str, Any] | None, act: Mapping[str, Any] | None,
           store: Any) -> float | None:
    """From the reply's speech end (its row's `ts` plus `spoken_ms`) to the
    follow-up's own line (its run's reply row; else the act's row)."""
    if reply is None or act is None:
        return None
    start = _epoch(reply.get("ts"))
    if start is None:
        return None
    spoken = reply.get("spoken_ms")
    end = start + (float(spoken) / 1000.0 if isinstance(spoken, (int, float)) else 0.0)
    parts = _json(act).get("parts") or []
    said = _run_turn(store, parts[0], "assistant") if parts else None
    at = _epoch((said or act).get("ts"))
    return None if at is None else round(at - end, 1)


def afterthought_entry(store: Any, check: Mapping[str, Any]) -> dict[str, Any] | None:
    """One check as its entry, under the reply it checked, with what became of
    it read off the rows that followed."""
    info = _json(check)
    if info.get("event") != CHECK_EVENT:
        return None
    kind = str(info.get("kind") or "")
    if not kind:
        return None
    reply_run = str(info.get("run_id") or "")
    reply = _run_turn(store, reply_run, "assistant")
    rows: list[Any] = [check]
    dropped = act = settled = None
    delay = None
    if kind != "none" and str(info.get("outcome") or "") in ("offered", "raised_held"):
        dropped = _drop_for(store, reply_run)
        if dropped is None:
            act = _follow_up_for(store, check)
            delay = _delay(reply, act, store)
        if dropped is None and act is None:
            #: BRIEF 693b: an offer that ended unsaid says how.
            settled = _settled_for(store, str(info.get("agenda_id") or ""))
        rows += [r for r in (dropped, act, settled) if r is not None]
    fate = check_fate(info, dropped=_json(dropped) if dropped else None,
                      act=_json(act) if act else None, delay_s=delay)
    if settled is not None:
        fate = _CHECK_FATE.get(str(_json(settled).get("outcome") or ""), fate)
    exempt = _mute_exempt_for(store, str(info.get("agenda_id") or "")) \
        if kind != "none" else ""
    line = afterthought_line({**info, "mute_exempt": exempt} if exempt else info, fate)
    fields = {"kind": kind, "bears_on": info.get("bears_on") or None,
              "outcome": info.get("outcome"), "fate": fate if kind != "none" else None,
              "delay_s": delay, "reply_run": reply_run,
              "drop_reason": _json(dropped).get("reason") if dropped else None,
              "follow_up_run": (_json(act).get("parts") or [None])[0] if act else None,
              "reply_s": info.get("reply_s"), "reply_cost": info.get("reply_cost"),
              "mute_exempt": exempt or None}
    return _entry(AFTERTHOUGHT_EVENT, row=check, key=f"at:{reply_run or check.get('id')}",
                  anchor=reply, line=line, fields=fields, rows=rows,
                  faint=kind == "none", session=info.get("session_id"))


def remark_entry(store: Any, row: Mapping[str, Any]) -> dict[str, Any] | None:
    """One spoken rung's act row as its entry, under its own reply when it was
    said, else under the newest turn of the conversation when it was decided."""
    act = _json(row)
    if act.get("event") != ACT_EVENT:
        return None
    line = remark_line(act)
    if line is None:
        return None
    parts = act.get("parts") or []
    anchor = None
    if parts:
        anchor = _run_turn(store, parts[0], "assistant") or _run_turn(store, parts[0], "user")
    if anchor is None:
        anchor = _turn_at(store, _live_session(), row.get("ts"))
    fields = {"what": remark_what(act), "origin": act.get("origin") or None,
              "item": act.get("want") or None, "opening": act.get("opening"),
              "rung": act.get("rung"), "outcome": act.get("outcome"),
              "unspeakable": act.get("unspeakable"), "delivered": act.get("delivered"),
              "engaged": act.get("engaged"), "run_id": parts[0] if parts else None}
    return _entry(REMARK_EVENT, row=row, key=f"rm:{row.get('id')}", anchor=anchor,
                  line=line, fields=fields, rows=[row])


def wanted(source: Any, body: Mapping[str, Any]) -> bool:
    """Is this ledger row one a line is drawn from (or redrawn by)? PURE and
    cheap: the tap's whole judgement on the writer's thread."""
    event = body.get("event")
    if source == ENGAGEMENT_SOURCE and event == ENGAGEMENT_EVENT:
        return True
    if source == CHECK_SOURCE and event in (CHECK_EVENT, DROP_EVENT, SETTLED_EVENT):
        return True
    if source == ACT_SOURCE and event == ACT_EVENT:
        return body.get("rung") in SPOKEN_RUNGS
    return False


def entry_for(store: Any, row: Mapping[str, Any]) -> dict[str, Any] | None:
    """The entry a newly written row draws or redraws, or None. A drop, and an
    afterthought's follow-up act, redraw their check's line (same `key`)."""
    source = row.get("source")
    body = _json(row)
    event = body.get("event")
    if source == ENGAGEMENT_SOURCE and event == ENGAGEMENT_EVENT:
        return liveliness_entry(store, row)
    if source == CHECK_SOURCE and event == CHECK_EVENT:
        return afterthought_entry(store, row)
    if source == CHECK_SOURCE and event == DROP_EVENT:
        check = _check_for(store, str(body.get("for_run") or ""))
        return afterthought_entry(store, check) if check else None
    if source == CHECK_SOURCE and event == SETTLED_EVENT:
        check = _check_for(store, str(body.get("agenda_id") or ""))
        return afterthought_entry(store, check) if check else None
    if source == ACT_SOURCE and event == ACT_EVENT:
        if str(body.get("origin") or "") == AFTERTHOUGHT_ORIGIN:
            cause = body.get("cause") if isinstance(body.get("cause"), Mapping) else {}
            check = _check_for(store, str(cause.get("source") or ""))
            return afterthought_entry(store, check) if check else None
        return remark_entry(store, row)
    return None


def asides(store: Any, *, conversation: str | None, since: str | None,
           limit: int = LOAD_MAX) -> list[dict[str, Any]]:
    """The load: every line of the period the log shows (`since`, the oldest
    shown turn's `ts`), of the conversation only, oldest first. The same
    entries the tap pushes, built by the same functions."""
    if not conversation or not since:
        return []
    out: list[dict[str, Any]] = []
    for source, event, build in ((ENGAGEMENT_SOURCE, ENGAGEMENT_EVENT, liveliness_entry),
                                 (CHECK_SOURCE, CHECK_EVENT, afterthought_entry),
                                 (ACT_SOURCE, ACT_EVENT, remark_entry)):
        for row in _query(store, "ledger", where={"source": source, "event": event,
                                                 "ts": {">=": since}},
                          order="id desc", limit=limit):
            try:
                entry = build(store, row)
            except Exception:  # noqa: BLE001 - one bad row never costs the others
                log.debug("asides: a row could not be drawn", exc_info=True)
                continue
            if entry is not None and entry["session_id"] == conversation:
                out.append(entry)
    out.sort(key=lambda e: int(e.get("id") or 0))
    return out


__all__ = [
    "AFTERTHOUGHT_EVENT", "ASIDE_EVENTS", "LIVELINESS_EVENT", "REMARK_EVENT",
    "afterthought_entry", "afterthought_line", "asides", "bar", "check_fate",
    "entry_for", "liveliness_entry", "liveliness_line", "remark_entry", "remark_line",
    "tempo_of", "wanted",
]
