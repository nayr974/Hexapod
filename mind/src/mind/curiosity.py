"""Curiosity: the questions the robot is holding, and what happens to them.

`docs/rules/mind-faculties.md` s11, and s4.5's `curiosity` integrator. Task 20
Part B.4 builds the engine; the decay commit task 18 built moved in here beside
the live operations it belongs with, and `residents.decay_curiosities` is now a
thin forward so the 300 s job and its tests keep their name.

WHAT LIVES HERE. s11's four live operations -- `add`, `spike`, `progress`,
`resolve` -- the near-duplicate reinforce and the resolved-frivolous refractory
that guard `add`, the render that publishes `top_question`/`top_salience`, and
the nightly faculty that runs s4.5's one model call. The row shape and its
readers/writers stay in `residents.py`: a curiosity row is the memory tool's
key (`curiosity.<slug>`) and more than this module writes one.

WHAT IS DELIBERATELY OFF BY DEFAULT. The resolved-frivolous refractory (#31)
has knob default 0, and s11 says what that means: "0 = OFF, default -> fully
inert". It is built because the rule is a rule, not because it should be on.

THE STANDALONE `run` IS NOT HERE. s11: "the standalone model `run` is not
scheduled (becoming's `integrate_curiosity` replaced it)". The model call in
this module is s4.5's integrator, which is that replacement.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    cas_row,
    decay,
    epoch,
    forget_row,
    iso,
    read_state,
    row_writer,
    save_guarded,
    settle_findings,
    slug,
    truncate,
    write_state,
)
from .residents import (
    ACTIVE_CAP,
    ARM_SALIENCE,
    BUDGET_NAMES,
    BUDGET_OFFERED_PER_TICK,
    CURIOSITY_CLOSED,
    CURIOSITY_PREFIX,
    DECAY_STATE,
    DURABLE_ABANDON_S,
    DURABLE_OFFERED_PER_TICK,
    EPHEMERAL_ABANDON_S,
    EPHEMERAL_CAP,
    EPHEMERAL_HALFLIFE_S,
    GLANCE_CAP,
    KIND_FIELD,
    KIND_QUESTION,
    KIND_SOURCES,
    KNOWN_FIXTURE,
    REFLECTIVE_CAP,
    RESOLVED_STATUSES,
    SALIENCE_HALFLIFE_D,
    curiosity_budget,
    curiosity_key,
    curiosity_kind,
    drop_curiosity,
    known_fixture,
    read_curiosities,  # noqa: F401 - re-exported: read as `curiosity.read_curiosities`
    read_live_curiosities,
    read_resolved_curiosities,
)
from .residents import (
    WRITER as ROW_WRITER,
)
from .residents import (
    _raw as _raw_row,
)

log = logging.getLogger("mind.curiosity")

WRITER = "mind.curiosity"
#: **THE SOURCE IS THIS MODULE'S OWN DECLARED CONSTANT, AND BRIEF 195 SAID
#: `mind`.** Deviation recorded in results 195 with its reason: there is NO
#: `source='mind'` anywhere in this tree, and every faculty's ledger source is
#: named for the FACULTY -- `mood`, `loom`, `belief`, `becoming`, `replay`,
#: `social`, `integration`. Taking the brief literally would mint a source
#: named for the PACKAGE, and a reader censusing curiosity's rows would look
#: where curiosity's other rows are.
#:
#: This constant was DECLARED AND NEVER USED until now (the only reference in
#: the file was its own assignment) -- a small instance of the family this
#: week keeps turning up, a name with no writer. The event names carry the
#: faculty, so a census of `memory` separates them by `$.event`.
LEDGER_SOURCE = "memory"
DECAY_EVENT = "curiosity.decay"
DROP_EVENT = "curiosity.drop"

#: s11, Ephemeral: "spike to 0.95".
SPIKE_SALIENCE = 0.95
#: s11, Ephemeral: "promoted to durable at 2 spikes" -- 3 -> 2 on 2026-06-13,
#: "so a genuinely RECURRING wondering sticks sooner".
PROMOTE_SPIKES = 2
#: s11, Near-dup reinforce: ">= 2 content keywords at containment >= 0.6".
NEAR_DUP_MIN_KEYWORDS = 2
NEAR_DUP_CONTAINMENT = 0.6
#: s11, Progress: "log ring 4".
PROGRESS_LOG = 4
#: s11, Resolved-frivolous refractory: "cap 40".
REFRACTORY_CAP = 40
#: s11's knob, "default 0 = off". Seconds.
REFRACTORY_KNOB = "iv_curiosity_refractory_s"
#: s11, Triggers: "open-vocab ... `refractory_s` (default 3600)".
TRIGGER_REFRACTORY_S = 3600.0
#: s11, Render.
RENDER_STATE = "mind.curiosity"
#: s11, Resolve: "nudges mood (0.15, 0.05)", "emotes happy 0.2"; Progress: "a
#: real step emotes curious 0.15". Carried verbatim.
RESOLVE_MOOD = (0.15, 0.05)
#: BRIEF 626: the source the resolve's nudge and emote carry on the mood row
#: (rule 32's `curiosity` half-life, 30 minutes).
MOOD_SOURCE = "curiosity"
RESOLVE_EMOTE = ("happy", 0.2)
PROGRESS_EMOTE = ("curious", 0.15)
#: s11, Resolve: "a person-about curiosity notes into `people.py` with warm 0.05".
RESOLVE_PERSON_WARM = 0.05

OPEN_STATUSES = ("open", "pursuing")
CLOSED_STATUSES = CURIOSITY_CLOSED
RESOLVED = "resolved"

#: Words that carry no topic. Kept small on purpose: s11's rule is "open-vocab
#: ... no fixed taxonomy" (the 2026-06-15 SEV-bind realignment), so this is a
#: stopword list, not a vocabulary.
_STOPWORDS = frozenset(
    "a an and are as at be but by can could did do does for from has have how i if in is it "
    "its me my of on or should that the their them then there they this to was we what when "
    "where which who why will with would you your".split()
)


# ------------------------------------------------------------------ helpers


def keywords(text: str) -> set[str]:
    """The content words of a question, for the near-duplicate rule."""
    return {w for w in slug(text).split() if w and w not in _STOPWORDS and len(w) > 2}


def containment(a: set[str], b: set[str]) -> float:
    """|a & b| / |smaller|. s11's "containment", not Jaccard: a short question
    fully inside a longer one is a duplicate of it, and Jaccard would score
    that pair low for the length difference alone."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


#: **BRIEF 625: A QUESTION AGES ONLY WHILE IT COULD HAVE BEEN ASKED.** The
#: chain of the questions armed on 11-23 and 11-24: 104 of 211 were archived
#: `ephemeral untouched 3 h` before anything put them to him, and 78 % of the
#: time they aged he was away, the mute was on, or the robot rested. The decay
#: pass now reads whether he could be asked (`askable`: a known person present
#: in perception's room row and the mute off); while he cannot, a row's want
#: and its staleness are HELD -- no decay, no step toward an abandon -- and the
#: row says so (`HELD_FIELD`), so every reader of `decayed_salience` holds it
#: too. Pressure only (decisions 83, 187): nothing here counts, caps or times
#: out; the held seconds are the row's own age clock standing still.
HELD_FIELD = "held"
#: Seconds since the last touch the row spent held, and the touch they were
#: measured from, so a new touch (a re-arm, a spike, progress) starts it over
#: without any writer knowing about the hold.
HELD_S_FIELD = "held_s"
HELD_TOUCH_FIELD = "held_touch"
#: How fresh perception's room row must be to say he is here:
#: `brain.room_sight.ROOM_FRESH_S`, the window the brain's own presence readers
#: use, held equal by test (`mind` does not import `brain`).
ASKABLE_ROOM_FRESH_S = 360.0
#: The mute's row: `brain.body.mute`'s `state.mute`, a bare boolean.
MUTE_STATE_KEY = "mute"


def muted(store: StoreLike) -> bool:
    """Is the mute on? `state.mute`'s bare boolean (`brain.body.mute.muted_from_row`'s
    reading); no row, or an unreadable one, is not a mute."""
    try:
        row = store.get("state", MUTE_STATE_KEY)
    except Exception:  # noqa: BLE001 - a read must never kill a pass
        return False
    return isinstance(row, Mapping) and "json" in row and bool(row["json"])


def resting(store: StoreLike, now: float) -> bool:
    """BRIEF 625b: is the robot resting -- `state.rest`'s `resting`, fresh
    (`gate.REST_FRESH_S`), `mind_say`'s reading of the row. A stale or
    missing row is not rest."""
    from .gate import REST_FRESH_S

    try:
        row = (store.get("state", "rest") or {}).get("json")
    except Exception:  # noqa: BLE001 - unreadable is not resting
        return False
    if not isinstance(row, Mapping) or row.get("resting") is not True:
        return False
    at = epoch(row.get("ts"))
    return at is not None and now - at <= REST_FRESH_S


def askable(store: StoreLike, now: float, *,
            room_fresh_s: float = ASKABLE_ROOM_FRESH_S) -> bool:
    """BRIEF 625: could a question be put to him now -- a known person present
    (`reach_out.present` over `state.room_now`), the mute off, and (625b) the
    robot not resting. A stale or missing room row is nobody present, so the
    want holds."""
    from .common import read_room
    from .reach_out import present

    try:
        here = present(read_room(store), now=now, fresh_s=room_fresh_s)
    except Exception:  # noqa: BLE001 - unreadable is nobody to ask
        return False
    return bool(here) and not muted(store) and not resting(store, now)


def held_s(row: Mapping[str, Any]) -> float:
    """Seconds held since the row's last touch (0 once a touch has moved it)."""
    if row.get(HELD_TOUCH_FIELD) != touched_at(row):
        return 0.0
    return max(0.0, as_float(row.get(HELD_S_FIELD), 0.0))


def age(row: dict[str, Any], now: float, *, could_ask: bool) -> dict[str, Any]:
    """BRIEF 625: one decay step on `row`, in place, and the row.

    The interval since the last pass ages the row only when he could be asked
    now AND could at the last pass (`HELD_FIELD` false); otherwise the want is
    kept as it stood and the interval is added to the held seconds, which the
    staleness rules subtract. A straddled interval is held: the error is one
    pass and toward keeping the question.
    """
    last = as_float(row.get("last_decay_ts"), as_float(row.get("last_touched_ts"), now))
    dt = max(0.0, now - last)
    if could_ask and row.get(HELD_FIELD) is not True:
        row["salience"] = round(decayed_salience(row, now), 6)
    else:
        row["salience"] = round(as_float(row.get("salience"), ARM_SALIENCE), 6)
        row[HELD_S_FIELD] = round(held_s(row) + dt, 3)
        row[HELD_TOUCH_FIELD] = touched_at(row)
    row[HELD_FIELD] = not could_ask
    row["last_decay_ts"] = now
    return row


def decayed_salience(row: Mapping[str, Any], now: float) -> float:
    """Salience decayed to `now` without committing it, and WITHOUT habituation.

    BRIEF 367: this is what the decay commit writes back (`decay_curiosities`).
    Habituation is a recovering multiplier on top of it and is never committed
    into the stored number, or a glance acted on once would stay halved for good.
    BRIEF 625: a row the last pass HELD (he could not be asked) reads as it
    stands until a pass finds him askable again.
    """
    if row.get(HELD_FIELD) is True:
        return as_float(row.get("salience"), ARM_SALIENCE)
    last = as_float(row.get("last_decay_ts"), as_float(row.get("last_touched_ts"), now))
    dt = max(0.0, now - last)
    salience = as_float(row.get("salience"), ARM_SALIENCE)
    half = EPHEMERAL_HALFLIFE_S if row.get("ephemeral") else SALIENCE_HALFLIFE_D * 86400.0
    return decay(salience, 0.0, half, dt)


def effective_salience(row: Mapping[str, Any], now: float) -> float:
    """Salience decayed to `now`, times its habituation (brief 367 (3a)).

    The render, the ranking (`armed`), the budgets' reading and the gate's
    `candidates` all read through here rather than the stored number, so a
    curiosity the robot has just acted on is quieter EVERYWHERE at once.
    """
    return decayed_salience(row, now) * habituation_factor(row, now)


#: BRIEF 367 (3a): ACTING ON A CURIOSITY SPENDS IT. Each delivered act on a
#: curiosity -- and each raise of an agenda item drawn from one (its
#: `agenda.Item.store_key` is the curiosity's key) -- multiplies its effective
#: salience by this, recovering linearly to 1 over `HABITUATION_RECOVERY_S`.
HABITUATION_ENV = "BRAIN_SOCIAL_CURIOSITY_HABITUATION"
DEFAULT_HABITUATION = 0.5
HABITUATION_RECOVERY_S = 86400.0
#: The row's two fields: the multiplier as stamped, and when.
HABITUATION_FIELD = "habituation"
HABITUATED_AT_FIELD = "habituated_at"


def habituation(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_SOCIAL_CURIOSITY_HABITUATION`, default 0.5, read at call time.

    A value outside (0, 1] or unparsable is the default: 0 would kill a
    curiosity for a day on one glance and above 1 would make acting LOUDER.
    """
    import os

    source = os.environ if env is None else env
    raw = str(source.get(HABITUATION_ENV) or "").strip()
    if not raw:
        return DEFAULT_HABITUATION
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_HABITUATION
    return value if 0.0 < value <= 1.0 else DEFAULT_HABITUATION


def habituation_factor(row: Mapping[str, Any], now: float) -> float:
    """The row's habituation multiplier at `now`: 1.0 for a row never acted on.

    Linear recovery from the stamped multiplier back to 1 over 24 h, on the
    caller's clock -- so a test drives it by passing `now`.
    """
    stamped = row.get(HABITUATION_FIELD)
    at = row.get(HABITUATED_AT_FIELD)
    if not isinstance(stamped, (int, float)) or isinstance(stamped, bool):
        return 1.0
    if not isinstance(at, (int, float)) or isinstance(at, bool):
        return 1.0
    base = max(0.0, min(1.0, float(stamped)))
    elapsed = max(0.0, float(now) - float(at))
    recovered = min(1.0, elapsed / HABITUATION_RECOVERY_S)
    return base + (1.0 - base) * recovered


def habituate(store: StoreLike, key: str, *, now: float) -> float | None:
    """Spend a curiosity: its multiplier now, times the knob. Never raises.

    Returns the new multiplier, or None when `key` is not an open curiosity.
    Touches neither `salience` nor `last_touched_ts`: being acted on is not
    being thought about, so it must not keep a stale glance from abandonment.
    """
    try:
        knob = habituation()
        got: dict[str, float] = {}

        def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None or not is_open(row):
                return None
            got["new"] = habituation_factor(row, now) * knob
            row[HABITUATION_FIELD] = round(got["new"], 6)
            row[HABITUATED_AT_FIELD] = round(float(now), 3)
            return row

        #: BRIEF 546: a compare-and-set (`common.cas_row`), so a spend never
        #: writes a row the other process resolved meanwhile back to open.
        if cas_row(store, str(key or ""), change, writer=ROW_WRITER) is None:
            return None
        _render(store, now)
        return got["new"]
    except Exception:  # noqa: BLE001 - a missed spend never costs the act
        log.warning("curiosity: %s could not be habituated", key, exc_info=True)
        return None


def is_open(row: Mapping[str, Any]) -> bool:
    return str(row.get("status") or "open") in OPEN_STATUSES


def open_rows(store: StoreLike, *, cache: dict[str, Any] | None = None
              ) -> list[tuple[str, dict[str, Any]]]:
    """Every open row, LESS any the seen-activity ledger minted from a null
    observation (brief 396): "No activity observed." is nothing to wonder
    about, so it is no candidate, no arm and no render, whether or not the
    retraction has archived it yet.

    BRIEF 648: read as the live rows (`residents.read_live_curiosities`),
    never the whole ledger: `is_open` is the same predicate the store's
    narrowing applies, and it is kept here so a double that does not narrow
    still answers the same rows.

    BRIEF 808: with a `cache` (the agenda collect's, `agenda.collect_cache`)
    the rows are read ONCE into it (`open_rows_one_read`) and every caller
    in that collect is handed that read, each row a copy of its own."""
    from .seen_activity import is_null_mint

    if cache is not None:
        if OPEN_ROWS_CACHE not in cache:
            cache[OPEN_ROWS_CACHE] = open_rows_one_read(store)
        rows: Sequence[tuple[str, dict[str, Any]]] = [
            (k, dict(r)) for k, r in cache[OPEN_ROWS_CACHE]]
    else:
        rows = read_live_curiosities(store)
    return [(k, r) for k, r in rows if is_open(r) and not is_null_mint(r)]


#: **BRIEF 808: THE OPEN ROWS IN ONE ROW, BY A SEEK.** The agenda's topics
#: and pursuit each read every open curiosity row (1,011 of 3,924 on 12-05)
#: one row at a time, and beside the brain's busy threads each row waits for
#: the GIL back (799c): 13 s and 6.4 s of the collect. Now one collect reads
#: them once, as ONE aggregate row (807's `pages._ONE_READ_SQL` form), and
#: hands both that read. Nothing is capped: every open row is in it. The
#: read is `state_curiosity_status` (0028) by its expression -- spelled
#: EXACTLY as `brain.store.store._EXPR_COLUMNS` spells it, or the index is
#: lost silently -- with the `curiosity.` key RANGE beside it: on gx10-1's
#: own statistics the store's `LIKE` read (`residents.curiosity_where`)
#: plans `SCAN state USING INDEX sqlite_autoindex_state_1`, the whole table;
#: this one plans `SEARCH state USING INDEX state_curiosity_status
#: (<expr>=? AND key>? AND key<?)`.
OPEN_ROWS_CACHE = "curiosity_open"
RESOLVED_ROWS_CACHE = "curiosity_resolved"
STATUS_EXPR = "coalesce(nullif(json_extract(json, '$.status'), ''), 'open')"


def _status_one_read(statuses: Sequence[str]) -> tuple[str, tuple[str, ...]]:
    return ("SELECT json_group_array(json_array(key, json(json))) FROM state "
            f"WHERE {STATUS_EXPR} IN ({', '.join('?' for _ in statuses)}) "
            "AND key >= ? AND key < ?",
            (*statuses, CURIOSITY_PREFIX, CURIOSITY_PREFIX[:-1] + "/"))


OPEN_ONE_READ: tuple[str, tuple[str, ...]] = _status_one_read(OPEN_STATUSES)
#: And the rows he answered, which both faculties also read whole once each
#: has a row to raise (`topics.answered_twin`'s pool): the same one read.
RESOLVED_ONE_READ: tuple[str, tuple[str, ...]] = _status_one_read(RESOLVED_STATUSES)


def _one_read(store: StoreLike, read: tuple[str, tuple[str, ...]], fallback: Any
              ) -> list[tuple[str, dict[str, Any]]]:
    read_sql = getattr(store, "read_sql", None)
    if read_sql is None:
        return fallback(store)
    try:
        got = read_sql(*read)
        pairs = json.loads((got[0][0] if got else "[]") or "[]")
    except Exception:  # noqa: BLE001 - the many-row read is the way back
        return fallback(store)
    return sorted(((str(k), v) for k, v in pairs if isinstance(v, dict)),
                  key=lambda kv: kv[0])


def open_rows_one_read(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 808: `read_live_curiosities(store)` in one row (`OPEN_ONE_READ`):
    the same rows, by key. A store without `read_sql`, or a row whose json is
    not JSON, reads the many-row way instead. Never raises."""
    return _one_read(store, OPEN_ONE_READ, read_live_curiosities)


def resolved_rows(store: StoreLike, *, cache: dict[str, Any] | None = None
                  ) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 808: `read_resolved_curiosities(store)`; with a collect's `cache`,
    read once into it in one row (`RESOLVED_ONE_READ`), each row a copy."""
    if cache is None:
        return read_resolved_curiosities(store)
    if RESOLVED_ROWS_CACHE not in cache:
        cache[RESOLVED_ROWS_CACHE] = _one_read(store, RESOLVED_ONE_READ,
                                               read_resolved_curiosities)
    return [(k, dict(r)) for k, r in cache[RESOLVED_ROWS_CACHE]]


#: **BRIEF 443: A NEAR-DUPLICATE RE-ARMS THE OPEN ROW INSTEAD OF MINTING.**
#: A new question of any origin whose content words (`keywords`: the
#: refractory's slug tokens, stop words out) overlap an OPEN row's by MORE THAN
#: HALF (`containment`) re-arms that row. 438's #13/#14, minted 45 minutes apart
#: under two hash keys, score 0.565 -- under the 0.6 of 309's arm dedup and
#: 369's topic join, which is how both were written.
REARM_OVERLAP = 0.5
REARM_EVENT = "curiosity.rearmed"


def near_open(store: StoreLike, question: str, *, now: float,
              exclude: Sequence[str] = ()) -> tuple[str, float] | None:
    """BRIEF 443: the open row a new question near-duplicates, and the score.

    The best match strictly above `REARM_OVERLAP`, sharing at least
    `NEAR_DUP_MIN_KEYWORDS` words (one shared word is not a subject). A glance
    is no match either way -- its key IS its label and every glance shares its
    template words with every other (`topics.is_topic` excludes it for the same
    reason) -- and neither is an arm past its shelf life or a merged row.
    """
    from .residents import is_glance
    from .topics import MERGED_INTO_FIELD

    words = keywords(question)
    if len(words) < NEAR_DUP_MIN_KEYWORDS:
        return None
    skip = {str(k) for k in exclude}
    best: tuple[str, float] | None = None
    for key, row in open_rows(store):
        if key in skip or is_glance(key, row) or row.get(MERGED_INTO_FIELD):
            continue
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            continue
        #: BRIEF 697 B: a faculty arm's thought (`thought`) is a reading of
        #: it beside the line to him it is asked by; the better one counts.
        for text in (row.get("question"), row.get("thought")):
            other = keywords(str(text or ""))
            if len(words & other) < NEAR_DUP_MIN_KEYWORDS:
                continue
            score = containment(words, other)
            if score > REARM_OVERLAP and (best is None or score > best[1]):
                best = (key, score)
    return best


#: **BRIEF 697c (1): A REPEAT REINFORCES.** 697 B's second sort found 18 %
#: of its names near-duplicates: the faculties wrote short lines to him and
#: wrote the same one again in other words ("Did you find the headphones
#: under the desk?"), which no word-overlap bar above catches. A new line to
#: him whose MEANING is near an open item's line -- cosine of 707's
#: embedder's vectors (bge-small, in process), made at minting
#: (`brain.mind_loop.line_repeat`) -- reinforces that item (`rearm`: `times`
#: + 1, which 707's taste reads) and mints nothing; the pass row says what it
#: joined. No count caps anything. THE BAR is the labelled sample's: 107 pairs
#: of the sort's lines, each with its nearest earlier line, labelled by hand
#: (rule first), scored at every hundredth; 0.87 has the fewest errors (7
#: repeats missed, 6 different lines joined), the tie with 0.84 going to the
#: higher bar because a wrong join loses a line (bench/697c/bar697c.json).
LINE_REPEAT_BAR = 0.87
WHY_REPEAT = "a repeat of an open item's line"
#: **BRIEF 854b: A REPEAT IS THE SAME QUESTION.** A page's gap is minted as
#: "About <topic>: <question>" (or "To ask him about <topic>: <statement>",
#: `page_cards.question_for`, the only producer of a fixed head on an
#: agenda line), and the head alone lifts two different questions on one
#: topic past the bar (855's dry run: 45 of 71 merges were "About Mussolini's
#: Racial Laws: which clauses..." against "...: legal status after 1944?").
#: Two lines are repeats only when the whole lines AND the lines with their
#: head removed (`question_of`) are both at or over the same bar. A line with
#: no head is its own question: judged as before. The head is cut at its
#: FIRST ": " (a topic name with a colon in it, "Magic: The Gathering", keeps
#: the rest of its name; the question's own words are never cut).
LINE_HEAD_RE = re.compile(r"^(?:About|To ask him about) [^?\n]{1,120}?: (?=\S)")


def question_of(line: str) -> str:
    """854b: `line` without its producer's fixed head, or `line` itself."""
    text = str(line or "")
    found = LINE_HEAD_RE.match(text)
    return text[found.end():] if found else text


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    num = sum(float(x) * float(y) for x, y in zip(a, b, strict=False))
    den = (sum(float(x) * float(x) for x in a) * sum(float(y) * float(y) for y in b)) ** 0.5
    return num / den if den else 0.0


def repeat_of(store: StoreLike, line: str, vectors: Mapping[str, Sequence[float]] | None,
              *, now: float, exclude: Sequence[str] = ()) -> tuple[str, float, str] | None:
    """697c (1): the OPEN row whose line `line` repeats, the cosine and that
    row's line, or None. `vectors` maps a line's words to its vector (the new line and the
    open rows' questions, made by the brain at minting); a row whose line has
    no vector, a glance, a merged row and an arm past its shelf life are not
    compared. The best at or over `LINE_REPEAT_BAR`."""
    from .residents import is_glance
    from .topics import MERGED_INTO_FIELD

    #: BRIEF 854: the brain's `HeldVectors` carries each new line's cosine
    #: with every held line from one matrix product; a plain mapping is
    #: compared pair by pair. The rule and the bar are the same either way.
    cosine = getattr(vectors, "cosine", None)
    mine = (vectors or {}).get(str(line or ""))
    if mine is None or len(mine) == 0:
        return None
    skip = {str(k) for k in exclude}
    best: tuple[str, float, str] | None = None
    for key, row in open_rows(store):
        if key in skip or is_glance(key, row) or row.get(MERGED_INTO_FIELD):
            continue
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            continue
        question = str(row.get("question") or "")
        score = _line_cosine(vectors, cosine, str(line or ""), question)
        if score is None or score < LINE_REPEAT_BAR:
            continue
        #: BRIEF 854b: and the questions without their heads, at the same bar
        #: (no second vector, no repeat judged).
        mine_q, theirs_q = question_of(str(line or "")), question_of(question)
        if (mine_q, theirs_q) != (str(line or ""), question):
            asked = _line_cosine(vectors, cosine, mine_q, theirs_q)
            if asked is None or asked < LINE_REPEAT_BAR:
                continue
        if best is None or score > best[1]:
            best = (key, score, question)
    return best


def _line_cosine(vectors: Mapping[str, Sequence[float]] | None, cosine: Any, a: str,
                 b: str) -> float | None:
    if callable(cosine):
        got = cosine(a, b)
        return None if got is None else float(got)
    va, vb = (vectors or {}).get(a), (vectors or {}).get(b)
    if va is None or vb is None or len(va) == 0 or len(vb) == 0:
        return None
    return _cosine(va, vb)


def open_lines(store: StoreLike, now: float) -> list[str]:
    """697c (1): the open rows' lines a new line is compared with (the words
    `repeat_of` looks up), for the brain to embed."""
    out = []
    for _key, row in open_rows(store):
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            continue
        text = str(row.get("question") or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def rearm(store: StoreLike, key: str, *, now: float, origin: str, writer: str,
          score: float | None = None) -> bool:
    """BRIEF 443: `times` + 1, `last_touched_ts`, the new origin on `why`.

    One `curiosity.rearmed` ledger row, counts and kinds only.
    """
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or not is_open(row):
            return None
        row["times"] = max(as_int(row.get("times")), 1) + 1
        row["last_touched_ts"] = now
        why = str(row.get("why") or "").strip()
        row["why"] = f"{why}; {origin}" if why else str(origin)
        return row

    #: BRIEF 545: a compare-and-set, so a resolve in between is never
    #: written back to open; the ledger row follows the write that landed.
    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return False
    append_ledger(store, LEDGER_SOURCE, {
        "event": REARM_EVENT, "family": LEDGER_SOURCE, "key": key, "origin": str(origin),
        "times": row["times"], "score": None if score is None else round(float(score), 4),
        "at": iso(now)}, writer=writer)
    return True


def reroute(store: StoreLike, key: str, via: str, *, now: float) -> bool:
    """TOPIC PAGES (3.6): an OPEN question's route, changed (a lookup was
    tried and the gap is still there, so it may be asked of him). The row
    keeps everything else; `pursuit.route_of` reads the field. False when the
    row is not open or already on that route."""
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or not is_open(row) or str(row.get("resolve_via") or "") == via:
            return None
        row["resolve_via"] = truncate(via, 40)
        row["last_touched_ts"] = now
        return row

    #: BRIEF 545: a compare-and-set (`common.cas_row`): the night's reroute
    #: never writes a question the brain resolved meanwhile back to open.
    return cas_row(store, key, change, writer=ROW_WRITER) is not None


def retire(store: StoreLike, key: str, *, now: float, by: int, why: str,
           kind: str = "retracted") -> bool:
    """CURIOSITY'S OWN RETIREMENT (brief 408; 396's `_retire_curiosity` body,
    moved here). An open row is archived as `kind` through residents' drop,
    whose `curiosity.drop` ledger row comes with it; a row ALREADY closed
    keeps its status and its own archive reason and only gains the stamp.
    Either way the row gains `retracted_by` (the ledger row that retired it)
    and `retracted_why`. NEVER deletes. Idempotent: a row already stamped is
    left alone. Returns whether it acted."""
    from . import residents

    try:
        got = store.get("state", key)
    except Exception:  # noqa: BLE001 - an unreadable row is retired next time
        return False
    row = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(row, Mapping) or row.get("retracted_by") is not None:
        return False
    stamp = {"retracted_by": int(by), "retracted_why": why}
    if is_open(row):
        residents.drop_curiosity(store, key, now, kind, fields=stamp)
        return True

    def change(now_row: dict[str, Any] | None) -> dict[str, Any] | None:
        if now_row is None or now_row.get("retracted_by") is not None:
            return None
        return {**now_row, **stamp}

    #: BRIEF 546: the closed row's stamp, a compare-and-set.
    stamped = cas_row(store, key, change, writer=residents.WRITER) is not None
    if stamped:
        #: BRIEF 943 (c1): its findings leave the standing index with it.
        settle_findings(store, writer=residents.WRITER, keys=[key])
    return stamped


def armed(store: StoreLike, now: float, *, limit: int) -> list[dict[str, str]]:
    """The ARMED curiosities, highest effective salience first, up to `limit`.

    BRIEF 364: lifted from 354's `Activities._armed_curiosities`, so relief and
    `mind_say` offer ONE reading of "armed" rather than two: `open_rows`
    (status `open` or `pursuing`) less any whose `expires_at` has passed
    (`residents.live_arms`' clause). `{"key", "question"}` each.
    """
    live = []
    for key, row in open_rows(store):
        expires = epoch(row.get("expires_at"))
        if expires is None or now < expires:
            live.append((key, row))
    live.sort(key=lambda kr: -effective_salience(kr[1], now))
    out: list[dict[str, str]] = []
    for key, row in live:
        question = str(row.get("question") or row.get("text") or "").strip()
        if question:
            out.append({"key": key, "question": question})
        if len(out) >= limit:
            break
    return out


#: Below this a question is not worth raising at all; it is the pressure
#: floor's value, so a candidate and a pressure entry disappear together.
PRESSURE_FLOOR_VALUE = 0.05

#: **SALIENCE IS 0 TO 1; THE GATE'S VALUE IS 0 TO 8** (design section 7: "`value` in
#: cost units: ... curiosity 0-8 ..."). TASK 139.1: this multiplier is the conversion,
#: and until it existed `candidates` below passed the raw salience -- a value eight
#: times too small, which made a curiosity candidate UNABLE TO ACT AT ALL.
#:
#: The arithmetic that found it, from results 139 section 3: rung 2 costs 3.0 and the
#: gate's `act_p` is `(1 + gain) x value`, so at a lone present person's gain of 0.25 a
#: raw salience of at most 1.0 gave `act_p` at most 1.25 against a floor of 3.0. Every
#: curiosity was refused on `cost`, every time, on every box -- and it was invisible
#: until task 139 built the junction, because each earlier task tested its own piece
#: with values it chose. The same family as the 8/14 rung-cost error.
#:
#: What it means at 8: a freshly armed question (`ARM_SALIENCE` 0.5) is worth 4.0, so
#: `act_p` 5.0 clears rung 2's 3.0 and it can ask; one decayed below salience 0.3 is
#: worth under 2.4 and cannot. That threshold is the point of the scale -- a fresh
#: question earns a vocal bid and a stale one does not -- and it is a STARTING VALUE
#: like every other number in section 7, to be moved on evidence.
VALUE_PER_SALIENCE = 8.0


def candidates(store: StoreLike, now: float,
               scene: Mapping[str, Any] | None = None) -> list[Any]:
    """TASK 136 D1: this faculty's open questions, as `Candidate`s.

    ONE PER OPEN CURIOSITY, valued at its DECAYED salience -- `effective_salience`
    and not the stored number, because the render and the budgets already read
    through it and a third reading of the same quantity is how two of them drift --
    **converted into the gate's units by `VALUE_PER_SALIENCE`** (task 139.1; before it
    this passed the raw salience and no curiosity could ever clear rung 2's cost).

    THE TARGET IS A PERSON ONLY WHEN THERE IS EXACTLY ONE. A question has no
    target of its own: it is about the world, and it becomes about a person only
    when there is one person to ask. With nobody present, or with two, the
    candidate carries `None` and the gate decides what an untargeted curiosity is
    worth -- which is honest about the ambiguity rather than picking the first
    roster key, and that pick is exactly the kind of invented join this repo has
    paid for.

    **NO WORDS LEAVE HERE.** The candidate's `why` is the curiosity's KEY, a slug,
    because a `social.act` row carries no text and the question itself is Ryan's.
    """
    from .candidates import Candidate
    from .pursuit import live_opportunity

    people = []
    if isinstance(scene, Mapping):
        people = [p.get("who") for p in (scene.get("people") or [])
                  if isinstance(p, Mapping) and p.get("who")]
    target = people[0] if len(people) == 1 and isinstance(people[0], str) else None
    out: list[Any] = []
    rows_by_key: dict[str, tuple[str, dict[str, Any]]] = {}
    #: BRIEF 625b: with no known person here, a HELD row's kept strength is
    #: kept for him, so it drives no wordless act (`Gate._gain` is only 0
    #: for nobody; the gate itself does not ask who is there).
    known_here = any(isinstance(w, str) and w.startswith("id:") for w in people)
    for key, row in open_rows(store):
        rows_by_key[str(key)] = (key, row)
        if row.get(HELD_FIELD) is True and not known_here:
            continue
        salience = effective_salience(row, now)
        if salience < PRESSURE_FLOOR_VALUE:
            continue
        #: THE CONVERSION INTO THE GATE'S UNITS (task 139.1). The floor above is tested
        #: on the SALIENCE, not the converted value, because `PRESSURE_FLOOR_VALUE` is
        #: the pressure ledger's own floor in salience units -- converting first would
        #: silently move it by eight.
        value = salience * VALUE_PER_SALIENCE
        out.append(Candidate(
            source="curiosity", target=target, value=value,
            #: **RUNG 2, EXACTLY, and the gate will perform exactly this** -- `lowest_rung`
            #: is a floor in its name and the rung in its use, so a question is a rung-2 act
            #: or nothing. It was `min(2, RUNG_MAX_BUILT)`, which was always 2 and whose
            #: constant has been deleted; a question wants more than a glance (rung 0 cannot
            #: ask anything) and speech is the agenda's to request, not curiosity's.
            lowest_rung=2, why=str(key),
            #: BRIEF 367 (1): THE CAUSE TRAVELS FROM ITS SOURCE. `store_key` is
            #: the row this act is ON (so the act can habituate it), and
            #: `why_text` is what drew it, in the row's own words: the thing it
            #: is about where the writer named one (`topic` from `arm_curiosity`, a
            #: glance's label; `about` from `add`), else
            #: its question. Never invented: "" when the row has neither.
            meta={"store_key": str(key), "why_text": _why_text(row),
                  #: BRIEF 449 (2): A LIVE OPPORTUNITY MAKES THIS ACT A LOOK at
                  #: the label that matched (`mind.pursuit`); `perform` reads
                  #: the row, not this, so a held candidate is a look too.
                  **_look_meta(live_opportunity(row, now=now))}))
    #: HIGHEST VALUE FIRST, so a gate that takes the head of the list takes the
    #: loudest question rather than whichever row the store returned first.
    ranked = sorted(out, key=lambda c: -c.value)
    #: **BRIEF 568: WHAT THE GATE IS OFFERED PER TICK, CHOSEN BY WANT.** The
    #: durable class has no archive cap any more, so this is the bound the 8
    #: really kept: at most `DURABLE_OFFERED_PER_TICK` of the durable rows (his
    #: questions, the page's) are priced at each occasion, the most wanted.
    #: The rest stay ARMED and are offered when their want passes one of
    #: these -- the one acted on is spent (`habituate`), and the decay moves
    #: the others. BRIEF 590: and so for every class
    #: (`BUDGET_OFFERED_PER_TICK`): none is archived by count any more, so
    #: each offers its most wanted, a view of the class and not a cut of it.
    kept: list[Any] = []
    offered: dict[str, int] = {}
    for candidate, (key, row) in ((c, rows_by_key[c.why]) for c in ranked):
        budget = curiosity_budget(key, row)
        if offered.get(budget, 0) >= BUDGET_OFFERED_PER_TICK[budget]:
            continue
        offered[budget] = offered.get(budget, 0) + 1
        kept.append(candidate)
    return kept


def _look_meta(opportunity: Mapping[str, Any] | None) -> dict[str, str]:
    if not opportunity:
        return {}
    return {"route": "look", "look_at": str(opportunity.get("label") or "")}


def _why_text(row: Mapping[str, Any]) -> str:
    """What drew the robot to this curiosity, as the row's writer put it."""
    for name in ("topic", "about", "question", "text"):
        value = row.get(name)
        if isinstance(value, str) and value.strip():
            return truncate(value.strip(), 200)
    return ""


def _refractory_s(store: StoreLike) -> float:
    """s11's knob. Default 0, which is off, which is the shipped state."""
    try:
        row = store.get("knobs", REFRACTORY_KNOB)
    except Exception:  # noqa: BLE001
        return 0.0
    if not row:
        return 0.0
    # `knobs` keeps its value in a top-level `value` column, not in `json`.
    return max(0.0, as_float(row.get("value"), 0.0))


# --------------------------------------------------------------------- add

#: BRIEF 457: the origins whose `add` goes through 443's overlap check -- his
#: and the robot's live wondering, and the subconscious's `wonder` (a
#: near-duplicate of an open row re-arms it).
#: TOPIC PAGES (3.6) -> BRIEF 545: a page's missing line (`origin="page"`)
#: is NOT checked. Its question is a frame with the page's name in it
#: ("About Allison: ..."), so every gap of one page shared two words with the
#: first and re-armed it (the templated mints' reason below); the same gap is
#: re-armed by its own key each night.
NEAR_CHECKED_ORIGINS = ("live", "subconscious")


def add(
    store: StoreLike,
    question: str,
    *,
    now: float | None = None,
    about: str = "",
    resolve_via: str = "",
    salience: float = ARM_SALIENCE,
    ephemeral: bool = False,
    origin: str = "live",
    triggers: Mapping[str, Any] | None = None,
    cites: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """s11's `add`, with the near-duplicate reinforce and the refractory.

    BRIEF 457: `cites` -- the rows that started the question (the
    subconscious's `wonder` names its starting rows by table and id), kept on
    the row when given.

    Returns `{action, key}` where `action` is `added`, `reinforced` or
    `dropped`. The two guards are why this is not a bare write:

    * **Near-duplicate reinforce.** "an ephemeral add sharing >= 2 content
      keywords at containment >= 0.6 with an open question reinforces it
      instead of adding" -- review 3.5's "4 slots = 1 question". Only an
      ephemeral add reinforces; a durable add is a deliberate act and is
      allowed to stand beside a similar one.
    * **Resolved-frivolous refractory (#31).** A question resolved with nothing
      learned should not come straight back. Off by default.
    """
    now = time.time() if now is None else now
    question = truncate(str(question or "").strip(), 300)
    if not question:
        return {"action": "dropped", "why": "empty question", "key": ""}
    #: BRIEF 638 (4): A QUESTION HE HAS ANSWERED IS NOT ASKED AGAIN, by any
    #: origin. One his answer already covers is dropped; a new question on
    #: the topic asks something the answer does not hold, and goes through.
    covered = answered(store, question)
    if covered:
        return {"action": "dropped", "why": f"he already answered it ({covered})",
                "key": ""}

    words = keywords(question)
    if ephemeral:
        dropped = _refractory_hit(store, question, words, now)
        if dropped:
            return {"action": "dropped", "why": dropped, "key": ""}
        for key, row in open_rows(store):
            if not row.get("ephemeral"):
                continue
            other = keywords(str(row.get("question") or ""))
            if len(words & other) >= NEAR_DUP_MIN_KEYWORDS and \
                    containment(words, other) >= NEAR_DUP_CONTAINMENT:
                spike(store, key, now=now)
                return {"action": "reinforced", "key": key}

    #: BRIEF 545: A RESOLVED QUESTION IS NEVER WRITTEN OVER, by any caller.
    #: Its answer and the turn that gave it are the record. The same words
    #: asked again still come back (s11: "goes straight through" unless the
    #: refractory holds it), on the next key of theirs (`<slug>-2`, ...),
    #: beside the resolved row; an archived or abandoned row is re-opened
    #: fresh by its words, as before.
    key, existing = _slot_for(store, question)
    if not key:
        return {"action": "dropped", "why": "every key of these words is resolved",
                "key": ""}
    if existing is not None and is_open(existing):
        spike(store, key, now=now)
        return {"action": "reinforced", "key": key}
    #: BRIEF 445 (7): 443's overlap check on this writer too -- a LIVE
    #: question (his, or the robot's own wondering) whose words overlap an open
    #: row's by more than half re-arms it. A templated mint (`rhythm`,
    #: `seen_activity`) is not checked: its question is a sentence frame with
    #: the subject slotted in, so every mint shares the frame's words with
    #: every other (the glance's reason in `near_open`), and 381's four mints a
    #: day would collapse into one.
    near = (near_open(store, question, now=now, exclude=(key,))
            if str(origin or "live") in NEAR_CHECKED_ORIGINS else None)
    if near is not None and rearm(store, near[0], now=now, origin=str(origin or "live"),
                                  writer=WRITER, score=near[1]):
        return {"action": "rearmed", "key": near[0]}

    row = {
        "question": question,
        "about": str(about or ""),
        "resolve_via": str(resolve_via or ""),
        "salience": round(float(salience), 6),
        "status": "open",
        "ephemeral": bool(ephemeral),
        #: **295 STEP 1: HIS QUESTION SAYS SO ON ITS OWN ROW.** This writer
        #: is the live path's `add` -- what he asked and what the robot
        #: wondered out loud -- and nothing it writes is ever an arm. Before
        #: 295 the only thing that could answer was the key's spelling, and
        #: `curiosity_key("loom weaving")` is `curiosity.loom-weaving`.
        KIND_FIELD: KIND_QUESTION,
        "origin": str(origin or "live"),
        "spikes": 0,
        "log": [],
        "created_at": iso(now),
        "last_touched_ts": now,
        "last_decay_ts": now,
        "triggers": dict(triggers or {}),
    }
    if cites:
        row["cites"] = [dict(c) for c in cites]

    def create(now_row: dict[str, Any] | None) -> dict[str, Any] | None:
        if now_row is not None and (is_open(now_row)
                                    or str(now_row.get("status") or "") == RESOLVED):
            return None
        return row

    #: BRIEF 545: a compare-and-set against the row as read: one another
    #: writer opened or resolved meanwhile is not written over.
    if cas_row(store, key, create, writer=ROW_WRITER) is None:
        now_row = _raw_row(store, key)
        if now_row is not None and is_open(now_row):
            spike(store, key, now=now)
            return {"action": "reinforced", "key": key}
        return {"action": "dropped", "why": "its row was resolved as it was written",
                "key": ""}
    _render(store, now)
    return {"action": "added", "key": key}


#: BRIEF 545: how many keys one question's words may hold (its own slug, then
#: `-2` ...): a question asked and resolved this many times is not added again.
SLOTS_PER_QUESTION = 16


def _slot_for(store: StoreLike, question: str) -> tuple[str, dict[str, Any] | None]:
    """The row a question's words write to: the first of its keys that is
    open (reinforced), absent, or archived/abandoned (written fresh), past
    every RESOLVED one, which is never written over. ("", None) when all
    `SLOTS_PER_QUESTION` are resolved."""
    base = curiosity_key(question)
    for n in range(1, SLOTS_PER_QUESTION + 1):
        key = base if n == 1 else f"{base}-{n}"
        row = _raw_row(store, key)
        if row is None or str(row.get("status") or "") != RESOLVED:
            return key, row
    return "", None


def _refractory_hit(store: StoreLike, question: str, words: set[str], now: float) -> str:
    """#31: was this question resolved with nothing learned, recently enough?

    Matches "by slug or the same overlap rule". Returns the reason it was
    dropped, or "" to allow the add.
    """
    window = _refractory_s(store)
    if window <= 0:
        return ""  # knob default 0: fully inert, which is the shipped state
    state = read_state(store, RENDER_STATE) or {}
    entries = state.get("resolved_refractory") or {}
    want_slug = curiosity_key(question)
    for entry_slug, entry in entries.items():
        at = as_float((entry or {}).get("ts"))
        if now - at >= window:
            continue
        if entry_slug == want_slug:
            return "resolved with nothing learned, inside the refractory window"
        other = set((entry or {}).get("tokens") or ())
        if len(words & other) >= NEAR_DUP_MIN_KEYWORDS and \
                containment(words, other) >= NEAR_DUP_CONTAINMENT:
            return "near a question resolved with nothing learned, inside the window"
    return ""


# ------------------------------------------------------------------- spike


def spike(store: StoreLike, key: str, *, now: float | None = None) -> dict[str, Any]:
    """s11: "spike to 0.95 ... promoted to durable at 2 spikes".

    The refractory "cools a re-spike of a recently touched entry" through the
    same window, which is why the knob is read here too.
    """
    now = time.time() if now is None else now
    window = _refractory_s(store)
    #: BRIEF 740 (1): the in-view salience is the console's setting, read now.
    from . import prices

    salience = prices.one(store, prices.IN_VIEW_SALIENCE)
    why: dict[str, Any] = {"why": "no open curiosity", "promoted": False}

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        why["why"], why["promoted"] = "no open curiosity", False
        if row is None or not is_open(row):
            return None
        if window > 0:
            #: BRIEF 545 (the draft's DRAFT-UNVERIFIED, read to the end): this
            #: needs the knob on AND `resolved_frivolous` on an OPEN row, and
            #: `resolve` sets that mark in the same write that closes the row,
            #: so no writer leaves an open row this branch cools.
            touched = as_float(row.get("last_touched_ts"))
            if touched and now - touched < window and row.get("resolved_frivolous"):
                why["why"] = "cooled by the refractory window"
                return None
        spikes = as_int(row.get("spikes")) + 1
        row["spikes"] = spikes
        row["salience"] = salience
        row["last_touched_ts"] = now
        row["last_decay_ts"] = now
        if row.get("ephemeral") and spikes >= PROMOTE_SPIKES:
            row["ephemeral"] = False
            row["promoted_at"] = iso(now)
            why["promoted"] = True
        return row

    #: BRIEF 545: a compare-and-set, so a resolve in between stays resolved.
    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return {"ok": False, "why": why["why"]}
    _render(store, now)
    return {"ok": True, "spikes": as_int(row.get("spikes")), "promoted": why["promoted"]}


# ---------------------------------------------------------------- progress


def progress(
    store: StoreLike,
    key: str,
    note: str = "",
    *,
    now: float | None = None,
    salience_delta: float | None = None,
    emote: Any = None,
) -> dict[str, Any]:
    """s11: "note -> status pursuing, log ring 4 ... a real step emotes curious 0.15".

    `salience_delta` is s4.5's `adjust`, clamped there to -0.3..0.3 and applied
    here without re-clamping, because the caller is the one that knows the
    range its own contract promised.
    """
    now = time.time() if now is None else now
    note = truncate(str(note or "").strip(), 300)

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or not is_open(row):
            return None
        if note:
            ring = list(row.get("log") or [])
            ring.append({"ts": iso(now), "note": note})
            row["log"] = ring[-PROGRESS_LOG:]
            row["status"] = "pursuing"
        if salience_delta is not None:
            row["salience"] = round(max(0.0, min(1.0, as_float(
                row.get("salience"), ARM_SALIENCE) + float(salience_delta))), 6)
        row["last_touched_ts"] = now
        row["last_decay_ts"] = now
        return row

    #: BRIEF 546: a compare-and-set (`common.cas_row`): a step noted while the
    #: other process resolved the row never writes it back to `pursuing`, and
    #: a note the other process logged meanwhile is kept. The emote and the
    #: render follow the write that landed, once.
    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return {"ok": False, "why": "no open curiosity"}
    if note and emote is not None:
        _emote(emote, *PROGRESS_EMOTE)
    _render(store, now)
    return {"ok": True, "status": row.get("status"), "logged": bool(note)}


# ----------------------------------------------------------------- resolve


#: BRIEF 440: section 6.2's four routes, "by search, by looking, by observing
#: or by asking Ryan". The vocabulary `resolve(via=)` accepts; the nightly
#: caller passes none and writes none.
RESOLVE_ROUTES = ("search", "look", "observe", "asked")
#: BRIEF 449 (4): the nightly integrator's label. Not a route -- the night read
#: the day's digest, it pursued nothing -- so it is counted apart from them.
NIGHTLY_VIA = "nightly"
RESOLVE_VIAS = (*RESOLVE_ROUTES, NIGHTLY_VIA)
#: BRIEF 540: the asked route, and the citation of his turn it closes with.
ROUTE_ASKED = "asked"
TOLD_SOURCE_PREFIX = "turn:"


def resolve(
    store: StoreLike,
    key: str,
    answer: str = "",
    *,
    now: float | None = None,
    mood: Any = None,
    emote: Any = None,
    people: Any = None,
    via: str = "",
    source: str | None = "",
    why: str = "",
    tell: bool = True,
) -> dict[str, Any]:
    """s11's `resolve`: archive, jot, nudge mood, emote, and note the person.

    BRIEF 638: `why` -- the reason, written as `resolved_why` when given (a
    sibling closed with the question it duplicates says which); `tell=False`
    keeps his answer off a second `fact.*` row (a sibling's answer is the
    one already kept for the question it duplicates).

    "a resolve with an empty pursuit log stamps a slug+tokens entry (cap 40)" --
    that is the frivolous mark, and it is stamped whether or not the knob is on,
    so that turning the knob on later has a history to work from.

    **BRIEF 440: `via` AND `source`, THE ROUTE AND ITS PROVENANCE.** `via`
    ("asked") is written as the row's `resolve_via` and `source` ("turn:21766")
    as its `resolved_source`; a resolve WITH a source is never frivolous --
    he answered, and that is the pursuit. Both default to "", which writes
    neither field and keeps the frivolous rule as it was, so the nightly
    caller's rows are byte-equal to before.
    """
    now = time.time() if now is None else now
    via = str(via or "").strip()
    source = str(source or "").strip()
    if via and via not in RESOLVE_VIAS:
        return {"ok": False, "why": f"unknown route {via!r}"}

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        row["status"] = "resolved"
        row["answer"] = truncate(str(answer or ""), 600)
        row["resolved_at"] = iso(now)
        #: Read from the row AS IT IS NOW: a step the other process logged
        #: meanwhile is a pursuit, and the resolve is not frivolous.
        row["resolved_frivolous"] = not (row.get("log") or []) and not source
        if via:
            row["resolve_via"] = truncate(via, 40)
        if source:
            row["resolved_source"] = truncate(source, 500)
        if why:
            row["resolved_why"] = truncate(str(why), 300)
        row["last_touched_ts"] = now
        return row

    #: BRIEF 546: a compare-and-set (`common.cas_row`), so a step logged by
    #: the other process between the read and the write is not lost. Every
    #: side effect below (his answer kept, the refractory stamp, mood, emote,
    #: the person) follows the write that landed and runs once.
    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return {"ok": False, "why": "no such curiosity"}
    question = str(row.get("question") or "")
    frivolous = bool(row.get("resolved_frivolous"))
    #: BRIEF 540 (1): HIS ANSWER IS KEPT WHERE RECALL READS. `recall_memory`
    #: never reads a `curiosity.` row, so an answer left only on it was kept
    #: nowhere findable unless the model also called `remember_fact`. Both
    #: callers of the asked route have judged the turn his before they get here
    #: (`agenda.resolve_asked`: `cooling.reply`, his reply inside the window;
    #: `inner_life._resolve_curiosity`: `resolve_source`'s `is_his_turn`); an
    #: overheard line reaches this only as his reply inside a raise's window.
    told = None
    if tell and via == ROUTE_ASKED and source.startswith(TOLD_SOURCE_PREFIX) and answer:
        from . import people as people_engine

        told = people_engine.told_fact(store, row, str(answer), curiosity=key, source=source,
                                now=now)
        #: BRIEF 569: "who is X to you?" -- his answer is X's relation, with
        #: his words as its source; the row it answers is resolved above.
        triggers = row.get("triggers")
        whose = str(triggers.get(people_engine.RELATION_OF) or "") \
            if isinstance(triggers, Mapping) else ""
        if whose:
            try:
                people_engine.answer_relation(store, whose, str(answer), source=source,
                                       curiosity=key, now=now)
            except Exception:  # noqa: BLE001 - one answer never costs its resolver
                log.warning("curiosity: %s's relation was not written", whose,
                            exc_info=True)

    if frivolous:
        _stamp_refractory(store, key, question, now)
    #: BRIEF 626: EVERY PRODUCTION CALLER PASSED NO HOOK, so s11's "nudges
    #: mood (0.15, 0.05)", "emotes happy 0.2" never reached the mood. With
    #: none handed in, the hooks are 5.1's own two on the mood row.
    if mood is None or emote is None:
        from . import mood as mood_engine

        mood = mood if mood is not None else mood_engine.nudge_hook(
            store, now=now, source=MOOD_SOURCE)
        emote = emote if emote is not None else mood_engine.emote_hook(
            store, now=now, source=MOOD_SOURCE, nuance=resolved_cause(row))
    if mood is not None:
        _nudge(mood, *RESOLVE_MOOD, f"resolved: {subject_of(row)}")
    if emote is not None:
        _emote(emote, *RESOLVE_EMOTE)
    about = str(row.get("about") or "")
    if people is not None and about:
        _warm(people, about, RESOLVE_PERSON_WARM)
    _render(store, now)
    out = {"ok": True, "frivolous": frivolous, "learned": bool(answer)}
    if told:
        out["told"] = told
    return out


# ------------------------------------------- BRIEF 727 (c): the mood's cause

#: A page question's own subject ("About talking phone: Where ...").
_ABOUT_RE = re.compile(r"^\s*About ([^:?]{1,60}):")
#: A row's `about` is a slug with its kind first ("activity-talking-phone").
_ABOUT_KINDS = ("activity-", "person-", "thing-", "object-", "place-", "topic-", "page-")
#: The few words a cause names its subject in.
SUBJECT_WORDS = 4


def subject_of(row: Mapping[str, Any]) -> str:
    """BRIEF 727 (c): WHAT A QUESTION WAS ABOUT, IN A FEW WORDS, never its
    wording. "worked out <the question verbatim>" (12-01 18:17Z, "worked out
    About talking phone: Where the white phone he picks up goes") put the
    question back in the frame. The page's subject ("About X:"), else the
    row's `about` slug, else its first few content words in order; never a
    sentence, never a "?". Pure."""
    question = str(row.get("question") or "")
    m = _ABOUT_RE.match(question)
    if m:
        return " ".join(m.group(1).split()).lower()
    about = str(row.get("about") or "").strip().lower()
    if about and not about.startswith("id:"):
        for kind in _ABOUT_KINDS:
            if about.startswith(kind):
                about = about[len(kind):]
                break
        words = [w for w in re.split(r"[-_\s]+", about) if w]
        if words:
            return " ".join(words[:SUBJECT_WORDS])
    from . import topics

    content = topics.words(question)
    kept = [w for w in re.findall(r"[a-z0-9']+", question.lower()) if w in content]
    seen: list[str] = []
    for w in kept:
        if w not in seen:
            seen.append(w)
    return " ".join(seen[:SUBJECT_WORDS]) or "a question"


def resolved_cause(row: Mapping[str, Any]) -> str:
    """BRIEF 727 (c): the mood episode's cause for a resolve: what happened,
    by its subject. His premise-denial (726's `ask_premise_denied`) is not
    "worked out": he set the robot straight. His answer is what he told it;
    anything else it worked out itself. Pure."""
    from .worth import DENIED_FIELD

    subject = subject_of(row)
    if row.get(DENIED_FIELD):
        return f"set straight about {subject}"
    if str(row.get("resolved_source") or "").startswith(TOLD_SOURCE_PREFIX):
        return f"he told me about {subject}"
    return f"worked out {subject}"


# ------------------------------------------- BRIEF 638: what he answered


def answered_by_him(row: Mapping[str, Any]) -> bool:
    """A row resolved by his words: `resolved`, with his turn as its source
    (`resolve(via="asked", source="turn:<id>")`, every caller of the asked
    route). BRIEF 654: never a row he did not recognise (`declined_by_him`)."""
    return (str(row.get("status") or "") == RESOLVED
            and str(row.get("resolved_source") or "").startswith(TOLD_SOURCE_PREFIX)
            and not declined_by_him(row) and not row.get(SETTLE_UNFOUNDED_FIELD))


# ------------------------------------------- BRIEF 654 (3): not his to answer

#: The row's mark: the turn of his that did not recognise it or would not
#: take it (`turn:<id>`).
NOT_HIS_FIELD = "not_his"
NOT_HIS_WHY = "not his to answer: he did not recognise it or would not take it up"
NOT_HIS_EVENT = "curiosity.not_his"


def declined_by_him(row: Mapping[str, Any]) -> bool:
    """A row closed because he did not recognise it or would not take it."""
    return isinstance(row, Mapping) and bool(row.get(NOT_HIS_FIELD))


def decline(store: StoreLike, key: str, *, turn_id: int, now: float | None = None) -> bool:
    """BRIEF 654 (3): CLOSE a question he did not recognise or would not take
    (`cooling.declined`), as NOT HIS TO ANSWER. Its status is `resolved` with
    no answer, his turn as its source and `NOT_HIS_FIELD` its mark; NO
    `fact.*` row is written (decision 214: nothing he did not say as a fact is
    kept as his), no lift is felt, and the question is not minted again:
    `answered` covers it as it covers an answer, from its own words. A row
    already closed this way is left alone. Returns whether it closed.

    A row resolved before 654 by his denial as if it were his answer (its
    `answer` the denial) is re-closed here too, keeping what it had."""
    now = time.time() if now is None else now
    source = f"{TOLD_SOURCE_PREFIX}{int(turn_id)}"

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or declined_by_him(row):
            return None
        if not is_open(row) and str(row.get("status") or "") != RESOLVED:
            return None
        if str(row.get("status") or "") == RESOLVED:
            if row.get("answer"):
                row["answer_was"] = truncate(str(row.get("answer") or ""), 600)
            if row.get("resolved_at"):
                row["resolved_at_was"] = row.get("resolved_at")
        row["status"] = RESOLVED
        row["answer"] = ""
        row["resolved_at"] = iso(now)
        row["resolved_frivolous"] = False
        row["resolve_via"] = ROUTE_ASKED
        row["resolved_source"] = source
        row["resolved_why"] = NOT_HIS_WHY
        row[NOT_HIS_FIELD] = source
        row["last_touched_ts"] = now
        return row

    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return False
    append_ledger(store, LEDGER_SOURCE, {
        "event": NOT_HIS_EVENT, "family": LEDGER_SOURCE, "key": key, "source": source,
        "at": iso(now)}, writer=ROW_WRITER)
    _render(store, now)
    return True


# ------------------------------------- BRIEF 790 (2): he had it taken back

#: Live 12-04 17:52Z: he said "I'd remove that" of a question of its own
#: (`curiosity.about-allison-s-spreadsheet-did-ryan-ever-send-a`, origin
#: `page`), and `forget_fact` reached only `fact.*` rows. The row's mark: the
#: run that took it back on his word. A taken-back question is archived
#: `retracted` (never deleted), leaves every page at once, and is never filed
#: on a page again (`pages.collect_keyed`).
TAKEN_BACK_FIELD = "taken_back"
TAKEN_BACK_EVENT = "curiosity.taken_back"
TAKEN_BACK_KIND = "retracted"


def taken_back(row: Mapping[str, Any] | None) -> bool:
    """Was this question taken back on his word? Pure."""
    return isinstance(row, Mapping) and bool(row.get(TAKEN_BACK_FIELD))


def take_back(store: StoreLike, key: str, *, run_id: str, why: str = "",
              now: float | None = None) -> bool:
    """BRIEF 790 (2): take back the robot's own question `key` on his word:
    one `curiosity.taken_back` ledger row, the row archived `retracted` with
    `taken_back` (the run), `retracted_by` (the ledger row) and its why, and
    the row unfiled from every page now (`pages.withdraw`, one `page.unfiled`
    row per page: the page's history). Nothing is deleted. A row already
    taken back is left alone. Returns whether it acted."""
    now = time.time() if now is None else now
    got = store.get("state", key)
    row = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(row, Mapping) or taken_back(row):
        return False
    by = append_ledger(store, LEDGER_SOURCE, {
        "event": TAKEN_BACK_EVENT, "family": LEDGER_SOURCE, "key": key,
        "run_id": str(run_id or ""), "why": truncate(str(why or ""), 300),
        "question": truncate(str(row.get("question") or ""), 300), "at": iso(now)},
        writer=ROW_WRITER)
    stamp = {TAKEN_BACK_FIELD: str(run_id or "") or "his word",
             "retracted_by": int(by or 0), "retracted_why": str(why or "taken back")}
    if is_open(row):
        drop_curiosity(store, key, now, TAKEN_BACK_KIND, fields=stamp)

    def change(now_row: dict[str, Any] | None) -> dict[str, Any] | None:
        if now_row is None or taken_back(now_row):
            return None
        return {**now_row, **stamp}

    if cas_row(store, key, change, writer=ROW_WRITER) is not None:
        #: BRIEF 943 (c1): its findings leave the standing index with it.
        settle_findings(store, writer=ROW_WRITER, keys=[key])
    from . import pages

    for ref in (key, f"{key}{ANSWER_REF_SUFFIX}"):
        pages.withdraw(store, ref, now=now, why=WHY_TAKEN_BACK)
    _render(store, now)
    return True


#: A question's answer as a page files it (`pages.collect_answers`).
ANSWER_REF_SUFFIX = "#answer"
#: The `page.unfiled` reason a taken-back question leaves its pages with.
WHY_TAKEN_BACK = "taken back: he asked me to remove it"


# ------------------------------------------- BRIEF 716 (b): told, not asked

#: The row's mark: the robot's own line that told him (`turn:<id>`).
TOLD_FIELD = "told"
TOLD_PREFIX = "told:"
TOLD_WHY = "told him: its own error, heard once, not a question of his"
TOLD_EVENT = "curiosity.told"


def told_to_him(row: Mapping[str, Any]) -> bool:
    """BRIEF 716: a row closed because the robot TOLD him (its own error,
    heard): never his answer (`answered_by_him` needs `turn:`)."""
    return isinstance(row, Mapping) and bool(row.get(TOLD_FIELD)) and \
        str(row.get("resolved_source") or "").startswith(TOLD_PREFIX)


def told(store: StoreLike, key: str, *, line_turn: int, reply_turn: int = 0,
         now: float | None = None, why: str = TOLD_WHY) -> bool:
    """BRIEF 716 (b): CLOSE a question about the robot's own error once he has
    HEARD it told: `status` resolved with no answer (a held one kept as
    `answer_was`), `resolved_source` `told:turn:<line>`, `TOLD_FIELD` the line
    and his reply. NO `fact.*` row, no lift; not minted again (`answered`
    covers it from its own words and details, as `decline`'s). A row already
    told is left alone. Returns whether it closed."""
    now = time.time() if now is None else now
    source = f"{TOLD_PREFIX}{TOLD_SOURCE_PREFIX}{int(line_turn)}"

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or told_to_him(row) or declined_by_him(row):
            return None
        if not is_open(row) and str(row.get("status") or "") != RESOLVED:
            return None
        if row.get("answer"):
            row["answer_was"] = truncate(str(row.get("answer") or ""), 600)
        row["status"] = RESOLVED
        row["answer"] = ""
        row["resolved_at"] = iso(now)
        row["resolved_frivolous"] = False
        row["resolved_source"] = source
        row["resolved_why"] = why
        row[TOLD_FIELD] = {"line_turn": int(line_turn), "reply_turn": int(reply_turn or 0)}
        row["last_touched_ts"] = now
        return row

    row = cas_row(store, key, change, writer=ROW_WRITER)
    if row is None:
        return False
    append_ledger(store, LEDGER_SOURCE, {
        "event": TOLD_EVENT, "family": LEDGER_SOURCE, "key": key, "source": source,
        "at": iso(now)}, writer=ROW_WRITER)
    _render(store, now)
    return True


# ------------------------- BRIEF 827 (2): put to him and answered, once

#: **BRIEF 827 (2): AN ASK PUT TO HIM AND ANSWERED IS NOT OFFERED AGAIN FROM
#: ITS ITEM, WHICHEVER OF THE ITEM'S LINES CARRIED IT.** Live: a topic
#: (`curiosity.given-that-relation-r-grades-rather-tha-6da97470`, its question
#: about Relation R) was raised 12-02 18:29:58Z from its DETAIL ("the garbled
#: names came through the input channel"), the line asked whether "Tom
#: Deluxe" and "Dave Nichols" were real (turn 50256), and he answered "Those
#: were not real people, no." (50257). The booking matched the line's
#: question to another row by meaning (the tongue-twister one), so 725 (C2)
#: closed nothing on the item's own row ("named by the raise but its line did
#: not ask it"), and the take-up's pressure cleared 12-05 06:30Z: the same
#: item was offered again 12-05 20:53Z and put the same ask to him.
#:
#: The mark is on the ITEM'S RECORD and is not an answer to its question:
#: the row stays open (no `fact.*`, no resolve) and the inner life keeps
#: working it. It holds the record's items off the agenda
#: (`agenda.closed_why`, the topic writer) until a NEW PIECE OF WORK lands on
#: the record after the mark (`topics.note_work`): a new thing to say is a
#: new item, the old ask is not.
ASK_ANSWERED_FIELD = "ask_answered"
ASK_ANSWERED_EVENT = "curiosity.ask_answered"


def ask_answered(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 827 (2): was an ask from this record put to him and answered,
    with no work on the record since? PURE."""
    if not isinstance(row, Mapping):
        return False
    mark = row.get(ASK_ANSWERED_FIELD)
    if not isinstance(mark, Mapping):
        return False
    at = as_float(mark.get("at"))
    from . import topics

    return not any(isinstance(p, Mapping) and as_float(p.get("ts")) > at
                   for p in (row.get(topics.WORK_FIELD) or ()))


def put_and_answered(store: StoreLike, key: str, *, line_turn: int, reply_turn: int,
                     now: float | None = None) -> bool:
    """BRIEF 827 (2): mark the record whose item's line asked him something he
    answered (`ASK_ANSWERED_FIELD`: the line, his reply, the instant), with
    one `curiosity.ask_answered` row. Only an open record; the same line is
    marked once. Returns whether it marked. Never raises."""
    now = time.time() if now is None else float(now)

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or not is_open(row):
            return None
        mark = row.get(ASK_ANSWERED_FIELD)
        if isinstance(mark, Mapping) and as_int(mark.get("line_turn")) == int(line_turn):
            return None
        row[ASK_ANSWERED_FIELD] = {"line_turn": int(line_turn),
                                   "reply_turn": int(reply_turn or 0),
                                   "at": round(now, 3)}
        return row

    try:
        row = cas_row(store, key, change, writer=ROW_WRITER)
        if row is None:
            return False
        append_ledger(store, LEDGER_SOURCE, {
            "event": ASK_ANSWERED_EVENT, "family": LEDGER_SOURCE, "key": key,
            "line_turn": int(line_turn), "reply_turn": int(reply_turn or 0),
            "at": iso(now)}, writer=ROW_WRITER)
    except Exception:  # noqa: BLE001 - the mark never costs the collect
        log.warning("curiosity: %s was not marked put and answered", key, exc_info=True)
        return False
    return True


def subject_words(row: Mapping[str, Any]) -> set[str]:
    """BRIEF 654 (3): the content words of what a record holds on its
    subject -- its question and its details. Pure."""
    from . import topics

    held = topics.words(row.get("question") or row.get("text") or "")
    for d in row.get("details") or ():
        if isinstance(d, Mapping):
            held |= topics.words(d.get("text") or "")
    return held


def on_subject(row: Mapping[str, Any], text: str) -> bool:
    """BRIEF 654 (3): is `text` on this record's subject? At least
    `topics.MIN_SHARED` content words shared with `subject_words`. Pure."""
    from . import topics

    return len(topics.words(text) & subject_words(row)) >= topics.MIN_SHARED


def covers(row: Mapping[str, Any], question: str) -> bool:
    """BRIEF 638 (4)'s test, as one predicate: does this closed row's QUESTION
    (and, for one he did not take, what it held on the subject -- its
    details) already hold `question`? Pure.

    BRIEF 879 (a): NEVER HIS ANSWER'S WORDS. 12-07 18:13Z a note about the
    robot's own hearing ("three things ... written down") was "already
    answered" by the Aeonglass question because the words were in that row's
    stored ANSWER (an overheard line); a new question that shares words only
    with an old answer asks something new."""
    from . import topics

    new = topics.words(question)
    if len(new) < topics.MIN_SHARED:
        return False
    held = topics.words(row.get("question") or "")
    if declined_by_him(row) or told_to_him(row):
        for d in row.get("details") or ():
            if isinstance(d, Mapping):
                held |= topics.words(d.get("text") or "")
    shared = new & held
    return len(shared) >= topics.MIN_SHARED and len(shared) / len(new) >= topics.similarity_bar()


def answered(store: StoreLike, question: str, *,
             rows: Sequence[tuple[str, Mapping[str, Any]]] | None = None) -> str:
    """BRIEF 638 (4): the key of the question he already answered that covers
    `question`, or "" when none does.

    COVERS is 369's re-derivation test (`topics.adds_something`) directed at
    the new question: the share of its content words that the answered row's
    QUESTION already holds (BRIEF 879 (a): never his answer's words) -- at or above
    `topics.similarity_bar()`, with at least `topics.MIN_SHARED` of them. The
    same question in other words is covered; a new question on the topic
    (whether the glow is steady or blinking, once he said it is the mouse
    charger) holds words the answer does not, and is not.
    """
    from . import topics

    if len(topics.words(question)) < topics.MIN_SHARED:
        return ""
    #: BRIEF 648: `answered_by_him` is a resolved row: the resolved rows.
    pool = read_resolved_curiosities(store) if rows is None else rows
    for key, row in pool:
        #: BRIEF 654 (3): one he would not take is covered as an answer is.
        if not isinstance(row, Mapping) or not (answered_by_him(row)
                                                or declined_by_him(row)
                                                or told_to_him(row)):
            continue
        if covers(row, question):
            return str(key)
    return ""


def siblings(store: StoreLike, key: str, *,
             rows: Sequence[tuple[str, Mapping[str, Any]]] | None = None) -> list[str]:
    """BRIEF 638 (3): the OPEN rows that ask the same question as `key`.

    310's topic key (`cooling.topic_key`: the same content words in any
    order), or 369's closeness (`topics.score` at or above
    `topics.similarity_bar()`, the bar a duplicate topic is merged at), or a
    row already merged into it (`merged_into`, followed). Glances are not
    questions (`topics.is_topic`'s reason). Never `key` itself."""
    from . import cooling, topics
    from .residents import is_glance

    own = _raw_row(store, key)
    if own is None:
        return []
    question = str(own.get("question") or own.get("text") or "")
    mine = topics.words(question)
    tkey = cooling.topic_key(question)
    bar = topics.similarity_bar()
    pool = open_rows(store) if rows is None else [
        (k, r) for k, r in rows if isinstance(r, Mapping) and is_open(r)]
    out: list[str] = []
    for other, row in pool:
        if other == key or is_glance(other, row):
            continue
        theirs = str(row.get("question") or row.get("text") or "")
        merged = str(row.get(topics.MERGED_INTO_FIELD) or "")
        if (merged and topics.follow(store, merged) == key) \
                or (tkey and cooling.topic_key(theirs) == tkey) \
                or topics.score(mine, topics.words(theirs)) >= bar:
            out.append(str(other))
    return out


# ------------------------------------------- BRIEF 638c: what he told settles

#: The reason a realization closes with what he told it: settled by his
#: words, or contradicted by them (a told fact outranks an inference,
#: decision 214).
SETTLED_WHY = "settled by what he told me"
#: **BRIEF 738 (2): A SETTLE HIS WORDS DID NOT ADDRESS IS MARKED, NOT REOPENED.**
#: 737: 254 realisations were closed "settled by what he told me" in a week,
#: 21 on one turn that named none of them. A close the 738 rule would not make
#: (`tools/repair_738_settled.py`) keeps its status and gains this mark (when,
#: by what, why): it is no longer his answer (`answered_by_him`), so it counts
#: as no value and cites no turn of his as its ground. A realisation is the
#: robot's own conclusion, not a question owed to him: reopening it would
#: put back on the agenda a line its shelf life has mostly ended.
SETTLE_UNFOUNDED_FIELD = "settle_unfounded"
TOLD_HEAD = "## What he has told me"
#: The told answers shown on the beats' topic, newest first.
TOLD_SHOWN = 6
TOLD_CHARS = 200


def is_realization(key: str, row: Mapping[str, Any] | None) -> bool:
    """BRIEF 638c: a loom or reverie row -- the robot's own conclusion, a
    statement, not a question he could answer. The writer's `kind` answers
    first, the key's prefix only for a row written before the field
    (`residents.is_arm`'s rule)."""
    from .residents import (
        CURIOSITY_PREFIX,
        FACULTY_PREFIXES,
        KIND_FROM_FIELD,
        KIND_LOOM,
        KIND_REVERIE,
        curiosity_kind,
    )

    kinds = (KIND_LOOM, KIND_REVERIE)
    kind, source = curiosity_kind(row)
    if source == KIND_FROM_FIELD:
        return kind in kinds
    body = key[len(CURIOSITY_PREFIX):] if key.startswith(CURIOSITY_PREFIX) else key
    #: The owner's prefixes (289: no second copy), the two faculties' own.
    return body.startswith(tuple(p for p in FACULTY_PREFIXES if p.rstrip("-") in kinds))


def told_on(store: StoreLike, text: str, *,
            rows: Sequence[tuple[str, Mapping[str, Any]]] | None = None
            ) -> list[tuple[str, Mapping[str, Any]]]:
    """BRIEF 638c: the questions he answered ON THE TOPIC OF `text`, newest
    first: his answer and its question share at least `topics.MIN_SHARED`
    content words with it. A realization his words settled is not one (it
    is the robot's conclusion, not his answer)."""
    from . import topics

    mine = topics.words(text)
    if len(mine) < topics.MIN_SHARED:
        return []
    #: BRIEF 648: `answered_by_him` is a resolved row: the resolved rows.
    pool = read_resolved_curiosities(store) if rows is None else rows
    out = []
    for key, row in pool:
        if not isinstance(row, Mapping) or not answered_by_him(row) \
                or is_realization(str(key), row):
            continue
        held = topics.words(row.get("question") or "") | topics.words(row.get("answer") or "")
        if len(mine & held) >= topics.MIN_SHARED:
            out.append((str(key), row))
    out.sort(key=lambda kr: -(epoch(kr[1].get("resolved_at")) or 0.0))
    return out


def told_block(store: StoreLike, text: str, *, limit: int = TOLD_SHOWN) -> str:
    """BRIEF 638c: THE LOOM AND REVERIE ARE SHOWN WHAT HE TOLD ON THE TOPIC
    OF THEIR BEATS, in his words, so a thought does not circle a question he
    has settled or contradict his answer. "" when he told nothing on it (the
    prompt is then as it was). Never raises."""
    try:
        got = told_on(store, text)[:limit]
    except Exception:  # noqa: BLE001 - a missing block never costs the pass
        log.warning("curiosity: the told block was not built", exc_info=True)
        return ""
    if not got:
        return ""
    lines = [f"- {truncate(str(r.get('question') or '').strip(), TOLD_CHARS)} -- he said: "
             f"\"{truncate(str(r.get('answer') or '').strip(), TOLD_CHARS)}\""
             for _k, r in got]
    return "\n".join([
        TOLD_HEAD,
        "He settled these himself. What he said outranks what you inferred: do "
        "not wonder them again or conclude against his answer.",
        *lines,
    ])


@row_writer
def _stamp_refractory(store: StoreLike, key: str, question: str, now: float) -> None:
    """#31's slug+tokens entry, cap 40, oldest dropped."""
    state = dict(read_state(store, RENDER_STATE) or {})
    entries = dict(state.get("resolved_refractory") or {})
    entries[key] = {"ts": now, "tokens": sorted(keywords(question))}
    if len(entries) > REFRACTORY_CAP:
        for stale, _ in sorted(entries.items(), key=lambda kv: as_float(kv[1].get("ts")))[
            : len(entries) - REFRACTORY_CAP
        ]:
            entries.pop(stale, None)
    state["resolved_refractory"] = entries
    save_guarded(store, RENDER_STATE, state, writer=WRITER)  # BRIEF 552


# ------------------------------------------------------------------ render


def render(store: StoreLike, now: float | None = None) -> dict[str, Any]:
    """s11: "`top_question`/`top_salience` = highest effective salience among
    open/pursuing"."""
    now = time.time() if now is None else now
    best_q, best_s = "", 0.0
    for _key, row in open_rows(store):
        value = effective_salience(row, now)
        if value > best_s:
            best_q, best_s = str(row.get("question") or ""), value
    return {"top_question": best_q, "top_salience": round(best_s, 6),
            #: BRIEF 648: `resolutions` counts resolved rows only.
            **resolutions(read_resolved_curiosities(store), now=now)}


#: BRIEF 449 (4): the window the render counts resolutions over -- the Self
#: block's "in the last day".
RESOLVED_WINDOW_S = 86400.0


def resolutions(rows: Sequence[tuple[str, Mapping[str, Any]]], *,
                now: float | None = None) -> dict[str, int]:
    """BRIEF 449 (4): resolved rows by how: `resolved_pursued` (a route --
    looked, searched, observed or asked) and `resolved_nightly` (the night's
    integrator). With `now`, only those resolved in the last day."""
    out = {"resolved_pursued": 0, "resolved_nightly": 0}
    for _key, row in rows:
        if row.get("status") != "resolved":
            continue
        if now is not None:
            at = epoch(row.get("resolved_at"))
            if at is None or not 0.0 <= float(now) - at <= RESOLVED_WINDOW_S:
                continue
        via = str(row.get("resolve_via") or "")
        if via == NIGHTLY_VIA:
            out["resolved_nightly"] += 1
        elif via in RESOLVE_ROUTES and row.get("resolved_source"):
            out["resolved_pursued"] += 1
    return out


@row_writer
def _render(store: StoreLike, now: float) -> None:
    """Publish the render, keeping whatever else the row carries."""
    state = dict(read_state(store, RENDER_STATE) or {})
    state.update(render(store, now))
    state["ts"] = now
    save_guarded(store, RENDER_STATE, state, writer=WRITER)  # BRIEF 552


# ------------------------------------------------- the decay commit (moved)


def touched_at(row: Mapping[str, Any]) -> float | None:
    """When the row was last thought about: `last_touched_ts`, else its birth.

    Brief 439. The birth is `first_seen` (the inner-life and memory-tool
    writers) else `created_at` (`add`). `last_decay_ts` is NOT a touch: the
    decay pass stamps it on every row every 300 s. None when the row carries
    none of the three, so the caller can decline to age it.
    """
    for name in ("last_touched_ts", "first_seen", "created_at"):
        value = epoch(row.get(name))
        if value is not None:
            return value
    return None


def _decayed(now: float, could_ask: bool) -> Any:
    """BRIEF 546: the decay commit's change to one row, a pure function of
    the row (`common.cas_row`): None for a row no longer open. BRIEF 625:
    `age`, so the row the store holds is held or aged by the same rule."""
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or not is_open(row):
            return None
        return age(row, now, could_ask=could_ask)
    return change


#: BRIEF 938: the open rows one batched write carries, and the most a stop
#: waits on (on the synthesized 1,400-row store a batch is a few ms quiet).
DECAY_BATCH = 50
#: The fields whose change is the row's value moving (`moves`).
MOVING_FIELDS = ("salience", HELD_FIELD, HELD_TOUCH_FIELD)


def moves(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    """BRIEF 938: does one decay step change what the row holds -- its
    salience as stored, whether it is held, the touch its held seconds count
    from -- or is the row not yet stamped at all? A row that does not move
    is not written: its `last_decay_ts` stays, and the next step ages it
    from there by the same rule (the decay composes; the held seconds are
    the time since that stamp). PURE."""
    if before.get("last_decay_ts") is None:
        return True
    return any(before.get(name) != after.get(name) for name in MOVING_FIELDS)


def decay_curiosities(store: StoreLike, now: float, *,
                      could_ask: bool | None = None,
                      should_stop: Any = None) -> dict[str, Any]:
    """`curiosity.py:35,41,538-591`: the decay commit and the three budgets.

    BRIEF 938: `should_stop` (no arguments; True once the job's stop began)
    is read between batches of `DECAY_BATCH` rows; see the loop.

    One pass: decay every open row from its own `last_decay_ts` (durable by a
    ten-day half-life toward zero, ephemeral by a 2,700 s one) and abandon what
    the staleness rules abandon. BRIEF 568: the durable class -- his
    questions and the page's -- is not capped; BRIEF 590: nor is any other
    (the ephemeral, glance and reflective budgets archived their overflow by
    rank). A row leaves only by its own rule: expiry, staleness, a known
    fixture, resolution.

    "repeated commits compose EXACTLY, no double-counting" is why the stamp is
    per row and advances here: two decays 100 s apart and one decay 200 s later
    leave the same number.

    Built by task 18 in `residents.py` and moved here by task 20 Part B.4, so
    the decay sits beside the operations it decays. `residents.decay_curiosities`
    forwards to this and keeps the 300 s job's name.
    """
    #: BRIEF 625: read once per pass -- he could be asked now, or every
    #: open row's want and staleness hold through this interval.
    if could_ask is None:
        could_ask = askable(store, now)
    counts = {"decayed": 0, "abandoned": 0, "over_cap": 0}
    #: **295 STEP 1: WHERE EACH ROW'S ARM CLASS CAME FROM, IN THREE STATES.**
    #: `field` is a row the writer marked, `absent` one written before the
    #: field existed and still riding the `ARM_PREFIXES` fallback, and
    #: `unreadable` a `kind` no reader owns. This is the instrument that says
    #: when the dated fallback may be removed -- a later brief takes that
    #: decision from `absent` reaching and holding zero on the live store,
    #: not from a calendar date, and a single "not from the field" count
    #: would have hidden the third state inside the second.
    kind_source: dict[str, int] = {name: 0 for name in KIND_SOURCES}
    #: THE DENOMINATOR AND THE KINDS, for the ledger row at the end. `archived`
    #: counts the archive REASONS by kind and never the keys, because a
    #: `curiosity.<slug>` key is his content; `open_before` is the population
    #: the pass started from, so a reader of one row can tell "nothing to do"
    #: from "nothing there".
    archived_kinds: dict[str, int] = {}
    open_before = 0

    def archive(key: str, kind: str) -> None:
        drop_curiosity(store, key, now, kind)
        counts["abandoned"] += 1
        archived_kinds[kind] = archived_kinds.get(kind, 0) + 1

    live: list[tuple[str, dict[str, Any], float]] = []
    #: BRIEF 938: THE PASS IS ONE READ AND A BATCHED WRITE PER `DECAY_BATCH`
    #: ROWS, AND ONLY OF THE ROWS WHOSE VALUE MOVES. Live 12-10 23:31:33Z it
    #: was 24.2 s at the stop and abandoned there (27.1 s): about 1,400 open
    #: rows, each a `get` and a `set_if` of its own, every row restamped every
    #: 300 s, and each of the 2,800 calls handing the GIL back and waiting a
    #: switch interval for it beside the brain's busy threads. A row whose
    #: salience and held state stand is not written: its `last_decay_ts`
    #: stays, so the next pass ages it from there (the decay composes, so
    #: nothing is lost and nothing is decayed twice). Between batches the
    #: pass reads `should_stop` (the mind's holder's stop) and ends at the
    #: batch's edge: the batches done are written, the rest keep their own
    #: stamps and are the next tick's.
    pending: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    stopped = 0

    def flush() -> None:
        if not pending:
            return
        batch = dict(pending)
        pending.clear()
        many = getattr(store, "set_if_many", None)
        landed: set[str] = set()
        if callable(many):
            try:
                landed = set(many("state", {key: ({"json": after}, {"json": before})
                                            for key, (before, after) in batch.items()},
                                  writer=ROW_WRITER))
            except Exception:  # noqa: BLE001 - each row is tried alone below
                log.warning("curiosity: a decay batch could not be written; each row "
                            "is tried alone", exc_info=True)
        for key, (_before, after) in batch.items():
            if key in landed:
                forget_row("state", key)
                live.append((key, after, after["salience"]))
                continue
            #: BRIEF 546: a row the other process moved since the read (or a
            #: store without the batch) is put on the row AS IT IS NOW.
            got = cas_row(store, key, _decayed(now, could_ask), writer=ROW_WRITER)
            if got is not None:
                live.append((key, got, got["salience"]))

    rows = [(k, r) for k, r in read_live_curiosities(store)
            if r.get("status") not in CLOSED_STATUSES]
    for index, (key, row) in enumerate(rows):
        if index and index % DECAY_BATCH == 0:
            flush()
            if should_stop is not None and should_stop():
                stopped = len(rows) - index
                log.info("curiosity: the decay pass stopped at the stop after %d of %d "
                         "open rows; the rest keep their stamps and are the next tick's",
                         index, len(rows))
                break
        before = json.loads(json.dumps(row))
        open_before += 1
        kind_source[curiosity_kind(row)[1]] += 1
        #: **439: STALENESS IS READ BEFORE THE PASS STAMPS ANYTHING**, and from
        #: the last touch, else the row's birth -- never `last_decay_ts` (this
        #: very pass advances it, so a row nobody touched read 0 s stale on
        #: every pass and the 3 h / 30 d abandons could never fire) and never
        #: `now`. A row with neither is not aged by these rules at all.
        touched = touched_at(row)
        #: BRIEF 367: the DECAYED number, never the habituated one. BRIEF 625:
        #: aged only while he could be asked; staleness is the time since the
        #: touch less the time held, so an absence moves no row toward an abandon.
        age(row, now, could_ask=could_ask)
        stale = None if touched is None else now - touched - held_s(row)
        counts["decayed"] += 1
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            archive(key, "expired")
            continue
        #: BRIEF 444 (3): a glance at a label the room held before its birth.
        if known_fixture(store, row):
            archive(key, KNOWN_FIXTURE)
            continue
        if stale is not None and row.get("ephemeral") and stale >= EPHEMERAL_ABANDON_S:
            archive(key, "ephemeral untouched 3 h")
            continue
        if stale is not None and not row.get("ephemeral") and stale >= DURABLE_ABANDON_S:
            archive(key, "durable untouched 30 d")
            continue
        #: BRIEF 546: the decay is put on the row AS IT IS NOW (a compare-
        #: and-set), so a row the other process resolved, or touched, since
        #: the pass read it is never written back to open or to the older
        #: touch. A row that closed meanwhile is out of the budgets.
        #: BRIEF 938: the row is batched only when its value moves.
        if moves(before, row):
            pending[key] = (before, row)
        else:
            live.append((key, row, row["salience"]))
    flush()

    #: **295: THE ROW DECIDES, NOT THE KEY**, and STEP 2 adds the fourth
    #: budget. `curiosity_budget` is the one owner of "which budget is this
    #: row in" -- `residents.drop_curiosity` reads the same function for the
    #: `curiosity.drop` ledger row, so the enforcer and the record can never
    #: disagree. A question of Ryan's that slugs onto a faculty prefix
    #: (`loom weaving` -> `curiosity.loom-weaving`) stays in the durable
    #: budget where his questions live; a row with no `kind` -- written before
    #: 295 -- falls back to the prefix exactly as before; and a GLANCE now
    #: falls in `glance`, where the only thing it can evict is another glance.
    #:
    #: **A PARTITION, NOT FOUR FILTERS.** Each row is classified ONCE and
    #: appended to one list, so "every open row is in exactly one budget" is a
    #: property of the loop rather than of four comprehensions agreeing; the
    #: sum is asserted below and again in the test file.
    by_budget: dict[str, list[tuple[str, dict[str, Any], float]]] = {
        name: [] for name in BUDGET_NAMES
    }
    for entry in live:
        #: An unknown budget name is a `KeyError` here and not a silently
        #: unbudgeted row: the partition is total because this dict has no
        #: default, which is the guard, and the test file asserts the sum.
        by_budget[curiosity_budget(entry[0], entry[1])].append(entry)
    #: BRIEF 568 -> 590: every class is in the partition and none has a cap,
    #: so nothing is archived here by rank against a count. `over_cap` stays
    #: on the rows (always 0 now) so the series reads on across the change.
    write_state(store, DECAY_STATE, {"ts": now, "at": iso(now), **counts}, writer=WRITER)
    #: **ONE LEDGER ROW PER PASS (brief 195).** The state row above is the
    #: "what is it now" surface and the next pass OVERWRITES it every 300 s, so
    #: a question about how `over_cap` behaves over time could only ever be
    #: answered by a spot reading: on 2026-10-16 the pass at 02:21:50Z was never
    #: read and is unrecoverable, leaving the series 02:16:50 `over_cap 5` /
    #: NOT READ / 02:26:50 `over_cap 0`. A state row keyed by name has no
    #: history, and the 190 publish's claim depends on this aggregate.
    #:
    #: **COUNTS AND KINDS ONLY, NEVER A SLUG.** The `curiosity.<slug>` keys
    #: carry his content -- that is why the state table's keys are counted by
    #: prefix and never listed -- so this row carries numbers and the archive
    #: REASONS' kinds, and a test refuses any key named `slug`, `subject` or
    #: `text`.
    #:
    #: Written AFTER the state row and before `_render`, so a reader comparing
    #: the two sees the same pass's numbers; and never raising, because
    #: accounting must not cost a decay (`_row`'s rule in the inner life).
    try:
        append_ledger(store, LEDGER_SOURCE, {
            "event": DECAY_EVENT,
            "at": now,
            "ts": iso(now),
            **counts,
            "open_before": open_before,
            #: BRIEF 625: whether this pass aged the open rows or held them.
            "could_ask": bool(could_ask),
            "open_after": len(live) - counts["over_cap"],
            "archived": dict(sorted(archived_kinds.items())),
            #: 295: three states over `open_before`, never a key.
            "kind_source": dict(kind_source),
            #: **295 STEP 2: THE INERT CAP'S OWN INSTRUMENT.** `GLANCE_CAP` is
            #: 9 against the 1 open glance gx10-1's census found (results 289
            #: s10), so it archives nothing today -- and a bound nobody can
            #: see being approached is the 2026-10-15 fault task 190 was
            #: about. These are the four budgets' OPEN counts at the end of
            #: the pass, after the overflow, so the pass at which the glance
            #: budget first bites is a read of this series. Counts by budget
            #: NAME, never a key.
            "open_by_budget": {name: len(by_budget[name]) - archived_kinds.get(
                f"over_cap:{name}", 0) for name in BUDGET_NAMES},
            #: BRIEF 938: the open rows a stop left to the next tick (0: whole).
            "stopped": stopped,
        }, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the pass
        log.warning("curiosity: the decay row was not written", exc_info=True)
    if stopped:
        #: BRIEF 938: at the stop the render is the next boot's first pass.
        return {**counts, "stopped": stopped}
    _render(store, now)
    return counts


# ---------------------------------------------------------- side effects


def _nudge(mood: Any, v: float, a: float, reason: str) -> None:
    try:
        mood(v, a, reason)
    except Exception:  # noqa: BLE001 - a nudge never fails a resolve
        log.warning("curiosity: the mood nudge failed", exc_info=True)


def _emote(emote: Any, tag: str, strength: float) -> None:
    try:
        emote(tag, strength)
    except Exception:  # noqa: BLE001
        log.warning("curiosity: the emote failed", exc_info=True)


def _warm(people: Any, about: str, warm: float) -> None:
    try:
        people(about, warm)
    except Exception:  # noqa: BLE001
        log.warning("curiosity: the person note failed", exc_info=True)


__all__ = [
    "ASK_ANSWERED_EVENT",
    "ASK_ANSWERED_FIELD",
    "LINE_HEAD_RE",
    "LINE_REPEAT_BAR",
    "ask_answered",
    "put_and_answered",
    "resolved_cause",
    "subject_of",
    "TOLD_EVENT",
    "TOLD_FIELD",
    "TOLD_WHY",
    "told",
    "told_to_him",
    "WHY_REPEAT",
    "open_lines",
    "question_of",
    "repeat_of",
    "ACTIVE_CAP",
    "DURABLE_OFFERED_PER_TICK",
    "EPHEMERAL_CAP",
    "GLANCE_CAP",
    "NEAR_DUP_CONTAINMENT",
    "NEAR_DUP_MIN_KEYWORDS",
    "PROGRESS_LOG",
    "PROMOTE_SPIKES",
    "REFLECTIVE_CAP",
    "REFRACTORY_CAP",
    "SPIKE_SALIENCE",
    "TRIGGER_REFRACTORY_S",
    "add",
    "answered",
    "answered_by_him",
    "containment",
    "decay_curiosities",
    "decayed_salience",
    "effective_salience",
    "habituate",
    "habituation",
    "habituation_factor",
    "is_realization",
    "keywords",
    "open_rows",
    "armed",
    "progress",
    "render",
    "resolve",
    "retire",
    "siblings",
    "spike",
    "told_block",
    "told_on",
]


# ---------------------------------------------------- s4.5's nightly integrator

#: s4.5's `curiosity` row: "one call `{add:[1-3 {question, about, resolve_via,
#: salience}], adjust:[{id, salience_delta -0.3..0.3}], resolve:[{id, answer}]}`".
INTEGRATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "add": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "about": {"type": "string"},
                    "resolve_via": {"type": "string"},
                    "salience": {"type": "number"},
                },
                "required": ["question"],
            },
        },
        "adjust": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "salience_delta": {"type": "number"},
                },
                "required": ["id", "salience_delta"],
            },
        },
        "resolve": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "answer": {"type": "string"}},
                "required": ["id"],
            },
        },
    },
    "required": [],
}

#: s4.5: "add: [1-3 ...]" and "salience_delta -0.3..0.3".
#: BRIEF 486 (counts): `ADD_MAX` is the number the model is ASKED for, no
#: longer a cut: every new question of the night is added, the strongest by
#: its salience first, and they compete in the budgets `decay_curiosities`
#: enforces last (each sorted by salience, the overflow abandoned), so a full
#: queue lets its weakest go rather than refusing the fourth on the count.
ADD_MAX = 3
ADJUST_CLAMP = 0.3


def integrate_messages(digest: Any, live: Sequence[tuple[str, Mapping[str, Any]]]) -> list[dict]:
    """The one call's messages. The live queue is named so ids can be matched."""
    from .becoming import persona_note

    questions = "\n".join(
        f"- {key}: {truncate(str(row.get('question') or ''), 120)}" for key, row in live
    ) or "(none open)"
    system = "\n".join([
        persona_note(),
        "You are reviewing the questions the robot is holding, after a day.",
        "Return bare JSON.",
        f"`add`: about {ADD_MAX}, only genuinely new questions today raised.",
        f"`adjust`: salience_delta between {-ADJUST_CLAMP} and {ADJUST_CLAMP}, by id.",
        "`resolve`: only a question today actually answered, with the answer.",
        "Use only the ids listed. Never invent an id.",
    ])
    user = "\n".join([
        f"Day: {getattr(digest, 'day_summary', '') or ''}",
        "Events:",
        *(f"- {e}" for e in (getattr(digest, "events", None) or ())[:12]),
        "Open questions:",
        questions,
    ])
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = "America/Vancouver") -> dict[str, Any]:
    """s4.5's `curiosity` integrator.

    The order is the rule's and is not an implementation detail: "`resolve`
    each, `progress --salience-delta` each, `add --origin pass` each, then
    `decay` LAST". becoming records why decay is last -- "running it before the
    adds let the queue drift over cap" -- so a decay that ran first would let
    tonight's additions push the queue past its budget until tomorrow.

    Skipped, per the rule, when there is nothing to work from: "skipped if no
    questions, events, or existing curiosities".
    """
    from .becoming import Digest, call_json, record_gap, ref_epoch

    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    d = Digest.of(store, digest, target_date)
    live = open_rows(store)
    if not d.questions and not d.events and not live:
        return {"ok": True, "date": day, "skipped": "no questions, events or curiosities"}

    payload, why = call_json(
        digest, integrate_messages(d, live), INTEGRATE_SCHEMA,
        schema_name="curiosity", consumer="curiosity.integrate",
        wait_held=True,  # BRIEF 562: a hold is waited out, not a gap
    )
    counts = {"resolved": 0, "adjusted": 0, "added": 0, "dropped_ids": 0}
    if payload is None:
        record_gap(store, "curiosity.integrate", why)
    else:
        known = {key for key, _ in live}
        resolved_ids: set[str] = set()
        for item in (payload.get("resolve") or []):
            key = str((item or {}).get("id") or "")
            if key not in known:
                counts["dropped_ids"] += 1
                continue
            #: BRIEF 449 (4): LABELLED, so a closure the night made is never
            #: counted as one the robot pursued.
            resolve(store, key, str((item or {}).get("answer") or ""), now=now,
                    via=NIGHTLY_VIA, source=None)
            resolved_ids.add(key)
            counts["resolved"] += 1
        for item in (payload.get("adjust") or []):
            key = str((item or {}).get("id") or "")
            # "adjusts on resolved ids dropped" -- a question closed a moment
            # ago must not be nudged back up by the same call that closed it.
            if key not in known or key in resolved_ids:
                counts["dropped_ids"] += 1
                continue
            delta = max(-ADJUST_CLAMP, min(ADJUST_CLAMP,
                                           as_float((item or {}).get("salience_delta"))))
            progress(store, key, now=now, salience_delta=delta)
            counts["adjusted"] += 1
        adds = [i for i in (payload.get("add") or []) if isinstance(i, Mapping)]
        adds.sort(key=lambda i: -as_float(i.get("salience"), ARM_SALIENCE))
        for item in adds:
            question = str((item or {}).get("question") or "").strip()
            if not question:
                continue
            out = add(
                store, question, now=now, origin="pass",
                about=str((item or {}).get("about") or ""),
                resolve_via=str((item or {}).get("resolve_via") or ""),
                salience=as_float((item or {}).get("salience"), ARM_SALIENCE),
            )
            if out.get("action") == "added":
                counts["added"] += 1

    # LAST, always -- including when the model call failed, because the decay
    # is deterministic and the queue still needs its budgets enforced.
    counts["decay"] = decay_curiosities(store, now)
    return {"ok": True, "date": day, **counts}


def register_faculties() -> None:
    """s4.4's `curiosity` slot, ORDER 48, after goals and before people."""
    from .becoming import FACULTY_TIMEOUT_S
    from .nightly import Faculty, register

    register(Faculty(name="curiosity", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming",), tier="a", priority=2, order=48))
