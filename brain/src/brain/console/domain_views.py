"""Task 112 B.3: the mind domain routes, the object list, and the run derivations.

Three things the Organism View needs and the API has no route for.

**262 REVERSED THE RULE THESE ROUTES WERE BUILT ON, AND THE OLD TEXT IS KEPT
HERE SO THE REVERSAL IS LEGIBLE.** It read: "A preoccupation, a curiosity, an
opinion, an intention are *his words*. These routes carry lengths, stamps,
labels and counts and never the text — not truncated, not a preview, not 'the
first forty characters'."

Ryan, 2026-10-23, asked directly in the session that made this change: *"the
console may list my curiosities and the other items. This is a personal hobby
project for myself and only I have access to the console"*; earlier the same
day, *"why can't I see the curiosities in the UI?"* and *"in fact all of these
sub tabs don't show the actual lists"*.

The count-only shape was ours and not his. The rule it came from protects
RECORDS — results files, logs, ledger reads quoted across boxes, peer
messages, test fixtures — and it was applied to the console as well, which is
**his own page, on his own box, behind his `CONSOLE_TOKEN`**, already
rendering his live chat. Hiding his data from him served nobody.

**SO: THESE ROUTES CARRY THE TEXT, AND EVERYTHING THAT LEAVES THE CONSOLE
STILL DEFAULTS TO COUNTS.** `chars` and `words` stay on every item beside the
text, because they are what a results file or a log line quotes by default,
and a reader who cannot get a length from the route is a reader who quotes the
sentence instead.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
from collections.abc import Mapping, Sequence
from typing import Any

from mind.asked import ITEMS as ASKED_ITEMS
from mind.asked import STATE as ASKED_STATE
from mind.asked import console_detail as asked_console_detail
from mind.asked import state_line as asked_state_line

#: **EACH DOMAIN'S SENTENCE FIELD IS IMPORTED FROM ITS WRITER, NEVER SPELLED
#: HERE** (262 amendment). This module used to read `text` for every domain
#: and `text` is a name NO mind writer uses for these rows: `concern`,
#: `summary`, `do` and `verdict` are the four, one per module, and the "what
#: it says" column 262 added was empty on every domain item page because of
#: it. Reader and writer share the key as one constant (CLAUDE.md), so the
#: constant lives beside each writer and arrives here by import -- a rename
#: there is a NameError here, which is the whole point of not copying it.
from mind.becoming import OPINION_SENTENCE_FIELD
from mind.belief import SENTENCE_FIELD as BELIEF_SENTENCE_FIELD
from mind.belief import console_detail as belief_console_detail
from mind.belief import console_line as belief_console_line
from mind.goals import ARCHIVE_MEMBER as GOALS_ARCHIVE
from mind.goals import ITEMS_MEMBER as GOALS_ITEMS
from mind.goals import SENTENCE_FIELD as GOAL_SENTENCE_FIELD
from mind.goals import STATE as GOALS_STATE
from mind.intentions import SENTENCE_FIELD as INTENTION_SENTENCE_FIELD
from mind.intentions import briefing_setting_view as _intentions_briefing_setting
from mind.intentions import is_task as _intentions_is_task
from mind.intentions import task_view as _intentions_task_view
from mind.loom import LOOM as _LOOM_SPEC
from mind.loom import NIGHTLY_STATE as LOOM_STATE
from mind.preoccupation import SENTENCE_FIELD as PREOCCUPATION_SENTENCE_FIELD
from mind.projects import goal_view as project_goal_view
from mind.residents import KIND_FROM_FIELD as CURIOSITY_KIND_FROM_FIELD
from mind.residents import KIND_QUESTION as CURIOSITY_KIND_QUESTION
from mind.residents import SENTENCE_FIELD as CURIOSITY_SENTENCE_FIELD
from mind.residents import curiosity_kind
from mind.reverie import REVERIE as _REVERIE_SPEC

from mind import objects_expiry as _objects_expiry

from ..row_keys import OBJECT_KEY, ROOM_OBJECTS
from . import faculty_views

log = logging.getLogger(__name__)

#: **DEFINED HERE RATHER THAN BESIDE ITS SCAN, because `MIND_DOMAINS` below
#: now names it**: `curiosity` and `reverie` are served by a prefix scan and
#: their specs carry the prefix. It sat ~660 lines down, which was fine while
#: only the scan used it and a NameError the moment a spec did.
CURIOSITY_PREFIX = "curiosity."

#: The sentence a curiosity row carries. `residents.arm_curiosity` writes
#: `question` (`residents.py:474`); `text` is kept ahead of it because the
#: items route also serves rows written before that name settled, and a
#: reader that drops a name can only be found by a row that uses it.
CURIOSITY_SAYS: tuple[str, ...] = ("text", CURIOSITY_SENTENCE_FIELD)

def _asked_members(body: Mapping[str, Any]) -> tuple[list[tuple[str | None, Any]], bool]:
    """BRIEF 859 (4): his asks keyed by id, the newest asked first."""
    rows = body.get(ASKED_ITEMS)
    if not isinstance(rows, list):
        return [], False
    rows = [r for r in rows if isinstance(r, Mapping)]
    rows.sort(key=lambda r: -float(r.get("asked_at") or 0.0))
    return [(str(r.get("id")), r) for r in rows], True


#: The mind state keys this module serves, and what each one's items are called
#: inside its payload. A key not here is not served -- the list is a whitelist
#: for the same reason `/api/series`' is.
MIND_DOMAINS: dict[str, dict[str, Any]] = {
    #: TASK 112 B.5 group 4. Every entry below is now the WRITER's own field
    #: name, checked in its source. Three were wrong and two domains are not
    #: pages at all; `goals` and `interests` were gone entirely, and each came
    #: back the day it had a writer (task 324; brief 649 slice 6).
    #:
    #: WAS `items: None`, which sends the reader down the singleton branch to
    #: `body["text"]` -- and `mind/preoccupation.py:169` writes `concerns`, a
    #: LIST. So this page reported `n: 0` for ever.
    "preoccupation": {"key": "mind.preoccupation", "items": "concerns",
                      "says": (PREOCCUPATION_SENTENCE_FIELD,),
                      "what": "what the robot keeps returning to"},
    #: `items` is not a key `mind.curiosity` has. Its row is
    #: `{top_question, top_salience, ts, resolved_refractory}` and the
    #: curiosities themselves are INDIVIDUAL state rows keyed `curiosity.<slug>`
    #: (~170 of them), so this is not a field rename: it needs a state-prefix
    #: scan returning a count and a distribution, never the keys, which are
    #: slugified from his conversation. `needs` says so on the response.
    #: **SERVED BY THE SCAN ITS OWN `needs` LINE NAMED, AND SO IS REVERIE**
    #: (262 amendment; planning ruled both, the brief's "reverie" being the
    #: instance and the pair the family). Neither row carries an items list
    #: -- `mind.curiosity` holds `{top_question, top_salience, ts,
    #: resolved_refractory}` and `mind.reverie` holds `last_nightly` -- so
    #: both pages were blank for their whole lives while the rows they
    #: wanted sat one key prefix away. The `needs` strings are GONE rather
    #: than left beside a `scan` that satisfies them: a route saying "not
    #: served yet" while serving is the published-claim fault this
    #: amendment has now fixed five times.
    "curiosity": {"key": "mind.curiosity", "items": "items",
                  "says": CURIOSITY_SAYS,
                  "scan": CURIOSITY_PREFIX,
                  #: TASK 112 C.6: the scan now EXISTS and the reason names it.
                  #: **THE POINTER NAMES THE ROUTE THAT ANSWERS, AND 262 IS
                  #: WHAT MADE IT WRONG.** Both `needs` strings ended
                  #: "`GET /api/mind/curiosities` is that scan" -- the
                  #: CENSUS, which returns counts and never a key. That was
                  #: the best pointer available when task 112 C.6 wrote it,
                  #: because the route that returns the rows did not exist
                  #: until 262 added `/api/mind/curiosities/items`. So a
                  #: reader following the sentence landed on counts and
                  #: still could not see the arms, which is the complaint
                  #: Ryan opened 262 with. gx10-1 found it by following the
                  #: sentence rather than reading it: a correct statement
                  #: made false by a later change, and the later change was
                  #: ours.
                  "what": "open questions it has not resolved"},
    #: The field name was right; the SHAPE was not. `becoming.py:1352` keeps
    #: `opinions` as a DICT keyed by id, and the reader accepted only a list.
    "opinions": {"key": "mind.opinions", "items": "opinions",
                 "says": (OPINION_SENTENCE_FIELD,),
                 "what": "positions it has formed"},
    "intentions": {"key": "mind.intentions", "items": "intentions",
                   "says": (INTENTION_SENTENCE_FIELD,),
                   "what": "what it means to do"},
    #: BRIEF 513 (6): the tasks with a time, from the same row: each item
    #: carries what, schedule, next due, due since and origin beside its text
    #: (`mind.intentions.task_view`, the one shape the tool's list uses too).
    "tasks": {"key": "mind.intentions", "items": "intentions",
              "says": (INTENTION_SENTENCE_FIELD,),
              "only": _intentions_is_task, "view": _intentions_task_view,
              #: BRIEF 678b (5): the morning briefing's ONE setting (his "stop
              #: the morning briefing" / "every morning"), beside the list.
              "beside": ("morning_briefing", _intentions_briefing_setting),
              "what": "tasks with a time: what, schedule, next due, due since, origin"},
    #: `mind.reverie` HAS A WRITER, and the comment that stood here saying it
    #: had no state row was the no-writer claim made from a census (TASK 112
    #: C.6, corrected): `mind/reverie.py` indeed declares a `WRITER` and no
    #: `STATE` constant, but `reverie.py:84-87` hands `REVERIE` to
    #: `loom.nightly_for`, whose `write_state(store, f"mind.{spec.name}", ...)`
    #: at `loom.py:287` writes `mind.reverie` with `spec.writer` every nightly.
    #: What the row carries is `last_nightly` -- a live-arm count against the
    #: cap -- and NOT an `items` list, so this page's `items` stays wrong for
    #: the same reason it was wrong before, and the reverie curiosities
    #: themselves are still `curiosity.reverie-<id>` rows needing the scan.
    "reverie": {"key": "mind.reverie", "items": "items",
                "says": CURIOSITY_SAYS,
                #: **THE ARM PREFIX IS THE FACULTY'S OWN, IMPORTED.**
                #: `reverie.py:76` sets `prefix="reverie-"` and
                #: `loom.py:237` builds every arm_id from it, so the keys
                #: are `curiosity.reverie-<hex>`. Spelling that here would
                #: be the console holding a literal no writer owns -- the
                #: exact fault this amendment removed from the sentence
                #: fields an hour ago.
                "scan": CURIOSITY_PREFIX + _REVERIE_SPEC.prefix,
                "what": "what it thought about when idle"},
    #: BRIEF 649 SLICE 6 (the plan's 7.9): LOOM, REVERIE'S TWIN, by the same
    #: scan. `mind/loom.py` is one mechanism under two `Spec`s: `nightly_for`
    #: writes `mind.loom` exactly as it writes `mind.reverie` (last night's
    #: count of live and expired arms, no list), and every realization it
    #: opens is a `curiosity.loom-<id>` row (`loom.py:apply`, the arm id built
    #: from `LOOM.prefix`). The key and the prefix are the faculty's own,
    #: imported; the summary is last night's count off the row.
    "loom": {"key": LOOM_STATE, "items": "items",
             "says": CURIOSITY_SAYS, "stamp": "row",
             "scan": CURIOSITY_PREFIX + _LOOM_SPEC.prefix,
             "summary": faculty_views.reflective_summary,
             "what": "what it worked out for itself from moments it lived"},
    #: BRIEF 713 (4): THE BELIEFS, NOT THE TALLY. `mind.belief`'s `beliefs`
    #: (a dict keyed by belief) are the WHEN/THEN beliefs it holds; the
    #: `conjectures` beside them are the rhythm tally and are not beliefs.
    #: The line is the mind's own (`mind.belief.console_line`): its situation,
    #: outcome, confirmations, tested misses and last test.
    "belief": {"key": "mind.belief", "items": "beliefs",
               "says": (BELIEF_SENTENCE_FIELD,),
               "sentence": belief_console_line,
               "detail": belief_console_detail,
               "what": "what it thinks follows from what"},
    #: **TASK 324: `goals` IS BACK, BECAUSE IT HAS A WRITER.** The comment that
    #: stood here said "nothing in this store writes `mind.goals` or
    #: `mind.interests` ... a whitelisted name that can never fill is worse
    #: than a 404", and it was right on both counts when task 112 B.5 removed
    #: it. `mind/goals.py` is registered at ORDER 46 and writes
    #: `state.mind.goals` on every pass and every live progress, so the name
    #: now names a writer.
    #:
    #: **BRIEF 649 SLICE 6: AND SO DOES `interests`, WHICH THIS COMMENT SAID
    #: "STAYS GONE".** It cited `becoming`'s gap text ("no interests engine in
    #: this slice"), which is the OPINIONS pass speaking about an exemption it
    #: does not run and was never a statement about the row. Brief 450 built
    #: the engine: `mind/interests.py` is registered at ORDER 44
    #: (`register_faculties`), and its one write path (`save`, through
    #: `common.cas_state`) writes `state.mind.interests` every night and on
    #: every feed and filing between them. The name is served from
    #: `faculty_views.DOMAINS`, merged below, with the nine other kinds of
    #: thought the plan's 7.9 lists; the two were removed together only
    #: because they were absent together.
    #:
    #: **`goals` IS THE ONLY DOMAIN WITH TWO CONTAINERS**, and the brief asked for
    #: both: "the console's view lists active and archived goals". `also` is
    #: read in `mind_domain` below; the active list comes first because that is
    #: the question ("what is it working toward"), and each item carries its own
    #: `status`, which `_text_shape` already promotes -- so a reader tells an
    #: active goal from a paused one and from a `done` one off the item, not off
    #: which list it came from.
    #: BRIEF 911 (d): a project's stages with their state, the count done
    #: and the page it links (`mind.projects.goal_view`).
    "goals": {"key": GOALS_STATE, "items": GOALS_ITEMS, "also": GOALS_ARCHIVE,
              "says": (GOAL_SENTENCE_FIELD,), "view": project_goal_view,
              "what": "what it is working toward, and what it finished or let go"},
    #: BRIEF 973: ITS PROJECTS, a section of their own beside the goals: one
    #: item per project (active or archived) with its state, stages done of
    #: total, when last worked and its page, opening to its stages. The same
    #: row as `goals`; a project is still a goal there.
    "projects": {"key": GOALS_STATE, "items": GOALS_ITEMS, "says": (GOAL_SENTENCE_FIELD,),
                 "stamp": "row", "members": faculty_views.project_members,
                 "context": faculty_views.project_context,
                 "detail": faculty_views.project_detail,
                 "summary": faculty_views.projects_summary,
                 "what": "its projects: each one's stages, how many are done, and its page"},
    #: BRIEF 859 (4): WHAT HE ASKED IT TO THINK OVER, beside its goals: each
    #: ask with when, the passes made, what it has and its state (open, has
    #: something, told, dropped), newest first. One row, `mind.asked`.
    #: BRIEF 859b (2): it reads as its subject; his words stay on the item.
    "asked": {"key": ASKED_STATE, "items": ASKED_ITEMS, "says": ("subject", "what"),
              "members": _asked_members,
              "sentence": lambda item, _key: asked_state_line(item),
              "detail": asked_console_detail,
              "what": "what he asked it to think over, and where each stands"},
    #: BRIEF 649 SLICE 6 (the plan's 7.9): rituals, taste, interests, soma,
    #: predict, motive_gains, activity, seen_activity, correspond and people.
    #: Each spec, the writer each name was read at and why `mind.eras` is not
    #: among them are in `faculty_views`; what `mind_domain` does with the
    #: three keys they add (`members`, `detail`, `summary`) is below.
    **faculty_views.DOMAINS,
}
DOMAIN_NAMES = tuple(sorted(MIND_DOMAINS))

#: Items returned by a list route before it truncates.
ITEM_LIMIT = 200

#: `entities` rows a single object listing may scan.
OBJECT_SCAN = 5000

#: BRIEF 269 STEP 4: `returned` IS THE PAGE AND `total` IS THE POPULATION, on
#: every list route. `n` meant both -- the population on
#: `/api/mind/curiosities/items` and on a SCAN-served `/api/mind/domain/*`,
#: the page on `/api/perception/objects` and on a ROW-served domain, which is
#: a third reading the ruling did not know about and this module carried in
#: one function. `n` survives only where it already meant the population and
#: is now an alias of `total`; where it meant the page it is REMOVED rather
#: than redefined, because a count whose meaning changes is renamed
#: (CLAUDE.md, the suite-count rule).
#:
#: `total` is `None` when the route cannot know it, and a reader must then
#: say so rather than print a number: the store has no COUNT, so a route
#: that pages SQL rows cannot answer the population without an unbounded
#: scan it has no business running.
def scan_cap(name: str, value: int, scanned: int) -> dict[str, object]:
    """The cap that bounds a scan, DISCLOSED BY NAME AND VALUE.

    A population read off a capped scan is the scan's, not the world's, and
    the only honest way to publish it is beside the bound that produced it.

    **PUBLIC, AND IMPORTED RATHER THAN RESPELLED** (269 step 5). It was
    `_scan_cap` and private, so `api.py` spelled the same four keys by hand
    at two sites and `series_views` published none at all. A shape two
    modules agree on has ONE owner both import (CLAUDE.md), and the reason
    is exactly the hole step 5 found: a route whose cap is typed out rather
    than built here is a route that can quietly stop disclosing one.
    """
    return {"name": name, "value": value, "scanned": scanned,
            "capped": scanned >= value}

def _page_cap(want: int, returned: int) -> dict[str, object]:
    """The bound that stopped THIS page, named as the caller would find it.

    `ITEM_LIMIT` when the effective bound IS that constant, `limit` when the
    caller asked for fewer: the bound a reader needs named is the one that
    actually bit, and saying `ITEM_LIMIT` for a page the caller capped at 40
    would send them to the wrong constant.

    **NAMED FROM `want`, NOT FROM `limit is None`.** The route hands this
    function `_int_param(..., ITEM_LIMIT, ...)`, so `limit` is never `None`
    on the served path and a `None` test would have called every page the
    caller's own -- including the default one, whose bound is the constant.
    """
    return scan_cap("ITEM_LIMIT" if want == ITEM_LIMIT else "limit",
                    want, returned)


#: A run page's turns lookup is bounded by the page, not the table.
RUN_TURN_SCAN = 2000


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(ts: Any, now: float) -> float | None:
    at = _epoch(ts)
    return None if at is None else round(max(0.0, now - at), 1)


def _payload(row: Any) -> dict[str, Any]:
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else {}


def _text_shape(value: Any, now: float, extra: Mapping[str, Any] | None = None,
                *, says: Sequence[str] = CURIOSITY_SAYS,
                item_key: str | None = None,
                sentence: str | None = None) -> dict[str, Any]:
    """One item as the console shows it: **the text, and what it is made of.**

    **262.** This docstring read "What a text-bearing item is allowed to
    expose. NEVER the text", and the page built on it told Ryan in so many
    words that "a console that could show them would be a console that had
    them". It had them. The module docstring carries the ruling and his words.

    `chars` and `words` are KEPT beside the text and are not vestigial: they
    are what a results file, a log line or a message across boxes quotes by
    default, and a reader who cannot get a length from the route is a reader
    who quotes the sentence instead.

    **UNKNOWN KEYS ARE DUMPED BY NAME AND TYPE, NOT WHITELISTED.** The five
    labels below were a whitelist, and a whitelist drops the field that
    answers the question (CLAUDE.md, task 112 C.1): a reader cannot tell
    "this item has no status" from "`status` is not on the list". Short
    scalar labels stay promoted to the top level so the existing page keeps
    working; everything else lands in `fields` as `{name: type}`, which says
    a key EXISTS without this function guessing what it means.
    """
    body = value if isinstance(value, Mapping) else {}
    #: **`text` OR `question`, READ FROM THE WRITERS AND NOT ASSUMED.** 262's
    #: brief says to read the row's fields from the writer, and doing so
    #: caught this: `residents.arm_curiosity` writes the sentence under
    #: **`question`** (`residents.py:474`), while `preoccupation`'s concerns,
    #: `belief`'s conjectures and `opinions` use `text`. The pre-262 version
    #: of this function only ever looked at `text` -- which cost nothing when
    #: the answer was thrown away, and would have shown him an empty column
    #: for every armed curiosity the moment the text started being returned.
    #: A field that is only read for its LENGTH can be the wrong field for
    #: years without anybody seeing it.
    text = ""
    says_field = ""
    #: **A DOMAIN WHOSE OWN MODULE DEFINES THE SENTENCE WINS OUTRIGHT.**
    #: `belief` hands `mind.belief.cell_sentence`'s answer down here, so
    #: this function does not get a vote on a rule the mind owns.
    if sentence:
        text = sentence
        says_field = "<the writer's own accessor>"
    for field in () if text else says:
        got = body.get(field)
        if isinstance(got, str) and got:
            text = got
            says_field = field
            break
    if not text and isinstance(value, str):
        text = value
        says_field = "<the item itself>"
    #: **THE KEY IS THE SENTENCE UNTIL THE FIELD IS FILLED, AND THAT RULE IS
    #: BELIEF'S, NOT THIS FUNCTION'S.** A conjecture carries no `verdict`
    #: until it graduates, and `mind.belief.cell_sentence` has always
    #: rendered such a cell as its KEY. A dict-keyed domain therefore hands
    #: its key down here, and `tests` assert this branch EQUAL to
    #: `belief_cell_sentence` rather than hoping the two agree -- the import
    #: above exists so the equality has something to be asserted against.
    if not text and item_key:
        text = item_key
        says_field = "<the item's key>"

    out: dict[str, Any] = {
        #: 262: THE TEXT, whole and untruncated. A preview would be the old
        #: rule wearing a smaller number, and "the first forty characters" is
        #: named in the module docstring as the thing it was never about.
        "text": text,
        "chars": len(text),
        "words": len(text.split()) if text else 0,
        "age_s": _age(body.get("ts") or (extra or {}).get("ts"), now),
        #: **WHICH FIELD THE SENTENCE CAME OUT OF, SAID ON THE ITEM.** The
        #: defect this amendment fixes was invisible for exactly as long as
        #: the response did not say which name it had read: an empty column
        #: looks the same whether the item has no sentence or this function
        #: looked in the wrong place. Empty here means NO FIELD YIELDED ONE.
        "says_field": says_field,
    }
    #: **A DICT-KEYED DOMAIN CARRIES ITS KEY, FULL STOP** (262 amendment,
    #: planning). Not only when it is the sentence: `belief`'s cell key names
    #: the bucket and the event, which is what the row IS, and a reader who
    #: can see the verdict but not which cell produced it cannot act on it.
    #: Task 112's "the keys are ids and stay out" was a privacy reading and
    #: decision 107 withdrew it.
    if item_key is not None:
        out["item_key"] = item_key
    #: Labels and enumerations are the robot's vocabulary, not his: a
    #: curiosity's `topic` is a word the mind chose. Carried when it is short
    #: enough to be a label rather than a sentence.
    for field in ("label", "kind", "topic", "state", "status"):
        got = body.get(field)
        if isinstance(got, str) and 0 < len(got) <= 40 and " " not in got.strip():
            out[field] = got
    if isinstance(body.get("id"), str | int):
        out["id"] = body["id"]
    #: THE DUMP: every payload key this function did not already carry, by
    #: name and by type name. Not the value -- the question it answers is
    #: "what ELSE is on this item", and a type answers that without a second
    #: uncontrolled surface growing here by accident.
    out["fields"] = {
        str(k): type(v).__name__
        for k, v in sorted(body.items())
        #: The consumed field is excluded by NAME rather than by a literal:
        #: it is already carried as `text` and `says_field` says which it
        #: was. Every OTHER candidate in `says` stays in the dump, because a
        #: present-but-empty `question` beside a filled `concern` is a fact
        #: about the row that a reader of this page may need.
        if isinstance(k, str) and k not in out and k not in ("ts", says_field)
    }
    return out


def _members(spec: Mapping[str, Any],
             body: Mapping[str, Any]) -> tuple[list[tuple[str | None, Any]], bool]:
    """A ROW-served domain's items as `(key, item)` pairs, and whether the row
    carries a container at all.

    BRIEF 649 SLICE 2: lifted out of `mind_domain`, unchanged, so the count it
    serves as `total` has ONE spelling. `/api/overview` now serves the same
    populations to the map (`domain_population`) from the row it has already
    read, and a second copy of these rules -- the dict-keyed containers, a
    domain served from part of one (`only`), a second container on the same
    row (`also`) -- would be a second place for them to drift.
    """
    raw = body.get(spec["items"])
    #: A DICT KEYED BY ID IS A COLLECTION TOO. `mind.opinions`
    #: (`becoming.py:1352`) and `mind.belief`'s `conjectures`
    #: (`belief.py:115`) are both dicts, and a reader that accepted only a
    #: list recorded "carries no list" about a row that carried every item
    #: it asked for. The keys are ids and are not returned -- only the
    #: values are shaped -- so this adds no text of his to the response.
    #: **THE KEY IS KEPT.** This read `list(raw.values())` and threw the
    #: dict key away, which is fine for `opinions` and WRONG for
    #: `belief`: a conjecture's sentence IS its key until it graduates
    #: (`mind.belief.cell_sentence`). Pairs go down to `_text_shape` so
    #: the rule the mind already has can be applied rather than
    #: reinvented, and a list domain simply has no key to pass.
    pairs: list[tuple[str | None, Any]] = []
    if isinstance(raw, dict):
        pairs = [(str(k), v) for k, v in raw.items()]
    elif isinstance(raw, list):
        pairs = [(None, v) for v in raw]
    #: BRIEF 513 (6): a domain served from part of a container.
    only = spec.get("only")
    if only:
        pairs = [(k, v) for k, v in pairs if only(v)]
    #: **TASK 324: A SECOND CONTAINER ON THE SAME ROW, declared by the spec
    #: and not by this function.** `goals` is the only domain with one:
    #: `state.mind.goals` carries `goals` (active and paused) and
    #: `archived` (done and let go), and brief 324 asks the console to list
    #: both. The ACTIVE list comes first because that is what the page is
    #: asking, and every item carries its own `status`, so the join is on
    #: the item and not on which list it arrived in.
    #:
    #: It extends `pairs` BEFORE the population is taken below, so `total`
    #: counts both containers -- a population that counted one of two
    #: containers would be a denominator narrower than its own page.
    also = spec.get("also")
    if also:
        extra = body.get(also)
        if isinstance(extra, dict):
            pairs += [(str(k), v) for k, v in extra.items()]
        elif isinstance(extra, list):
            pairs += [(None, v) for v in extra]
    #: PRESENT-BUT-EMPTY IS NOT ABSENT, and the total must keep the two
    #: apart: a row carrying an empty container has a population of 0,
    #: which is a reading, and a row carrying no container at all has
    #: none, which is not. `pairs` is [] in both cases, so the
    #: discriminator is `raw`, not `pairs`.
    #: TASK 324: `also` counts toward the discriminator too. Without it a
    #: row carrying `archived` and no `goals` would answer `total: None`
    #: beside a non-empty page -- present-but-empty and absent kept apart
    #: for one container and collapsed for the other.
    present = isinstance(raw, dict | list) or (
        bool(also) and isinstance(body.get(also), dict | list))
    return pairs, present


def _pairs(spec: Mapping[str, Any],
           body: Mapping[str, Any]) -> tuple[list[tuple[str | None, Any]], bool]:
    """A row-served domain's `(key, item)` pairs, by the spec's own `members`
    where it declares one (brief 649 slice 6: a row whose items are not one
    plain container, or are wanted in an order) and by `_members` otherwise."""
    members = spec.get("members")
    return members(body) if members else _members(spec, body)


def domain_population(name: str, body: Mapping[str, Any]) -> int | None:
    """How many items a ROW-served domain holds, from its state payload.

    `mind_domain`'s `total` for the same row, by the same expression. `None`
    when the row carries no container (0 is a reading: a container that is
    there and empty), and `None` for a domain served by a prefix scan
    (`curiosity`, `reverie`), whose items are not on its row at all.
    """
    spec = MIND_DOMAINS[name]
    if spec.get("scan") or not (spec["items"] or spec.get("members")):
        return None
    pairs, present = _pairs(spec, body)
    return len(pairs) if present else None


def _summary(spec: Mapping[str, Any], store: Any, body: Mapping[str, Any], now: float,
             absent: dict[str, str], *, wanted: bool, written: bool) -> dict[str, Any]:
    """`{"summary": ...}` for a domain that declares one, `{}` for one that
    does not (the eight before slice 6 answer exactly what they answered).

    `None` where the row has never been written (`written`): a count of 0 is
    a reading, and a row nobody has written holds no reading (`rowless` says
    the faculty counts from a second row too, so its summary stands without
    this one). A row that IS written and empty is summarised: its zeros are
    readings. A summary that raises costs the page its card and nothing else.
    """
    summarise = spec.get("summary")
    if not summarise:
        return {}
    if not wanted or not (written or spec.get("rowless")):
        return {"summary": None}
    try:
        return {"summary": summarise(store, body, now)}
    except Exception:  # noqa: BLE001 - a domain shows what it can
        log.warning("console: the summary of %s could not be built", spec["key"],
                    exc_info=True)
        absent["summary"] = f"the summary of state {spec['key']} could not be built"
        return {"summary": None}


def _context(spec: Mapping[str, Any], store: Any, body: Mapping[str, Any],
             shown: Sequence[tuple[str | None, Any]], now: float,
             absent: dict[str, str]) -> Any:
    """BRIEF 973: a spec's `context` for the items on this page, or None."""
    build = spec.get("context")
    if not build:
        return None
    try:
        return build(store, body, shown, now)
    except Exception:  # noqa: BLE001 - a domain shows what it can
        log.warning("console: the context of %s could not be read", spec["key"],
                    exc_info=True)
        absent["context"] = (f"what the items of state {spec['key']} show beside them "
                             "could not be read")
        return None


def _beside(spec: Mapping[str, Any], store: Any, now: float,
            absent: dict[str, str]) -> dict[str, Any]:
    """BRIEF 678b (5): what a domain shows beside its list (`spec["beside"]`,
    `(name, reader)`), or `{}` for a domain that declares none."""
    beside = spec.get("beside")
    if not beside:
        return {}
    name, read = beside
    try:
        return {name: read(store, now=now)}
    except Exception:  # noqa: BLE001 - a domain shows what it can
        log.warning("console: %s beside %s could not be read", name, spec["key"],
                    exc_info=True)
        absent[name] = f"{name} could not be read from state {spec['key']}"
        return {name: None}


def mind_domain(store: Any, name: str, *, now: float | None = None,
                limit: int | None = None, summary: bool = True) -> dict[str, Any]:
    """One mind domain: how many, how old, how long, **and what it says.**

    262 AMENDMENT. This docstring read "Never what they say" while the items
    below carried the text, and the response said the same thing in a
    `privacy` field served to the client. Both are fixed here; the field now
    describes the route (see its comment) and this line describes the
    function.

    BRIEF 649 SLICE 6: a domain may declare a `summary` (what its card draws:
    counts, labels, ages), a `detail` (what one item shows beside its text)
    and its own `members`. `summary=False` is the catalogue's, which asks
    every domain for one item and draws none of this.
    """
    spec = MIND_DOMAINS.get(name)
    if spec is None:
        raise KeyError(name)
    #: **NO DEFAULT THAT COULD BE WRONG.** Every served domain declares its
    #: `says` above, imported from its writer; a new entry without one is a
    #: KeyError at the first request rather than a page that silently shows
    #: empty sentences, which is the failure this amendment exists to end.
    says: Sequence[str] = spec["says"]
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    want = ITEM_LIMIT if limit is None else max(1, min(int(limit), ITEM_LIMIT))

    try:
        row = store.get("state", spec["key"]) or {}
    except Exception:  # noqa: BLE001 - a domain shows what it can
        log.warning("console: %s could not be read", spec["key"], exc_info=True)
        row = {}
    body = _payload(row)
    #: SLICE 6: a payload with no stamp of its own (`stamp: "row"`) is aged by
    #: its row's last write, the store's own column. The eight before it keep
    #: the payload's `ts`, which is what they have always answered.
    updated = _age((row.get("updated_at") or row.get("ts"))
                   if spec.get("stamp") == "row" else body.get("ts"), now)

    #: SLICE 6: A ROW THAT IS WRITTEN AND EMPTY IS NOT A ROW NOBODY WROTE, for
    #: a domain whose row may honestly be an empty mapping (the gains row
    #: before any origin has an answered outcome): it says so, its
    #: population is 0 and its summary is built. The eight before slice 6
    #: answer an empty payload exactly as they did.
    written = bool(row)
    held_empty = written and not body and bool(spec.get("members"))
    absent: dict[str, str] = {}
    if not body:
        absent[name] = (f"state {spec['key']} is written and holds nothing yet"
                        if held_empty else f"state {spec['key']} has no row yet")

    items: list[dict[str, Any]] = []
    truncated = None
    #: 269 STEP 4: the population behind `items`, which this branch
    #: truncates to `want`. `None` until a container is found, so a
    #: domain whose row carries nothing answers an unknown total
    #: rather than 0 -- 0 is a reading.
    population: int | None = None
    #: TASK 112 B.5: a domain that needs a capability this route does not have
    #: says so, instead of reporting an empty list as a measurement.
    #: A SCAN-SERVED DOMAIN TAKES ITS ITEMS FROM THE SCAN rather than from
    #: a container on its own row. Before the `needs`/`items` branches
    #: because it replaces both: the row is still read above for its `ts`
    #: and for whether it exists, and a container it does not carry is not
    #: an absence worth reporting when the items come from elsewhere.
    scan_prefix = spec.get("scan")
    if scan_prefix:
        page = curiosity_items(store, limit=want, now=now, prefix=scan_prefix)
        absent.update(page["absent"])
        return {
            "domain": name, "what": spec["what"], "state_key": spec["key"],
            #: 269 STEP 4: the scan branch's `n` WAS the population; `total`
            #: names it and `returned` is the page beside it.
            "total": page["total"], "n": page["total"],
            "returned": page["returned"], "items": page["items"],
            "truncated": "limit" if page["more"] else None,
            "updated_age_s": updated, "absent": absent,
            **_summary(spec, store, body, now, absent, wanted=summary, written=written),
            "scan": page["scan"],
            #: 269 STEP 3: THE BOUND ON THIS PAGE, BY NAME AND VALUE, beside
            #: `scan`'s bound on the READ. They are different caps and a page
            #: that shows "newest N of M" needs the first one: `scan` says how
            #: many rows were looked at, this says how many were served.
            "cap": _page_cap(want, page["returned"]),
            "privacy": "the items carry the text as stored; counts and "
                       "lengths travel beside it so a reader can quote a "
                       "length without quoting the sentence",
        }
    if spec.get("needs"):
        #: **THE KEY IS DERIVED, NOT SPELLED** (gx10-1, 262 amendment). This
        #: hardcoded `.items` while the generic line below derives
        #: `f"{name}.{spec['items']}"`. The two collide today ONLY because
        #: both needs-declaring domains happen to spell their container
        #: `items` -- so `setdefault` alone would fix the instance and leave
        #: the family open: a `needs` domain with any other container name
        #: would write an `absent` entry naming no container at all, an
        #: orphan nobody can join, while the generic branch stayed silent.
        #: Both keys now come from ONE expression, which is the same rule
        #: this module applies to the sentence fields above.
        absent[f"{name}.{spec['items']}"] = f"not served yet: needs {spec['needs']}"
    if spec["items"] or spec.get("members"):
        #: BRIEF 649 SLICE 2: the pairs and whether a container is there are
        #: `_members`' now (above), where every rule that shaped them went.
        pairs, present = _pairs(spec, body)
        population = len(pairs) if present or held_empty else None
        if pairs:
            said = spec.get("sentence")
            view = spec.get("view")
            detail = spec.get("detail")
            #: BRIEF 973: what the page's items need from beyond each item
            #: (the whole row, other rows), read ONCE for the page: a spec's
            #: `context(store, body, shown, now)`, handed to its `detail` as
            #: a fourth argument. A context that raises costs the items its
            #: fields (`detail` gets None) and nothing else.
            context = _context(spec, store, body, pairs[:want], now, absent)
            for item_key, item in pairs[:want]:
                shaped = _text_shape(
                    item, now, body, says=says, item_key=item_key,
                    sentence=(said(item, item_key)
                              if said and isinstance(item, Mapping)
                              and item_key is not None else None))
                if view and isinstance(item, Mapping):
                    shaped.update(view(item, now=now))
                #: SLICE 6: what one item shows beside its text, typed and
                #: aged by the spec (`faculty_views`), with the item's key.
                if detail and isinstance(item, Mapping):
                    shaped.update(detail(item_key, item, now, context)
                                  if spec.get("context") else detail(item_key, item, now))
                items.append(shaped)
            if len(pairs) > want:
                truncated = "limit"
        elif body:
            #: **THE `needs` EXPLANATION IS NOT OVERWRITTEN, AND IT WAS.**
            #: Both lines key `absent` by `f"{name}.{spec['items']}"`, and
            #: the two domains that declare `needs` -- `curiosity` and
            #: `reverie` -- both spell their container `items`. So this
            #: generic line landed on the SAME KEY a few statements later
            #: and the specific one never reached a reader: measured here,
            #: `absent` carried only "carries no `items` list or dict" for
            #: both, on every response since task 112 C.6 wrote the `needs`
            #: text to stop exactly that ("a domain that needs a capability
            #: this route does not have says so, instead of reporting an
            #: empty list as a measurement"). It never said so once.
            #:
            #: The specific explanation wins. It is the only one naming the
            #: fix -- for `reverie`, that `mind.reverie` carries
            #: `last_nightly` and the arms are `curiosity.reverie-%` rows
            #: reachable through `GET /api/mind/curiosities/items`.
            #: **PRESENT-BUT-EMPTY IS NOT ABSENT, AND THIS BRANCH COULD NOT
            #: SAY SO.** Before this amendment an empty dict became `[]` at
            #: the conversion above, which IS a list, so the list branch
            #: took it, appended nothing, and this `elif` was never reached:
            #: `belief` and `opinions` returned `n: 0` with `absent: {}` and
            #: no explanation at all (gx10-1, measured against the live
            #: store). Carrying the dict keys made the branch reachable --
            #: and then it said "carries no `conjectures` list or dict"
            #: about a row that carries an empty one, which is the false
            #: claim this span has now fixed four times over.
            #:
            #: The two are different facts and the console can see which:
            #: `belief` has never fired in 46 days and `opinions` fires
            #: every night and writes nothing (results 263), and they are
            #: identically blank to a reader. This cannot tell those two
            #: apart -- that needs the faculty's own rows -- but it can stop
            #: reporting an empty container as a missing one.
            #: SLICE 6: a spec with its own `members` says which of the two
            #: it found (`present`), where the eight look for the container.
            there = present if spec.get("members") else spec["items"] in body
            holds = f"`{spec['items']}`" if spec["items"] else "its items"
            absent.setdefault(
                f"{name}.{spec['items'] or 'items'}",
                f"state {spec['key']} carries {holds} and it is EMPTY"
                if there else
                f"state {spec['key']} carries no {holds} list or dict")
    else:
        #: A singleton domain: the one item, or none. No domain uses this branch
        #: since `preoccupation` was re-pointed at its `concerns` LIST -- it is
        #: kept for one that needs it rather than deleted, and the fact that
        #: nothing exercises it is recorded here rather than left to be found.
        if body.get("text"):
            items.append(_text_shape(body, now, says=says))

    return {
        "domain": name,
        "what": spec["what"],
        "state_key": spec["key"],
        #: 269 STEP 4: this `n` WAS `len(items)` -- the page after the
        #: `pairs[:want]` truncation above -- while the scan branch a few
        #: lines up answered the population under the same name. `returned`
        #: is the page, `total` the population, and `n` is NOT re-exported
        #: here: it would have to change meaning to stay.
        "returned": len(items),
        "total": population,
        "items": items,
        "truncated": truncated,
        #: 269 STEP 3: the bound on this page, by name and value, so the
        #: domain page can say which cap stopped it rather than printing a
        #: short list as the whole of what is there.
        "cap": _page_cap(want, len(items)),
        "updated_age_s": updated,
        "absent": absent,
        **_summary(spec, store, body, now, absent, wanted=summary, written=written),
        **_beside(spec, store, now, absent),
        #: **SAID ON EVERY RESPONSE, AND IT MUST SAY WHAT THE ROUTE DOES.**
        #: This read "lengths, stamps and labels only; this route never
        #: carries the text, which is his" while `items[]` beside it carried
        #: the text -- a published field stating the opposite of its own
        #: payload, and the comment above it ("so nobody has to infer it
        #: from the shape") is why that mattered: it is written to be
        #: believed instead of checked. Ryan, decision 107: "there is no
        #: privacy concern in general, this is my personal hobby project for
        #: me myself and I".
        "privacy": "the items carry the text as stored; counts and lengths "
                   "travel beside it so a reader can quote a length without "
                   "quoting the sentence",
    }


def mind_domains(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """The catalogue: every domain, its count and its age. No items."""
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    out = []
    for name in DOMAIN_NAMES:
        one = mind_domain(store, name, now=now, limit=1, summary=False)
        #: 269 STEP 4: `one["n"]` WAS A BUG, AND THE RENAME IS WHAT FOUND IT.
        #: This asks each domain for ONE item to keep the catalogue cheap,
        #: and the row-served branch answered `n = len(items)` -- the page --
        #: so every row-served domain reported `n: 1` however many it held
        #: (measured on the pre-fix tree: a `mind.opinions` row carrying 7
        #: answered 1 here and 7 on its own page). The scan-served domains
        #: were right, which is why the map looked plausible. `total` is the
        #: population by construction, so the catalogue now reads it and `n`
        #: stays as its alias.
        out.append({"domain": name, "what": one["what"],
                    "state_key": one["state_key"],
                    "total": one["total"], "n": one["total"],
                    "returned": one["returned"],
                    "updated_age_s": one["updated_age_s"],
                    "present": not one["absent"]})
    return {"domains": out, "privacy": "counts and ages only"}


def object_expiry(store: Any) -> dict[str, Any] | None:
    """BRIEF 831: the object expiry's last night, from its one ledger row (a
    SEARCH of `ledger_source_event_id`), or None when it has not run. A night
    that refused (`refused: "bulk"`) is what the Objects card warns about."""
    try:
        rows = store.query("ledger", where={"source": _objects_expiry.LEDGER_SOURCE,
                                            "event": _objects_expiry.LEDGER_EVENT},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        log.warning("console: the object expiry's row could not be read", exc_info=True)
        return None
    body = _payload(rows[0]) if rows else {}
    if not body:
        return None
    return {key: body.get(key) for key in (
        "day", "deleted", "refused", "would_delete", "night_max", "why", "first_run",
        "expire_days")}


def objects(store: Any, *, now: float | None = None,
            limit: int | None = None) -> dict[str, Any]:
    """Located objects with what the store knows of their bearing.

    **THE ROBOT-RELATIVE BEARING IS NOT DERIVABLE HERE, and this route says so
    rather than computing something that looks like one.** `state.body_pose`
    carries `yaw_deg` and `pitch_deg` and **no position** (`row_keys.py:
    BODY_POSE_WRITES`), and nothing else in the store records where the robot
    is. A bearing from the robot to an object needs both poses; with only the
    object's, the honest answer is `null` with the reason, and
    `/api/perception/object_bearing` -- which asks the Pi, the one party that
    knows its own pose -- is where a real bearing comes from.

    What IS derivable and is carried: the object's map-frame position, its
    direction and distance **from the map origin**, and the body's current yaw,
    so a page can draw the map and label the heading without pretending the two
    have been combined.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    want = ITEM_LIMIT if limit is None else max(1, min(int(limit), ITEM_LIMIT))
    try:
        #: BRIEF 702d: newest seen first. The store's own order is oldest
        #: written first, so the page of 50 out of 5,000 was 80-day-old rows.
        rows = list(store.query("entities", where={"kind": "object"},
                                order="last_seen desc", limit=OBJECT_SCAN))
    except Exception:  # noqa: BLE001
        log.warning("console: entities could not be read for objects", exc_info=True)
        rows = []
    try:
        pose = _payload(store.get("state", "body_pose"))
    except Exception:  # noqa: BLE001
        pose = {}
    #: BRIEF 702d: what the room model admits on this tick leads the page
    #: (`room_now.objects`, the same mark the Room page's `admitted` is),
    #: read through the gates' one declared reader of the row.
    from ..turn.gates import read_room

    room = read_room(store) or {}
    in_view = {o.get(OBJECT_KEY) for o in (room.get(ROOM_OBJECTS) or [])
               if isinstance(o, Mapping)}
    rows.sort(key=lambda r: r.get("key") not in in_view)

    out = []
    without_xy = 0
    for row in rows[:want]:
        x, y = row.get("x"), row.get("y")
        has_xy = isinstance(x, int | float) and isinstance(y, int | float)
        #: TASK 112 B.5: count the rows that CANNOT give a map bearing, so the
        #: two derived fields get a reason instead of a silent null on every one.
        if not has_xy:
            without_xy += 1
        out.append({
            "key": row.get("key"),
            "label": row.get("label"),
            "frame": row.get("frame"),
            "x": x, "y": y, "z": row.get("z"), "yaw": row.get("yaw"),
            "confidence": row.get("confidence"),
            "source": row.get("source"),
            "last_seen_age_s": _age(row.get("last_seen"), now),
            "in_view": row.get("key") in in_view,
            #: From the MAP ORIGIN, and named that way. Not a bearing from the
            #: robot, which the store cannot give.
            "map_bearing_deg": round(math.degrees(math.atan2(y, x)), 2)
            if has_xy else None,
            "map_range_m": round(math.hypot(x, y), 3) if has_xy else None,
            #: Always null, always with its reason in `absent`.
            "robot_bearing_deg": None,
        })

    absent_objects: dict[str, str] = {}
    if without_xy:
        #: TASK 112 B.5: `map_bearing_deg` and `map_range_m` are derived from `x`
        #: and `y`, and `perception`'s object rows carry neither on this store --
        #: `IDENTITY_TF` means the bearing is the camera's and `x`/`y`/`z` are
        #: "never written" (`console/perception_views.py:1082`). So both fields
        #: were null on every row with no reason beside them, which is the one
        #: thing this surface's `absent` exists to prevent.
        absent_objects["objects[].map_bearing_deg"] = (
            f"{without_xy} of {len(out)} rows carry no `x`/`y`: the object rows "
            "are written in the camera frame (`IDENTITY_TF`) and their x/y/z are "
            "never written, so a map bearing is not derivable for them")
        absent_objects["objects[].map_range_m"] = (
            absent_objects["objects[].map_bearing_deg"])

    return {
        #: 269 STEP 4: `n` IS GONE FROM THIS ROUTE. It was `len(out)` -- the
        #: page -- while `n` on the curiosity routes was the population, so
        #: the same name on two cards meant two things. Renamed, not
        #: redefined.
        "returned": len(out),
        "total": len(rows),
        "cap": scan_cap("OBJECT_SCAN", OBJECT_SCAN, len(rows)),
        "objects": out,
        "truncated": "limit" if len(rows) > want else None,
        "body_yaw_deg": pose.get("yaw_deg"),
        "body_pose_age_s": _age(pose.get("ts"), now),
        #: BRIEF 831: the nightly object expiry's last row, so a night that
        #: refused its backlog is seen on the card.
        "expiry": object_expiry(store),
        "absent": {
            **absent_objects,
            "objects[].robot_bearing_deg":
                "state.body_pose carries yaw_deg and pitch_deg and NO position, "
                "and nothing else in the store records where the robot is, so a "
                "robot-relative bearing is not derivable here. "
                "GET /api/perception/object_bearing asks the Pi, which knows "
                "its own pose.",
        },
    }


def run_derivations(store: Any, runs: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Add `trigger` and `was_silent` to a page of runs, from existing rows.

    `trigger` is the user turn's `source` (`voice`, `web`, `overheard`) joined
    on `run_id`; `was_silent` is the run reaching `SILENT`, or its turn's
    `speech_outcome` saying so. Both already exist; neither had a column.

    **One query for the whole page**, not one per run: the run ids go in as an
    `IN`. A per-row join here would make `/api/runs` slower in proportion to
    the page it is serving.
    """
    ids = [r.get("run_id") for r in runs if r.get("run_id")]
    by_run: dict[str, dict[str, Any]] = {}
    if ids:
        try:
            for row in store.query("turns", where={"run_id": ids},
                                   limit=RUN_TURN_SCAN):
                rid = row.get("run_id")
                if not rid:
                    continue
                slot = by_run.setdefault(rid, {})
                if row.get("role") == "user" and row.get("source"):
                    slot["trigger"] = row["source"]
                if row.get("speech_outcome"):
                    slot["speech_outcome"] = row["speech_outcome"]
        except Exception:  # noqa: BLE001
            log.warning("console: turns could not be read for run derivations",
                        exc_info=True)

    honesty, speculation = _run_events_by_run(store, ids)
    out = []
    for run in runs:
        got = by_run.get(run.get("run_id") or "", {})
        outcome = got.get("speech_outcome")
        out.append({
            **run,
            #: `null`, not "unknown": no user turn carries a source for this
            #: run, which is a different fact from a run triggered by nothing.
            "trigger": got.get("trigger"),
            "was_silent": (run.get("state") == "SILENT") or (outcome == "silent"),
            #: BRIEF 670 (4): a promise continued (how it ended) or an undone
            #: act caught (the tool its reply claimed); null for neither.
            "honesty": honesty.get(run.get("run_id") or "") or None,
            #: BRIEF 672: what became of the speculative start at this run's
            #: first request, off its `commit_to_submit` row: adopted with
            #: `lead_ms` and `saved_ms`, or aborted with its `cause`; null
            #: when there was none to claim or no row.
            "speculation": speculation.get(run.get("run_id") or ""),
        })
    return out


#: BRIEF 670 (4): the two events, read on the event index, newest first, and
#: how far back the runs page looks for them. BRIEF 672 adds the
#: `commit_to_submit` row (one per run) to the same read for `speculation`.
HONESTY_EVENTS = ("promise_continued", "undone_act")
SPECULATION_EVENT = "commit_to_submit"
HONESTY_SCAN = 500


def _speculation_of(spec: Any) -> dict[str, Any] | None:
    """The row's `speculation` field, cut to what the console shows: labels
    and numbers only (`turn/engine.py:_claim_speculation`)."""
    if not isinstance(spec, Mapping):
        return None
    if spec.get("outcome") == "adopted":
        return {"outcome": "adopted", "lead_ms": spec.get("lead_ms"),
                "saved_ms": spec.get("saved_ms")}
    if spec.get("outcome") == "aborted":
        return {"outcome": "aborted", "cause": spec.get("cause")}
    return None


def _run_events_by_run(
        store: Any, ids: list[Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any] | None]]:
    """For the page's runs, from ONE read (`ledger_source_event_id`):
    run id -> {"promise_continued": outcome} and/or {"undone_act": tool},
    and run id -> its `commit_to_submit` row's speculation outcome."""
    want = {str(i) for i in ids if i}
    out: dict[str, dict[str, Any]] = {}
    spec: dict[str, dict[str, Any] | None] = {}
    if not want:
        return out, spec
    try:
        #: BRIEF 798b (7): one read per event, merged: an `event IN (...)`
        #: is planned on the live statistics as a walk of every gateway row
        #: by id (`ledger_source_id`), each its own seek on
        #: `ledger_source_event_id`. The newest `HONESTY_SCAN` across them are
        #: among the newest `HONESTY_SCAN` of each, so the merge is exact.
        rows = sorted(
            (row for event in (*HONESTY_EVENTS, SPECULATION_EVENT)
             for row in store.query("ledger", where={"source": "gateway", "event": event},
                                    order="id desc", limit=HONESTY_SCAN)),
            key=lambda r: int(r.get("id") or 0), reverse=True)[:HONESTY_SCAN]
    except Exception:  # noqa: BLE001
        log.warning("console: the honesty events could not be read", exc_info=True)
        return out, spec
    for row in rows:
        body = row.get("json")
        if not isinstance(body, Mapping) or str(body.get("run_id") or "") not in want:
            continue
        rid = str(body["run_id"])
        event = body.get("event")
        if event == SPECULATION_EVENT:
            spec.setdefault(rid, _speculation_of(body.get("speculation")))
            continue
        slot = out.setdefault(rid, {})
        if event == "promise_continued":
            slot.setdefault("promise_continued", body.get("outcome"))
        elif event == "undone_act":
            slot.setdefault("undone_act", body.get("tool"))
    return out, spec


# --------------------------------------------------------------- the rhythm


#: TASK 112 C.5. `mind/rhythm.py` is the writer and the writer is what this was
#: read off, not a row census: `cell_key` (`rhythm.py:116-119`) is
#: `f"{'wknd' if weekday >= 5 else 'wkdy'}:{hour}"`, so the grid is **two
#: classes by twenty-four hours, 48 cells** -- NOT the 7x48 of RRRobot's
#: heatmap, which was day-of-week by half-hours. The brief's note carried
#: RRRobot's shape across; this route carries the one the robot actually keeps.
RHYTHM_BASELINE_KEY = "mind.rhythm_baseline"
RHYTHM_NOW_KEY = "mind.rhythm_now"
RHYTHM_CLASSES = ("wkdy", "wknd")
RHYTHM_HOURS = 24

#: Every field `fold_day` writes on a coarse cell (`rhythm.py:228-250`), with
#: the count beside each probability. **The count is not decoration**: an
#: unvisited hour and an hour seen once at p=0 are the same colour and are not
#: the same fact, and `n` is the only thing that tells them apart.
RHYTHM_CELL_FIELDS = (
    ("presence_p", "n"),
    ("music_p", "music_n"),
    ("heard_per_hr", "heard_n"),
)


def mind_rhythm(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """The rhythm baseline as a grid, and where the robot is in it.

    Counts and probabilities. No text: a deviation carries its `kind` and its
    cell, which are labels, and this route serves neither the brief's words nor
    anybody else's.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    absent: dict[str, str] = {}
    baseline = _state_body(store, RHYTHM_BASELINE_KEY, absent)
    current = _state_body(store, RHYTHM_NOW_KEY, absent)

    coarse = baseline.get("cells_coarse")
    coarse = coarse if isinstance(coarse, Mapping) else {}
    if not coarse:
        absent["cells"] = (
            f"state {RHYTHM_BASELINE_KEY} carries no `cells_coarse` yet; the "
            "baseline is folded by the nightly rhythm faculty, one day at a time"
        )

    cells: list[dict[str, Any]] = []
    for klass in RHYTHM_CLASSES:
        for hour in range(RHYTHM_HOURS):
            key = f"{klass}:{hour}"
            row = coarse.get(key)
            row = row if isinstance(row, Mapping) else {}
            cell: dict[str, Any] = {"cell": key, "class": klass, "hour": hour}
            for value_field, count_field in RHYTHM_CELL_FIELDS:
                count = _int_or_none(row.get(count_field))
                cell[count_field] = 0 if count is None else count
                #: **NULL, not 0.0, for a cell never folded.** A probability of
                #: zero is a reading -- "this hour has been seen and he was not
                #: here" -- and an unfolded hour is not that. The count beside
                #: it is 0 either way, so the value is the only place the
                #: difference can live.
                cell[value_field] = (
                    _float_or_none(row.get(value_field)) if cell[count_field] else None
                )
            cells.append(cell)

    here = current.get("cell") if isinstance(current.get("cell"), str) else None
    if here is None:
        absent["now.cell"] = f"state {RHYTHM_NOW_KEY} has no `cell` yet"
    deviations = current.get("deviations")
    deviations = deviations if isinstance(deviations, list) else []
    folded = baseline.get("days_folded")
    folded = folded if isinstance(folded, list) else []

    return {
        "view": "rhythm",
        "shape": {"classes": list(RHYTHM_CLASSES), "hours": RHYTHM_HOURS,
                  "cells": len(cells)},
        "cells": cells,
        "now": {
            "cell": here,
            "confidence": current.get("confidence")
            if isinstance(current.get("confidence"), str) else None,
            "deviations": len(deviations),
            "kinds": sorted({str(d.get("kind")) for d in deviations
                             if isinstance(d, Mapping) and d.get("kind")}),
        },
        "days_folded": len(folded),
        "updated_age_s": _age(baseline.get("updated"), now),
        "absent": absent,
        "privacy": "counts and probabilities only; a deviation carries its kind "
                   "and its cell, never any words",
    }


def _state_body(store: Any, key: str, absent: dict[str, str]) -> Mapping[str, Any]:
    row = None
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a console read never costs a turn
        absent[key] = f"the `state` read for {key} failed"
        return {}
    if not row:
        absent[key] = f"state {key} has no row yet"
        return {}
    body = row.get("json")
    return body if isinstance(body, Mapping) else {}


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _float_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 4)


# ----------------------------------------------- the curiosity prefix census

#: Every `curiosity.<slug>` row is one curiosity, so this domain's count is a
#: PREFIX CENSUS over `state` and not a field on a row. The keys are slugified
#: from his conversation (`residents.curiosity_key`: "the memory tool's
#: grammar, `curiosity.<slug>`, hyphenated"), so this route counts them and
#: NEVER returns one -- the same rule the `state`-table census follows.

#: Rows a single census may scan. The population is ~170 today; the cap is far
#: above it so that hitting it is news, and `scan.capped` says so on the
#: response rather than letting a capped scan be read as a population.
CURIOSITY_SCAN = 5000

#: A stamp this recent counts toward `last_day`.
DAY_S = 86400.0

#: THE ARM PREFIXES AND WHO WRITES THEM, established from the ARM SITE IN
#: SOURCE and never from a census: a prefix nobody has armed yet counts 0
#: exactly like one nobody can ever arm, and only the source tells them apart.
#:
#: `residents.ARM_PREFIXES` holds `loom-`, `reverie-`, `preoccupation-` and,
#: since brief 289, `view.`; its own comment still says "`replay` and
#: `belief` never arm a curiosity" -- the claim this table rests on, checked
#: by the call sites, which are `loom.py:201` (the shared `apply`, reached with
#: the `loom` spec and with `reverie.REVERIE` through `reverie.py:81`) and
#: `preoccupation.py:515`. `belief.py` and `replay.py` call `arm_curiosity`
#: zero times, so those two buckets report `n: null` and the reason -- a badge
#: reading 0 because nobody writes the number is worse than one reading
#: nothing, because 0 is a reading.
#: **BRIEF 284 ADDS THE TWO VIEW FAMILIES, AND THEY ARE NOT WRITTEN BY `mind`.**
#: 284 read `residents.ARM_PREFIXES` as the MIND's list, holding three; brief
#: 289 made it the MEMBERSHIP test instead and added `view.`, so a glance is
#: now an arm in `decay_curiosities` as well as in this table. The two
#: spellings are deliberately different grains and `test_289_...`'s bridge arm
#: holds them equal: this table's `view.object.`/`view.activity.` are the
#: DISPLAY buckets Ryan reads, `ARM_PREFIXES`' `view.` is the budget class
#: both of them fall into. The glance
#: arms come from the brain's social layer, `brain/social/moment.py`'s
#: `_note_view`, which builds `arm_id = f"view.{why}.{slug}"` and calls
#: `residents.arm_curiosity` with `faculty = WRITER` (`"brain.social.moment"`)
#: and `origin = VIEW_ORIGIN`. Read from THAT call site, as this table's rule
#: requires, and not from a census: before 277 narrowed the writer they were
#: 5,020 of the arming events in the ledger and they fell into `plain` here,
#: which is why Ryan could see "a bunch of object curiosities" in a list whose
#: own counts named no such kind.
#:
#: The key bodies are the only ones in the family carrying a DOT:
#: `residents.curiosity_key` slugifies through `common.slug`, which maps every
#: non-alphanumeric to a space and joins on hyphens, so no question he asks can
#: produce a `view.object.`-prefixed key.
#:
#: **BRIEF 295 STEP 1: `kind` IS NOW A FIELD AND THIS TABLE IS REACHED BY
#: IT.** The prefixes above remain, as the dated fallback for rows written
#: before the field existed and as the `prefix` each bucket publishes; what
#: changed is that `_spec_of` asks `residents.curiosity_kind(payload)` first.
#: The reason is results 289's 6.1 part: `slug` joins his words on HYPHENS,
#: so a question of Ryan's whose first word is a faculty name
#: (`loom weaving` -> `curiosity.loom-weaving`) landed in that faculty's
#: bucket here and in its budget in the mind. The `kind` each bucket carries
#: is therefore no longer a label this file invented -- every bucket with a
#: writer carries a member of `residents.CURIOSITY_KINDS`, which is why the
#: `plain` bucket's kind is `question` and not the `free-text` 284 gave it.
CURIOSITY_BUCKETS: tuple[dict[str, Any], ...] = (
    {"bucket": "plain", "prefix": None, "kind": CURIOSITY_KIND_QUESTION,
     "faculty": "mind.curiosity",
     "writes": "curiosity.py:228 -> residents._write, via curiosity_key(question)",
     "what": "a curiosity the live path noticed, keyed by its own slug"},
    {"bucket": "view.object", "prefix": "view.object.", "kind": "view.object",
     "faculty": "brain.social.moment",
     "writes": "moment.py:_note_view -> residents.arm_curiosity, "
               "arm_id `view.object.<label>`",
     "what": "a glance: an object in view the room had not held lately"},
    {"bucket": "view.activity", "prefix": "view.activity.",
     "kind": "view.activity", "faculty": "brain.social.moment",
     "writes": "moment.py:_note_view -> residents.arm_curiosity, "
               "arm_id `view.activity.<activity>`",
     "what": "a glance: the gist's activity changed to one not seen lately"},
    {"bucket": "loom", "prefix": "loom-", "kind": "loom", "faculty": "mind.loom",
     "writes": "loom.py:201 (apply, LOOM spec) -> residents.arm_curiosity",
     "what": "a reflective arm the loom opened"},
    {"bucket": "reverie", "prefix": "reverie-", "kind": "reverie",
     "faculty": "mind.reverie",
     "writes": "reverie.py:81 -> loom.apply(REVERIE) -> residents.arm_curiosity",
     "what": "a reflective arm reverie opened while idle"},
    {"bucket": "preoccupation", "prefix": "preoccupation-",
     "kind": "preoccupation", "faculty": "mind.preoccupation",
     "writes": "preoccupation.py:515 -> residents.arm_curiosity",
     "what": "an arm a live concern opened"},
    {"bucket": "belief", "prefix": "belief-", "kind": "belief", "faculty": None,
     "reason": "nothing writes this prefix: no writer sets a `kind` of "
               "`belief` (`residents.CURIOSITY_KINDS` does not hold one) and "
               "`residents.ARM_PREFIXES`, the dated fallback, does not hold "
               "`belief-`; `belief.py` calls `arm_curiosity` zero times",
     "what": "what belief would arm, if it armed anything"},
    {"bucket": "replay", "prefix": "replay-", "kind": "replay", "faculty": None,
     "reason": "nothing writes this prefix: no writer sets a `kind` of "
               "`replay` (`residents.CURIOSITY_KINDS` does not hold one) and "
               "`residents.ARM_PREFIXES`, the dated fallback, does not hold "
               "`replay-`; `replay.py` calls `arm_curiosity` zero times",
     "what": "what replay would arm, if it armed anything"},
)

#: The two rows the faculties themselves write, as against their curiosities.
#: `mind.reverie` EXISTS: `reverie.py:84-87` hands `REVERIE` to
#: `loom.nightly_for`, whose `write_state(store, f"mind.{spec.name}", ...)` at
#: `loom.py:287` writes it with `spec.writer`. Only its FIELD NAMES are
#: carried -- `mind.curiosity.top_question` is his words and
#: `resolved_refractory` is a dict keyed BY SLUG, so a nested key is a slug.
CURIOSITY_RENDER_ROWS: tuple[dict[str, Any], ...] = (
    {"key": "mind.curiosity", "writer": "mind.curiosity",
     "writes": "curiosity.py:389,412 -> write_state(RENDER_STATE)",
     "what": "the top question's salience and the resolved refractory"},
    {"key": "mind.reverie", "writer": "mind.reverie",
     "writes": "reverie.py:87 -> loom.nightly_for -> loom.py:287 write_state",
     "what": "last night's live-arm count against the cap"},
)


#: 262: items a single `/items` page may return, and the ceiling a caller may
#: ask for. The default is small because the page draws them all and he reads
#: them; the cap is the thing a bad `limit` is refused against.
CURIOSITY_ITEMS_DEFAULT = 50
CURIOSITY_ITEMS_MAX = 500


#: `kind` -> the bucket spec that shows it, built from the table above so
#: there is no second mapping to maintain. Every bucket with a writer has a
#: kind in `residents.CURIOSITY_KINDS` (asserted in `test_295_...`); the two
#: writer-less buckets carry kinds no writer sets, which is the claim their
#: `reason` string makes, and they are reachable only through the prefix.
CURIOSITY_SPEC_BY_KIND: dict[str, dict[str, Any]] = {
    str(spec["kind"]): spec for spec in CURIOSITY_BUCKETS
}


def _spec_of(body: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Which bucket spec a row belongs to. `body` is never returned.

    **BRIEF 295 STEP 1: THE WRITER'S FIELD FIRST, THE PREFIX ONLY AFTER.**
    `residents.curiosity_kind` reads the `kind` the writer set; a kind this
    table knows picks the bucket outright. A row with no readable kind --
    written before 295, or carrying a word no reader owns -- falls back to
    the prefix scan, which is what this function has always done and is the
    same dated fallback `residents.is_arm` uses. The two tables are held
    equal by the bridge arm rather than by both being correct by hand.

    `payload` defaults to `None` so a caller with no row says so explicitly;
    it is not an optional convenience, and both production callers pass one.
    """
    kind, source = curiosity_kind(payload)
    if source == CURIOSITY_KIND_FROM_FIELD:
        by_kind = CURIOSITY_SPEC_BY_KIND.get(str(kind))
        if by_kind is not None:
            return by_kind
    for spec in CURIOSITY_BUCKETS:
        prefix = spec["prefix"]
        if prefix and body.startswith(prefix):
            return spec
    return CURIOSITY_BUCKETS[0]


def _bucket_of(body: str, payload: Mapping[str, Any] | None = None) -> str:
    """Which bucket a row belongs to. `body` is never returned."""
    return str(_spec_of(body, payload)["bucket"])


def _kind_of(body: str, payload: Mapping[str, Any] | None = None) -> str:
    """The KIND marker a listed item carries (brief 284 step 3, 295 step 1).

    Off the same table as the bucket and never a second classifier: Ryan reads
    the list and the census on one card, and a row the list calls a glance
    while the census counts it as free text is the fault this project keeps
    finding under the name "a second speller". Since 295 the table is reached
    by the row's own `kind` field first, so the two grains agree because they
    read one value and not because two prefix tests happen to match.
    """
    return str(_spec_of(body, payload)["kind"])


class _Tally:
    """Counts and ages for one bucket. Holds no key and no text."""

    __slots__ = ("n", "newest", "oldest", "last_day", "no_stamp", "writers")

    def __init__(self) -> None:
        self.n = 0
        self.newest: float | None = None
        self.oldest: float | None = None
        self.last_day = 0
        self.no_stamp = 0
        self.writers: set[str] = set()

    def add(self, age: float | None, writer: Any) -> None:
        self.n += 1
        if isinstance(writer, str) and writer:
            self.writers.add(writer)
        if age is None:
            #: A row whose stamp will not parse is counted in `n` and kept out
            #: of the ages, and `no_stamp` says how many -- an age population
            #: that silently shrinks is the fault this whole view exists to
            #: avoid.
            self.no_stamp += 1
            return
        self.newest = age if self.newest is None else min(self.newest, age)
        self.oldest = age if self.oldest is None else max(self.oldest, age)
        if age <= DAY_S:
            self.last_day += 1

    def row(self) -> dict[str, Any]:
        return {"n": self.n, "newest_age_s": self.newest,
                "oldest_age_s": self.oldest, "last_day": self.last_day,
                "no_stamp": self.no_stamp,
                "row_writers": sorted(self.writers)}


#: **THE ARM'S OWN STAMP, IN PREFERENCE ORDER** (brief 284 step 3). The list
#: sorted on `updated_at`, which is the STORE's column and is rewritten for
#: every open row every 300 s by `mind.curiosity.decay_curiosities`
#: (`curiosity.py`'s decay pass writes `last_decay_ts` and calls `_write_row`
#: on each live row), so the newest row on his page was whichever one the
#: decay happened to touch last and "age" on that page was not arm age.
#:
#: Every field below is written by the ARM'S OWN WRITER at the moment it armed
#: and by nothing else:
#:
#:   `last_touched_ts`  float, `residents.arm_curiosity` (the arms) and
#:                      `curiosity.py`'s note, spike and two status writes
#:                      (the free-text rows). The decay pass READS it to
#:                      judge staleness and never writes it -- which is the
#:                      property that makes it the right stamp here.
#:   `last_seen`        ISO, the arms' own "this is when it last armed".
#:   `created_at`       ISO, a free-text curiosity's first note.
#:   `first_seen`       ISO, an arm's first arming.
#:
#: A row carrying none of them falls back to the store's column, and the item
#: SAYS which stamp it got (`arm_stamp_from`), because an age whose source is
#: invisible is the thing this card was already wrong about.
ARM_STAMP_FIELDS = ("last_seen", "created_at", "first_seen")
ARM_STAMP_FALLBACK = "row.updated_at"


def _arm_stamp(body: Mapping[str, Any],
               row: Mapping[str, Any]) -> tuple[float | None, str]:
    """When the WRITER last armed this question, and which field said so."""
    touched = body.get("last_touched_ts")
    if isinstance(touched, (int, float)) and not isinstance(touched, bool):
        return float(touched), "last_touched_ts"
    for name in ARM_STAMP_FIELDS:
        when = _epoch(body.get(name))
        if when is not None:
            return when, name
    return (_epoch(row.get("updated_at") or row.get("ts")), ARM_STAMP_FALLBACK)


def curiosity_items(store: Any, *, limit: int = CURIOSITY_ITEMS_DEFAULT,
                    offset: int = 0, now: float | None = None,
                    prefix: str = CURIOSITY_PREFIX) -> dict[str, Any]:
    """262: THE CURIOSITIES THEMSELVES, newest first, bounded.

    The census beside this (`mind_curiosities`) counts by prefix and returns
    no key, and for a year that was the only thing the console could show
    him. Ryan, 2026-10-23: *"why can't I see the curiosities in the UI?"* and,
    asked directly, *"the console may list my curiosities and the other
    items"*. So this route returns the rows.

    **NEWEST FIRST BY THE ARM'S OWN STAMP** (brief 284 step 3). It was the
    row's `updated_at`, on the ground that the store stamps it on every write
    and no writer can backdate it -- true, and the wrong property: the 300 s
    `decay_curiosities` pass rewrites EVERY open row, so that column dates the
    decay and not the arming, and the top of his list was whichever row the
    pass touched last. `ARM_STAMP_FIELDS` says which fields are the writer's
    own and why; `arm_stamp_from` on each item names the one it got. A row
    with NO readable stamp sorts last rather than first: an unknown age is not
    a fresh one, which is this layer's rule everywhere else and is the
    direction that keeps an undated row from taking the top of his list for
    ever.

    **THE SLUG IS RETURNED AND IT IS THE POINT.** `curiosity.<slug>` is
    slugified from what he said, which is exactly why the census withheld it
    and exactly why he wanted it: the slug is the only human-readable handle
    a curiosity has.

    **FIELDS COME FROM THE WRITER, DUMPED AND NOT WHITELISTED** (`_text_shape`
    says why). Every payload key the shape does not promote lands in `fields`
    by name and type, so a writer that grows a column shows up here without
    this function being edited.

    `limit` and `offset` are the caller's and are RANGE-CHECKED BY THE ROUTE,
    not here: a view that silently clamps a bad number answers a question
    nobody asked. The API layer refuses them as 400.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    absent: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    try:
        #: THE WHOLE PREFIX, THEN SORTED AND SLICED HERE. `store.query` orders
        #: by key, and the key's alphabet has nothing to do with time -- so a
        #: LIMIT pushed into SQL would return the alphabetically-first 50 and
        #: call them the newest. The scan cap is the census's, and `capped`
        #: says so on the response for the same reason it does there.
        #: **THE PREFIX IS A PARAMETER SO A NARROWER FAMILY CAN USE THIS
        #: SCAN** (262 amendment). `reverie`'s arms are `curiosity.reverie-%`
        #: rows, one each exactly like a curiosity, and the route's own
        #: `needs` line has NAMED that scan since task 112 C.6 while nothing
        #: performed it. The SLUG and BUCKET below still strip
        #: `CURIOSITY_PREFIX` rather than this one, so a reverie arm keeps
        #: the slug `reverie-<id>` it carries everywhere else; only the
        #: QUERY narrows.
        rows = list(store.query("state", where={"key": {"like": f"{prefix}%"}},
                                order="key", limit=CURIOSITY_SCAN + 1))
    except Exception:  # noqa: BLE001 - a list shows what it can
        log.warning("console: the curiosity items could not be read", exc_info=True)
        absent["items"] = "the state table could not be read"

    capped = len(rows) > CURIOSITY_SCAN
    if capped:
        rows = rows[:CURIOSITY_SCAN]
        absent["scan"] = (
            f"more than {CURIOSITY_SCAN} rows carry the prefix: this page is "
            "taken from the scan, not from the population")

    dated: list[tuple[float | None, dict[str, Any]]] = []
    for row in rows:
        key = row.get("key")
        if not isinstance(key, str) or not key.startswith(CURIOSITY_PREFIX):
            continue
        slug = key[len(CURIOSITY_PREFIX):]
        row_stamp = _epoch(row.get("updated_at") or row.get("ts"))
        body = _payload(row)
        stamp, stamp_from = _arm_stamp(body, row)
        item = _text_shape(body, now, row)
        item.update({
            "key": key,
            "slug": slug,
            #: 295: the ROW is handed to both, so the bucket and the kind
            #: come from the field the writer set and fall back to the key's
            #: spelling only for a row written before the field existed.
            "bucket": _bucket_of(slug, body),
            #: 284 STEP 3: the kind, on the item, off the bucket table.
            "kind": _kind_of(slug, body),
            "writer": row.get("writer"),
            #: THE ARM'S AGE, which is what the list is ordered on and what
            #: the page draws. `arm_stamp_from` names the field it came from,
            #: so a row that could only be dated by the store's column is
            #: visibly that rather than quietly mixed in with the rest.
            "arm_age_s": None if stamp is None else round(max(0.0, now - stamp), 1),
            "arm_stamp_from": stamp_from,
            #: THE ROW'S AGE, from the column and never from the payload --
            #: `_text_shape`'s `age_s` reads the payload's own `ts` and the two
            #: are different questions ("when was this last written" against
            #: "when did the writer say this happened").
            "row_age_s": (None if row_stamp is None
                          else round(max(0.0, now - row_stamp), 1)),
        })
        dated.append((stamp, item))

    #: UNDATED SORTS LAST: `None` becomes -inf, so a row with no stamp cannot
    #: take the head of his list. `sort` is stable, so two rows written in the
    #: same second keep the scan's key order rather than shuffling between two
    #: reads of the same page.
    #: `None` here means UNREADABLE, not undated -- see the `order` note.
    #: **284: THE KEY IS THE ARM'S STAMP AND NOT THE ROW'S.** See
    #: `ARM_STAMP_FIELDS`: the 300 s decay pass rewrites every open row, so an
    #: order taken from `updated_at` ranked them by when the decay last ran.
    dated.sort(key=lambda pair: -math.inf if pair[0] is None else pair[0],
               reverse=True)
    ordered = [item for _stamp, item in dated]
    total = len(ordered)
    page = ordered[offset:offset + limit]

    return {
        "items": page,
        #: 269 STEP 4: `total` is the name; `n` stays as its ALIAS because
        #: here it always did mean the population, and every card reading it
        #: reads the right number.
        "total": total,
        "n": total,
        "returned": len(page),
        "limit": limit,
        "offset": offset,
        #: SO THE PAGE KNOWS WHETHER TO DRAW "more" WITHOUT GUESSING FROM
        #: `len(items) == limit`, which is wrong on the exact boundary.
        "more": offset + len(page) < total,
        #: THE PREFIX IS NAMED: two callers now scan different families and
        #: a count whose population is not stated is the figure this file
        #: keeps being burnt by.
        "scan": {"cap": CURIOSITY_SCAN, "scanned": len(rows), "capped": capped,
                 "prefix": prefix},
        "absent": absent,
        #: **THIS SAID "an undated row sorts last" AND THERE IS NO SUCH ROW.**
        #: `state.updated_at` is `NOT NULL` in the schema and `Store.set`
        #: writes it from `utcnow()` on EVERY write, discarding any value a
        #: caller puts in the payload -- so nothing written through the store
        #: can reach this view undated. The `-math.inf` branch above is a
        #: guard against a row this module can date by NEITHER the payload nor
        #: the column, which is a different claim and a rarer row, and it is
        #: now described as one. 262's own arm for it seeded a payload with no
        #: `ts` and never touched the branch; it passed on a write-clock tie
        #: and failed the first time the suite ran it under load. gx10-1's
        #: live reading (`absent` empty over 351 rows) was the same fact from
        #: outside.
        #: **284 CHANGED WHAT THIS SENTENCE DESCRIBES**, so the sentence
        #: changed with it: it said "the state row's `updated_at` column"
        #: while the 300 s decay pass rewrites every open row.
        "order": "newest first by the ARM's own stamp -- `last_touched_ts`, "
                 "else `last_seen`/`created_at`/`first_seen` -- and never by "
                 "`updated_at`, which the 300 s curiosity decay bumps on "
                 "every open row; `arm_stamp_from` on each item names the "
                 "field it was dated by, and a row datable by none of them "
                 "falls back to the column and sorts last if even that "
                 "cannot be read",
    }


def mind_curiosities(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """The `curiosity.` prefix census: counts and ages, never a key.

    **THE KEYS ARE HIS WORDS AND THIS ROUTE NEVER RETURNS ONE.** A curiosity is
    one `state` row whose key is slugified from the question he asked or the
    thing the robot wondered, so a listing of them is a transcript in another
    form. What is carried is how many there are per prefix, the newest and
    oldest ages, how many were touched in the last day, and -- for a prefix
    nothing writes -- the reason, so the page can say "nobody arms this"
    instead of drawing a zero.

    **`row_writers` is not the faculty.** Every one of these rows goes through
    `residents._write`, which calls `store.set` directly with
    `writer="mind.residents"` so the key keeps the memory tool's grammar
    (`residents.py:449-455`), so the writer COLUMN reads `mind.residents` for
    a loom arm, a reverie arm and a live curiosity alike. The faculty is the
    prefix, and `faculty` on each bucket is read from that faculty's arm site
    in source.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    absent: dict[str, str] = {}

    rows: list[dict[str, Any]] = []
    try:
        rows = list(store.query("state", where={"key": {"like": f"{CURIOSITY_PREFIX}%"}},
                                order="key", limit=CURIOSITY_SCAN + 1))
    except Exception:  # noqa: BLE001 - a census shows what it can
        log.warning("console: the curiosity census could not be read", exc_info=True)
        absent["census"] = "the state table could not be read"

    capped = len(rows) > CURIOSITY_SCAN
    if capped:
        rows = rows[:CURIOSITY_SCAN]
        absent["scan"] = (
            f"more than {CURIOSITY_SCAN} rows carry the prefix: every count "
            "below is the scan's, not the population's")

    tallies: dict[str, _Tally] = {str(s["bucket"]): _Tally() for s in CURIOSITY_BUCKETS}
    total = _Tally()
    for row in rows:
        key = row.get("key")
        if not isinstance(key, str) or not key.startswith(CURIOSITY_PREFIX):
            continue
        #: The body is read to pick a bucket and is then dropped on the floor.
        age = _age(row.get("updated_at") or row.get("ts"), now)
        writer = row.get("writer")
        #: 295: THE CENSUS BUCKETS BY THE FIELD. The body is still read to
        #: pick a bucket when the row has no kind, and is dropped either way.
        tallies[_bucket_of(key[len(CURIOSITY_PREFIX):], _payload(row))].add(age, writer)
        total.add(age, writer)

    buckets = []
    for spec in CURIOSITY_BUCKETS:
        name = str(spec["bucket"])
        out: dict[str, Any] = {
            "bucket": name,
            "prefix": (CURIOSITY_PREFIX + spec["prefix"]) if spec["prefix"]
                      else f"{CURIOSITY_PREFIX}<slug>",
            "what": spec["what"],
            "faculty": spec["faculty"],
            "writes": spec.get("writes"),
        }
        if spec["faculty"] is None:
            #: NO WRITER: `n` is null and the reason is the reading. The census
            #: below found whatever it found, and if it ever finds a row here
            #: the surprise is named rather than swallowed.
            found = tallies[name].n
            out.update({"n": None, "newest_age_s": None, "oldest_age_s": None,
                        "last_day": None, "no_stamp": None, "row_writers": [],
                        "reason": spec["reason"]})
            if found:
                out["unexpected_rows"] = found
                absent[f"{name}.reason"] = (
                    f"{found} row(s) carry a prefix source says nothing writes; "
                    "the reason is now wrong and the writer must be found")
        else:
            out.update(tallies[name].row())
        buckets.append(out)

    render_rows = []
    for spec in CURIOSITY_RENDER_ROWS:
        try:
            row = store.get("state", spec["key"])
        except Exception:  # noqa: BLE001
            log.warning("console: %s could not be read", spec["key"], exc_info=True)
            row = None
        body = _payload(row)
        entry = {
            "key": spec["key"],
            "writer": spec["writer"],
            "writes": spec["writes"],
            "what": spec["what"],
            "present": bool(row),
            "age_s": _age((row or {}).get("updated_at") or (row or {}).get("ts"), now),
            #: TOP-LEVEL FIELD NAMES ONLY. They are the writer's schema, not his
            #: words; a nested key is not (`resolved_refractory` is keyed by
            #: slug), so nothing below the top level is carried.
            "fields": sorted(k for k in body if isinstance(k, str))[:40],
        }
        if not row:
            absent[spec["key"]] = f"state {spec['key']} has no row yet"
        render_rows.append(entry)

    return {
        "total": total.row(),
        "buckets": buckets,
        "render_rows": render_rows,
        "scan": {"cap": CURIOSITY_SCAN, "scanned": len(rows), "capped": capped},
        "day_s": DAY_S,
        "absent": absent,
        #: THE COLUMN, NOT THE PAYLOAD. `store.set` stamps `updated_at` from
        #: the store's own clock on every write, so a row's age cannot be
        #: forged from a field inside it and no writer can backdate one; it is
        #: the row's last WRITE, which for a curiosity is when it was last
        #: armed, spiked or decayed, not when the question was first asked.
        "age_from": "the state row's `updated_at` column (its last write), "
                    "falling back to `ts`; never a payload field",
        "privacy": "counts and ages only; a curiosity's key is slugified from "
                   "his words and is never returned, nor is any payload value",
    }
