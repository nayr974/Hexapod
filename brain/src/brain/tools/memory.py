"""memory: the model's three writes into the store.

Task 12 Part C.3, `REWRITE-PLAN.md:697` ("Model-facing writes
(`remember_fact`, `mark_moment`, `note_curiosity`) are brain tools calling the
same functions") and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6 (port notes:
**re-derive** for `remember_fact` and `mark_moment`) and T5.

**`note_curiosity` is designed here, not ported.** `docs/rules/archive/tools-rrrobot-2026-09-06.md`
T5: "`note_curiosity` **does not exist** in RRRobot at `fae7481`, under that or
any name ... The nearest thing is `workspace-engines/scripts/curiosity.py`, an
engine with its own CLI, no registered tool." Its schema, its state key and
its payload below are this part's design; everything they can copy from
`remember_fact` they do copy, so the mind's curiosity engine reads one grammar
and not two.

`remember_fact`'s schema is carried whole, because it is the one RRRobot
schema `docs/rules/archive/tools-rrrobot-2026-09-06.md` calls "the best one in the file -- typed,
enumerated, no free text into argv": `who` and `fact` required, `kind` from
six values, `provenance` defaulting to `"stated"`, `pin`, and a `valid_until`
of `YYYY-MM-DD`. `mark_moment` carries its two (`moment`, `significance` from
`normal|high`, default `high`).

What each tool writes
---------------------

**Every call appends one `ledger` row.** Payload: `{"event": <tool name>,
"family": "memory", "run_id", "session_id", ...the arguments}`. The row is
picked up by the `ledger_recall_fts` triggers on insert (migration 0024;
`ledger_fts`, which these lines named, is dropped by 0030, brief 797), so
what the robot was just told is
findable by recall in the same session -- which is a real improvement on
RRRobot, where `memory_write` appended markdown that was "searchable after the
nightly re-index" (`memory_tools.py:157-159`).

**`remember_fact` and `note_curiosity` also `set` one keyed `state` row.**
`mark_moment` does not: a marked moment is an event, not a fact with a key,
and episodic L1-L3 (`REWRITE-PLAN.md:685`) reads the ledger for exactly that
kind of thing. This is the "a `state` row per fact key" of the brief, applied
where a key exists.

The key grammar, frozen here so 6.4 reads what this writes:

    fact.<who>.<kind>.<slug>          e.g. fact.ryan.pref.likes-his-coffee-black
    curiosity.<slug>                  e.g. curiosity.why-the-hall-light-flickers

`<who>` and `<slug>` are `slug()`: lowercased, every run of non-alphanumerics
becomes one hyphen, trimmed, and -- when the slug would run past 48 characters
-- truncated at a hyphen and given an 8-hex digest of the full text, so two
long facts that share their opening words do not overwrite each other. Two
calls with the *same* text produce the same key on purpose: restating a fact
updates it (`last_seen`, `times`) rather than growing a second row. `ts` is
the row's creation time and `first_seen` in the payload preserves it across
those updates.

`source='memory'`, since migration 0005
---------------------------------------

The brief asked for `source='memory'` and Part C could not write it:
`ledger.source` was CHECK-constrained to five values, `memory` was not one,
and SQLite rejected the row, so the rows went in as `gateway` carrying
`"family": "memory"` -- difference C1 in `docs/results/12-brain-slice-3.md`
Part C. `brain/store/migrations/0005_ledger_sources.sql` rebuilt `ledger` with
a ten-value CHECK (`memory` plus the four 6.4 will need), and
`BRAIN_MEMORY_LEDGER_SOURCE` now defaults to `memory` -- which was the whole
of the change, as recorded. The knob is still the way back for a brain running
against a store that has not yet been migrated.

The label is what makes the row findable: `brain/context/recall.py`'s
`LEDGER_SOURCES` reads `memory` and has never read `gateway`, which is this
process talking to itself. The sentence above about recall finding what the
robot was just told is true from 0005 on, and was not before it.

Threading
---------

Every store call runs on a worker thread. RRRobot's reason, `engine.py:1214-
1218`: "the store write is a synchronous sqlite commit (an fsync) under a
lock, so run it OFF the event loop". `brain.store.Store` is built for it
(`check_same_thread=False` and its own `RLock`).
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import datetime as _dt
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from mind.common import DEFAULT_TZ, spelled
from mind.people import (
    FACT_RETRACTED,
    FACT_SLUG_MAX,
    FACT_SUPERSEDED,
    FACT_WITHDRAWN,
    INFERRED_PROVENANCE,
    STANDING_FIELD,
    THOUGHT_MARK,
    THOUGHT_SOURCE_FIELD,
    THOUGHT_STANDING,
    WAS_THOUGHT_FIELD,
    is_thought,
    key_slug,
    tool_fact_in_force,
)
from mind.people import fact_key as people_fact_key
from mind.residents import KIND_FIELD, KIND_QUESTION

from mind import intentions as mind_intentions
from mind import own_word as mind_own_word

from .config import ToolsConfig
from .registry import INNER_LIFE_SOURCE, Tool, unknown_arguments

log = logging.getLogger(__name__)

FAMILY = "memory"

WRITER = "brain.tools.memory"

#: `wrappers.py:105-118`, carried whole.
FACT_KINDS = ("life", "trait", "pref", "relation", "state", "event")
DEFAULT_PROVENANCE = "stated"

#: `wrappers.py:120-125`, carried. The default of `high` carries no recorded
#: reason (`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6, last line) and is carried
#: anyway.
SIGNIFICANCES = ("normal", "high")
DEFAULT_SIGNIFICANCE = "high"

#: Designed here. A curiosity is a question the robot wants answered; the
#: three states are the ones `workspace-engines/scripts/curiosity.py` uses.
CURIOSITY_STATUS_OPEN = "open"

#: Long enough to read, short enough to type. Past it the digest keeps two
#: long facts with the same opening words apart.
MAX_SLUG = FACT_SLUG_MAX

#: `memory_write` clips its text at 2,000 characters (`memory_tools.py:167`,
#: reason not recorded); carried as the cap on every free-text field here, so
#: a model that pastes a transcript into `fact` cannot fill the store with it.
MAX_TEXT = 2_000

_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
#: 317: the ISO week key `mind.episodic` writes on a chapter (`_iso_week`).
_WEEK = re.compile(r"^(\d{4})-W(\d{2})$")
#: BRIEF 403: a weekday is a direct lookup of the LAST such day before today,
#: in the robot's own zone (the nightly's dates are local). Today itself is
#: never meant: its note is not written until the night after.
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday",
             "saturday", "sunday")
_WEEKDAY = re.compile(r"^(?:on |last |this past )?(" + "|".join(_WEEKDAYS) + r")s?$")
#: **BRIEF 406: THE ROBOT'S WORDS FOR DAYS**, each resolved on the ROBOT'S day
#: (`store.boundary.service_day`, 04:00 to 04:00 in its zone, the clock
#: `render_prelude` names "Today is" by) into the span a date or a week id
#: already names. Days back from the robot's today; a week is the ISO week.
_DAYS_BACK = {"today": 0, "yesterday": 1, "the day before yesterday": 2,
              "day before yesterday": 2}
_WEEKS_BACK = {"this week": 0, "last week": 1}
_NUMBER_WORDS = ("one", "two", "three", "four", "five", "six", "seven",
                 "eight", "nine", "ten")
_N_DAYS_AGO = re.compile(
    r"^(\d{1,3}|a|" + "|".join(_NUMBER_WORDS) + r") days? ago$")


class SchemaError(Exception):
    """A validation failure. Always becomes a result, never an exception."""


def slug(text: str, *, limit: int = MAX_SLUG) -> str:
    """Lowercase, hyphenated, bounded, and stable for the same input.

    BRIEF 540: the one spelling is `mind.people.key_slug`, which a told fact
    written from `mind` also keys by; this is that function."""
    return key_slug(text, limit=limit)


def fact_key(who: str, kind: str, fact: str) -> str:
    """`fact.<who>.<kind>.<slug>`. The grammar 6.4 will read (`mind.people`'s)."""
    return people_fact_key(who, kind, fact)


#: BRIEF 447: what `forget_fact`'s `key` and `remember_fact`'s `replaces` must
#: look like -- `fact_key`'s own output, so a key recall rendered is accepted
#: back as it was shown and nothing else is.
_FACT_KEY = re.compile(
    r"^fact\.[a-z0-9]+(?:-[a-z0-9]+)*\.(?:" + "|".join(FACT_KINDS)
    + r")\.[a-z0-9]+(?:-[a-z0-9]+)*$")


def is_fact_key(text: str) -> bool:
    """BRIEF 447: `text` is in the `fact.<who>.<kind>.<slug>` grammar."""
    return isinstance(text, str) and len(text) <= 96 and bool(_FACT_KEY.match(text))


def fact_in_force(payload: Mapping[str, Any], today: _dt.date | None = None) -> bool:
    """BRIEF 447: not retracted, not superseded, and no `valid_until` before the
    robot's day (`_today`). The one test every reader of `fact.*` rows takes."""
    return tool_fact_in_force(payload, date=(today or _today()).isoformat())


def thought_mark(payload: Mapping[str, Any] | None) -> str:
    """BRIEF 597: `THOUGHT_MARK` for a row the robot worked out itself, else
    "". Every line that shows a `fact.*` row carries it, so its own inference
    never reads as his words."""
    if not is_thought(payload):
        return ""
    #: BRIEF 738 (1): its words were retracted as his statement.
    from mind import people as _people

    if isinstance(payload, Mapping) and payload.get(_people.NOT_HIS_STATEMENT_FIELD):
        return _people.NOT_HIS_STATEMENT_MARK
    return THOUGHT_MARK


def standing_mark(payload: Mapping[str, Any] | None) -> str:
    """BRIEF 741 (2): how a `fact.*` row is known, in words, for every line
    that shows it to a model (`mind.telling.STANDING_WORDS`): its own
    inference "my guess, not confirmed" with 597's (or 738's) mark beside it,
    room speech "I overheard, not said to me", the camera's "the camera's
    account, it looked like"; a told or found fact carries no mark here (the
    recall_memory line says "he told me" where it names his turn)."""
    from mind import telling

    if not isinstance(payload, Mapping):
        return ""
    own = thought_mark(payload)
    if own:
        return f"{telling.STANDING_WORDS[telling.THOUGHT]} ({own})"
    standing = str(payload.get("standing") or "")
    if standing in (telling.HEARD, telling.OVERHEARD, telling.SEEN):
        return telling.STANDING_WORDS[standing]
    return ""


def _pass_calls(store: Any, run_id: str) -> list[Mapping[str, Any]]:
    """The tool_call rows of a pass, oldest first (by the `(source, event, id)`
    index: a pass's calls are the newest). Raises on a failed read."""
    from .. import row_keys as rk

    calls = store.query("ledger", where={"source": rk.TOOL_CALL_SOURCE,
                                         "event": rk.TOOL_CALL_EVENT},
                        order="id desc", limit=100)
    return [r for r in reversed(calls) if isinstance(r.get("json"), Mapping)
            and str(r["json"].get(rk.TOOL_CALL_RUN_ID) or "") == run_id]


def pass_source(store: Any, run_id: str, *, seen: int | None = None) -> dict[str, Any]:
    """BRIEF 597: where a pass's inference came from: the pass (its run) and
    the rows it reasoned from -- its own turn rows (the observation it was
    handed) and the tool calls it made before the write. Never raises: a
    source that cannot be read is the pass alone.

    BRIEF 741b (2): first, the row the camera armed a scene pass on (`seen`,
    `ToolContext.pass_seen`), so a thought it keeps traces to what was seen."""
    rows: list[str] = []
    if isinstance(seen, int) and not isinstance(seen, bool):
        rows.append(f"ledger:{seen}")
    try:
        for row in store.query("turns", where={"run_id": run_id}, order="id", limit=20):
            rows.append(f"turn:{row['id']}")
        rows += [f"ledger:{r['id']}" for r in _pass_calls(store, run_id)]
    except Exception:  # noqa: BLE001 - the source is a note, never the write
        log.warning("remember_fact: the pass's rows could not be read", exc_info=True)
    return {"pass": f"run:{run_id}", "rows": rows}


#: BRIEF 741b (2): the tools whose call is cited as a read of the web, found
#: only on the point; and the one whose returned rows are cited in its place.
WEB_TOOLS: frozenset[str] = frozenset({"web_search", "web_fetch"})
RECALL_TOOL = "recall_memory"
#: How much of a logged web result is read for the shared word.
WEB_TEXT_CHARS = 20_000


def ref_words(store: Any, ref: Mapping[str, Any]) -> str:
    """BRIEF 741b (2): a returned row's own words, by its table and id: a
    turn's text, a ledger row's (a moment, a finding, the camera's line), a
    fact's. "" for a row that cannot be read. Never raises."""
    table, ident = str(ref.get("table") or ""), ref.get("id")
    try:
        if table not in ("turns", "ledger", "state") or not str(ident).isdigit():
            return ""
        rows = store.query(table, where={"id": int(ident)}, limit=1)
        row = rows[0] if rows else None
        if not isinstance(row, Mapping):
            return ""
        if table == "turns":
            return str(row.get("text") or "")
        body = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        if table == "state":
            #: A fact told in answer to its own question: his part alone is
            #: his; its question's words hold nothing of him (741 (4)).
            from mind.telling import his_part

            return his_part(body.get("fact"))
        return " ".join(str(body.get(f) or "") for f in
                        ("fact", "moment", "text", "thought", "finding", "summary"))
    except Exception:  # noqa: BLE001
        return ""


def logged_call(store: Any, call: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """BRIEF 741b (2): the `tool_calls` row a tool_call ledger row logged its
    result in: the same run and tool, by its place among that run's calls of
    the tool (both are written once per call, in order). None when it cannot
    be read. Never raises."""
    from .. import row_keys as rk

    body = call.get("json") if isinstance(call.get("json"), Mapping) else {}
    run_id, tool = str(body.get(rk.TOOL_CALL_RUN_ID) or ""), str(body.get(rk.TOOL_CALL_NAME) or "")
    if not run_id or not tool:
        return None
    try:
        mine = [r for r in _pass_calls(store, run_id)
                if str(r["json"].get(rk.TOOL_CALL_NAME) or "") == tool]
        place = next(i for i, r in enumerate(mine) if r.get("id") == call.get("id"))
        logged = store.query("tool_calls", where={"run_id": run_id, "name": tool},
                             order="id", limit=place + 1)
        return logged[place] if len(logged) > place else None
    except Exception:  # noqa: BLE001
        return None


def logged_words(logged: Mapping[str, Any] | None) -> str:
    """A logged web result's words: its title and text, or its listing."""
    result = (logged or {}).get("result")
    if isinstance(result, str):
        return result[:WEB_TEXT_CHARS]
    if not isinstance(result, Mapping):
        return ""
    return " ".join(str(result.get(f) or "") for f in ("title", "text"))[:WEB_TEXT_CHARS]


#: BRIEF 825: what `note_curiosity` answers when the question is a doubt about
#: what was heard.
HEARING_REFUSED = ("not noted: a doubt about what you heard is no question to keep; "
                   "if it matters, ask him now, in this reply.")


def _hearing_ground(store: Any, ctx: Any, question: str, why: str, cites: Any,
                    key: str = "", declared: bool = False) -> str:
    """BRIEF 825: `hearing_doubt` when the call says its subject is its own
    hearing (`about_my_hearing`) or the code finds it on the grounds (a
    pass's cites and the quoted stretches; the turn this run answers, a live
    one, is a ground too). "" when it stands. The refusal's row is written. Never
    raises."""
    from mind import hearing

    refs: list[Any] = [cites or ()]
    try:
        if getattr(ctx, "turn_source", None) != INNER_LIFE_SOURCE and getattr(ctx, "run_id", None):
            refs.append(store.query("turns", where={"run_id": str(ctx.run_id), "role": "user"},
                                    limit=1))
        found = hearing.refused_on(store, site=SITE_NOTE_CURIOSITY, text=[question, why],
                                   refs=refs, declared=declared, key=key, writer=WRITER)
    except Exception:  # noqa: BLE001 - a ground that cannot be judged is not refused
        log.warning("note_curiosity: the hearing check failed", exc_info=True)
        return ""
    return found[0] if found is not None else ""


#: The site's name on the refusal row (`mind.fragment.SITE_NOTE_CURIOSITY`).
SITE_NOTE_CURIOSITY = "note_curiosity"

#: BRIEF 957: what a gated write answers when what it rests on does not hold
#: (no rests_on, only your own words, or a row that is not what it says).
OWN_WORD_REFUSED = ("not kept: say what this rests on. Something that happened needs its "
                    "row (tool 12, ledger 88), something he said needs his turn; what "
                    "you only said out loud is not a record and is never stored as fact. "
                    "If it is your guess, give rests_on guess and it is kept as one.")
#: BRIEF 957: the names a fact about the robot itself is filed under.
SELF_WHO = frozenset({"me", "myself", "self", "i", "reachy", "robot", "the robot"})


#: BRIEF 803: what `note_curiosity` answers when the question rests on a turn
#: of his that was cut off: nothing is kept, the reply may ask him now.
FRAGMENT_REFUSED = ("not noted: his words were cut off, so nothing is kept for later; "
                    "if it matters, ask him what he meant now, in this reply.")


def _fragment_ground(store: Any, ctx: Any, cites: Any, key: str = "") -> tuple[int, str] | None:
    """BRIEF 803: the turn of his a `note_curiosity` would rest on, when it was
    cut off or incomplete: the turn this run answers (a live turn, by its
    `run_id`) and every turn a pass's cites name. The refusal's row is
    written (`mind.fragment.refused_on`). None for a whole ground. Never
    raises."""
    from mind import fragment

    refs: list[Any] = [cites or ()]
    try:
        if getattr(ctx, "turn_source", None) != INNER_LIFE_SOURCE and getattr(ctx, "run_id", None):
            refs.append(store.query("turns", where={"run_id": str(ctx.run_id), "role": "user"},
                                    limit=1))
        return fragment.refused_on(store, site=fragment.SITE_NOTE_CURIOSITY, refs=refs,
                                   key=key, writer=WRITER)
    except Exception:  # noqa: BLE001 - a ground that cannot be judged is not refused
        log.warning("note_curiosity: the fragment check failed", exc_info=True)
        return None


def pass_cites(store: Any, run_id: str, kind: str = "", *, note: str = "",
               seen: int | None = None) -> list[dict[str, Any]]:
    """BRIEF 738 (5): A MULL'S CURIOSITY CITES ITS GROUNDS. The pass that
    minted it (`{"table": "run", "id": <run>, "kind": <its trigger>}`: its
    observation is that run's own turn row) and each tool call it made
    before the mint (`{"table": "ledger", "id": <id>, "kind": "tool_call"}`),
    as `pass_source` reads them. Never a turn of his: what the pass was shown
    of his is in its observation, and a turn cited here would read as his
    answer to the camera's readers (`worth.eyes_only`). Never raises.

    BRIEF 741b (2): WHAT RECALL GAVE KEEPS ITS STANDING. A recall call that
    recorded what it returned (`rk.TOOL_CALL_RETURNED`) is cited by those rows
    that share a content word with the item's `note` (`_terms`), each in its
    own standing (`{"table", "id", "standing", "via": <the call>}`), in place
    of the bare call; a turn of his is then cited because recall handed it to
    the pass on the point, not because the pass was shown it. A web call is
    `found` (`"standing": "found", "call": <its tool_calls id>`) only when the
    note shares a content word with its logged result; one that found nothing
    on the point stays a bare cite and no ground. A scene pass's `seen` row
    is cited as the camera's (`"kind": "scene"`)."""
    if not run_id:
        return []
    from .. import row_keys as rk

    out: list[dict[str, Any]] = [{"table": "run", "id": str(run_id), "kind": str(kind or "")}]
    if isinstance(seen, int) and not isinstance(seen, bool):
        out.append({"table": "ledger", "id": int(seen), "kind": "scene"})
    want = _terms(note)
    try:
        calls = _pass_calls(store, str(run_id))
    except Exception:  # noqa: BLE001 - the cites are a note, never the write
        log.warning("note_curiosity: the pass's calls could not be read", exc_info=True)
        return out
    for row in calls:
        body = row["json"]
        tool = str(body.get(rk.TOOL_CALL_NAME) or "")
        bare = {"table": "ledger", "id": int(row["id"]), "kind": "tool_call"}
        returned = body.get(rk.TOOL_CALL_RETURNED)
        if tool == RECALL_TOOL and isinstance(returned, list):
            for ref in returned:
                if not isinstance(ref, Mapping) or not want:
                    continue
                if want & _terms(ref_words(store, ref)):
                    cite = {"table": str(ref.get("table")), "id": ref.get("id"),
                            "standing": str(ref.get("standing") or ""), "via": int(row["id"])}
                    if cite not in out:
                        out.append(cite)
            continue
        if tool in WEB_TOOLS and want:
            logged = logged_call(store, row)
            if logged is not None and want & _terms(logged_words(logged)):
                out.append({**bare, "tool": tool, "standing": "found",
                            "call": int(logged.get("id") or 0)})
                continue
        out.append(bare)
    return out


def fact_line(key: str, *parts: str) -> str:
    """BRIEF 447 (4): a fact line, its key in the form the robot hands back.

    `when · who · [fact.ryan.pref.coffee-not-tea] · text` -- the key sits
    before the words so a line still ends with what the fact says.
    """
    *head, text = parts
    return " · ".join(p for p in (*head, f"[{key}]" if key else "", text) if p)


def curiosity_key(question: str) -> str:
    """`curiosity.<slug>`."""
    return f"curiosity.{slug(question)}"


#: **WHAT SURVIVES A REWRITE OF A `curiosity.<slug>` ROW, AS ONE OWNED SET**
#: (task 258). Three writers rewrite these rows -- this module's
#: `note_curiosity`, `route_effects.note_curiosity`, and
#: `inner_life._resolve_curiosity` -- and the first two build a FRESH payload
#: and carry `first_seen` and `times` across by hand. Every other field on the
#: row is therefore dropped the next time the same question is noted, which
#: was invisible while the only such fields were written by the same two
#: writers.
#:
#: `details` is not: it is written by a THIRD path, accumulates, and is the
#: whole output of 258's research budget. A re-ask of a question the inner
#: life had spent four tool calls on would have silently emptied it, and
#: nothing would have said so -- the pass's own row counts the DETAIL it
#: wrote, not the ones still on the row.
#:
#: So the set is DATA, imported by every writer, rather than a carry-over
#: line each writer has to think to write.
#:
#: **IT HOLDS ONLY THE FIELDS COPIED VERBATIM.** `first_seen` and `times` are
#: NOT in it and that is not an oversight: they are COMPUTED from the old row
#: (`first_seen or last_seen`; `times + 1`), so a tuple that listed them
#: beside `details` would read as "these four are copied" and be wrong about
#: half of itself. A reader checking whether a field survives looks in one
#: place either way -- `_upsert_state` -- and finds the two computed fields
#: above the loop and this set inside it.
#:
#: BRIEF 369 adds the topic's four fields (`mind.topics`): the work on it, its
#: re-derivation and join counts, and its merge pointers. A WONDER that re-notes
#: a worked topic must not reset it to unworked.
CURIOSITY_CARRIED = ("details", "work", "rederived", "joined", "merged_into", "merged")

#: Newest kept. A curiosity the robot keeps learning about is a curiosity
#: worth a bound: the row is read back into a prompt (`brief._hooks_line`),
#: so an unbounded list is an unbounded prompt, and the research budget is
#: ten tool calls an hour against a row that lives for days.
DETAILS_KEPT = 6


#: BRIEF 741b (1): the rows behind the lines one `recall_memory` call renders,
#: `{line: {table, id, standing}}`, set by the tool around its read (and seen
#: by its legs on the worker thread, which runs in a copy of this context).
_RETURNED: contextvars.ContextVar[dict[str, dict[str, Any]] | None] = \
    contextvars.ContextVar("recall_returned", default=None)


def _note_ref(line: str, table: str, ident: Any, standing: str) -> None:
    """BRIEF 741b (1): the row a recall line was rendered from. A no-op off
    the tool (no collector) and for a row with no integer id."""
    got = _RETURNED.get()
    if got is None or not line:
        return
    try:
        ident = int(ident)
    except (TypeError, ValueError):
        return
    got.setdefault(line, {"table": table, "id": ident, "standing": standing})


#: BRIEF 741b (1): a fact's standing words (`pages.STANDINGS`), as recorded.
_FACT_STANDINGS = frozenset({"told", "found", "seen", "heard", "thought"})


def fact_standing(payload: Mapping[str, Any] | None) -> str:
    """BRIEF 741b (1): how a `fact.*` row is known: its own inference is
    `thought`; a recorded standing (seen, heard, found) is that; any other
    fact (his statement) is `told`. PURE."""
    if is_thought(payload):
        return "thought"
    standing = str((payload or {}).get("standing") or "")
    return standing if standing in _FACT_STANDINGS else "told"


def _since_ok(stamp: Any, since: str | None) -> bool:
    """`since` is a DATE and the stamps are ISO; a prefix compare is the test.

    Lexicographic on `YYYY-MM-DD...` is chronological, which is the one
    property that makes this safe without parsing. A row with no readable
    stamp is KEPT when no bound was asked for and DROPPED when one was: an
    unknown date cannot be shown to satisfy a bound, and silently passing it
    would make `since` look like it worked.
    """
    if since is None:
        return True
    text = str(stamp or "")
    return len(text) >= 10 and text[:10] >= since


#: **BRIEF 442: WORDS THAT NAME NO SUBJECT.** The check
#: (`docs/results/442-recall-tool-check.md`) found the fact leg keeping a row
#: when "the", "and", "for" or "was" was a substring of it, so every fact
#: matched every sentence. A small closed list, not a language model: what is
#: left of a query once these go is what it is about.
_NO_SUBJECT = frozenset("""
    the and for was are but not you your with from this that what when where
    which who whom why how have has had his her him she they them their there
    then than been being into onto over under about after before again also
    just like some any all its it's i'm ive me my mine our out off one two did
    does doing done get got let lets say said says see seen saw can could would
    should will yet still very much more most only own same such too now here
    today tonight yesterday morning evening night day days week weeks time
    times thing things something nothing anything everything told tell asked
    look looked
""".split())


def _stem(word: str) -> str:
    """`drinking`, `drinks` and `drink` as one word; nothing cleverer."""
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and not word.endswith("ss") \
                and len(word) - len(suffix) >= 4 - (suffix == "s"):
            return word[: -len(suffix)]
    return word


def _terms(text: str) -> set[str]:
    """The words of `text` that can carry a subject, stemmed.

    **NOT `slug()`.** `slug` cuts at 48 characters and appends a digest, so a
    long query was matched on its first few words and an 8-hex string.
    """
    return {_stem(w) for w in _NOT_SLUG.split(str(text or "").lower())
            if len(w) > 2 and w not in _NO_SUBJECT and not w.isdigit()}


def key_range(prefix: str) -> dict[str, Any]:
    """BRIEF 795: the `state` rows whose key starts with `prefix`, as a RANGE.

    `key LIKE 'fact.%'` is case-insensitive, so it cannot use `state.key`'s
    unique index and plans as a SCAN of the whole table (794: 3.4 ms on
    gx10-1); `key >= 'fact.' AND key < 'fact/'` (the prefix's last character
    plus one) SEARCHes that index and returns the same rows, the keys being
    written lowercase by `slug`."""
    return {"key": {">=": prefix, "<": prefix[:-1] + chr(ord(prefix[-1]) + 1)}}


#: BRIEF 940 (decision 393): the `status` a standing `fact.*` row reads as
#: (`store._EXPR_COLUMNS[("state", "row_status")]`: absent or empty is open).
FACT_STANDING_STATUS = "open"


def standing_facts_where(prefix: str = "fact.") -> dict[str, Any]:
    """BRIEF 940: the `where` of the `fact.*` rows under `prefix` that stand:
    the key range and no withdrawal status, one SEARCH of
    `state_curiosity_status` (`<expr>=? AND key>? AND key<?`). A retracted
    or superseded row is not read; it stays for the off-turn readers (the
    nightly people pass, the console, `forget_fact`'s own aim)."""
    return {**key_range(prefix), "row_status": FACT_STANDING_STATUS}


def _recall_facts(store: Any, query: str, about: str | None,
                  since: str | None, counts: dict[str, int]) -> list[str]:
    """`state` rows under the `fact.` grammar, matched on their own words.

    **`curiosity.` IS NOT READ HERE**, and the prefix is spelled rather than
    inferred from "everything the memory tools write": those keys are built
    from the robot's questions about Ryan and CLAUDE.md counts them by prefix
    and never lists them. A tool that walked the keyed table would have
    returned them.

    **BRIEF 442: MATCHED ON THE FACT'S OWN WORDS AND RANKED.** Before it a row
    was kept when any query word of three letters was a SUBSTRING of its key
    plus its text. The key carries `<who>`, so "ryan" matched every fact about
    him; "the" matched "there"; and the rows came back in store order, oldest
    first, until the tool's ten lines were full -- 564 of the 633 fact lines
    the check's replay returned shared no content word with the query (call
    1761, "Ryan tea mug drinking coffee tea preference", got ten September
    facts and not "Ryan drinks coffee, not tea."). Now:

    * the match is on whole, stemmed words of the FACT TEXT (`_terms`), never
      the key and never a substring;
    * every person's name the facts are filed under (each row's `who`, and
      `about`) is dropped from the query when the query has other words, so a
      fact is found by what it says and not by naming him or the robot; a
      query that is only a name still lists that person's facts;
    * the rows are ranked by how many of the query's words they hold, then
      newest first, so the ten-line cut drops the weakest and the oldest.

    **BRIEF 447: A ROW NOT IN FORCE IS NEVER RETURNED**, even on an exact
    match: retracted, superseded, or past its `valid_until` (`fact_in_force`).
    Each line carries its key (`fact_line`) so forget and replace can be aimed.
    """
    want = _terms(query)
    prefix = f"fact.{slug(about, limit=24)}." if about else "fact."
    rows: list[tuple[str, str, str, str]] = []
    names = _terms(about or "")
    today = _today()
    #: BRIEF 940 (decision 393): the standing rows only, by the status index
    #: (`standing_facts_where`), so the read's cost follows what stands; a
    #: `valid_until` past is still `fact_in_force`'s, below.
    for row in store.query("state", standing_facts_where(prefix)):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("fact") or "")
        when = payload.get("at") or row.get("updated_at")
        if not text or not _since_ok(when, since) or not fact_in_force(payload, today):
            continue
        who = str(payload.get("who") or "")
        names |= _terms(who)
        #: BRIEF 540: a fact he told it in answer to a question names its turn.
        told = str(payload.get("told_in") or "")
        #: BRIEF 597: the robot's own inference says so, in the told slot.
        rows.append((str(when or ""), who, text, str(row.get("key") or ""),
                     standing_mark(payload) or (f"he told me ({told})" if told else ""),
                     row.get("id"), fact_standing(payload)))
    subject = want - names
    scored: list[tuple[int, str, str]] = []
    for when, who, text, key, told, ident, standing in rows:
        score = 0
        if want:
            held = _terms(text) if subject else _terms(f"{who} {text}")
            score = len((subject or want) & held)
            if not score:
                continue
        line = fact_line(key, when[:16], who, told, text)
        _note_ref(line, "state", ident, standing)
        scored.append((score, when, line))
    scored.sort(key=lambda item: item[1], reverse=True)
    scored.sort(key=lambda item: item[0], reverse=True)
    counts["fact"] += len(scored)
    return [line for _, _, line in scored]


def _recall_moments(store: Any, source: str, query: str, since: str | None,
                    counts: dict[str, int]) -> list[str]:
    """LEDGER rows, because that is where `mark_moment` puts them.

    Step 0's second correction to the brief: moments have no `state` row and
    no key grammar. They are `event: mark_moment` in the ledger.

    BRIEF 795: READ BY THE EVENT, EVERY ONE. Before it the leg took the newest
    500 rows of the whole source and kept the moments in Python; the tool's own
    `recall_memory` rows share the source and filled that window, so on
    2026-12-04 it reached 91 of 4,191 marked moments (794 section 6). The
    event is in the `where`, so the read is a SEARCH of `ledger_source_event_id`
    newest first, and no count takes the cap's place: the tool's ten lines are
    the bound.

    BRIEF 943 (c2, decision 393): A MOMENT WHOSE MARKED TURN WAS SUPERSEDED
    FOLLOWS IT OUT. A marked moment is its diary and stands (unfiling it from
    a page says only the page was wrong); the one exception is the run it was
    marked in: when his line of that run was talked past (`turns.superseded_by`,
    the merge's mark, 687), the moment is no line. A query-time join through
    `turns_run`, only over the moments that matched, so nothing is stored and
    nothing is caught up. A moment with no run (the mind's own) stands.
    """
    want = [w for w in slug(query).split("-") if len(w) > 2]
    kept: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    for row in store.query("ledger", {"source": source, "event": MOMENT_EVENT},
                           order="id desc"):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("moment") or "")
        if not text or not _since_ok(payload.get("at"), since):
            continue
        if want and not any(w in text.lower() for w in want):
            continue
        kept.append((row, payload))
    gone = _superseded_runs(store, {str(p.get("run_id") or "") for _, p in kept} - {""})
    out: list[str] = []
    for row, payload in kept:
        if str(payload.get("run_id") or "") in gone:
            continue
        text, when = str(payload.get("moment") or ""), payload.get("at")
        line = " · ".join(p for p in (str(when or "")[:16], text) if p)
        _note_ref(line, "ledger", row.get("id"), "thought")
        out.append(line)
        counts["moment"] += 1
    return out


def _superseded_runs(store: Any, runs: set[str]) -> set[str]:
    """BRIEF 943 (c2): which of `runs` had his line superseded: one read of
    `turns` by `turns_run`, his rows of those runs that carry the mark."""
    if not runs:
        return set()
    rows = store.query("turns", {"run_id": sorted(runs), "role": "user",
                                 "superseded_by": {">": 0}})
    return {str(r.get("run_id") or "") for r in rows}


#: BRIEF 370: where a finished piece lives -- `mind.goals`' completion writes
#: it there, as 354's one-shot `make` did.
MADE_SOURCE = "social"
MADE_EVENT = "mind.made"
#: BRIEF 795: what `mark_moment` writes, the moments leg's event.
MOMENT_EVENT = "mark_moment"


def _recall_made(store: Any, query: str, since: str | None,
                 counts: dict[str, int]) -> list[str]:
    """BRIEF 370: `mind.made` rows, WHOLE: by the goal's id, else by words.

    The text is returned in full, never cut to a line: the point of the read
    is that the robot shares what it made and not something it makes up.

    BRIEF 795: by the event on `ledger_source_event_id`, every one (the newest
    500 `social` rows held 0 of the 2 made things on 2026-12-04).
    """
    want = str(query or "").strip().lower()
    words = [w for w in slug(query).split("-") if len(w) > 2]
    out: list[str] = []
    for row in store.query("ledger", {"source": MADE_SOURCE, "event": MADE_EVENT},
                           order="id desc"):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("text") or "")
        if not text or not _since_ok(row.get("ts"), since):
            continue
        ident = str(payload.get("goal_id") or "").lower()
        hay = f"{payload.get('topic') or ''} {text}".lower()
        if not ((ident and want == ident) or (words and any(w in hay for w in words))):
            continue
        line = " · ".join(p for p in (str(row.get("ts") or "")[:16],
                                      str(payload.get("topic") or ""),
                                      f"(id {payload.get('goal_id')})"
                                      if payload.get("goal_id") else "",
                                      text) if p)
        _note_ref(line, "ledger", row.get("id"), "thought")
        out.append(line)
        counts["made"] += 1
    return out


def _recall_findings(store: Any, query: str, vector: Sequence[float] | None,
                     since: str | None, counts: dict[str, int], *,
                     carried: Sequence[str] = ()) -> list[str]:
    """BRIEF 566: the robot's own findings (`brain.context.findings`): what
    `becoming`'s lookups and the inner life's research on its questions found,
    by FTS and by vector over their own indexes, the retracted left out, one
    line each with its day. Their heading is put on by the caller, once, above
    the first of them that survives the cut. No cap of its own: the tool's
    ten lines (or a page's token budget) is the bound."""
    from ..context import findings

    out: list[str] = []
    for found in findings.search(store, query, vector=vector, k=2 * RECALL_MAX_LINES,
                                 carried=carried):
        if not _since_ok(found.day, since):
            continue
        line = findings.line(found)
        src = str(found.extra.get("source") or found.ref or "")
        _note_ref(line, "ledger", found.row_id, "found" if "http" in src.lower() else "thought")
        out.append(line)
    counts["finding"] = counts.get("finding", 0) + len(out)
    return out


def _recall_feelings(store: Any, query: str, since: str | None,
                     counts: dict[str, int]) -> list[str]:
    """BRIEF 945 (b): its feelings about its own circumstances
    (`mind.circumstance`, one row), by the query's words. Not tastes: recall
    and the mulling are where they are read. `since` keeps a feeling last
    felt on or after it."""
    from mind import circumstance

    out: list[str] = []
    rows = circumstance.load(store)["feelings"]
    by_line = {circumstance.line_of(r): r for r in rows.values() if isinstance(r, Mapping)}
    for line in circumstance.recall(store, query):
        row = by_line.get(line) or {}
        if not _since_ok(row.get("last_at"), since):
            continue
        out.append(line)
        counts["feeling"] = counts.get("feeling", 0) + 1
    return out


def _with_heading(lines: list[str], found: Sequence[str]) -> list[str]:
    """BRIEF 566: the findings' heading, once, above the first finding line."""
    from ..context import findings

    mine = set(found)
    for i, text in enumerate(lines):
        if text in mine:
            return [*lines[:i], findings.HEADING, *lines[i:]]
    return lines


async def _query_vector(ctx: Any, text: str) -> list[float] | None:
    """BRIEF 566: the query's vector for the findings' vector leg, through
    the gateway's `embed` (in process, about 3 ms), or None: no gateway, no
    embedder, no finding index, or past its short deadline -- the FTS leg
    then answers alone."""
    from ..context import findings

    embed = getattr(getattr(ctx, "gateway", None), "embed", None)
    words = str(text or "").strip()
    if embed is None or not words or not findings.available(ctx.store):
        return None
    try:
        vectors = await embed([words], query=True,
                              deadline_s=findings.QUERY_EMBED_DEADLINE_S,
                              priority=findings.PRIORITY_QUERY,
                              tags={"consumer": findings.CONSUMER_QUERY})
    except Exception:  # noqa: BLE001 - the FTS leg answers alone
        log.info("recall_memory: the query was not embedded; findings by words only",
                 exc_info=True)
        return None
    return list(vectors[0]) if vectors else None


def _recall_turns(store: Any, source: str, query: str, session_id: str,
                  counts: dict[str, int], robot_label: str = "") -> list[str]:
    """THIS SESSION's turns, through the automatic leg's own `recall()`.

    The same function, the same scoping, the same exclusions -- so the inner
    life's text cannot reach a conversation through this side door, which is
    the whole reason the brief says to reuse it rather than issue a second
    set of queries. `_line` is the automatic block's renderer, so a
    remembered thing reads the same whether it arrived on its own or was
    asked for.

    No embedder is passed: this runs the LEXICAL legs only. An embedder
    belongs to the gateway and a tool call is not the turn's critical path,
    so spending a vector call here would make a read the model chooses cost
    more than the recall it already got for free.
    """
    from ..context import recall as recall_mod

    if not session_id:
        return []
    #: **`min_chars` IS OVERRIDDEN AND THIS IS THE ONE PARAMETER THAT HAD TO
    #: BE.** `recall()`'s default floor is 24 CHARACTERS, and its subject is
    #: "is this UTTERANCE worth a recall" -- it exists so that "yeah" and
    #: "ok" do not spend a vector leg on the turn's critical path. A
    #: deliberate search term is almost never 24 characters: "hall light" is
    #: ten, "his sister" is ten. Left at the default, this leg answers
    #: `reason: short` and returns nothing for most purposeful searches, and
    #: the model reads `found: 0` as "nothing was ever said".
    #:
    #: Found by driving the leg rather than by reading it: the first version
    #: of this function passed no `min_chars`, and its test came back with an
    #: empty string. The floor's subject is not this caller's question, which
    #: is the whole of why overriding it is right and not a loosening.
    #: BRIEF 533: `robot_label` so a conversation line names the robot as the
    #: history does; `_line` below then gives the automatic block's own line.
    result = recall_mod.recall(
        store, query, session_id=session_id,
        min_chars=RECALL_MIN_QUERY_CHARS, robot_label=robot_label)
    out = []
    for hit in getattr(result, "hits", ()):
        #: **THIS FAMILY'S OWN LEDGER ROWS ARE NOT CONVERSATION, AND TWO
        #: THINGS GO WRONG IF THEY COME BACK.** Found by driving the leg
        #: against a store whose only row was a `note_curiosity`:
        #:
        #: 1. The line renders as `ledger/memory · note_curiosity` -- the
        #:    event name and nothing else, because the row carries no
        #:    utterance. A hit with no content is worse than no hit: it
        #:    spends one of the ten and tells the model nothing.
        #: 2. **The tool's own row is indexed too**, so every search would
        #:    match its own past searches and the family would slowly fill
        #:    its answers with its own bookkeeping.
        #:
        #: The facts and moments legs read these rows properly, by their own
        #: grammar, and render what is IN them. Dropping them here is not
        #: hiding a memory; it is declining to return the filing card
        #: instead of the memory.
        if str(getattr(hit, "source_table", "") or "") == "ledger" \
                and str(getattr(hit, "source", "") or "") == source:
            continue
        line = recall_mod._line(hit)
        _note_ref(line, str(getattr(hit, "source_table", "") or ""),
                  getattr(hit, "source_id", None), _hit_standing(hit))
        out.append(line)
        counts["conversation"] += 1
        if len(out) >= RECALL_MAX_LINES:
            break
    return out


def _hit_standing(hit: Any) -> str:
    """BRIEF 741b (1): a recall hit's standing, as `telling.knows` reads it:
    his turn `told`, room speech `overheard`, the robot's reply `said`, the
    camera's row `seen`, anything else its own `thought`. Never raises."""
    from mind.common import is_his_words

    table = str(getattr(hit, "source_table", "") or "")
    if table == "turns":
        role = str(getattr(hit, "role", "") or "")
        source = getattr(hit, "source", None)
        if is_his_words({"role": role, "source": source}):
            return "told"
        if source == "overheard":
            return "overheard"
        return "said" if role == "assistant" else "thought"
    return "seen" if str(getattr(hit, "source", "") or "") == "perception" else "thought"


#: BRIEF 715 (7): the most of his own words the his-words leg returns.
HIS_WORDS_LINES = 5


def _recall_his_words(store: Any, query: str, counts: dict[str, int]) -> list[str]:
    """**BRIEF 715 (7): HIS WORDS, ON THE LIVE SESSION, ALL DAYS, BY THE
    TRANSCRIPT'S VARIANTS.** The conversation leg is scoped to the CALLER's
    session by rule, so the inner voice (`reachy-iv`) searching whether he
    said a thing searched only its own private turns: on 11-30 it concluded
    "the transcript has no line where he asked that" of "It's a John Funk."
    (turn 43668, 11-26) and of "Meet yourself a robot." (36942, 11-21), then
    told him both were its own. This leg reads his words alone
    (`mind.recount.his_rows`: `is_his_words` on the live session, never
    another session's) and matches the query by `recount`'s skeletons, so
    "Jon Funk" finds "John Funk". A miss here is the tool's empty note: not
    found, never "he did not say it" (`recount.NOT_FOUND_WORDS`)."""
    from mind import recount

    words = str(query or "").strip()
    if not words:
        return []
    claim = recount.Claim(recount.HIS, words, words)
    out = []
    for row in recount.search(store, claim, limit=HIS_WORDS_LINES):
        stamp = str(row.get("ts") or "")[:16].replace("T", " ")
        line = (f"[his words, {stamp}Z, turn {row.get('id')}] Ryan said: "
                f"\"{str(row.get('text') or '').strip()[:300]}\"")
        _note_ref(line, "turns", row.get("id"), "told")
        out.append(line)
        counts["conversation"] += 1
    return out


def _week_span(week: str) -> tuple[str, str] | None:
    """`YYYY-Www` to the Monday and the Sunday it covers, both inclusive.

    DERIVED, never a table and never a literal: `date.fromisocalendar` is the
    inverse of the `isocalendar()` that `mind.episodic._iso_week` used to make
    the key, so the two cannot drift and a week at a year boundary is right
    without a special case.
    """
    match = _WEEK.match(str(week or ""))
    if match is None:
        return None
    try:
        monday = _dt.date.fromisocalendar(int(match.group(1)), int(match.group(2)), 1)
    except ValueError:
        return None
    return monday.isoformat(), (monday + _dt.timedelta(days=6)).isoformat()


def _in_range(kind: str, key: str, since: str | None, until: str | None) -> bool:
    """317's range rule: a DAY by its date, a WEEK by the span it covers.

    Both bounds are inclusive. A week is kept when its seven days OVERLAP the
    range -- asking for the three days in the middle of a week is asking about
    that week -- where a day is kept only when the day itself is inside it.

    A key that cannot be read as a date or a week is DROPPED when a bound is
    asked for, which is `_since_ok`'s rule one level up: a bound nothing can
    be shown to satisfy must exclude.
    """
    if since is None and until is None:
        return True
    if kind == "week":
        span = _week_span(key)
        if span is None:
            return False
        start, end = span
        return (until is None or start <= until) and (since is None or end >= since)
    if not _DATE.match(str(key or "")):
        return False
    return (since is None or key >= since) and (until is None or key <= until)


#: `episodic.recall`'s four levels mapped onto this tool's two kinds, in ONE
#: place. `vivid` is a day the archive kept verbatim past the 21-day prune, so
#: it is a `day` and not a third thing a caller has to know about; `thread` is
#: the storyline layer, which has no date and reaches a caller through `any`
#: alone (brief 317: "threads ride `any`").
_STORY_LEVELS = {"day": "day", "vivid": "day", "chapter": "week", "thread": "thread"}


def _recall_episodes(store: Any, kind: str, query: str, since: str | None,
                     until: str | None, counts: dict[str, int]) -> list[str]:
    """BRIEF 317: the autobiography, through `episodic.recall`.

    **THE SEARCH IS `episodic.recall`'s AND NOT A SECOND ONE.** That function
    is `mind-faculties.md` s6's "PRIMARY autobiographical recall path" and it
    had no caller at all before this; issuing our own keyword scan here would
    have left it with none, and two searches over one autobiography is two
    places for a day to become unfindable.

    **WHAT IT CANNOT DO IS LIST.** `episodic.recall("")` is empty by
    construction -- no terms, no prefix, no overlap -- so a RANGE WITH NO TERM
    ("what were the days of that week") cannot go through it. That arm reads
    the two state rows directly and sorts newest first. Both arms render from
    the SAME rows, so a day reads identically whether it was searched for or
    listed.

    **AND ITS CONTRACT WAS NEVER EXERCISED BEFORE TODAY.** Driven here on a
    seeded store, `episodic.recall` searches a live L1 day's SUMMARY AND ITS
    BEATS but an archived vivid day's summary ONLY (`episodic.py`, the
    `consider("vivid", ...)` call passes no beats) -- so a day's beats stop
    being findable on the night it is archived, which is the night it was kept
    for being vivid. Reported with brief 317 rather than fixed here: the
    never-called-function sweep is brief 320's and this leg wires what the
    function DOES.
    """
    from mind import episodic

    want = ("day", "week") if kind == "any" else (kind,)
    rows: dict[tuple[str, str], str] = {}
    state = episodic.load(store)
    archive = episodic.load_archive(store)
    if "day" in want:
        for episode in (*(state.get("episodes") or ()),
                        *(archive.get("vivid_days") or ())):
            rows.setdefault(("day", str(episode.get("date"))),
                            str(episode.get("summary") or ""))
    if "week" in want:
        for chapter in archive.get("chapters") or ():
            rows.setdefault(("week", str(chapter.get("week"))), " · ".join(
                p for p in (str(chapter.get("title") or ""),
                            str(chapter.get("summary") or "")) if p))
    if kind == "any":
        for key, thread in (state.get("threads") or {}).items():
            if isinstance(thread, Mapping):
                rows.setdefault(("thread", str(key)), " · ".join(
                    p for p in (str(thread.get("title") or ""),
                                str(thread.get("summary") or "")) if p))

    if query:
        order = [key for key in
                 ((_STORY_LEVELS.get(str(hit.get("kind"))), str(hit.get("key")))
                  for hit in episodic.recall(store, query, limit=STORY_TOP))
                 if key in rows]
    else:
        #: Newest first, and `sorted` on the key is chronological for both
        #: shapes: `YYYY-MM-DD` and `YYYY-Www` are both fixed-width and
        #: zero-padded, which is the whole reason `_iso_week` pads.
        order = sorted(rows, key=lambda key: key[1], reverse=True)

    out: list[str] = []
    for key in order:
        level, name = key
        if not _in_range(level, name, since, until):
            continue
        line = " · ".join(p for p in (name, rows[key]) if p)
        #: 403: a line under `any` is a pointer, and it says how to follow it.
        if level in STORY_KINDS:
            line += f" (ask kind={level} for {name})"
        out.append(line)
        counts[level] += 1
        if len(out) >= RECALL_MAX_LINES:
            break
    return out


def _robot_day(word: str, today: _dt.date) -> tuple[str, str] | None:
    """BRIEF 406: `today`, `yesterday`, `the day before yesterday`,
    `N days ago`, `this week`, `last week` as the span each names, or None.

    `today` is the ROBOT's day, never the calendar's: at 03:30 the robot is
    still in the day before, so "yesterday" is two calendar days back.
    """
    if word in _DAYS_BACK:
        day = (today - _dt.timedelta(days=_DAYS_BACK[word])).isoformat()
        return day, day
    if word in _WEEKS_BACK:
        monday = today - _dt.timedelta(days=today.weekday() + 7 * _WEEKS_BACK[word])
        return monday.isoformat(), (monday + _dt.timedelta(days=6)).isoformat()
    match = _N_DAYS_AGO.match(word)
    if match is None:
        return None
    n = match.group(1)
    back = (1 if n == "a" else _NUMBER_WORDS.index(n) + 1 if n in _NUMBER_WORDS
            else int(n))
    day = (today - _dt.timedelta(days=back)).isoformat()
    return day, day


def _direct_span(query: str, today: _dt.date) -> tuple[str, str] | None:
    """BRIEF 403: a query that NAMES a day or a week, as the span it names.

    A date is that day; `YYYY-Www` is its Monday to its Sunday; a weekday
    ("Tuesday", "last tuesday") is the most recent such day strictly before
    `today`; and since 406 the robot's own words for days (`_robot_day`).
    `today` is the robot's day (`service_day`, 04:00 to 04:00). Anything else
    is a search term and answers None.
    """
    text = str(query or "").strip()
    word = re.sub(r"\s+", " ", text.lower().rstrip("?.!")).strip()
    if word.startswith("on "):
        word = word[3:]
    relative = _robot_day(word, today)
    if relative is not None:
        return relative
    if _DATE.match(text):
        try:
            _dt.date.fromisoformat(text)
        except ValueError:
            return None
        return text, text
    week = _week_span(text.upper())
    if week is not None:
        return week
    match = _WEEKDAY.match(text.lower())
    if match is None:
        return None
    back = (today.weekday() - _WEEKDAYS.index(match.group(1))) % 7 or 7
    day = (today - _dt.timedelta(days=back)).isoformat()
    return day, day


def _collapsed(beats: Sequence[Any]) -> list[str]:
    """The beats in order, a repeated one shown once with its count.

    The live 2026-11-06 carried 56 beats of which 46 were two doze marks;
    whole is every distinct thing that happened, not 23 copies of one.
    """
    seen: dict[str, int] = {}
    for beat in beats:
        text = str(beat)
        seen[text] = seen.get(text, 0) + 1
    return [f"{text} (x{n})" if n > 1 else text for text, n in seen.items()]


def _render_day(date: str, episode: Mapping[str, Any]) -> str:
    """One day WHOLE: date and summary, the beats, the digest's notes."""
    lines = [" · ".join(p for p in (date, str(episode.get("summary") or "")) if p)]
    lines += [f"- {beat}" for beat in _collapsed(episode.get("beats") or ())]
    notes = str(episode.get("digest_text") or "").strip()
    if notes:
        lines.append(notes)
    return "\n".join(lines)


def _span_end(level: str, name: str) -> str:
    """The last day a key covers: a date is itself, a week its Sunday."""
    if level == "week":
        span = _week_span(name)
        return span[1] if span else ""
    return name


def _recall_story_whole(store: Any, kind: str, query: str, since: str | None,
                        until: str | None, counts: dict[str, int], *,
                        budget: int) -> tuple[list[str], int, int]:
    """BRIEF 403 (1): the days and weeks asked for, WHOLE, under a budget.

    Answers `(entries, cut_days, cut_weeks)`. No line cap: a term search keeps
    `episodic.recall`'s ranking (its own top `STORY_TOP`), a range lists every
    day in it newest first -- under `week`, every chapter that overlaps it
    and the days inside -- and each entry is a whole day (`_render_day`) or a
    whole chapter. Entries are kept in order until the next would pass
    `budget` tokens; the first is always kept, and the rest are counted, never
    silently dropped.
    """
    from mind import episodic

    from ..context.blocks import approx_tokens

    state = episodic.load(store)
    archive = episodic.load_archive(store)
    days: dict[str, Mapping[str, Any]] = {}
    for episode in (*(state.get("episodes") or ()),
                    *(archive.get("vivid_days") or ())):
        days.setdefault(str(episode.get("date")), episode)
    weeks: dict[str, Mapping[str, Any]] = {}
    for chapter in archive.get("chapters") or ():
        weeks.setdefault(str(chapter.get("week")), chapter)

    if query:
        want = {"day": ("day",), "week": ("week",)}.get(kind, ("day", "week"))
        order: list[tuple[str, str]] = []
        for hit in episodic.recall(store, query, limit=STORY_TOP):
            key = (_STORY_LEVELS.get(str(hit.get("kind"))) or "", str(hit.get("key")))
            if key[0] in want and key not in order:
                order.append(key)
    else:
        want = ("day",) if kind == "day" else ("day", "week")
        order = [("day", d) for d in days] if "day" in want else []
        order += [("week", w) for w in weeks] if "week" in want else []
        #: Newest first by the last day each covers; a chapter sorts ahead of
        #: its own Sunday, so it heads the days it is made of.
        order.sort(key=lambda k: (_span_end(*k), k[0] == "week"), reverse=True)

    entries: list[tuple[str, str]] = []
    for level, name in order:
        if level == "day" and name in days and _in_range("day", name, since, until):
            entries.append((level, _render_day(name, days[name])))
        elif level == "week" and name in weeks and _in_range("week", name, since, until):
            chapter = weeks[name]
            entries.append((level, " · ".join(
                p for p in (name, str(chapter.get("title") or ""),
                            str(chapter.get("summary") or "")) if p)))

    out: list[str] = []
    used = 0
    for level, text in entries:
        cost = approx_tokens(text)
        if out and used + cost > budget:
            break
        out.append(text)
        used += cost
        counts[level] += 1
    left = entries[len(out):]
    return (out, sum(1 for lv, _ in left if lv == "day"),
            sum(1 for lv, _ in left if lv == "week"))


def _day_window(since: str | None, until: str | None) -> tuple[float, float]:
    """BRIEF 446 (6): the robot-days `since`..`until` as one epoch window.

    Each day is `[04:00, 04:00)` local (`mind.daynotes.note_day_bounds`, the
    day note's own selection), so a fact stamped 03:30 belongs to the day
    before. A missing bound is open on that side.
    """
    from mind.daynotes import note_day_bounds

    start = note_day_bounds(since)[0] if since else float("-inf")
    end = note_day_bounds(until)[1] if until else float("inf")
    return start, end


def _recall_day_stamped(store: Any, source: str, since: str | None,
                        until: str | None, counts: dict[str, int]) -> list[str]:
    """BRIEF 446 (6), decision 168: what was remembered IN the asked days.

    "I think a search for the day should also return facts remembered on that
    day." The facts, then the moments, then the things made whose own stamp
    falls inside `_day_window`, each line labelled by its kind and dated by
    the same stamp the other legs show (a fact's `at`, else its row's
    `updated_at`; a moment's `at`; a made row's `ts`). Newest first within a
    kind. No word filter: the date is the lookup.
    """
    from mind.common import epoch

    start, end = _day_window(since, until)

    def inside(stamp: Any) -> bool:
        at = epoch(stamp)
        return at is not None and start <= at < end

    facts: list[tuple[str, str]] = []
    today = _today()
    for row in store.query("state", key_range("fact.")):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("fact") or "")
        when = str(payload.get("at") or row.get("updated_at") or "")
        #: BRIEF 447: a fact not in force is not what that day remembered.
        if text and inside(when) and fact_in_force(payload, today):
            facts.append((when, fact_line(str(row.get("key") or ""), "fact", when[:16],
                                          str(payload.get("who") or ""),
                                          standing_mark(payload), text)))
    moments: list[tuple[str, str]] = []
    #: BRIEF 795: each kind by its event, every row (the 500 cap is gone).
    for row in store.query("ledger", {"source": source, "event": MOMENT_EVENT},
                           order="id desc"):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("moment") or "")
        when = str(payload.get("at") or "")
        if text and inside(when):
            moments.append((when, f"moment · {when[:16]} · {text}"))
    made: list[tuple[str, str]] = []
    for row in store.query("ledger", {"source": MADE_SOURCE, "event": MADE_EVENT},
                           order="id desc"):
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        text = str(payload.get("text") or "")
        when = str(row.get("ts") or "")
        if text and inside(when):
            made.append((when, " · ".join(p for p in (
                "made", when[:16], str(payload.get("topic") or ""),
                f"(id {payload.get('goal_id')})" if payload.get("goal_id") else "",
                text) if p)))
    out: list[str] = []
    for name, rows in (("fact", facts), ("moment", moments), ("made", made)):
        rows.sort(key=lambda r: r[0], reverse=True)
        counts[name] += len(rows)
        out += [line for _, line in rows]
    return out


def _now() -> str:
    """The store's timestamp shape: UTC ISO 8601 with milliseconds."""
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


#: BRIEF 446 (5): what each kind is called in the sentence for a miss.
EMPTY_KIND_NAMES = {"fact": "facts", "moment": "moments",
                    "conversation": "lines of this conversation",
                    "day": "day notes", "week": "week notes",
                    "made": "things you made", "any": "memories"}


def story_notes(store: Any, kind: str, since: str | None,
                until: str | None) -> tuple[int, str | None]:
    """BRIEF 446 (5): `(notes in the span, the first day note's date)`.

    Read from `mind.episodic` -- the live L1 `episodes` of `mind.episodic` and
    the archived `vivid_days` and `chapters` of `mind.episodic_archive` -- ONCE
    per call, and only for a miss. `kind` "day" counts days, "week" counts
    chapters, anything else counts both.
    """
    from mind import episodic

    state = episodic.load(store)
    archive = episodic.load_archive(store)
    days = {str(e.get("date")) for e in (*(state.get("episodes") or ()),
                                         *(archive.get("vivid_days") or ()))
            if _DATE.match(str(e.get("date") or ""))}
    weeks = {str(c.get("week")) for c in archive.get("chapters") or ()}
    held = 0
    if kind != "week":
        held += sum(1 for d in days if _in_range("day", d, since, until))
    if kind != "day":
        held += sum(1 for w in weeks if _in_range("week", w, since, until))
    return held, (min(days) if days else None)


def _span_words(since: str | None, until: str | None) -> str:
    """The asked span in words, as the sentences for a miss name it."""
    if since and until:
        return f"for {since}" if since == until else f"from {since} to {until}"
    if since:
        return f"since {since}"
    if until:
        return f"up to {until}"
    return "across all time"


def empty_note(*, query: str, about: str, kind: str, since: str | None,
               until: str | None, held: int = 0,
               first_day: str | None = None) -> str:
    """BRIEF 445 (6), 446 (5): the sentence for a recall that found nothing.

    It names the KIND searched, the SPAN and the SUBJECT, so an honest empty
    cannot be read as a broken tool (2026-11-12 02:17Z: the robot read two as
    "date lookups are broken"). For the days and weeks it says which of the
    two misses it was: notes held in the span that the words did not match
    (`held`), or a span before the first day note (`first_day`).
    """
    subject = " and ".join(p for p in (f"'{query}'" if query else "",
                                       f"about {about}" if about else "") if p)
    span = _span_words(since, until)
    what = EMPTY_KIND_NAMES.get(kind, f"{kind} memories")
    if held:
        return (f"{held} of your {what} {'is' if held == 1 else 'are'} held {span}, "
                f"but none matched {subject or 'the search'}. Ask with the date "
                "alone (since and until, no query) to read them whole.")
    end = until or since
    if kind in STORY_KINDS and first_day and end and end < first_day:
        return (f"No {what} exist {span}; your day notes begin {first_day}. "
                "That is before anything was written down, not a fault.")
    #: BRIEF 715 (7): a miss is "I can't find it", never "it was not said".
    return (f"No {what} found for {subject or 'anything'} {span}. The store "
            f"holds nothing for that ({what} searched, and his own words on the "
            "live session, all days); that is a miss in what was recorded, not a "
            "fact that it never happened -- say you can't find it, never that he "
            "did not say it.")


def _answered(store: Any, question: str) -> tuple[str, str, str] | None:
    """BRIEF 638 (4): the answered question that covers `question`, his
    answer and (BRIEF 879 (a)) the stored question itself, or None."""
    from mind import curiosity

    key = curiosity.answered(store, question)
    if not key:
        return None
    try:
        got = store.get("state", key)
    except Exception:  # noqa: BLE001 - the key alone still refuses the note
        got = None
    row = got.get("json") if isinstance(got, Mapping) else None
    answer = str((row or {}).get("answer") or "") if isinstance(row, Mapping) else ""
    asked = str((row or {}).get("question") or "") if isinstance(row, Mapping) else ""
    return key, answer[:300], asked[:300]


def _rearm_near(store: Any, question: str, key: str) -> str | None:
    """BRIEF 445 (7): the open row `question` near-duplicates, re-armed, or None."""
    from mind import curiosity

    at = time.time()
    near = curiosity.near_open(store, question, now=at, exclude=(key,))
    if near is None:
        return None
    if not curiosity.rearm(store, near[0], now=at, origin="note_curiosity",
                           writer=WRITER, score=near[1]):
        return None
    return near[0]


# --------------------------------------------------------------------------
# topic pages (topics-design-draft 3.2 route 2): filed by the writer
# --------------------------------------------------------------------------


def _file_fact_on_its_page(store: Any, key: str, payload: Mapping[str, Any],
                           turn_source: str | None) -> None:
    """Called on the write's own worker thread, right after the write, so a
    fact is on its page before the tool returns. `pages.file_written` never
    raises; this guard is for the import."""
    try:
        from mind import pages as mind_pages

        if not mind_pages.file_fact(store, key, payload, now=time.time(),
                                    turn_source=turn_source):
            _kick_meaning()
    except Exception:  # noqa: BLE001 - filing never costs the write
        log.warning("%s was not filed to a page", key, exc_info=True)


def _kick_meaning() -> None:
    """BRIEF 864: a row its writer did not file (deferred to its meaning, or
    no page yet) is judged by the day's job now, not at night."""
    from ..context import page_reads

    page_reads.kick()


def _file_question_on_its_page(store: Any, key: str, payload: Mapping[str, Any]) -> None:
    try:
        from mind import pages as mind_pages

        if not mind_pages.file_question(store, key, payload, now=time.time()):
            _kick_meaning()
    except Exception:  # noqa: BLE001
        log.warning("%s was not filed to a page", key, exc_info=True)


# --------------------------------------------------------------------------
# topic pages (topics-design-draft 3.7): `about` naming a page
# --------------------------------------------------------------------------

#: The levels `recall_memory(about=, depth=)` answers with. `rows` is the
#: ground: the member rows themselves, each by its own existing line.
PAGE_DEPTH_CARD = "card"
PAGE_DEPTH_HISTORY = "history"
PAGE_DEPTH_ROWS = "rows"
#: The enum the tool boundary checks `depth` against (`_enum`).
PAGE_DEPTHS = (PAGE_DEPTH_CARD, PAGE_DEPTH_HISTORY, PAGE_DEPTH_ROWS)
PAGE_NO_CARD_NOTE = ("the card for this page is not written yet (it is written at "
                     "night); these are its rows.")
#: How many versions a `since` read lists, newest first.
PAGE_CHANGES_MAX = 12
#: BRIEF 669: how many of his subjects' cards answer `about=<him>` before his
#: own page has a card.
HIS_SUBJECT_CARDS = 5


def his_subject_cards(store: Any, query: str) -> list[str]:
    """BRIEF 669: the gists of the pages that are his life (subject pages with
    a card, not forgotten, not merged), ranked by how many of `query`'s words
    each holds, else by strength; at most `HIS_SUBJECT_CARDS`. Pure read.
    BRIEF 941: off the pages' INDEX rows (`pages.standing_index`: the card
    line, the name, the summary), never the page rows with their history."""
    from mind import interests as mind_interests
    from mind import pages as mind_pages

    want = _terms(query)
    scored: list[tuple[int, float, str]] = []
    for row in mind_pages.standing_index(store):
        gist = str(row.get("card") or "")
        if row.get("kind") != mind_interests.KIND_SUBJECT or not gist:
            continue
        score = len(want & _terms(f"{row.get('name')} {gist} {row.get('summary')}"))
        if want and not score:
            continue
        scored.append((score, float(row.get("charge") or 0.0), gist))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [gist for _, _, gist in scored[:HIS_SUBJECT_CARDS]]


def recall_page_card(store: Any, page: Mapping[str, Any], *, since: str | None
                     ) -> list[str]:
    """The `card` level: the card's own stored lines (`page_cards.render_card`),
    never recomposed here. With `since`, what changed about it from that date
    on follows, read back from the `page.revised` rows."""
    from mind import page_cards

    #: 3.7: "the card, then Related: as a named list (name, reason, gist)":
    #: the kept links not quiet, strongest first, at most three (548; the
    #: list `page_links.refresh_related` keeps on the row at night).
    lines = page_cards.render_card(page)
    lines += [f"Related: {r.get('name')} ({r.get('why')}): {r.get('gist')}"
              for r in (page.get("related") or ()) if isinstance(r, Mapping)]
    if since:
        for version in page_cards.versions(store, str(page.get("id")),
                                           since=since)[:PAGE_CHANGES_MAX]:
            when = str(version.get("ts") or "")[:10]
            diff = version.get("changes") if isinstance(version.get("changes"), Mapping) else {}
            for name, value in diff.items():
                if isinstance(value, list):
                    what = name.replace("_", " ")
                    lines += [f"Changed {when} ({what}): {text}" for text in value]
                elif isinstance(value, Mapping):
                    lines.append(f"Changed {when} ({name}): was \"{value.get('was')}\"")
    return lines
PAGE_FORGOTTEN_NOTE = "nothing is kept about that: it was forgotten on request."
PAGE_CANDIDATE_MARK = "candidate, not yet kept"


def page_member_line(store: Any, member: Mapping[str, Any],
                     today: _dt.date | None = None) -> tuple[str, str]:
    """One member of a page as `(when, line)`, rendered by its OWN existing
    line (`fact_line`, `residents.note_for_key`, `goals.finding_note`), its
    standing first. ("", "") when the row is gone or not in force: a
    retracted fact is never listed, whatever the page row still holds."""
    from mind import pages as mind_pages

    ref = str(member.get("ref") or "")
    standing = str(member.get("standing") or "")
    if str(member.get("held") or "") == mind_pages.HELD_CANDIDATE:
        standing = f"{standing} ({PAGE_CANDIDATE_MARK})"
    #: THE ONE RESOLVER (`pages.member_text`); the day is the robot's.
    when, text = mind_pages.member_text(store, member,
                                        day=(today or _today()).isoformat())
    if not text:
        return "", ""
    if str(member.get("kind") or "") == mind_pages.K_FACT:
        who = ref.split(".")[1] if ref.count(".") >= 3 else ""
        row = store.get("state", ref)
        payload = row.get("json") if isinstance(row, Mapping) else None
        if isinstance(payload, Mapping):
            who = str(payload.get("who") or who)
        line = fact_line(ref, standing, when[:16], who, text)
        #: BRIEF 741b (1): a page read names its members' rows too.
        _note_ref(line, "state", (row or {}).get("id"),
                  fact_standing(payload) if isinstance(payload, Mapping) else "thought")
        return when, line
    line = " · ".join(p for p in (standing, when[:16], text) if p)
    kind = str(member.get("kind") or "")
    if kind in (mind_pages.K_TURN, mind_pages.K_MOMENT) and ref[1:].isdigit():
        held = str(member.get("standing") or "")
        _note_ref(line, "turns" if kind == mind_pages.K_TURN else "ledger", ref[1:],
                  "overheard" if held == "heard" else (held or "thought"))
    return when, line


def recall_page_rows(store: Any, page: Mapping[str, Any], *, since: str | None,
                     budget: int, today: _dt.date | None = None
                     ) -> tuple[list[str], dict[str, int], int]:
    """The `rows` level of a page: every member by its own line, the kept
    rows by kind and then the candidates, newest first inside a kind, inside
    `budget` tokens. Returns `(lines, counts by kind, how many the budget
    left out)`."""
    from mind import pages as mind_pages

    from ..context.blocks import approx_tokens

    order = {k: i for i, k in enumerate(mind_pages.KINDS)}
    rendered: list[tuple[int, int, str, str, str]] = []
    for member in mind_pages.members(page):
        when, line = page_member_line(store, member, today)
        if not line or not _since_ok(when, since):
            continue
        candidate = str(member.get("held") or "") == mind_pages.HELD_CANDIDATE
        rendered.append((int(candidate), order.get(str(member.get("kind")), len(order)),
                         when, str(member.get("kind") or ""), line))
    rendered.sort(key=lambda r: r[2], reverse=True)
    rendered.sort(key=lambda r: (r[0], r[1]))
    lines: list[str] = []
    counts: dict[str, int] = {}
    spent = cut = 0
    for _, _, _, kind, line in rendered:
        cost = approx_tokens(line)
        if spent + cost > budget:
            cut += 1
            continue
        spent += cost
        lines.append(line)
        counts[kind] = counts.get(kind, 0) + 1
    return lines, counts, cut


def _text(arguments: Mapping[str, Any], name: str, *, required: bool = True) -> str:
    value = arguments.get(name)
    if value is None:
        if required:
            raise SchemaError(f"{name} is required; call again and give {name}")
        return ""
    if not isinstance(value, str):
        raise SchemaError(f"{name} must be a string, not {type(value).__name__}; "
                          f"give {name} as text")
    stripped = value.strip()
    if required and not stripped:
        raise SchemaError(f"{name} is required; call again and give {name}")
    return stripped[:MAX_TEXT]


def _enum(arguments: Mapping[str, Any], name: str, choices: Sequence[str], default: str) -> str:
    value = arguments.get(name)
    if value is None or value == "":
        return default
    if not isinstance(value, str) or value not in choices:
        raise SchemaError(f"{name} must be one of {', '.join(choices)}; give one of those")
    return value


def _bool(arguments: Mapping[str, Any], name: str, default: bool = False) -> bool:
    value = arguments.get(name)
    if value is None:
        return default
    if not isinstance(value, bool):
        raise SchemaError(f"{name} must be true or false; give one of the two")
    return value


def _date(arguments: Mapping[str, Any], name: str) -> str | None:
    value = arguments.get(name)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _DATE.match(value):
        raise SchemaError(f"{name} must be a date as YYYY-MM-DD; give it that way")
    try:
        _dt.date.fromisoformat(value)
    except ValueError as exc:
        raise SchemaError(f"{name} is not a real date ({exc}); give a real one") from exc
    return value


def _unknown(arguments: Mapping[str, Any], allowed: Sequence[str]) -> None:
    """`additionalProperties: false`, enforced rather than merely declared.

    vLLM's tool-call parser does not validate arguments against the schema
    (`bench/12/partB/02-finish-reason-tool-calls-probe.txt` is the extreme
    case: it reported a call to a tool that was never offered), so a field the
    schema forbids arrives here as a plain dict key. Telling the model which
    key it invented is the fastest way for it to fix the call.

    **320 MOVED THE GATE TO `ToolRegistry.execute`** -- this family and
    `enrol_face` were the only two of five surfaces that enforced the closed
    schema they all declare, so nineteen tools took an undeclared key and
    dropped it. This stays, because the executor is called directly by its own
    arms and by `brain/turn/engine.py`'s enrolment path, and it now formats
    from `registry.UNKNOWN_ARGUMENT` so the model never reads two wordings for
    one refusal.
    """
    message = unknown_arguments(arguments, {"properties": dict.fromkeys(allowed),
                                            "additionalProperties": False})
    if message:
        raise SchemaError(message)


# --------------------------------------------------------------------------
# the store writes
# --------------------------------------------------------------------------


def _append_ledger(store: Any, source: str, payload: Mapping[str, Any]) -> int:
    return int(store.append("ledger", {"source": source, "json": dict(payload)}, writer=WRITER))


def _upsert_state(store: Any, key: str, payload: dict[str, Any],
                  *, carry: Sequence[str] = ()) -> dict[str, Any]:
    """Write `state[key]`, preserving `first_seen` and counting restatements.

    `carry` names fields copied VERBATIM off the existing row when the new
    payload does not set them -- `CURIOSITY_CARRIED` at the curiosity call
    sites (task 258). A field absent from the old row is not written, so a
    carry list is never a source of null keys.
    """
    existing: Mapping[str, Any] = {}
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a read that fails must not lose the write
        log.warning("state %s could not be read before the write", key, exc_info=True)
        row = None
    if row is not None and isinstance(row.get("json"), Mapping):
        existing = row["json"]
    payload["first_seen"] = existing.get("first_seen") or payload["last_seen"]
    payload["times"] = int(existing.get("times") or 0) + 1
    for name in carry:
        if name not in payload and name in existing:
            payload[name] = existing[name]
    store.set("state", key, {"json": payload}, writer=WRITER)
    return payload


def _fact_key_argument(store: Any, key: str, name: str) -> Mapping[str, Any]:
    """BRIEF 447: the in-force row under `key`, or a `SchemaError` naming why not.

    A key outside the `fact.` grammar, a key with no row, and a row already
    retracted or superseded are each refused, so a withdrawal cannot land on
    a curiosity, a typo, or a fact already taken back.
    """
    if not is_fact_key(key):
        raise SchemaError(f"{name} {key!r} is not a fact key; a key looks like "
                          "fact.<who>.<kind>.<words>; recall it and use the key shown")
    row = store.get("state", key)
    payload = row.get("json") if isinstance(row, Mapping) else None
    if not isinstance(payload, Mapping) or not payload.get("fact"):
        raise SchemaError(f"no fact is kept as {key}; recall it and use the key shown")
    status = str(payload.get("status") or "")
    if status in FACT_WITHDRAWN:
        raise SchemaError(f"{key} is already {status}; leave it")
    return payload


#: BRIEF 790 (2): a question of the robot's own, as its key is shown (the
#: own-line block, a page's member): `curiosity.<slug>`, its answer's
#: `#answer` suffix taken off.
_QUESTION_KEY = re.compile(r"^curiosity\.[a-z0-9]+(?:-[a-z0-9]+)*(?:#answer)?$")
#: His words take something back (677's `_WITHDRAW` is wider: a task's
#: "later" or "move" is a withdrawal of a time, not of a question).
_TAKE_BACK = re.compile(
    r"\b(?:remov\w*|forg[eo]t\w*|delet\w*|eras\w*|drop (?:it|that|this)|scrap\w*|"
    r"get rid of|take (?:it|that|this) (?:off|back|out)|take back|wrong|not true|"
    r"isn'?t true)\b", re.IGNORECASE)
#: How long after its own unprompted line his "remove that" names the
#: question the line came from (the line block's own reach is his reply).
OWN_LINE_TAKE_BACK_S = 600.0


def is_question_key(text: str) -> bool:
    """BRIEF 790: `text` is a `curiosity.<slug>` key. Pure."""
    return isinstance(text, str) and len(text) <= 120 and bool(_QUESTION_KEY.match(text))


def _line_names(store: Any, ctx: Any, key: str, now: float) -> bool:
    """BRIEF 790 (2): is `key` the question the robot's own unprompted line
    in this session came from, said within `OWN_LINE_TAKE_BACK_S`? Then his
    "remove that" names it. Never raises."""
    try:
        from ..social import own_line

        row = own_line.read(store)
        if not row or str(row.get("session_id") or "") != str(
                getattr(ctx, "session_id", "") or ""):
            return False
        at = float(row.get("at") or 0.0)
        return now - at <= OWN_LINE_TAKE_BACK_S and own_line.source_key(store, row) == key
    except Exception:  # noqa: BLE001 - unread is not named
        return False


def question_refused(store: Any, ctx: Any, key: str, payload: Mapping[str, Any], *,
                     now: float) -> str:
    """BRIEF 790 (2): 677's rule for a question of its own: "" when his turn
    asks it (a withdrawal word, the question named in his words or the reply
    he answers) or confirms it, or asks a withdrawal and the question is the
    one its own line just raised ("I'd remove that"); else the instruction to
    name it and ask."""
    from ..row_keys import HIS_TURN_SOURCES

    named = [(key, {"fact": str(payload.get("question") or ""), "who": ""})]
    refused = withdrawal_refused(store, ctx, named, ask="drop that question")
    if not refused:
        return ""
    if getattr(ctx, "turn_source", None) not in (None, *HIS_TURN_SOURCES):
        return refused
    run_id = str(getattr(ctx, "run_id", "") or "")
    rows = store.query("turns", where={"run_id": run_id, "role": "user"}, order="id",
                       limit=4) if run_id else []
    if not rows or any(r.get("source") not in HIS_TURN_SOURCES for r in rows):
        return refused
    said = " ".join(" ".join(str(r.get("text") or "").lower().split()) for r in rows)
    if _TAKE_BACK.search(said) and not _NOT_YES.search(said) \
            and _line_names(store, ctx, key, now):
        return ""
    return refused


async def _take_back_question(ctx: Any, key: str, why: str) -> dict[str, Any]:
    """BRIEF 790 (2): `forget_fact` on a question of its own: refused unless
    he asked (`question_refused`), else `curiosity.take_back`."""
    from mind import curiosity as mind_curiosity

    store = ctx.store
    got = await asyncio.to_thread(store.get, "state", key)
    payload = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(payload, Mapping) or not payload.get("question"):
        return {"ok": False, "error": f"no question of mine is kept as {key}; use the "
                                      "key as it was shown"}
    if mind_curiosity.taken_back(payload):
        return {"ok": False, "error": f"{key} is already taken back; leave it"}
    now = time.time()

    def write() -> str:
        refused = question_refused(store, ctx, key, payload, now=now)
        if refused:
            return refused
        mind_curiosity.take_back(store, key, run_id=str(getattr(ctx, "run_id", "") or ""),
                                 why=why, now=now)
        return ""

    try:
        refused = await asyncio.to_thread(write)
    except Exception as exc:  # noqa: BLE001 - a refused write is a fact
        log.warning("forget_fact could not take back %s", key, exc_info=True)
        return {"ok": False, "error": f"could not take that back: {type(exc).__name__}: {exc}"}
    if refused:
        log.info("forget_fact: refused, not asked on run %r", getattr(ctx, "run_id", None))
        return {"ok": False, "status": "refused", "error": refused}
    return {"ok": True, "forgotten": [key],
            "said": withdrawn_said([(key, {"fact": payload.get("question")})], "Taken back"),
            "note": "taken back; it is off every page and will not be raised again."}


def _facts_by_words(store: Any, who: str, words: str) -> list[str]:
    """BRIEF 447: the in-force keys of `who`'s facts that `words` name.

    Every row whose slug is `words`' own slug (one per kind), else the one row
    holding the most of `words`' subject words -- at least half of them. Two
    rows tied at the top are refused with their keys, so the robot can aim by
    key; nothing is taken back on a guess.
    """
    today = _today()
    rows: list[tuple[str, str]] = []
    #: BRIEF 584: `who` is a person by the one resolution, so the rows kept
    #: under any name their record goes by are theirs (`people.fact_prefixes`).
    from mind import people as mind_people

    heads = mind_people.fact_prefixes(
        dict(mind_people.load(store).get("people") or {}), who)
    found = [r for head in heads
             for r in store.query("state", {"key": {"like": f"fact.{head}.%"}})]
    for row in found:
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        key = str(row.get("key") or "")
        if is_fact_key(key) and payload.get("fact") and fact_in_force(payload, today):
            rows.append((key, str(payload.get("fact"))))
    exact = [k for k, _ in rows if k.endswith(f".{slug(words)}")]
    if exact:
        return exact
    want = _terms(words) - _terms(who)
    scored = sorted(((len(want & _terms(text)), k) for k, text in rows), reverse=True)
    if not want or not scored or 2 * scored[0][0] < len(want) or not scored[0][0]:
        raise SchemaError(f"no fact about {who} matches {words!r}; recall it first "
                          "and forget it by its key")
    top = [k for score, k in scored if score == scored[0][0]]
    if len(top) > 1:
        raise SchemaError("more than one fact matches; forget one by its key: "
                          + ", ".join(top[:5]))
    return top


def _withdraw(store: Any, source: str, key: str, base: Mapping[str, Any], *,
              status: str, why: str = "", superseded_by: str = "") -> None:
    """BRIEF 447: mark `state[key]` `status` and write its one ledger row.

    The row keeps every field it had and gains the mark, its stamp, the why
    (a retraction) or the new key (a supersession) and the turn's `run_id`.
    Its adopted copy in `mind.people` moves to that person's archive.
    """
    from mind import people

    row = store.get("state", key)
    payload = dict(row["json"]) if isinstance(row, Mapping) and isinstance(
        row.get("json"), Mapping) else {}
    now = _now()
    payload["status"] = status
    entry: dict[str, Any] = {**base, "key": key, "who": payload.get("who"), "at": now}
    if status == FACT_RETRACTED:
        payload.update({"retracted_at": now, "why": why,
                        "retracted_run_id": base.get("run_id")})
        entry.update({"event": FACT_RETRACTED_EVENT, "why": why})
    else:
        payload.update({"superseded_at": now, "superseded_by": superseded_by,
                        "superseded_run_id": base.get("run_id")})
        entry.update({"event": FACT_SUPERSEDED_EVENT, "superseded_by": superseded_by})
    store.set("state", key, {"json": payload}, writer=WRITER)
    _append_ledger(store, source, entry)
    try:
        if is_thought(payload):
            #: BRIEF 597: a thought is held beside the facts, never among them.
            people.withdraw_thought(store, str(payload.get("who") or ""), key)
        else:
            people.withdraw_fact(store, str(payload.get("who") or ""),
                                 str(payload.get("fact") or ""),
                                 date=_today().isoformat(), status=status)
    except Exception:  # noqa: BLE001 - the mark stands; the nightly also archives the copy
        log.warning("the people copy of %s was not archived", key, exc_info=True)
    #: TOPIC PAGES (3.5): a withdrawn or replaced fact leaves every page at once.
    try:
        from mind import pages as mind_pages

        mind_pages.withdraw(store, key, now=time.time())
    except Exception:  # noqa: BLE001 - the mark stands; the nightly also unfiles it
        log.warning("%s was not unfiled from its pages", key, exc_info=True)


# --------------------------------------------------------------------------
# the three tools
# --------------------------------------------------------------------------

#: BRIEF 718 (planning's ruling (3), 715's rule): its last sentence. The new
#: prompt's bench filed inferences, glosses and a search result as his facts.
REMEMBER_DESCRIPTION = (
    "Remember one durable fact about a person -- who they are, what they like, "
    "how they are related to someone, something true of them that will still "
    "be true tomorrow. One fact per call, stated plainly. Not for passing "
    "events (use mark_moment) and not for things you want to find out (use "
    "note_curiosity). It is stored immediately and you can recall it later in "
    "this conversation. A fact is what he said, in his meaning: never your guess, "
    "a gloss on his words, a search result, or a reading of something misheard."
)

REMEMBER_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "who": {"type": "string", "description": "The person the fact is about, e.g. 'ryan'."},
        "fact": {"type": "string", "description": "The fact, one sentence, in your own words."},
        "kind": {
            "type": "string",
            "enum": list(FACT_KINDS),
            "description": (
                "life: biography. trait: how they are. pref: what they like. "
                "relation: who they are to someone. state: true for now. "
                "event: something that happened to them."
            ),
        },
        "provenance": {
            "type": "string",
            "description": "How you know: 'stated' (they said so), 'observed', 'inferred'.",
        },
        "pin": {"type": "boolean", "description": "Keep this one in front of you."},
        "valid_until": {
            "type": "string",
            "description": "YYYY-MM-DD, when the fact stops being true. Omit if it does not.",
        },
        "replaces": {
            "type": "string",
            "description": "The key of the fact this corrects, as recall showed it; "
                           "that one is marked superseded.",
        },
        #: BRIEF 957: what a fact about YOURSELF rests on; required when `who`
        #: is you (checked at the call), not read for anyone else.
        **mind_own_word.SCHEMA_PROPERTIES,
    },
    "required": ["who", "fact"],
    "additionalProperties": False,
}

#: BRIEF 447 (1), decision 169: "can a robot forget a fact, or edit a fact? I
#: think we should allow for both". The row is never deleted: it is marked
#: `retracted` and every reader of `fact.*` rows skips it.
FORGET_DESCRIPTION = (
    "Take back a fact you were told that is wrong or no longer true, or a "
    "question or note of your own that sits on someone's page, when he says "
    "'forget that', 'remove that', 'take that off her page', 'that's wrong' or "
    "'that's not true any more'. Name it by its key as recall or your own line "
    "showed it ([fact.…] or [curiosity.…]), or a fact by who and its words. It "
    "is marked, never deleted, and never recalled or filed again."
)

FORGET_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "key": {"type": "string",
                "description": "The key as it was shown, e.g. "
                               "fact.ryan.pref.likes-tea or a curiosity.… key "
                               "of your own question."},
        "who": {"type": "string",
                "description": "Who the fact is about, with fact instead of key."},
        "fact": {"type": "string",
                 "description": "The fact's words, with who instead of key."},
        "why": {"type": "string", "description": "Why, in his words or yours. One line."},
    },
    "additionalProperties": False,
}

#: BRIEF 447: the two ledger events a withdrawal writes, one per row marked.
FACT_RETRACTED_EVENT = "fact.retracted"
FACT_SUPERSEDED_EVENT = "fact.superseded"

#: BRIEF 550 (personality.md 7.4, topic pages 3.5 and ruling 1): his "forget
#: <person>" reaches `people.forget` here, its one live caller. What it does
#: is the existing mechanism's, and nothing is deleted outright: each of the
#: person's facts in force is RETRACTED (marked, as `forget_fact` marks one);
#: `people.forget` takes the record out of `mind.people` and puts the name on
#: its `forgotten` list (the archive is kept: no purge); the page becomes a
#: tombstone with its ties, vector and open questions cleared
#: (`pages.forget_page`). Every ledger row stays.
FORGET_PERSON_DESCRIPTION = (
    "Forget a person entirely, only when he asks you to in his own words now: "
    "'forget Allison', 'forget what I said about Allison'. Everything you keep "
    "about them goes: what you were told, their page, your questions about "
    "them. Never for a passing remark, never because someone else said it. "
    "Say back what was forgotten (the `said` line)."
)

FORGET_PERSON_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "who": {"type": "string", "description": "The person to forget, by name."},
        "why": {"type": "string", "description": "Why, in his words. One line."},
    },
    "required": ["who"],
    "additionalProperties": False,
}

FORGET_PERSON_EVENT = "forget_person"
#: What a turn of his must say for the tool to act: a form of "forget".
_FORGET_WORD = re.compile(r"\bforg[eo]t(?:s|ten|ting)?\b")
_WORD = re.compile(r"[a-z0-9]+")
FORGET_NOT_ASKED = ("refused: his own words on this turn must ask to forget them by "
                    "name; nothing was forgotten")
FORGET_NOT_HIS = ("refused: only his own turn can ask to forget a person; nothing "
                  "was forgotten")
FORGET_NOT_A_PERSON = "refused: that is not someone I can forget"


def asked_to_forget(store: Any, run_id: str, names: Sequence[str]) -> str:
    """BRIEF 550: "" when the run's OWN asking turn (its `turns` row, written
    before any tool runs) is his -- `voice` or `web`, never `overheard`, never
    a turn the robot started -- and says "forget" and names the person by one
    of `names`; else the refusal. An overheard line is never the asking turn:
    it has no run. Reads one indexed query."""
    from ..row_keys import HIS_TURN_SOURCES

    rows = store.query("turns", where={"run_id": run_id, "role": "user"}, limit=4) \
        if run_id else []
    his = [r for r in rows if r.get("source") in HIS_TURN_SOURCES]
    if not his:
        return FORGET_NOT_HIS
    for row in his:
        text = " ".join(str(row.get("text") or "").lower().split())
        said = set(_WORD.findall(text))
        if not _FORGET_WORD.search(text):
            continue
        for name in names:
            words = _WORD.findall(str(name or "").lower())
            if words and set(words) <= said:
                return ""
    return FORGET_NOT_ASKED


#: **BRIEF 677: IT FORGETS ONLY WHAT HE HAS JUST ASKED IT TO.** 670's bench
#: saw `forget_fact` run twice, unasked, on a turn after an old "Do it." about
#: something else. THE RULE, in code and with no model (an honest closed rule
#: exists, so there is no second tier): a withdrawal of a row he told it --
#: `forget_fact`, and `remember_fact`'s `replaces` on a row that is not the
#: robot's own thought -- runs only when the run's admitting turn (its own
#: `turns` row, written before any tool runs) is HIS (`voice`/`web`; never an
#: inner-life pass, an afterthought or any robot-started turn) and his words
#: there either (a) ASK: a `_WITHDRAW` word, with the fact NAMED in his words
#: or in the robot's reply he is answering ("forget that"), or (b) CONFIRM:
#: they open with a `_YES` word and the robot's immediately preceding reply
#: has a `_WITHDRAW` word and names the fact. NAMED: at least half the
#: subject words of the fact's own words, or of its key's words, are there.
#: Refused, the tool says the fact and tells the robot to name it and ask.
_WITHDRAW = re.compile(
    r"\b(?:forg[eo]t\w*|remov\w*|delet\w*|eras\w*|drop\w*|scrap\w*|discard\w*|"
    r"withdraw\w*|retract\w*|get rid|replac\w*|correct\w*|chang\w*|updat\w*|"
    r"cancel\w*|call off|postpon\w*|reschedul\w*|mov\w*|push\w*|skip\w*|later|"
    #: BRIEF 678b: "stop the morning briefing" is a withdrawal too.
    r"stop\w*|"
    r"wrong|untrue|incorrect|not true|isn'?t true|no longer|any ?more|"
    r"not|instead)\b")
_YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|yea|sure|ok|okay|please|do it|go ahead|"
                  r"correct|right|absolutely|definitely|exactly)\b")
_NOT_YES = re.compile(r"\b(?:don'?t|do not|keep|never ?mind|wait|stop)\b")
_DIGEST = re.compile(r"-[0-9a-f]{8}$")
WITHDRAW_NOT_ASKED = (
    "not done: he has not asked for this on this turn, so {facts} stands. If he "
    "wants it gone, name it to him in its own words and ask -- \"Shall I {ask} "
    "...?\" -- and do it when he says yes.")


def _named(text: str, fact: str, key: str, who: str, also: Sequence[str] = ()) -> bool:
    """BRIEF 677: does `text` name the fact -- half its subject words, by its
    own words or its key's, or one of `also` (a task's time) whole?"""
    if any(re.search(rf"(?<![a-z0-9:]){re.escape(a)}(?![a-z0-9:])", text) for a in also if a):
        return True
    said = _terms(text)
    drop = _terms(who)
    head = _DIGEST.sub("", key.rsplit(".", 1)[-1]).replace("-", " ")
    for words in (fact, head):
        want = _terms(words) - drop
        if want and 2 * len(want & said) >= len(want):
            return True
    return False


def _reply_before(store: Any, session_id: str, his: Mapping[str, Any]) -> str:
    """The robot's reply his turn answers: the last assistant row before it in
    the session, an overheard line between them skipped; "" when his turn or a
    prompt comes first. One indexed read (`turns_session_seq`)."""
    seq = his.get("turn_seq")
    where: dict[str, Any] = {"session_id": session_id}
    if seq is not None:
        where["turn_seq"] = {"<": seq}
        order = "turn_seq desc"
    else:
        where["id"] = {"<": his.get("id")}
        order = "id desc"
    for row in store.query("turns", where=where, order=order, limit=4):
        if row.get("role") == "assistant":
            return str(row.get("text") or "")
        if row.get("role") == "user" and row.get("source") == "overheard":
            continue
        return ""
    return ""


def withdrawal_refused(store: Any, ctx: Any, facts: Sequence[tuple[str, Mapping[str, Any]]],
                       *, ask: str = "forget that") -> str:
    """BRIEF 677: "" when the rule above admits withdrawing every one of
    `facts` (key, row) on this run, else the instruction to name and ask. A
    row's `also` is extra whole phrases that name it (a task's time)."""
    from ..row_keys import HIS_TURN_SOURCES

    words = "; ".join(f'"{str(p.get("fact") or k)[:160]}"' for k, p in facts) or "it"
    refused = WITHDRAW_NOT_ASKED.format(facts=words, ask=ask)
    turn_source = getattr(ctx, "turn_source", None)
    if turn_source is not None and turn_source not in HIS_TURN_SOURCES:
        return refused
    run_id = str(getattr(ctx, "run_id", "") or "")
    rows = store.query("turns", where={"run_id": run_id, "role": "user"}, order="id",
                       limit=4) if run_id else []
    his = [r for r in rows if r.get("source") in HIS_TURN_SOURCES]
    if not his or len(his) != len(rows):
        return refused
    said = " ".join(" ".join(str(r.get("text") or "").lower().split()) for r in his)
    reply = " ".join(_reply_before(store, str(getattr(ctx, "session_id", "") or ""),
                                   his[0]).lower().split())
    for key, payload in facts:
        fact, who = str(payload.get("fact") or ""), str(payload.get("who") or "")
        also = tuple(str(a) for a in payload.get("also") or ())
        asked = bool(_WITHDRAW.search(said)) and (
            _named(said, fact, key, who, also) or _named(reply, fact, key, who, also))
        confirmed = bool(_YES.search(said)) and not _NOT_YES.search(said) \
            and bool(_WITHDRAW.search(reply)) and _named(reply, fact, key, who, also)
        if not (asked or confirmed):
            return refused
    return ""


def _clock_names(hhmm: str) -> tuple[str, ...]:
    """BRIEF 677: the ways he says a task's time: 17:00 is "5 pm", "5pm",
    "5:00 pm", "17:00", "five o'clock"."""
    try:
        hour, minute = (int(p) for p in str(hhmm).split(":"))
    except ValueError:
        return ()
    h12, half = (hour % 12) or 12, "am" if hour < 12 else "pm"
    names = [f"{h12}:{minute:02d} {half}", f"{h12}:{minute:02d}{half}", f"{hour:02d}:{minute:02d}",
             f"{hour}:{minute:02d}"]
    if minute == 0:
        names += [f"{h12} {half}", f"{h12}{half}", f"{h12} o'clock",
                  f"{mind_intentions.NUMBER_WORDS[h12]} o'clock"]
    if (hour, minute) == (12, 0):
        names.append("noon")
    return tuple(names)


def _not_retried(store: Any, ctx: Any, action: str, target: str, refused: str,
                 now: float, arguments: Mapping[str, Any]) -> str:
    """BRIEF 770 (3): `refused` (677's words, or "" when admitted), with when
    the same call was refused before in this session's last ten minutes; the
    refusal is written for the next. Words only."""
    if not refused:
        return ""
    session = str(getattr(ctx, "session_id", "") or "")
    before = mind_intentions.refused_before(store, session_id=session, action=action,
                                            target=target, now=now)
    if before is not None:
        local = _dt.datetime.fromtimestamp(before, ZoneInfo(DEFAULT_TZ))
        refused = f"already refused at {local:%H:%M}; ask him, do not call again. {refused}"
    mind_intentions.note_refused(store, session_id=session, action=action, target=target,
                                 now=now, error=refused, arguments=arguments)
    return refused


def task_named(row: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 677: a task as `withdrawal_refused` reads a row: its act and its
    timer's label are its words, its time names it as well."""
    label = (row.get(mind_intentions.TIMER_FIELD) or {}).get("label") or ""
    words = " ".join(str(w) for w in (row.get("do"), label) if w)
    schedule = row.get(mind_intentions.SCHEDULE_FIELD) or {}
    return {"fact": words, "who": "ryan",
            "also": (*_clock_names(str(schedule.get("time") or "")), *([label] if label else []))}


def withdrawn_said(facts: Sequence[tuple[str, Mapping[str, Any]]], verb: str) -> str:
    """BRIEF 677: the line a withdrawal that ran says, naming each fact."""
    return f"{verb}: " + "; ".join(f'"{str(p.get("fact") or k)}"' for k, p in facts) \
        + ". Say so to him, naming it."

MARK_DESCRIPTION = (
    "Mark this moment as one worth remembering -- something happened that you "
    "want to be able to look back on. One line saying what it was, in your own "
    "words. Not for facts about people (use remember_fact)."
)

MARK_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "moment": {"type": "string", "description": "What happened, one line."},
        "significance": {
            "type": "string",
            "enum": list(SIGNIFICANCES),
            "description": "high for something you would bring up again; normal otherwise.",
        },
        #: BRIEF 957: what it rests on, the closed field, required.
        **mind_own_word.SCHEMA_PROPERTIES,
    },
    "required": ["moment", mind_own_word.FIELD],
    "additionalProperties": False,
}

CURIOSITY_DESCRIPTION = (
    "Note a question you actually want the answer to and cannot answer now -- "
    "something you would chase up later, not a rhetorical one. It is kept as "
    "an open question you can come back to. "
    #: BRIEF 825: a doubt about its own hearing is not a curiosity.
    "A doubt about your own hearing -- whether he said a word or a name, what "
    "a garbled stretch was -- is not a curiosity: ask it now, in this reply, or "
    "let it go; such a call sets about_my_hearing and nothing is kept."
)

#: BRIEF 445: the robot's own "when X, do Y" (design 6.3). The opening is a
#: closed set the robot can perceive and the act a closed set it can do; a
#: clock time is refused, because an intention waits for an opening.
INTEND_DESCRIPTION = (
    "Keep a plan of your own for the next good opening: when one of the listed "
    "things happens, do one act (look, say, tell, ask, play or search). Use it "
    "when you mean to do something later and the moment is not now -- 'when he "
    "is next free, ask what the mic is for'. Openings only, never a clock time."
)

INTEND_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "do": {"type": "string",
               "description": "The act, starting with look, say, tell, ask, play or search."},
        "when": {"type": "string", "enum": list(mind_intentions.WHENS),
                 "description": "The opening: he arrives, he leaves, the conversation ends, "
                                "something new in the room, music starts."},
    },
    "required": ["do", "when"],
    "additionalProperties": False,
}

#: BRIEF 513 (decision 192): tasks with a time, in the same ledger. A clock
#: makes a task DUE and never makes the robot speak; a due task waits for him
#: and nags (`mind.intentions.task_want`). One tool, four actions, so the
#: model's tool list grows by one.
TASK_DESCRIPTION = (
    "Schedule, change, remove or list a task with a time: a reminder or a "
    "recurring thing to do, at his request ('remind me Thursday at three to "
    "call the vet', 'make it eight') or for yourself. The morning briefing is "
    "a task the briefing job makes each morning, for him: 'give me the briefing "
    "every morning' is `schedule`, 'stop the morning briefing' is `remove`, "
    "'skip the briefing today' is `change`, 'you already gave me the briefing, "
    "mark it done' is `change` (today's is marked given, never stopped), each with "
    "`what` in his words naming the briefing; `change` naming the briefing with a "
    "`time` moves TODAY's briefing to that time (tomorrow's comes as usual). "
    "Moving a task's time (`later`, `time` or `date` alone) is yours to do, his "
    "task or yours: say the new time back to him. Changing what it does, its "
    "repeat, or removing his task needs his asking; a call refused for that is "
    "not called again -- ask him. At its time a task becomes "
    "due -- you do NOT speak then: a task owed to him (say, tell, ask, play) "
    "waits until he is here and attending; one of your own hand (search, look) "
    "is done when due. Pass his words for times and days ('morning', 'eight', "
    "'thursday'); a part of the day takes a default hour. Say back the `said` "
    "line in your own words. 'Not now' or 'later' about a due task is "
    "`change` with `later`. A TIMER is `kind: timer` -- 'set a timer for ten "
    "minutes', 'in 25 minutes ...', 'at three thirty, do ...': `in_minutes` or a "
    "`time`, a `label`, and optionally `do`. At its time a timer goes off ALOUD "
    "and does its act whoever is there, even asleep or told to be quiet; it "
    "fires once. 'Remind me' is a task, not a timer. Where his words could be "
    "either, say which you set. 'How long is left' is `list`: `remaining`."
)

TASK_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["schedule", "change", "remove", "list"]},
        "kind": {"type": "string", "enum": list(mind_intentions.KINDS),
                 "description": "task (waits for him; 'remind me') or timer (goes off "
                                "aloud at its time). For schedule; task by default."},
        "in_minutes": {"type": "number",
                       "description": "For a timer: minutes from now, e.g. 25."},
        "label": {"type": "string",
                  "description": "For a timer: its name, said when it goes off."},
        "do": {"type": "string",
               "description": "The act, starting with look, say, tell, ask, play or search."},
        "repeat": {"type": "string", "enum": list(mind_intentions.REPEATS),
                   "description": "once, daily, weekdays, days (named weekdays), weekly, "
                                  "every_n_days."},
        "time": {"type": "string",
                 "description": "Local time: '07:00', '8am', 'three', or 'morning'."},
        "date": {"type": "string",
                 "description": "For once: YYYY-MM-DD, today, tomorrow or a weekday."},
        "days": {"type": "array", "items": {"type": "string"},
                 "description": "For days or weekly: weekday names."},
        "every": {"type": "integer", "description": "For every_n_days: days between."},
        "when": {"type": "string", "enum": list(mind_intentions.WHENS),
                 "description": "Optional: an opening it also waits for once due."},
        "asked_by": {"type": "string", "enum": list(mind_intentions.ASKERS),
                     "description": "ryan when he asked for it, self when it is yours."},
        "id": {"type": "string", "description": "The task's id, for change or remove."},
        "what": {"type": "string",
                 "description": "Or his words for the task, for change or remove."},
        "later": {"type": "boolean",
                  "description": "For change: he said not now; it comes back."},
    },
    "required": ["action"],
    "additionalProperties": False,
}

#: BRIEF 513: the tool's clock, a seam a test sets (`make test-clock` walks it).
TASK_CLOCK: list[Any] = [time.time]

#: BRIEF 678b (2), (5): his words that close the held briefing task: "skip
#: the briefing today" (skipped, 513's done by another name). A bare `later` is
#: 513's "not now": the want eases and it comes back.
_BRIEFING_SKIP = re.compile(r"\b(?:skip\w*|not today|no briefing today)\b")


#: BRIEF 770 (1)+(B): MOVING A TIME IS THE ROBOT'S OWN. A `change` whose only
#: fields besides `action`, `id` and `what` are these skips 677's rule on any
#: task, his or its own; `do`, the recurrence and `remove` keep it.
_MOVE_FIELDS = frozenset({"later", "time", "date"})


def _moves_time_only(arguments: Mapping[str, Any]) -> bool:
    given = {k for k, v in arguments.items()
             if k not in ("action", "id", "what") and v not in (None, "", [], False)}
    return arguments.get("action") == "change" and bool(given) and given <= _MOVE_FIELDS


#: BRIEF 960 (B): HIS "IT WAS GIVEN" CLOSE, distinct from skip and from stop.
#: 12-11 16:51Z: "You've read it out twice, little buddy, you can just mark
#: that as resolved."; 17:18Z: "you were supposed to mark that as done. You've
#: given it to me twice." The robot had only `remove` (stop for good, refused
#: twice: he had not said stop) and said "Right. Resolved." with nothing done.
_BRIEFING_GIVEN = re.compile(
    r"\b(?:resolved|mark\w*\s+(?:it|that|this|the\s+\w+(?:\s+\w+)?)\s+(?:as\s+)?"
    r"(?:done|resolved|complete\w*|finished|given|read)"
    r"|(?:already|you(?:'ve|\s+have))\s+(?:read|gave|given|told)\b"
    r"|(?:gave|given)\s+(?:it|that)\s+to\s+me"
    r"|i(?:'ve|\s+have)?\s+(?:already\s+)?(?:had|heard)\s+(?:it|that)"
    r"|(?:it|that)\s+(?:was|is|has\s+been)\s+(?:given|read|done))\b")


def _his_words_on_run(store: Any, ctx: Any) -> str:
    """His own words on this run (677's population), lower-cased; "" if none."""
    from ..row_keys import HIS_TURN_SOURCES

    run_id = str(getattr(ctx, "run_id", "") or "")
    if not run_id:
        return ""
    rows = store.query("turns", where={"run_id": run_id, "role": "user"}, order="id", limit=4)
    return " ".join(" ".join(str(r.get("text") or "").lower().split())
                    for r in rows if r.get("source") in HIS_TURN_SOURCES)


def _briefing_given_close(store: Any, ctx: Any, arguments: Mapping[str, Any],
                          now: float) -> dict[str, Any] | None:
    """BRIEF 960 (B): today's briefing marked GIVEN, when the call or his words
    on this run say it was given or done. Allowed on HIS saying so, or when
    the speech record shows it spoken today (`briefing.spoken_record`, or
    today's given mark); never turns the daily briefing off. None when this
    call is not about it having been given."""
    from ..integrations import briefing as briefing_integration

    call = " ".join(str(arguments.get(k) or "") for k in ("do", "what")).lower()
    his = _his_words_on_run(store, ctx)
    he_says = bool(_BRIEFING_GIVEN.search(his))
    if not (he_says or _BRIEFING_GIVEN.search(call)):
        return None
    state = mind_intentions.load(store)
    given = mind_intentions.given_today(mind_intentions.briefing_row(state), now=now)
    if given is not None and given.get("whole"):
        return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
                "status": "given today", "said": mind_intentions.BRIEFING_SAID["given"]}
    record = briefing_integration.spoken_record(store, now=now)
    if not he_says and not record and given is None:
        return {"ok": False, "status": "refused",
                "error": "no record says today's briefing was spoken to him: it is marked "
                         "given on his word that he had it, or once it has been read to him"}
    stories = (record[-1]["stories"] if record else []) \
        or briefing_integration.summary_state(store)["stories"]
    row = mind_intentions.briefing_given(
        store, now=now, stories=stories, told=list(range(len(stories))),
        by="his_word" if he_says else "speech_record",
        run_id=str(getattr(ctx, "run_id", "") or ""))
    if row is None:
        return {"ok": False, "error": "no briefing is due today: there is nothing to mark"}
    return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
            "status": "given today", "said": mind_intentions.BRIEFING_SAID["given"]}


def _briefing_close_words(arguments: Mapping[str, Any]) -> str:
    """`skipped`, or "" from the task tool's words for the briefing."""
    words = " ".join(str(arguments.get(k) or "") for k in ("do", "what")).lower()
    return mind_intentions.BY_SKIPPED if _BRIEFING_SKIP.search(words) else ""

#: TASK 254, THE FAMILY'S FIRST READ. Ryan's ask, verbatim: "Can we give the
#: robot the ability to search it's own memories?"
#:
#: **THE DESCRIPTION TEACHES WHEN, NOT WHAT** (step 2). A tool whose
#: description says only what it does is called on every turn or never; the
#: occasions are the part the model cannot infer, and the automatic recall
#: block already covers the common case, so this is for when that block did
#: not carry what the person is referring to.
RECALL_DESCRIPTION_NO_STORY = (
    "Search your own memory on purpose, when the automatic recall has not "
    "already given you what you need. Use it when the person refers to "
    "something from before that you cannot see, when you are asked whether "
    "you remember something, or when a fact about someone would change what "
    "you are about to say. Not on every turn: what you need is usually "
    "already in front of you."
)

#: **BRIEF 403 (3): THE ONE CLAUSE THAT NAMES THE DAILY NOTES.** Before it the
#: description never said the nightly's days were here, so the model asked
#: with `any` and got facts. It sits in the SEALED PREFIX (under Gemma the
#: tools render after the system text), so it is one sentence and the rest of
#: the description is byte-for-byte what it was. Off with the 317 knob, since
#: a box that serves no days must not promise them.
#: BRIEF 406 names "yesterday" in it, the word he will use, and the rest of
#: the clause and the description is byte-for-byte 403's.
RECALL_NOTES_CLAUSE = ("Your own notes on each day and week are here too, and "
                       "a date, a weekday or a word like yesterday is a "
                       "direct lookup.")
RECALL_DESCRIPTION = RECALL_DESCRIPTION_NO_STORY.replace(
    " Not on every turn:", f" {RECALL_NOTES_CLAUSE} Not on every turn:")

#: **`curiosity` IS NOT A KIND AND ITS ABSENCE IS DELIBERATE.** The other
#: three memory writers store what Ryan said or what happened; `note_curiosity`
#: stores the ROBOT's open questions under `curiosity.<slug>`, and that slug is
#: made from the question's own words -- which are about him. CLAUDE.md's rule
#: for those rows is that they are counted by prefix and never listed, so a
#: tool that returned them would be the one surface that reads them out. A
#: `kind` enum is a closed set and this is the closed set.
#: **BRIEF 317 ADDED `day` AND `week`, THE AUTOBIOGRAPHY'S TWO LEVELS.**
#: `mind.episodic` has written L1 days, L2 threads and L3 week chapters since
#: task 18, and `episodic.recall` -- "the PRIMARY autobiographical recall
#: path" -- HAD NO CALLER until this. A `day` hit is an L1 episode or an
#: archived vivid day; a `week` hit is a chapter. Threads ride `any` through
#: neither: they are the storyline layer and have no date to range over, so
#: they reach a caller only as the day and week text they are made of.
#: **BRIEF 370 ADDS `made`**: what the robot finished -- a goal it set out to
#: do and completed, as its `mind.made` row -- fetched whole by the goal's id
#: (which the Self block's `Today you finished:` line names for a long piece)
#: or by its words. The robot's own work, so it is listed, unlike `curiosity`.
RECALL_KINDS = ("fact", "moment", "conversation", "day", "week", "made", "any")

#: The two episodic kinds, named once: the `query`-optional rule, the
#: `until` rule and the rank-last rule all key off this set.
STORY_KINDS = ("day", "week")

#: `episodic.recall`'s own `RECALL_TOP` is 12 and this read is then cut to
#: `RECALL_MAX_LINES`; asking for more than the renderer can show would spend
#: the scan and throw the tail away.
STORY_TOP = 12

RECALL_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": (
                "What to look for, in your own words. Required for every kind "
                "but 'day' and 'week', where a date range alone is enough. A "
                "date (2026-09-01) or a week (2026-W36) here is a direct "
                "lookup of that day or that week."
                #: BRIEF 446 (8): ONE sentence, in the sealed prefix; the
                #: text above is byte-for-byte what it was.
                " For a day or a week, give the date (or since/until) and "
                "leave query empty; add words only to narrow a day you "
                "already have."
            ),
        },
        "about": {
            "type": "string",
            "description": ("Whose facts to look in, if it is about one person."
                            #: TOPIC PAGES (3.7): ONE clause, in the sealed prefix.
                            " A person or subject you keep a page on gives you "
                            "that page."),
        },
        #: TOPIC PAGES (3.7): how much of the page. Checked at the boundary.
        "depth": {
            "type": "string",
            "enum": list(PAGE_DEPTHS),
            "description": ("With about, how much of the page: its card "
                            "(default), its history (what it used to say and "
                            "how it changed) or every row filed under it."),
        },
        "kind": {
            "type": "string",
            "enum": list(RECALL_KINDS),
            "description": (
                "Which memory to search: facts you were told, moments you "
                "marked, this conversation, your notes on a day, on a week, "
                "something you made and finished (by its id or its words), "
                "or all of them."
            ),
        },
        "since": {
            "type": "string",
            "description": "Only things from this date onward, YYYY-MM-DD.",
        },
        "until": {
            "type": "string",
            "description": (
                "Only things up to and including this date, YYYY-MM-DD. With "
                "'since' it is a range over your days and weeks."
            ),
        },
    },
    #: **317 EMPTIED THIS LIST AND THE REQUIREMENT MOVED INTO THE CODE.**
    #: `query` is required for four of the six kinds and optional for two,
    #: which no JSON-Schema `required` list can say. `_recall_bounds` below
    #: enforces it and names the kind in the refusal, so a model that omits
    #: it is told what the call needed rather than silently getting the
    #: whole store.
    "required": [],
    "additionalProperties": False,
}

#: Ten lines, the brief's figure. The block the automatic leg renders is
#: budgeted in TOKENS (`render_recall_block`); this one is budgeted in LINES
#: because its caller is a model reading an answer rather than an assembler
#: filling a slot, and a count is what the description can promise.
RECALL_MAX_LINES = 10

#: **BRIEF 403: UNDER `any` THE DAYS AND WEEKS KEEP THIS MANY OF THE TEN**
#: (fewer only when there are fewer hits). Before it they ranked last and the
#: ten were cut after them, so facts, moments and this conversation crowded
#: the autobiography out entirely.
STORY_RESERVE_LINES = 3

#: **BRIEF 403: A DAY OR WEEK ASKED FOR COMES WHOLE, UNDER THIS MANY TOKENS**
#: (`approx_tokens`, words / 0.75, the convention the context blocks budget
#: in). MEASURED on gx10-1's store, read-only, 2026-11-08 04:3xZ: the twelve
#: newest live days rendered whole by `_render_day` (repeated beats collapsed)
#: ran 349 to 1,791 tokens before notes, median about 780; the 11-06 digest's
#: fields that become `digest_text` add 381. An ordinary day is so about 1,160
#: and the heaviest recent seven (10-31 to 11-06, six days written) 9,750, so
#: 10,000 holds a week of ordinary days and the busiest week on record. The
#: answer lives only in its own turn's tool loop (never in the history), so
#: this is prefill on that turn's continuation and on nothing after it.
#:
#: **BRIEF 406 SPLIT IT IN TWO, BY WHOSE TURN ASKED.** The answer is Tier A
#: prefill on the turn that asked: 10,000 is about 1.7 s of it at the
#: engine's measured rate (the planning session's figure, 2026-11-08), past
#: the 1 s bound of `docs/rules/turn-latency-invariants.md` on a turn he is
#: waiting on. The inner life made 402 of the 410 calls of the 7 days to
#: 2026-11-08, between turns, where nobody waits but the 2.5k still holds two
#: ordinary days whole.
#:
#: * HIS CONVERSATION (`ToolContext.turn_source` in `HIS_TURN_SOURCES`, the
#:   `source IN ('voice','web')` population every other rule counts) gets
#:   6,000: five ordinary days (about 1,160 each, the figure above), and a
#:   whole week still comes back with the cut named.
#: * EVERY OTHER TURN (the inner life on `reachy-iv`, the nightly, a bench,
#:   a robot-started remark, a caller that never set the field) gets 2,500:
#:   two ordinary days, or the heaviest day on record (1,791) with its notes.
#:
#: `/health.tools.recall_budgets` reads both from the running child.
RECALL_STORY_BUDGET_TURN_TOKENS = 6_000
RECALL_STORY_BUDGET_INNER_TOKENS = 2_500


def story_budget(turn_source: str | None) -> int:
    """BRIEF 406: the whole-day budget for the turn that asked."""
    from ..row_keys import HIS_TURN_SOURCES

    return (RECALL_STORY_BUDGET_TURN_TOKENS if turn_source in HIS_TURN_SOURCES
            else RECALL_STORY_BUDGET_INNER_TOKENS)


def recall_budgets() -> dict[str, Any]:
    """`/health.tools.recall_budgets`: both numbers and who gets which."""
    from ..row_keys import HIS_TURN_SOURCES

    return {"turn": RECALL_STORY_BUDGET_TURN_TOKENS,
            "inner": RECALL_STORY_BUDGET_INNER_TOKENS,
            "turn_sources": list(HIS_TURN_SOURCES)}


def _today() -> _dt.date:
    """BRIEF 406: the robot's day now (04:00 to 04:00 in its zone)."""
    from ..store.boundary import service_day

    return service_day(_wall_clock())


def _wall_clock() -> _dt.datetime:
    """Now, aware, in the robot's zone. One seam, so a test can set the hour."""
    return _dt.datetime.now(ZoneInfo(DEFAULT_TZ))

#: The `scope` the answer carries. Two spellings because the 317 knob can take
#: the two episodic legs away, and a scope line that promised days on a box
#: that does not search them is worse than no line at all.
SCOPE_LINE_NO_STORY = ("facts and moments are searched across all time; "
                       "conversation is this session only; what you looked up "
                       "yourself comes under its own heading, with its day")
SCOPE_LINE = (SCOPE_LINE_NO_STORY
              + "; your own days and weeks are searched across all time and "
                f"come last, keeping at least {spelled(STORY_RESERVE_LINES)} lines; "
                "a day or week asked for comes whole")

#: **THREE, AGAINST `recall()`'s OWN 24.** That floor's subject is whether an
#: UTTERANCE is worth a recall on the critical path; this caller's subject is
#: a term the model chose to look up, and "tap" is three characters. Not zero:
#: an empty or one-letter query is a mistake rather than a search, and the
#: lexical legs would match everything.
RECALL_MIN_QUERY_CHARS = 3

CURIOSITY_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "question": {"type": "string", "description": "The question, as you would ask it."},
        "topic": {
            "type": "string",
            "description": "One or two words for what it is about, e.g. 'roon', 'the hall light'.",
        },
        "why": {"type": "string", "description": "Why you want to know. One line."},
        #: BRIEF 825: the minting call says when its subject is its own hearing.
        "about_my_hearing": {
            "type": "boolean",
            "description": "True when the question is whether you heard him right "
                           "(whether he said a word or name, what a garbled stretch was).",
        },
        #: BRIEF 957: what its premise rests on, the closed field, required.
        **mind_own_word.SCHEMA_PROPERTIES,
    },
    "required": ["question", mind_own_word.FIELD],
    "additionalProperties": False,
}

#: BRIEF 859: HE ASKED IT TO THINK SOMETHING OVER (`mind.asked`). A long-tail
#: ask, not a thing to answer now; kept always, worked on between talks ahead
#: of its own wondering, and brought back to him marked as what he asked.
THINK_OVER_TOOL = "think_over"
THINK_OVER_DESCRIPTION = (
    "Keep something he asked you to think over, mull, look into, work out or get "
    "back to him on over time -- a long-tail ask, not a question to answer now (a "
    "fact you can give now, give now). It is kept, you work on it between "
    "conversations, and you bring back what you came to. Say you will think it "
    "over only after this returned ok. `what` is the thing in his words; `why` "
    "if he gave one. If he takes one back ('never mind that'), call it with "
    "`drop` true and `what` naming it."
)
THINK_OVER_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "what": {"type": "string",
                 "description": "What he asked you to think over, in his words."},
        "why": {"type": "string", "description": "His reason, if he gave one."},
        "subject": {"type": "string",
                    "description": "One short line naming what it is, when his words "
                                   "did not ('a new name for yourself')."},
        "drop": {"type": "boolean",
                 "description": "True when he takes it back ('never mind that')."},
    },
    "required": ["what"],
    "additionalProperties": False,
}
THINK_OVER_KEPT = "kept: you will think it over, and bring back what you come to."
#: BRIEF 859d (a): ONE ASK PER SUBJECT. His ask repeated one already held, so
#: it joined that one and nothing new was kept: a prompt line, so the reply
#: says it in its own words.
THINK_OVER_JOINED = (
    "already held: you were already thinking this over (\"{what}\"); his words "
    "joined that ask. Tell him, in your own words, that you are already on it, "
    "not that you will start.")
THINK_OVER_REOPENED = (
    "already held, and back to work: you had come to something on this (\"{what}\"), "
    "and his words give you more, so you are thinking it over again. Tell him, in "
    "your own words, that you are still on it.")
THINK_OVER_DROPPED = "dropped: you will not think about it any more."
THINK_OVER_NONE = "there is nothing he asked you to think over that this names"

#: BRIEF 915 (projects P4; decision 385): HE HANDS IT A PROJECT
#: (`mind.projects.hand`). 882's rule for his words: `his_words` must occur in
#: his turn as transcribed (`ToolContext.his_text`, `mute.words_in_turn`), and
#: it is offered only on a reply to his voice or web turn -- the list is the
#: prompt's head for every run (decision 70), so the offer is held here: an
#: empty `his_text` (an unprompted run, an afterthought, an overheard line, an
#: inner-life pass, a read-only turn) is refused. Not an ask (`think_over`).
START_PROJECT_TOOL = "start_project"
START_PROJECT_DESCRIPTION = (
    "Take something on as a project of your own because he has just handed it to "
    "you (\"take this on\", \"make that a project\", \"spend some time on X and "
    "show me\"). A project is work with stages and a finished piece you make over "
    "many sittings: you plan its stages, work them between conversations, and show "
    "him the finished thing. An ask is not a project: a question he wants you to "
    "mull over and answer is `think_over`. `his_words` is his words that hand it "
    "to you, copied exactly from his turn; `subject` names what it is about in a "
    "few words. After this returned ok, say in one line that you have taken it on. "
    "Only when he hands it to you on this turn, never your own idea."
)
START_PROJECT_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "his_words": {"type": "string",
                      "description": "his words that hand it to you, exactly as his "
                                     "turn reads"},
        "subject": {"type": "string",
                    "description": "what the project is about, in a few words"},
    },
    "required": ["his_words", "subject"],
    "additionalProperties": False,
}
START_PROJECT_STARTED = (
    "taken on: \"{title}\" is a project of yours now; you will plan its stages and "
    "tell him them. Say in one line that you have taken it on.")
START_PROJECT_JOINED = (
    "already yours: you were already working on \"{title}\"; his words are now "
    "its grounds. Say in one line that you are already on it.")
START_PROJECT_NOT_HIS_TURN = (
    "not called: a project is taken on only when he hands it to you on his own "
    "turn. Nothing was started.")
START_PROJECT_NOT_HIS_WORDS = (
    "not called: those words are not in his turn as heard. Nothing was started. "
    "Quote his own words that hand it to you, or do not call it.")


#: BRIEF 641 (3): A LOOKUP FOR GOING DEEPER, read-only, for his follow-ups
#: after he asked what is on its mind ("what else?", "what did you find out
#: about that?"). The name is checked against `reserved_names` (it refuses
#: nothing that is not a person's name) and against every registered tool.
MIND_TOOL = "on_my_mind"
#: The longest `topic` taken: a phrase, never a paragraph (the schema's
#: `maxLength` and the executor's refusal both read it).
MIND_TOPIC_CHARS = 120
MIND_DESCRIPTION = (
    "Reads what is on your own mind, in full: the open questions you are "
    "holding, your goals with their last step, and what you looked into and "
    "found. For when he asks you to go deeper. Read-only.")
MIND_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "topic": {
            "type": "string",
            "description": "Optional: only what is on your mind about this, "
                           "e.g. 'the kettle'. Leave it out for everything.",
            "maxLength": MIND_TOPIC_CHARS,
        },
    },
    "additionalProperties": False,
}
#: The refusal for a `topic` that is not a short phrase, in the tool's words.
MIND_BAD_TOPIC = (f"topic must be a short phrase of 1 to {MIND_TOPIC_CHARS} characters, "
                  "or left out")


#: TASK 77 PART C. What a memory tool answers a session that is not the
#: robot's own. It is a refusal, not a silent drop: the model called the tool
#: and must be told the call did not land, the same way `enrol_face`'s refusals
#: are told (`brain/turn/engine.py`, "a refused write is a fact").
NOT_MY_SESSION = ("this session is a test harness, not my life -- "
                  "nothing written here becomes a memory")


def build(config: ToolsConfig) -> list[Tool]:
    """The memory family: `remember_fact`, `mark_moment`, `note_curiosity`.

    **TASK 77 PART C: a memory write is scoped to the robot's own sessions.**
    `config.memory_sessions` is the allow-list -- the live conversation and its
    inner voice -- and a call from anything else is REFUSED rather than tagged.

    *Refused, not tagged, and the reason is what tagging would have to
    promise.* A tag is only worth writing if every reader filters on it, and
    these rows have five readers: recall's ledger leg
    (`brain/context/recall.py`), `mind/people.py`, `mind/curiosity.py`,
    `mind/residents.py` (which has already re-written two of the bench
    curiosity rows under its own name, so the bench provenance is gone from
    the `state` row entirely) and `mind/episodic.py`. Getting a tag right in
    all five, forever, is five chances to leak; not writing the row is none.
    Nothing legitimate is lost: a bench session exercises the tool's schema,
    its timing and its refusals, and a refusal exercises all three. The
    thirteen rows already in the store stay -- deleting memory is Ryan's call.
    """
    source = config.memory_ledger_source
    robot_label = str(getattr(config, "robot_label", "") or "")
    #: **BRIEF 317's KNOB, `BRAIN_MIND_STORY_RECALL`, DEFAULT ON.** Read in
    #: `ToolsConfig`'s own `_flag`, which is the ALLOWLIST form (1/true/yes/
    #: on) -- never a denylist, where a typo turns a knob on. OFF is the
    #: pre-317 tool exactly: no `day`, no `week`, no `until`, and the scope
    #: line that was there before. The same name is read on `MindConfig` so
    #: `/health.mind` can say which way it is set in the running child.
    story_recall = bool(getattr(config, "story_recall", True))
    recall_kinds = RECALL_KINDS if story_recall else tuple(
        k for k in RECALL_KINDS if k not in STORY_KINDS)
    if story_recall:
        recall_parameters = RECALL_PARAMETERS
    else:
        properties = {k: v for k, v in RECALL_PARAMETERS["properties"].items()
                      if k != "until"}
        properties["kind"] = {**properties["kind"], "enum": list(recall_kinds),
                              "description": (
                                  "Which memory to search: facts you were "
                                  "told, moments you marked, this "
                                  "conversation, or all three.")}
        properties["query"] = {**properties["query"],
                               "description": "What to look for, in your own words."}
        recall_parameters = {**RECALL_PARAMETERS, "properties": properties,
                             "required": ["query"]}
    #: Empty is "no scope configured": every session may write, which is what
    #: every caller got before this task and what a test that does not care
    #: about sessions wants.
    sessions = tuple(config.memory_sessions or ())

    def _mine(ctx: Any) -> bool:
        return not sessions or str(getattr(ctx, "session_id", "") or "") in sessions

    def _base(ctx: Any, event: str) -> dict[str, Any]:
        return {
            "event": event,
            "family": FAMILY,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
        }

    async def remember_fact(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("remember_fact: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, REMEMBER_PARAMETERS["properties"])
            who = _text(arguments, "who")
            fact = _text(arguments, "fact")
            kind = _enum(arguments, "kind", FACT_KINDS, "state")
            provenance = _text(arguments, "provenance", required=False) or DEFAULT_PROVENANCE
            pin = _bool(arguments, "pin")
            valid_until = _date(arguments, "valid_until")
            replaces = _text(arguments, "replaces", required=False)
            key = fact_key(who, kind, fact)
            if replaces and replaces != key:
                await asyncio.to_thread(_fact_key_argument, ctx.store, replaces, "replaces")
            elif replaces and not is_fact_key(replaces):
                raise SchemaError(f"replaces {replaces!r} is not a fact key; recall it and "
                                  "use the key shown")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        #: BRIEF 957: A FACT ABOUT ITSELF (filed under itself) says what it
        #: rests on, the closed field, judged by code: its own words alone,
        #: no field or a ref that does not hold are refused; a guess is kept
        #: marked as one. A fact about anyone else is not read here.
        self_verdict: dict[str, Any] | None = None
        if who.strip().lower() in SELF_WHO:
            self_verdict = await asyncio.to_thread(
                mind_own_word.gate, ctx.store, site="remember_fact", text=fact,
                rests_on=arguments.get(mind_own_word.FIELD),
                ref=str(arguments.get(mind_own_word.REF_FIELD) or ""))
            if self_verdict["outcome"] == mind_own_word.REFUSED:
                return {"ok": False, "status": "refused", "reason": self_verdict["why"],
                        "error": OWN_WORD_REFUSED}
            fact = mind_own_word.stored_text(fact, self_verdict)

        now = _now()
        turn_source = getattr(ctx, "turn_source", None)
        #: BRIEF 597 (DECISION 214): A FACT ITS OWN THINKING WORKED OUT. On an
        #: inner-life pass the row is the robot's inference, whatever the
        #: model wrote: standing `thought` and provenance `inferred`, SET HERE
        #: and never by an argument, with its source (the pass and the rows it
        #: reasoned from, read in `write`). It never overwrites or supersedes
        #: anything but another thought of its own.
        mine = turn_source == INNER_LIFE_SOURCE
        if mine:
            provenance = INFERRED_PROVENANCE
        payload = {
            "who": who,
            "fact": fact,
            "kind": kind,
            "provenance": provenance,
            "pin": pin,
            "valid_until": valid_until,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
            "last_seen": now,
        }
        if self_verdict is not None:
            payload.update(mind_own_word.row_fields(self_verdict))
        from mind import pages as mind_pages

        #: A turn's row says what it is too (told, seen, heard), so his words
        #: can be told from a thought under the same key. A turn's own
        #: `inferred` is left as it was before this brief (its provenance
        #: speaks for it); `thought` is the pass's, and only set here.
        standing = (THOUGHT_STANDING if mine else
                    mind_pages.fact_standing(payload, str(turn_source or "")))
        if mine or standing != THOUGHT_STANDING:
            payload[STANDING_FIELD] = standing
        entry = dict(_base(ctx, "remember_fact"))
        entry.update({"key": key, **{k: v for k, v in payload.items() if k != "last_seen"}})

        if replaces:
            entry["replaces"] = replaces
        superseded: list[str] = []
        #: BRIEF 597: what a thought did not displace, said in the answer.
        held: list[str] = []
        #: BRIEF 677: the refusal for a `replaces` he did not ask for, and the
        #: rows a `replaces` he did ask for withdrew (said, by their words).
        asked: list[str] = []
        replaced: list[tuple[str, Mapping[str, Any]]] = []
        #: BRIEF 738 (1): a thought worded as his statement, refused.
        worded: list[str] = []

        def write() -> dict[str, Any]:
            #: BRIEF 447 (2): what this corrects. `replaces`, and the same
            #: words filed under another kind -- a correction of the kind is a
            #: correction, not a second fact beside the first.
            today = _today()
            targets = [replaces] if replaces and replaces != key else []
            for other in FACT_KINDS:
                twin = fact_key(who, other, fact)
                if other == kind or twin in targets:
                    continue
                row = ctx.store.get("state", twin)
                if isinstance(row, Mapping) and isinstance(row.get("json"), Mapping) \
                        and fact_in_force(row["json"], today):
                    targets.append(twin)
            #: The same key with a new `valid_until` is corrected in place:
            #: the row is rewritten and the old value kept on the ledger row.
            same = ctx.store.get("state", key)
            was = same.get("json") if isinstance(same, Mapping) else None
            live = (isinstance(was, Mapping) and bool(was.get("fact"))
                    and str(was.get("status") or "") not in FACT_WITHDRAWN)
            if mine:
                #: BRIEF 597: HIS WORDS OUTRANK IT. A thought supersedes only
                #: a thought; a row he told (or one seen) is left as it is and
                #: the thought is kept beside it, or, in his same words, not
                #: written at all -- never his row rewritten as a thought.
                if live and not is_thought(was):
                    held.append(key)
                    return dict(was)
                mind_only = []
                for old in targets:
                    row = ctx.store.get("state", old)
                    other_row = row.get("json") if isinstance(row, Mapping) else None
                    (mind_only if is_thought(other_row) else held).append(old)
                targets[:] = mind_only
                payload[THOUGHT_SOURCE_FIELD] = pass_source(
                    ctx.store, str(ctx.run_id or ""),
                    seen=getattr(ctx, "pass_seen", None))
                #: BRIEF 738 (1): WHICH PASS WROTE IT, on the row.
                kind_of_pass = getattr(ctx, "pass_kind", None)
                if kind_of_pass:
                    payload[THOUGHT_SOURCE_FIELD]["kind"] = str(kind_of_pass)
                entry[THOUGHT_SOURCE_FIELD] = payload[THOUGHT_SOURCE_FIELD]
                #: BRIEF 738 (1): A THOUGHT NEVER READS "HE SAID" unless it
                #: cites a turn of his (voice or web), checked in code.
                from mind import people as _people

                if _people.speaks_for_him(ctx.store, payload):
                    worded.append(key)
                    return {}
            elif live and is_thought(was):
                #: BRIEF 597: HIS WORDS ON THE SAME MATTER, IN THE SAME WORDS:
                #: the row becomes his, and the thought it was is kept on it
                #: (and on the ledger row below), never deleted.
                payload[WAS_THOUGHT_FIELD] = [*(was.get(WAS_THOUGHT_FIELD) or ()), {
                    k: was.get(k) for k in ("fact", "kind", "provenance", STANDING_FIELD,
                                            THOUGHT_SOURCE_FIELD, "first_seen",
                                            "last_seen", "run_id", "times")}]
            if not mine and replaces and replaces in targets:
                #: BRIEF 677: `replaces` on a row he told it withdraws his words,
                #: so it runs only on the rule at `withdrawal_refused`; refused,
                #: his row stands beside the new one and the robot is told to ask.
                row = ctx.store.get("state", replaces)
                old_row = row.get("json") if isinstance(row, Mapping) else None
                if isinstance(old_row, Mapping) and not is_thought(old_row):
                    refusal = withdrawal_refused(ctx.store, ctx, [(replaces, old_row)])
                    if refusal:
                        targets.remove(replaces)
                        held.append(replaces)
                        asked.append(refusal)
                    else:
                        replaced.append((replaces, old_row))
            corrected = (live and was.get("valid_until") != valid_until)
            stored = _upsert_state(ctx.store, key, dict(payload), carry=(WAS_THOUGHT_FIELD,))
            _append_ledger(ctx.store, source, entry)
            if WAS_THOUGHT_FIELD in payload:
                _append_ledger(ctx.store, source, {
                    **_base(ctx, FACT_SUPERSEDED_EVENT), "key": key, "who": who,
                    "superseded_by": key, "was": payload[WAS_THOUGHT_FIELD][-1],
                    "at": now})
            #: TOPIC PAGES (3.2 route 2): on its page the same minute.
            _file_fact_on_its_page(ctx.store, key, stored,
                                   getattr(ctx, "turn_source", None))
            for old in targets:
                _withdraw(ctx.store, source, old, _base(ctx, FACT_SUPERSEDED_EVENT),
                          status=FACT_SUPERSEDED, superseded_by=key)
                superseded.append(old)
            if corrected:
                _append_ledger(ctx.store, source, {
                    **_base(ctx, FACT_SUPERSEDED_EVENT), "key": key, "who": who,
                    "superseded_by": key, "was": {"valid_until": was.get("valid_until")},
                    "at": now})
                superseded.append(key)
            return stored

        try:
            stored = await asyncio.to_thread(write)
        except Exception as exc:  # noqa: BLE001 - a refused write is a fact
            log.warning("remember_fact could not write %s", key, exc_info=True)
            return {"ok": False, "error": f"could not remember that: {type(exc).__name__}: {exc}"}
        if worded:
            log.info("remember_fact: a thought worded as his statement was refused (%s)", key)
            from mind import people as _people

            return {"ok": False, "error": _people.WORDED_REFUSAL}
        if held == [key]:
            return {"ok": True, "key": key, "status": "held",
                    "note": "he already told you this; his words stand as they are."}
        out = {
            "ok": True,
            "key": key,
            "times": stored["times"],
            "note": "stored; you can recall it from here on.",
        }
        if mine:
            out["standing"] = THOUGHT_STANDING
            out["note"] = ("kept as your own thought, not his words; what he says "
                           "about it later will replace it.")
        if superseded:
            out["superseded"] = superseded
            out["note"] = "stored; the fact it corrects will not be recalled again."
            if mine:
                out["note"] = "kept as your own thought; the thought it revises is set aside."
        if held:
            out["held"] = held
            out["note"] += " What he told you stands beside it, unchanged."
        if asked:
            out["note"] += " " + asked[0]
        if replaced:
            out["said"] = withdrawn_said(replaced, "Replaced")
        return out

    async def forget_fact(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 447 (1): the robot takes a fact back. Marked, never deleted."""
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("forget_fact: refused, session %r is not the robot's",
                     getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, FORGET_PARAMETERS["properties"])
            key = _text(arguments, "key", required=False)
            who = _text(arguments, "who", required=False)
            fact = _text(arguments, "fact", required=False)
            why = _text(arguments, "why", required=False)
            if key and (who or fact):
                raise SchemaError("give key, or who and fact, not both")
            if key and is_question_key(key):
                #: BRIEF 790 (2): its own question, by the key it was shown.
                return await _take_back_question(ctx, key.split("#", 1)[0], why)
            if key:
                await asyncio.to_thread(_fact_key_argument, ctx.store, key, "key")
                keys = [key]
            elif who and fact:
                keys = await asyncio.to_thread(_facts_by_words, ctx.store, who, fact)
            else:
                raise SchemaError("key is required, or who and fact together; give one "
                                  "of those")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        def write() -> str:
            #: BRIEF 677: only what he has just asked to forget (the rule at
            #: `withdrawal_refused`); refused, nothing is marked.
            facts = [(one, (ctx.store.get("state", one) or {}).get("json") or {})
                     for one in keys]
            refused = withdrawal_refused(ctx.store, ctx, facts)
            if refused:
                return refused
            for one in keys:
                _withdraw(ctx.store, source, one, _base(ctx, FACT_RETRACTED_EVENT),
                          status=FACT_RETRACTED, why=why)
            nonlocal said
            said = withdrawn_said(facts, "Forgotten")
            return ""

        said = ""

        try:
            refused = await asyncio.to_thread(write)
        except Exception as exc:  # noqa: BLE001 - a refused write is a fact
            log.warning("forget_fact could not write %s", keys, exc_info=True)
            return {"ok": False, "error": f"could not forget that: {type(exc).__name__}: {exc}"}
        if refused:
            log.info("forget_fact: refused, not asked on run %r", getattr(ctx, "run_id", None))
            return {"ok": False, "status": "refused", "error": refused}
        return {"ok": True, "forgotten": keys, "said": said,
                "note": "forgotten; it will not be recalled again."}

    async def mark_moment(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("mark_moment: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, MARK_PARAMETERS["properties"])
            moment = _text(arguments, "moment")
            significance = _enum(
                arguments, "significance", SIGNIFICANCES, DEFAULT_SIGNIFICANCE
            )
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        #: BRIEF 957: WHAT THE MOMENT RESTS ON, the closed field, judged by
        #: code: its own words alone, no field or a ref that does not hold
        #: are refused and said so; a guess is kept marked as one.
        verdict = await asyncio.to_thread(
            mind_own_word.gate, ctx.store, site="mark_moment", text=moment,
            rests_on=arguments.get(mind_own_word.FIELD),
            ref=str(arguments.get(mind_own_word.REF_FIELD) or ""))
        if verdict["outcome"] == mind_own_word.REFUSED:
            return {"ok": False, "status": "refused", "reason": verdict["why"],
                    "error": OWN_WORD_REFUSED}
        moment = mind_own_word.stored_text(moment, verdict)

        entry = dict(_base(ctx, MOMENT_EVENT))
        entry.update({"moment": moment, "significance": significance, "at": _now(),
                      **mind_own_word.row_fields(verdict)})
        try:
            row_id = await asyncio.to_thread(_append_ledger, ctx.store, source, entry)
        except Exception as exc:  # noqa: BLE001
            log.warning("mark_moment could not write", exc_info=True)
            return {"ok": False, "error": f"could not mark that: {type(exc).__name__}: {exc}"}
        return {"ok": True, "ledger_id": row_id, "significance": significance, "note": "marked."}

    async def intend(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 445: validated here, written by `mind.intentions.intend`."""
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        do, when = arguments.get("do"), arguments.get("when")
        if not isinstance(do, str) or not isinstance(when, str):
            return {"ok": False, "error": "`do` and `when` must both be strings"}
        why = mind_intentions.refusal(do, when)
        if why is not None:
            return {"ok": False, "error": why}
        source = f"turn:{ctx.run_id}" if ctx.run_id else "turn"
        row, why = await asyncio.to_thread(
            mind_intentions.intend, ctx.store, do, when, now=time.time(), source=source)
        if row is None:
            return {"ok": False, "error": why or "not kept"}
        return {"ok": True, "id": row["id"], "when": when, "status": row["status"]}

    async def task(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 513: validated here, written by `mind.intentions`' task calls."""
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        action = arguments.get("action")
        unknown = sorted(set(arguments) - set(TASK_PARAMETERS["properties"]))
        if unknown:
            return {"ok": False, "error": f"unknown argument(s): {', '.join(unknown)}"}
        now = float(TASK_CLOCK[0]())
        source = f"turn:{ctx.run_id}" if ctx.run_id else "turn"
        store = ctx.store
        if action == "list":
            tasks = await asyncio.to_thread(mind_intentions.list_tasks, store, now=now)
            return {"ok": True, "tasks": tasks, "count": len(tasks)}
        kind = arguments.get("kind", mind_intentions.KIND_TASK)
        if kind not in mind_intentions.KINDS:
            return {"ok": False, "error": "`kind` is task or timer"}
        #: BRIEF 678b (5): THE MORNING BRIEFING IS THE BRIEFING JOB'S TASK.
        #: "give me the briefing every morning", "stop the morning briefing"
        #: and "skip the briefing today" are its ONE setting or today's close
        #: (`mind.intentions.set_briefing`, `briefing_done`), never a second
        #: task row (it would be given twice); his stop or skip on 677's rule.
        #: BRIEF 770 (2): a `time` on the briefing (by its words or its id)
        #: is today's time, never the general task path.
        briefing_time = action == "change" and arguments.get("time") not in (None, "") \
            and not _briefing_close_words(arguments) \
            and str(arguments.get("id") or "") in ("", mind_intentions.BRIEFING_TASK_ID)
        #: BRIEF 960 (B): the briefing named by its id is the briefing too
        #: (12-11: `remove` by id went the general path and was refused).
        by_id = str(arguments.get("id") or "") == mind_intentions.BRIEFING_TASK_ID
        if kind == mind_intentions.KIND_TASK and action in ("schedule", "change", "remove") \
                and (mind_intentions.is_briefing_words(arguments.get("do"),
                                                       arguments.get("what"))
                     or (by_id and action in ("change", "remove"))) \
                and not (action == "change" and arguments.get("later") and not briefing_time
                         and not _briefing_close_words(arguments)):
            return await asyncio.to_thread(_briefing_switch, store, ctx, action, arguments, now)
        #: BRIEF 535: the timer's own fields, refused here when malformed.
        minutes = arguments.get("in_minutes")
        if minutes is not None and (isinstance(minutes, bool)
                                    or not isinstance(minutes, (int, float))):
            return {"ok": False, "error": "`in_minutes` must be a number"}
        if arguments.get("label") is not None and not isinstance(arguments.get("label"), str):
            return {"ok": False, "error": "`label` must be a string"}
        if kind == mind_intentions.KIND_TASK and action == "schedule" and (
                minutes is not None or arguments.get("label") is not None):
            return {"ok": False, "error": "`in_minutes` and `label` are a timer's: "
                                          "pass `kind: timer`"}
        if action == "schedule" and kind == mind_intentions.KIND_TIMER:
            if arguments.get("do") is not None and not isinstance(arguments.get("do"), str):
                return {"ok": False, "error": "`do` must be a string"}
            asked_by = str(arguments.get("asked_by") or "ryan")
            row, said, why = await asyncio.to_thread(
                mind_intentions.schedule_timer, store, arguments, now=now, source=source,
                asked_by=asked_by)
        elif action == "schedule":
            do = arguments.get("do")
            if not isinstance(do, str):
                return {"ok": False, "error": "`do` must be a string"}
            asked_by = str(arguments.get("asked_by") or "ryan")
            row, said, why = await asyncio.to_thread(
                mind_intentions.schedule_task, store, do, arguments, now=now, source=source,
                asked_by=asked_by, when=arguments.get("when"))
        elif action in ("change", "remove"):
            #: BRIEF 677: a task HE set (`asked_by` ryan, the default:
            #: `mind_intentions.his_task`) is altered or cancelled only on the
            #: same rule as a fact (`withdrawal_refused`); the robot's own
            #: (`asked_by` self) is its to change.
            def gate() -> str:
                if _moves_time_only(arguments):
                    return ""  # BRIEF 770 (1): moving its time is the robot's own
                got, _ = mind_intentions.find_task(
                    mind_intentions.load(store), ident=arguments.get("id"),
                    what=arguments.get("what"), done_too=bool(arguments.get("later")))
                if got is None or not mind_intentions.his_task(got):
                    return ""
                refused = withdrawal_refused(
                    store, ctx, [(str(got.get("id")), task_named(got))],
                    ask="cancel" if action == "remove" else "change")
                return _not_retried(store, ctx, str(action), str(got.get("id")), refused, now,
                                    arguments)

            refused = await asyncio.to_thread(gate)
            if refused:
                log.info("task: %s refused, not asked on run %r", action, ctx.run_id)
                return {"ok": False, "status": "refused", "error": refused}
            if action == "change":
                row, said, why = await asyncio.to_thread(
                    mind_intentions.change_task, store, arguments, now=now)
            else:
                row, said, why = await asyncio.to_thread(
                    mind_intentions.remove_task, store, arguments, now=now)
        else:
            return {"ok": False, "error": "`action` is schedule, change, remove or list"}
        if row is None:
            return {"ok": False, "error": why or "not kept"}
        out = {"ok": True, "id": row["id"], "status": row["status"], "said": said,
               "kind": (mind_intentions.KIND_TIMER if mind_intentions.is_timer(row)
                        else mind_intentions.KIND_TASK)}
        if "is the default.)" in said:
            out["default"] = said.rsplit("(", 1)[-1].rstrip(".)")
        return out

    def _briefing_switch(store: Any, ctx: Any, action: str, arguments: Mapping[str, Any],
                         now: float) -> dict[str, Any]:
        state = mind_intentions.load(store)
        row = mind_intentions.briefing_row(state)
        #: BRIEF 960 (B): "it was given" is its own close, before skip/stop.
        if action in ("change", "remove"):
            given = _briefing_given_close(store, ctx, arguments, now)
            if given is not None:
                return given
        close = _briefing_close_words(arguments)
        if action == "change" and not close and arguments.get("time") not in (None, ""):
            #: BRIEF 770 (2): today's briefing to a time -- the robot's own move.
            moved, said, why = mind_intentions.briefing_at(store, arguments.get("time"),
                                                           now=now)
            if moved is None:
                return {"ok": False, "error": why or "not moved"}
            return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
                    "status": "today at a time", "said": said}
        if action == "change" and not close:
            return {"ok": False, "error": "say what to do with the morning briefing: today's "
                    "can be moved to a `time`, skipped today, put off with `later`, stopped "
                    "(`remove`) or put back (`schedule`)."}
        if action in ("change", "remove"):
            #: BRIEF 677: his task is skipped or stopped only on his asking.
            named = {"fact": " ".join(str(w) for w in (
                (row or {}).get("do") or mind_intentions.BRIEFING_TASK_DO, "morning briefing")),
                "who": "ryan", "also": mind_intentions.BRIEFING_WORDS}
            refused = withdrawal_refused(store, ctx, [(mind_intentions.BRIEFING_TASK_ID, named)],
                                         ask="stop" if action == "remove" else "skip")
            refused = _not_retried(store, ctx, action, mind_intentions.BRIEFING_TASK_ID,
                                   refused, now, arguments)
            if refused:
                log.info("task: the briefing's %s refused, not asked on run %r", action,
                         ctx.run_id)
                return {"ok": False, "status": "refused", "error": refused}
        if action == "schedule":
            out = mind_intentions.set_briefing(store, True, now=now,
                                               said=str(arguments.get("do") or ""))
            return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
                    "status": "on", "said": out["said"]}
        if action == "remove":
            out = mind_intentions.set_briefing(store, False, now=now,
                                               said=str(arguments.get("what")
                                                        or arguments.get("do") or ""))
            return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
                    "status": "off", "said": out["said"]}
        done = mind_intentions.briefing_done(store, now=now, by=close)
        if done is None:
            return {"ok": False, "error": "no briefing is due: there is nothing to skip"}
        return {"ok": True, "id": mind_intentions.BRIEFING_TASK_ID, "kind": "task",
                "status": "skipped today", "said": mind_intentions.BRIEFING_SAID[close]}

    async def note_curiosity(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            log.info("note_curiosity: refused, session %r is not the robot's "
                     "(task 77 Part C)", getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, CURIOSITY_PARAMETERS["properties"])
            question = _text(arguments, "question")
            topic = _text(arguments, "topic", required=False)
            why = _text(arguments, "why", required=False)
            about_hearing = arguments.get("about_my_hearing", False)
            if not isinstance(about_hearing, bool):
                raise SchemaError("give about_my_hearing as true or false, or leave it out")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        key = curiosity_key(question)
        #: BRIEF 638 (4): a question he has already answered is not noted
        #: again; the model is told his answer instead.
        #: BRIEF 879 (a): a note about its own hearing is never answered from
        #: a stored answer (56003: a doubt about "three things" got the
        #: Aeonglass row's overheard answer back), and the return says "he
        #: already answered this" only of the stored QUESTION that covers it.
        covered = None if about_hearing else await asyncio.to_thread(
            _answered, ctx.store, question)
        if covered is not None:
            return {"ok": True, "key": covered[0], "status": "answered",
                    "asked": covered[2],
                    "note": f"he already answered this question (\"{covered[2]}\"): "
                            f"{covered[1]}"}
        #: BRIEF 445 (7): 443's overlap check on the tool's path. A question
        #: whose words overlap ANOTHER open row's by more than half re-arms
        #: that row (`curiosity.rearm`) and mints no sibling.
        rearmed = await asyncio.to_thread(_rearm_near, ctx.store, question, key)
        if rearmed is not None:
            return {"ok": True, "key": rearmed, "status": "rearmed",
                    "note": "already an open question of yours; it is re-armed."}
        now = _now()
        payload = {
            "question": question,
            "topic": topic,
            "why": why,
            #: **295 STEP 1: THE TOOL'S CURIOSITY IS A QUESTION, NOT AN
            #: ARM.** This is the robot noting something it wants to find
            #: out, keyed by `curiosity_key(question)` -- and that key is
            #: slugified from his words, so before 295 a question whose
            #: first word was a faculty name read as that faculty's arm.
            #: The field is written here because this writer builds a fresh
            #: payload (see `CURIOSITY_CARRIED` for the same shape).
            KIND_FIELD: KIND_QUESTION,
            "status": CURIOSITY_STATUS_OPEN,
            "run_id": ctx.run_id,
            "session_id": ctx.session_id,
            "last_seen": now,
        }
        if getattr(ctx, "turn_source", None) == INNER_LIFE_SOURCE:
            #: BRIEF 738 (5): a pass's question cites what it reasoned from.
            #: BRIEF 741b (2): read against the question and its why.
            payload["cites"] = await asyncio.to_thread(
                pass_cites, ctx.store, str(ctx.run_id or ""),
                str(getattr(ctx, "pass_kind", None) or ""),
                note=f"{question} {why or ''}", seen=getattr(ctx, "pass_seen", None))
        #: BRIEF 803: A QUESTION ON A TURN OF HIS THAT WAS CUT OFF IS ASKED NOW
        #: OR NEVER. The turn this run answers (a live turn) or a turn the
        #: pass cites, cut off or incomplete by its own record, keeps nothing
        #: for later; the reply may still ask him what he meant.
        cut = await asyncio.to_thread(_fragment_ground, ctx.store, ctx,
                                      payload.get("cites"), key)
        if cut is not None:
            return {"ok": False, "status": "refused", "error": FRAGMENT_REFUSED}
        #: BRIEF 825: A DOUBT ABOUT WHAT WAS HEARD IS ASKED NOW OR NEVER.
        heard_why = await asyncio.to_thread(_hearing_ground, ctx.store, ctx, question,
                                            why or "", payload.get("cites"), key,
                                            about_hearing)
        if heard_why:
            return {"ok": False, "status": "refused", "reason": heard_why,
                    "error": HEARING_REFUSED}
        #: BRIEF 957: WHAT THE QUESTION'S PREMISE RESTS ON, the closed field,
        #: judged by code (12-11: thirteen questions on one reply's invented
        #: diary). Its own words alone are refused; a guess is kept, the row's
        #: `rests_on` saying so (the question is a line it may ask him, and
        #: asserts nothing).
        verdict = await asyncio.to_thread(
            mind_own_word.gate, ctx.store, site=SITE_NOTE_CURIOSITY, text=question,
            rests_on=arguments.get(mind_own_word.FIELD),
            ref=str(arguments.get(mind_own_word.REF_FIELD) or ""))
        if verdict["outcome"] == mind_own_word.REFUSED:
            return {"ok": False, "status": "refused", "reason": verdict["why"],
                    "error": OWN_WORD_REFUSED}
        payload.update(mind_own_word.row_fields(verdict))
        entry = dict(_base(ctx, "note_curiosity"))
        entry.update({"key": key, **{k: v for k, v in payload.items() if k != "last_seen"}})

        def write() -> dict[str, Any]:
            stored = _upsert_state(ctx.store, key, dict(payload),
                                   carry=CURIOSITY_CARRIED)
            _append_ledger(ctx.store, source, entry)
            _file_question_on_its_page(ctx.store, key, stored)
            return stored

        try:
            stored = await asyncio.to_thread(write)
        except Exception as exc:  # noqa: BLE001
            log.warning("note_curiosity could not write %s", key, exc_info=True)
            return {"ok": False, "error": f"could not note that: {type(exc).__name__}: {exc}"}
        return {
            "ok": True,
            "key": key,
            "status": CURIOSITY_STATUS_OPEN,
            "times": stored["times"],
            "note": "noted as an open question.",
        }

    async def think_over(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 859 (1): his long-tail ask, kept (`mind.asked.ask`) citing the
        turn this run answers; or, with `drop`, the one he took back."""
        from mind import asked as mind_asked

        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, THINK_OVER_PARAMETERS["properties"])
            what = _text(arguments, "what")
            why = _text(arguments, "why", required=False)
            subject = _text(arguments, "subject", required=False)
            dropping = _bool(arguments, "drop")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        run_id = str(ctx.run_id or "")
        vectors = None
        if not dropping:
            #: BRIEF 859d (a): his ask and every held ask's lines, embedded in
            #: one call, so a repeat joins the one held and writes no twin.
            from ..mind_loop import line_repeat

            try:
                lines = await asyncio.to_thread(mind_asked.held_lines, ctx.store, what=what,
                                                subject=subject or "")
            except Exception:  # noqa: BLE001 - no lines is no repeat judged
                lines = []
            vectors = await line_repeat.text_vectors(getattr(ctx, "gateway", None), lines)

        def work() -> dict[str, Any]:
            turn = None
            row: Mapping[str, Any] = {}
            if run_id:
                rows = ctx.store.query("turns", where={"run_id": run_id, "role": "user"},
                                       order="id desc", limit=1)
                row = rows[0] if rows else {}
                turn = row.get("id") if row else None
            now = time.time()
            if dropping:
                item = mind_asked.drop(ctx.store, what=what, why=why or "", now=now,
                                       turn=turn)
                if item is None:
                    return {"ok": False, "status": "refused", "error": THINK_OVER_NONE}
                return {"ok": True, "key": mind_asked.key_of(item), "status": "dropped",
                        "note": THINK_OVER_DROPPED}
            outcome, item = mind_asked.ask(
                ctx.store, what=what, why=why or "", turn=turn, run_id=run_id,
                session=str(ctx.session_id or ""), now=now, by=mind_asked.BY_TOOL,
                subject=subject or "", said=str(row.get("text") or ""), vectors=vectors,
                his_notes=mind_asked.his_lines_before(ctx.store, row) if row else ())
            if item is None:
                return {"ok": False, "error": "could not keep that"}
            note = (THINK_OVER_JOINED if outcome == "joined"
                    else THINK_OVER_REOPENED if outcome == "reopened" else THINK_OVER_KEPT)
            return {"ok": True, "key": mind_asked.key_of(item), "status": outcome,
                    "note": note.format(what=mind_asked.display(item)[:160])}

        try:
            return await asyncio.to_thread(work)
        except Exception as exc:  # noqa: BLE001
            log.warning("think_over could not keep %r", what, exc_info=True)
            return {"ok": False, "error": f"could not keep that: {type(exc).__name__}: {exc}"}

    async def start_project(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 915: he hands it a project (`mind.projects.hand`) on his own
        voice or web turn, his words checked to be in it (882's rule)."""
        from mind import projects as mind_projects

        from ..row_keys import HIS_TURN_SOURCES
        from .mute import words_in_turn

        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, START_PROJECT_PARAMETERS["properties"])
            his_words = _text(arguments, "his_words")
            subject = _text(arguments, "subject")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        his_text = tuple(getattr(ctx, "his_text", ()) or ())
        if not his_text or getattr(ctx, "turn_source", None) not in HIS_TURN_SOURCES:
            log.info("start_project: refused on run %s (not a reply to his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_turn",
                    "error": START_PROJECT_NOT_HIS_TURN}
        if not words_in_turn(his_words, his_text):
            log.info("start_project: refused on run %s (his_words not in his turn)",
                     getattr(ctx, "run_id", "?"))
            return {"ok": False, "refused": True, "status": "not_his_words",
                    "error": START_PROJECT_NOT_HIS_WORDS}
        run_id = str(ctx.run_id or "")

        def work() -> dict[str, Any]:
            rows = ctx.store.query("turns", where={"run_id": run_id, "role": "user"},
                                   order="id desc", limit=1) if run_id else []
            row = rows[0] if rows else {}
            got = mind_projects.hand(
                ctx.store, subject=subject, his_words=his_words, turn=row.get("id"),
                said=str(row.get("text") or his_text[0]), run_id=run_id, now=time.time())
            if got.get("status") == mind_projects.HAND_REFUSED:
                return {"ok": False, "refused": True, "status": "refused",
                        "error": f"not started: {got.get('why')}"}
            note = (START_PROJECT_JOINED if got["status"] == mind_projects.HAND_JOINED
                    else START_PROJECT_STARTED)
            return {"ok": True, "status": got["status"], "goal": got["goal"],
                    "page": got["page"], "note": note.format(title=got["title"][:160])}

        try:
            return await asyncio.to_thread(work)
        except Exception as exc:  # noqa: BLE001
            log.warning("start_project could not start %r", subject, exc_info=True)
            return {"ok": False, "error": f"could not start that: {type(exc).__name__}: {exc}"}

    # 5 s each: a keyed `set` plus an `append` is two single-statement commits
    # on local NVMe. The budget is a backstop against a locked database, not a
    # working allowance.
    #
    # **And `expected_s` stays at its 0.0 default, so none of the three is
    # announced** (task 12, closing addition 3). `prompts/TOOLS.md` says so in
    # the same words -- "Skip it for the instant ones (`remember_fact`,
    # `mark_moment`, `note_curiosity`)" -- and it is the whole reason the
    # announce rule is a threshold on a measured cost rather than "every tool
    # gets a line": a robot that says "one moment" before filing a fact the
    # person just told it is narrating its own bookkeeping.
    async def _recall_page(ctx: Any, page: Mapping[str, Any], *, query: str,
                           since: str | None, depth: str) -> dict[str, Any]:
        """TOPIC PAGES (3.7): the answer when `about` names a page. A READ:
        the page row and its members' own rows, nothing written but the
        call's own counting row."""
        if page.get("forgotten"):
            return {"ok": True, "found": 0, "memories": [], "note": PAGE_FORGOTTEN_NOTE}
        budget = story_budget(getattr(ctx, "turn_source", None))
        from mind import page_cards

        note = ""
        if depth == PAGE_DEPTH_CARD and not page_cards.has_card(page):
            #: Born today: its card is the night's to write. Its rows are
            #: there now, and the answer says which it is.
            depth, note = PAGE_DEPTH_ROWS, PAGE_NO_CARD_NOTE
        try:
            if depth == PAGE_DEPTH_HISTORY:
                #: 3.3's ladder: the history level is up to about 3,000 tokens,
                #: and the note below names the budget that cut it (546).
                budget = min(budget, page_cards.HISTORY_TOKENS)
                lines, cut = await asyncio.to_thread(
                    page_cards.history_lines, ctx.store, page, since=since,
                    budget=budget)
                counts = {PAGE_DEPTH_HISTORY: len(lines)}
                if not lines:
                    note = "nothing about this page has changed or been set aside yet."
            elif depth == PAGE_DEPTH_CARD:
                lines = await asyncio.to_thread(recall_page_card, ctx.store, page,
                                                since=since)
                counts, cut = {PAGE_DEPTH_CARD: len(lines)}, 0
            else:
                lines, counts, cut = await asyncio.to_thread(
                    recall_page_rows, ctx.store, page, since=since, budget=budget)
        except Exception as exc:  # noqa: BLE001 - a read never costs the turn
            log.warning("recall_memory: the page could not be read", exc_info=True)
            return {"ok": False, "error": repr(exc)}
        #: BRIEF 566: the robot's own findings on the subject that the page
        #: does not keep, after its rows and inside the same budget. One the
        #: page keeps is the page's line already: returned once, by the page.
        found: list[str] = []
        try:
            from ..context import findings as findings_mod
            from ..context.blocks import approx_tokens

            words = query or str(page.get("name") or "")
            vector = await _query_vector(ctx, words)
            room = budget - sum(approx_tokens(x) for x in lines)
            candidates = await asyncio.to_thread(
                _recall_findings, ctx.store, words, vector, since, {},
                carried=sorted(findings_mod.carried_by(page)))
            for text in candidates:
                cost = approx_tokens(text)
                if cost > room:
                    cut += 1
                    continue
                room -= cost
                found.append(text)
        except Exception:  # noqa: BLE001 - the page's answer stands without them
            log.warning("recall_memory: the findings beside the page were not read",
                        exc_info=True)
        if found:
            counts = {**counts, "finding": len(found)}
            lines = _with_heading([*lines, *found], found)
        with contextlib.suppress(Exception):
            await asyncio.to_thread(
                _append_ledger, ctx.store, source,
                {**_base(ctx, "recall_memory"), "query_chars": len(query), "kind": "any",
                 "since": bool(since), "until": False, "about": True, "page": True,
                 "depth": depth, "cut": cut, "budget": budget,
                 "hits": len(lines), "by_kind": counts, "at": _now()})
        out: dict[str, Any] = {"ok": True, "found": len(lines) - int(bool(found)),
                               "memories": lines,
                               "page": str(page.get("name") or page.get("id") or ""),
                               "depth": depth}
        #: BRIEF 762 (O1): the page's position, APART FROM THE CARD, and only
        #: once tested: an untested position is never spoken.
        from mind import position as mind_position

        held = mind_position.recall_lines(page)
        if held:
            out["position"] = held
        #: BRIEF 914 (d): the projects worked on this page, each plan with
        #: its stages' states, and a finished one's piece whole.
        try:
            from mind import projects as mind_projects

            worked = await asyncio.to_thread(mind_projects.recall_lines, ctx.store, page)
        except Exception:  # noqa: BLE001 - the page's answer stands without it
            log.warning("recall_memory: the page's projects were not read", exc_info=True)
            worked = []
        if worked:
            out["project"] = worked
        notes = [note] if note else []
        if cut:
            notes.append(f"{cut} more not shown (over the {budget}-token budget); "
                         "narrow it with since")
        elif not lines and depth != PAGE_DEPTH_HISTORY:
            notes.append("nothing is kept on that yet.")
        if notes:
            out["note"] = " ".join(notes)
        return out

    async def _recall_him(ctx: Any, *, query: str, about: str,
                          since: str | None) -> dict[str, Any]:
        """BRIEF 669: `about` naming him before his page has a card: what is
        kept of him, composed from the existing legs. His standing facts
        (`_recall_facts`, ranked by `query` when one is given), then the
        cards of the pages of his life (`his_subject_cards`). A READ: nothing
        written but the call's own counting row."""
        def read() -> tuple[list[str], dict[str, int]]:
            counts = {"fact": 0, PAGE_DEPTH_CARD: 0}
            lines = _recall_facts(ctx.store, query, about, since, counts)
            cards = his_subject_cards(ctx.store, query)
            counts[PAGE_DEPTH_CARD] = len(cards)
            return (lines + cards)[:RECALL_MAX_LINES], counts

        try:
            lines, counts = await asyncio.to_thread(read)
        except Exception as exc:  # noqa: BLE001 - a read never costs the turn
            log.warning("recall_memory: what is kept of him was not read", exc_info=True)
            return {"ok": False, "error": repr(exc)}
        with contextlib.suppress(Exception):
            await asyncio.to_thread(
                _append_ledger, ctx.store, source,
                {**_base(ctx, "recall_memory"), "query_chars": len(query), "kind": "any",
                 "since": bool(since), "until": False, "about": True, "page": False,
                 "him": True, "hits": len(lines), "by_kind": counts, "at": _now()})
        out: dict[str, Any] = {"ok": True, "found": len(lines), "memories": lines}
        if not lines:
            out["note"] = empty_note(query=query, about=about, kind="any", since=since,
                                     until=None, held=0, first_day=None)
        return out

    async def _recall_memory_read(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """TASK 254: ask a question of your own memory. A READ, and the only one.

        **THREE LEGS, AND THEY DO NOT HAVE THE SAME REACH. This is the
        finding step 0 turned up and it is stated here because a caller
        cannot see it.**

        * `conversation` goes through `context.recall.recall()`, which is
          **scoped to THIS SESSION by rule** (`docs/rules/brain-core.md` §8;
          `recall()` REFUSES `session_id=None` since task 185 step 1 and has
          no escape hatch, because the firewall used to be switched off by an
          argument being absent). So this leg cannot reach a conversation
          from last week. The brief's own example -- "when did Ryan last
          mention the kitchen tap?" -- is answered by the FACT leg if he was
          recorded saying it, and not by this one.
        * `fact` reads `state` rows by the `fact.<who>.<kind>.<slug>` grammar.
          **Cross-session**, because a fact is not something a session said.
        * `moment` reads LEDGER rows. **The brief says `state` for moments and
          that is not where they are**: `mark_moment` appends
          `event: mark_moment` to the ledger and writes no state row and no
          key. Facts and curiosities are the keyed ones.

        So "search my memory" reaches everything the robot was TOLD and
        everything it MARKED, and of what was merely said it reaches only
        this conversation. That is the rule working as written rather than a
        gap to close here, and it is the honest answer to give a reader who
        expects otherwise.

        **NOTHING IS WRITTEN BUT THE CALL'S OWN ROW, AND IT KEEPS LENGTHS.**
        The query is the model's words about Ryan's life; the row carries its
        LENGTH and the hit count, which is what step 4's read needs and all
        it needs.
        """
        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            #: THE SAME GUARD THE THREE WRITERS TAKE (task 77 Part C), and a
            #: read needs it MORE rather than less: a write from a foreign
            #: session adds a row somebody can delete, where a read hands
            #: that session Ryan's facts. "A read is not an act" is the
            #: brief's rule about the ROBOT-STARTED-TURN forbidden set, which
            #: is a different question from whose session this is.
            log.info("recall_memory: refused, session %r is not the robot's",
                     getattr(ctx, "session_id", None))
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, recall_parameters["properties"])
            query = _text(arguments, "query", required=False)
            about = _text(arguments, "about", required=False)
            kind = _enum(arguments, "kind", recall_kinds, "any")
            since = _date(arguments, "since")
            until = _date(arguments, "until") if story_recall else None
            #: **317: `query` IS OPTIONAL FOR `day` AND `week` AND REQUIRED
            #: FOR EVERYTHING ELSE**, which no `required` list can say. A
            #: `day` or `week` call with neither a term nor a bound is a
            #: schema error and not a dump of the autobiography.
            #: TOPIC PAGES (3.7): `about` naming a page is answered from the
            #: page, and then no query is needed. Only under the default
            #: kind: a named kind keeps its own leg and `about`'s old meaning.
            #: `depth` is validated HERE, at the tool boundary: an unknown
            #: value, `depth` without `about`, and `depth` for a page that is
            #: not kept are each a refusal the model can read.
            asked_depth = arguments.get("depth") not in (None, "")
            depth = _enum(arguments, "depth", PAGE_DEPTHS, PAGE_DEPTH_CARD)
            if asked_depth and not about:
                raise SchemaError("depth needs about: name the person or subject "
                                  "to read")
            if asked_depth and kind != "any":
                raise SchemaError("depth goes with about alone; leave kind out")
            page = None
            from mind import pages as mind_pages

            #: BRIEF 669: him, by name. His page is read like any page once
            #: its first card is written; until then the answer is composed
            #: from what is kept of him (`_recall_him`), never a refusal.
            him = (bool(about) and kind == "any"
                   and mind_pages.person_id(about) == mind_pages.PRIMARY)
            if about and kind == "any":
                page = await asyncio.to_thread(mind_pages.lookup, ctx.store, about)
            if asked_depth and page is None and not him:
                #: BRIEF 669 (2): the next call is unambiguous, so it is made
                #: here: no page answers, so the name is the search, over
                #: everything (an `about` no page answers names no `<who>`).
                asked_depth, depth = False, PAGE_DEPTH_CARD
                query, about = (f"{about} {query}" if query else about), ""
            if kind in STORY_KINDS and story_recall:
                if not query and since is None and until is None:
                    raise SchemaError(
                        f"{kind} needs a query, a date range (since and/or "
                        f"until), or both; give one")
            elif not query and page is None and not him:
                raise SchemaError("query is required; give the words to look for, or "
                                  "about naming a person or subject")
            if since and until and until < since:
                raise SchemaError("until is before since; swap them")
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}

        if him:
            from mind import page_cards

            if page is None or page.get("forgotten") or not page_cards.has_card(page):
                return await _recall_him(ctx, query=query, about=about, since=since)
        if page is not None:
            return await _recall_page(ctx, page, query=query, since=since, depth=depth)

        #: **BRIEF 403: A DAY OR A WEEK ASKED FOR IS RETURNED WHOLE.** Whole
        #: when the kind is `day` or `week`, when the query names a day, a
        #: week or a weekday (`_direct_span`, which then becomes the range,
        #: intersected with any `since`/`until` given), or when a range is
        #: asked for under `any`. The ten-line cut stays for a mixed search.
        #: 406: on the ROBOT's day, so "yesterday" at 03:30 is the day before
        #: the one it is still in, and a weekday counts from that day too.
        span = (_direct_span(query, _today())
                if story_recall and kind in (*STORY_KINDS, "any") else None)
        story_since, story_until, story_query = since, until, query
        if span is not None:
            story_since = max(p for p in (since, span[0]) if p)
            story_until = min(p for p in (until, span[1]) if p)
            story_query = ""
        whole = story_recall and (kind in STORY_KINDS or span is not None
                                  or (kind == "any" and bool(since or until)))
        story: dict[str, Any] = {"cut_days": 0, "cut_weeks": 0, "tokens": 0,
                                 "fell_back": False, "cut_stamped": 0}
        #: 406: his turn 6k, every other 2.5k (`story_budget`).
        budget = story_budget(getattr(ctx, "turn_source", None))
        #: BRIEF 566: the findings leg's query vector, made here on the loop
        #: (the gateway's embed is async) before the legs go to a thread.
        vector = await _query_vector(ctx, query) if kind == "any" and query else None
        found: list[str] = []

        def _read() -> tuple[list[str], dict[str, int]]:
            lines: list[str] = []
            counts = {"fact": 0, "moment": 0, "conversation": 0,
                      "day": 0, "week": 0, "thread": 0, "made": 0, "finding": 0,
                      "feeling": 0}
            if kind in ("fact", "any"):
                lines += _recall_facts(ctx.store, query, about, since, counts)
            if kind in ("moment", "any"):
                lines += _recall_moments(ctx.store, source, query, since, counts)
            #: BRIEF 945 (b): its feelings about its own circumstances, where
            #: its own notes are read; only on a query (no query, no leg).
            if kind in ("moment", "any") and query:
                lines += _recall_feelings(ctx.store, query, since, counts)
            if kind in ("made", "any"):
                lines += _recall_made(ctx.store, query, since, counts)
            #: BRIEF 566: what it looked up itself, ranked with the other
            #: legs inside the same ten lines; under its own heading.
            if kind == "any" and query:
                found[:] = _recall_findings(ctx.store, query, vector, since, counts)
                lines += found
            if kind in ("conversation", "any"):
                lines += _recall_turns(
                    ctx.store, source, query, ctx.session_id, counts,
                    robot_label=robot_label)
                #: BRIEF 715 (7): his words on the live session, all days,
                #: FIRST, so the ten-line cut never drops what he said.
                if query:
                    lines[:0] = _recall_his_words(ctx.store, query, counts)
            lines = lines[:RECALL_MAX_LINES]
            if not story_recall or kind not in (*STORY_KINDS, "any"):
                return lines, counts
            if story_since and story_until and story_until < story_since:
                return lines, counts
            if whole:
                days, story["cut_days"], story["cut_weeks"] = _recall_story_whole(
                    ctx.store, kind, story_query, story_since, story_until,
                    counts, budget=budget)
                ranged = kind in STORY_KINDS and bool(story_since or story_until)
                #: 446 (a): THE DATE IS THE LOOKUP, THE WORDS ONLY FILTER. A
                #: ranged day or week search whose words keep nothing gives
                #: the range's notes back, and the answer says so (the
                #: 2026-11-12 02:16:45Z call found 0 on a day the archive held).
                if not days and story_query and ranged:
                    days, story["cut_days"], story["cut_weeks"] = _recall_story_whole(
                        ctx.store, kind, "", story_since, story_until,
                        counts, budget=budget)
                    story["fell_back"] = bool(days)
                from ..context.blocks import approx_tokens

                story["tokens"] = sum(approx_tokens(d) for d in days)
                #: 446 (6), decision 168: after the note, what was remembered
                #: in those robot-days, inside RECALL_MAX_LINES, note first.
                if ranged:
                    stamped = _recall_day_stamped(
                        ctx.store, source, story_since, story_until, counts)
                    room = max(0, RECALL_MAX_LINES - len(days))
                    story["cut_stamped"] = max(0, len(stamped) - room)
                    days = days + stamped[:room]
                return lines + days, counts
            #: **STILL LAST, AND NO LONGER CROWDED OUT** (decision 125 ranked
            #: the days lowest; 403 keeps them a share): the other legs give
            #: up lines until the days hold `STORY_RESERVE_LINES` of the ten.
            days = _recall_episodes(
                ctx.store, kind, query, since, until, counts)
            keep = RECALL_MAX_LINES - min(STORY_RESERVE_LINES, len(days))
            lines = lines[:keep]
            return lines + days[:RECALL_MAX_LINES - len(lines)], counts

        try:
            lines, counts = await asyncio.to_thread(_read)
        except Exception as exc:  # noqa: BLE001 - a read never costs the turn
            log.warning("recall_memory failed", exc_info=True)
            return {"ok": False, "error": repr(exc)}

        with contextlib.suppress(Exception):
            await asyncio.to_thread(
                _append_ledger, ctx.store, source,
                {**_base(ctx, "recall_memory"),
                 #: THE LENGTH AND THE COUNTS. Never `query`, never `about`
                 #: (a roster key is a person), never a line of the answer.
                 "query_chars": len(query), "kind": kind,
                 "since": bool(since), "until": bool(until),
                 "about": bool(about),
                 #: 403: whether the days came whole, whether the query
                 #: named a day/week/weekday, what the budget cut, and the
                 #: whole answer's size. Counts, never which day.
                 "whole": whole, "direct": span is not None,
                 "cut": story["cut_days"] + story["cut_weeks"],
                 "story_tokens": story["tokens"],
                 #: 446: whether the words fell back to the date, and how
                 #: many day-stamped lines the line cap left out.
                 "fell_back": story["fell_back"],
                 "cut_remembered": story["cut_stamped"],
                 #: 406: the budget this call was given (6000 or 2500).
                 "budget": budget,
                 "hits": len(lines), "by_kind": counts, "at": _now()})

        extra: dict[str, Any] = {}
        if whole:
            extra["cut_days"] = story["cut_days"]
            cut = story["cut_days"] + story["cut_weeks"]
            if cut:
                parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in
                         ((story["cut_days"], "day"), (story["cut_weeks"], "week"))
                         if n]
                extra["note"] = (
                    f"{' and '.join(parts)} more not shown (over the "
                    f"{budget}-token budget); ask for them "
                    "by date or with a narrower since/until")
            if story["cut_stamped"]:
                extra["cut_remembered"] = story["cut_stamped"]
            if story["fell_back"]:
                what = EMPTY_KIND_NAMES.get(kind, kind)
                lead = (f"'{query}' matched nothing in your {what} "
                        f"{_span_words(story_since, story_until)}; here is what "
                        "those days hold.")
                extra["note"] = f"{lead} {extra['note']}" if "note" in extra else lead
        #: BRIEF 445 (6), 442's ruling: a miss NAMES what was searched, so the
        #: model cannot read an empty list as a fact about the world.
        #: 446 (5): for the days and weeks it also says whether notes are
        #: held in the span (the words missed) or the span is before the
        #: first day note, read from `mind.episodic` once.
        if not lines:
            held, first_day = 0, None
            if story_recall and kind in (*STORY_KINDS, "any"):
                with contextlib.suppress(Exception):
                    held, first_day = await asyncio.to_thread(
                        story_notes, ctx.store, kind, story_since, story_until)
                if not (story_since or story_until) and kind == "any":
                    held = 0
            extra["note"] = empty_note(query=query, about=about, kind=kind,
                                       since=story_since, until=story_until,
                                       held=held, first_day=first_day)
        return {"ok": True, "found": len(lines), "memories": _with_heading(lines, found),
                **extra,
                #: SAID IN THE ANSWER AND NOT ONLY IN A DOCSTRING, because the
                #: model is the reader who would otherwise conclude from an
                #: empty result that nothing was ever said. 317 adds the two
                #: episodic levels BY NAME and says where they rank, for the
                #: same reason the reach caveat is here.
                "scope": SCOPE_LINE if story_recall else SCOPE_LINE_NO_STORY}

    async def recall_memory(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """TASK 254's read (`_recall_memory_read`), and BRIEF 741b (1): the
        rows its lines came from, by id and standing, handed to the registry
        for the call's ledger row (`registry.RETURNED_RESULT_KEY`; the model
        never sees them). Each leg notes the row behind the line it renders
        (`_note_ref`); a line no leg noted (a day's note, a card) names none."""
        from .registry import RETURNED_RESULT_KEY

        got: dict[str, dict[str, Any]] = {}
        token = _RETURNED.set(got)
        try:
            out = await _recall_memory_read(arguments, ctx)
        finally:
            _RETURNED.reset(token)
        if isinstance(out, dict) and out.get("ok"):
            out[RETURNED_RESULT_KEY] = [got[x] for x in out.get("memories") or ()
                                        if isinstance(x, str) and x in got]
        return out

    async def on_my_mind(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 641 (3): the open questions, goals and findings, bounded,
        optionally on one `topic`. Its one argument is validated HERE, at the
        boundary: anything but a short phrase is refused in its own words."""
        from ..context.invited import mind_contents

        try:
            _unknown(arguments, ("topic",))
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        topic = arguments.get("topic")
        if topic is not None and (not isinstance(topic, str) or not topic.strip()
                                  or len(topic) > MIND_TOPIC_CHARS):
            return {"ok": False, "error": MIND_BAD_TOPIC}
        return await asyncio.to_thread(mind_contents, ctx.store, topic=topic,
                                       now=time.time())

    return [
        Tool(
            name="recall_memory",
            description=(RECALL_DESCRIPTION if story_recall
                         else RECALL_DESCRIPTION_NO_STORY),
            parameters=recall_parameters,
            executor=recall_memory,
            timeout_s=10.0,
            #: **NOT ANNOUNCED, AND `expected_s` IS WHAT DECIDES IT.** The
            #: announce rule reads `expected_s > SLOW_TOOL_S` (1 s), never
            #: `timeout_s` -- the first is what this costs, the second is
            #: the budget before it is abandoned, and conflating them would
            #: have made every tool with a generous budget announce.
            #:
            #: This is local SQLite and no model call: a prefix scan of
            #: `state`, a bounded ledger read, and `recall()`'s LEXICAL legs
            #: -- the same work the automatic block does on every turn
            #: inside its own deadline. 0.3 s is the honest figure for the
            #: cost, not the ceiling.
            #:
            #: And the behaviour is right as well as the number: "one
            #: moment, checking" before looking something up in your own
            #: memory is the absurdity `enrol_face`'s comment names, in the
            #: middle of being asked whether you remember.
            expected_s=0.3,
            family=FAMILY,
            #: THE FAMILY'S FIRST `read_only=True`. It changes nothing in the
            #: world, so a robot-started turn may call it -- the forbidden set
            #: is about acts.
            read_only=True,
        ),
        Tool(
            name="remember_fact",
            description=REMEMBER_DESCRIPTION,
            parameters=REMEMBER_PARAMETERS,
            executor=remember_fact,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        #: BRIEF 447. A write (marks a `fact.*` row), quiet like the others.
        Tool(
            name="forget_fact",
            description=FORGET_DESCRIPTION,
            parameters=FORGET_PARAMETERS,
            executor=forget_fact,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        Tool(
            name="mark_moment",
            description=MARK_DESCRIPTION,
            parameters=MARK_PARAMETERS,
            executor=mark_moment,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        Tool(
            name="note_curiosity",
            description=CURIOSITY_DESCRIPTION,
            parameters=CURIOSITY_PARAMETERS,
            executor=note_curiosity,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        #: BRIEF 859 (1). A write (`state.mind.asked`), quiet like the others.
        Tool(
            name=THINK_OVER_TOOL,
            description=THINK_OVER_DESCRIPTION,
            parameters=THINK_OVER_PARAMETERS,
            executor=think_over,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        #: BRIEF 915. A write (`state.mind.goals`, the subject's page): he
        #: hands it a project; beside his ask, which is not one.
        Tool(
            name=START_PROJECT_TOOL,
            description=START_PROJECT_DESCRIPTION,
            parameters=START_PROJECT_PARAMETERS,
            executor=start_project,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        #: BRIEF 641 (3). Read-only: local SQLite, no model call, not announced.
        Tool(
            name=MIND_TOOL,
            description=MIND_DESCRIPTION,
            parameters=MIND_PARAMETERS,
            executor=on_my_mind,
            timeout_s=5.0,
            expected_s=0.1,
            family=FAMILY,
            read_only=True,
        ),
        #: BRIEF 445. A write (`state.mind.intentions`), so not read-only: the
        #: inner life's own plans reach the same writer through its WONDER
        #: line (`inner_life.apply_effects`), not through this tool.
        Tool(
            name="intend",
            description=INTEND_DESCRIPTION,
            parameters=INTEND_PARAMETERS,
            executor=intend,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
        #: BRIEF 513. A write (`state.mind.intentions`), quiet like `intend`.
        Tool(
            name="task",
            description=TASK_DESCRIPTION,
            parameters=TASK_PARAMETERS,
            executor=task,
            timeout_s=5.0,
            family=FAMILY,
            read_only=False,
        ),
    ]


def build_forget_person(config: ToolsConfig) -> Tool:
    """BRIEF 550: his "forget <person>", built and tested but NOT OFFERED TO
    THE MODEL: planning's ruling (b) on 550 lands it unwired, so `build`
    leaves it out and the tool inventory stays at 12. Its executor is
    `people.forget`'s one caller; nothing in the registry reaches it until it
    is wired (then: a `Tool` in `build`, the inventory, the prompt's tool table,
    the inventory doc and a `test_tool_contracts` Promise row)."""
    source = config.memory_ledger_source
    sessions = tuple(config.memory_sessions or ())

    def _mine(ctx: Any) -> bool:
        return not sessions or str(getattr(ctx, "session_id", "") or "") in sessions

    def _base(ctx: Any, event: str) -> dict[str, Any]:
        return {"event": event, "family": FAMILY, "run_id": ctx.run_id,
                "session_id": ctx.session_id}

    async def forget_person(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        """BRIEF 550: his "forget <person>" -- `people.forget`'s one caller (unwired)."""
        from mind import interests as mind_interests
        from mind import pages as mind_pages
        from mind import people as mind_people

        from ..row_keys import HIS_TURN_SOURCES

        if ctx.store is None:
            return {"ok": False, "error": "memory unavailable (no store)"}
        if not _mine(ctx):
            return {"ok": False, "status": "refused", "error": NOT_MY_SESSION}
        try:
            _unknown(arguments, FORGET_PERSON_PARAMETERS["properties"])
            who = _text(arguments, "who")
            why = _text(arguments, "why", required=False)
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        pid = mind_pages.person_id(who)
        if not pid or pid == mind_pages.PRIMARY or mind_people.is_stranger_key(who):
            return {"ok": False, "status": "refused", "error": FORGET_NOT_A_PERSON}
        if ctx.turn_source not in HIS_TURN_SOURCES:
            log.info("forget_person: refused, the turn is %r, not his", ctx.turn_source)
            return {"ok": False, "status": "refused", "error": FORGET_NOT_HIS}

        def work() -> dict[str, Any]:
            store = ctx.store
            state = mind_interests.load(store)
            entry = mind_interests.by_id(state, pid)
            names = [who, *(mind_pages.page_names(entry) if entry is not None else ())]
            refused = asked_to_forget(store, str(ctx.run_id or ""), names)
            if refused:
                return {"ok": False, "status": "refused", "error": refused}
            today = _today()
            facts = []
            for row in store.query("state", {"key": {"like": f"fact.{pid}.%"}}):
                payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
                key = str(row.get("key") or "")
                if is_fact_key(key) and payload.get("fact") and fact_in_force(payload, today):
                    facts.append(key)
            for key in facts:
                _withdraw(store, source, key, _base(ctx, FACT_RETRACTED_EVENT),
                          status=FACT_RETRACTED, why=why or f"forget {who}")
            report: dict[str, Any] = {}
            record = mind_people.forget(store, who, now=time.time(), report=report)
            _append_ledger(store, source, {**_base(ctx, FORGET_PERSON_EVENT), "who": who,
                                           "person": pid, "why": why, "record": record,
                                           "page": bool(report.get("page")),
                                           "facts": facts,
                                           "questions": list(report.get("questions") or ())})
            gone = [p for p in (
                "their record" if record else "",
                "their page" if report.get("page") else "",
                f"{len(facts)} fact{'' if len(facts) == 1 else 's'}" if facts else "",
                (f"{len(report.get('questions') or ())} question"
                 f"{'' if len(report.get('questions') or ()) == 1 else 's'}")
                if report.get("questions") else "") if p]
            said = (f"Forgotten {who}: " + ", ".join(gone) if gone
                    else f"Forgotten {who}: there was nothing kept about them")
            return {"ok": True, "forgotten": who, "record": record,
                    "page": bool(report.get("page")), "facts": facts,
                    "questions": list(report.get("questions") or ()),
                    "said": said + ". Nothing about them will be recalled again."}

        try:
            return await asyncio.to_thread(work)
        except Exception as exc:  # noqa: BLE001 - a refused write is a fact
            log.warning("forget_person could not forget %s", pid, exc_info=True)
            return {"ok": False, "error": f"could not forget them: {type(exc).__name__}: {exc}"}

    return Tool(name="forget_person", description=FORGET_PERSON_DESCRIPTION,
                parameters=FORGET_PERSON_PARAMETERS, executor=forget_person, timeout_s=5.0,
                family=FAMILY, read_only=False)
