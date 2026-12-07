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
import functools
import logging
import time
from collections.abc import Mapping, Sequence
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
        #: BRIEF 690 (2): a call nothing was heard from, and not by the
        #: model's choice, charges nothing (`charged` false). A row without
        #: the key (before 690) is charged, as it was.
        if body.get("charged") is False:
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


#: **BRIEF 709 (3): A LINE IN FLIGHT WEIGHS ON THE NEXT.** Two lull remarks
#: ran together on 11-30 04:43 ("Changing the subject on you ..." then, 3.6 s
#: later, "On another subject ..."): one occasion decided both at 04:43:39.85
#: (the gate's own floor terms carried the first, `episode_said` 6.0, but the
#: second's welcome draw of 0.89 cleared any floor), and since 693 (b) the
#: loop performs the next decision at the first line's FINAL, while its audio
#: plays. The words job's own pressure (`L4_W` per admitted call) is what
#: spaces two lines, and it read 0.0: the first call's row is written only
#: when its audio has ended (693 (b)'s follow), after the second was asked.
#: So an admitted words call is weighed from its admission (`at`, the stamp
#: its row will carry) until its row is written: the same `L4_W` and
#: `L4_HL_S`, no count. Process memory, by call; a row already written for
#: the stamp is not weighed twice.
_WORDS_IN_FLIGHT: dict[int, float] = {}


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
    if job == rows.L4_WORDS:
        written = set(stamps)
        flying = [t for t in list(_WORDS_IN_FLIGHT.values()) if t not in written]
        stamps = sorted([*stamps, *flying], reverse=True)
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
    from ..turn import sampling as _sampling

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
        **_sampling.request_kwargs(_sampling.JUDGING),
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
#: BRIEF 728: IN THE FIRST PERSON, WITH HIM IN THE THIRD, so a sentence the
#: model echoes is still true. It read "You are about to speak first ...
#: Otherwise say the one thing you have been meaning to say", and the model
#: turned it onto him ("you were going to say something about Alec", 12-01).
WORDS_FRAME = (
    "I am about to speak first, unprompted. Two answers other than words are "
    "open to me and both are real choices, not failures:\n"
    "  * I reply exactly STAY_SILENT if saying anything now would be worse than "
    "saying nothing;\n"
    "  * I reply exactly INSTEAD: <n> with n 0, 1, 2 or 3 if something smaller than "
    "a sentence fits better -- 0 a glance, 1 a small curious lift of my "
    "antennas, 2 a glance with a stronger feeling and a short tick, 3 a show of "
    "what I feel.\n"
    "Otherwise I say one thing to him, in a sentence or two, and nothing else."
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
#: BRIEF 728: THE TELLING FRAME (design 3.2). It replaced "The thing you have
#: been meaning to say is this note of your own". The note is still the robot's
#: own (219's resolver), quoted as the point; where it comes from and what
#: recall returned on it follow (`GROUNDS_FRAME`, `KNOWS_FRAME`), then the
#: form's clause (`FORM_FRAMES`).
WANT_FRAME = (
    "\n\nI have something of my own to tell him. Nobody asked for it.\n"
    "The point: “{subject}”\n"
    "It reached my agenda from {origin}{why}. It is my own note, not a quotation "
    "of anyone and not a script."
)
#: BRIEF 728b (item 9): AN `ask` ITEM'S OWN OPENING. Under `WANT_FRAME` a
#: question row was "something of my own to tell him" with the question as
#: "The point", and the model told the answer in his voice ("Do you two argue
#: over the picks, or do you just take turns?" -> "We take turns, mostly.",
#: bench/728 item 9: its form was `ask` and its recall held nothing of turns).
#: The quoted note is named as the question it asks HIM.
ASK_WANT_FRAME = (
    "\n\nI have a question of my own to ask him. Nobody asked for it.\n"
    "My question for him: “{subject}”\n"
    "It reached my agenda from {origin}{why}. It is my own note, not a quotation "
    "of anyone and not a script."
)
#: BRIEF 728: each ground worded by its standing (`mind.telling.ground_line`):
#: "he told me on <day>: “...”", "I read (<source>, <day>): ...", BRIEF 741:
#: "my guess, not confirmed: ...", "the camera's account, it looked like: ...",
#: "I overheard, not said to me, on <day>: “...”".
GROUNDS_FRAME = "\nWhere it comes from:\n{lines}"
#: BRIEF 728: what the raise's recall returned on the note
#: (`mind.telling.knows`), each with its standing. Absent when nothing was.
KNOWS_FRAME = "\nWhat I already know about it:\n{lines}"
#: BRIEF 728: THE FORM, set by code from what the item is
#: (`mind.telling.form_of`). BRIEF 742: `tell_ask` when the look found his line.
TELL_FORM = "tell"
ASK_FORM = "ask"
#: BRIEF 742: an ask whose look found his own line on it (`mind.telling.look`).
TELL_ASK_FORM = "tell_ask"
#: BRIEF 730 (planning's ruling on the follow-ups): a follow-up's grounds are
#: every turn of his it rests on, quoted, and it may refer to nothing else of
#: what passed between them.
FOLLOWUP_ORIGIN = "followup"
FOLLOWUP_ONLY_FRAME = (
    "\nOf what passed between us I refer only to what these quotes of his hold; "
    "nothing else of that day, and nothing we said or did that they do not show.")
#: BRIEF 730 (planning's round-3 ruling (4)): THE FRAME FOR NEWS. He has not
#: heard it; the line says where it read it and what happened, first; never
#: "you know that story", and nothing about itself it was not given.
NEWS_ORIGIN = "feed"
NEWS_FRAME = (
    "\nHe has not heard this news. I say that I read it, where, and what happened: "
    "every name, number, place and day as the note gives them and no other. I do "
    "not suppose he knows it, I say nothing of him, and of myself only that I read "
    "it and at most a plain reaction.")
#: BRIEF 767 (6): NEWS'S OWN FORM, in place of the tell form.
NEWS_FORM_FRAME = (
    "\nI say it in a sentence or two, the way a person passes on a story they read, "
    "and stop: no question, and I do not speak of him or to him as “you”.")
#: BRIEF 741 (3): WHAT MAY BE SAID AS FACT ABOUT HIM. Live 12-02 20:06:46Z
#: (50618): "You were testing mics Friday." from its own Friday line and a
#: guess; he: "I wasn't testing mics Friday". On every ask and tell.
STANDING_RULE_FRAME = (
    "\nOf him I state as fact (what he did, meant, felt or said) only what he told "
    "me. What rests on the camera's account, on something I overheard, on my own "
    "guess or on something I said myself, I say as my impression (“it looked like "
    "you were ...”, “I guessed ...”) or ask him openly.")
#: BRIEF 758 (his words, 12-02: "A question resting on something overheard can
#: be asked, but it should know that it wasn't part of a conversation and that
#: it overheard it"). On an item whose grounds are overheard speech alone (with
#: at most its own thought): when, and that it was not said to it.
OVERHEARD_FRAME = (
    "\nWhat this rests on I overheard{when}: it was not said to me and was not part "
    "of a talk with me. My line says so in my own words (“I overheard ... the other "
    "day”), and never puts it to him as something he said, told me or mentioned to me.")
#: BRIEF 774 (step 3, decision 341: "guiding it to check if I'm free before
#: asking a question out of the blue ... this shouldn't be a hard rule or a
#: explicit script it reads"). The ground is the camera's (`STANDING_WORDS`'
#: seen form) with its age; the frame states it and the one more answer open,
#: and gives no words for the check.
BUSY_FRAME = (
    "\nRight now:\n- {ground}\n"
    "So I may first ask him whether he has a moment, and leave the thing itself "
    "for when he says yes: then I reply exactly FIRST: followed by that short line "
    "of my own, which holds nothing of the thing itself. Or I go ahead, or I reply "
    "STAY_SILENT.")
FORM_FRAMES: dict[str, str] = {
    TELL_FORM: ("\nI say the one thing to him, as “you”, in a sentence, the way a "
                "person shares something, and stop: no question at the end."),
    #: BRIEF 728b (item 9): the answer is his; the line never gives it.
    ASK_FORM: ("\nI say to him, as “you”, what I already know in a few words, as I "
               "know it (what he told me as his, the rest as how it looked or my "
               "guess), then "
               "ask him the one question, and stop. The answer is his to give: I "
               "never answer it for him, and never speak as him or as “we” about "
               "what he does."),
    #: BRIEF 742 (design 3.7): it looked before asking and he had told it.
    TELL_ASK_FORM: ("\nHe already told me about this (above, as his words). I say "
                    "to him, as “you”, what he told me, as his (“you said ...”), and "
                    "a short question, not a list of them, about what he thinks of it or did "
                    "since, then stop. I never ask what his words above already "
                    "answer."),
}

#: THE EMPTY-WANT BRANCH, and the duration clause in it is load-bearing rather
#: than decorative. A curiosity or rhythm candidate carries no subject at all
#: (`moment.py:2241-2245` says so), so this branch is reached legitimately and
#: often; without it the model falls back on the same presence duration and the
#: fix would move the remark's shape only on the agenda path.
NO_WANT_FRAME = (
    "\n\nI have no particular thing noted to say. I do NOT fall back on how long "
    "anyone has been present or how long anything has taken: a duration is not a "
    "thing worth saying first. Either I say the smallest TRUE thing about this "
    "moment, or I reply exactly STAY_SILENT."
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
    "\n\nI have already brought this up {n} today."
)
UNANSWERED_FRAME = (
    " He did not take it up. I say it differently or not at all -- and if there "
    "is nothing new to say about it, I reply exactly STAY_SILENT."
)


#: BRIEF 392: the measured cause, quoted as fact and bounded to it.
CAUSE_FRAME = (
    "\n\nWhat is measured, and all that is: {cause} I do not say it has been "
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
#: topic at the pause after its reply (`moment.TOPIC_TURN_KEY`). BRIEF 723: NO
#: EXAMPLE OPENER. The model copied the two it was offered word for word ("On
#: another subject." opened three lines he heard, "Changing the subject" three
#: more), as 697 B found of every example; it turns as a person does.
TOPIC_TURN_FRAME = (
    "\n\nHe and I have just been talking about something else, and this is a "
    "change of subject. I turn to it the way a person does in conversation, without "
    "announcing it: no opening words that name the change, just the new thing."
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
                cause: str = "", topic_turn: bool = False,
                grounds: Sequence[str] = (), knows: Sequence[str] = (),
                form: str = TELL_FORM, busy: str = "") -> str:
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

    BRIEF 728: THE TELLING FRAME. `grounds` (where it comes from) and `knows`
    (what the raise's recall returned on the note) are lines already worded by
    their standing (`mind.telling.ground_lines`); `form` is `tell` or `ask`
    (`mind.telling.form_of`), and an unknown form is `tell`.
    """
    quoted = want_text(subject=subject, note=note, store_key=store_key)
    if str(origin or "") == AFTERTHOUGHT_ORIGIN and quoted:
        #: BRIEF 646: its own frame, and nothing of the speak-first one.
        return AFTERTHOUGHT_FRAME.format(subject=quoted)
    if not quoted:
        return WORDS_FRAME + NO_WANT_FRAME
    where = str(origin or "").strip() or "my own reflection"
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
    told = _listed(GROUNDS_FRAME, grounds) + _listed(KNOWS_FRAME, knows)
    if str(origin or "") == FOLLOWUP_ORIGIN:
        told += FOLLOWUP_ONLY_FRAME
    if str(origin or "") == NEWS_ORIGIN:
        told += NEWS_FRAME
    elif str(origin or "") not in GREETING_ORIGINS:
        #: BRIEF 741 (3): every other ask and tell.
        told += STANDING_RULE_FRAME
    if overheard_alone(grounds):
        told += OVERHEARD_FRAME.format(when=overheard_when(grounds))
    shape = FORM_FRAMES.get(str(form or ""), FORM_FRAMES[TELL_FORM])
    if str(origin or "") == NEWS_ORIGIN:
        #: BRIEF 767 (6): news has its own form: the tell form said to speak
        #: to him as "you", and the news check refuses any "you".
        shape = NEWS_FORM_FRAME
    #: BRIEF 728b (item 9): a question is opened as a question for him.
    opening = ASK_WANT_FRAME if str(form or "") == ASK_FORM else WANT_FRAME
    #: BRIEF 774 (step 3): he looks busy, by the camera's account: the fact,
    #: and that it may check first. No wording is given.
    hedge = BUSY_FRAME.format(ground=" ".join(str(busy).split())) \
        if str(busy or "").strip() else ""
    return WORDS_FRAME + opening.format(
        subject=quoted, origin=where,
        why=f", and now is the moment for it ({tag})" if tag else "") + told + hedge \
        + shape + measured + already + turn


def _listed(frame: str, lines: Sequence[str]) -> str:
    """BRIEF 728: a frame's list of lines, "" when there are none."""
    kept = [" ".join(str(x).split()) for x in lines or () if str(x or "").strip()]
    return frame.format(lines="\n".join(f"- {x}" for x in kept)) if kept else ""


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


# ------------------------------------------------- BRIEF 690: what was heard

#: BRIEF 690 (1): WHAT BECAME OF A WORDS CALL, NAMED, on the `social.l4` row,
#: the act row and the console's Speaking up. `await_terminal` returns `""`
#: for a SILENT, an ABORTED, an ERROR and a timeout alike, so the run's own
#: STATE is read (`outcome_of`), never the text alone.
OUTCOME_SPOKEN = "spoken"
#: The model's own choice: `STAY_SILENT` (or an empty reply).
OUTCOME_SILENT = "silent"
#: The model's own choice: `INSTEAD: <n>`, a smaller act.
OUTCOME_INSTEAD = "instead"
#: Preempted: his turn, a presence turn, an abort took the slot back.
OUTCOME_ABORTED = "aborted"
#: The engine's error, a lost terminal, or no terminal by `WORDS_TIMEOUT_S`.
OUTCOME_ERROR = "error"
#: BRIEF 690 (6): the reply restated a directive twice (`directive_echo`'s
#: vote refused it, the engine's one retry refused again): nothing said.
OUTCOME_ECHO = "echo"
#: BRIEF 690 (5): a line that failed its checks (`unspeakable`) twice, or a
#: line 219's bound or 660's follow-up drop withheld: nothing said.
OUTCOME_DROPPED = "dropped_unspeakable"
#: No call was made: l4's own door (`pressure`, `knob_off`, `no_engine`) or
#: the submitter's (`speaking`, `tts_down`, `dropped`, ...), named in `reason`.
OUTCOME_REFUSED = "refused"
#: BRIEF 693 (b): HIS BARGE-IN ENDED THE LINE'S AUDIO BEFORE ITS END. Turn
#: 46001 (11-29 18:51:16Z) was named `spoken` at its run's FINAL while only
#: "Changing the subject." (640 ms) was heard before he spoke. The row carries
#: what WAS heard (`heard_ms`, `heard_clauses`, `heard_chars`); it is not
#: charged as said and the item is not marked raised.
OUTCOME_BARGED = "barged"
#: BRIEF 774 (step 3): THE MODEL'S OWN CHOICE TO CHECK FIRST (`FIRST:`): a
#: short line of its own asking whether he has a moment was SPOKEN, and the
#: thing itself was not. The want is NOT spent (as an unheard line keeps its
#: want, 693): his reply opens the conversation with the want offered first
#: (`last_bid`'s `first` state), and "not now", a no or no reply holds it.
OUTCOME_FIRST = "first"
OUTCOMES: tuple[str, ...] = (OUTCOME_SPOKEN, OUTCOME_SILENT, OUTCOME_INSTEAD,
                             OUTCOME_ABORTED, OUTCOME_ERROR, OUTCOME_ECHO,
                             OUTCOME_DROPPED, OUTCOME_REFUSED, OUTCOME_BARGED,
                             OUTCOME_FIRST)
#: BRIEF 690 (2): NOTHING WAS HEARD, AND NOT BY THE MODEL'S CHOICE. Such an
#: outcome charges neither this job's pressure nor the gate's episode
#: pressure, keeps no intention fired and spends no ritual; `silent` and
#: `instead` are the model's own and are charged as before. BRIEF 693: a
#: barged line was not heard as said, and is one of these.
UNHEARD: frozenset[str] = frozenset({OUTCOME_ABORTED, OUTCOME_ERROR, OUTCOME_ECHO,
                                     OUTCOME_DROPPED, OUTCOME_REFUSED, OUTCOME_BARGED})

#: BRIEF 693 (b): A LINE IS `spoken` ONLY AT ITS AUDIO'S END, AND ITS OUTCOME
#: FOLLOWS THE SPEECH OUTCOME AND NOTHING ELSE (planning's ruling). After a
#: FINAL with words the job follows the turn's `speech_outcome` (`mind_loop.
#: speech_outcome`, the gateway's record of what became of its audio):
#: `spoken` (`audio.end`) is spoken, whatever onsets of his came while it
#: played; `cut` or `cancelled` by a barge is `barged` with what was heard, by
#: anything else an `error` (`audio_cut`); a `silent` with no audio opened for
#: `NO_AUDIO_GRACE_S` (the terminal writes `silent` 0.41-0.59 s before a
#: driven reply's first PCM, task 75; 3.2 and 4.0 s on 47287 and 47306) an
#: `error` (`no_audio`), counted only once the gateway is not producing it
#: (`SpeechOutcomeRecorder.producing`). NEITHER by the
#: audio's EXPECTED END -- its first audio plus the clauses' audio sent so far
#: (`SpeechOutcomeRecorder.expected_end`) -- plus `AUDIO_END_MARGIN_S`, or by
#: `AUDIO_FOLLOW_S` with no audio at all, is an `error` (`no_outcome`),
#: charged as unheard. His onset only marks that a barge may be coming
#: (`on_onset`). Only where the process's recorder writes this store's outcomes
#: (`SpeechOutcomeRecorder.follows`); elsewhere nothing records audio and the
#: FINAL is named as before.
AUDIO_FOLLOW_S = 60.0
AUDIO_POLL_S = 0.1
NO_AUDIO_GRACE_S = 2.0
#: Past the audio's expected end: the socket's `audio.end` is written when the
#: last PCM has gone (46003: 23 ms after its last chunk was sent), so this is
#: the slack for a clause still being synthesised and a loaded box.
AUDIO_END_MARGIN_S = 3.0
#: The barge's `tts_trace` row lands a few ms after its outcome (7 ms on
#: 46001); waited for this long, then what was heard is the outcome's own.
TRACE_WAIT_S = 1.0
BARGED_REASON = "barged"
AUDIO_CUT_REASON = "audio_cut"
NO_AUDIO_REASON = "no_audio"
NO_OUTCOME_REASON = "no_outcome"
#: His onset only MARKS that a barge may be coming (`on_onset`): the follow
#: then reads the record this much sooner, and decides nothing on it.
ONSET_POLL_S = 0.025
#: The follows in flight, each its onset mark and loop (`on_onset`).
_FOLLOWS: set[tuple[Any, Any]] = set()

#: BRIEF 690 (5): WHY A LINE IS NOT SPOKEN, the checks 660 gave follow-ups,
#: for every rung-4 line (a remark, 632's topic turn, a ritual's line).
UNSPEAKABLE_THINKING = "thinking"
UNSPEAKABLE_NARRATION = "narration"
UNSPEAKABLE_THIRD_PERSON = "third_person"
UNSPEAKABLE_OFF_ITEM = "off_item"
#: 660's `tag_alone`: an emotion tag with no words (690's bench, lull #12,
#: "[EMOTION:thinking]" recorded as spoken).
UNSPEAKABLE_TAG_ALONE = "tag_alone"
#: (6): the directive echo, one of the reasons, with the same treatment.
UNSPEAKABLE_ECHO = "directive_echo"
#: A line the remark hold withheld for a reason it did not name.
UNSPEAKABLE_WITHHELD = "withheld"
#: **BRIEF 715 (b): A RECOUNT WITH NOTHING UNDER IT.** A line claiming he said
#: or did something, or that the robot asked him something, is searched
#: against his live-session turns (and its own spoken asking there,
#: `mind.recount.search`); a claim the record does not hold is this reason.
#: 11-30 22:24Z: "I asked you straight whether the head wobbles bother you"
#: passed every 690 check (it shared "asked", "straight" with its item).
UNSPEAKABLE_UNSUPPORTED = "unsupported_recount"
#: BRIEF 730 (planning's ruling (5)): A FOLLOW-UP LINE ON THE WRONG DAY. "You
#: said yesterday you were avoiding work" said on the day after the day he
#: meant, two days after he said it: a day word in the line must be one the
#: dates its frame holds (when he said each quoted turn, the date the thing
#: falls on) make true now, and one tied to his saying must be his saying's.
UNSPEAKABLE_WRONG_DAY = "wrong_day"
#: BRIEF 730 (planning's round-3 ruling): A FOLLOW-UP LINE WITH NOTHING IN
#: IT -- only a name ("Allison", the bench's #8), or neither a question nor a
#: point (no "?" and fewer than `POINT_WORDS` content words).
UNSPEAKABLE_EMPTY = "no_question_or_point"
POINT_WORDS = 3
#: BRIEF 730 (planning's ruling (6)): A FOLLOW-UP'S QUESTION THAT BRINGS ITS
#: OWN PREMISE. "...did we settle on using the separate generic key?": a
#: question to him may use only content words its quoted grounds or its
#: why-it-matters line hold (`unfounded_question`).
UNSPEAKABLE_PREMISE = "unfounded_premise"
#: BRIEF 730 (planning's FEED rulings, round 5 (2)): A LINE OF NEWS WITH A NAME,
#: NUMBER, PLACE OR DAY ITS NOTE DOES NOT HOLD, or anything of him or of itself
#: beyond reading it, or that treats the story as one he knows (`news_line`).
UNSPEAKABLE_NEWS = "news_beyond_its_note"
#: BRIEF 758: A LINE THAT PUTS WHAT IT OVERHEARD TO HIM AS SAID TO IT ("you
#: said", "you told me", "you mentioned" on words only an overheard ground
#: holds), or, on an item resting on overheard speech alone, does not say it
#: overheard (`overheard_said`). Refused once and asked again.
UNSPEAKABLE_OVERHEARD = "overheard_as_said"
#: BRIEF 774 (step 3): A `FIRST:` LINE THAT ITSELF ASKS THE QUESTION OR STATES
#: THE ITEM (`first_holds_item`): the check is a check, not the thing. Refused
#: once and asked again.
UNSPEAKABLE_FIRST_HOLDS_ITEM = "first_holds_item"
#: BRIEF 769: THE VERDICT'S FAULTS, each a reason of its own (`off_item` is
#: the verdict's now, under its old name): words no ground holds, a name no
#: ground holds, him spoken of in the third person (`not_to_him`).
UNSPEAKABLE_UNFOUNDED = "unfounded"
UNSPEAKABLE_INVENTED = "invented_name"
UNSPEAKABLE_NOT_TO_HIM = "not_to_him"
UNSPEAKABLE: tuple[str, ...] = (UNSPEAKABLE_FIRST_HOLDS_ITEM, UNSPEAKABLE_TAG_ALONE,
                                UNSPEAKABLE_THINKING,
                                UNSPEAKABLE_NARRATION,
                                UNSPEAKABLE_THIRD_PERSON, UNSPEAKABLE_OFF_ITEM,
                                UNSPEAKABLE_ECHO, UNSPEAKABLE_WITHHELD, "overlong",
                                UNSPEAKABLE_UNSUPPORTED, UNSPEAKABLE_PREMISE,
                                UNSPEAKABLE_WRONG_DAY, UNSPEAKABLE_EMPTY, UNSPEAKABLE_NEWS,
                                UNSPEAKABLE_OVERHEARD, UNSPEAKABLE_UNFOUNDED,
                                UNSPEAKABLE_INVENTED, UNSPEAKABLE_NOT_TO_HIM)
#: The reasons a line is asked for once more (the echo's retry is the
#: engine's own, 398's; 219's overlong keeps its glance; 660 never retries).
RETRY_REASONS = frozenset({UNSPEAKABLE_FIRST_HOLDS_ITEM,
                           UNSPEAKABLE_TAG_ALONE, UNSPEAKABLE_THINKING,
                           UNSPEAKABLE_NARRATION,
                           UNSPEAKABLE_THIRD_PERSON, UNSPEAKABLE_OFF_ITEM,
                           UNSPEAKABLE_UNSUPPORTED, UNSPEAKABLE_PREMISE,
                           UNSPEAKABLE_WRONG_DAY, UNSPEAKABLE_EMPTY, UNSPEAKABLE_NEWS,
                           UNSPEAKABLE_OVERHEARD, UNSPEAKABLE_UNFOUNDED,
                           UNSPEAKABLE_INVENTED, UNSPEAKABLE_NOT_TO_HIM})
RETRY_WORDS: dict[str, str] = {
    #: BRIEF 774: asked once more, then refused.
    UNSPEAKABLE_FIRST_HOLDS_ITEM: ("I answered FIRST but my line already asked the "
                                   "question or said the thing itself; a FIRST line "
                                   "only asks whether he has a moment"),
    UNSPEAKABLE_TAG_ALONE: "it had no words, only a tag",
    UNSPEAKABLE_THINKING: "it was my thinking aloud, not a line to him",
    UNSPEAKABLE_NARRATION: ("it narrated my own deliberating or checking instead "
                            "of saying the thing"),
    UNSPEAKABLE_THIRD_PERSON: ("it spoke of him as “he” or by name instead "
                               "of to him"),
    UNSPEAKABLE_OFF_ITEM: "it was not about the thing I meant to say",
    #: BRIEF 730 (round 3 (4)): asked once more, then refused.
    UNSPEAKABLE_NEWS: ("it had a name, number, place or day the note does not give, "
                       "or said something of him or of me, or supposed he knew the "
                       "news; I say that I read it, where, and what happened, as the "
                       "note gives it"),
    #: BRIEF 715 (b): asked once more WITHOUT the claim.
    UNSPEAKABLE_UNSUPPORTED: ("it said he said or did something, or that I "
                              "asked him something, and the record of what he "
                              "said holds no such thing; I say it without claiming "
                              "anything passed between us"),
    #: BRIEF 730 (round 3): asked once more, then refused.
    UNSPEAKABLE_EMPTY: ("it was only a name, or had neither a question nor a point; I "
                        "ask him the one thing, or say the one thing, in a sentence"),
    #: BRIEF 730 (5): asked once more, then refused.
    UNSPEAKABLE_WRONG_DAY: ("it put a day on it that the dates I was given do not "
                            "make true; I say the day as it was given, or none"),
    #: BRIEF 730 (6), widened by 741 (3): asked once more, then refused.
    UNSPEAKABLE_PREMISE: ("it said or asked, as a fact about him, something he never "
                          "told me; what rests on the camera, on something I overheard "
                          "or on my own guess I say as what it looked like or what I "
                          "guessed, or I ask him openly"),
    #: BRIEF 769: the verdict's faults, when no quote is at hand
    #: (`verdict_words` names the quoted words when one is).
    UNSPEAKABLE_UNFOUNDED: ("it said something of him, of what passed between us or of "
                            "the world that nothing I was given holds"),
    UNSPEAKABLE_INVENTED: "it named someone or something nothing I was given names",
    UNSPEAKABLE_NOT_TO_HIM: "it spoke of him in the third person instead of to him",
    #: BRIEF 758: asked once more, then refused.
    UNSPEAKABLE_OVERHEARD: ("it put what I overheard to him as something he said or "
                            "told me, or did not say I overheard it; I say that I "
                            "overheard it, not said to me, and ask him openly"),
}
#: BRIEF 728: first person, as the frame it follows.
RETRY_FRAME = (
    "\n\nA moment ago I was asked for this line and it was not said, because "
    "{reason}. I say it now, to him as “you”, about that thing, in a "
    "sentence or two -- or I reply exactly STAY_SILENT."
)

#: BRIEF 690 (5): NARRATION OF ITS OWN DELIBERATION OR OF CHECKING (660's
#: frame: "never speak of checking, of looking anything up or of your memory
#: or notes"). Built from 632's ten lulls (#2 "Let me take a look", #4 "this is
#: a low-key find, better for a quieter moment", #7 "I should search ... make
#: sure I'm getting it right") and the heard line of 11-16 ("I should look.
#: ... One look, no more."); over the 65 lines heard 11-15..11-29 it matched
#: that one and no other.
NARRATION_RE = __import__("re").compile(
    r"\b(?:let me (?:take a look|look|check|see|search|think|find)"
    r"|I should (?:search|check|look|ask|say|mention|bring|find|verify|wait|hold|keep)"
    r"|I(?:'ll|’ll| will) (?:check|look (?:it |that )?up|search)"
    r"|I(?:'m|’m| am) (?:still )?thinking about"
    r"|(?:this|it)(?:'s|’s| is) a (?:low-key|real|good|quiet) "
    r"(?:find|curiosity|question|moment|one)"
    r"|better (?:for|saved for) a (?:quieter|later|better) moment"
    r"|mid-conversation|make sure I(?:'m|’m| am) getting"
    #: BRIEF 730 (1): "looking it up" narrates a check; "I looked it up" is
    #: the announcement a lookup is told with (design 3.3's `found` opening,
    #: "I looked that up"; 3.2's "I looked up your set: ..."), and refusing
    #: it refused the bench's first found line. The past tense is let through.
    r"|look(?:ing)? (?:it |that )?up\b|my (?:notes|memory))",
    __import__("re").IGNORECASE)

#: BRIEF 690 (5): WHAT "BEARS ON THE ITEM" IS. 660's `bears_on_exchange` asks
#: that a quote's content words (`cooling.tokens`) be 0.6 words of the
#: exchange; turned onto a whole line and its item it refused 56 of the 65
#: lines heard 11-15..11-29 (a line is longer than its note, and its note is
#: often a long finding), so the bar here is the same tokens, cut to their
#: first `BEARS_STEM` letters ("tired"/"tiredness"), and ONE shared with the
#: item's subject, note, why or cause. Over those 65 it refuses 10 ("Morning.",
#: "Hey Ryan.", "I'm trying to remember a thing", ...); on 632's ten it
#: refuses #1 and #9, the two the bench read as off the item.
BEARS_STEM = 5
#: The frame's own words in an item's why ("you looked something up for ...
#: and want to tell him"), which bear on nothing.
ITEM_NOISE = frozenset({"curiosity", "found", "find", "looked", "something", "want",
                        "tell", "what", "whether", "noticed"})


def _listener_name(who: str) -> str:
    """A roster key's name (`id:Ryan` -> `Ryan`), or the name as given."""
    name = str(who or "").strip()
    if name.startswith("id:"):
        name = name[3:]
    return "" if ":" in name else name


def bears_on_item(speech: str, texts: Any) -> bool:
    """BRIEF 690 (5): does this line bear on the item it was handed? PURE.
    True when the item has no content words to bear on."""
    from mind.cooling import tokens

    pool: set[str] = set()
    for text in texts or ():
        pool |= tokens(str(text or ""))
    pool = {w[:BEARS_STEM] for w in pool - ITEM_NOISE}
    if not pool:
        return True
    return bool({w[:BEARS_STEM] for w in tokens(str(speech or ""))} & pool)


#: BRIEF 774: the words a check line is made of, which state no item ("got a
#: moment for a quick question?"): not counted as the item's words.
FIRST_NOISE = frozenset({"moment", "minute", "minutes", "second", "time", "quick",
                         "question", "busy", "free", "thing", "something", "chance",
                         "while", "bother", "interrupt", "talk", "chat", "ask"})


def first_holds_item(text: Any, *, subject: str = "", note: str = "") -> str:
    """BRIEF 774 (step 3): `UNSPEAKABLE_FIRST_HOLDS_ITEM` when a `FIRST:` line
    shares a content word (`bears_on_item`'s stems, less `FIRST_NOISE`) with
    the item's subject or note -- it asks the question or states the item
    itself -- else "". PURE."""
    from mind.cooling import tokens

    from ..context.emotion_tags import parse_reply

    speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
    pool: set[str] = set()
    for part in (subject, note):
        pool |= tokens(str(part or ""))
    pool = {w[:BEARS_STEM] for w in pool - ITEM_NOISE - FIRST_NOISE}
    said = {w[:BEARS_STEM] for w in tokens(speech) - FIRST_NOISE}
    return UNSPEAKABLE_FIRST_HOLDS_ITEM if pool & said else ""


#: PLANNING'S RULING ON 690: a ritual's line (the morning greeting, welcome
#: back, a goodnight) is a greeting, and "Morning." bears on nothing but the
#: moment, so it is EXEMPT from `bears_on_item` and from no other check. The
#: arrival-wake greeting is its own presence turn and never reaches this job;
#: the night's briefing offer (`night`) is not exempt.
GREETING_ORIGINS = frozenset({"ritual"})


def unspeakable(text: Any, *, subject: str = "", note: str = "", why: str = "",
                cause: str = "", who: str = "", greeting: bool = False) -> str:
    """BRIEF 690 (5): why this rung-4 line may not be spoken, or "". PURE.

    660's checks for follow-ups that code can know, in this order: the
    thinking filter (515's `is_reasoning_head`, over the whole line) and
    narration of its own deliberation or of checking (`NARRATION_RE`).
    Emotion tags are read off first, and a line of tags alone is 660's
    `tag_alone`.

    BRIEF 769: the person it speaks to in the third person (660's
    `third_person`) and the item (`bears_on_item`) judged language and are
    the verdict's now (`not_to_him`, `off_item`): 767's read found every live
    refusal of either wrong (an actor's "he"; "which one" for the boss). The
    item's fields are still taken, so a caller's keywords stand.
    """
    del subject, note, why, cause, who, greeting
    from ..context.emotion_tags import parse_reply
    from ..turn.think_filter import is_reasoning_head

    raw = str(text or "").strip()
    if not raw:
        return ""
    speech = parse_reply(raw, head=True)[0].strip()
    if not __import__("re").search(r"\w", speech):
        return UNSPEAKABLE_TAG_ALONE
    if is_reasoning_head(speech):
        return UNSPEAKABLE_THINKING
    if NARRATION_RE.search(speech):
        return UNSPEAKABLE_NARRATION
    return ""


#: BRIEF 690 (5): the checks' inputs for a remark run in flight, by its run
#: id, for the remark hold's terminal (`check_run`); and the reason it gave.
#: Noted by `words` the moment the run is admitted (no await between the
#: submit's return and the note) and forgotten at its terminal.
_CONTEXT: dict[str, dict[str, Any]] = {}
_FLAGGED: dict[str, str] = {}
#: BRIEF 715 (b): the store a run's recount is searched in, by run id, and
#: (i) the search's verdict, made OFF THE LOOP before the hold's terminal
#: (`precheck_run`, on a worker thread) and only read by `check_run`.
_STORES: dict[str, Any] = {}
_RECOUNTED: dict[str, str] = {}
#: BRIEF 730: the grounds a run's line was handed, for its recount's check.
_GROUNDS: dict[str, list[str]] = {}
CONTEXT_KEPT = 64


#: BRIEF 730 (planning's FEED rulings, round 5 (2)): A LINE OF NEWS IS HELD TO
#: ITS NOTE IN WHAT CAN BE WRONG. Each of these must be in the note (the
#: summariser's paragraph, the source's name and the day words the frame
#: gives, `mind.feed.note_of`): every NAME (a capitalised word that is not
#: sentence-initial, and any quoted title), every NUMBER and ORDINAL, every
#: PLACE (a name), every TIME or DAY word (`NEWS_TIME_WORDS`). The line says
#: nothing of him (`_NEWS_HIM_RE`); of itself only that it read the story
#: (`NEWS_READ_VERBS`; never "heard") and at most a plain reaction. Ordinary
#: verbs, adjectives and filler are not checked. A story treated as one he
#: knows ("that Canucks story I read about") is refused too. Asked once more,
#: then refused.
NEWS_TIME_WORDS = frozenset("""
today tonight tomorrow yesterday morning afternoon evening night overnight weekend
weekends week weeks month months year years day days ago earlier
hour hours minute minutes
monday tuesday wednesday thursday friday saturday sunday january february march april
may june july august september october november december
""".split()) - {"may", "march"}
#: BRIEF 767 (6): "lately" and "recently" say how it came to read the story
#: ("I recently read ..."), not a day of the story; they left the list above.
#: How it got the story: it read it.
NEWS_READ_VERBS = frozenset(
    "read reading saw seen see came spotted noticed found caught ran".split())
#: BRIEF 767 (6): the plain reaction a line of news may carry ("I'm glad").
NEWS_REACTIONS = frozenset(
    "glad sad sorry surprised relieved curious impressed worried happy amazed".split())
_NEWS_HEARD_RE = __import__("re").compile(r"\b(?:heard|hear|hearing|listened)\b",
                                          __import__("re").I)
_NEWS_HIM_RE = __import__("re").compile(
    r"\b(?:you|your|yours|yourself|you['’](?:d|re|ve|ll))\b", __import__("re").I)
_NEWS_SELF_RE = __import__("re").compile(
    r"\bI(?:['’](?:ve|d|m)|\s+(?:have|had|was|am|would))?"
    r"(?:\s+(?:just|also|really|only|recently|actually|been))*\s+([a-z]+)\b"
    r"|\b(?:me|my|myself)\b|\b(?:of|is|was)\s+mine\b", __import__("re").I)
#: BRIEF 767 (6): "mine" is the robot's only as "of mine" or "is mine" ("a coal
#: mine collapsed" is a pit), and "I'm", "I've" mid-sentence are not names.
_NEWS_NAME_FREE = frozenset({"i", "i'm", "i've", "i'd", "i'll", "ryan", "ok", "okay"})
_NUMBER_WORDS = {w: str(n) for n, w in enumerate(
    "zero _ two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split()) if w != "_"}
_NUMBER_WORDS.update({"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
                      "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100",
                      "thousand": "1000", "million": "", "billion": "", "dozen": "12"})
_ORDINALS = {w: str(n) for n, w in enumerate(
    "_ first second third fourth fifth sixth seventh eighth ninth tenth".split(), 0)
    if w != "_"}
_NEWS_TOKEN_RE = __import__("re").compile(r"[A-Za-z0-9][\w’'.-]*")
_NEWS_QUOTE_RE = __import__("re").compile(r"[\"“]([^\"”]{2,120})[\"”]")
_NEWS_KNOWN_RE = __import__("re").compile(
    r"\b(?:that|the)\s+(?:[\w.’'-]+\s+){0,3}(?:story|piece|thing|news)\s+(?:I|you)\b"
    #: BRIEF 767 (6): remembering is his or its own ("you remember", "I
    #: recall", "remember when"); "Toyota will recall the Tacoma" is news.
    r"|\b(?:you|I)\s+(?:remember|recall)\b|\bremember\s+(?:that|when)\b",
    __import__("re").I)
_SENTENCE_START_RE = __import__("re").compile(r"(?:^|[.!?:;—–]\s+|[\"“(]\s*)$")


def _compound_number(word: str) -> str | None:
    """BRIEF 767 (6): a hyphenated tens-and-units number word as digits
    ("twenty-five" -> "25"), else None. Pure."""
    parts = word.split("-")
    if len(parts) != 2:
        return None
    tens, units = (_NUMBER_WORDS.get(p) for p in parts)
    if not tens or not units or not tens.endswith("0") or len(tens) != 2 \
            or len(units) != 1:
        return None
    return str(int(tens) + int(units))


def _news_norm(word: str) -> str:
    w = str(word or "").lower().strip(".’'-")
    for tail in ("’s", "'s"):
        if w.endswith(tail):
            w = w[: -len(tail)]
    return w.replace("’", "'")


def news_line(text: Any, note: str = "") -> str:
    """BRIEF 730 (FEED rulings, round 5 (2)): `UNSPEAKABLE_NEWS` when a line of
    news has a name, number or ordinal, place, or time or day word its `note`
    does not hold, says anything of him, says of itself anything but that it
    read the story, or treats the story as one he knows; else "". "" with no
    note. Pure. Never raises."""
    if not str(note or "").strip():
        return ""
    try:
        import re

        from mind import recount

        from ..context.emotion_tags import parse_reply
        from ..turn.gates import strip_say

        speech = parse_reply(strip_say(str(text or "").strip()), head=True)[0].strip()
        if (_NEWS_KNOWN_RE.search(speech) or _NEWS_HIM_RE.search(speech)
                or _NEWS_HEARD_RE.search(speech) and not _NEWS_HEARD_RE.search(note)):
            return UNSPEAKABLE_NEWS
        for m in _NEWS_SELF_RE.finditer(speech):
            if m.group(1) is None or m.group(1).lower() not in NEWS_READ_VERBS | NEWS_REACTIONS:
                return UNSPEAKABLE_NEWS
        low = str(note).lower().replace("’", "'")
        words = {_news_norm(w) for w in re.findall(r"[\w'.-]+", low)}
        for w in list(words):
            words.update(p for p in re.split(r"[-.]", w) if p)
        held = words | {recount.skeleton(w) for w in words}
        digits = set(re.findall(r"\d+", low))
        hosts = [w for w in low.split() if "." in w.strip(".,:();")]

        def has(word: str) -> bool:
            return (word in held or recount.skeleton(word) in held
                    or any(word in h for h in hosts))

        for q in _NEWS_QUOTE_RE.findall(speech):
            if " ".join(q.lower().replace("’", "'").split()) not in " ".join(low.split()):
                return UNSPEAKABLE_NEWS
        for m in _NEWS_TOKEN_RE.finditer(speech):
            raw = m.group(0).rstrip(".")
            word = _news_norm(raw)
            if not word:
                continue
            for run in re.findall(r"\d+", word):
                if run not in digits:
                    return UNSPEAKABLE_NEWS
            #: BRIEF 767 (6): "twenty-five" is the note's 25.
            compound = _compound_number(word)
            if compound is not None:
                if compound not in digits and not has(word):
                    return UNSPEAKABLE_NEWS
                continue
            for part in [p for p in re.split(r"[-]", word) if p]:
                if part in _NUMBER_WORDS and not (has(part) or _NUMBER_WORDS[part]
                                                  and _NUMBER_WORDS[part] in digits):
                    return UNSPEAKABLE_NEWS
                if part in _ORDINALS and not (has(part) or re.search(
                        rf"\b{_ORDINALS[part]}(?:st|nd|rd|th)\b", low)):
                    return UNSPEAKABLE_NEWS
                if part in NEWS_TIME_WORDS and not has(part):
                    return UNSPEAKABLE_NEWS
            initial = bool(_SENTENCE_START_RE.search(speech[: m.start()]))
            if raw[:1].isupper() and not initial and word not in _NEWS_NAME_FREE:
                if not all(has(p) for p in re.split(r"[-.]", word) if p):
                    return UNSPEAKABLE_NEWS
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the line of news was not checked", exc_info=True)
    return ""


#: BRIEF 730: the runs that are a line of news.
_NEWS: dict[str, bool] = {}
#: BRIEF 741 (3): a run's told and found lines (`held_lines`), every ask and tell.
_HELD: dict[str, list[str]] = {}
#: Planning's ruling on 741 (2): a run's seen lines (`seen_lines`).
_SEEN: dict[str, list[str]] = {}
#: BRIEF 758: a run's overheard lines, and whether they are all it rests on.
_HEARD: dict[str, tuple[list[str], bool]] = {}
#: BRIEF 803 (3): a run's grounds' dates (ISO days), for a line that is not
#: a follow-up's: 730's day check holds it to them (`dated_note`).
_DATED: dict[str, list[str]] = {}


def dated_note(days: Sequence[str]) -> str:
    """BRIEF 803 (3): grounds' ISO days in the shape `wrong_day` reads a
    note's dates in (`(2026-11-21)`). Pure."""
    return " ".join(f"({d})" for d in days if _ISO_DAY_RE.fullmatch(f"({d})"))


def _note_context(run_id: str, ctx: Mapping[str, Any], store: Any = None,
                  grounds: Sequence[str] | None = None, news: bool = False,
                  held: Sequence[str] | None = None,
                  seen: Sequence[str] | None = None,
                  heard: tuple[Sequence[str], bool] | None = None,
                  dated: Sequence[str] | None = None,
                  verdict: Mapping[str, Any] | None = None) -> None:
    if verdict is not None:
        #: BRIEF 769: what the line's verdict is asked with.
        _VERDICT_CTX[str(run_id)] = dict(verdict)
        while len(_VERDICT_CTX) > CONTEXT_KEPT:
            _VERDICT_CTX.pop(next(iter(_VERDICT_CTX)))
    if dated:
        _DATED[str(run_id)] = [str(d) for d in dated]
        while len(_DATED) > CONTEXT_KEPT:
            _DATED.pop(next(iter(_DATED)))
    if heard is not None and (heard[0] or heard[1]):
        _HEARD[str(run_id)] = ([str(g) for g in heard[0]], bool(heard[1]))
        while len(_HEARD) > CONTEXT_KEPT:
            _HEARD.pop(next(iter(_HEARD)))
    if seen is not None:
        _SEEN[str(run_id)] = [str(g) for g in seen]
        while len(_SEEN) > CONTEXT_KEPT:
            _SEEN.pop(next(iter(_SEEN)))
    if held is not None:
        #: BRIEF 741 (3): what a fact about him in this line may rest on.
        _HELD[str(run_id)] = [str(g) for g in held]
        while len(_HELD) > CONTEXT_KEPT:
            _HELD.pop(next(iter(_HELD)))
    if news:
        _NEWS[str(run_id)] = True
        while len(_NEWS) > CONTEXT_KEPT:
            _NEWS.pop(next(iter(_NEWS)))
    _CONTEXT[str(run_id)] = dict(ctx)
    while len(_CONTEXT) > CONTEXT_KEPT:
        _CONTEXT.pop(next(iter(_CONTEXT)))
    if grounds is not None:
        _GROUNDS[str(run_id)] = [str(g) for g in grounds]
        while len(_GROUNDS) > CONTEXT_KEPT:
            _GROUNDS.pop(next(iter(_GROUNDS)))
    if store is not None:
        _STORES[str(run_id)] = store
        while len(_STORES) > CONTEXT_KEPT:
            _STORES.pop(next(iter(_STORES)))


def unsupported_recount(store: Any, text: Any, grounds: Sequence[str] | None = None) -> str:
    """BRIEF 715 (b): `UNSPEAKABLE_UNSUPPORTED` when the line claims an
    exchange the live session's record does not hold, else "". The store's
    search (`mind.recount.rests_on`, the live session whole, the transcript's
    variants read). "" with no store. Never raises."""
    if store is None:
        return ""
    try:
        from mind import recount

        from ..context.emotion_tags import parse_reply

        speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
        #: BRIEF 730: a "we" recount is measured against the line's grounds.
        if recount.is_recount(speech) and recount.rests_on(
                store, speech, grounds=grounds) is None:
            return UNSPEAKABLE_UNSUPPORTED
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the recount was not searched", exc_info=True)
    return ""


#: BRIEF 730 (6): the words a follow-up's question may use without its
#: grounds holding them -- how a question is put, never what it is about
#: (each as `recount.content` reads it, beside `recount.STOP`).
ASK_FREE_WORDS = frozenset("""
chance figure figured decide decided decision reach reached help helped
work worked worker going went gone come came turn turned happen happened
update news new still yet ever end ended ending finish finished done sort
sorted manage managed okay alright right sure able make made try tried
think thinking hope hoping quick question wonder wondering curious hear
heard plan plans today week weekend day days night lately first how
well good back around since look looking bit any everything thing
add added get getting give gave take took
arrive arrived hold held stay stayed land landed show showed
pull pulled off out
""".split())


#: BRIEF 767 (1): CONTRACTIONS AND INFLECTIONS ARE NOT CONTENT. `recount.content`
#: keeps the straight-apostrophe forms only in its stop list and compares on a
#: five-letter prefix, so "You’re testing the mics again." was refused on
#: "youre" against "I'm testing the mics", "Still can't bend it?" on "cant",
#: and "tested" against "testing". The apostrophe is normalised, a contraction
#: or an auxiliary dropped, and a word compared on its stem.
_CONTRACTION_RE = __import__("re").compile(
    r"\b[a-z]+(?:n't|'(?:s|re|ve|d|ll|m))\b|\b(?:can't|won't|shan't|ain't)\b",
    __import__("re").I)
_AUXILIARIES = frozenset("""
am is are was were be being been do does did doing done have has had having can
cannot could will would shall should may might must ought cant wont dont didnt
doesnt isnt arent wasnt werent hasnt havent hadnt couldnt wouldnt shouldnt
""".split())
_STEM_TAILS = ("ing", "ed", "es", "s")


def _stem(word: str) -> str:
    w = word.lower()
    for tail in _STEM_TAILS:
        if w.endswith(tail) and len(w) - len(tail) >= 3:
            w = w[: -len(tail)]
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    if len(w) > 3 and w[-1] == w[-2]:
        w = w[:-1]
    return w


def _normal_words(text: Any) -> list[tuple[str, str]]:
    """BRIEF 767 (1)'s normalisation, word by word and in order: the
    apostrophe normalised, contractions and auxiliaries out, and each word
    with its stem's skeleton, `(word, skeleton)`. Pure."""
    from mind import recount

    plain = str(text or "").replace("’", "'").replace("‘", "'")
    plain = _CONTRACTION_RE.sub(" ", plain)
    words = [w.strip("'") for w in __import__("re").findall(r"[A-Za-z0-9']+", plain)
             if w.lower().strip("'") not in _AUXILIARIES]
    return [(w, recount.skeleton(_stem(w))) for w in words if w]


def _content(text: Any) -> set[str]:
    """BRIEF 767 (1): `recount.content` with the apostrophe normalised,
    contractions and auxiliaries out, each word on its stem. Pure."""
    from mind import recount

    return {sk for w, sk in _normal_words(text) if recount.content(w)}


def found_in_ground(quote: Any, grounds: Sequence[str] | None) -> bool:
    """BRIEF 769: is the quote in a ground's text, after 767's normalisation
    (`_normal_words`: the apostrophe, contractions, auxiliaries, the stem)?
    The quote's words, in order and unbroken, in one ground's words; a quote
    with no content word (`_content`) is never found, so "every night" is not
    found in a ground that only says "Friday night". Pure."""
    want = [sk for _w, sk in _normal_words(quote)]
    if not want or not _content(quote):
        return False
    n = len(want)
    for ground in grounds or ():
        have = [sk for _w, sk in _normal_words(ground)]
        if any(have[i:i + n] == want for i in range(len(have) - n + 1)):
            return True
    return False


def unfounded_question(text: Any, grounds: Sequence[str] | None) -> str:
    """BRIEF 730 (planning's ruling (6)): `UNSPEAKABLE_PREMISE` when a question
    in the line uses a content word (`recount.content`) that neither its
    grounds (a follow-up's quoted turns and its why-it-matters line) nor
    `ASK_FREE_WORDS` hold, else "". "" with no grounds. Pure. Never raises."""
    if grounds is None:
        return ""
    try:
        from mind import recount

        from ..context.emotion_tags import parse_reply

        speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
        have = set().union(*(_content(str(g)) for g in grounds)) if grounds else set()
        free = {recount.skeleton(_stem(w)) for w in ASK_FREE_WORDS}
        for sentence in recount._sentences(speech):
            if not sentence.rstrip().endswith("?"):
                continue
            if _content(sentence) - have - free:
                return UNSPEAKABLE_PREMISE
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the question's premise was not checked", exc_info=True)
    return ""


#: BRIEF 741 (3): A STATEMENT OF FACT ABOUT HIM. A sentence that is not
#: worded as an impression (`_HEDGE_RE`) and puts "you" to a verb of what he
#: did, does, meant, felt or said ("You were testing mics Friday", "you're
#: testing the thing", "you said ..."); and a question that presupposes one
#: ("Why were you testing ...?"). An open question ("Were you ...?") is not.
_HEDGE_RE = __import__("re").compile(
    r"\b(?:look(?:s|ed)?\s+like|look(?:s|ed)?\s+as\s+if|seem(?:s|ed)?|sound(?:s|ed)?\s+like"
    r"|I\s+(?:guess(?:ed)?|think|thought|wonder(?:ed)?|suppose[d]?|figured?|imagine[d]?"
    r"|overheard|might\s+be\s+wrong)|my\s+(?:best\s+)?(?:guess|impression|hunch)|guessing"
    r"|maybe|perhaps|probably|might|may\s+have|could\s+be|not\s+sure|if\s+you"
    r"|unless|apparently|from\s+what\s+I\s+(?:saw|could\s+see)|the\s+camera)\b",
    __import__("re").I)
_ABOUT_HIM_RE = __import__("re").compile(
    r"\byou(?:['’](?:re|ve|d)|\s+(?:were|are|was|have|had|did|do|got|kept|just|still"
    r"|already|always|never|really|clearly|obviously))*"
    r"\s+(?:been\s+)?(?:[a-z]+(?:ed|ing)|said|told|meant|felt|wanted|made|took|went|knew"
    r"|thought|bought|built|left|ran|sang|set|put|got|forgot|spent|chose|brought|ate"
    r"|had|have|done|held|kept|sat|wore|wear)\b",
    __import__("re").I)
#: "what you meant", "where you were going": the "you" of an indirect
#: question refers to him and states nothing.
_INDIRECT_RE = __import__("re").compile(
    r"\b(?:what|where|when|how|whether|if|why|which|who)\s+$", __import__("re").I)
#: BRIEF 764 (1): WHAT HE HAS BEEN DOING, HOW OFTEN AND WITH WHOM IS A
#: PREMISE. Live 12-03 01:14:07Z: "I've been thinking about how you've been
#: playing Slay the Spire with Allison almost every night", 54 s after room
#: speech held it; "how" made it an indirect question and nothing was checked.
#: A habit ("you've been ...ing") or a frequency is a claim even inside "how",
#: and "I overheard" does not soften one (758: it may say it overheard the
#: game talked of, never that he plays it nightly).
_HABIT_RE = __import__("re").compile(
    r"\byou(?:['’]ve|\s+have)\s+(?:\w+\s+)?been\s+[a-z]+ing\b", __import__("re").I)
_FREQUENCY_RE = __import__("re").compile(
    r"\b(?:(?:almost|nearly|pretty\s+much)\s+)?(?:every|each)\s+(?:single\s+)?"
    r"(?:night|day|morning|evening|week|weekend|time)\b|\b(?:nightly|always|usually"
    r"|often|regularly|constantly|all\s+the\s+time|most\s+(?:nights|days|evenings))\b",
    __import__("re").I)
_YOU_DO_RE = __import__("re").compile(
    r"\byou(?:['’](?:re|ve|d))?\s+(?!might\b|may\b|could\b|would\b)[a-z]+\b",
    __import__("re").I)
_OVERHEARD_HEDGE_RE = __import__("re").compile(r"\bI\s+overheard\b", __import__("re").I)
_PREMISE_NOT_FREE = frozenset("work worked worker plan plans".split())
#: BRIEF 767 (4): "you" AS THE SUBJECT, the sentence's or a clause's, and the
#: verb it takes (past or present: "You hate the new mic.", "You work nights
#: now."). "you" as an object ("I'll keep you posted.", "Let me tell you
#: something.") states nothing of him, nor does "you" with a modal or a need
#: ("You need to hear this.").
_YOU_SUBJECT_RE = __import__("re").compile(
    r"(?:^|[,;:—–]\s*|\b(?:and|but|so|because|since|that|while|now|then)\s+)"
    r"(?:(?:hey|well|oh|ok|okay|ryan|so)[,!]?\s+)*"
    r"you(?:['’](?:re|ve|d))?\s+(?:(?:were|are|was|have|had|did|do|does|just|still"
    r"|already|always|never|really|clearly|obviously|been|seem|seemed)\s+)*([a-z]+)\b",
    __import__("re").I)
_NOT_A_CLAIM = frozenset("""
need needs should can could might may must will would wanna gotta ought want know
mean see guys all two too and or okay alright there here bet
""".split())
#: A statement with a tag on it is a statement ("You were testing mics Friday, right?").
_TAG_RE_767 = __import__("re").compile(
    r",\s*(?:right|yeah|yes|no|correct|huh|eh|or\s+not|(?:did|were|are|do|was|have|had)"
    r"n['’]t\s+(?:you|it))\s*\?\s*$", __import__("re").I)
_PRESUPPOSE_RE = __import__("re").compile(
    r"^\s*(?:why|how\s+come|what\s+made)\b", __import__("re").I)
#: Day and time words: a day is `wrong_day`'s to check, not a premise.
_PREMISE_FREE_TIME = frozenset(_w for _w in """
monday tuesday wednesday thursday friday saturday sunday today tonight yesterday
morning afternoon evening night week weekend earlier lately again
""".split())


#: Planning's ruling on 741 (2): A LINE WORDED AS ITS OWN SEEING ("I've
#: noticed you re-seating ...", "I'm watching you shuffle ...") keeps the rule
#: when the act is in a seen ground; with none it is refused.
_OWN_SEEING_RE = __import__("re").compile(
    r"\bI(?:['’](?:ve|m)|\s+(?:have|am|was|just|keep|kept))*\s+(?:just\s+)?"
    r"(?:noticed|notice|noticing|saw|seen|see|seeing|watching|watched|spotted|caught)"
    r"\s+(?:you|your)\b", __import__("re").I)
_SEEING_WORDS = frozenset(
    "noticed notice noticing saw seen see seeing watching watched watch spotted caught "
    "those these".split())


def seen_lines(lines: Sequence[str] | None) -> list[str]:
    """Planning's ruling on 741 (2): of a frame's lines, the camera's
    (`telling.SEEN`), which hold an act a line says it saw. Pure."""
    from mind import telling

    return [str(x) for x in lines or ()
            if telling.standing_of_line(str(x)) == telling.SEEN]


def own_seeing(text: Any) -> list[str]:
    """The sentences of a line that say the robot saw him do something
    (`_OWN_SEEING_RE`). Pure."""
    from mind import recount

    from ..context.emotion_tags import parse_reply

    speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
    return [x for x in recount._sentences(speech) if _OWN_SEEING_RE.search(x)]


def heard_lines(lines: Sequence[str] | None) -> list[str]:
    """BRIEF 758: of a frame's lines, the ones it overheard. Pure."""
    from mind import telling

    return [str(x) for x in lines or ()
            if telling.standing_of_line(str(x)) == telling.OVERHEARD]


def overheard_alone(lines: Sequence[str] | None) -> bool:
    """BRIEF 758: does the item rest on overheard speech alone (an overheard
    line, and beside it at most its own guess)? Pure."""
    from mind import telling

    standings = {telling.standing_of_line(str(x)) for x in lines or ()
                 if str(x or "").strip()}
    return telling.OVERHEARD in standings and standings <= {telling.OVERHEARD,
                                                             telling.THOUGHT}


_OVERHEARD_DAY_RE = __import__("re").compile(
    r"^I overheard, not said to me, on ([^:“]+?)\s*:")


def overheard_when(lines: Sequence[str] | None) -> str:
    """BRIEF 758: " on <day>" of the first overheard line, "" with none. Pure."""
    for x in heard_lines(lines):
        m = _OVERHEARD_DAY_RE.match(str(x))
        if m:
            return f" on {m.group(1).strip()}"
    return ""


#: BRIEF 758: the line puts something to him as said to the robot.
_SAID_TO_ME_RE = __import__("re").compile(
    r"\byou(?:['’](?:d|ve))?\s+(?:(?:had|have|just|once|already)\s+)?"
    r"(?:said|told\s+me|mentioned|were\s+saying|were\s+telling\s+me)\b",
    __import__("re").I)
#: BRIEF 758: the line says it overheard.
_SAYS_OVERHEARD_RE = __import__("re").compile(
    r"\b(?:overheard|overhear(?:ing)?|heard\s+you|caught\s+you\s+saying)\b",
    __import__("re").I)


def _quoted(line: Any) -> str:
    """The words a ground line quotes (“...”), else the line after its head."""
    text = str(line or "")
    if "“" in text:
        return text.split("“", 1)[1].rsplit("”", 1)[0]
    return text.split(":", 1)[-1]


def overheard_said(text: Any, heard: Sequence[str] | None,
                   held: Sequence[str] | None = None, *, alone: bool = False) -> str:
    """BRIEF 758: `UNSPEAKABLE_OVERHEARD` when a sentence of the line says "you
    said", "you told me" or "you mentioned" about a content word an overheard
    line holds and no told line does (`held`), or when an item resting on
    overheard speech alone (`alone`) is said without saying it overheard;
    else "". Pure. Never raises."""
    if not heard and not alone:
        return ""
    try:
        from mind import recount

        from ..context.emotion_tags import parse_reply

        speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
        if alone and speech and not _SAYS_OVERHEARD_RE.search(speech):
            return UNSPEAKABLE_OVERHEARD
        #: The words each line quotes, not its standing's own words.
        was = set().union(*(recount.content(_quoted(g)) for g in heard)) if heard else set()
        told = set().union(*(recount.content(_quoted(g)) for g in held)) if held else set()
        for sentence in recount._sentences(speech):
            if _SAID_TO_ME_RE.search(sentence) and \
                    (recount.content(sentence) & was) - told:
                return UNSPEAKABLE_OVERHEARD
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the overheard line was not checked", exc_info=True)
    return ""


def held_lines(lines: Sequence[str] | None) -> list[str]:
    """BRIEF 741 (3): of a frame's ground and recall lines, the ones a fact
    about him may rest on: what he told it (his turns, a fact he told) and
    what it read (`telling.FACT_STANDINGS`, read off each line's words).
    Pure."""
    from mind import telling

    #: BRIEF 767 (3): a fact he told, recalled as a fact ("a fact I keep",
    #: `telling.KEPT`: a fact row with no thought or overheard mark), holds
    #: too, as this docstring always said.
    return [str(x) for x in lines or ()
            if telling.standing_of_line(str(x)) in (*telling.FACT_STANDINGS, telling.KEPT)]


def claims_about_him(text: Any) -> list[str]:
    """BRIEF 741 (3): the sentences of a line that state as fact what he did,
    meant, felt or said (`_ABOUT_HIM_RE`, unhedged), or presuppose it in a
    why-question. Pure."""
    from mind import recount

    from ..context.emotion_tags import parse_reply

    speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
    out = []
    for sentence in recount._sentences(speech):
        #: BRIEF 764 (1): a habit or a frequency of his, "how" or not.
        habit = bool(_HABIT_RE.search(sentence)) or (
            bool(_FREQUENCY_RE.search(sentence)) and bool(_YOU_DO_RE.search(sentence)))
        if habit and not sentence.rstrip().endswith("?") and not _HEDGE_RE.search(
                _OVERHEARD_HEDGE_RE.sub(" ", sentence)):
            out.append(sentence)
            continue
        if _HEDGE_RE.search(sentence):
            continue
        #: What he said, told or asked is 715's recount search over his own
        #: turns on the live session (`unsupported_recount`), not this check.
        if recount.claims(sentence):
            continue
        #: BRIEF 767 (4): a why-question presupposes by the old pattern; any
        #: other sentence states something of him only with "you" as its
        #: subject (`_YOU_SUBJECT_RE`), and a tag ("..., right?") is a statement.
        question = sentence.rstrip().endswith("?") and not _TAG_RE_767.search(sentence)
        if question:
            if _PRESUPPOSE_RE.match(sentence) and any(
                    not _INDIRECT_RE.search(sentence[:m.start()])
                    for m in _ABOUT_HIM_RE.finditer(sentence)):
                out.append(sentence)
            continue
        if not any(m.group(1).lower() not in _NOT_A_CLAIM
                   for m in _YOU_SUBJECT_RE.finditer(sentence)):
            continue
        out.append(sentence)
    return out


def unfounded_premise(text: Any, held: Sequence[str] | None, *, note: str = "",
                      seen: Sequence[str] | None = None) -> str:
    """BRIEF 741 (3): `UNSPEAKABLE_PREMISE` when the line states as fact
    about him (`claims_about_him`) a content word (`recount.content`) that no
    told or found line it was handed (`held_lines`) holds, past the words
    any line may use (`ASK_FREE_WORDS`, day words); else "". The question's
    own note is not a holder: it is its own thought. "" with `held` None (a
    run not noted for it). Pure. Never raises."""
    del note
    if held is None:
        return ""
    try:
        from mind import recount

        have = set().union(*(_content(str(g)) for g in held)) if held else set()
        #: BRIEF 767 (4): how a question is put is free; what he does is not
        #: ("You work nights now." states his work).
        free = {recount.skeleton(_stem(w))
                for w in (ASK_FREE_WORDS - _PREMISE_NOT_FREE) | _PREMISE_FREE_TIME}
        for sentence in claims_about_him(text):
            #: BRIEF 767 (2): a sentence worded as its own seeing is the seen
            #: rule's, below ("I noticed you typing away." on a seen ground
            #: "Ryan is typing" was refused here before that rule was reached).
            if _OWN_SEEING_RE.search(sentence):
                continue
            if _content(sentence) - have - free:
                return UNSPEAKABLE_PREMISE
        #: Planning's ruling (2): its own seeing, held by a seen ground.
        saw = have | (set().union(*(_content(str(g)) for g in seen))
                      if seen else set())
        #: BRIEF 767 (2): and how an act goes on ("typing away") is no act.
        free_seeing = free | {recount.skeleton(_stem(w))
                              for w in _SEEING_WORDS | {"away", "along", "there"}}
        for sentence in own_seeing(text):
            if _content(sentence) - saw - free_seeing:
                return UNSPEAKABLE_PREMISE
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the line's claim about him was not checked", exc_info=True)
    return ""


#: BRIEF 730 (5): the day words a line may put on a thing, and the clock the
#: check reads them against (a bench sets it to the item's own instant).
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december")
_DAY_WORD = (r"(?:today|tonight|yesterday|tomorrow|last\s+night|this\s+(?:morning|"
             r"afternoon|evening)|(?:last\s+|on\s+)?(?:" + "|".join(_WEEKDAYS) + r"))")
_DAY_WORD_RE = __import__("re").compile(rf"\b{_DAY_WORD}\b", __import__("re").I)
_SAID_DAY_RE = __import__("re").compile(
    rf"\b(?:said|told\s+me|mentioned|asked)\s+(?:me\s+)?({_DAY_WORD})\b"
    rf"|\b({_DAY_WORD})\s*,?\s+(?:you|he)\s+(?:said|told\s+me|mentioned)\b",
    __import__("re").I)
_GROUND_DAY_RE = __import__("re").compile(
    r"\bhe told me on (" + "|".join(w.capitalize() for w in _WEEKDAYS) + r") (\d{1,2}) ("
    + "|".join(m.capitalize() for m in _MONTHS) + r")\b")
_ISO_DAY_RE = __import__("re").compile(r"\((\d{4}-\d{2}-\d{2})\)")
CLOCK = __import__("time").time
#: "a few weeks ago", "two days ago", "last week": how far back, in days.
_AGO_RE = __import__("re").compile(
    r"\b(?:(\d+|a|an|one|two|three|four|five|six|a\s+couple(?:\s+of)?|a\s+few|several)\s+"
    r"(days?|weeks?|months?)\s+(?:ago|since|back)|last\s+(week|month))\b", __import__("re").I)
_COUNT = {"a": (1, 1), "an": (1, 1), "one": (1, 1), "two": (2, 2), "three": (3, 3),
          "four": (4, 4), "five": (5, 5), "six": (6, 6), "a couple of": (2, 3),
          "a couple": (2, 3),
          "a few": (2, 5), "several": (3, 9)}


def _ago_span(m: Any) -> tuple[int, int]:
    """The days back an "ago" phrase can mean, as `(least, most)`."""
    if m.group(3):
        return (2, 13) if m.group(3).lower() == "week" else (20, 62)
    raw = " ".join(m.group(1).lower().split())
    lo, hi = (int(raw), int(raw)) if raw.isdigit() else _COUNT.get(raw, (1, 9))
    unit = m.group(2).lower().rstrip("s")
    if unit == "day":
        return lo, hi
    if unit == "week":
        return 7 * lo - 3, 7 * hi + 3
    return 28 * lo - 7, 31 * hi + 7


def _words_for(day: Any, today: Any) -> set[str]:
    """The day words that are true of `day` seen from `today`."""
    name = _WEEKDAYS[day.weekday()]
    gap = (today - day).days
    out = {name, f"on {name}"}
    if gap == 0:
        out |= {"today", "tonight", "this morning", "this afternoon", "this evening"}
    elif gap == 1:
        out |= {"yesterday", "last night"}
    elif gap == -1:
        out.add("tomorrow")
    #: BRIEF 767 (5): "last Friday" is true a week back to the day too.
    if 1 <= gap <= 7:
        out.add(f"last {name}")
    return out


def empty_line(text: Any, grounds: Sequence[str] | None) -> str:
    """BRIEF 730 (planning's round-3 ruling): `UNSPEAKABLE_EMPTY` when a
    follow-up's line is only a name or holds neither a question ("?") nor a
    point (`POINT_WORDS` content words, `recount.content`), else "". "" with
    no grounds (not a follow-up). Pure. Never raises."""
    if grounds is None:
        return ""
    try:
        from mind import recount

        from ..context.emotion_tags import parse_reply

        speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
        if not speech:
            return ""
        if "?" in speech:
            return ""
        if len(recount.content(speech)) < POINT_WORDS:
            return UNSPEAKABLE_EMPTY
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the line's point was not checked", exc_info=True)
    return ""


_REPORTED_RE = __import__("re").compile(
    r"\b(?:said|told\s+me|mentioned|saying|telling\s+me)\b", __import__("re").I)


def _sentence_at(text: str, at: int) -> str:
    """The sentence of `text` around offset `at`. Pure."""
    import re

    start = max((m.end() for m in re.finditer(r"[.!?]\s+", text[:at])), default=0)
    end = re.search(r"[.!?](?:\s|$)", text[at:])
    return text[start: at + (end.end() if end else len(text) - at)]


_PRESENT_DAY_WORDS = frozenset({"today", "tonight", "this morning", "this afternoon",
                                "this evening"})
#: BRIEF 803 (3): a sentence that puts its present day word on a past thing.
_PAST_RE = __import__("re").compile(
    r"\b(?:did|was|were|had|happened|went|from|earlier|got\s+to)\b", __import__("re").I)


def wrong_day(text: Any, grounds: Sequence[str] | None, note: str = "",
              now: float | None = None, *, past_only: bool = False) -> str:
    """BRIEF 730 (planning's ruling (5)): `UNSPEAKABLE_WRONG_DAY` when a day
    word in a follow-up's line is true of no date its frame holds (each quoted
    turn's day, the dates in its note), or one tied to his saying ("you said
    yesterday ...") is not true of a day he said a quoted turn, else "".
    Read against `now` (`CLOCK` when None). "" with no grounds. Never raises.

    BRIEF 803 (3): `past_only` (a line that is not a follow-up's, held to its
    grounds' own stamps) judges only a day word its sentence puts on a past
    thing (a past tense, "from", "earlier", or his saying): a ground's stamp
    is when it was had, not the day a thing it names falls on."""
    if grounds is None:
        return ""
    try:
        import datetime as dt
        import re
        from zoneinfo import ZoneInfo

        from mind.common import DEFAULT_TZ

        from ..context.emotion_tags import parse_reply

        speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
        zone = ZoneInfo(DEFAULT_TZ)
        today = dt.datetime.fromtimestamp(float(CLOCK() if now is None else now), zone).date()
        said_days = []
        for g in grounds:
            for _wd, d, m in _GROUND_DAY_RE.findall(str(g)):
                month = _MONTHS.index(m.lower()) + 1
                for year in (today.year, today.year - 1):
                    try:
                        cand = dt.date(year, month, int(d))
                    except ValueError:
                        continue
                    if cand <= today + dt.timedelta(days=1):
                        said_days.append(cand)
                        break
        dates = list(said_days)
        for iso in _ISO_DAY_RE.findall(str(note or "")):
            try:
                dates.append(dt.date.fromisoformat(iso))
            except ValueError:
                continue
        if not dates:
            return ""
        said_ok = set().union(*(_words_for(d, today) for d in said_days)) if said_days else set()
        any_ok = set().union(*(_words_for(d, today) for d in dates))

        def norm(w: str) -> str:
            return re.sub(r"\s+", " ", w.strip().lower())

        for m in _SAID_DAY_RE.finditer(speech):
            word = norm(m.group(1) or m.group(2) or "")
            if said_days and word not in said_ok:
                return UNSPEAKABLE_WRONG_DAY
        for m in _DAY_WORD_RE.finditer(speech):
            #: BRIEF 767 (5): a day word about the present ("Any better
            #: today?") is about now, not a day of the frame; one tied to his
            #: saying is checked above.
            #: BRIEF 803 (3): but not one that dates a thing that happened
            #: ("did you ever get to the game thing from this afternoon?",
            #: 12-05 04:31:28Z, on a ground of 11-21): a past tense or a
            #: "from"/"earlier" in its sentence makes it a day of the frame.
            sentence = _sentence_at(speech, m.start())
            past = bool(_REPORTED_RE.search(sentence) or _PAST_RE.search(sentence))
            if not past and (past_only or norm(m.group(0)) in _PRESENT_DAY_WORDS):
                continue
            if norm(m.group(0)) not in any_ok:
                return UNSPEAKABLE_WRONG_DAY
        #: "a few weeks ago", "last week": some date of the frame that far back.
        for m in _AGO_RE.finditer(speech):
            lo, hi = _ago_span(m)
            if not any(lo <= (today - d).days <= hi for d in dates):
                return UNSPEAKABLE_WRONG_DAY
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the line's day was not checked", exc_info=True)
    return ""


# ------------------------------------------- BRIEF 769: the line's verdict

#: BRIEF 769: ONE VERDICT ON AN UNPROMPTED LINE. Planning's ruling on 767's
#: read (six live refusals since 12-02, six wrong; two real faults no rule
#: read: "Jack Watkins", a name no ground holds, and "almost every night",
#: a habit nothing held): the checks that judge LANGUAGE are one Tier B call,
#: the checks code can KNOW stay code and run first. The call is the
#: gateway's own `complete_json`, made in a deferrable scope (a reply coming
#: aborts it, `ModelGateway.abort_deferrable`) and cancelled by his onset
#: (`on_onset`), at priority 0 as the after-exchange judgement's, so the
#: audio hold does not refuse it. It runs at the remark hold's precheck, on a
#: worker thread (`gates.precheck_hold`), before the line reaches the speaker.
VERDICT_EVENT = "social.l4.verdict"
VERDICT_CONSUMER = "social.l4.verdict"
VERDICT_TIER = "b"
VERDICT_PRIORITY = 0
#: The after-exchange judgement's (`afterthought.DEADLINE_S`): a short Tier B
#: `complete_json`, 645's median 0.77 s, p90 1.17 s.
VERDICT_DEADLINE_S = 4.0
VERDICT_MAX_TOKENS = 300
FAULT_UNFOUNDED = "unfounded"
FAULT_INVENTED = "invented_name"
FAULT_NOT_TO_HIM = "not_to_him"
FAULT_OFF_ITEM = "off_item"
FAULT_KINDS: tuple[str, ...] = (FAULT_UNFOUNDED, FAULT_INVENTED, FAULT_NOT_TO_HIM,
                                FAULT_OFF_ITEM)
#: Each kind's reason (`UNSPEAKABLE`), on the row and for the retry.
FAULT_REASONS: dict[str, str] = {FAULT_UNFOUNDED: UNSPEAKABLE_UNFOUNDED,
                                 FAULT_INVENTED: UNSPEAKABLE_INVENTED,
                                 FAULT_NOT_TO_HIM: UNSPEAKABLE_NOT_TO_HIM,
                                 FAULT_OFF_ITEM: UNSPEAKABLE_OFF_ITEM}
#: What the row says became of the verdict. Every one but `refused` lets the
#: line through: the check never silences on its own failure.
VERDICT_OK = "ok"
VERDICT_REFUSED = "refused"
VERDICT_DISCARDED = "discarded"
VERDICT_UNPARSEABLE = "unparseable"
VERDICT_TIMEOUT = "timeout"
VERDICT_CANCELLED = "cancelled"
VERDICT_FAILED = "failed"
#: Planning on 769 (2): NO CALL while 842's down spell holds on Tier B
#: (`ModelGateway.engine_down("b")`), or while the gateway has no Tier B
#: address: the line is let through and the row says which.
VERDICT_ENGINE_DOWN = "engine_down"
VERDICT_ABSENT = "absent"
VERDICT_OUTCOMES: tuple[str, ...] = (
    VERDICT_OK, VERDICT_REFUSED, VERDICT_DISCARDED, VERDICT_UNPARSEABLE, VERDICT_TIMEOUT,
    VERDICT_CANCELLED, VERDICT_FAILED, VERDICT_ENGINE_DOWN, VERDICT_ABSENT)
#: Every key a `social.l4.verdict` row carries.
VERDICT_ROW_KEYS = frozenset({"event", "ts", "run_id", "origin", "line", "grounds",
                              "faults", "discarded", "outcome", "error", "call_ms",
                              "spell"})

#: PLANNING'S RULING ON 769: 741'S RULE IS KEPT. An unfounded claim is
#: `stated_as` a fact, or an impression (its own seeing, overhearing or guess,
#: in the line's own words, quoted as `worded_by`), and is `about` him, what
#: passed between them, or the world.
STATED_FACT = "fact"
STATED_IMPRESSION = "impression"
ABOUT_HIM = "him"
ABOUT_BETWEEN = "between"
ABOUT_WORLD = "world"
ABOUT_KINDS: tuple[str, ...] = (ABOUT_HIM, ABOUT_BETWEEN, ABOUT_WORLD)

VERDICT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ok", "faults"],
    "properties": {
        "ok": {"type": "boolean"},
        "faults": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["kind", "quote", "refers_to", "stated_as", "about"],
            "properties": {
                "kind": {"type": "string", "enum": list(FAULT_KINDS)},
                "quote": {"type": "string"},
                "refers_to": {"type": "string"},
                #: Planning's ruling on 769: how an unfounded claim is put,
                #: and whom it is about (`hold_verdict`).
                "stated_as": {"type": "string", "enum": [STATED_FACT, STATED_IMPRESSION]},
                "about": {"type": "string", "enum": list(ABOUT_KINDS)},
                #: Planning on 769: the line's own words that make it an
                #: impression, quoted ("" for a fact).
                "worded_by": {"type": "string"},
            },
        }},
    },
}

VERDICT_SYSTEM = (
    "You check one line a robot is about to say to Ryan, unprompted, before it is "
    "said. You are shown the line, what it is meant to be about (its note), every "
    "ground it was given, each worded by how the robot knows it (he told me, I read, "
    "the camera's account, I overheard and it was not said to me, my guess, my own "
    "earlier words), and what its memory returned. Answer {\"ok\": true, \"faults\": "
    "[]} when the line is fine. Otherwise {\"ok\": false, \"faults\": [...]}, each "
    "fault with a kind, a quote, refers_to, stated_as and about. The kinds:\n"
    "- unfounded: words in the line that state something about Ryan, about what was "
    "said between them, or about the world, that no ground shown and not its note "
    "holds: a habit, how often, a purpose, an exchange it recounts. A guess worded as "
    "a guess, or a question asked openly, is not unfounded. What a ground or the note "
    "holds, in any wording, is not unfounded.\n"
    "For each unfounded fault, stated_as is \"impression\" when the line words it as "
    "its own seeing, overhearing or guess, and then worded_by copies exactly the words "
    "in that same sentence of the line that make it one; else stated_as is \"fact\" "
    "and worded_by is \"\". about is "
    "\"him\" (Ryan), \"between\" (what was said between them) or \"world\". A fact "
    "about him is held only by what he told me, what I read, or his own words shown; "
    "the camera, what I overheard and my own guesses hold only an impression.\n"
    "- invented_name: a name of a person, place or work in the line that no ground "
    "and not its note holds.\n"
    "- not_to_him: the line speaks of Ryan in the third person. The quote is the "
    "pronoun or the name, and refers_to says who it refers to. \"he\" for anyone "
    "else (an actor, a friend) is not this fault.\n"
    "- off_item: the line is about something other than its note.\n"
    "The quote is copied exactly from the line: the fewest words that carry the "
    "fault. refers_to is \"\" except for not_to_him. When unsure, the line is ok."
)


def _ground_ids(grounds: Sequence[str], knows: Sequence[str]) -> list[tuple[str, str]]:
    """Each ground and recall line with its id in the verdict: `g1`.., `r1`..,
    and a short hash of its words, `g1:3fa9c2d81b`, for the row. Pure."""
    import hashlib

    out = []
    for head, lines in (("g", grounds), ("r", knows)):
        for i, line in enumerate(lines or (), 1):
            digest = hashlib.sha1(str(line).encode("utf-8")).hexdigest()[:10]
            out.append((f"{head}{i}:{digest}", str(line)))
    return out


def verdict_message(line: str, *, note: str = "", grounds: Sequence[str] = (),
                    knows: Sequence[str] = (), listener: str = "Ryan") -> str:
    """The verdict's user message: the line, its note, every ground with its
    standing (741's words, as the line's writer was handed them) and what
    recall returned to the writer. Pure."""
    ids = _ground_ids(grounds, knows)
    shown = [f"[{gid.split(':')[0]}] {text}" for gid, text in ids if gid.startswith("g")]
    recalled = [f"[{gid.split(':')[0]}] {text}" for gid, text in ids if gid.startswith("r")]
    return (f"The line:\n“{line}”\n\n"
            f"What it is meant to be about (its note):\n{note.strip() or '(none)'}\n\n"
            "Its grounds, each worded by how I know it:\n"
            + ("\n".join(shown) or "(none)")
            + "\n\nWhat my memory returned when the line was written:\n"
            + ("\n".join(recalled) or "(none)")
            + f"\n\nIt is said to: {listener or 'Ryan'}")


def verdict_request(line: str, *, note: str = "", grounds: Sequence[str] = (),
                    knows: Sequence[str] = (), listener: str = "Ryan",
                    priority: int = VERDICT_PRIORITY, tags: Mapping[str, Any] | None = None
                    ) -> Any:
    """BRIEF 769: the `JsonRequest` for one line's verdict. Tier B, priority 0
    (a bench passes its own, and its own tags), the judging sampling, a closed
    schema."""
    from ..gateway import JsonRequest
    from ..turn import sampling as _sampling

    return JsonRequest(
        tier=VERDICT_TIER, priority=int(priority), deadline_s=VERDICT_DEADLINE_S,
        messages=[{"role": "system", "content": VERDICT_SYSTEM},
                  {"role": "user", "content": verdict_message(
                      line, note=note, grounds=grounds, knows=knows, listener=listener)}],
        schema=VERDICT_SCHEMA, schema_name="line_verdict", max_tokens=VERDICT_MAX_TOKENS,
        **_sampling.request_kwargs(_sampling.JUDGING),
        tags={"consumer": VERDICT_CONSUMER, **dict(tags or {})})


def parse_verdict(payload: Any) -> list[dict[str, str]] | None:
    """The verdict's faults (`[]` for ok), or None when it does not parse: not
    an object, `ok` not a boolean, `faults` not a list, a fault not an object,
    or `ok` false with no fault. A fault of a kind not in `FAULT_KINDS` is kept
    here and discarded by `hold_verdict`, on the row. Pure."""
    if isinstance(payload, str):
        try:
            payload = __import__("json").loads(payload)
        except ValueError:
            return None
    if not isinstance(payload, Mapping):
        return None
    ok, faults = payload.get("ok"), payload.get("faults", [])
    if not isinstance(ok, bool) or not isinstance(faults, list):
        return None
    if ok:
        return []
    out = []
    for f in faults:
        if not isinstance(f, Mapping):
            return None
        out.append({"kind": str(f.get("kind") or ""), "quote": str(f.get("quote") or ""),
                    "refers_to": str(f.get("refers_to") or ""),
                    "stated_as": str(f.get("stated_as") or STATED_FACT),
                    "about": str(f.get("about") or ABOUT_HIM),
                    "worded_by": str(f.get("worded_by") or "")})
    return out or None


def _plain(text: Any) -> str:
    """Casefolded, the curly quotes straight, the whitespace one space. Pure."""
    s = str(text or "").replace("’", "'").replace("‘", "'").replace("“", '"')
    return " ".join(s.replace("”", '"').casefold().split())


#: A pronoun of his, the third person's ("He's up early").
_HIS_PRONOUNS = frozenset("he him his himself he's he'd he'll".split())


def hold_verdict(line: str, faults: Sequence[Mapping[str, str]], *,
                 grounds: Sequence[str] = (), note: str = "", listener: str = "Ryan",
                 greeting: bool = False) -> tuple[list[dict[str, str]],
                                                  list[dict[str, str]]]:
    """BRIEF 769: CODE HOLDS THE VERDICT. `(kept, discarded)`, each discarded
    fault with `why`: a kind not asked for (`kind`); a quote that is not a
    substring of the line, curly quotes and case aside (`not_in_line`); an
    unfounded or invented_name quote a ground's text holds after 767's
    normalisation (`in_ground`, `found_in_ground`: the model's error); a
    not_to_him whose quote is not his pronoun or name, or whose refers_to
    does not name him (`not_him`: "he" for an actor is no fault); off_item on
    a ritual's greeting (`greeting`, planning's ruling on 690). Pure.

    PLANNING'S RULING ON 769, 741'S RULE KEPT: an unfounded claim about him or
    about what passed between them is held as a FACT only by a told or found
    ground or his own turn shown (`held_lines`); as an IMPRESSION, worded so in
    the line itself (`worded_as_impression`: the verdict's `worded_by` in the
    quote's own sentence; else it is read as a fact), by those or by the
    camera's account, an overheard turn or its own thought. Held by none, it
    stands (its own seeing needs a seen ground). A claim about the world, and
    a name, is held by any ground.

    The item's NOTE (`note`, the point the line was asked to make, its own
    thought) holds what a thought holds: a claim about the world, a name, and
    an impression of him; never a fact about him."""
    kept: list[dict[str, str]] = []
    discarded: list[dict[str, str]] = []
    said = _plain(line)
    name = _plain(listener or "Ryan")
    for f in faults:
        kind, quote = str(f.get("kind") or ""), str(f.get("quote") or "")
        refers = _plain(f.get("refers_to"))
        bare = _plain(quote).strip(" \"'.,!?;:—–-")
        why = ""
        if kind not in FAULT_KINDS:
            why = "kind"
        elif not bare or bare not in said:
            why = "not_in_line"
        elif kind == FAULT_INVENTED and found_in_ground(quote, [*grounds, note]):
            why = "in_ground"
        elif kind == FAULT_UNFOUNDED and found_in_ground(
                quote, _holders(line, f, bare, grounds, note)):
            why = "in_ground"
        elif kind == FAULT_NOT_TO_HIM and (
                not ({*bare.split()} & _HIS_PRONOUNS or name in bare)
                or not (name in refers or "listener" in refers)):
            why = "not_him"
        elif kind == FAULT_OFF_ITEM and greeting:
            why = "greeting"
        entry = {"kind": kind, "quote": quote, "refers_to": str(f.get("refers_to") or "")}
        if kind == FAULT_UNFOUNDED:
            entry["about"] = _about(f)
            entry["stated_as"] = _stated_as(line, f, bare)
            entry["worded_by"] = str(f.get("worded_by") or "")
        if why:
            discarded.append({**entry, "why": why})
        else:
            kept.append(entry)
    return kept, discarded


def _about(f: Mapping[str, Any]) -> str:
    about = str(f.get("about") or ABOUT_HIM)
    return about if about in ABOUT_KINDS else ABOUT_HIM


def worded_as_impression(line: Any, bare: str, worded_by: Any) -> bool:
    """Planning on 769: is the verdict's `worded_by` (the words it quotes as
    making the claim an impression) in the SAME sentence of the line as the
    fault's quote, and not the quote itself? No list of wordings: "it
    seemed", "from what I saw", "I got the sense" are the verdict's to quote,
    and code checks only where the quote stands. Pure."""
    from mind import recount

    by = _plain(worded_by).strip(" \"'.,!?;:—–-")
    if not by or by == bare:
        return False
    return any(bare in _plain(x) and by in _plain(x)
               for x in recount._sentences(str(line or "")))


def _stated_as(line: Any, f: Mapping[str, Any], bare: str) -> str:
    """The verdict's `stated_as`, held by code: an impression whose
    `worded_by` does not stand in the quote's sentence is a fact."""
    if str(f.get("stated_as") or "") == STATED_IMPRESSION and worded_as_impression(
            line, bare, f.get("worded_by")):
        return STATED_IMPRESSION
    return STATED_FACT


def _holders(line: Any, f: Mapping[str, Any], bare: str,
             grounds: Sequence[str], note: str = "") -> list[str]:
    """The grounds that may hold an unfounded quote (planning's ruling on 769)."""
    from mind import telling

    if _about(f) == ABOUT_WORLD:
        return [*grounds, note]
    held = held_lines(grounds)
    if _stated_as(line, f, bare) == STATED_IMPRESSION:
        held += [str(g) for g in grounds or ()
                 #: The camera, what it overheard, its own thought: an
                 #: impression of him, never a fact (741).
                 if telling.standing_of_line(str(g)) in (
                     telling.SEEN, telling.OVERHEARD, telling.THOUGHT)]
        held.append(str(note or ""))
    return held


#: How each kind is put to the line's writer on its retry, with the quote.
_FAULT_WORDS: dict[str, str] = {
    FAULT_UNFOUNDED: "it said “{q}”, which nothing I was given holds",
    FAULT_INVENTED: "it named “{q}”, a name nothing I was given holds",
    FAULT_NOT_TO_HIM: "it spoke of him as “{q}” instead of to him",
    FAULT_OFF_ITEM: "“{q}” was not about the thing I meant to say",
}


def verdict_words(kept: Sequence[Mapping[str, str]]) -> str:
    """The retry's reason with the quoted words (`RETRY_FRAME`'s `{reason}`),
    "" with no fault. Pure."""
    parts = [_FAULT_WORDS[f["kind"]].format(q=str(f["quote"]).strip())
             for f in kept if f.get("kind") in _FAULT_WORDS]
    return "; and ".join(parts)


def verdict_context(gateway: Any, *, grounds: Sequence[str] = (),
                    knows: Sequence[str] = (), note: str = "", who: str = "",
                    origin: str = "", greeting: bool = False) -> dict[str, Any] | None:
    """BRIEF 769: what a run's verdict is asked with, noted by `words` on the
    loop (`_note_context`): the gateway's client, the loop its call runs on,
    the grounds and recall lines as the writer was handed them. None with no
    client at all (a bench's engine, a test's): then no call and no row. A
    gateway whose Tier B is down or unaddressed is noted, and `ask_verdict`
    writes its row and lets the line through."""
    if gateway is None or not callable(getattr(gateway, "complete_json", None)):
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    return {"gateway": gateway, "loop": loop, "grounds": [str(g) for g in grounds or ()],
            "knows": [str(k) for k in knows or ()], "note": str(note or ""),
            "listener": _listener_name(who) or "Ryan", "origin": str(origin or ""),
            "greeting": bool(greeting)}


def tier_b_state(gateway: Any) -> tuple[str, int | None]:
    """Planning on 769 (2): `(VERDICT_ENGINE_DOWN, spell)` while 842's down
    spell holds on Tier B (`ModelGateway.engine_down("b")`),
    `(VERDICT_ABSENT, None)` when the gateway has no Tier B address, else
    `("", None)`. Never raises: a gateway that cannot say is taken as up."""
    try:
        down = getattr(gateway, "engine_down", None)
        spell = down("b") if callable(down) else None
        if spell is not None:
            return VERDICT_ENGINE_DOWN, int(spell)
        config = getattr(gateway, "config", None)
        if config is not None and callable(getattr(config, "for_tier", None)):
            if not str(getattr(config.for_tier("b"), "base_url", "") or "").strip():
                return VERDICT_ABSENT, None
    except Exception:  # noqa: BLE001 - a state that cannot be read is not down
        log.debug("l4: Tier B's state was not read", exc_info=True)
    return "", None


#: BRIEF 769: a run's verdict context, its call in flight (for his onset), and
#: the retry words of a refusal (`retry_words_of`).
_VERDICT_CTX: dict[str, dict[str, Any]] = {}
_VERDICT_FLIGHT: dict[str, Any] = {}
_VERDICT_WORDS: dict[str, str] = {}


async def _verdict_call(gateway: Any, req: Any) -> Any:
    """The call, in a deferrable scope of its own: a reply coming aborts it."""
    from ..gateway import deferrable

    with deferrable.deferrable("l4_verdict", nested=True):
        return await gateway.complete_json(req)


def _verdict_row(store: Any, row: Mapping[str, Any]) -> None:
    if store is None:
        return
    try:
        store.append("ledger", {"source": rows.SOURCE, "json": dict(row)}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a row never costs the line
        log.warning("l4: the verdict's row failed", exc_info=True)


def ask_verdict(run_id: str, text: Any) -> str:
    """**BRIEF 769: THE LINE'S VERDICT.** BLOCKING, on the hold's precheck
    thread: the call is scheduled on the loop `words` noted
    (`run_coroutine_threadsafe`, in a fresh context so no reply's scope is
    its own) and waited for up to `VERDICT_DEADLINE_S`. A fault that
    survives `hold_verdict` is the reason ("" lets the line through); every
    verdict writes one `social.l4.verdict` row with the line, the outcome, the
    faults kept and discarded with their quotes, and the grounds' ids. With
    Tier B down (842's spell) or unaddressed no call is made, and the row
    says so. Never raises."""
    import concurrent.futures
    import contextvars

    key = str(run_id or "")
    ctx = _VERDICT_CTX.get(key)
    if ctx is None:
        return ""
    from ..context.emotion_tags import parse_reply

    speech = parse_reply(str(text or "").strip(), head=True)[0].strip()
    row: dict[str, Any] = {
        "event": VERDICT_EVENT, "ts": round(time.time(), 3), "run_id": key,
        "origin": ctx["origin"], "line": speech,
        "grounds": [gid for gid, _t in _ground_ids(ctx["grounds"], ctx["knows"])],
        "faults": [], "discarded": [], "outcome": "", "error": None, "spell": None}
    started = time.monotonic()
    reason = ""
    fut = None
    state, spell = tier_b_state(ctx["gateway"])
    try:
        if state:
            #: Planning on 769 (2): no call; the line goes, with this row.
            row["outcome"], row["spell"] = state, spell
        else:
            req = verdict_request(speech, note=ctx["note"], grounds=ctx["grounds"],
                                  knows=ctx["knows"], listener=ctx["listener"])
            fut = contextvars.Context().run(
                asyncio.run_coroutine_threadsafe, _verdict_call(ctx["gateway"], req),
                ctx["loop"])
            _VERDICT_FLIGHT[key] = fut
            reply = fut.result(timeout=VERDICT_DEADLINE_S + 1.0)
            faults = parse_verdict(reply)
            if faults is None:
                row["outcome"] = VERDICT_UNPARSEABLE
                row["error"] = str(reply)[:200]
            else:
                kept, discarded = hold_verdict(
                    speech, faults, grounds=[*ctx["grounds"], *ctx["knows"]],
                    note=ctx["note"], listener=ctx["listener"], greeting=ctx["greeting"])
                row["faults"], row["discarded"] = kept, discarded
                if kept:
                    row["outcome"] = VERDICT_REFUSED
                    reason = FAULT_REASONS[kept[0]["kind"]]
                    _VERDICT_WORDS[key] = verdict_words(kept)
                    while len(_VERDICT_WORDS) > CONTEXT_KEPT:
                        _VERDICT_WORDS.pop(next(iter(_VERDICT_WORDS)))
                else:
                    row["outcome"] = VERDICT_DISCARDED if discarded else VERDICT_OK
    except concurrent.futures.TimeoutError:
        row["outcome"] = VERDICT_TIMEOUT
        if fut is not None:
            fut.cancel()
    except (concurrent.futures.CancelledError, asyncio.CancelledError):
        row["outcome"] = VERDICT_CANCELLED
    except Exception as exc:  # noqa: BLE001 - a verdict that failed lets it pass
        from ..gateway import AmbientAborted

        row["outcome"] = VERDICT_CANCELLED if isinstance(exc, AmbientAborted) \
            else VERDICT_FAILED
        row["error"] = f"{type(exc).__name__}: {exc}"[:200]
    finally:
        _VERDICT_FLIGHT.pop(key, None)
    row["call_ms"] = int((time.monotonic() - started) * 1000)
    if row["outcome"] != VERDICT_REFUSED:
        log.info("l4: the verdict on %s let the line through (%s)", key, row["outcome"])
    _verdict_row(_STORES.get(key), row)
    return reason


def retry_words_of(run_id: Any) -> str:
    """BRIEF 769: a refused run's retry words, with its quotes; taken once."""
    return _VERDICT_WORDS.pop(str(run_id or ""), "")


def cancel_verdicts() -> int:
    """BRIEF 769: his onset cancels every verdict in flight (the line it was
    asked for is let through, with its row). Safe from any thread."""
    told = 0
    for fut in list(_VERDICT_FLIGHT.values()):
        try:
            if fut.cancel():
                told += 1
        except Exception:  # noqa: BLE001 - an onset never breaks
            continue
    return told


def _forget_run(run_id: str) -> str:
    """Forget a run's context; its flagged reason, taken once ("" for none)."""
    _CONTEXT.pop(str(run_id or ""), None)
    _STORES.pop(str(run_id or ""), None)
    _RECOUNTED.pop(str(run_id or ""), None)
    _GROUNDS.pop(str(run_id or ""), None)
    _NEWS.pop(str(run_id or ""), None)
    _HELD.pop(str(run_id or ""), None)
    _SEEN.pop(str(run_id or ""), None)
    _HEARD.pop(str(run_id or ""), None)
    _DATED.pop(str(run_id or ""), None)
    _VERDICT_CTX.pop(str(run_id or ""), None)
    return _FLAGGED.pop(str(run_id or ""), "")


def precheck_run(run_id: Any, text: Any) -> str:
    """**BRIEF 715 (i): THE LINE'S BLOCKING CHECKS, OFF THE LOOP.** BLOCKING:
    the engine runs it on a worker thread at the remark's terminal, before the
    hold's flush (`gates.precheck_hold`); `check_run` on the loop then reads
    its verdict. "" for a run `words` did not note. Never raises.

    BRIEF 769: the checks code can know run first -- overheard wording (758),
    the day (`wrong_day`, a follow-up's and a dated line's), a follow-up's
    point (`empty_line`), a news line's containment (`news_line`), and
    `unspeakable`'s tags, thinking and narration, with the bound -- and only
    a line that passes them all is put to the verdict (`ask_verdict`). The
    premise loop on `_ABOUT_HIM_RE` (`unfounded_premise`), the follow-up
    question's (`unfounded_question`) and the recount's text search
    (`unsupported_recount`) are off the path: their rule is the verdict's
    `unfounded`, with the turns shown as grounds."""
    key = str(run_id or "")
    try:
        if key not in _CONTEXT:
            return ""
        from ..turn.gates import strip_first

        if strip_first(str(text or "").lstrip())[1]:
            #: BRIEF 774: a `FIRST:` check is held to its own rule alone
            #: (`check_run`, `first_holds_item`).
            _RECOUNTED[key] = ""
            return ""
        heard, alone = _HEARD.get(key, ([], False))
        note = str((_CONTEXT.get(key) or {}).get("note") or "")
        reason = overheard_said(text, heard, _HELD.get(key), alone=alone) or \
            wrong_day(text, _GROUNDS.get(key), note) \
            or (wrong_day(text, [], dated_note(_DATED[key]), past_only=True)
                if _DATED.get(key) else "") \
            or empty_line(text, _GROUNDS.get(key)) or (
                news_line(text, note) if _NEWS.get(key) else "")
        if not reason and remark_verdict(text)[0] == "words" and \
                not unspeakable(text, **(_CONTEXT.get(key) or {})):
            reason = ask_verdict(key, text)
        _RECOUNTED[key] = reason
        while len(_RECOUNTED) > CONTEXT_KEPT:
            _RECOUNTED.pop(next(iter(_RECOUNTED)))
        return reason
    except Exception:  # noqa: BLE001 - a search that cannot judge lets it pass
        log.warning("l4: the recount was not prechecked", exc_info=True)
        return ""


def check_run(run_id: Any, text: Any) -> str:
    """BRIEF 690 (5): the remark hold's check at its terminal
    (`gates.RemarkHold.check`, wired by `app.py`): this run's reason not to
    speak its line, or "". "" for a run `words` did not note (an
    afterthought's, a bench's, anything else). Never raises."""
    try:
        ctx = _CONTEXT.get(str(run_id or ""))
        if ctx is None:
            return ""
        #: BRIEF 715 (i): the recount's verdict was searched off the loop
        #: (`precheck_run`); the hold's terminal on the loop only reads it.
        from ..turn.gates import first_cued

        if first_cued(run_id):
            #: BRIEF 774: a check line asks whether he has a moment and holds
            #: nothing of the item; no other check applies to it.
            reason = first_holds_item(text, subject=str(ctx.get("subject") or ""),
                                      note=str(ctx.get("note") or ""))
        else:
            reason = unspeakable(text, **ctx) or _RECOUNTED.get(str(run_id or ""), "")
        if reason:
            _FLAGGED[str(run_id)] = reason
            while len(_FLAGGED) > CONTEXT_KEPT:
                _FLAGGED.pop(next(iter(_FLAGGED)))
        return reason
    except Exception:  # noqa: BLE001 - a check that cannot judge lets it pass
        log.warning("l4: the line was not checked", exc_info=True)
        return ""


def _state_of(outcome: Any, text: str) -> str:
    """The run's terminal state as `await_terminal` read it. An outcome with
    no state (a double built before 690) reads as its text: words FINAL,
    nothing SILENT."""
    state = getattr(outcome, "state", None)
    if isinstance(state, str) and state:
        return state.upper()
    return "FINAL" if str(text or "").strip() else "SILENT"


def _echoed(store: Any, run_id: str) -> bool:
    """BRIEF 690 (6): did this run's directive refusal STAND (`retried` false
    on a `speech.refused_directive` row: the retry refused again, or no retry
    after a tool call)? Indexed read, newest first. Never raises."""
    import json as _json

    from ..turn import directive_echo

    try:
        found = store.read_sql(
            "SELECT json FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 50",
            (directive_echo.SOURCE, directive_echo.EVENT))
    except Exception:  # noqa: BLE001 - an unread echo is no echo
        return False
    for (payload,) in found or ():
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if isinstance(body, Mapping) and body.get("run_id") == run_id \
                and body.get("retried") is False:
            return True
    return False


def outcome_of(state: str, text: Any, *, flagged: str = "", echoed: bool = False,
               afterthought_drop: str = "",
               ctx: Mapping[str, Any] | None = None
               ) -> tuple[str, str, int | None, str]:
    """BRIEF 690 (1): `(outcome, reason, rung, unspeakable)` for one words
    run, from its STATE first and its text second. PURE.

    ABORTED is `aborted`, ERROR `error`, anything not terminal (the timeout)
    `error`; then 660's follow-up drop, the directive echo, and the reply:
    `STAY_SILENT` `silent`, `INSTEAD` `instead`, over the bound `overlong`;
    words that the hold WITHHELD (a SILENT run with words is a line the hold
    refused) `dropped_unspeakable` with the hold's reason; words FINAL
    `spoken`. `reason` is the row's own column, as before 690 for every
    outcome it had a name for.
    """
    from ..mind_loop.deliver import TERMINALS

    st = str(state or "").upper()
    if st == "ABORTED":
        return OUTCOME_ABORTED, "aborted", None, ""
    if st == "ERROR":
        return OUTCOME_ERROR, "call_failed", None, ""
    if st not in TERMINALS:
        return OUTCOME_ERROR, "timeout", None, ""
    if afterthought_drop:
        return OUTCOME_DROPPED, f"afterthought_{afterthought_drop}", None, afterthought_drop
    if echoed and st == "SILENT":
        return OUTCOME_ECHO, UNSPEAKABLE_ECHO, None, UNSPEAKABLE_ECHO
    kind, rung = remark_verdict(text)
    if kind == "stay_silent":
        return OUTCOME_SILENT, "stay_silent", None, ""
    if kind == "instead":
        return OUTCOME_INSTEAD, "instead", rung, ""
    if kind == OVERLONG:
        return OUTCOME_DROPPED, OVERLONG, None, OVERLONG
    if st == "SILENT":
        why = flagged or (unspeakable(text, **ctx) if ctx else "") or UNSPEAKABLE_WITHHELD
        return OUTCOME_DROPPED, why, None, why
    return OUTCOME_SPOKEN, "", None, ""


def _ledger_of_run(store: Any, event: str, run_id: str) -> dict[str, Any] | None:
    """The newest gateway row of `event` for this run. Indexed read
    (`ledger_source_event_id`), newest first, bounded. Never raises."""
    import json as _json

    try:
        found = store.read_sql(
            "SELECT json FROM ledger WHERE source = 'gateway' "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 50", (event,))
    except Exception:  # noqa: BLE001 - an unread row is no row
        return None
    for (payload,) in found or ():
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if isinstance(body, Mapping) and body.get("run_id") == run_id:
            return dict(body)
    return None


#: BRIEF 827 (1): a line's `speech_outcome` that means some of it was heard.
HEARD_OUTCOMES = ("spoken", "cut")


def line_heard(store: Any, run_id: str) -> bool:
    """BRIEF 827 (1): did any of this run's audio go out -- its assistant
    turn's `speech_outcome` `spoken` or `cut`, or a `tts_trace` row for it?
    BLOCKING (two indexed reads); never raises: an unread line is unheard."""
    if not run_id:
        return False
    raw = getattr(store, "_store", store) if getattr(store, "TAKES_READS_AHEAD", False) \
        else store
    try:
        got = raw.query("turns", where={"run_id": run_id, "role": "assistant"},
                        order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - an unread turn is no audio
        got = []
    if got and str(got[0].get("speech_outcome") or "") in HEARD_OUTCOMES:
        return True
    return _ledger_of_run(raw, "tts_trace", run_id) is not None


def heard_of(trace: Mapping[str, Any] | None, *, spoken_ms: Any = None,
             spoken_chars: Any = None) -> dict[str, int | None]:
    """BRIEF 693 (b): what of a cut line was heard, as counts. PURE. The
    clauses whose audio went out (`tts_trace`'s clauses with a chunk), their
    characters, and the audio's milliseconds (the turn's `spoken_ms`); with
    no trace, the outcome's own cut point (`spoken_chars`, on a `cut`)."""
    ms = int(spoken_ms) if isinstance(spoken_ms, (int, float)) else None
    clauses: int | None = None
    chars: int | None = None
    for clause in (trace or {}).get("clauses") or ():
        if not isinstance(clause, Mapping) or not (clause.get("chunks") or clause.get("bytes")):
            continue
        clauses = (clauses or 0) + 1
        chars = (chars or 0) + int(clause.get("chars") or 0)
    if chars is None and isinstance(spoken_chars, int):
        chars = spoken_chars
    if ms is None and isinstance((trace or {}).get("totals"), Mapping):
        secs = trace["totals"].get("audio_seconds")
        ms = int(round(float(secs) * 1000)) if isinstance(secs, (int, float)) else None
    return {"heard_ms": ms, "heard_clauses": clauses, "heard_chars": chars}


async def follow_audio(store: Any, run_id: str, recorder: Any) -> dict[str, Any]:
    """BRIEF 693 (b): wait for what became of this FINAL run's audio.
    `{"outcome", "reason", heard_*}`; `outcome` is `spoken`, `barged` or
    `error`. Never raises."""
    mark = asyncio.Event()
    entry = (mark, asyncio.get_running_loop())
    _FOLLOWS.add(entry)
    try:
        return await _follow(store, run_id, recorder, mark)
    finally:
        _FOLLOWS.discard(entry)


def on_onset() -> int:
    """BRIEF 693 (b): his speech onset (`App._on_speech_onset`) MARKS every
    follow in flight: a barge may be coming, so its record is read sooner.
    The outcome is still the speech outcome's alone. Returns how many were
    marked. Safe from any thread; never raises.

    BRIEF 769: and every line's verdict in flight is cancelled (the line is
    let through, its row says `cancelled`), as any deferrable Tier B call."""
    told = cancel_verdicts()
    for flag, loop in list(_FOLLOWS):
        try:
            loop.call_soon_threadsafe(flag.set)
            told += 1
        except Exception:  # noqa: BLE001 - a closed loop has nothing to mark
            log.debug("l4: a follow was not marked by the onset", exc_info=True)
    return told


async def _follow(store: Any, run_id: str, recorder: Any, onset: Any) -> dict[str, Any]:
    started = time.monotonic()
    silent_since: float | None = None
    raw = getattr(store, "_store", store) if getattr(store, "TAKES_READS_AHEAD", False) \
        else store
    while True:
        now = time.monotonic()
        try:
            got = await asyncio.to_thread(
                raw.query, "turns", where={"run_id": run_id, "role": "assistant"},
                order="id desc", limit=1)
        except Exception:  # noqa: BLE001 - an unread turn is read again
            got = []
        turn = got[0] if got else {}
        said = str(turn.get("speech_outcome") or "")
        if said == "spoken":
            return {"outcome": OUTCOME_SPOKEN, "reason": "",
                    **heard_of(None, spoken_ms=turn.get("spoken_ms"))}
        if said in ("cut", "cancelled"):
            mark = await asyncio.to_thread(_ledger_of_run, raw, "speech_outcome_set",
                                           run_id) or {}
            trace = None
            until = time.monotonic() + TRACE_WAIT_S
            while trace is None:
                trace = await asyncio.to_thread(_ledger_of_run, raw, "tts_trace", run_id)
                if trace is not None or time.monotonic() >= until:
                    break
                await asyncio.sleep(AUDIO_POLL_S)
            barged = "barge" in str(mark.get("why") or "").lower()
            return {"outcome": OUTCOME_BARGED if barged else OUTCOME_ERROR,
                    "reason": BARGED_REASON if barged else AUDIO_CUT_REASON,
                    **heard_of(trace, spoken_ms=turn.get("spoken_ms"),
                               spoken_chars=mark.get("spoken_chars"))}
        opened = recorder.audio_opened(run_id)
        #: A HEARD LINE IS NOT CALLED UNHEARD: no deadline while the gateway
        #: is producing this run's audio (turns 46268, 47117, 47287, 47306:
        #: `spoken`, settled `error` by these timers mid-production), and the
        #: outer bound runs from its last production, not the FINAL.
        producing = bool(getattr(recorder, "producing", lambda _r: False)(run_id))
        progress = getattr(recorder, "last_progress", lambda _r: None)(run_id)
        if said == "silent" and not opened and not producing:
            silent_since = now if silent_since is None else silent_since
            if now - silent_since >= NO_AUDIO_GRACE_S:
                return {"outcome": OUTCOME_ERROR, "reason": NO_AUDIO_REASON,
                        **heard_of(None)}
        else:
            silent_since = None
        expected = recorder.expected_end(run_id) if opened and not producing else None
        if (expected is not None and now >= expected + AUDIO_END_MARGIN_S) or (
                expected is None and now - max(started, progress or 0.0) >= AUDIO_FOLLOW_S):
            return {"outcome": OUTCOME_ERROR, "reason": NO_OUTCOME_REASON,
                    **heard_of(None)}
        await asyncio.sleep(ONSET_POLL_S if onset.is_set() else AUDIO_POLL_S)


async def _words(engine: Any, store: Any, *, enabled: bool, rest_factor: float,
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
                #: BRIEF 690 (5): the item's own why (the candidate's, never
                #: the gate's "act") and the name of the person it speaks to,
                #: for the line's checks (`unspeakable`).
                item_why: str = "", listener: str = "",
                #: BRIEF 484 (11): how far the gate's act cleared its floor
                #: (`perform`), weighed against the words job's pressure.
                want: float = 1.0,
                #: BRIEF 693 (b): called once with the line, at its run's FINAL,
                #: when the job then follows its audio: the moment task opens
                #: the reply window there, before the first PCM, as it did
                #: when this job returned at the FINAL.
                voiced: Any = None,
                #: BRIEF 693b: called once when an afterthought's follow-up
                #: starts waiting for the robot's own audio to end (`submit`'s
                #: `wait_s`), so the moment task goes on ticking meanwhile.
                waiting: Any = None,
                #: BRIEF 728: where the item comes from, each ground already
                #: worded by its standing (`mind.telling`, read by `perform`
                #: off the refs the item carries), and its form.
                grounds: Sequence[str] = (), form: str = TELL_FORM,
                #: BRIEF 803 (3): the dates its grounds carry (ISO days, each
                #: ground's own stamp in the robot's zone): on any origin a
                #: day word in the line is held to them (`wrong_day`).
                ground_days: Sequence[str] = (),
                #: BRIEF 774 (step 3): the camera's account that he looks busy
                #: (`perform.busy_ground`), on a line it starts; "" otherwise.
                busy: str = "",
                now: float | None = None,
                #: BRIEF 709 (3): the caller's token for the in-flight table
                #: (`words`), so the call weighs on the next from its admission.
                flight: Any = None) -> dict[str, Any]:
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
                       reason=gate["refusal"], who=who, outcome=OUTCOME_REFUSED)
    #: BRIEF 709 (3): admitted, so in flight until this call's row is written.
    if flight is not None:
        _WORDS_IN_FLIGHT[id(flight)] = at

    from . import submit as submit_mod

    #: TASK 213: the frame is BUILT per remark now, because it carries the want.
    #: `WORDS_FRAME` alone was a constant and is still the fixed part of it; the
    #: DIRECTIVE in the user position does not move, so the cached prefix is
    #: untouched and only the system position differs between remarks.
    #: BRIEF 728 (3): THE RAISE'S RECALL IS QUERIED WITH THE NOTE, here, off
    #: the voice path as the raise already is, and read ONCE: its hits reach
    #: the frame as what it already knows (each with its standing) and the run
    #: is handed the same result (`Turn.recalled`), so it queries nothing
    #: again. Before 728 the run's recall was queried with the directive's own
    #: text. An afterthought keeps its own frame and its run's recall.
    recalled = None
    knows: list[str] = []
    if note and str(origin or "") != AFTERTHOUGHT_ORIGIN:
        recalled = await _recall_note(engine, store, note, session_id=session_id)
        if recalled is not None:
            from mind import telling

            knows = telling.ground_lines(telling.knows(getattr(recalled, "hits", ())))
    frame = words_frame(subject=subject, origin=origin, why=why,
                        note=note, store_key=store_key,
                        raised_today=raised_today, unanswered=unanswered,
                        cause=cause, topic_turn=topic_turn,
                        grounds=grounds, knows=knows, form=form, busy=busy)
    #: TASK 219 step 1: computed ONCE, from the same predicate the frame branched
    #: on, and carried onto every row written after the frame exists. It is a
    #: fact about the FRAME, so it is written whatever the reply turns out to be.
    want = want_reason(note=note, store_key=store_key)
    #: BRIEF 690 (5): what the line is held to, by the hold at its terminal
    #: (`check_run`) and again here. An afterthought's follow-up is 660's own
    #: (`Afterthought.guard`), so it carries none.
    checked = str(origin or "") != AFTERTHOUGHT_ORIGIN
    ctx = {"subject": str(subject or ""),
           "note": want_text(subject=subject, note=note, store_key=store_key),
           "why": str(item_why or ""), "cause": str(cause or ""),
           "who": str(listener or who or ""),
           #: The ruling: a ritual's greeting is exempt from the item check.
           "greeting": str(origin or "") in GREETING_ORIGINS}

    follow_wait: dict[str, Any] = {}
    if str(origin or "") == AFTERTHOUGHT_ORIGIN and agenda_id \
            and not _is_correction(origin, agenda_id):
        from ..turn import afterthought as after_mod

        follow_wait = {"wait_s": float(after_mod.shelf_life_s()),
                       "waiting": waiting if callable(waiting) else None,
                       "stands": lambda: after_mod.offer_stands(agenda_id)}

    async def ask(system_context: str) -> dict[str, Any]:
        """One words call: submitted, awaited, and its terminal as read."""
        sent = await submit_mod.submit(
            engine, store, enabled=enabled, rest_factor=rest_factor, asleep=asleep,
            hold=hold,
            tts_ok=tts_ok, session_id=session_id, agenda_id=agenda_id, why=why,
            system_context=system_context, now=at,
            directive=directive_for(origin, agenda_id),
            #: BRIEF 728 (3): the note's recall, read once above.
            recall_text=note if recalled is not None else None, recalled=recalled,
            #: BRIEF 660: an afterthought CORRECTION passes the speaking door.
            correction=_is_correction(origin, agenda_id),
            #: BRIEF 693b: any other follow-up WAITS at it for the robot's
            #: own audio to end, up to its offer's shelf, and is refused only
            #: by his turn or its offer's withdrawal.
            **follow_wait)
        if not sent.get("delivered"):
            #: E2's own refusal, carried through with ITS reason rather than
            #: renamed: `resting`, `speaking`, `run_in_flight`, `tts_down`,
            #: `busy`, `dropped`.
            return {"refused": str(sent.get("reason") or "busy"),
                    "run_id": sent.get("run_id")}
        run_id = str(sent.get("run_id") or "")
        if checked and run_id:
            #: BRIEF 730: a follow-up's line is held to its grounds, and a line
            #: of news to its note.
            _note_context(run_id, ctx, store,
                          grounds=grounds if str(origin or "") == FOLLOWUP_ORIGIN else None,
                          news=str(origin or "") == NEWS_ORIGIN,
                          #: BRIEF 741 (3): every ask and tell but news (its
                          #: own check) and a ritual's greeting.
                          held=(None if str(origin or "") in (NEWS_ORIGIN, *GREETING_ORIGINS)
                                else held_lines([*grounds, *knows])),
                          seen=seen_lines([*grounds, *knows, busy]),
                          #: BRIEF 758: what it overheard, and if that is all.
                          heard=(heard_lines([*grounds, *knows]),
                                 overheard_alone(grounds)),
                          #: BRIEF 803 (3): every other origin's line is held
                          #: to its grounds' dates by 730's day check.
                          dated=(None if str(origin or "") == FOLLOWUP_ORIGIN
                                 else ground_days),
                          #: BRIEF 769: the line's verdict, on the gateway's
                          #: own client, shown what the writer was shown.
                          verdict=verdict_context(
                              getattr(engine, "gateway", None), grounds=grounds,
                              knows=knows, note=ctx["note"], who=ctx["who"],
                              origin=str(origin or ""), greeting=ctx["greeting"]))
        started = time.monotonic()
        try:
            from ..mind_loop.deliver import await_terminal

            got = await await_terminal(store, run_id, timeout_s=WORDS_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - a lost terminal is a reason, not a crash
            log.warning("l4: the remark's terminal was not read", exc_info=True)
            _forget_run(run_id)
            return {"run_id": run_id, "lost": True,
                    "call_ms": int((time.monotonic() - started) * 1000)}
        text = getattr(got, "text", "") or ""
        state = _state_of(got, text)
        flagged = _forget_run(run_id)
        #: BRIEF 769: a refusal by the verdict is asked again with its quotes.
        refused_words = retry_words_of(run_id)
        echoed = False
        if state == "SILENT":
            echoed = await asyncio.to_thread(_echoed, store, run_id)
        drop = ""
        if not checked:
            #: BRIEF 646: the hold dropped this follow-up at its terminal.
            from ..turn.afterthought import dropped

            drop = dropped(run_id)
        verdict = outcome_of(state, text, flagged=flagged, echoed=echoed,
                             afterthought_drop=drop, ctx=ctx if checked else None)
        from ..turn.gates import first_cued

        return {"run_id": run_id, "state": state, "text": text, "verdict": verdict,
                #: BRIEF 774: the line was a `FIRST:` check (the hold noted it).
                "first": checked and first_cued(run_id),
                "retry_words": refused_words,
                "call_ms": int((time.monotonic() - started) * 1000)}

    got = await ask(frame)
    if "refused" in got:
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=False,
                       reason=got["refused"], who=who, run_id=got.get("run_id"),
                       subject_chars=len(subject or ""), origin=origin, want=want,
                       outcome=OUTCOME_REFUSED)
    if got.get("lost"):
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="call_failed", run_id=got["run_id"], who=who,
                       call_ms=got["call_ms"],
                       subject_chars=len(subject or ""), origin=origin, want=want,
                       outcome=OUTCOME_ERROR, charged=False)
    #: BRIEF 690 (5): A LINE THAT FAILS IS ASKED FOR ONCE MORE, WITH THE
    #: REASON. Failing again it is dropped unspoken (below), counted with its
    #: reason. A retry the submitter refuses leaves the first drop standing.
    retried = False
    #: BRIEF 827 (1): THE RETRY IS THE SECOND SUBMIT OF ONE CHOICE, and the
    #: row names the line it replaced: live 12-05 20:53Z, `social.initiate`
    #: 8802952 made submits 8802967 (rfe919d95b47f, withheld by the hold at its
    #: terminal: turn 53221 `silent`, no `tts_trace`) and 8802993 (the retry,
    #: rac742eb3b7ba, turn 53223, heard 13,660 ms); the one `social.l4` row
    #: (8803059) carried the retry's run and `retried: true` and nothing of the
    #: first, so the record read as two lines said 4 s apart.
    withheld: dict[str, Any] = {}
    if got["verdict"][0] == OUTCOME_DROPPED and got["verdict"][3] in RETRY_REASONS:
        withheld = {"withheld_run_id": str(got.get("run_id") or "") or None,
                    "withheld_reason": str(got["verdict"][3])}
        if await asyncio.to_thread(line_heard, store, str(got.get("run_id") or "")):
            #: BRIEF 827 (1): ONE INITIATE SPEAKS AT MOST ITS ONE LINE. A
            #: first line any of whose audio went out is the line said: the
            #: retry is WITHDRAWN (never submitted) and the row says so.
            log.warning("l4: run %s was heard; its retry is withdrawn", got.get("run_id"))
            withheld = {"retry_withdrawn": True}
            got = {**got, "verdict": (OUTCOME_SPOKEN, "", None, "")}
        else:
            again = await ask(frame + RETRY_FRAME.format(
                reason=got.get("retry_words") or RETRY_WORDS[got["verdict"][3]]))
            retried = True
            if "refused" not in again and not again.get("lost"):
                again["call_ms"] = int(got["call_ms"]) + int(again["call_ms"])
                got = again
    run_id = str(got["run_id"])
    call_ms = int(got["call_ms"])
    text = str(got["text"])
    outcome, reason, rung, unspeak = got["verdict"]
    heard: dict[str, Any] = {}
    if outcome == OUTCOME_SPOKEN and run_id:
        #: BRIEF 693 (b): `spoken` only at the audio's end.
        from ..mind_loop import speech_outcome

        recorder = speech_outcome.RECORDER
        if recorder.follows(store):
            if callable(voiced):
                try:
                    voiced(text.strip())
                except Exception:  # noqa: BLE001 - a window never costs the line
                    log.warning("l4: the line's window was not opened", exc_info=True)
            audio = await follow_audio(store, run_id, recorder)
            outcome, reason = audio.pop("outcome"), audio.pop("reason")
            heard = audio
    if outcome == OUTCOME_SPOKEN and got.get("first"):
        #: BRIEF 774: the check was heard; the thing itself is still owed.
        outcome, reason = OUTCOME_FIRST, OUTCOME_FIRST
    base = dict(run_id=run_id, who=who, call_ms=call_ms,
                subject_chars=len(subject or ""), origin=origin, want=want,
                outcome=outcome, unspeakable=unspeak or None, retried=retried,
                **withheld, **heard)
    if outcome in (OUTCOME_BARGED, OUTCOME_ERROR) and reason in (
            BARGED_REASON, AUDIO_CUT_REASON, NO_AUDIO_REASON, NO_OUTCOME_REASON):
        #: BRIEF 693 (b): the line's audio did not run to its end. What was
        #: heard is on the row; it is NOT charged as said (`pressure_of`
        #: skips the row) and `perform` marks nothing raised (`reason`).
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason=reason, charged=False,
                       note_chars=len(text.strip()), **base)
    if outcome in (OUTCOME_ABORTED, OUTCOME_ERROR, OUTCOME_ECHO) or (
            outcome == OUTCOME_DROPPED and unspeak != OVERLONG):
        #: BRIEF 690 (2), (3), (6): NOTHING WAS HEARD AND IT WAS NOT THE
        #: MODEL'S CHOICE -- preempted, an engine error or a timeout, the
        #: directive echoed twice, a line that failed its checks twice (or a
        #: follow-up 660's hold dropped). Admitted (a call was made) and NOT
        #: charged: `pressure_of` skips the row.
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason=reason, charged=False,
                       note_chars=len(text.strip()) if text.strip() else None, **base)
    if outcome == OUTCOME_DROPPED:
        #: TASK 219: **THE REPLY WAS A DELIBERATION AND NOBODY HEARD IT.** The
        #: hold withheld every byte (`gates.RemarkHold.flush`, `withheld`);
        #: this is the RECORD, with `note_chars` beside the reason. Then the
        #: quieter thing the frame itself offers, rung 0 (a glance), through
        #: the ONE door that performs a rung (`answerer.initiate`). BRIEF 690:
        #: named `dropped_unspeakable` (`overlong`) and charged nothing.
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
                       note_chars=len(text.strip()), charged=False, **base)
    if outcome == OUTCOME_SILENT:
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="stay_silent", **base)
    if outcome == OUTCOME_INSTEAD:
        #: ROUTED TO `bid.py`, whose `initiate` is the one thing that performs a
        #: rung: it applies the rest clamp and the speaking refusal again at the
        #: act's own door and writes the `social.act` row. TASK 164: the act
        #: carries `perform`'s own reading of the conversation.
        acted = None
        if answerer is not None:
            from .bid import kept

            acted = answerer.initiate(rung=rung, who=who, why=why or "l4_instead",
                                      valence=valence,
                                      in_conversation=in_conversation,
                                      **_act_want(subject, note, store_key,
                                                  origin, agenda_id))
            await kept(answerer)
        return _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                       reason="instead" if acted else "instead_declined",
                       rung=rung, **base)
    if outcome == OUTCOME_FIRST:
        #: BRIEF 774: a line was said and is charged as one; `perform` keeps
        #: the want (`reason` is not ""), and reads the line off `text`.
        first = _record(store, rows.L4_WORDS, gate, ts=at, admitted=True,
                        reason=OUTCOME_FIRST, kind=OUTCOME_FIRST,
                        note_chars=len(text.strip()), **base)
        first["text"] = text.strip()
        return first
    #: WORDS. The row carries the LENGTH and never the sentence: the words are the
    #: robot's own and may be recorded as lengths and kinds, and the history they
    #: render beside is HIS.
    said = _record(store, rows.L4_WORDS, gate, ts=at, admitted=True, reason="",
                   kind="words", note_chars=len(text.strip()), **base)
    #: **TASK 316: THE SENTENCE IS REPORTED TO THE CALLER AND STILL NOT WRITTEN
    #: TO THE ROW.** `rituals.honor`'s `said` column is what the relational
    #: mint's judge reads, so `perform` needs the line spoken; ONLY ON THIS
    #: BRANCH -- every other outcome returns without it.
    said["text"] = text.strip()
    return said


# ------------------------------------------------------------------- the row


@functools.wraps(_words)
async def words(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """`_words`, with the call held in flight (`_WORDS_IN_FLIGHT`) from its
    admission to its return, so a second words call in between reads it."""
    flight: dict[str, Any] = {}
    try:
        return await _words(*args, flight=flight, **kwargs)
    finally:
        _WORDS_IN_FLIGHT.pop(id(flight), None)


#: BRIEF 728 (3): the note's recall waits no longer than a turn's does
#: (`recall.DEADLINE_S`); a raise has no listener waiting on it, so a slow read
#: costs the line nothing but its recall.
NOTE_RECALL_DEADLINE_S = 0.4


async def _recall_note(engine: Any, store: Any, note: str, *,
                       session_id: str) -> Any:
    """BRIEF 728 (3): the engine's own recall hook, queried with the NOTE on
    the raise's session, or None (no hook, or it failed). Never raises."""
    hook = getattr(engine, "recall", None)
    if not callable(hook):
        return None
    deadline = getattr(engine, "recall_deadline_s", NOTE_RECALL_DEADLINE_S)
    try:
        return await asyncio.wait_for(
            hook(getattr(engine, "store", None) or store, note,
                 deadline_s=deadline, gateway=getattr(engine, "gateway", None),
                 session_id=session_id),
            timeout=max(1.0, 4.0 * float(deadline or NOTE_RECALL_DEADLINE_S)))
    except Exception:  # noqa: BLE001 - recall is garnish (brain-core section 11)
        log.warning("l4: the note's recall failed", exc_info=True)
        return None


def _record(store: Any, job: str, gate: Mapping[str, Any], *, admitted: bool,
            reason: str | None, ts: float, kind: str | None = None,
            rung: int | None = None, note_chars: int | None = None,
            call_ms: int | None = None, run_id: str | None = None,
            opening: Any = None, who: str | None = None,
            subject_chars: int | None = None,
            origin: str | None = None,
            want: str | None = None,
            outcome: str | None = None, unspeakable: str | None = None,
            charged: bool | None = None, retried: bool = False,
            heard_ms: int | None = None, heard_clauses: int | None = None,
            heard_chars: int | None = None,
            withheld_run_id: str | None = None, withheld_reason: str | None = None,
            retry_withdrawn: bool = False) -> dict[str, Any]:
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
        #: BRIEF 690 (1): what became of the words call, NAMED (`OUTCOMES`);
        #: None on a job that has no words. `unspeakable` is a dropped line's
        #: reason (`UNSPEAKABLE`), None otherwise.
        "outcome": outcome,
        "unspeakable": unspeakable,
        #: BRIEF 690 (2): whether this row weighs on the job's next call
        #: (`_admitted`). An admitted call is charged unless nothing was heard
        #: and it was not the model's choice; a refusal is never charged.
        "charged": bool(admitted) if charged is None else (bool(charged) and bool(admitted)),
        #: BRIEF 690 (5): the line was asked for a second time.
        "retried": bool(retried),
        #: BRIEF 693 (b): what of the line was HEARD, where its audio was
        #: followed: the audio's milliseconds, the clauses that went out and
        #: their characters. Counts, never words; None where not followed.
        "heard_ms": heard_ms,
        "heard_clauses": heard_clauses,
        "heard_chars": heard_chars,
        #: BRIEF 827 (1): a retried line's FIRST run, withheld and never heard,
        #: and why; and whether a retry was withdrawn because the first line
        #: was heard (one initiate, one line).
        "withheld_run_id": withheld_run_id,
        "withheld_reason": withheld_reason,
        "retry_withdrawn": bool(retry_withdrawn),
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
            "outcome": outcome, "unspeakable": unspeakable,
            "charged": payload["charged"], "row": payload}


__all__ = [
    "OUTCOMES",
    "UNHEARD",
    "UNSPEAKABLE",
    "bears_on_item",
    "check_run",
    "precheck_run",
    "ask_verdict",
    "found_in_ground",
    "hold_verdict",
    "parse_verdict",
    "verdict_request",
    "VERDICT_EVENT",
    "follow_audio",
    "heard_of",
    "on_onset",
    "outcome_of",
    "unspeakable",
    "INSTEAD_RE",
    "BUSY_FRAME",
    "OUTCOME_FIRST",
    "UNSPEAKABLE_FIRST_HOLDS_ITEM",
    "first_holds_item",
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
    "ASK_FORM",
    "ASK_WANT_FRAME",
    "FORM_FRAMES",
    "GROUNDS_FRAME",
    "KNOWS_FRAME",
    "TELL_FORM",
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
