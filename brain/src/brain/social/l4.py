"""TASK 138, plan E3: L4's deliberation jobs, their hourly caps, and what they write.

WHAT L4 IS. Design 3.8: three jobs, each an hourly-capped model call at ambient
wire priority, abortable. This module holds the two that are built --
**words** for a chosen rung 4 or 5, and **scene interpretation** -- and NOT the
third: the stream of thought is loom and reverie as they are today, and task 138
touches neither. The job name exists in `rows.L4_JOBS` so a census can say the
third is somebody else's rather than missing.

**THE CAP IS DERIVED BY QUERY, NEVER FROM A COUNTER.** Design 3.5 sets the rule for
the refractory ("by query over `social.act`") and a rate is the same problem: a
counter in this process is forgotten at a restart, and a restart mid-hour would hand
the job a fresh six. So the cap counts the rows the job itself wrote over the window,
through migration 0016's own index on `(source, json_extract(json,'$.event'), id
DESC)` -- which exists for exactly this read.

**A CAP IS A BACKSTOP ON MODEL CALLS AND NOT A BUDGET ON ACTING.** RYAN-DECISIONS
26.5 and his 2026-06-13 "I don't want a cap on acting" rule a daily cap out, and
nothing here limits the gate: rungs 0 to 3 are wordless and never reach this module.
What a cap stops is the robot *deliberating* more than six times an hour, and a cap
hit is written as a row with its reason so the first week can read how often the
backstop rather than the gate decided.

**NOTHING HERE SPEAKS WITHOUT A KNOB.** Words run under `BRAIN_SOCIAL_SPEECH`, E2's
own knob, because words without the submitter are nothing and the submitter without
words speaks a fixed marker -- one knob governs both. The interpretation job has its
own `BRAIN_SOCIAL_INTERPRET`, because it costs Tier B calls without speaking and is
armed on its own measure.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import Any

from . import rows

log = logging.getLogger("brain.social.l4")

WRITER = "brain.social.l4"

#: The knobs, ALLOWLIST form (`app._on`), both off.
SPEECH_ENV = "BRAIN_SOCIAL_SPEECH"
INTERPRET_ENV = "BRAIN_SOCIAL_INTERPRET"

#: Tier B, which on this stack is the "LAN Qwen path" the mind's faculties use
#: (`mind-faculties.md` section 2, and `MindConfig.intent_tier`). The interpretation
#: call goes there and never to Tier A: Tier A is the engine Ryan's own turns ride.
INTERPRET_TIER = "b"
#: The ambient wire priority, which IS the abort registration: the gateway's ambient
#: registry keys on `tier == "a"` and `priority >= AMBIENT_PRIORITY`, so a consumer
#: is abortable without registering anywhere (`gateway.py:666`). A Tier B call is
#: outside that registry by tier, so for THIS job the priority is about the engine's
#: own queue rather than about aborting -- stated so nobody reads abortability into
#: it that the registry does not provide.
INTERPRET_PRIORITY = 1
INTERPRET_TIMEOUT_S = 20.0
INTERPRET_MAX_TOKENS = 120

#: The interpretation's schema. A CLOSED `kind` and a one-line note that is OURS.
INTERPRET_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["kind", "note"],
    "properties": {
        "kind": {"type": "string", "enum": list(rows.INTERPRET_KINDS)},
        "note": {"type": "string"},
    },
}

INTERPRET_SYSTEM = (
    "You are the part of a robot's mind that reads a room. You are given a few "
    "numbers about what its camera sees -- how many people, whether anyone is "
    "attending to it, what activity its own classifier guessed, how long the scene "
    "has been this way. Say which ONE of the listed kinds best describes what is "
    "going on, and one short line about it in your own words. You are never given "
    "anything anybody said, so do not guess at speech. If the numbers do not "
    "distinguish the kinds, answer 'unclear' -- that is a real answer and the "
    "right one more often than it looks."
)

#: Every refusal these jobs can return, in the order they are checked.
#: BRIEF 484 (11): `pressure` (the job's own, `pressure_of`) where `capped`
#: (the hourly cap) and `too_soon` (TASK 143 ITEM 1's 600 s spacing) were.
REFUSALS: tuple[str, ...] = ("knob_off", "no_engine", "pressure",
                             "nothing_to_read",
                             "call_failed", "unparseable", "aborted")


# ------------------------------------------------------------------ the cap


def used_this_hour(store: Any, job: str, *, now: float | None = None,
                   window_s: float = rows.L4_WINDOW_S) -> int:
    """How many calls this job has made inside the window, BY QUERY over its rows.

    BRIEF 484 (11): a fact on the row (`used`), never a refusal.

    Counts `social.l4` rows with `admitted` true for this job. **Admitted only**: a
    refusal is not a model call, so a capped hour would otherwise cap itself harder
    the more often it was asked -- the row exists to record the refusal, and
    counting it would make the record change the behaviour it records.

    The read goes through migration 0016's expression index on `(source,
    json_extract(json,'$.event'), id DESC)`, which is why the event is in the WHERE
    rather than filtered in Python: a scan of every `social` row would grow with the
    day. The AGE is each row's own `ts` column, and the cutoff is built as an ISO
    string to the precision the column carries, with no trailing `Z` -- an epoch
    compared against ISO text matches everything, and a `Z` drops the boundary
    second.
    """
    at = time.time() if now is None else float(now)
    cutoff = at - float(window_s)
    try:
        #: **THE AGE IS THE PAYLOAD'S OWN `ts`, NOT THE `ledger.ts` COLUMN**, and the
        #: difference is a clock-domain crossing my own test caught. The column is
        #: stamped by the STORE when the row lands; the window is computed from the
        #: clock the JOB was given. In production both are wall clocks and agree to
        #: the millisecond, so the fault is invisible there -- and under any injected
        #: clock the two disagree by the whole offset, which is why a cap read off
        #: the column could not be tested at all. 135's rule, in a new place: age by
        #: the stamp of the row that carries it, and let the writer stamp it from the
        #: clock its reader uses.
        found = store.read_sql(
            "SELECT json FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 500",
            (rows.SOURCE, rows.L4))
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("l4: the hour's count could not be read", exc_info=True)
        #: BRIEF 484 (11): a FACT now, never a refusal (`pressure_of` decides,
        #: and fails closed on its own read).
        return 0
    import json as _json

    count = 0
    for (payload,) in found:
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if not isinstance(body, Mapping):
            continue
        if body.get("job") != job or body.get("admitted") is not True:
            continue
        stamp = body.get("ts")
        if not isinstance(stamp, (int, float)):
            #: A row that cannot be dated is not counted. It is the fail-OPEN
            #: direction here and deliberately so: the alternative is an undatable
            #: row capping the robot for an hour it cannot prove, and such a row can
            #: only come from an older build's writer.
            continue
        if float(stamp) >= cutoff:
            count += 1
    return count


def _admitted(store: Any, job: str) -> list[float]:
    """The payload stamps of this job's admitted rows, newest first (500 read).
    Raises on a store fault (the caller fails closed)."""
    import json as _json

    found = store.read_sql(
        "SELECT json FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 500",
        (rows.SOURCE, rows.L4))
    out: list[float] = []
    for (payload,) in found:
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if not isinstance(body, Mapping):
            continue
        if body.get("job") != job or body.get("admitted") is not True:
            continue
        stamp = body.get("ts")
        if isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
            out.append(float(stamp))
    return out


def _answered_lines(store: Any) -> list[tuple[float, float]]:
    """`(at, answered_at)` of the unprompted lines he took up (`reach_out`)."""
    from mind import reach_out

    try:
        row = store.get("state", reach_out.STATE)
    except Exception:  # noqa: BLE001 - no take-up read is no take-up
        return []
    held = ((row or {}).get("json") or {}).get("lines") if isinstance(row, Mapping) else None
    out: list[tuple[float, float]] = []
    for line in held if isinstance(held, list) else ():
        if not isinstance(line, Mapping):
            continue
        at, answered = line.get("at"), line.get("answered_at")
        if isinstance(at, (int, float)) and isinstance(answered, (int, float)):
            out.append((float(at), float(answered)))
    return out


#: A words row and its `reach_out` line are written a moment apart by the one
#: `perform._words`; a line within this of the row is that row's line.
LINE_MATCH_S = 5.0


def pressure_of(store: Any, job: str, *, now: float | None = None) -> float:
    """BRIEF 484 (11): what this job's admitted calls weigh on its next, at `now`.

    `rows.L4_W[job]` per admitted row, halving every `rows.L4_HL_S` from the
    row's own `ts` (`used_this_hour`'s clock domain), and for a words row whose
    line he took up, from that take-up at `rows.L4_ANSWERED_HL_S`. FAILS
    CLOSED: an unreadable ledger is a heavy pressure (`L4_UNREADABLE`), not an
    empty one, so an unreadable store does not uncap the robot.
    """
    from mind.common import pressure

    at = time.time() if now is None else float(now)
    weight = float(rows.L4_W.get(job, 0.0))
    if weight <= 0.0:
        return 0.0
    try:
        stamps = _admitted(store, job)
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("l4: the pressure could not be read", exc_info=True)
        return L4_UNREADABLE
    lines = _answered_lines(store) if job == rows.L4_WORDS else []
    total = 0.0
    for stamp in stamps:
        answered = next((ans for line_at, ans in lines
                         if abs(line_at - stamp) <= LINE_MATCH_S), None)
        part = pressure(stamp, now=at, weight=weight, half_life=rows.L4_HL_S,
                        answered_at=answered, answered_half_life=rows.L4_ANSWERED_HL_S)
        if part < 1e-3:
            break  # newest first: every older row weighs less still
        total += part
    return total


#: BRIEF 484 (11): what `pressure_of` reads when the ledger cannot be read. No
#: want the gate produces clears it, and it is a finite number on the row.
L4_UNREADABLE = 1000.0


def since_last_admitted(store: Any, job: str, *, now: float | None = None) -> float | None:
    """Seconds since this job's last ADMITTED row, or None if it has none.

    **WHY THIS EXISTS, AND IT IS A LIVE HAZARD AND NOT A TIDYING.** The 600 s
    refractory the words cap is derived from is enforced NOWHERE on the remark
    path. `moment.Gate._refuse` applies both `drawn_this_episode` and
    `refractory` only `if isinstance(who, str)`, and every rung-4 words candidate
    in production carries NO TARGET: all 799 `social.act` rows at rung 4 in the
    live store have `who IS NULL` (`SELECT json_extract(json,'$.rung'),
    json_extract(json,'$.who') IS NULL, count(*) FROM ledger WHERE
    source='social' AND json_extract(json,'$.event')='social.act' GROUP BY 1,2`,
    2026-10-05T16:0xZ). So neither per-person rule can fire, and the ONLY
    backstop on the remark path is the hourly cap -- which is a rate over an
    hour with no spacing inside it, and `used_this_hour` counts admitted rows
    only. Live, the gate admitted up to SEVEN rung-4 candidates inside twenty
    seconds and twenty inside one minute (2026-10-05T13:41, `social.l4` rows);
    with the probe wired, that is what Ryan would have heard.

    The spacing therefore lives HERE, in the module whose docstring already owns
    the cap, and it is scoped to the words job: rungs 0 to 3 are untouched.

    Returns NONE for "this job has never been admitted", which is not zero: a
    caller must not read a never-spoken robot as one that just spoke.

    The read is the cap's own: the same `source`/`event` index, the same
    payload-`ts` clock domain (`used_this_hour`'s docstring has the reason), and
    the newest row first so the answer is the first match rather than a scan.
    """
    at = time.time() if now is None else float(now)
    try:
        found = store.read_sql(
            "SELECT json FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 500",
            (rows.SOURCE, rows.L4))
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("l4: the spacing could not be read", exc_info=True)
        #: FAIL CLOSED, as the cap's unreadable branch does: an unreadable ledger
        #: reads as "it just spoke", which refuses this call, rather than as
        #: "it has never spoken", which would uncap the robot for as long as the
        #: store stayed unreadable.
        return 0.0
    import json as _json

    for (payload,) in found:
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if not isinstance(body, Mapping):
            continue
        if body.get("job") != job or body.get("admitted") is not True:
            continue
        stamp = body.get("ts")
        if not isinstance(stamp, (int, float)):
            continue
        return at - float(stamp)
    return None


def pre_checks(store: Any, job: str, *, enabled: bool, engine: Any,
               now: float | None = None, want: float = 1.0) -> dict[str, Any]:
    """The doors and the job's pressure, as a dict with the FIRST refusal named.

    Same shape as E2's `submit.pre_checks` deliberately: all of them returned rather
    than short-circuited, so a census can say which door was shut.

    BRIEF 484 (11): no hourly cap and no 600 s spacing. The call goes while
    `want` clears `pressure_of(job)`; the burst TASK 143 ITEM 1 measured (seven
    rung-4 attempts in twenty seconds) meets the first call's whole weight,
    which a plain want does not clear.
    """
    used = used_this_hour(store, job, now=now)
    held = pressure_of(store, job, now=now)
    checks: dict[str, bool] = {
        "knob_off": bool(enabled),
        "no_engine": engine is not None,
        #: True means OPEN, like every other check in this dict.
        "pressure": float(want) > held,
    }
    first = next((name for name, open_ in checks.items() if not open_), None)
    return {"open": first is None, "refusal": first, "checks": checks,
            "used": used, "pressure": round(held, 4), "strength": round(float(want), 4)}


# ------------------------------------------------------- the interpretation job


def scene_brief(scene: Mapping[str, Any] | None,
                opening: Mapping[str, Any] | None = None,
                *, now: float | None = None) -> tuple[str, dict[str, Any]]:
    """The numbers the interpretation call is given, and nothing else.

    Returns `(text, keys)` -- the prompt's body and the KEY LIST it was built from,
    so a test can assert what was sent BY NAME rather than by pattern-matching prose.

    **NO TRANSCRIPT, EVER, AND BY CONSTRUCTION RATHER THAN BY OMISSION.** This
    builds its own dict of counts and enums out of the scene row; nothing is copied
    through, so a text-bearing field added to the scene or the opening tomorrow
    cannot arrive here. A whitelist is the wrong instrument for a READER (it drops
    the field that answers the question, results 118 8.1a) and the right one for a
    writer that must never carry words -- which is this.

    **THE KEYS ARE THE SCENE ROW'S OWN** (`rows.SCENE_KEYS`: `people` is a LIST,
    `conversation` a dict, plus `activity` and `interruptible`). The first version
    of this function read `SCENE_N_PRESENT`, `SCENE_N_ATTENTIVE` and `SCENE_AGE_S`
    -- three constants that do not exist -- which is the invented-key fault this
    repo has paid for eleven times, caught here by grepping the writer's module
    instead of trusting the names I had typed. The counts are DERIVED from the list,
    because that is where the scene keeps them.
    """
    body = scene if isinstance(scene, Mapping) else {}
    window = opening if isinstance(opening, Mapping) else {}
    people = body.get("people")
    people = list(people) if isinstance(people, (list, tuple)) else []
    conversation = body.get("conversation")
    conversation = conversation if isinstance(conversation, Mapping) else {}
    keys: dict[str, Any] = {
        "people": len(people),
        "attentive": sum(1 for one in people
                         if isinstance(one, Mapping) and one.get("attentive")),
        "activity": body.get(rows.SCENE_ACTIVITY),
        "conversation": conversation.get("state"),
        "conversation_ended": conversation.get("ended"),
        "scene_age_s": _age_s(body.get("ts"), now),
        "opening": window.get("kind"),
        "episode_s": window.get("episode_s"),
    }
    #: `interruptible` is DELIBERATELY ABSENT: task 132 measured it agreeing with
    #: itself 3 times in 19 on byte-identical frames, and 135 demoted it to
    #: telemetry. Feeding one model's unstable output to another as fact is how a
    #: number nobody can reproduce acquires authority.
    lines = [f"{name}: {value}" for name, value in keys.items() if value is not None]
    return ("\n".join(lines) or "nothing is known about the room"), keys


def _age_s(ts: Any, now: float | None) -> float | None:
    """Seconds since the scene row's OWN stamp, or None when it cannot be dated.

    None rather than 0.0: an undated row is not a fresh one, and 135's three restart
    faults were each a level aged against something other than the row carrying it.
    """
    from ..context.blocks import as_epoch

    seen = as_epoch(ts)
    if seen is None:
        return None
    at = time.time() if now is None else float(now)
    return round(max(0.0, at - seen), 1)


def parse_interpretation(payload: Any) -> tuple[str | None, str]:
    """`(kind, note)` from the model's reply, or `(None, "")` if it is unusable.

    **THE `kind` IS TELEMETRY. NOTHING CONSUMES IT, AND NOTHING SHOULD WITHOUT A NEW
    MEASUREMENT** (ruled 2026-10-03 with the planning session; results 138 § 3b).
    Part B's bench put 20 duplicate scene pairs through this engine: the field agreed
    with itself on 17 of 20, which CLEARED the rule pre-registered for it -- and **14
    of those 17 agreements were both sides `unclear`**. Conditioned on the first
    answer being informative it reproduced 3 times in 6, and `unclear` was 45 of 59
    kept calls. That is task 132's `interruptible` shape (3 of 19) and the same
    ruling applies: written to its row, read by nothing.

    So this returns the kind for the ROW's sake. If a future reader wants to act on
    it, the thing to re-run is the duplicate arm with the second clause the rule was
    missing -- agreement conditioned on the answer not being the cannot-tell value --
    and the open question beside it is whether the scene row carries enough to
    separate design 3.8's seven kinds at all (§ 3c).

    The kind is checked against the CLOSED vocabulary rather than trusted: a schema
    is a request, not a guarantee, and an enum the engine ignored would otherwise
    reach a row and then a reader. An unknown kind is `None` -- unparseable -- and
    not silently mapped to `unclear`, because "the model said something we do not
    have" and "the model could not tell" are different facts.
    """
    if not isinstance(payload, Mapping):
        return None, ""
    kind = str(payload.get("kind") or "")
    if kind not in rows.INTERPRET_KINDS:
        return None, ""
    note = str(payload.get("note") or "")[:rows.INTERPRET_NOTE_CHARS]
    return kind, note


def interpret_request(brief: str) -> Any:
    """The `JsonRequest` for one interpretation. Tier B, ambient, closed schema."""
    from ..gateway import JsonRequest

    return JsonRequest(
        tier=INTERPRET_TIER,
        priority=INTERPRET_PRIORITY,
        deadline_s=INTERPRET_TIMEOUT_S,
        messages=[
            {"role": "system", "content": INTERPRET_SYSTEM},
            {"role": "user", "content": brief},
        ],
        schema=INTERPRET_SCHEMA,
        schema_name="interpretation",
        max_tokens=INTERPRET_MAX_TOKENS,
        tags={"consumer": "social.interpret"},
    )


async def interpret(engine: Any, store: Any, *, enabled: bool,
                    scene: Mapping[str, Any] | None = None,
                    opening: Mapping[str, Any] | None = None,
                    now: float | None = None) -> dict[str, Any]:
    """One scene interpretation, or the reason there was none. Never raises.

    NO FRAME in this task: design 3.8 allows one ("RRRobot's Glance") and puts it in
    phase F, and a frame is the gist's own never-stored rule to honour. The input is
    the scene row and the opening row; the output is a closed kind and a note that
    is ours, recorded as a kind and a LENGTH.
    """
    at = time.time() if now is None else float(now)
    #: BRIEF 490 (3): the doors' two ledger scans on a worker thread.
    gate = await asyncio.to_thread(
        pre_checks, store, rows.L4_INTERPRET, enabled=enabled, engine=engine, now=at)
    if not gate["open"]:
        return _record(store, rows.L4_INTERPRET, gate, ts=at, admitted=False,
                       reason=gate["refusal"], opening=(opening or {}).get("id"))
    if not isinstance(scene, Mapping) or not scene:
        #: An interpretation of nothing is not an interpretation. This is a refusal
        #: and not an empty result, so the row says `nothing_to_read` -- the
        #: distinction the empty-store rule asks for (131's scene: never seeing the
        #: room is not an empty room).
        return _record(store, rows.L4_INTERPRET, gate, ts=at, admitted=False,
                       reason="nothing_to_read", opening=(opening or {}).get("id"))

    brief, _keys = scene_brief(scene, opening)
    started = time.monotonic()
    try:
        reply = await engine.complete_json(interpret_request(brief))
    except Exception as exc:  # noqa: BLE001 - a failed call is a reason, not a crash
        from ..gateway import AmbientAborted

        aborted = isinstance(exc, AmbientAborted)
        #: An ABORT is the priority system working, not a failure: a person spoke
        #: and the turn path took the slot back. It is named separately so a census
        #: does not read the robot's good manners as an error rate.
        log.info("l4: the interpretation call ended early (%s)", type(exc).__name__)
        return _record(store, rows.L4_INTERPRET, gate, ts=at, admitted=True,
                       reason="aborted" if aborted else "call_failed",
                       call_ms=int((time.monotonic() - started) * 1000),
                       opening=(opening or {}).get("id"))

    call_ms = int((time.monotonic() - started) * 1000)
    kind, note = parse_interpretation(reply)
    if kind is None:
        return _record(store, rows.L4_INTERPRET, gate, ts=at, admitted=True,
                       reason="unparseable", call_ms=call_ms,
                       opening=(opening or {}).get("id"))
    return _record(store, rows.L4_INTERPRET, gate, ts=at, admitted=True, reason="",
                   kind=kind, note_chars=len(note), call_ms=call_ms,
                   opening=(opening or {}).get("id"))


# --------------------------------------------------------------- the words job

#: THE DELIBERATION FRAME, which rides in the SYSTEM position of E2's remark turn.
#: E2's `DIRECTIVE` is the fixed marker standing where a person's turn goes; this is
#: what offers the model its two outs. Both are OURS, and `STAY_SILENT` is the
#: proposer prompt's own token (`deliver.py:158,175,196,203`, `deliver.SENTINELS`)
#: reused rather than respelled -- a second spelling of a decline is two things to
#: keep in step and the reason that constant is shared.
#: BRIEF 453 (4): THE INSTEAD MENU NAMES EACH RUNG'S OWN PARTS (`bid.compose`):
#: 0 a glance; 1 an emotion (`RUNG1_TAG`, no glance); 2 a glance, a stronger
#: emotion and a tick (the tick only with beeps on); 3 an emotion by valence.
#: It read "1 a glance with your antennas up, 2 a short sound, 3 a look", true
#: to none of 1-3. Pinned line by line in `test_453_the_gates_two_dead_parts.py`.
WORDS_FRAME = (
    "You are about to speak first, unprompted. Two answers other than words are "
    "open to you and both are real choices, not failures:\n"
    "  * reply exactly STAY_SILENT if saying anything now would be worse than "
    "saying nothing;\n"
    "  * reply exactly INSTEAD: <n> with n 0, 1, 2 or 3 if something smaller than "
    "a sentence fits better -- 0 a glance, 1 a small curious lift of your "
    "antennas, 2 a glance with a stronger feeling and a short tick, 3 a show of "
    "what you feel.\n"
    "Otherwise say the one thing you have been meaning to say, in a sentence or "
    "two, and nothing else."
)

#: **TASK 219 STEP 2: THE BOUND ON "A SENTENCE OR TWO", IN CHARACTERS, RULED 400.**
#: Pinned HERE, beside the frame text whose words it enforces, because the frame
#: asking for "a sentence or two" and nothing enforcing it is the whole defect:
#: turn 9661 (2026-10-17 19:20:49.048Z) was 1,085 characters of first-person
#: deliberation spoken over 76,900 ms in 14 clauses, and the robot narrated its
#: own reasoning and its own mood to the room.
#:
#: **WHERE 400 CAME FROM, AND WHEN TO RE-TAKE IT.** Read from the live
#: distribution of `note_chars` over every `kind='words'` row this box has
#: written, all time, measured on gx10-1 2026-10-17 23:27Z (measured here):
#:
#:     n = 147    median 89    p95 188    p99 301    max 1,085
#:     exceedances:  >200: 5    >300: 2    >320: 1    >500: 1
#:
#: So ANY bound in 320-500 refuses exactly the 19:20 deliberation and nothing
#: the robot has ever said well; 400 is the middle of that window. The query is
#: a `json_extract(json,'$.note_chars')` census of `source='social'`,
#: `$.event='social.l4'`, `$.job='words'`, `$.kind='words'` ledger rows -- re-take
#: it, with that query, before moving this number, because the five figures above
#: are what justify it and they are a dated reading and not a constant.
#:
#: Measured in CHARACTERS and not in sentences on purpose: `parse_words` already
#: reads the reply as a string, the row already carries `note_chars`, and a
#: sentence count over a deliberation that weighs a numbered menu is a second
#: parser to keep in step with the first.
REMARK_SPOKEN_MAX_CHARS = 400

#: TASK 213: THE WANT, WHICH THE FRAME DID NOT CARRY AND THE DIRECTIVE ASKS FOR.
#: `WORDS_FRAME` ends by asking for "the one thing you have been meaning to say"
#: and nothing in the prompt ever said what that thing was. The subject reached
#: the gate's decision (`moment.py:2246`), the decision engine's D3 and the act
#: row, and stopped at `perform` -- `l4.words` was never passed it. With no want
#: in the prompt the most salient fact in the model's context is the room block's
#: presence duration, which is why the remark was a clock read aloud whatever the
#: agenda held (Ryan, 2026-10-17 01:20Z).
#:
#: **IT IS QUOTED AS THE ROBOT'S OWN NOTE, NOT AS A PERSON'S WORDS.** The subject
#: is the robot's slug of its own agenda item (`Item.ident`'s rule), so it is ours
#: to put in a prompt on his session; results 158's `agenda_ref` reading is about
#: ROWS, which is a different surface with a different rule. Nothing here quotes
#: him.
WANT_FRAME = (
    "\n\nThe thing you have been meaning to say is this note of your own:\n"
    "  “{subject}”\n"
    "It reached your agenda from {origin}{why}. It is your own note to yourself, "
    "not a quotation of anyone and not a script -- say what it is about, now, in "
    "your own words."
)

#: THE EMPTY-WANT BRANCH, and the duration clause in it is load-bearing rather
#: than decorative. A curiosity or rhythm candidate carries no subject at all
#: (`moment.py:2241-2245` says so), so this branch is reached legitimately and
#: often; without it the model falls back on the same presence duration and the
#: fix would move the remark's shape only on the agenda path.
NO_WANT_FRAME = (
    "\n\nYou have no particular thing noted to say. Do NOT fall back on how long "
    "anyone has been present or how long anything has taken: a duration is not a "
    "thing worth saying first. Either say the smallest TRUE thing about this "
    "moment, or reply exactly STAY_SILENT."
)


#: TASK 219 step 1: the frame's own reason token for a want that carried a key
#: and resolved to nothing. It is a COUNT, read by query over the rows this
#: module writes -- never an in-process counter, which this module's header
#: rules out for the cap and for the same reason (a restart forgets it).
#:
#: **IT IS NOT WRITTEN TO `reason`, DELIBERATELY.** `perform` reads
#: `reason == ""` as `spoke` and marks the agenda item raised on it
#: (`perform.py`, task 213 items 1 and 2), so putting this in `reason` would
#: silently stop the once-a-day guard being marked for every refused want --
#: 213's regression in a new place. And the two facts are independent: this is
#: about the FRAME the call was given, `reason` is about what the reply was, and
#: a row needs to be able to say both. Census: `json_extract(json,'$.want')`.
WANT_UNRESOLVED = "want_unresolved"


#: TASK 310 step 5: **WHAT IT ALREADY SAID TODAY, AS COUNTS.**
#:
#: Results 309 section 4 is why: the frame carries the one `note` and nothing
#: about the day's other raises, so the model cannot avoid repeating itself
#: even when it would -- 3 of 23 spoken lines in 48 h were byte-identical
#: pairs, one of them across two origins. This clause is the robot's own
#: bookkeeping about its own wants, so it is ours to put in a prompt; it is
#: COUNTS AND NO WORDS (the subject the frame quotes is the item's own note,
#: already above), which is both design 3.9's rule for this surface and the
#: only form that cannot grow with the day.
#:
#: The second sentence appears only once a raise has actually gone unanswered,
#: because "he did not take it up" is a claim with a measurement behind it
#: (`cooling.settle` over `source IN ('voice','web')` in the response window)
#: and must not be asserted from a raise count alone.
RAISED_TODAY_FRAME = (
    "\n\nYou have already brought this up {n} today."
)
UNANSWERED_FRAME = (
    " He did not take it up. Say it differently or not at all -- and if there "
    "is nothing new to say about it, reply exactly STAY_SILENT."
)


#: BRIEF 392: the measured cause, quoted as fact and bounded to it.
CAUSE_FRAME = (
    "\n\nWhat is measured, and all that is: {cause} Do not say it has been "
    "longer or shorter than that."
)


#: BRIEF 646 (planning's ruling): AN AFTERTHOUGHT'S OWN FRAME, by a branch on
#: the origin in `words_frame`; every other remark's frame is `WORDS_FRAME`
#: and the frames after it, byte for byte. The robot is not speaking first:
#: it has just answered him, and this continues that answer.
AFTERTHOUGHT_ORIGIN = "afterthought"
#: BRIEF 660 (run 3's #17, #10, #14): it speaks TO him, never of checking,
#: looking up or its memory, and says a thing once.
AFTERTHOUGHT_FRAME = (
    "You have just finished answering him, and what you say now continues that "
    "answer, spoken to him: call him \u201cyou\u201d, never \u201che\u201d, "
    "\u201chim\u201d or his name as if he were not there, and never think aloud "
    "about him. One or two sentences, no greeting, no farewell, no emotion tag "
    "alone, not a new subject, and say each thing once: never say again what you "
    "already said. If it is a correction, say plainly what was wrong and what is "
    "right. And never mention a lookup or a search, and never speak of checking, "
    "of looking anything up or of your memory or notes: say what you know. If it "
    "is no longer worth adding, reply exactly STAY_SILENT."
    "\n\nWhat to add, and the exchange it continues:\n  \u201c{subject}\u201d"
)


#: BRIEF 632 (rider 2): AT A LULL IN A LIVELY EXCHANGE, A TURN OF TOPIC IS
#: SAID AS ONE. Appended to the speak-first frame when the decider turned the
#: topic at the pause after its reply (`moment.TOPIC_TURN_KEY`).
TOPIC_TURN_FRAME = (
    "\n\nYou and he have just been talking about something else, and this is a "
    "change of subject: say so plainly as you begin (for instance \u201cOn another "
    "subject,\u201d or \u201cChanging the subject,\u201d), then say it."
)


def _is_correction(origin: str, agenda_id: str) -> bool:
    """BRIEF 660: is this want an afterthought CORRECTION, by its agenda item
    (never by its words)?"""
    if str(origin or "") != AFTERTHOUGHT_ORIGIN or not agenda_id:
        return False
    from ..turn.afterthought import is_correction_offer

    return is_correction_offer(agenda_id)


def directive_for(origin: str, agenda_id: str = "") -> str:
    """The remark turn's directive for this origin: an afterthought's own
    (`submit.AFTERTHOUGHT_DIRECTIVE`), or, BRIEF 670, an undone act's
    (`submit.UNDONE_ACT_DIRECTIVE`, by its agenda item); every other remark's
    `DIRECTIVE`."""
    from . import submit as submit_mod

    if str(origin or "") == AFTERTHOUGHT_ORIGIN:
        from ..turn.afterthought import undone_act_of

        if agenda_id and undone_act_of(agenda_id):
            return submit_mod.UNDONE_ACT_DIRECTIVE
        return submit_mod.AFTERTHOUGHT_DIRECTIVE
    return submit_mod.DIRECTIVE


def _times(n: int) -> str:
    return "once" if n == 1 else ("twice" if n == 2 else f"{n} times")


def words_frame(*, subject: str = "", origin: str = "", why: str = "",
                note: str = "", store_key: str = "",
                raised_today: int = 0, unanswered: int = 0,
                cause: str = "", topic_turn: bool = False) -> str:
    """`WORDS_FRAME` with the want the remark is for, or with the empty-want clause.

    One function, because the frame and the want must agree about which branch
    they are in: a caller that appended its own clause would be the second place
    that knows what an absent subject means.

    **WHAT IS QUOTED, AND THE REFUSAL, TASK 219 step 1.** Three cases, and the
    discriminator is `store_key` being present, which is STRUCTURAL -- there is
    no regex here, no prefix test and no grammar for the subject's shape:

    * a `store_key` AND a `note`: the note is quoted. It is the producing
      faculty's own `question` text, resolved at the act site by the one
      resolver that lives beside the row's writer.
    * a `store_key` and NO `note`: `NO_WANT_FRAME`, and the caller counts
      `WANT_UNRESOLVED`. The subject is NOT a fallback here and that is the
      whole point: for a keyed item the subject is `as_row`'s SLUG of the key
      (`curiosity loom <hex>`), and quoting it is exactly the defect 213
      shipped -- the robot was handed its own id as the thing it had been
      meaning to say and told the room so, 7 of 7 post-213 loom and reverie
      remarks. A third faculty that ships a key and no readable row cannot put
      it in the robot's mouth, because this branch does not depend on
      recognising that faculty's spelling.
    * NO `store_key`: the subject is quoted exactly as before 219. becoming,
      intentions, rituals and the spool are these, and their subjects ARE
      words.

    `store_key` IS NEVER FORMATTED INTO THE RETURNED TEXT. It is read here only
    as present or absent. Anything that interpolates it reintroduces the defect.

    `why` is the GATE'S reason token (`gate`, an opening kind, a damper's name),
    not prose, so it is parenthesised as a tag rather than run into the sentence
    -- "because gate" reads as a sentence the model might try to complete.
    """
    quoted = want_text(subject=subject, note=note, store_key=store_key)
    if str(origin or "") == AFTERTHOUGHT_ORIGIN and quoted:
        #: BRIEF 646: its own frame, and nothing of the speak-first one.
        return AFTERTHOUGHT_FRAME.format(subject=quoted)
    if not quoted:
        return WORDS_FRAME + NO_WANT_FRAME
    where = str(origin or "").strip() or "your own reflection"
    tag = str(why or "").strip()
    #: TASK 310 step 5. The count is of raises BEFORE this one, so it is
    #: appended only when there was one: a first raise says nothing, which is
    #: the frame as it was.
    already = ""
    if int(raised_today) > 0:
        already = RAISED_TODAY_FRAME.format(n=_times(int(raised_today)))
        if int(unanswered) > 0:
            already += UNANSWERED_FRAME
    #: BRIEF 392: THE CAUSE, MEASURED. A ritual's subject ("welcome back")
    #: says nothing about how long; the line does, so the model is never left
    #: to invent "a week". Appended only when there is one.
    measured = CAUSE_FRAME.format(cause=" ".join(str(cause).split())) \
        if str(cause or "").strip() else ""
    turn = TOPIC_TURN_FRAME if topic_turn else ""
    return WORDS_FRAME + WANT_FRAME.format(
        subject=quoted, origin=where,
        why=f", and now is the moment for it ({tag})" if tag else "") + measured + already \
        + turn


def want_text(*, subject: str = "", note: str = "", store_key: str = "") -> str:
    """THE WANT IN WORDS, by `words_frame`'s three cases. "" when there is none.

    **TASK 355: EXTRACTED FROM `words_frame`, NOT WRITTEN BESIDE IT.** The act
    row's `want` and the Self block's `Just now` line quote exactly what the
    frame quotes, so the selection is one expression with two callers rather
    than a second resolver that could disagree with the first:

    * a `store_key` AND a `note`: the note (the faculty's own `question`);
    * a `store_key` and NO `note`: "" -- NEVER the subject, which for a keyed
      item is the slug of the key (219's defect);
    * NO `store_key`: the subject, whose words ARE the want.

    The note itself is still resolved at the act site by
    `mind.residents.note_for_key` and nowhere else.
    """
    keyed = bool(str(store_key or "").strip())
    return str(note or "").strip() if keyed else str(subject or "").strip()


def _act_want(subject: str, note: str, store_key: str, origin: str,
              agenda_id: str) -> dict[str, Any]:
    """TASK 355: the want keywords for an act this job falls back to (INSTEAD,
    the overlong glance), so that act carries the same want as the remark."""
    return {"want": want_text(subject=subject, note=note, store_key=store_key),
            "subject_chars": len(subject or ""), "origin": str(origin or ""),
            "agenda_id": str(agenda_id or "")}


def want_reason(*, note: str = "", store_key: str = "") -> str:
    """`WANT_UNRESOLVED` or "", by the SAME predicate `words_frame` branches on.

    One expression of "a key was carried and nothing resolved", so the row and
    the frame cannot disagree about which branch the call was in. A row that
    said the frame refused while the frame quoted the note (or the reverse)
    would be a census reading the opposite of what the model was asked.
    """
    keyed = bool(str(store_key or "").strip())
    if keyed and not str(note or "").strip():
        return WANT_UNRESOLVED
    return ""

#: `INSTEAD: <n>`, anchored, with the rung as a NUMBER because that is the
#: vocabulary the gate, the act row and `bid.compose` all already use -- naming the
#: rungs again in words here would be the second vocabulary this repo keeps paying
#: for. Bounded to one line so a sentence that happens to contain the word cannot
#: match.
INSTEAD_RE = __import__("re").compile(r"(?im)^[ \t]*INSTEAD[ \t]*:[ \t]*([0-5])\b")

WORDS_TIMEOUT_S = 120.0


def parse_words(text: Any) -> tuple[str, int | None]:
    """`(outcome, rung)` from the run's reply: `words`, `stay_silent` or `instead`.

    **`STAY_SILENT` IS READ WITH `deliver.SENTINELS`' OWN TOKEN**, and it is checked
    before `INSTEAD` because a reply carrying both is declining -- the quieter
    reading of an ambiguous answer, which is the direction this whole layer errs in.

    A rung the robot cannot perform reads as `words` with no rung rather than as an
    `instead`: 4 and 5 are speech, so "say something smaller" naming rung 4 is not
    smaller, and acting on it would be the model choosing its own ladder.
    """
    body = str(text or "")
    if not body.strip():
        #: An EMPTY reply is a SILENT run, which this brain persists as `""`
        #: (`history.py`'s `SILENT_MARKER` comment). Silence is the decline.
        return "stay_silent", None
    from ..mind_loop.deliver import SENTINELS

    if SENTINELS[0] in body:
        return "stay_silent", None
    found = INSTEAD_RE.search(body)
    if found is None:
        return "words", None
    rung = int(found.group(1))
    if rung not in rows.ACT_RUNGS + (rows.RUNG_COMPOSED, rows.RUNG_VALENCE):
        return "words", None
    return "instead", rung


#: TASK 219 STEP 2: the fourth outcome, and the ONLY name for it. A reply that is
#: `words` and longer than `REMARK_SPOKEN_MAX_CHARS` is not spoken and is counted
#: here, with its `note_chars` on the row, so the census that re-takes the bound
#: and the census that counts the refusals read the same column.
OVERLONG = "overlong"


def remark_verdict(text: Any) -> tuple[str, int | None]:
    """`parse_words`, plus the bound: `words` | `stay_silent` | `instead` | `overlong`.

    **ONE OWNER OF "MAY THE ROBOT SAY THIS OUT LOUD".** Two callers, and they must
    never disagree: `speakable` below, which the engine's `RemarkHold` is wired
    with and which decides what reaches the speaker, and `l4.words`, which writes
    the row that says what happened. Before 219 those were the same thing by
    accident -- the reply streamed to TTS clause by clause and `parse_words` read
    the terminal 76.9 s later -- and the row could not have contradicted the
    speaker because the speaker never asked. Now it could, so there is one
    function and both call it.

    The order is the quieter reading first, as `parse_words` already errs:
    `stay_silent` and `instead` are decisions the model made and are never
    `overlong`, however long the reasoning around them ran. Only a reply that
    would otherwise have been SPOKEN is measured against the bound.

    The length is `len(text.strip())`, which is the SAME expression `l4.words`
    writes as `note_chars` -- so a row reading `note_chars: 401` beside
    `reason: overlong` is one measurement and not two.
    """
    outcome, rung = parse_words(text)
    if outcome != "words":
        return outcome, rung
    if len(str(text or "").strip()) > REMARK_SPOKEN_MAX_CHARS:
        return OVERLONG, None
    return "words", None


def speakable(text: Any) -> bool:
    """May this remark reply reach the speaker? The engine's hold asks THIS.

    Wired into `gates.RemarkHold` by `app.py`, because `turn/` cannot import
    `brain/social/` (the cycle `turn/states.py`'s `SOCIAL_TRIGGER` note names).
    A one-line adapter and not a second predicate: everything it knows it gets
    from `remark_verdict`.

    `stay_silent` returns False here as well as in the hold's own sentinel test,
    which is deliberate redundancy in the safe direction -- the hold checks
    `contains_sentinel` first and never reaches this for a decline, and if that
    order ever changed the answer would still be silence.
    """
    return remark_verdict(text)[0] == "words"


async def words(engine: Any, store: Any, *, enabled: bool, rest_factor: float,
                #: TASK 171 / DECISION 69: forwarded to `submit`, never
                #: re-derived from `rest_factor` here.
                asleep: bool = False,
                hold: Any = None, tts_ok: Any = None, answerer: Any = None,
                session_id: str = "reachy", who: str | None = None,
                agenda_id: str = "", why: str = "", valence: float = 0.0,
                #: TASK 213: THE WANT. Forwarded from the gate's decision by
                #: `perform`, never re-derived here -- `l4` has no candidate and
                #: no agenda, and a second reader of the item would be the
                #: two-spellings fault these keywords exist to avoid. Empty is a
                #: real and frequent value (curiosity and rhythm candidates carry
                #: no subject), which is why `words_frame` has a branch for it
                #: rather than a default string.
                subject: str = "", origin: str = "", source: str = "",
                #: TASK 219 step 1: THE NOTE AND ITS KEY, both forwarded from
                #: `perform`, neither resolved here. `store_key` is the
                #: producing faculty's exact `state` key and `note` is that
                #: row's own `question` text; `l4` reads the key ONLY as
                #: present-or-absent (`words_frame`'s structural branch) and
                #: never formats it into a prompt, because `subject` for a keyed
                #: item is the SLUG of this key and quoting that is the defect
                #: 213 shipped. The resolver lives beside the row's writer
                #: (`mind.residents.note_for_key`) and there is exactly one.
                note: str = "", store_key: str = "",
                #: TASK 310 step 5: forwarded from `perform`, which reads them
                #: off the agenda's cooling table. Counts, never words, and
                #: never re-derived here for the reason the block above gives.
                raised_today: int = 0, unanswered: int = 0,
                #: BRIEF 392: a ritual's measured cause, from `rituals.claim`.
                cause: str = "",
                in_conversation: bool = False,
                #: BRIEF 632 (rider 2): the decider turned the topic at a lull.
                topic_turn: bool = False,
                #: BRIEF 484 (11): how far the gate's act cleared its floor
                #: (`perform`), weighed against the words job's pressure.
                want: float = 1.0,
                now: float | None = None) -> dict[str, Any]:
    """One remark, or the reason there was none. ONE Tier A call. Never raises.

    **ONE CALL, ruled 2026-10-03.** The remark turn IS the deliberation: E2's
    submitter puts it on Ryan's own session (so it carries his prefix, which is why
    it is Tier A and not Tier B) and the RUN'S REPLY is the words. `STAY_SILENT` and
    `INSTEAD: <n>` are read out of that reply. The brief's earlier "nothing
    submitted" reading would have cost a second Tier A call per remark, one of them
    while Ryan may be mid-sentence, and it was withdrawn.

    So **`stay_silent` here means the robot chose not to speak, not that nothing
    was submitted**: the run happened, its terminal is SILENT or its text is the
    token, and the row says which. That is the honest account of a one-call design
    and the row is what a census reads.
    """
    at = time.time() if now is None else float(now)
    #: BRIEF 521: the doors' reads on a worker thread, as `interpret`'s are.
    gate = await asyncio.to_thread(pre_checks, store, rows.L4_WORDS, enabled=enabled,
                                   engine=engine, now=at, want=want)
    if not gate["open"]:
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=False,
                       reason=gate["refusal"], who=who)

    from . import submit as submit_mod

    #: TASK 213: the frame is BUILT per remark now, because it carries the want.
    #: `WORDS_FRAME` alone was a constant and is still the fixed part of it; the
    #: DIRECTIVE in the user position does not move, so the cached prefix is
    #: untouched and only the system position differs between remarks.
    frame = words_frame(subject=subject, origin=origin, why=why,
                        note=note, store_key=store_key,
                        raised_today=raised_today, unanswered=unanswered,
                        cause=cause, topic_turn=topic_turn)
    #: TASK 219 step 1: computed ONCE, from the same predicate the frame branched
    #: on, and carried onto every row written after the frame exists. It is a
    #: fact about the FRAME, so it is written whatever the reply turns out to be.
    want = want_reason(note=note, store_key=store_key)
    sent = await submit_mod.submit(
        engine, store, enabled=enabled, rest_factor=rest_factor, asleep=asleep,
        hold=hold,
        tts_ok=tts_ok, session_id=session_id, agenda_id=agenda_id, why=why,
        system_context=frame, now=at,
        directive=directive_for(origin, agenda_id),
        #: BRIEF 660: an afterthought CORRECTION passes the speaking door.
        correction=_is_correction(origin, agenda_id))
    if not sent.get("delivered"):
        #: E2's own refusal, carried through with ITS reason rather than renamed:
        #: `resting`, `speaking`, `run_in_flight`, `tts_down`, `busy`. A census that
        #: had to join two vocabularies to count one refusal is a census nobody runs.
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=False,
                       reason=str(sent.get("reason") or "busy"), who=who,
                       run_id=sent.get("run_id"),
                       subject_chars=len(subject or ""), origin=origin, want=want)

    run_id = str(sent.get("run_id") or "")
    started = time.monotonic()
    try:
        from ..mind_loop.deliver import await_terminal

        outcome = await await_terminal(store, run_id, timeout_s=WORDS_TIMEOUT_S)
        text = getattr(outcome, "text", "") or ""
    except Exception:  # noqa: BLE001 - a lost terminal is a reason, not a crash
        log.warning("l4: the remark's terminal was not read", exc_info=True)
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="call_failed", run_id=run_id, who=who,
                       call_ms=int((time.monotonic() - started) * 1000),
                       subject_chars=len(subject or ""), origin=origin, want=want)

    call_ms = int((time.monotonic() - started) * 1000)
    #: TASK 219 STEP 2: `remark_verdict`, not `parse_words`, and it is the SAME
    #: call the engine's `RemarkHold` made at this run's terminal a moment ago
    #: (`app.py` wires it `speakable`). So the row below and what the speaker
    #: received cannot disagree: one function, two callers.
    if str(origin or "") == AFTERTHOUGHT_ORIGIN:
        #: BRIEF 646: the hold dropped this follow-up at its terminal (empty, a
        #: tag alone, a greeting or farewell, a repeat): nothing was spoken,
        #: and it is recorded as the drop it was, never as words.
        from ..turn.afterthought import dropped

        reason = dropped(run_id)
        if reason:
            return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                           reason=f"afterthought_{reason}", run_id=run_id, who=who,
                           call_ms=call_ms, subject_chars=len(subject or ""),
                           origin=origin, want=want)
    outcome_kind, rung = remark_verdict(text)
    if outcome_kind == OVERLONG:
        #: **THE REPLY WAS A DELIBERATION AND NOBODY HEARD IT.** The hold
        #: withheld every byte (`gates.RemarkHold.flush`, `withheld`), so there
        #: is no speech to stop here and nothing to undo -- this is the RECORD
        #: of a refusal that already happened upstream, which is why it writes
        #: `note_chars` beside the reason: the bound and the census that will
        #: re-take it read the same column.
        #:
        #: Then the quieter thing the frame itself offers, rung 0 (a glance),
        #: through the ONE door that performs a rung -- `answerer.initiate`,
        #: exactly as the `instead` branch below does, with the same rest clamp
        #: and the same speaking refusal applied at the act's own door. The
        #: robot still noticed him; it just does not read its reasoning out.
        acted = None
        if answerer is not None:
            from .bid import kept

            acted = answerer.initiate(rung=rows.RUNG_GLANCE, who=who,
                                      why=why or "l4_overlong", valence=valence,
                                      in_conversation=in_conversation,
                                      **_act_want(subject, note, store_key,
                                                  origin, agenda_id))
            #: BRIEF 521: its want, kept on a worker thread.
            await kept(answerer)
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason=OVERLONG, rung=rows.RUNG_GLANCE if acted else None,
                       note_chars=len(text.strip()),
                       run_id=run_id, who=who, call_ms=call_ms,
                       subject_chars=len(subject or ""), origin=origin, want=want)
    if outcome_kind == "stay_silent":
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="stay_silent", run_id=run_id, who=who, call_ms=call_ms,
                       subject_chars=len(subject or ""), origin=origin, want=want)
    if outcome_kind == "instead" and rung is not None:
        #: ROUTED TO `bid.py`, whose `initiate` is the one thing that performs a
        #: rung: it applies the rest clamp and the speaking refusal again at the
        #: act's own door and writes the `social.act` row. This module does not
        #: compose frames -- that would be the second place that knows what a rung
        #: IS, and `compose` is the first.
        acted = None
        if answerer is not None:
            #: TASK 164: the INSTEAD route's act is an act, so it carries the
            #: same reading as `perform`'s own. Threaded from `perform` and
            #: never re-derived here: `l4` has no scene row and a second
            #: reader of `conversation.state` would be the two-spellings
            #: fault this one keyword exists to avoid.
            from .bid import kept

            acted = answerer.initiate(rung=rung, who=who, why=why or "l4_instead",
                                      valence=valence,
                                      in_conversation=in_conversation,
                                      **_act_want(subject, note, store_key,
                                                  origin, agenda_id))
            await kept(answerer)
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="instead" if acted else "instead_declined",
                       rung=rung, run_id=run_id, who=who, call_ms=call_ms,
                       subject_chars=len(subject or ""), origin=origin, want=want)
    #: WORDS. The row carries the LENGTH and never the sentence: the words are the
    #: robot's own and may be recorded as lengths and kinds, and the history they
    #: render beside is HIS.
    said = _record(store, rows.L4_WORDS, gate, ts=at, admitted=True, reason="",
                   kind="words", note_chars=len(text.strip()), run_id=run_id,
                   who=who, call_ms=call_ms,
                   subject_chars=len(subject or ""), origin=origin, want=want)
    #: **TASK 316: THE SENTENCE IS REPORTED TO THE CALLER AND STILL NOT WRITTEN
    #: TO THE ROW.** The bargain above is about the `social` ROW -- kinds, times
    #: and lengths -- and it is untouched: `_record`'s payload has no text key
    #: and this line adds none. What it adds is the in-process return, because
    #: 6.4's honour is "an honoured day needs a SPOKEN LINE" and
    #: `rituals.honor`'s `said` column is what the relational mint's judge reads
    #: ("these are lines you actually said on this beat"). `perform` is the one
    #: caller that needs it and the alternative was for it to honour on a
    #: sentence nobody said, which is extraction bug 2 in a new place.
    #:
    #: ONLY ON THIS BRANCH. Every refusal above returns without it, so a caller
    #: reading `text` on a `stay_silent`, `instead`, `capped` or `call_failed`
    #: outcome gets "" -- absent and silent are the same answer here because
    #: neither of them is a line the robot said.
    said["text"] = text.strip()
    return said


# ------------------------------------------------------------------- the row


def _record(store: Any, job: str, gate: Mapping[str, Any], *, admitted: bool,
            reason: str | None, ts: float, kind: str | None = None,
            rung: int | None = None, note_chars: int | None = None,
            call_ms: int | None = None, run_id: str | None = None,
            opening: Any = None, who: str | None = None,
            subject_chars: int | None = None,
            origin: str | None = None,
            want: str | None = None) -> dict[str, Any]:
    """One `social.l4` row per attempt. **This row IS the cap's record**, which is
    why `admitted` is written on every one of them and why the cap counts only the
    admitted: the row has to be able to say "refused" without making the next
    refusal more likely."""
    payload = {
        "event": rows.L4,
        #: THE JOB'S OWN STAMP, which the cap ages against (see `used_this_hour`).
        #: Epoch seconds rather than ISO, because the only reader is arithmetic and
        #: a string comparison against a cutoff is the trap CLAUDE.md names in three
        #: directions.
        "ts": round(float(ts), 3),
        "job": job,
        "admitted": bool(admitted),
        "reason": reason or "",
        #: BRIEF 484 (11): the job's pressure and the want's strength it was
        #: weighed against, where the cap was; `used` stays, a fact.
        "pressure": float(gate.get("pressure", 0.0)),
        "strength": float(gate.get("strength", 0.0)),
        "used": int(gate.get("used", 0)),
        "kind": kind,
        "rung": rung,
        "note_chars": note_chars,
        "call_ms": call_ms,
        "tier": INTERPRET_TIER if job == rows.L4_INTERPRET else "a",
        "run_id": run_id,
        "opening": opening if isinstance(opening, str) else None,
        "who": who,
        #: TASK 213: THE WANT'S LENGTH AND ITS SHELF, NEVER THE WANT. The subject
        #: is the robot's own note and the `social` source's rule is kinds, times
        #: and counts, so the row carries `len()` and the origin literal and no
        #: text -- `note_chars` beside it has carried exactly this bargain since
        #: E3.
        #:
        #: **0 AND None ARE DIFFERENT READINGS AND BOTH ARE WANTED.** `0` is a
        #: words row whose decision carried no subject (a curiosity or rhythm
        #: candidate, which legitimately have none); `None` is a row of a job
        #: that has no want at all (`interpret`, `thought`). A single zero for
        #: both would be the absent-reported-as-zero fault that cost this repo a
        #: counter pair, and the after-census for 213 reads exactly this column
        #: against a before-side that is zero rows, not zero chars.
        "subject_chars": subject_chars,
        "origin": origin,
        #: TASK 219 step 1: "" when the frame carried a want it could speak (a
        #: resolved note, or a keyless item whose subject IS words), and
        #: `want_unresolved` when the item carried its faculty's key and the
        #: note resolved to nothing -- the structural refusal, counted.
        #:
        #: **None IS A THIRD READING AND IS WANTED**, exactly as it is for
        #: `subject_chars` above: None is a row of a job with no want at all
        #: (`interpret`, `thought`) or a words row refused at the GATE, before a
        #: frame existed to carry one. Folding that to "" would count every
        #: capped remark as a want that resolved fine.
        #:
        #: NOT in `reason`: `perform` reads `reason == ""` as `spoke` and marks
        #: the agenda item raised on it, so a refusal written there would stop
        #: the once-a-day guard being marked. The two columns answer different
        #: questions -- this one is about the frame, `reason` is about the reply.
        "want": want,
    }
    try:
        store.append("ledger", {"source": rows.SOURCE, "json": payload}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a row never costs the call
        log.warning("l4: the row failed", exc_info=True)
    #: `run_id` IS RETURNED, not only written: E3.1's `perform` writes the
    #: `social.act` row for a remark and needs the run id as the join to this row.
    #: It was missing from this dict and the first sequence test caught it -- a
    #: caller that had to reach into `row` to find it would be reading a record
    #: rather than being told.
    return {"job": job, "admitted": bool(admitted), "reason": reason or "",
            "kind": kind, "rung": rung, "call_ms": call_ms, "run_id": run_id,
            "row": payload}


__all__ = [
    "INSTEAD_RE",
    "INTERPRET_ENV",
    "INTERPRET_MAX_TOKENS",
    "INTERPRET_PRIORITY",
    "INTERPRET_SCHEMA",
    "INTERPRET_SYSTEM",
    "INTERPRET_TIER",
    "INTERPRET_TIMEOUT_S",
    "REFUSALS",
    "SPEECH_ENV",
    "WANT_UNRESOLVED",
    "WORDS_FRAME",
    "WORDS_TIMEOUT_S",
    "WRITER",
    "interpret",
    "interpret_request",
    "parse_interpretation",
    "parse_words",
    "pre_checks",
    "scene_brief",
    "since_last_admitted",
    "pressure_of",
    "used_this_hour",
    "want_reason",
    "RAISED_TODAY_FRAME",
    "UNANSWERED_FRAME",
    "words_frame",
]
