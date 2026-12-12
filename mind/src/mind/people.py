"""People: four tiers of what is known about a person, and one nightly curator.

`docs/rules/mind-faculties.md` s7 (`people.py`). L0 is the one-line `summary`,
L1 the `show` card, L2 the `facts`, L3 the archive that is never auto-surfaced
(`people.py:2-9,376-397`). The engine's whole job is that the tiers stay
honest: a fact decays by its kind, a person's familiarity grows on a day they
were actually here and decays when they were not, and nothing is recorded for
someone perception never identified -- except (BRIEF 567) a person he spoke of
as someone in his life, whose record has no face and claims no presence.

Extraction bug 1, fixed here
----------------------------

D3, and it is this module's bug: "`people.py run --from-digest` computes
`seen_today` against `iso(now)` (`people.py:547`), so at 03:15 every visitor
from the digested day is 'not seen today' and their familiarity decays instead
of growing". Every date in this module is the **target date** the scheduler
passed, and `familiarity_step` is written against it. `familiarity_at` on the
record is what makes the decay compose exactly across runs rather than
double-applying on a resumed night.

Enrollment, and why it is a gate rather than a filter
-----------------------------------------------------

"records only for keys of `identity_last_seen.json`, and not tombstoned in
`forgotten`" (`people.py:76-85`), reason recorded as "privacy: relationships,
not dossiers". The port's identity signal is the `entities` table's `person`
rows; `enroll`, `note` and `fact` lift a tombstone, which is the same three
explicit acts the rules name.

State: `mind.people` (`{version, people{}, forgotten[]}`) and
`mind.people_archive` (`{archive{name: [facts]}}`). Ledger source `people`,
added by migration 0008.
"""

from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import logging
import re
import statistics
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import common
from .becoming import (
    FACULTY_TIMEOUT_S,
    call_json,
    record_gap,
    ref_epoch,
    sized_deadline_s,
    stamp_integrated,
)
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    cas_update,
    clamp,
    epoch,
    half_life_scale,
    local_date,
    local_dt,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
    write_state,
)
from .daynotes import in_note_day, note_day_bounds
from .digest import Digest

log = logging.getLogger("mind.people")

WRITER = "mind.people"
STATE = "mind.people"
ARCHIVE_STATE = "mind.people_archive"
LEDGER_SOURCE = "people"
STATE_VERSION = 2

# --------------------------------------------------------------- constants

#: s7, `people.py:60,140-141`: "`ryan` starts `primary`, familiarity 0.3".
PRIMARY = "ryan"
PRIMARY_FAMILIARITY = 0.3

#: s7, `people.py:56-58,270-276`: the status ladder, in the order it is tested.
DORMANT_ABSENT_DAYS = 30.0
REGULAR_FAMILIARITY = 0.5
OCCASIONAL_FAMILIARITY = 0.2

#: s7, `people.py:53-55,417-418,447-448,548-551`.
FAMILIARITY_SEEN_STEP = 0.04
FAMILIARITY_NOTE_STEP = 0.02
FAMILIARITY_HL_D = 60.0

#: s7, `people.py:50-52,279-290,419-421,552-554`. The opinion blend's guard is
#: recorded: "never fold a C1-seeded opinion back into warmth (loop guard)".
WARMTH_BASELINE = 0.1
WARMTH_NOTE_CLAMP = 0.2
WARMTH_HALFLIFE_D = 45.0
WARMTH_OPINION_KEEP = 0.8
WARMTH_OPINION_BLEND = 0.2

#: s7, `people.py:65`.
#:
#: **BRIEF 540 (2): `inferred` IS A WORD THIS RECORD KNOWS, BELOW `observed`.**
#: `remember_fact` has always offered `inferred` (`brain/tools/memory.py`'s
#: `provenance` description) and this table lacked it, so `add_fact` filed every
#: inferred fact as `observed` -- a step UP in standing by a missing name. It
#: ranks between `observed` and `speculated` (a working value: a conclusion
#: drawn, short of one seen). The curator's own enum (`PROVENANCES`) is still
#: the section's three, so its schema is unchanged.
PROVENANCE_SALIENCE = {"stated": 0.9, "observed": 0.6, "inferred": 0.45,
                       "speculated": 0.3}
PROVENANCES = ("stated", "observed", "speculated")
#: BRIEF 540 (2): a provenance this table does not know files at the LOWEST
#: standing, never `observed`: no path raises a fact by a name it lacks.
UNKNOWN_PROVENANCE = "speculated"

#: s7, `people.py:66-67,456-469,556-566`: the kind half-lives in days. "shared-
#: interest facts resist culling (M5)" is the taste-overlap exemption below.
FACT_HALFLIFE_D = {
    "life": 3650.0,
    "trait": 365.0,
    "pref": 180.0,
    "relation": 180.0,
    "state": 21.0,
    "event": 90.0,
}
FACT_KINDS = tuple(FACT_HALFLIFE_D)
FACT_ARCHIVE_FLOOR = 0.15
#: s7, `people.py:68`.
FACTS_CAP = 50
#: s7, `people.py:69,224-250`.
ARCHIVE_CAP = 2000
ARCHIVE_SLICE = 12

#: s7, `people.py:312-353,584-603`: the curator's own gate and its budgets.
MODEL_TIMEOUT_S = 60.0
MODEL_MAX_TOKENS = 500
SEEN_RECENT_DAYS = 2
SUMMARY_CHARS = 200
NOTES_RING = 20
NOTES_KEEP = 3

#: s3, `reachy_common.py:439-465`: "the ONE per-person presence model: B3
#: derives greeting windows, C1/C2 derive cadence". `people.py:535,546` reads
#: 90 days of it every run.
CADENCE_WINDOW_DAYS = 90
CADENCE_MIN_VISITS = 2

#: s7, `people.py:70,472-527,605-606`: the two seams.
SEAM_SEEN_DAYS = 3
SEAM_MIN_FACTS = 3
SEAM_CURIOSITY_SALIENCE = 0.5
SEAM_WARMTH_FLOOR = 0.4

#: `brain/tools/memory.py`: `remember_fact` writes `fact.<who>.<kind>.<slug>`
#: and `note_curiosity` writes `curiosity.<slug>`. The curator adopts the
#: first and seeds the second, so the model's memory and the mind's are one
#: set -- the store contract says so in the same words for curiosities.
FACT_KEY_PREFIX = "fact."
CURIOSITY_KEY_PREFIX = "curiosity."

#: **BRIEF 447: A `fact.*` ROW THE ROBOT FORGOT OR CORRECTED IS KEPT AND
#: MARKED, NEVER DELETED.** `forget_fact` sets `status: retracted`;
#: `remember_fact` with `replaces` sets the old row's `status: superseded`.
#: Every reader of `fact.*` rows skips both, and a `valid_until` before the
#: day it reads on (`tool_fact_in_force`); `brain/tools/memory.py` imports
#: these so the grammar has one spelling.
FACT_RETRACTED = "retracted"
FACT_SUPERSEDED = "superseded"
FACT_WITHDRAWN = (FACT_RETRACTED, FACT_SUPERSEDED)


def tool_fact_in_force(payload: Mapping[str, Any], *, date: str) -> bool:
    """BRIEF 447: a `fact.*` row's payload is still true on `date` (YYYY-MM-DD).

    False for a retracted or superseded row and for a `valid_until` before
    `date` -- a fact valid until a day is true through that day.
    """
    if str(payload.get("status") or "") in FACT_WITHDRAWN:
        return False
    valid_until = str(payload.get("valid_until") or "")
    return not (valid_until and valid_until < date)


#: **BRIEF 597 (DECISION 214): A FACT THE ROBOT WORKED OUT ITSELF.** A
#: `fact.*` row an inner-life pass wrote carries `standing: thought` (set in
#: code by `remember_fact`, never by the model; `pages.THOUGHT`'s word), the
#: provenance `inferred` whatever the model wrote, and its `source` (the pass
#: and the rows it reasoned from). It is never `told`: on a person's record
#: it is held beside his facts under `THOUGHTS_FIELD`, never among them, and
#: wherever it is shown it reads as `THOUGHT_MARK`.
STANDING_FIELD = "standing"
THOUGHT_STANDING = "thought"
TOLD_STANDING = "told"
INFERRED_PROVENANCE = "inferred"
THOUGHTS_FIELD = "thoughts"
THOUGHT_SOURCE_FIELD = "source"
#: Its earlier self, on a row his own words rewrote under the same key.
WAS_THOUGHT_FIELD = "was_thought"
THOUGHT_MARK = "my own thought, not his words"


def is_thought(payload: Mapping[str, Any] | None) -> bool:
    """BRIEF 597: is this `fact.*` row the robot's own inference? Pure."""
    return isinstance(payload, Mapping) and str(
        payload.get(STANDING_FIELD) or "") == THOUGHT_STANDING


#: **BRIEF 738 (1): A THOUGHT NEVER READS "HE SAID".** 737's audit: 27 of the
#: week's 129 thought-facts were worded as his statement, and one of them
#: (8004854, "he said 'three more plates to print'") rested on an OVERHEARD
#: turn: heard became told in the fact's words, and a question was put to him
#: on it (48955: "I literally have no idea what you're talking about"). A
#: fact an inner pass writes may be worded as his statement only when it
#: cites a turn of HIS (`turns.source IN ('voice','web')`, checked in code):
#: "turn 45764" in its words, or a `turn:<id>` among the rows it reasoned from.
#: The subject that makes words his: him by pronoun or by his name.
_HIS_SUBJECT = r"(?:he|ryan|he's|ryan's)"
#: The verbs that put words in his mouth.
_SPEECH = (r"(?:said|says|saying|told|tells|mentioned|mentions|stated|states|explained|"
           r"explains|confirmed|confirms|answered|answers|replied|replies|asked|asks|"
           r"called|calls|described|describes|insisted|admitted|added|noted|remarked|"
           r"declared|announced|claimed|claims|corrected|put it|own words|words were|"
           r"line|answer was|reply was)")
_WORDED_AS_HIS = re.compile(
    rf"\b{_HIS_SUBJECT}\s+(?:(?:had|has|then|also|just|once|later|himself|plainly|"
    rf"outright|twice|again|first)\s+){{0,2}}{_SPEECH}\b"
    r"|\bin his (?:own )?words\b|\bhis own words\b|\bhe:\s*[\"“]", re.I)
_TURN_CITED = re.compile(r"\bturns?\s*[#:]?\s*(\d{1,9})\b", re.I)
#: The mark a repaired row carries (`tools/repair_738_thoughts.py`): its words
#: were retracted as his statement and it is kept as the robot's thought.
NOT_HIS_STATEMENT_FIELD = "not_his_statement"
NOT_HIS_STATEMENT_MARK = ("my own thought, not his words: no turn of his is cited for what "
                          "it says he said")
WORDED_REFUSAL = (
    "not kept: a thought of yours is worded as something he said, and it cites no "
    "turn of his. Word it as your own thought (\"I think ...\", \"it seems ...\"), "
    "or name the turn of his it rests on (\"turn 12345\").")


def worded_as_his(text: Any) -> bool:
    """BRIEF 738 (1): are these words worded as HIS statement ("he said",
    "Ryan told me", "in his words")? Pure."""
    return bool(_WORDED_AS_HIS.search(str(text or "")))


def cited_turn_ids(text: Any, rows: Sequence[Any] = ()) -> list[int]:
    """BRIEF 738 (1): the turn ids a thought cites: "turn 45764" in its
    words, and each `turn:<id>` among the rows it reasoned from. Pure."""
    out: list[int] = []
    for m in _TURN_CITED.finditer(str(text or "")):
        out.append(int(m.group(1)))
    for raw in rows or ():
        ref = str(raw or "")
        if ref.startswith(TURN_REF_PREFIX) and ref[len(TURN_REF_PREFIX):].isdigit():
            out.append(int(ref[len(TURN_REF_PREFIX):]))
    return list(dict.fromkeys(out))


#: His channels (`brain.row_keys.HIS_TURN_SOURCES`, respelled: `mind`
#: imports no `brain`).
HIS_TURN_SOURCES: tuple[str, ...] = ("voice", "web")


def his_turn_cited(store: Any, text: Any, rows: Sequence[Any] = ()) -> bool:
    """BRIEF 738 (1): does a thought cite at least one turn of HIS
    (`turns.source IN ('voice','web')`)? A turn that cannot be read is not his.
    BRIEF 766 (12): and his WORDS (`common.is_his_words`: his role, not a
    line he talked past) on the LIVE session (`interests.live_session`): a
    bench session's turn or the robot's own line is not his. Never raises."""
    from .common import is_his_words
    from .interests import live_session

    ids = cited_turn_ids(text, rows)
    if not ids:
        return False
    try:
        got = store.query("turns", where={"id": ids, "source": list(HIS_TURN_SOURCES)})
    except Exception:  # noqa: BLE001 - unread is not his
        log.warning("people: the turns a thought cites could not be read", exc_info=True)
        return False
    live = live_session()
    return any(is_his_words(dict(r)) and str(dict(r).get("session_id") or "") == live
               for r in got or ())


def speaks_for_him(store: Any, payload: Mapping[str, Any] | None) -> bool:
    """BRIEF 738 (1): a thought worded as his statement that cites no turn of
    his. Never raises."""
    if not isinstance(payload, Mapping) or not worded_as_his(payload.get("fact")):
        return False
    source = payload.get(THOUGHT_SOURCE_FIELD)
    rows = source.get("rows") if isinstance(source, Mapping) else ()
    return not his_turn_cited(store, payload.get("fact"), rows or ())


#: **BRIEF 540: THE `fact.<who>.<kind>.<slug>` GRAMMAR HAS ONE SPELLING, HERE.**
#: It was `brain/tools/memory.py`'s, and `mind` imports no `brain`; the told
#: fact below is written from `mind.curiosity.resolve`, so the grammar moved to
#: the package both can import and `memory.py` imports it back (`slug`,
#: `fact_key`), byte-for-byte what it computed before.
FACT_SLUG_MAX = 48
_NOT_KEY_SLUG = re.compile(r"[^a-z0-9]+")


def key_slug(text: str, *, limit: int = FACT_SLUG_MAX) -> str:
    """Lowercase, hyphenated, bounded, and stable for the same input."""
    flat = _NOT_KEY_SLUG.sub("-", (text or "").strip().lower()).strip("-")
    if not flat:
        return "x"
    if len(flat) <= limit:
        return flat
    digest = hashlib.sha256(flat.encode("utf-8")).hexdigest()[:8]
    head = flat[: limit - 9].rstrip("-")
    return f"{head}-{digest}"


def fact_key(who: str, kind: str, fact: str) -> str:
    """`fact.<who>.<kind>.<slug>`. The grammar 6.4 will read."""
    return f"{FACT_KEY_PREFIX}{key_slug(who, limit=24)}.{kind}.{key_slug(fact)}"


#: **BRIEF 540 (1): WHAT HE ANSWERS WHEN THE ROBOT ASKS IS KEPT AS WHAT HE TOLD
#: IT.** `stated` is the existing word for "he said so" (`remember_fact`'s
#: default and its description); the kind is `remember_fact`'s default too.
TOLD_PROVENANCE = "stated"
TOLD_KIND = "state"
TOLD_WRITER = "mind.people"
#: The memory family's ledger (`brain/tools/config.py`'s
#: `DEFAULT_MEMORY_LEDGER_SOURCE`), where `remember_fact`'s row goes and where
#: the automatic recall block looks for a fact's words (`context/recall.py`
#: `_facts_in_force` reads `told_fact` beside `remember_fact`).
TOLD_LEDGER_SOURCE = "memory"
TOLD_EVENT = "told_fact"
PERSON_TOPIC_PREFIX = "person:"


def told_about(row: Mapping[str, Any]) -> str:
    """Whom a question's answer is filed under: the person or subject it names
    (`about`/`topic`, a `person:<name>` stripped), else him (`PRIMARY`)."""
    for name in ("about", "topic"):
        value = str(row.get(name) or "").strip()
        if value.startswith(PERSON_TOPIC_PREFIX):
            value = value[len(PERSON_TOPIC_PREFIX):].strip()
        if value:
            return value
    return PRIMARY


def told_fact(store: StoreLike, row: Mapping[str, Any], answer: str, *, curiosity: str,
              source: str, now: float) -> str | None:
    """His answer to a question put to him, written as a `fact.*` row he told it.

    The row `remember_fact` writes (`who, fact, kind, provenance, pin,
    valid_until, run_id, session_id, last_seen, first_seen, times`), so
    `recall_memory`, the automatic recall block and `adopt_tool_facts` read it
    as they read the tool's; plus the turn (`told_in`) and the question
    (`question`, `curiosity`) it answers. The fact's words are his, with the
    question, so it is found by what was asked as well as by what he said. A
    person with no record still gets it under their key (decision 201). The
    CALLER has judged the turn his (`agenda.resolve_asked`'s `cooling.reply`,
    `inner_life.resolve_source`'s `is_his_turn`); this writes, it does not judge.
    Returns the key, or None when there is nothing to write or it did not land.
    """
    words = truncate(" ".join(str(answer or "").split()), 400)
    if not words or not str(source or "").startswith("turn:"):
        return None
    question = truncate(" ".join(str(row.get("question") or "").split()), 200)
    #: **BRIEF 715 (6): "ASKED X, HE SAID Y" ONLY WHEN X WAS ASKED, ALOUD, AND
    #: HE HEARD IT**, and Y is his reply to that turn (`recount.
    #: asked_in_heard_turn`). 11-30 22:25Z: two questions never put to him
    #: were filed as asked, with "There's absolutely nothing in the log about
    #: that." as his answer.
    from . import recount

    turn = str(source)[len("turn:"):]
    if question and (not turn.isdigit()
                     or recount.asked_in_heard_turn(store, question, int(turn)) is None):
        log.info("people: %r was not asked in a turn he heard; no told fact", question[:60])
        return None
    who = told_about(row)
    text = f'Asked "{question}", he said: "{words}"' if question else words
    key = fact_key(who, TOLD_KIND, text)
    try:
        existing = store.get("state", key)
    except Exception:  # noqa: BLE001 - a read that fails must not lose the write
        existing = None
    was = existing.get("json") if isinstance(existing, Mapping) else None
    was = was if isinstance(was, Mapping) else {}
    payload = {
        "who": who, "fact": text, "kind": TOLD_KIND, "provenance": TOLD_PROVENANCE,
        "pin": False, "valid_until": None, "run_id": None, "session_id": None,
        "last_seen": now, "told_in": truncate(str(source), 500),
        "question": question, "curiosity": str(curiosity or ""),
        "first_seen": was.get("first_seen") or now,
        "times": as_int(was.get("times")) + 1,
    }
    try:
        store.set("state", key, {"json": payload}, writer=TOLD_WRITER)
    except Exception:  # noqa: BLE001 - one answer never costs its resolver
        log.warning("people: the told fact %s was not written", key, exc_info=True)
        return None
    append_ledger(store, TOLD_LEDGER_SOURCE, {
        "event": TOLD_EVENT, "family": TOLD_LEDGER_SOURCE, "key": key, "who": who,
        "fact": text, "kind": TOLD_KIND, "provenance": TOLD_PROVENANCE,
        "told_in": payload["told_in"], "curiosity": payload["curiosity"]},
        writer=TOLD_WRITER)
    return key

CURATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "add": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "kind": {"type": "string", "enum": list(FACT_KINDS)},
                    "provenance": {"type": "string", "enum": list(PROVENANCES)},
                },
                "required": ["text", "kind", "provenance"],
            },
        },
        "drop": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["add", "drop", "summary"],
}


#: **BRIEF 567: A PERSON HE NAMES GETS A RECORD.** Ryan, decision 205: "And
#: yes, a record for a named person like Allison." Before it only a face-
#: enrolled person got a record (558 claim 2): someone known by name only was
#: `fact.*` rows and a page, never a person. Now the nightly's ONE model call
#: (`NAMED_CONSUMER`, `call_json(wait_held=True)`) is shown his day's turns,
#: the person facts and pages that no record holds yet, and the records kept,
#: and says who among them he spoke of AS SOMEONE IN HIS LIFE; a public
#: figure, an author, a character or a name in passing is not, and no counter
#: of mentions stands in for that judgement. Each such person becomes a
#: record WITHOUT A FACE (`FACELESS_FIELD`), minted inside the nightly's
#: guarded pass (`_nightly_pass`, the same `cas_update` the enrolled are made
#: in). Its key is the enrolled one's (`slug` of the name), so a later face
#: enrolment of that name is the same record (`admit`); the alias path (the
#: names he uses for them, and the one matcher's alias rule) joins another
#: name; a name the one matcher joins only by a shared word is held apart
#: (`APART_FIELD`) and asked of him once (`curiosity.add`, `resolve_via`
#: asked). A faceless record claims no presence: it has no `last_seen` and no
#: sighting fields, seeds no "who is X" question from having been around, and
#: is not curated from the day's digest of who was in the room.
NAMED_CONSUMER = "people.named"
NAMED_ORIGIN = "people"
NAMED_EVENT = "named"
JOINED_EVENT = "joined_face"
FACELESS_FIELD = "faceless"
ALIASES_FIELD = "aliases"
RELATION_FIELD = "relation"
FACT_KEYS_FIELD = "fact_keys"
APART_FIELD = "apart_from"
NAMED_SOURCE = "named"
ASK_ROUTE = "asked"
#: The bounds of what the call is shown: his newest turns of the day, each
#: cut, and the facts and pages no record holds. A bound on the prompt's
#: size, never a count of mentions.
NAMED_TURNS = 60
NAMED_TURN_CHARS = 300
NAMED_FACTS_SHOWN = 40
NAMED_MAX_TOKENS = 800
ALIASES_KEEP = 6
RELATION_CHARS = 120

#: **BRIEF 569: A NAMED PERSON'S RECORD SAYS ONLY WHAT HE SAID.** 567's first
#: night gave Allison, his partner, the relation "colleague" from talk about a
#: spreadsheet, and three facts the model marked speculated. A relation goes
#: on a record only with HIS words that state it: the call must quote them and
#: cite the turn (`NAMED_SCHEMA` requires both), and the code drops a relation
#: whose quote is not in the cited turn of his, whose words are not in the
#: quote, or whose quote does not name the person (`relation_from`). The quote
#: and its turn are kept as the relation's source (`RELATION_SOURCE_FIELD`).
#: With no such words the relation is left empty and ONE question is put to
#: him by the existing ask route (`curiosity.add`, `resolve_via` asked), armed
#: once per person by key (`RELATION_ASKED_FIELD`); his answer is written as
#: the relation with his words as its source (`answer_relation`, from
#: `curiosity.resolve`) and the question is resolved. A relation he states
#: later replaces the earlier, which is kept (`RELATION_SUPERSEDED_FIELD`).
#: A fact on a record passes the same test (`his_fact`, `cited_row`): stated
#: by him and cited, or it is not on the record; a speculated `fact.*` row
#: stays where it lives with its standing and is never copied on.
RELATION_SOURCE_FIELD = "relation_source"
RELATION_SUPERSEDED_FIELD = "relation_superseded"
RELATION_ASKED_FIELD = "relation_asked"
FACT_KEYS_SUPERSEDED_FIELD = "fact_keys_superseded"
#: The curiosity row's `triggers` key naming whose relation it asks.
RELATION_OF = "relation_of"
HIS_PROVENANCE = "stated"
TURN_REF_PREFIX = "turn:"
#: The words a relation is said in ("my partner Allison", "Allison is my
#: sister"): what the boot repair reads his turns for and what an answer is
#: cut to. A word not here is never guessed; the answer is kept whole.
RELATION_WORDS = (
    "partner", "girlfriend", "boyfriend", "wife", "husband", "fiancee", "fiance",
    "spouse", "mother", "mom", "mum", "father", "dad", "sister", "brother", "daughter",
    "son", "aunt", "uncle", "cousin", "niece", "nephew", "grandmother", "grandma",
    "grandfather", "grandpa", "friend", "best friend", "roommate", "housemate",
    "colleague", "coworker", "co-worker", "boss", "manager", "neighbour", "neighbor",
    "ex", "stepdaughter", "stepson", "stepmother", "stepfather", "kid", "child",
)
_RELATION_FILLER = frozenset({"my", "his", "her", "their", "the", "a", "an", "of", "is",
                              "s", "he", "she", "they", "our"})

NAMED_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "people": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "aliases": {"type": "array", "items": {"type": "string"}},
                    "relation": {"type": "string"},
                    #: BRIEF 569: his words that state the relation, and the
                    #: ref of the turn they are in ("" and "" when he never
                    #: said it).
                    "relation_quote": {"type": "string"},
                    "relation_turn": {"type": "string"},
                    "in_his_life": {"type": "boolean"},
                    "facts": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "kind": {"type": "string", "enum": list(FACT_KINDS)},
                                "provenance": {"type": "string",
                                               "enum": list(PROVENANCES)},
                                "quote": {"type": "string"},
                                "turn": {"type": "string"},
                            },
                            "required": ["text", "kind", "provenance", "quote", "turn"],
                        },
                    },
                },
                "required": ["name", "aliases", "relation", "relation_quote",
                             "relation_turn", "in_his_life", "facts"],
            },
        },
    },
    "required": ["people"],
}


# ------------------------------------------------------------------- rows


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "people": {}, "forgotten": []}


def new_record(name: str, *, date: str) -> dict[str, Any]:
    """s7, `people.py:137-144`: the record, with `ryan`'s two starting values."""
    key = slug(name)
    primary = key == PRIMARY
    return {
        "name": key,
        "display": str(name),
        "status": "primary" if primary else "new",
        "familiarity": PRIMARY_FAMILIARITY if primary else 0.0,
        "familiarity_at": date,
        "warmth": WARMTH_BASELINE,
        "warmth_at": date,
        "first_met": date,
        "last_seen": date,
        "last_noted": None,
        "cadence_days": None,
        "summary": "",
        "last_exchange": None,
        "facts": [],
        "notes": [],
        "_seq": 0,
    }



def is_faceless(record: Mapping[str, Any] | None) -> bool:
    """BRIEF 567: a record minted from his words, with no face enrolled yet."""
    return isinstance(record, Mapping) and bool(record.get(FACELESS_FIELD))


def new_faceless(name: str, *, date: str, aliases: Sequence[str] = (),
                 relation: str = "") -> dict[str, Any]:
    """BRIEF 567: `new_record` for a person he named, with no face: the same
    record and key, no sighting (`last_seen` None) and the mark."""
    record = new_record(name, date=date)
    record.update({"last_seen": None, FACELESS_FIELD: True, ALIASES_FIELD: [],
                   RELATION_FIELD: ""})
    add_names(record, aliases)
    if relation:
        record[RELATION_FIELD] = truncate(" ".join(str(relation).split()), RELATION_CHARS)
    return record


def add_names(record: dict[str, Any], names: Sequence[Any]) -> list[str]:
    """BRIEF 567: the other names he uses for a person, on the record (its own
    name and a duplicate are not kept). Returns the names added."""
    have = {slug(record.get("name")), slug(record.get("display"))}
    kept = [str(a) for a in (record.get(ALIASES_FIELD) or ()) if slug(a)]
    have |= {slug(a) for a in kept}
    added: list[str] = []
    for raw in names or ():
        name = " ".join(str(raw or "").split())
        key = slug(name)
        if not key or key in have or key == PRIMARY or is_stranger_key(name):
            continue
        have.add(key)
        added.append(name)
    if added or ALIASES_FIELD in record:
        record[ALIASES_FIELD] = (kept + added)[:ALIASES_KEEP]
    return added


def names_of(key: str, record: Mapping[str, Any]) -> list[str]:
    """Every name a record goes by: its key, its display, its aliases."""
    out = [str(key), str(record.get("display") or "")]
    out += [str(a) for a in (record.get(ALIASES_FIELD) or ()) if isinstance(a, str)]
    return [n for n in out if slug(n)]


def name_index(people: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    """BRIEF 567's alias path, BRIEF 584's one index: `{slug of a name: the
    record keys that go by it}`, by each record's key, display and aliases.
    Two keys under one name is the ambiguity `resolve_key` refuses. Pure."""
    out: dict[str, set[str]] = {}
    for key, record in people.items():
        names = names_of(str(key), record) if isinstance(record, Mapping) else [str(key)]
        for name in names:
            if slug(name):
                out.setdefault(slug(name), set()).add(str(key))
    return {name: tuple(sorted(keys)) for name, keys in out.items()}


#: BRIEF 584: each ambiguous name is warned of once in a process (a live
#: label is resolved every tick; the warning is a fact, said once).
_WARNED_AMBIGUOUS: set[tuple[str, tuple[str, ...]]] = set()


def resolve_key(people: Mapping[str, Any], name: Any) -> str | None:
    """BRIEF 584: THE ONE RESOLUTION of a person, for every lookup: the record
    key `name` is, by a record's own key or a name it goes by (its display,
    its aliases: 567's alias path), or None. A name two records go by
    resolves to NEITHER, never merged, and one WARNING names both. Never
    raises."""
    key = slug(name)
    if not key or not isinstance(people, Mapping):
        return None
    keys = name_index(people).get(key) or ()
    if len(keys) == 1:
        return keys[0]
    if keys:
        seen = (key, keys)
        if seen not in _WARNED_AMBIGUOUS:
            _WARNED_AMBIGUOUS.add(seen)
            log.warning("people: %r is a name of %d records (%s); it resolves to "
                        "neither", str(name), len(keys), ", ".join(keys))
    return None


def is_ambiguous(people: Mapping[str, Any], name: Any) -> bool:
    """Do two or more records go by `name`? Pure."""
    return len(name_index(people).get(slug(name)) or ()) > 1 \
        if isinstance(people, Mapping) else False


def fact_prefixes(people: Mapping[str, Any], name: Any) -> list[str]:
    """BRIEF 584: the `fact.<who>` heads a person's rows are kept under, by the
    fact grammar's speller (`key_slug`): every name the record `name`
    resolves to goes by, else `name` alone. Sorted; [] for an ambiguous name
    or no name. Pure."""
    key = person_key(people, name)
    if key is None:
        return []
    record = people.get(key) if isinstance(people, Mapping) else None
    names = names_of(key, record) if isinstance(record, Mapping) else [str(name)]
    return sorted({key_slug(n, limit=24) for n in names if slug(n)} - {""})


def person_key(people: Mapping[str, Any], name: Any) -> str | None:
    """BRIEF 584: the key a person `name` names is, for a lookup that also
    serves someone with no record yet: `resolve_key`'s record, else (no
    record goes by it) the key a record of theirs would have (`slug`, the
    one speller); None for an ambiguous name or no name."""
    got = resolve_key(people, name)
    if got is not None:
        return got
    if not slug(name) or is_ambiguous(people, name):
        return None
    return slug(name)


def same_person(people: Mapping[str, Any], names: Sequence[Any], *, lexicon: Any = None,
                among: Sequence[str] | None = None) -> tuple[str, str]:
    """BRIEF 567: is the person who goes by `names` one a record already holds?

    `("same", key)` by the key or a name the record goes by (`resolve_key`),
    or by the one matcher's alias rule (`subject.match`, `VIA_ALIAS`: the
    names his page goes by); `("doubt", key)` when the one matcher joins a
    name of theirs to one of the record's on any other rule (a shared
    distinctive word: "Allison Smith" and "Allison"), which is not sure;
    `("new", "")` otherwise. `among` limits the records a doubt is read
    against. He (`PRIMARY`) is never a match for anyone else.

    BRIEF 584: `("ambiguous", "")` when a name of theirs is a name two
    records go by: it resolves to neither, and nothing is joined or minted
    on it (`resolve_key` warns, once)."""
    from . import subject

    wanted = [" ".join(str(n or "").split()) for n in names]
    wanted = [n for n in wanted if slug(n)]
    if any(is_ambiguous(people, n) for n in wanted):
        for name in wanted:
            resolve_key(people, name)
        return "ambiguous", ""
    for name in wanted:
        got = resolve_key(people, name)
        if got is not None:
            return "same", got
    pool = [k for k in (among if among is not None else people) if k in people]
    doubt = ""
    for key in sorted(pool):
        record = people[key]
        if slug(key) == PRIMARY or not isinstance(record, Mapping):
            continue
        for mine in names_of(key, record):
            for name in wanted:
                got = subject.match(name, mine, lexicon)
                if got and got.via == subject.VIA_ALIAS:
                    return "same", str(key)
                if got and not doubt:
                    doubt = str(key)
    return ("doubt", doubt) if doubt else ("new", "")


def join_face(record: dict[str, Any], *, date: str) -> bool:
    """BRIEF 567: a faceless record whose person is now enrolled: the mark
    goes and the day is kept. Returns whether it changed."""
    if not record.pop(FACELESS_FIELD, None):
        return False
    record["face_joined"] = date
    return True


# ------------------------------- BRIEF 569: only what he said goes on it


def _turn_id(ref: Any) -> str:
    """The turn's id from a ref as the call was shown it (`t123`, `[t123]`) or
    as a source is kept (`turn:123`); "" when it names no turn."""
    text = str(ref or "").strip().strip("[]").strip()
    for head in (TURN_REF_PREFIX, "t"):
        if text.startswith(head):
            text = text[len(head):]
            break
    return text if text.isdigit() else ""


def quote_in(quote: Any, text: Any) -> bool:
    """Are `quote`'s words, in order, words of `text`? Case and punctuation
    aside (`slug`), whole words only. Pure."""
    want = slug(quote)
    return bool(want) and f" {want} " in f" {slug(text)} "


def _names_said(quote: str, names: Sequence[Any]) -> bool:
    said = set(slug(quote).split())
    return any(set(slug(n).split()) and set(slug(n).split()) <= said for n in names)


def relation_from(row: Mapping[str, Any], turns: Mapping[str, str],
                  names: Sequence[Any],
                  asked: Mapping[str, Mapping[str, Any]] | None = None,
                  ) -> tuple[str, dict[str, Any]] | None:
    """BRIEF 569: the relation the call gave, ONLY IF HIS WORDS STATE IT:
    `relation_quote` is in the turn of his `relation_turn` cites (one of
    `turns`, `{id: text}`, the turns it was shown), the relation's own words
    are in the quote, and the quote names the person (`names`). Else None:
    the code drops it, whatever the call said. `(relation, source)`. Pure."""
    relation = " ".join(str(row.get("relation") or "").split())
    quote = " ".join(str(row.get("relation_quote") or "").split())
    tid = _turn_id(row.get("relation_turn"))
    if not (relation and quote and tid) or tid not in turns:
        return None
    if not quote_in(quote, turns[tid]):
        return None
    own = set(slug(relation).split()) - _RELATION_FILLER
    if not own or not own <= set(slug(quote).split()):
        return None
    source = {"quote": truncate(quote, 300), "turn": f"{TURN_REF_PREFIX}{tid}"}
    if not _names_said(quote, names):
        #: 569 (b): the cited turn is his reply to the robot's own question
        #: naming them (`asked`, `reply_to_question`): the name is the
        #: question's, and the source cites both turns.
        question = (asked or {}).get(tid) or {}
        if not _names_said(str(question.get("question") or ""), names):
            return None
        source["question"] = f"{TURN_REF_PREFIX}{as_int(question.get('id'))}"
    return truncate(relation, RELATION_CHARS), source


def his_fact(fact: Mapping[str, Any], turns: Mapping[str, str]) -> dict[str, Any] | None:
    """BRIEF 569: a fact the call gave, only if HE stated it (`stated`) and its
    `quote` is in the turn of his it cites. `{quote, turn}` or None. Pure."""
    if str(fact.get("provenance") or "") != HIS_PROVENANCE:
        return None
    quote = " ".join(str(fact.get("quote") or "").split())
    tid = _turn_id(fact.get("turn"))
    if not (quote and tid) or tid not in turns or not quote_in(quote, turns[tid]):
        return None
    return {"quote": truncate(quote, 300), "turn": f"{TURN_REF_PREFIX}{tid}"}


def cited_row(payload: Mapping[str, Any]) -> bool:
    """BRIEF 569: a `fact.*` row a person's record may hold: stated by him
    (`remember_fact`'s default provenance is `stated`) and cited, by the turn
    it was told in (`told_in`, `told_fact`'s) or the run of the turn that
    wrote it (`run_id`, `remember_fact`'s). A speculated or inferred row stays
    a row with its standing. Pure."""
    if str(payload.get("provenance") or HIS_PROVENANCE) != HIS_PROVENANCE:
        return False
    #: BRIEF 597: a thought is never told, whatever its provenance says.
    if is_thought(payload):
        return False
    return (str(payload.get("told_in") or "").startswith(TURN_REF_PREFIX)
            or bool(str(payload.get("run_id") or "").strip()))


def has_source(record: Mapping[str, Any]) -> bool:
    """Does the record's relation carry his words and their turn?"""
    src = record.get(RELATION_SOURCE_FIELD)
    return (isinstance(src, Mapping) and bool(str(src.get("quote") or "").strip())
            and str(src.get("turn") or "").startswith(TURN_REF_PREFIX))


def _derived_summary(record: Mapping[str, Any], relation: str) -> str:
    return truncate(f"{record.get('display') or record.get('name')}: {relation}",
                    SUMMARY_CHARS)


def supersede_relation(record: dict[str, Any], *, day: str, why: str) -> bool:
    """The record's relation moved to `RELATION_SUPERSEDED_FIELD` (kept, with
    its source and the day), the relation left empty, and a summary made only
    of it emptied with it. Returns whether there was one."""
    old = str(record.get(RELATION_FIELD) or "")
    if not old.strip():
        return False
    entry = {"relation": old, "source": record.get(RELATION_SOURCE_FIELD),
             "superseded_on": day, "why": why}
    record[RELATION_SUPERSEDED_FIELD] = [*(record.get(RELATION_SUPERSEDED_FIELD) or ()),
                                         entry]
    if str(record.get("summary") or "") == _derived_summary(record, old):
        record["summary"] = ""
    record[RELATION_FIELD] = ""
    record.pop(RELATION_SOURCE_FIELD, None)
    return True


def set_relation(record: dict[str, Any], relation: str, source: Mapping[str, Any], *,
                 day: str, why: str) -> bool:
    """BRIEF 569: the relation in his words, with them as its source. A
    different one already there is superseded (kept), never written over; the
    same words only take the source. Returns whether the record changed."""
    relation = truncate(" ".join(str(relation or "").split()), RELATION_CHARS)
    if not relation:
        return False
    if slug(record.get(RELATION_FIELD)) == slug(relation):
        if has_source(record):
            return False
        record[RELATION_SOURCE_FIELD] = dict(source)
        return True
    supersede_relation(record, day=day, why=why)
    record[RELATION_FIELD] = relation
    record[RELATION_SOURCE_FIELD] = dict(source)
    if not record.get("summary") and is_faceless(record):
        record["summary"] = _derived_summary(record, relation)
    return True


def _unsourced_fact(fact: Mapping[str, Any]) -> bool:
    """A fact the named leg or the fact rows put on a record that fails the
    test: the leg's without his quote and turn, a row's not stated by him.
    The curator's are not this test's."""
    source = str(fact.get("source") or "")
    stated = str(fact.get("provenance") or "") == HIS_PROVENANCE
    if source == NAMED_SOURCE:
        return not (stated and str(fact.get("quote") or "").strip()
                    and str(fact.get("turn") or "").startswith(TURN_REF_PREFIX))
    if source == "remember_fact":
        return not stated
    return False


def repair_record(record: dict[str, Any], *, day: str,
                  uncited: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    """BRIEF 569: THE REPAIR of a record another build wrote. A relation with
    no words of his as its source is superseded (kept on the record); a fact
    that fails the test leaves `facts` marked `superseded` and is returned
    for the archive (moved, never deleted); a `fact_keys` pointer to a row
    that is not his and cited (`uncited`, read by the caller) moves to
    `FACT_KEYS_SUPERSEDED_FIELD`; the row itself stays as it is. He
    (`PRIMARY`) is not repaired. Mutates; saves nothing.
    `{relation, facts, fact_keys}`."""
    out: dict[str, Any] = {"relation": "", "facts": [], "fact_keys": []}
    if slug(record.get("name")) == PRIMARY:
        return out
    if str(record.get(RELATION_FIELD) or "").strip() and not has_source(record):
        out["relation"] = str(record[RELATION_FIELD])
        supersede_relation(record, day=day, why="no words of his were cited for it")
    facts = list(record.get("facts") or ())
    keep = [f for f in facts if not _unsourced_fact(f)]
    if len(keep) != len(facts):
        out["facts"] = [{**f, "withdrawn": FACT_SUPERSEDED, "archived_as": FACT_SUPERSEDED,
                         "archived_on": day} for f in facts if _unsourced_fact(f)]
        record["facts"] = keep
    keys = [str(k) for k in (record.get(FACT_KEYS_FIELD) or ())]
    gone = [k for k in keys if k in uncited]
    if gone:
        record[FACT_KEYS_FIELD] = [k for k in keys if k not in gone]
        _supersede_keys(record, gone, day=day)
        out["fact_keys"] = gone
    return out


def _supersede_keys(record: dict[str, Any], keys: Sequence[str], *, day: str) -> None:
    held = list(record.get(FACT_KEYS_SUPERSEDED_FIELD) or ())
    have = {str(e.get("key")) for e in held if isinstance(e, Mapping)}
    held += [{"key": k, "superseded_on": day} for k in keys if k not in have]
    record[FACT_KEYS_SUPERSEDED_FIELD] = held


def wants_relation_ask(record: Mapping[str, Any]) -> bool:
    """Is the record one whose relation he is to be asked: someone he named
    (faceless) or whose relation was taken back, with none now, never asked."""
    if slug(record.get("name")) == PRIMARY or str(record.get(RELATION_FIELD) or "").strip():
        return False
    if record.get(RELATION_ASKED_FIELD):
        return False
    return is_faceless(record) or bool(record.get(RELATION_SUPERSEDED_FIELD))


def mark_relation_ask(record: dict[str, Any], *, day: str) -> bool:
    """ONCE PER PERSON, BY KEY: the mark goes on the record inside the
    guarded pass, so a pass run again on a moved row, or a later night, never
    asks again. The caller puts the question after the row has landed."""
    if not wants_relation_ask(record):
        return False
    record[RELATION_ASKED_FIELD] = {"on": day}
    return True


def relation_question(name: str) -> str:
    """The question, in the robot's own words."""
    return f"Who is {name} to you? I'd rather ask you than guess."


def arm_relation_asks(store: StoreLike, people: Mapping[str, Any], keys: Sequence[str], *,
                      now: float) -> list[str]:
    """The relation questions, by the existing ask route (`curiosity.add`,
    `resolve_via` asked); the row names whose relation it asks
    (`triggers[RELATION_OF]`), which is how his answer finds the record.
    Returns the curiosity keys made. Never raises."""
    from . import curiosity

    made: list[str] = []
    for key in dict.fromkeys(keys):
        record = people.get(key) or {}
        name = str(record.get("display") or key)
        try:
            got = curiosity.add(store, relation_question(name), now=now, about=name,
                                resolve_via=ASK_ROUTE, origin=NAMED_ORIGIN,
                                triggers={RELATION_OF: key})
        except Exception:  # noqa: BLE001 - the record stands; the question is lost
            log.warning("people: the relation question about %s was not asked", key,
                        exc_info=True)
            continue
        if got.get("key"):
            made.append(str(got["key"]))
    return made


def _relation_re(names: Sequence[str]) -> re.Pattern[str] | None:
    names = [n for n in dict.fromkeys(" ".join(str(n).split()) for n in names) if slug(n)]
    if not names:
        return None
    who = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    rel = "|".join(re.escape(w) for w in sorted(RELATION_WORDS, key=len, reverse=True))
    return re.compile(
        rf"\bmy\s+(?P<a>{rel})\s*,?\s+(?:{who})\b"
        rf"|\b(?:{who})\s*(?:,\s*|\s+is\s+|['’]s\s+)my\s+(?P<b>{rel})\b",
        re.IGNORECASE)


def cut_relation(words: str) -> str:
    """His words for a relation inside an answer ("She's my partner." ->
    "my partner"), or "" when they hold none of `RELATION_WORDS`."""
    rel = "|".join(re.escape(w) for w in sorted(RELATION_WORDS, key=len, reverse=True))
    got = re.search(rf"\bmy\s+(?:{rel})\b", words, re.IGNORECASE)
    return got.group(0) if got else ""


#: 569 (b): THE ROBOT'S OWN QUESTION AND HIS REPLY. A turn is his words about
#: a person when it is the reply to the robot's own question naming them,
#: whatever its source tag (an `overheard` row too: "She's my partner." came
#: in as one), decided by the reply attribution that already exists:
#: `cooling.reply` (his first turn after the raise, inside its window, on
#: the raise's session) with the asked route's window, `cooling.
#: ASKED_WINDOW_S` -- the same join `agenda.resolve_asked` closes a question
#: by. No window of this module's own. The population is `cooling.
#: is_reply`'s (571: his channels and room speech; the robot's own `social`
#: and `inner_life` rows, and its own speech heard back, are never a reply).
_QUESTION = re.compile(r"[^.!?\n]*\?")


def questions_in(text: Any) -> list[str]:
    """The question sentences of a turn of the robot's, tags aside."""
    flat = re.sub(r"\[[A-Z_]+:[^\]]*\]", " ", str(text or ""))
    return [" ".join(q.split()) for q in _QUESTION.findall(flat) if q.strip()]


def reply_to_question(store: StoreLike, question: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """His reply to the robot's turn `question` (an assistant `turns` row), by
    the existing attribution (`cooling.reply` inside `cooling.
    ASKED_WINDOW_S`), or None. Reads only; never raises."""
    from . import cooling

    at = epoch(question.get("ts"))
    if at is None:
        return None
    check = {"raised_ts": at, "due_ts": at + cooling.ASKED_WINDOW_S,
             "session_id": str(question.get("session_id") or ""),
             "cursor": as_int(question.get("id")),
             #: 571 (a): the robot's own question is words to him, so his
             #: overheard reply (29631) answers it.
             "spoken": True}
    try:
        return cooling.reply(store, check)
    except Exception:  # noqa: BLE001 - a read never costs the caller
        log.warning("people: the reply to turn %s could not be read",
                    question.get("id"), exc_info=True)
        return None


def asked_replies(store: StoreLike, questions: Sequence[Mapping[str, Any]]
                  ) -> dict[str, dict[str, Any]]:
    """`{reply id: {id, question, reply}}`: for each robot turn that asks a
    question, his attributed reply, with the question's sentences and id."""
    out: dict[str, dict[str, Any]] = {}
    for row in questions:
        asks = questions_in(row.get("text"))
        if str(row.get("role") or "") != "assistant" or not asks:
            continue
        reply = reply_to_question(store, row)
        if reply is not None and str(reply.get("text") or "").strip():
            out.setdefault(str(as_int(reply.get("id"))), {
                "id": as_int(row.get("id")), "question": " ".join(asks),
                "reply": dict(reply)})
    return out


def answered_relation(store: StoreLike, key: str, record: Mapping[str, Any], *,
                      session_id: str = "") -> tuple[str, dict[str, Any], int] | None:
    """569 (b): his reply to the robot's own question naming this person,
    when it states a relation (`cut_relation`). `(relation, {quote, turn,
    question}, reply id)` for the newest, or None. Reads only."""
    from . import interests

    names = names_of(key, record)
    session = session_id or interests.live_session()
    rows: list[Mapping[str, Any]] = []
    for name in dict.fromkeys(names):
        try:
            rows += store.query("turns", where={"role": "assistant", "session_id": session,
                                                "text": {"like": f"%{name}%"}},
                                order="id desc", limit=200)
        except Exception:  # noqa: BLE001 - a read never costs the repair
            log.warning("people: the questions about %s could not be read", key,
                        exc_info=True)
    rows = [r for r in rows if _names_said(" ".join(questions_in(r.get("text"))), names)]
    replies = asked_replies(store, rows)
    for tid in sorted(replies, key=lambda t: -int(t)):
        reply = replies[tid]
        words = " ".join(str(reply["reply"].get("text") or "").split())
        relation = cut_relation(words)
        if not relation:
            continue
        got = relation_from({"relation": relation, "relation_quote": words,
                             "relation_turn": f"t{tid}"}, {tid: words}, names, replies)
        if got is not None:
            return relation.lower(), got[1], int(tid)
    return None


def stated_relation(store: StoreLike, key: str, record: Mapping[str, Any], *,
                    session_id: str = "") -> tuple[str, dict[str, Any]] | None:
    """BRIEF 569: his words in the store that state who this person is to him
    ("my partner Allison", "Allison is my sister"): the newest of HIS turns
    (`interests.HIS_SOURCES`, the live session) naming them in one of those
    shapes. `(relation, {quote, turn})` or None. Reads only; never raises."""
    from . import interests

    names = names_of(key, record)
    pattern = _relation_re(names)
    if pattern is None:
        return None
    session = session_id or interests.live_session()
    rows: list[Mapping[str, Any]] = []
    for name in dict.fromkeys(names):
        try:
            rows += store.query("turns", where={"role": "user", "session_id": session,
                                                "text": {"like": f"%{name}%"}},
                                order="id desc", limit=200)
        except Exception:  # noqa: BLE001 - a read never costs the repair
            log.warning("people: his turns about %s could not be read", key, exc_info=True)
    #: 569 (b): his reply to the robot's question naming them counts too;
    #: the newer of the two wins.
    answered = answered_relation(store, key, record, session_id=session)
    for row in sorted(rows, key=lambda r: -as_int(r.get("id"))):
        if not common.is_his_words(row):
            continue
        if answered is not None and answered[2] > as_int(row.get("id")):
            break
        text = " ".join(str(row.get("text") or "").split())
        got = pattern.search(text)
        if got:
            relation = f"my {got.group('a') or got.group('b')}".lower()
            return relation, {"quote": truncate(got.group(0), 300),
                              "turn": f"{TURN_REF_PREFIX}{as_int(row.get('id'))}"}
    return (answered[0], answered[1]) if answered is not None else None


def load(store: StoreLike) -> dict[str, Any]:
    return load_row(read_state(store, STATE))


def load_row(row: object) -> dict[str, Any]:
    """`load`'s shape, from a payload already read. Pure."""
    return dict(row) if isinstance(row, Mapping) and row.get("people") is not None \
        else empty_state()


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`):
    the row moved by another process since the writer read it is raised
    (`RowMoved`), and the writer runs again from its read."""
    return save_guarded(store, STATE, state, writer=WRITER)


def load_archive(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, ARCHIVE_STATE)
    return dict(row) if isinstance(row, Mapping) and row.get("archive") is not None \
        else {"archive": {}}


def save_archive(store: StoreLike, archive: Mapping[str, Any]) -> bool:
    """The archive row whole, unguarded: a seed's write. BRIEF 552: every
    production writer of the row goes through `archive_onto`."""
    return write_state(store, ARCHIVE_STATE, archive, writer=WRITER)


def archive_onto(store: StoreLike, rows: Mapping[str, Sequence[Mapping[str, Any]]], *,
                 purge: Sequence[str] = ()) -> bool:
    """BRIEF 552: the archive's change put on the row AS IT IS NOW
    (`common.cas_update`), never a copy read earlier: the nightly (a spawned
    child) and the brain's `withdraw_fact` both add to it. Each person's
    rows are added unless already there (so a writer run again from its read
    adds them once); `purge` takes a person's archive away (`forget`)."""
    def op(archive: dict[str, Any]) -> None:
        held = dict(archive.get("archive") or {})
        for key in purge:
            held.pop(key, None)
        archive["archive"] = held
        for key, adds in rows.items():
            have = list(held.get(key) or [])
            archive_facts(archive, key, [r for r in adds if dict(r) not in have])
            held = archive["archive"]

    def shape(row: dict[str, Any] | None) -> dict[str, Any]:
        return dict(row) if isinstance(row, Mapping) and row.get("archive") is not None \
            else {**(row or {}), "archive": {}}

    if not purge and not any(rows.values()):
        return True
    return cas_update(store, ARCHIVE_STATE, [op], writer=WRITER, shape=shape) is not None


# ------------------------------------------------------- live sightings (392)

#: BRIEF 392 (2): THE RECORD EXISTS. `last_seen` was a DATE written only by the
#: nightly pass, from `entities.last_seen` falling on the target day -- a column
#: perception overwrites on every sighting, so a person seen after local
#: midnight and before the 00:45 pass was "not seen" on the day before (11-06:
#: `seen: []`, Ryan seen every day). It is now written from `person.enter` and
#: `person.leave` AS THEY HAPPEN, in the robot's zone, and the nightly only ever
#: moves it forward.
#:
#: `last_seen` stays the local `YYYY-MM-DD` it always was (every reader of the
#: record compares dates); beside it:
#:   * `last_seen_at` -- the local ISO minute, `2026-11-07T08:08-08:00`;
#:   * `last_seen_ts` -- the same instant as epoch seconds;
#:   * `visit_since_ts` -- when the current visit began (a sighting after a gap
#:     of at least `VISIT_BREAK_S`);
#:   * `before_visit_ts` -- the last sighting BEFORE that visit, which is what
#:     "when did you last see me" means while the person is in the room;
#:   * `absence_h` -- the gap between the two, in hours: the welcome-back
#:     ritual's condition, measured from `person.enter`;
#:   * `seen_days` -- the last `SEEN_DAYS_KEPT` local days a sighting fell on,
#:     which the nightly's "who was around" reads.
SEEN_FIELDS = ("last_seen_at", "last_seen_ts", "visit_since_ts", "before_visit_ts",
               "absence_h", "seen_days")
#: A gap shorter than this is the same visit (a re-key, a turn of the head,
#: the kitchen). Perception's own re-greet rule is 300 s; a visit is longer.
VISIT_BREAK_S = 1800.0
SEEN_DAYS_KEPT = 14


def _local_minute(ts: float, tz: str) -> str:
    return local_dt(ts, tz).isoformat(timespec="minutes")


@row_writer
def note_seen(store: StoreLike, name: Any, *, at: float, tz: str = DEFAULT_TZ,
              state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Stamp one sighting of `name` at `at` on its record. Returns the record.

    Only an EXISTING record is stamped: enrollment is the nightly's gate
    ("records only for keys perception knows", s7) and a sighting does not
    bypass it. A sighting OLDER than the one already recorded changes nothing,
    so a backlog replayed after a restart cannot move the record backwards.
    Never raises.
    """
    key = slug(name)
    if not key:
        return None
    try:
        own = state is None
        state = load(store) if own else state
        people = dict(state.get("people") or {})
        #: BRIEF 567: a name a record goes by (the alias path) is that record;
        #: BRIEF 584: by the one resolution, and an ambiguous name is neither's.
        key = person_key(people, key) or ""
        raw = people.get(key) if key else None
        if not isinstance(raw, Mapping):
            return None
        record = dict(raw)
        #: BRIEF 567: a sighting is perception naming a face, so a record he
        #: had only named is joined by it here, the same as at the nightly.
        join_face(record, date=local_date(float(at), tz))
        at = float(at)
        prev = as_float(record.get("last_seen_ts"))
        if prev and at <= prev:
            return record
        day = local_date(at, tz)
        if not prev or at - prev >= VISIT_BREAK_S:
            record["visit_since_ts"] = round(at, 3)
            record["before_visit_ts"] = round(prev, 3) if prev else None
            record["absence_h"] = round((at - prev) / 3600.0, 2) if prev else None
        record["last_seen_ts"] = round(at, 3)
        record["last_seen_at"] = _local_minute(at, tz)
        if str(record.get("last_seen") or "") < day:
            record["last_seen"] = day
        days = [d for d in (record.get("seen_days") or ()) if isinstance(d, str)]
        if day not in days:
            days.append(day)
        record["seen_days"] = sorted(days)[-SEEN_DAYS_KEPT:]
        people[key] = record
        state["people"] = people
        if own:
            save(store, state)
        return record
    except Exception:  # noqa: BLE001 - a sighting never costs the consumer
        log.warning("people: a sighting of %s could not be recorded", key, exc_info=True)
        return None


def absence_hours(record: Mapping[str, Any] | None) -> float | None:
    """The gap before the person's current visit, in hours; None if unknown.

    None is NOT zero and NOT "long": a record with no live sighting yet (the
    first enter after this landed, or a person never seen live) cannot show
    that an absence condition holds, and a caller refuses on it.
    """
    if not isinstance(record, Mapping):
        return None
    value = record.get("absence_h")
    if value is None:
        return None
    return as_float(value)


def display_name(store: StoreLike, key: Any, *,
                 record: Mapping[str, Any] | None = None) -> str:
    """The person's name as perception's roster WRITES it (`Ryan`), for a sentence.

    The record's own `display` is often the slug it was minted from (`ryan`);
    the `entities` label is the spelling the household gave. Falls back to the
    record's display, then the key. Never raises.
    """
    try:
        #: BRIEF 584: the label that is this person by the one resolution
        #: (a face enrolled under a name the record goes by is theirs).
        people = dict(load(store).get("people") or {})
        wanted = person_key(people, key)
        #: BRIEF 824: every named row, not the 500 oldest person rows.
        for row in named_person_rows(store):
            label = str(row.get("label") or "").strip()
            if wanted and label and person_key(people, label) == wanted:
                return label
    except Exception:  # noqa: BLE001 - a reading never costs a sentence
        pass
    return str((record or {}).get("display") or key or "")


def seen_live_on(state: Mapping[str, Any], target_date: _date, *,
                 tz: str = DEFAULT_TZ) -> set[str]:
    """The records with a live sighting on the target date (392).

    BRIEF 431: the robot's day (`daynotes.note_day_bounds`, 04:00 to 04:00
    local), as episodic and the corpus that call this. `seen_days` holds
    calendar dates by contract and so is not read here: a record is on the
    day when its current visit (`visit_since_ts` to `last_seen_ts`) overlaps
    the bounds, or the sighting before that visit (`before_visit_ts`) is in
    them.
    """
    start, end = note_day_bounds(target_date, tz)
    out: set[str] = set()
    for key, record in (state.get("people") or {}).items():
        if not isinstance(record, Mapping):
            continue
        last = epoch(record.get("last_seen_ts"))
        if last is not None:
            since = epoch(record.get("visit_since_ts"))
            since = last if since is None else min(since, last)
            if since < end and last >= start:
                out.add(str(key))
                continue
        if in_note_day(record.get("before_visit_ts"), target_date, tz):
            out.add(str(key))
    return out


def _merge_live_seen(store: StoreLike, people: dict[str, Any]) -> None:
    """Carry the live sightings written while the nightly ran onto its copy.

    The nightly loads the state, spends minutes in model calls, and writes the
    whole row back; a `note_seen` that landed in between would be lost and the
    record moved backwards. So the fresh row is read just before the save and,
    per person, the newer sighting wins.
    """
    fresh = (load(store).get("people") or {})
    for key, record in people.items():
        live = fresh.get(key)
        if not isinstance(live, Mapping) or not isinstance(record, dict):
            continue
        if as_float(live.get("last_seen_ts")) >= as_float(record.get("last_seen_ts")) \
                and live.get("last_seen_ts") is not None:
            for name in SEEN_FIELDS:
                if name in live:
                    record[name] = live[name]
        if str(live.get("last_seen") or "") > str(record.get("last_seen") or ""):
            record["last_seen"] = live["last_seen"]


# --------------------------------------------------------------- presence


def arrival_events(
    store: StoreLike, *, days: int = CADENCE_WINDOW_DAYS, now: float,
    tz: str = DEFAULT_TZ, limit: int = 5000,
) -> dict[str, list[float]]:
    """s3, `reachy_common.py:439-442`: `{name: [epoch, ...]}`, one per arrival.

    "a name present in presence_log snapshot N but not N-1" -- the definition
    is the whole rule, and it is why a person who never leaves generates one
    arrival and not a thousand. The port's snapshots are `ledger` rows with
    `source = "perception"` carrying a `names` list, newest first from the
    store and walked oldest first here.
    """
    del tz
    window = now - days * 86400.0
    try:
        rows = store.query("ledger", where={"source": "perception"},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001 - no presence is an empty answer
        return {}
    snapshots: list[tuple[float, set[str]]] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping) or "names" not in payload:
            continue
        at = epoch(payload.get("ts")) or epoch(row.get("ts"))
        if at is None or at < window or at > now:
            continue
        names = payload.get("names")
        if not isinstance(names, Sequence) or isinstance(names, str | bytes):
            continue
        snapshots.append((at, {slug(n) for n in names if slug(n)}))
    snapshots.sort(key=lambda s: s[0])
    out: dict[str, list[float]] = {}
    previous: set[str] = set()
    for index, (at, present) in enumerate(snapshots):
        arrivals = present if index == 0 else present - previous
        for name in sorted(arrivals):
            out.setdefault(name, []).append(at)
        previous = present
    return out


def cadence_days(events: Sequence[float]) -> float | None:
    """s3, `reachy_common.py:459-465`: the median inter-visit gap, None below 2."""
    days = sorted({round(at / 86400.0) for at in events})
    if len(days) < CADENCE_MIN_VISITS:
        return None
    gaps = [b - a for a, b in zip(days, days[1:], strict=False)]
    return float(statistics.median(gaps)) if gaps else None


def seen_on(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ) -> set[str]:
    """Who was identified on the target date. The `seen_today` D3 got wrong.

    BRIEF 431: the robot's day (`daynotes.in_note_day`, 04:00 to 04:00 local),
    so a person seen only at 00:30 is in the episode and the corpus of the day
    that saw them."""
    names: set[str] = set()
    try:
        #: BRIEF 824: the rows seen from the day on, not the 200 oldest.
        for row in person_rows_seen_from(store, target_date, tz=tz):
            if in_note_day(row.get("last_seen"), target_date, tz):
                label = slug(row.get("label") or row.get("key"))
                if label:
                    names.add(label)
    except Exception:  # noqa: BLE001
        pass
    try:
        rows = store.query("ledger", where={"source": "perception"},
                           order="id desc", limit=2000)
    except Exception:  # noqa: BLE001
        rows = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        when = payload.get("ts") or row.get("ts")
        if not in_note_day(when, target_date, tz):
            continue
        for name in payload.get("names") or ():
            if slug(name):
                names.add(slug(name))
    return names


#: TASK 137 E1.1: THE TWO PERSON VOCABULARIES, AND THE ONE PLACE THEY MEET.
#:
#: This package's vocabulary is `slug(name)` -- `rituals.claim` does `person =
#: slug(name)` over the names it is handed and its seeds say `"person": "ryan"`.
#: The social layer's (`brain/social/`, 136's gate, every `social` row) is the
#: ROSTER KEY, which perception's own writer defines as `id:<name>` else
#: `anon:<pid>` else `tr:<track_id>` (`perception/people.py:378`, `entity_key`,
#: and the `entities` schema comment says the same: "the key is `id:<name>` once
#: the person is named and `anon:<pid>` only while they are a stranger").
#:
#: **THE MAPPING IS THE `entities` TABLE AND NOTHING ELSE.** `"id:" + slug` is
#: NOT the mapping and never was: the key carries the label as WRITTEN
#: (`id:Ryan`), the slug is lowercased with its punctuation stripped, and a name
#: can have two keys or none. Building the key by hand would be the invented join
#: this repo has paid for twice -- eleven invented keys, and a suffix join that
#: read 0 of 521 rows. `enrolled` above already reads this table for the same
#: identity signal, which is why the lookup lives here beside it.
#:
#: Three forms are refused as a NAME match, each for a reason:
#:   * a row with no `label` has no name, so a name lookup must not reach it --
#:     matching it through `slug(key)` would be matching a key against a name,
#:     the invented join in miniature;
#:   * a `tr:` key is a track and not a person (`room.py` refuses to persist one
#:     as an entity, "a tombstone the minute it is written"), so it is excluded
#:     here too rather than relied upon to be absent;
#:   * a TOMBSTONED name is refused, because `forgotten` is the one list this
#:     package treats as "do not build a relationship with this person" and a
#:     ritual targeting them would be exactly that.
TRACK_KEY_PREFIX = "tr:"

#: BRIEF 824: THE NAMED PERSON ROWS, EVERY ONE. Every reader of a person's
#: name off `entities` read `kind = 'person'` with a LIMIT and no order, which
#: is the OLDEST rows: on gx10-1 12-05 the first 500 of 1,375, so a person
#: named after the 500th stranger (id:Siddhang, row 998) was never found and
#: `roster_keys_for("Siddhang")` was []. A name is on a row with a non-empty
#: `label` (an `anon:` stranger's is NULL), so this reads those rows and no
#: other, with no limit: migration 0032's partial index
#: `entities_person_label` makes it a SEARCH of the rows it returns (two of
#: 1,375 on 12-05). `label > ''` is the spelling the index answers: it
#: excludes NULL and the empty label, and it implies the index's
#: `label IS NOT NULL`.
NAMED_PERSON_WHERE: dict[str, Any] = {"kind": "person", "label": {">": ""}}


def named_person_rows(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 824: every `entities` person row with a label and a key that is
    not a track's (`tr:`, never a person, as `roster_keys_for` says), in row
    order.

    In row (`id`) order, as the unordered `kind` read returned them, so a
    reader that keeps the first of two spellings keeps the same one; sorted
    here rather than by `ORDER BY id`, which would let the planner walk the
    whole table by rowid instead of seeking the index. Raises what the store
    raises: each caller already says what an unread roster means to it."""
    rows = store.query("entities", where=copy.deepcopy(NAMED_PERSON_WHERE))
    named = (dict(r) for r in rows
             if not str(r.get("key") or "").startswith(TRACK_KEY_PREFIX))
    return sorted(named, key=lambda r: as_int(r.get("id")))


def person_rows_seen_from(store: StoreLike, target_date: Any, *,
                          tz: str = DEFAULT_TZ) -> list[dict[str, Any]]:
    """BRIEF 824: the person rows whose `last_seen` can fall on `target_date`'s
    note day, named or not, in row order. The caller still decides the day
    (`in_note_day`); this only stops the read at the oldest rows.

    A lower bound only, on the calendar date one day before the note day's
    start in UTC: `last_seen` is an ISO stamp (`YYYY-MM-DDTHH:MM:SS.mmmZ` on
    gx10-1), so the date compares as a prefix whatever its offset spelling,
    and the day's margin covers a stamp written with a local offset. A SEARCH
    of `entities_kind_last_seen` (migration 0022); a row seen on the day and
    again since is read and refused by the caller's day test, as before."""
    start, _end = note_day_bounds(target_date, tz)
    floor = (_dt.datetime.fromtimestamp(start, _dt.UTC) - _dt.timedelta(days=1)).date()
    rows = store.query("entities", where={"kind": "person",
                                          "last_seen": {">=": floor.isoformat()}})
    return sorted((dict(r) for r in rows), key=lambda r: as_int(r.get("id")))


def roster_keys_for(store: StoreLike, name: Any, *,
                    state: Mapping[str, Any] | None = None) -> list[str]:
    """Every roster key whose person row carries `name`. Sorted, so it is stable.

    Returns a LIST because the honest answer is sometimes two: `entities.key` is
    unique, so `id:Ryan` and `id:ryan` are two rows with one slugged name, which is
    what a rekey leaves behind. A function that returned the first would be the
    "picking the first roster key is the invented join" fault with a tidier
    signature.
    """
    if not slug(name):
        return []
    #: BRIEF 584: a label is this person by the one resolution (`person_key`:
    #: a record's key or a name it goes by, else the speller), so a face
    #: enrolled under a name his record of them goes by is theirs; a name two
    #: records go by is neither's.
    state = state if state is not None else {}
    held = state if isinstance(state.get("people"), Mapping) else load(store)
    people = dict(held.get("people") or {})
    wanted = person_key(people, name)
    if not wanted:
        return []
    found: set[str] = set()
    try:
        #: BRIEF 824: every named row, not the 500 oldest person rows.
        rows = named_person_rows(store)
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("people: the entities roster could not be read", exc_info=True)
        return []
    for row in rows:
        key = str(row.get("key") or "")
        label = str(row.get("label") or "")
        if not key or key.startswith(TRACK_KEY_PREFIX):
            continue
        if not label:
            #: A nameless row (an `anon:` stranger) has no name to match. Its key's
            #: own slug is NOT a name.
            continue
        if person_key(people, label) == wanted:
            found.add(key)
    tombstones = {slug(n) for n in (*(state.get("forgotten") or ()),
                                    *(held.get("forgotten") or ()))}
    if wanted in tombstones or slug(name) in tombstones:
        return []
    return sorted(found)


def record_key_for(store: StoreLike, roster_key: Any, *,
                   state: Mapping[str, Any] | None = None) -> str | None:
    """THE OTHER DIRECTION: one roster key (`id:Ryan`) -> this package's record key.

    TASK 141 commit 2. `roster_keys_for` goes from a name to the social layer's keys;
    the receptivity posteriors arrive the other way round, holding the roster key an
    outcome row carries and needing the record it belongs to. **THE MAPPING IS STILL
    THE `entities` TABLE AND NOTHING ELSE**: `key.split(":", 1)[1]` is not it, because
    the key carries the label as WRITTEN and a slug is lowercased with its punctuation
    stripped, and stripping the prefix by hand is the invented join this repo has paid
    for twice (eleven invented keys; a suffix join that read 0 of 521 rows).

    None for every key that is not one named person's: an `anon:` or `tr:` key, a key
    with no row, a row with no label. A caller that keeps a history under such a key
    would be keeping one person's record under another person's name tomorrow.
    """
    read = record_key_read(roster_key)
    if read is None:
        return None
    key = str(roster_key)
    try:
        rows = store.query(*read[0], **read[1])
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("people: the entities row for %s could not be read", key,
                    exc_info=True)
        return None
    if not rows:
        return None
    label = str(rows[0].get("label") or "")
    #: A nameless row has no name, so it has no record: the key's own slug is NOT
    #: a name (`roster_keys_for`'s first refusal, from the other side).
    if not slug(label):
        return None
    #: BRIEF 584: the label to its record by the one resolution, so a face
    #: enrolled under a name his record of them goes by is that record; a
    #: label two records go by is neither's (None). `mind.people` is one of
    #: the tick's held rows (`brain.social.moment.tick_state_keys`).
    state = load(store) if state is None else state
    return person_key(dict(state.get("people") or {}), label)


#: BRIEF 557c: the rows `record_key_read` picks one of, by key: every
#: `person` entity. The social moment's read-ahead holds a scan of exactly
#: these (`brain.store.read_ahead.ReadAhead.hold_scan`), so a priced person's
#: row is answered from it whoever the person is.
RECORD_TABLE = "entities"
RECORD_WHERE: dict[str, Any] = {"kind": "person"}


def record_key_read(roster_key: Any) -> tuple[tuple[Any, ...], dict[str, Any]] | None:
    """BRIEF 557: `record_key_for`'s one `query`, as `(args, kwargs)`, or None
    for a key it answers without reading. Spelled once: one member of
    `RECORD_WHERE`'s rows, by key (BRIEF 557c: served from the moment's held
    scan of them, `brain.social.moment.hold_tick_reads`)."""
    key = str(roster_key or "")
    if not key or key.startswith((TRACK_KEY_PREFIX, "anon:")):
        return None
    return (RECORD_TABLE,), {"where": {"key": key, **RECORD_WHERE}, "limit": 1}


def roster_key_for(store: StoreLike, name: Any, *,
                   state: Mapping[str, Any] | None = None) -> tuple[str | None, str]:
    """`(key, why)`: the ONE roster key for `name`, or None and the reason.

    TASK 137 E1.1. `why` is a SLUG and is empty when the key resolved, so a caller
    can put it on a row and a census can count the three outcomes:

      * `""` -- exactly one key, which is the ordinary case;
      * `"no_roster_key"` -- nobody present or enrolled under that name. A ritual
        about a person the roster has never seen is not a ritual about nobody; it
        is a ritual whose person cannot be addressed yet;
      * `"ambiguous_roster_key"` -- two or more. **Picking one would be the
        invented join**, and the two cases it covers are a rekey in flight and a
        name the household genuinely shares. Both are "the robot does not know
        which of these two people you mean", and the honest act is the untargeted
        one.
    """
    keys = roster_keys_for(store, name, state=state)
    if len(keys) == 1:
        return keys[0], ""
    return None, "no_roster_key" if not keys else "ambiguous_roster_key"


#: BRIEF 402: THE GATE IS AN IDENTITY. Ryan, 2026-11-08 (decision 154): "I don't
#: think we should include 'anon cda8c2' and similar unregistered users as people
#: it knows". `enrolled` admitted EVERY person row by `slug(label or key)`, so a
#: stranger's nameless `anon:cda8c2` row passed as the name `anon cda8c2`, and the
#: nightly minted ten such records on gx10-1 (2026-09-12 and 09-14). A person the
#: robot knows is one it was given a name for: an `id:<name>` row, the face
#: enrolment. Its name is the row's `label` -- the spelling the household gave;
#: the key's suffix is not the mapping (task 137 E1.1, above).
IDENTITY_KEY_PREFIX = "id:"
ANON_KEY_PREFIX = "anon:"
#: The slugged forms a stranger's key takes once it has been through `slug`
#: (`anon:cda8c2` -> `anon cda8c2`; `anon-cda8c2` likewise). Perception mints a
#: pid as `secrets.token_hex(3)` (`perception/persons.py`), six hex digits.
_STRANGER_SLUG = re.compile(r"(?:anon|tr) [0-9a-f]{4,}")
#: The live roster held 1,312 person rows, 1,220 of them `anon:`, against a read
#: of 500 in rowid order: `id:Siddhang` (created 2026-10-19) was past the cut. The
#: gate reads the identity rows by key, so the strangers cannot crowd them out.
ENROLLED_READ_LIMIT = 500


def is_stranger_key(value: Any) -> bool:
    """True for an `anon:` or `tr:` roster key, or the slug one leaves behind.

    The ONE predicate for "this is a handle, not a name": the gate, `note`, the
    nightly's tombstone pass and the prelude's renderer all ask it.
    """
    text = str(value or "").strip()
    if not text:
        return False
    if text.lower().startswith((ANON_KEY_PREFIX, TRACK_KEY_PREFIX)):
        return True
    return bool(_STRANGER_SLUG.fullmatch(slug(text)))


def enrolled(store: StoreLike, state: Mapping[str, Any]) -> set[str]:
    """s7's enrollment gate: the NAMED identities' slugs, minus the tombstones.

    Only an `id:<name>` row with a label enrols (brief 402); an `anon:` or `tr:`
    row never does, whatever it is labelled.
    """
    known: set[str] = set()
    try:
        rows = store.query("entities",
                           where={"kind": "person",
                                  "key": {"like": IDENTITY_KEY_PREFIX + "%"}},
                           limit=ENROLLED_READ_LIMIT)
    except Exception:  # noqa: BLE001
        rows = []
    for row in rows:
        key = str(row.get("key") or "")
        if not key.startswith(IDENTITY_KEY_PREFIX):
            continue
        name = slug(row.get("label"))
        if name and not is_stranger_key(name):
            known.add(name)
    return known - {slug(n) for n in (state.get("forgotten") or ())}


def tombstone_strangers(store: StoreLike, state: dict[str, Any], *,
                        logged: set[str] | None = None) -> list[str]:
    """BRIEF 402 (2): retire every record minted for a stranger's key.

    NOT A DELETE: the record leaves `people` for the `forgotten` list (the
    tombstone this module already has) and its whole body rides on one `people`
    ledger row, `event: tombstone`, so nothing it held is lost. Idempotent: a
    second pass finds nothing and writes nothing. Mutates `state`; returns the
    keys retired, sorted.
    """
    people = dict(state.get("people") or {})
    retired: list[str] = []
    for key in sorted(people):
        record = people[key]
        display = record.get("display") if isinstance(record, Mapping) else None
        if not (is_stranger_key(key) or is_stranger_key(display)):
            continue
        people.pop(key)
        retired.append(key)
        #: BRIEF 552: a pass run again on a moved row writes each body once.
        if logged is not None:
            if key in logged:
                continue
            logged.add(key)
        append_ledger(store, LEDGER_SOURCE, {
            "event": "tombstone", "person": key, "why": "not_an_identity",
            "record": dict(record) if isinstance(record, Mapping) else record,
        }, writer=WRITER)
    if retired:
        state["people"] = people
        state["forgotten"] = sorted({*(state.get("forgotten") or ()), *retired})
    return retired


# ------------------------------------------------------------ familiarity


def _days_between(a: str | None, b: str) -> float:
    try:
        return max(0.0, (_dt.date.fromisoformat(b) - _dt.date.fromisoformat(str(a))).days)
    except (TypeError, ValueError):
        return 0.0


def familiarity_step(record: dict[str, Any], *, date: str, seen: bool) -> float:
    """s7: `+0.04·(1−f)` on a day seen, else decay to 0 at a 60-day half-life.

    Decay is measured from `familiarity_at` and the stamp advances, so two
    runs for the same target date compose exactly once -- the curiosity
    engine's "repeated commits compose EXACTLY, no double-counting" applied to
    the value D3 was corrupting.
    """
    value = as_float(record.get("familiarity"))
    elapsed = _days_between(record.get("familiarity_at") or date, date)
    if seen:
        value = value + FAMILIARITY_SEEN_STEP * (1.0 - value)
    elif elapsed > 0:
        value = value * half_life_scale(FAMILIARITY_HL_D, elapsed)
    record["familiarity"] = round(clamp(value, 0.0, 1.0), 4)
    record["familiarity_at"] = date
    return record["familiarity"]


def note_bump(record: dict[str, Any]) -> float:
    """s7: `+0.02·(1−f)` per note or fact."""
    value = as_float(record.get("familiarity"))
    record["familiarity"] = round(clamp(value + FAMILIARITY_NOTE_STEP * (1.0 - value),
                                        0.0, 1.0), 4)
    return record["familiarity"]


def warmth_step(record: dict[str, Any], *, date: str, delta: float = 0.0,
                opinions: Sequence[float] = ()) -> float:
    """s7: decay toward baseline, apply the clamped note delta, blend opinions.

    The blend is `0.8·warmth + 0.2·mean(stances)` over "active A3 opinion
    stances with subject == person, source ≠ c1" -- the loop guard. There is no
    opinions engine in this slice, so `opinions` is empty and the blend is
    skipped; the caller records that as a gap rather than pretending warmth is
    complete.
    """
    value = as_float(record.get("warmth"), WARMTH_BASELINE)
    elapsed = _days_between(record.get("warmth_at") or date, date)
    if elapsed > 0:
        value = WARMTH_BASELINE + (value - WARMTH_BASELINE) * half_life_scale(
            WARMTH_HALFLIFE_D, elapsed)
    if delta:
        value += clamp(delta, -WARMTH_NOTE_CLAMP, WARMTH_NOTE_CLAMP)
    if opinions:
        value = WARMTH_OPINION_KEEP * value + WARMTH_OPINION_BLEND * (
            sum(opinions) / len(opinions))
    record["warmth"] = round(clamp(value, -1.0, 1.0), 4)
    record["warmth_at"] = date
    return record["warmth"]


def status_for(record: Mapping[str, Any], *, date: str) -> str:
    """s7, `people.py:56-58,270-276`, in the order the rule tests them."""
    if record.get("name") == PRIMARY or record.get("status") == "primary":
        return "primary"
    absent = _days_between(record.get("last_seen") or date, date)
    if absent > DORMANT_ABSENT_DAYS:
        return "dormant"
    familiarity = as_float(record.get("familiarity"))
    if familiarity >= REGULAR_FAMILIARITY:
        return "regular"
    if familiarity >= OCCASIONAL_FAMILIARITY:
        return "occasional"
    return "new"


# ------------------------------------------------------------------ facts


def fact_salience(fact: Mapping[str, Any], *, date: str) -> float:
    """The provenance salience, decayed by the kind's half-life. Never below 0."""
    base = as_float(fact.get("salience"),
                    PROVENANCE_SALIENCE.get(str(fact.get("provenance")), 0.3))
    half_life = FACT_HALFLIFE_D.get(str(fact.get("kind")), FACT_HALFLIFE_D["event"])
    elapsed = _days_between(fact.get("last_confirmed") or fact.get("learned_at") or date, date)
    return round(base * half_life_scale(half_life, elapsed), 4)


def decay_facts(
    record: dict[str, Any], *, date: str, taste_words: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """s7's fact decay, expiry, cap and their three exemptions.

    In order, because the rules put them in one: `valid_until` in the past is
    archived `expired` and "beats exemption"; a `stated` or `pinned` fact is
    exempt from decay; a fact below 0.15 is archived `decayed` "unless a word
    overlaps a taste target's key/label/keywords" ("shared-interest facts
    resist culling (M5)"); then the 50-fact cap archives the weakest
    non-stated, non-pinned as `capped`.
    """
    keep: list[dict[str, Any]] = []
    archived: list[dict[str, Any]] = []
    words = {slug(w) for w in taste_words if slug(w)}
    for fact in record.get("facts") or []:
        row = dict(fact)
        #: BRIEF 447: a copy of a fact the robot forgot or corrected goes to
        #: the archive under that word, ahead of everything else.
        if row.get("withdrawn") in FACT_WITHDRAWN:
            archived.append({**row, "archived_as": row["withdrawn"], "archived_on": date})
            continue
        valid_until = str(row.get("valid_until") or "")
        if valid_until and valid_until < date:
            archived.append({**row, "archived_as": "expired", "archived_on": date})
            continue
        exempt = row.get("pinned") or row.get("provenance") == "stated"
        salience = as_float(row.get("salience")) if exempt else fact_salience(row, date=date)
        row["salience"] = round(salience, 4)
        if not exempt and salience < FACT_ARCHIVE_FLOOR:
            text_words = {w for w in slug(row.get("text")).split() if len(w) > 2}
            if not (text_words & words):
                archived.append({**row, "archived_as": "decayed", "archived_on": date})
                continue
        keep.append(row)
    if len(keep) > FACTS_CAP:
        droppable = [f for f in keep
                     if not (f.get("pinned") or f.get("provenance") == "stated")]
        droppable.sort(key=lambda f: as_float(f.get("salience")))
        for fact in droppable[:len(keep) - FACTS_CAP]:
            keep.remove(fact)
            archived.append({**fact, "archived_as": "capped", "archived_on": date})
    record["facts"] = keep
    return archived


def add_fact(record: dict[str, Any], text: str, *, kind: str, provenance: str,
             date: str, source: str = "", pinned: bool = False,
             valid_until: str | None = None) -> dict[str, Any] | None:
    """s7: "adds deduped by text". Returns the row, or None when it is a dup."""
    body = truncate(str(text or "").strip(), 400)
    if not body:
        return None
    for existing in record.get("facts") or ():
        if slug(existing.get("text")) == slug(body):
            existing["last_confirmed"] = date
            #: BRIEF 597: his words outrank a weaker copy of the same words
            #: (only ever raised, never lowered: a thought is never here).
            if PROVENANCE_SALIENCE.get(provenance, 0.0) > PROVENANCE_SALIENCE.get(
                    str(existing.get("provenance")), 0.0):
                existing["provenance"] = provenance
                existing["salience"] = PROVENANCE_SALIENCE[provenance]
            return None
    record["_seq"] = as_int(record.get("_seq")) + 1
    kind = kind if kind in FACT_HALFLIFE_D else "event"
    provenance = provenance if provenance in PROVENANCE_SALIENCE else UNKNOWN_PROVENANCE
    row = {
        "id": f"{record.get('name')}-{record['_seq']}",
        "text": body,
        "kind": kind,
        "provenance": provenance,
        "salience": PROVENANCE_SALIENCE[provenance],
        "learned_at": date,
        "last_confirmed": date,
        "valid_until": valid_until,
        "source": source,
        "pinned": bool(pinned),
    }
    record.setdefault("facts", []).append(row)
    return row


def archive_facts(archive: dict[str, Any], name: str, rows: Sequence[Mapping[str, Any]]) -> None:
    """s7: the per-person archive, capped at 2000, oldest dropped."""
    if not rows:
        return
    store = dict(archive.get("archive") or {})
    kept = list(store.get(name) or []) + [dict(r) for r in rows]
    store[name] = kept[-ARCHIVE_CAP:]
    archive["archive"] = store


def archive_slice(archive: Mapping[str, Any], name: str, terms: Sequence[str]) -> list[dict]:
    """s7: "curator sees a keyword-relevance slice of 12"."""
    #: BRIEF 447: a fact he took back is not shown to the curator, which
    #: would otherwise read it as an archived fact worth restoring.
    rows = [r for r in (archive.get("archive") or {}).get(name) or []
            if r.get("archived_as") not in FACT_WITHDRAWN]
    keys = {w for term in terms for w in slug(term).split() if len(w) > 2}
    scored = []
    for row in rows:
        words = {w for w in slug(row.get("text")).split() if len(w) > 2}
        scored.append((len(words & keys), row))
    scored.sort(key=lambda item: -item[0])
    return [row for _, row in scored[:ARCHIVE_SLICE]]


def adopt_tool_facts(store: StoreLike, record: dict[str, Any], *, date: str) -> int:
    """`remember_fact`'s `state` rows, adopted into the person's L2 facts.

    `brain/tools/memory.py` writes `fact.<who>.<kind>.<slug>` with `{who,
    fact, kind, provenance, pin, valid_until}` -- "the grammar 6.4 will read",
    in its own words. This is 6.4 reading it: the model's own memory and the
    curator's are one tier, not two.

    BRIEF 447: a row not in force on `date` (`tool_fact_in_force`) is not
    adopted, and a copy already adopted of a retracted or superseded row is
    marked `withdrawn` so `decay_facts` archives it under that word.
    """
    name = str(record.get("name") or "")
    #: BRIEF 567: the rows under every name the record goes by, by the
    #: fact grammar's own speller too (`key_slug`, hyphened: `mary-ann`).
    prefixes = sorted({name, *(key_slug(n, limit=24) for n in names_of(name, record))} - {""})
    #: (BRIEF 584: the same heads `fact_prefixes` gives a lookup by name.)
    rows: list[Mapping[str, Any]] = []
    try:
        for prefix in prefixes:
            rows += store.query("state",
                                where={"key": {"like": f"{FACT_KEY_PREFIX}{prefix}.%"}},
                                limit=200)
    except Exception:  # noqa: BLE001
        return 0
    added = 0
    pointed: set[str] = set()
    refused: list[str] = []
    #: BRIEF 597: the robot's own inferences, held BESIDE the facts (his and
    #: the curator's), marked as thought; rebuilt from the rows in force, so
    #: one superseded or withdrawn leaves with its row. Never in `facts`, so
    #: never "He has told me", and never promoted however often it is kept.
    thoughts: list[dict[str, Any]] = []
    #: BRIEF 569: on a person's record (not his own), only a row he stated
    #: and that is cited; a speculated or inferred row stays a row.
    someone = slug(name) != PRIMARY
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        if str(row.get("key") or "") in pointed:
            continue
        if is_thought(payload):
            if tool_fact_in_force(payload, date=date) and payload.get("fact"):
                thoughts.append({
                    "key": str(row.get("key") or ""),
                    "text": truncate(str(payload.get("fact") or "").strip(), 400),
                    "kind": str(payload.get("kind") or "state"),
                    STANDING_FIELD: THOUGHT_STANDING,
                    THOUGHT_SOURCE_FIELD: payload.get(THOUGHT_SOURCE_FIELD),
                    #: BRIEF 738 (1): its words retracted as his statement.
                    **({NOT_HIS_STATEMENT_FIELD: True}
                       if payload.get(NOT_HIS_STATEMENT_FIELD) else {}),
                    "learned_at": str(payload.get("first_seen") or "")[:10] or date})
            continue
        if someone and not cited_row(payload):
            refused.append(str(row.get("key") or ""))
            continue
        if not tool_fact_in_force(payload, date=date):
            status = str(payload.get("status") or "")
            if status in FACT_WITHDRAWN:
                gone = slug(payload.get("fact"))
                for fact in record.get("facts") or ():
                    if slug(fact.get("text")) == gone:
                        fact["withdrawn"] = status
            continue
        made = add_fact(
            record, payload.get("fact"), kind=str(payload.get("kind") or "state"),
            provenance=str(payload.get("provenance") or "stated"), date=date,
            source="remember_fact", pinned=bool(payload.get("pin")),
            valid_until=payload.get("valid_until"),
        )
        added += 1 if made else 0
        pointed.add(str(row.get("key") or ""))
    if thoughts or THOUGHTS_FIELD in record:
        record[THOUGHTS_FIELD] = sorted(thoughts, key=lambda t: t["key"])
    #: BRIEF 567: the record POINTS to the rows it holds (they stay as they
    #: are; nothing is deleted), for a faceless record and an enrolled one.
    if pointed or FACT_KEYS_FIELD in record:
        was = {str(k) for k in (record.get(FACT_KEYS_FIELD) or ())}
        gone = sorted(was & set(refused))
        if gone:
            _supersede_keys(record, gone, day=date)
        record[FACT_KEYS_FIELD] = sorted(k for k in pointed if k)
    return added


# ------------------------------------------------------------ live writes


#: BRIEF 569: the ledger rows of the two writers below.
RELATION_TOLD_EVENT = "relation_told"
REPAIRED_EVENT = "repaired"


def answer_relation(store: StoreLike, key: str, answer: str, *, source: str,
                    curiosity: str = "", now: float, tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 569: HIS ANSWER TO "WHO IS X TO YOU?" IS THE RELATION, with his
    words as its source (the turn, and the question it answers). Called by
    `curiosity.resolve` on the asked route, whose callers have judged the turn
    his. The relation is his words for it ("my partner") when they hold one of
    `RELATION_WORDS`, else his answer whole; one already there is superseded.
    The change is put on the row as it is now (`cas_update`). Returns whether
    it landed on a record."""
    words = truncate(" ".join(str(answer or "").split()), 300)
    if not words or not str(source or "").startswith(TURN_REF_PREFIX):
        return False
    relation = cut_relation(words) or words
    told = {"quote": words, "turn": truncate(str(source), 100), "asked": str(curiosity)}
    day = local_date(now, tz)
    done: dict[str, Any] = {}

    def op(state: dict[str, Any]) -> None:
        done.clear()
        people = dict(state.get("people") or {})
        target = person_key(people, key) or ""
        record = people.get(target) if target else None
        if not isinstance(record, Mapping):
            return
        record = dict(record)
        set_relation(record, relation, told, day=day, why="he answered who they are")
        record[RELATION_ASKED_FIELD] = {**dict(record.get(RELATION_ASKED_FIELD) or {}),
                                        "answered": told["turn"]}
        people[target] = record
        state["people"] = people
        done["person"] = target

    if cas_update(store, STATE, [op], writer=WRITER, shape=load_row) is None \
            or not done.get("person"):
        return False
    append_ledger(store, LEDGER_SOURCE, {
        "event": RELATION_TOLD_EVENT, "date": day, "person": done["person"],
        "relation": truncate(relation, RELATION_CHARS), "source": told["turn"],
        "curiosity": told["asked"]}, writer=WRITER)
    return True


def repair(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 569: THE LANDING'S OWN PASS over the records another build wrote,
    run at the brain's boot (`brain.mind_loop.loop.MindLoop.attach`) and, the
    same per record, in every people nightly (`_nightly_pass`). Every record
    but his: a relation with no words of his as its source is superseded
    (kept), then set again from his words if the store holds them
    (`stated_relation`); a fact that fails the test moves to the archive
    marked `superseded`; a pointer to a `fact.*` row not stated and cited
    moves to `FACT_KEYS_SUPERSEDED_FIELD` (the row stays); a record left with
    no relation is asked about once (`arm_relation_asks`). Nothing is
    deleted. Reads first and writes nothing when no record changes; the
    change is put on the row as it is now (`cas_update`, the 552 guard). No
    model call. Never raises. `{repaired, asked, relations}`."""
    out: dict[str, Any] = {"repaired": [], "asked": [], "relations": {}}
    try:
        state = load(store)
        held = {str(k): r for k, r in (state.get("people") or {}).items()
                if isinstance(r, Mapping) and slug(k) != PRIMARY}
        if not held:
            return out
        uncited: set[str] = set()
        for record in held.values():
            for fkey in record.get(FACT_KEYS_FIELD) or ():
                got = store.get("state", str(fkey))
                payload = got.get("json") if isinstance(got, Mapping) else None
                if not isinstance(payload, Mapping) or not cited_row(payload):
                    uncited.add(str(fkey))
        stated = {k: stated_relation(store, k, r) for k, r in held.items()
                  if not has_source(r)}
    except Exception:  # noqa: BLE001 - a boot never costs the brain
        log.warning("people: the repair could not read the records", exc_info=True)
        return out
    day = local_date(now, tz)
    run: dict[str, Any] = {}

    def op(row: dict[str, Any]) -> None:
        run.clear()
        run.update({"archived": {}, "asks": [], "repaired": [], "relations": {}})
        people = dict(row.get("people") or {})
        for key in held:
            raw = people.get(key)
            if not isinstance(raw, Mapping):
                continue
            record = copy.deepcopy(dict(raw))
            got = repair_record(record, day=day, uncited=uncited)
            said = stated.get(key)
            if said is not None:
                set_relation(record, *said, day=day, why="his words in the store")
            if mark_relation_ask(record, day=day):
                run["asks"].append(key)
            if record != raw:
                run["repaired"].append(key)
                run["relations"][key] = {"was": got["relation"],
                                         "now": record.get(RELATION_FIELD) or ""}
                if got["facts"]:
                    run["archived"][key] = got["facts"]
                people[key] = record
        row["people"] = people

    probe = copy.deepcopy(state)
    op(probe)
    if not run["repaired"]:
        return out
    try:
        if cas_update(store, STATE, [op], writer=WRITER, shape=load_row) is None:
            return out
        archive_onto(store, run["archived"])
        landed = load(store).get("people") or {}
        out["asked"] = arm_relation_asks(store, landed, run["asks"], now=now)
        out["repaired"], out["relations"] = list(run["repaired"]), dict(run["relations"])
        append_ledger(store, LEDGER_SOURCE, {
            "event": REPAIRED_EVENT, "date": day, **out,
            "facts": {k: [f.get("text") for f in v] for k, v in run["archived"].items()}},
            writer=WRITER)
    except Exception:  # noqa: BLE001 - a boot never costs the brain
        log.warning("people: the repair did not complete", exc_info=True)
    return out


@row_writer
def withdraw_fact(store: StoreLike, who: str, text: str, *, date: str,
                  status: str) -> int:
    """BRIEF 447: the adopted copy of a fact the robot forgot or corrected,
    moved to the person's archive under `status` at once.

    Without this the copy `adopt_tool_facts` made would stay in the record --
    and in the briefing's "He has told me:" lines -- until the next nightly.
    Moved, never deleted (`archived_as` is `retracted` or `superseded`).
    Returns how many copies moved.
    """
    if status not in FACT_WITHDRAWN:
        raise ValueError(f"status must be one of {FACT_WITHDRAWN}")
    gone = slug(text)
    if not slug(who) or not gone:
        return 0
    state = load(store)
    people = dict(state.get("people") or {})
    #: BRIEF 584: the record `who` is by the one resolution (a fact row kept
    #: under a name the record goes by is that record's).
    key = person_key(people, who) or ""
    record = people.get(key) if key else None
    if not isinstance(record, Mapping):
        return 0
    record = dict(record)
    facts = list(record.get("facts") or ())
    moved = [f for f in facts if isinstance(f, Mapping) and slug(f.get("text")) == gone]
    if not moved:
        return 0
    record["facts"] = [f for f in facts if f not in moved]
    people[key] = record
    state["people"] = people
    archive_onto(store, {key: [{**f, "archived_as": status, "archived_on": date}
                               for f in moved]})
    save(store, state)
    return len(moved)


@row_writer
def withdraw_thought(store: StoreLike, who: str, key: str) -> int:
    """BRIEF 597: a thought superseded or withdrawn leaves its person's record
    at once (the `fact.*` row keeps it, marked; nothing is deleted). A
    thought is never among the record's `facts`, so `withdraw_fact` is not
    asked: it matches by words, and would take his same words with it."""
    state = load(store)
    people = dict(state.get("people") or {})
    rkey = person_key(people, who) or ""
    record = people.get(rkey) if rkey else None
    if not isinstance(record, Mapping):
        return 0
    held = list(record.get(THOUGHTS_FIELD) or ())
    kept = [t for t in held if not (isinstance(t, Mapping) and t.get("key") == key)]
    if len(kept) == len(held):
        return 0
    people[rkey] = {**record, THOUGHTS_FIELD: kept}
    state["people"] = people
    save(store, state)
    return len(held) - len(kept)



@row_writer
def note(store: StoreLike, name: str, text: str, *, date: str, warmth: float = 0.0) -> bool:
    """A live note: the ring of 20, the familiarity bump, the warmth delta.

    Lifts a tombstone, as the rules' three explicit acts do
    (`people.py:188-205,639-653`).
    """
    key = slug(name)
    if not key:
        return False
    if is_stranger_key(name) or is_stranger_key(key):
        #: BRIEF 402: a note about a stranger's handle mints nothing and lifts no
        #: tombstone; the row says so, so the refusal is countable.
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "note", "person": key, "date": date,
                       "minted": False, "why": "not_an_identity"}, writer=WRITER)
        return False
    state = load(store)
    people = dict(state.get("people") or {})
    #: BRIEF 584: the record by the one resolution; a name two records go by
    #: notes neither and mints none.
    key = person_key(people, name) or ""
    if not key:
        return False
    state["forgotten"] = [n for n in (state.get("forgotten") or ()) if slug(n) != key]
    record = dict(people.get(key) or new_record(name, date=date))
    notes = list(record.get("notes") or [])
    notes.append({"at": date, "text": truncate(text, 400)})
    record["notes"] = notes[-NOTES_RING:]
    record["last_noted"] = date
    note_bump(record)
    warmth_step(record, date=date, delta=warmth)
    record["status"] = status_for(record, date=date)
    people[key] = record
    state["people"] = people
    save(store, state)
    append_ledger(store, LEDGER_SOURCE,
                  {"event": "note", "person": key, "date": date, "warmth": warmth},
                  writer=WRITER)
    return True


def forget(store: StoreLike, name: str, *, purge: bool = False, now: float | None = None,
           report: dict[str, Any] | None = None) -> bool:
    """s7: the whole person -- record and archive -- and a tombstone; and
    (TOPIC PAGES 3.5) their page, whether or not there was ever a record
    (someone only heard about has a page and no record), at once.

    The record half is its own guarded writer (`_forget_record`) and the page
    half another (`pages.forget_page`), run after it: BRIEF 550, the draft ran
    the page half inside the record's run, where a moved interests row re-ran
    the whole forget (a second `forget` ledger row). `now` is the caller's
    clock (the page's stamps); `report`, when given, is filled with what the
    page half did. Returns whether there was a record."""
    import time as _time

    existed = _forget_record(store, name, purge=purge)
    try:
        from . import pages

        done = pages.forget_page(store, slug(name),
                                 now=_time.time() if now is None else float(now))
    except Exception:  # noqa: BLE001 - the forgotten list stands; the nightly clears it
        log.warning("people: the forgotten person's page was not cleared", exc_info=True)
        done = {"page": False, "questions": [], "unlinked": [], "vector": False,
                "error": True}
    if report is not None:
        report.update(done)
    return existed


@row_writer
def _forget_record(store: StoreLike, name: str, *, purge: bool = False) -> bool:
    """`forget`'s record half: the record leaves `people`, the name goes on
    `forgotten`, the archive goes too when `purge`; one `forget` ledger row."""
    state = load(store)
    people = dict(state.get("people") or {})
    #: BRIEF 584: the record by the one resolution; a name two records go
    #: by removes neither (its speller is still put on the list).
    found = person_key(people, name)
    key = found or slug(name)
    existed = found is not None and people.pop(found, None) is not None
    state["people"] = people
    state["forgotten"] = sorted({*(state.get("forgotten") or ()), key})
    save(store, state)
    if purge:
        archive_onto(store, {}, purge=[key])
    append_ledger(store, LEDGER_SOURCE, {"event": "forget", "person": key, "purged": purge},
                  writer=WRITER)
    return existed


# ------------------------------------------------------------------ seams


def seam_curiosity(store: StoreLike, record: Mapping[str, Any], *, date: str) -> str | None:
    """s7's C1→B2: a thin, recent, non-primary person seeds one question.

    "a non-primary person seen in the last 3 days with <3 facts and no
    `person:<name>` curiosity seeds one (salience 0.5, observe)". The row is
    `curiosity.<slug>` -- `note_curiosity`'s own key, because the store
    contract is explicit that "the model's questions and the mind's must be one
    set or `HOOKS:` shows half of them".
    """
    name = str(record.get("name") or "")
    if not name or name == PRIMARY:
        return None
    if _days_between(record.get("last_seen") or date, date) > SEAM_SEEN_DAYS:
        return None
    if len(record.get("facts") or ()) >= SEAM_MIN_FACTS:
        return None
    question = f"who is {record.get('display') or name}, really?"
    key = f"{CURIOSITY_KEY_PREFIX}{slug(question)}"
    try:
        if store.get("state", key):
            return None
        store.set("state", key, {"json": {
            "question": question,
            "topic": f"person:{name}",
            "why": "they have been around and I know almost nothing about them",
            "status": "open",
            "salience": SEAM_CURIOSITY_SALIENCE,
            "resolve_via": "observe",
            "origin": "people",
            "last_seen": date,
        }}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a seam never costs the curator
        return None
    return key


# --------------------------------------------------------------- curation


def curate_messages(record: Mapping[str, Any], *, digest: Digest, note: str,
                    archive_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """s7's per-person prompt, and the `--from-digest` day context.

    "with `--from-digest` the day context is `Day:`+`Events:` from
    becoming.json plus that person's digest note", and the reason the day is
    given at all is recorded: "the SHARED day is general context, NOT
    necessarily about this person".
    """
    body = [
        f"Day: {digest.day_summary}",
        "Events: " + "; ".join(digest.events[:12]),
        f"About {record.get('display') or record.get('name')}: {note}",
        "",
        "What is known already:",
        *(f"- [{f.get('id')}] ({f.get('kind')}/{f.get('provenance')}) {f.get('text')}"
          for f in (record.get("facts") or ())),
    ]
    if archive_rows:
        body += ["", "Archived, for context only (do not re-add):",
                 *(f"- {f.get('text')}" for f in archive_rows)]
    body += ["", "Recent notes:",
             *(f"- {n.get('text')}" for n in (record.get("notes") or ())[-NOTES_KEEP:])]
    system = (
        "You keep one honest page per person. Add only what today actually"
        " shows, drop what is no longer true by id, and write a summary of at"
        #: BRIEF 613: the summary is clipped to SUMMARY_CHARS characters, and
        #: "24 words" was a bound nothing kept.
        f" most {SUMMARY_CHARS} characters. The day is shared context and is not"
        " necessarily about this person."
    )
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def apply_curation(record: dict[str, Any], payload: Mapping[str, Any], *,
                   date: str) -> tuple[int, list[dict[str, Any]]]:
    """s7: "adds deduped by text; dropped facts archived as `curated`;
    summary[:200]; notes trimmed to the last 3"."""
    added = 0
    for row in payload.get("add") or ():
        if not isinstance(row, Mapping):
            continue
        made = add_fact(record, row.get("text"), kind=str(row.get("kind") or "event"),
                        provenance=str(row.get("provenance") or "observed"), date=date,
                        source="curator")
        added += 1 if made else 0
    dropped_ids = {str(i) for i in (payload.get("drop") or ())}
    dropped: list[dict[str, Any]] = []
    if dropped_ids:
        keep = []
        for fact in record.get("facts") or ():
            if str(fact.get("id")) in dropped_ids:
                dropped.append({**fact, "archived_as": "curated", "archived_on": date})
            else:
                keep.append(fact)
        record["facts"] = keep
    summary = str(payload.get("summary") or "").strip()
    if summary:
        record["summary"] = truncate(summary, SUMMARY_CHARS)
    record["notes"] = list(record.get("notes") or ())[-NOTES_KEEP:]
    return added, dropped


def wants_model(record: Mapping[str, Any], *, date: str) -> bool:
    """s7: "only if they have notes, were seen in the last 2 days, or have no summary"."""
    if record.get("notes"):
        return True
    if not record.get("summary"):
        return True
    return _days_between(record.get("last_seen") or date, date) <= SEEN_RECENT_DAYS



# ------------------------------------------- BRIEF 567: a person he names


def named_sources(store: StoreLike, state: Mapping[str, Any], digest: Any,
                  target_date: _date, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """What the leg's one call is shown: his turns of the robot-day (the live
    session, his sources only), the person facts in force that no record holds
    (`fact.<who>.*`, not his own, by the pages' own test of a person), the
    person pages that no record holds, and the records kept. Reads only;
    never raises (a read that fails shows nothing)."""
    from . import interests, page_cards, pages

    day = target_date.isoformat()
    people = dict(state.get("people") or {})
    held = {key_slug(n, limit=24) for k, r in people.items() if isinstance(r, Mapping)
            for n in names_of(str(k), r)}
    forgotten = {slug(n) for n in (state.get("forgotten") or ())}
    out: dict[str, Any] = {"turns": [], "facts": {}, "pages": {}, "known": []}
    session = str(getattr(digest, "session_id", "") or "")
    try:
        turns = interests.his_turns(store, target_date, tz=tz, session_id=session)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("people: his turns could not be read", exc_info=True)
        turns = []
    out["turns"] = [{"ref": f"t{t.get('id')}",
                     "text": truncate(" ".join(str(t.get("text") or "").split()),
                                      NAMED_TURN_CHARS)}
                    for t in turns[-NAMED_TURNS:]]
    #: 569 (b): his replies to the robot's own questions of the day, by the
    #: existing attribution, whatever their source tag; each carries the
    #: question it answers, where the name comes from.
    out["asked"] = {}
    try:
        from . import daynotes

        start, end = daynotes.note_day_bounds(target_date, tz)
        mine = store.query("turns", where={"role": "assistant",
                                           "session_id": session or interests.live_session()},
                           order="id desc", limit=interests.TURN_SCAN)
        mine = [r for r in mine if (epoch(r.get("ts")) or 0.0) >= start
                and (epoch(r.get("ts")) or end) < end]
        replies = asked_replies(store, mine)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("people: the robot's questions could not be read", exc_info=True)
        replies = {}
    have = {t["ref"] for t in out["turns"]}
    for tid in sorted(replies, key=int)[-NAMED_TURNS:]:
        reply = replies[tid]
        out["asked"][tid] = {"id": reply["id"],
                             "question": truncate(reply["question"], NAMED_TURN_CHARS)}
        if f"t{tid}" not in have:
            out["turns"].append({"ref": f"t{tid}", "text": truncate(
                " ".join(str(reply["reply"].get("text") or "").split()), NAMED_TURN_CHARS)})
    try:
        rows = store.query("state", where={"key": {"like": f"{FACT_KEY_PREFIX}%"}},
                           order="key")
    except Exception:  # noqa: BLE001
        log.warning("people: the fact rows could not be read", exc_info=True)
        rows = []
    shown = 0
    for row in rows:
        key, payload = str(row.get("key") or ""), row.get("json")
        who = pages.fact_who(key)
        if not who or who == PRIMARY or who in held or not isinstance(payload, Mapping):
            continue
        name = str(payload.get("who") or who)
        if slug(name) in forgotten or is_stranger_key(name) or shown >= NAMED_FACTS_SHOWN:
            continue
        if not payload.get("fact") or not tool_fact_in_force(payload, date=day):
            continue
        try:
            if not pages._keys_a_person(store, payload):
                continue
        except Exception:  # noqa: BLE001 - by key when it cannot be read
            pass
        entry = out["facts"].setdefault(who, {"name": name, "facts": [], "keys": []})
        #: BRIEF 597: the robot's own inference reads as that, never as his.
        entry["facts"].append(truncate(str(payload["fact"]), 300)
                              + (f" ({THOUGHT_MARK})" if is_thought(payload) else ""))
        entry["keys"].append(key)
        shown += 1
    try:
        istate = interests.load(store)
        for entry in interests.entries(istate, status=None):
            if interests.kind_of(entry) != interests.KIND_PERSON or entry.get(
                    interests.FORGOTTEN_FIELD) or entry.get(interests.MERGED_INTO_FIELD):
                continue
            pid = str(entry.get(interests.ID_FIELD) or "")
            if not pid or pid == PRIMARY or pid in held or pid in out["pages"]:
                continue
            page = pages.load_page(store, pid) or {}
            out["pages"][pid] = {
                "name": str(entry.get("topic") or pid),
                "names": [str(n) for n in (entry.get(interests.NAMES_FIELD) or ())],
                #: BRIEF 576 (ruling b): with its standing mark, as every level.
                "gist": truncate(page_cards.gist_of(page), 300) if page.get("gist") else ""}
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("people: the person pages could not be read", exc_info=True)
    out["known"] = sorted(str(r.get("display") or k) for k, r in people.items()
                          if isinstance(r, Mapping) and slug(k) != PRIMARY)
    return out


def named_messages(sources: Mapping[str, Any]) -> list[dict[str, str]]:
    """The one call's prompt. The judgement asked for is the brief's: is this
    someone in HIS life, as he spoke of them, or a name in passing."""
    body = ["His words today:"]
    asked = sources.get("asked") or {}

    def line(t: Mapping[str, Any]) -> str:
        q = asked.get(str(t["ref"])[1:])
        head = f'(answering my question "{q["question"]}") ' if q else ""
        return f"[{t['ref']}] {head}{t['text']}"

    body += [line(t) for t in sources.get("turns") or ()] or ["(none)"]
    body += ["", "Facts already kept about people with no record:"]
    facts = sources.get("facts") or {}
    body += [f"- {v['name']}: {f}" for v in facts.values() for f in v["facts"]] or ["(none)"]
    body += ["", "Pages already kept about people with no record:"]
    page_rows = sources.get("pages") or {}
    body += [f"- {v['name']}" + (f" (also {', '.join(v['names'])})" if v["names"] else "")
             + (f": {v['gist']}" if v["gist"] else "") for v in page_rows.values()] or ["(none)"]
    body += ["", "People I already keep a record of: "
             + (", ".join(sources.get("known") or ()) or "(none)")]
    system = (
        "You keep the robot's record of the people in Ryan's life. From his"
        " words and what is already kept, list each person he spoke of as"
        " someone in his life: family, a partner, a friend, a colleague, a"
        " neighbour. A public figure, an author, an artist, a character, or a"
        " name he only mentioned in passing is NOT someone in his life: give"
        " them in_his_life false. For each person: their name as he says it,"
        " other names he uses for them, how they relate to him in his own words"
        " (\"my partner\"), and only lasting things he said about them (not a"
        " passing mood). Use only names that appear above. Never list Ryan."
        " A relation is given ONLY when his words above state it: copy those"
        " words exactly as relation_quote and the [ref] of that line as"
        " relation_turn. Never guess a relation from what they talked about;"
        " when he never said it, give relation, relation_quote and"
        " relation_turn as empty strings. Each fact likewise: only one he"
        " stated, provenance stated, with his exact words as quote and the"
        " line's [ref] as turn. A line marked (answering my question ...) is his"
        " reply to my question; the person my question names is the one his"
        " reply is about. "
        #: BRIEF 775: his words are machine-heard; a slip is read by what fits.
        + common.MISHEARD_WORD_LINE
    )
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def named_turns(sources: Any) -> dict[str, str]:
    """BRIEF 569: the turns the call was shown, `{id: text}` as shown, the
    only words a relation or fact on a record may be quoted from."""
    out: dict[str, str] = {}
    for turn in (sources or {}).get("turns") or () if isinstance(sources, Mapping) else ():
        tid = _turn_id(turn.get("ref")) if isinstance(turn, Mapping) else ""
        if tid:
            out[tid] = str(turn.get("text") or "")
    return out


def _named_call(store: StoreLike, digest: Any, state: Mapping[str, Any],
                target_date: _date, *, tz: str) -> dict[str, Any]:
    """BRIEF 567: THE LEG'S ONE MODEL CALL, made before the guarded pass (so
    a moved row never asks twice) and only when there is something to judge.
    `{payload, why, sources, words}`; `words` is every word it was shown, the
    grounding a name must have."""
    sources = named_sources(store, state, digest, target_date, tz=tz)
    out: dict[str, Any] = {"payload": None, "why": "nothing to judge", "sources": sources,
                           "words": set()}
    if not (sources["turns"] or sources["facts"] or sources["pages"]):
        return out
    texts = [t["text"] for t in sources["turns"]]
    texts += [q["question"] for q in (sources.get("asked") or {}).values()]
    texts += [f"{v['name']} {' '.join(v['facts'])}" for v in sources["facts"].values()]
    texts += [f"{v['name']} {' '.join(v['names'])} {v['gist']}"
              for v in sources["pages"].values()]
    texts += list(sources["known"])
    out["words"] = {w for t in texts for w in slug(t).split()}
    messages = named_messages(sources)
    payload, why = call_json(
        digest, messages, NAMED_SCHEMA, schema_name="people_named",
        deadline_s=sized_deadline_s(messages, NAMED_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
        max_tokens=NAMED_MAX_TOKENS, consumer=NAMED_CONSUMER,
        #: BRIEF 562: every nightly call waits out a hold.
        wait_held=True)
    out["payload"], out["why"] = payload, why
    return out


def _ask_text(name: str, other: str) -> str:
    return f"Is {name} the same person as {other}, or someone else?"


def admit(people: dict[str, Any], name: str, *, day: str, lexicon: Any = None,
          faceless: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """BRIEF 567: the enrolment gate's step for one enrolled name, on the row
    handed in (mutated). A faceless record it is (by key or the alias path)
    JOINS it; a faceless record the one matcher only half-joins is held apart
    from the new record and asked about; else the record is minted as before.
    `{key, via, ask}`. Saves nothing. Pure on `people`."""
    pool = [k for k, r in people.items() if is_faceless(r)]
    how, other = same_person(people, [name], lexicon=lexicon, among=pool)
    if how == "ambiguous":
        #: BRIEF 584: a name two records go by joins neither and mints none.
        return {"key": "", "via": "", "ask": None}
    if how == "same":
        record = dict(people[other])
        joined = join_face(record, date=day)
        people[other] = record
        via = "name" if slug(other) == slug(name) else "alias"
        return {"key": other, "via": via if joined else "", "ask": None}
    key = slug(name)
    if key in people:
        return {"key": key, "via": "", "ask": None}
    record = new_record(name, date=day)
    ask = None
    if how == "doubt":
        record[APART_FIELD] = [other]
        ask = (key, other)
    people[key] = record
    return {"key": key, "via": "", "ask": ask}


def apply_named(people: dict[str, Any], payload: Mapping[str, Any] | None, *, day: str,
                words: set[str], lexicon: Any = None,
                forgotten: set[str] | frozenset[str] = frozenset(),
                turns: Mapping[str, str] | None = None,
                asked: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """BRIEF 567: the call's answer on the row handed in (mutated). Each person
    it says is in his life, by a name the rows it was shown carry, is found
    (`same_person`) or minted faceless; their aliases, relation (his words,
    quoted) and facts (`add_fact`, under the existing decay) go on the
    record. A doubtful match is minted apart and asked about once. Saves
    nothing. `{minted, added, apart, asks}`.

    BRIEF 569: the relation and each fact go on only with his words, quoted
    from the turn of his they cite (`turns`, `{id: text}`, the turns the call
    was shown): `relation_from` and `his_fact` refuse the rest. A relation he
    states that differs from the record's supersedes it (`set_relation`)."""
    turns = dict(turns or {})
    out: dict[str, Any] = {"minted": [], "added": {}, "apart": [], "asks": []}
    for row in (payload or {}).get("people") or ():
        if not isinstance(row, Mapping) or row.get("in_his_life") is not True:
            continue
        name = " ".join(str(row.get("name") or "").split())
        key = slug(name)
        if not key or key == PRIMARY or key in forgotten or is_stranger_key(name):
            continue
        if not set(key.split()) <= words:
            continue  # a name the rows it was shown never carry
        aliases = [a for a in (row.get("aliases") or ()) if isinstance(a, str)
                   and slug(a) and set(slug(a).split()) <= words]
        how, other = same_person(people, [name, *aliases], lexicon=lexicon)
        if how == "ambiguous":
            continue  # BRIEF 584: never merged into either, never a third
        if how == "same":
            record = dict(people[other])
        else:
            if key in people:
                continue
            record = new_faceless(name, date=day)
            if how == "doubt":
                record[APART_FIELD] = [other]
                out["apart"].append(key)
                out["asks"].append((key, other))
            out["minted"].append(key)
            other = key
        add_names(record, aliases if slug(record.get("name")) == key else [name, *aliases])
        said = relation_from(row, turns, [name, *aliases, *names_of(other, record)],
                             asked)
        if said is not None:
            set_relation(record, *said, day=day, why="he said another")
        added = 0
        for fact in row.get("facts") or ():
            cite = his_fact(fact, turns) if isinstance(fact, Mapping) else None
            if cite is None:
                continue
            made = add_fact(record, fact.get("text"), kind=str(fact.get("kind") or "event"),
                            provenance=HIS_PROVENANCE, date=day, source=NAMED_SOURCE)
            if made is not None:
                made.update(cite)
                added += 1
        if added:
            note_bump(record)
            out["added"][other] = added
        people[other] = record
    return out


# ------------------------------------------------------------- the faculty


def _nightly_pass(store: StoreLike, digest: Any, d: Digest, state: dict[str, Any],
                  memo: dict[str, Any], *, archive: Mapping[str, Any], day: str,
                  target_date: _date, tz: str, events: Mapping[str, Any],
                  taste_words: Sequence[str]) -> dict[str, Any]:
    """BRIEF 552: the nightly's change to the row it is handed (mutated in
    place). Runs again on a row that moved; every effect outside the row (a
    model call, a ledger row, a curiosity row) is done once and held in `memo`."""
    tombstone_strangers(store, state, logged=memo["tombstoned"])
    people = dict(state.get("people") or {})
    known = enrolled(store, state)
    seen = seen_on(store, target_date, tz=tz) | seen_live_on(state, target_date, tz=tz)
    tombstoned = {slug(n) for n in (state.get("forgotten") or ())}

    # Enrollment: a digest name is only admitted if perception knows it. "never
    # infer a visitor" is the digest prompt's rule; this is the store's.
    #: BRIEF 567: through `admit`, so an enrolled name a faceless record
    #: already is (by key or alias) joins it rather than making a second.
    lexicon = memo.get("lexicon")
    joined: list[dict[str, Any]] = []
    asks: list[tuple[str, str]] = []
    admitted = [name for name in d.names if slug(name) in known]
    admitted += sorted(seen & known - tombstoned)
    for name in admitted:
        key = slug(name)
        if not key or key in tombstoned:
            continue
        got = admit(people, name, day=day, lexicon=lexicon)
        if got["via"]:
            joined.append({"person": got["key"], "via": got["via"], "as": key})
        if got["ask"]:
            asks.append(got["ask"])
    #: The sightings, by record: a name a record goes by is that record
    #: (BRIEF 584: the one resolution; an ambiguous name is neither's).
    seen = {k for k in (person_key(people, n) for n in seen) if k}
    #: and the arrivals the cadence reads, by record the same way.
    arrivals: dict[str, list[float]] = {}
    for name, ats in (events or {}).items():
        who = person_key(people, name)
        if who:
            arrivals.setdefault(who, []).extend(ats)
    #: BRIEF 567: the one call's answer, minted onto the row as it is now.
    named_call = memo.get("named") or {}
    named = apply_named(people, named_call.get("payload"), day=day,
                        words=set(named_call.get("words") or ()),
                        lexicon=lexicon, forgotten=tombstoned,
                        turns=named_turns(named_call.get("sources")),
                        asked=(named_call.get("sources") or {}).get("asked"))
    asks += named["asks"]
    relation_asks: list[str] = []

    healthy = True
    curated: list[str] = []
    archived_of: dict[str, list[dict[str, Any]]] = {}
    for key, raw in list(people.items()):
        record = dict(raw)
        record.setdefault("name", key)
        if key in seen and str(record.get("last_seen") or "") < day:
            #: 392: only ever FORWARD -- the live writer may already have
            #: stamped today, and the target date is yesterday.
            record["last_seen"] = day
        familiarity_step(record, date=day, seen=key in seen)
        warmth_step(record, date=day)
        record["cadence_days"] = cadence_days(arrivals.get(key, ()))
        #: BRIEF 569: a relation or fact another build put on with no words
        #: of his is superseded (kept), and a record with no relation is
        #: marked to be asked, once (the question is put after the save).
        repaired = repair_record(record, day=day)
        adopt_tool_facts(store, record, date=day)
        if mark_relation_ask(record, day=day):
            relation_asks.append(key)
        archived = repaired["facts"] + decay_facts(record, date=day,
                                                   taste_words=taste_words)
        note_text = d.note_for(record.get("display") or key)
        #: BRIEF 567: a faceless record is not curated from the day of who
        #: was in the room; its facts are the named call's and his rows'.
        if is_faceless(record):
            pass
        elif wants_model(record, date=day) and (note_text or d.day_summary
                                                or record.get("notes")):
            if key not in memo["curation"]:
                curate = curate_messages(
                    record, digest=d, note=note_text,
                    archive_rows=archive_slice(archive, key, [note_text]))
                payload, _why = call_json(
                    digest,
                    curate,
                    CURATE_SCHEMA, schema_name="person",
                    deadline_s=sized_deadline_s(curate, MODEL_MAX_TOKENS,
                                                floor=MODEL_TIMEOUT_S),
                    max_tokens=MODEL_MAX_TOKENS,
                    consumer="people.curate",
                    #: BRIEF 561: one call a person; a held call waits for the
                    #: hold to lift rather than losing that person's night.
                    wait_held=True,
                )
                memo["curation"][key] = payload
            payload = memo["curation"][key]
            if payload is None:
                healthy = False
            else:
                added, dropped = apply_curation(record, payload, date=day)
                archived += dropped
                curated.append(key)
                if added:
                    note_bump(record)
        archived_of[key] = list(archived)
        record["status"] = status_for(record, date=day)
        #: BRIEF 567: "they have been around" is never said of a faceless one.
        if key not in memo["seeds"] and not is_faceless(record):
            memo["seeds"][key] = seam_curiosity(store, record, date=day)
        people[key] = record

    state["people"] = people
    state["version"] = STATE_VERSION
    return {"people": people, "seen": seen, "curated": curated, "healthy": healthy,
            "archived": archived_of,
            "seeds": [k for k in (memo["seeds"].get(p) for p in people) if k],
            "joined": joined, "named": named, "asks": asks,
            "relation_asks": relation_asks}


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s4.5's `relationships`: `people.py run --from-digest`, on the target date.

    The mechanical half always runs -- cadence, familiarity, warmth, fact
    decay, status -- and the model half is per person and optional: "people_run
    false if any person's model call failed; run continues mechanically",
    reason recorded as "degrades to decay-only".
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date)
    d = Digest.of(store, digest, target_date)
    archive = load_archive(store)
    events = arrival_events(store, now=now)
    taste_words = _taste_words(store)
    #: BRIEF 552: THE PASS IS PUT ON THE ROW AS IT IS AT THE SAVE. The brain
    #: writes `mind.people` while this child spends minutes in model calls (a
    #: sighting, a note, a withdrawn fact), so the pass is one op on the row
    #: (`common.cas_update`): when the row moved, the mechanical half runs
    #: again on the row as it now is and the model half is NOT re-asked --
    #: each person's curation answer, the tombstone rows and the curiosity
    #: seeds are recorded the first time (`memo`) and only re-applied.
    memo: dict[str, Any] = {"curation": {}, "tombstoned": set(), "seeds": {}}
    #: BRIEF 567: the one matcher's lexicon and the leg's one call, read and
    #: asked before the guarded pass, so a moved row re-applies, never re-asks.
    from . import subject

    memo["lexicon"] = subject.lexicon(store)
    memo["named"] = _named_call(store, digest, load(store), target_date, tz=tz)
    out: dict[str, Any] = {}

    def op(state: dict[str, Any]) -> None:
        out.clear()
        out.update(_nightly_pass(store, digest, d, state, memo, archive=archive, day=day,
                                 target_date=target_date, tz=tz, events=events,
                                 taste_words=taste_words))

    written = cas_update(store, STATE, [op], writer=WRITER, shape=load_row)
    if written is None or not out:
        #: The give-up (an ERROR naming the row, in `cas_update`): nothing of
        #: the pass is written and the leg fails, to be retried for the date.
        return {"ok": False, "date": day,
                "error": f"state {STATE} could not be written (moved on every attempt)"}
    archive_onto(store, out["archived"])
    people, seen, curated, seeds = (out["people"], out["seen"], out["curated"],
                                    out["seeds"])
    named = _after_named(store, out, memo["named"], day=day, now=now)
    healthy, tombstoned_now = out["healthy"], sorted(memo["tombstoned"])
    gap = "no opinions engine in this slice: the A3 warmth blend and the C1→A3 seam are skipped"
    record_gap(store, "relationships", gap)
    stamp_integrated(store, "relationships", now)
    append_ledger(store, LEDGER_SOURCE, {
        "event": "nightly", "date": day, "people": len(people),
        "seen": sorted(seen), "curated": curated, "seeds": seeds,
        "people_run": healthy, "tombstoned": tombstoned_now,
    }, writer=WRITER)
    return {"ok": True, "date": day, "people": len(people), "seen": sorted(seen),
            "curated": curated, "seeds": seeds, "people_run": healthy, "gap": gap,
            "tombstoned": tombstoned_now, "named": named}


def _after_named(store: StoreLike, out: Mapping[str, Any], call: Mapping[str, Any], *,
                 day: str, now: float) -> dict[str, Any]:
    """BRIEF 567: after the pass landed, its side effects, once: a ledger row
    per face joined, the question put to him for each pair held apart (by
    the existing ask route: `curiosity.add`, `resolve_via` asked), and one
    `named` row of what the call did."""
    from . import curiosity

    people = out.get("people") or {}
    for row in out.get("joined") or ():
        append_ledger(store, LEDGER_SOURCE, {"event": JOINED_EVENT, "date": day, **row},
                      writer=WRITER)
    asked: list[str] = []
    for key, other in dict.fromkeys(tuple(a) for a in out.get("asks") or ()):
        mine, theirs = people.get(key) or {}, people.get(other) or {}
        question = _ask_text(str(mine.get("display") or key),
                             str(theirs.get("display") or other))
        try:
            made = curiosity.add(store, question, now=now,
                                 about=str(mine.get("display") or key),
                                 resolve_via=ASK_ROUTE, origin=NAMED_ORIGIN)
        except Exception:  # noqa: BLE001 - the record stands; the question is lost
            log.warning("people: the question about %s was not asked", key, exc_info=True)
            continue
        if made.get("key"):
            asked.append(str(made["key"]))
    #: BRIEF 569: who each one is to him, asked once per person by key.
    asked += arm_relation_asks(store, people, list(out.get("relation_asks") or ()),
                               now=now)
    named = dict(out.get("named") or {})
    result = {"minted": list(named.get("minted") or ()),
              "added": dict(named.get("added") or {}),
              "apart": list(named.get("apart") or ()), "asked": asked,
              "joined": [r["person"] for r in out.get("joined") or ()],
              "called": call.get("why") != "nothing to judge",
              "why": str(call.get("why") or "")}
    if result["called"] or result["joined"]:
        append_ledger(store, LEDGER_SOURCE, {"event": NAMED_EVENT, "date": day, **result},
                      writer=WRITER)
    return result


def _taste_words(store: StoreLike) -> list[str]:
    """The taste keys, labels and keywords the fact-decay exemption reads."""
    from . import taste as taste_engine

    words: list[str] = []
    state = taste_engine.load(store)
    if taste_engine.depth_on(state):
        #: BRIEF 947b: after the apply, the label (no key, no keywords).
        return [str(row.get("label") or key.removeprefix(taste_engine.CONCEPT_PREFIX))
                for key, row in taste_engine.reader_rows(state, "all")]
    for key, row in (state.get("targets") or {}).items():
        words.append(str(key))
        if isinstance(row, Mapping):
            words.append(str(row.get("label") or ""))
            words.extend(str(w) for w in (row.get("keywords") or ()))
    return words


def show(store: StoreLike, name: str) -> dict[str, Any]:
    """L1: the card. L3 is never in it -- "never auto-surfaced" (s7)."""
    people = dict(load(store).get("people") or {})
    record = people.get(person_key(people, name) or "")
    if not isinstance(record, Mapping):
        return {}
    return {
        "name": record.get("name"),
        "display": record.get("display"),
        "status": record.get("status"),
        "familiarity": record.get("familiarity"),
        "warmth": record.get("warmth"),
        "summary": record.get("summary"),
        "cadence_days": record.get("cadence_days"),
        "last_seen": record.get("last_seen"),
        "facts": [f.get("text") for f in (record.get("facts") or ())],
    }


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: the 900 s per-child wall cap. s7's 60 s
    #: (people.py:46-47) is the curator call deadline, MODEL_TIMEOUT_S here.
    register(Faculty(name="people", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming",), tier="a", priority=2, order=50))


__all__ = [
    "ARCHIVE_STATE",
    "CADENCE_WINDOW_DAYS",
    "FACTS_CAP",
    "FACT_HALFLIFE_D",
    "FACT_RETRACTED",
    "FACT_SUPERSEDED",
    "FACT_WITHDRAWN",
    "PRIMARY",
    "PROVENANCE_SALIENCE",
    "STATE",
    "THOUGHTS_FIELD",
    "THOUGHT_MARK",
    "THOUGHT_STANDING",
    "TOLD_PROVENANCE",
    "add_fact",
    "adopt_tool_facts",
    "admit",
    "is_ambiguous",
    "name_index",
    "person_key",
    "fact_prefixes",
    "answer_relation",
    "apply_curation",
    "apply_named",
    "archive_slice",
    "arrival_events",
    "cadence_days",
    "curate_messages",
    "decay_facts",
    "empty_state",
    "enrolled",
    "fact_key",
    "familiarity_step",
    "is_thought",
    "forget",
    "is_faceless",
    "is_stranger_key",
    "key_slug",
    "load",
    "new_faceless",
    "new_record",
    "nightly",
    "note",
    "record_key_for",
    "resolve_key",
    "same_person",
    "register_faculties",
    "relation_from",
    "repair",
    "repair_record",
    "save",
    "seam_curiosity",
    "seen_on",
    "show",
    "status_for",
    "tombstone_strangers",
    "told_about",
    "told_fact",
    "tool_fact_in_force",
    "warmth_step",
    "withdraw_fact",
    "withdraw_thought",
]
