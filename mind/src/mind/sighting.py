"""BRIEF 668: it looks closely before it asks about a thing.

Ryan, 2026-11-27: "before the robot asks about an object, make sure it
examines them with it's main camera and not just creates a curiosity based on
a low-accuracy VLM line".

WHAT WAS TRUE. A question about a thing in the room could be minted from
perception's scene line alone -- a detector label (`brain.social.moment.
_arm_view`'s `view.object` glance), a describe sentence the subconscious
wondered about (`cites` naming only `sev` rows), or a WONDER or IDEA an
inner-life scene pass wrote from the scene event it was armed by -- and reach
him as it stood. 651 gave the `camera` tool a target and `brain/body/
close_look.py`, which holds the gaze on a thing until the main camera's frame
is taken; nothing used it before a question about a thing was raised.

THE GROUND. An agenda item whose source record is one of those three, and
names a thing of the room, carries `ground: "scene"` and the `thing` (the
roster name the look is aimed at) on its row (`stamp`, at `agenda.load`, the
agenda's one first touch). Every other item is stamped `ground: ""` and is
untouched: his words, something read, a look already taken.

THE GATE (`refusal`, read by `agenda.due_refusal`, the one decider's door): a
scene item is not due until a close look at its thing SAW it as the line said.

THE LOOK is the body's (`brain/body/look_first.py`), at an opening where the
head would otherwise look around, with the item's own question beside the
frame. `next_look` chooses the item by its want against the pressure the last
looks left -- no counter, no timer. What it saw is `record_look`'s:

  * SEEN: the item is askable, and `speak_from_look` puts what the look showed
    into the raise's words, marked as the robot's own reading;
  * SOMETHING ELSE: the source record is retired as a misreading by the
    ordinary route (`curiosity.retire`, never deleted), so the item leaves the
    agenda and nothing is asked;
  * NOT FOUND: the item stays unaskable, the line that minted it is written on
    its record as not trusted again for that thing (`distrusts`), and its want
    decays as any unmet want does. Nothing is deleted.

The look's record (`state.mind.agenda`'s `looks`, keyed by the source record)
keeps the outcome and one sentence of what was seen -- the camera tool's own
description, as a DETAIL line keeps one; the frame itself is never kept.

ONE SWITCH, `BRAIN_LOOK_FIRST`, on by default (decision 220): off, nothing is
gated and nothing looks.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import append_ledger, as_float, cas_row, pressure, read_room, truncate

log = logging.getLogger(__name__)

WRITER = "mind.sighting"
#: The agenda's own ledger source (`agenda.LEDGER_SOURCE`).
LEDGER_SOURCE = "social"
EVENT_LOOKED = "agenda.looked"

#: DECISION 220: lands on. "0", "false", "off" or "no" turns it off.
ENV = "BRAIN_LOOK_FIRST"
_OFF = ("0", "false", "off", "no")


def enabled(env: Mapping[str, str] | None = None) -> bool:
    raw = str((os.environ if env is None else env).get(ENV) or "").strip().lower()
    return raw not in _OFF


#: The item row's fields. `ground` ABSENT is "not stamped yet"; "" is a
#: resolved "not a thing seen only by the scene line".
GROUND_FIELD = "ground"
THING_FIELD = "thing"
LINE_FIELD = "seen_line"
GROUND_SCENE = "scene"
#: What `agenda.add`'s upsert carries over from the row it replaces.
ITEM_FIELDS = (GROUND_FIELD, THING_FIELD, LINE_FIELD)

#: The look record, in the agenda's own state.
LOOKS_KEY = "looks"
SEEN = "seen"
OTHER = "something_else"
NOT_FOUND = "not_found"
OUTCOMES = (SEEN, OTHER, NOT_FOUND)
#: `due_refusal`'s words for a scene item (the decider's vocabulary).
DUE_UNLOOKED = "not looked at"
DUE_MISREAD = "misread"

#: The curiosity record's fields: the scene ground stamped at a mint site, and
#: the line a look did not find the thing by.
RECORD_GROUND = "seen_ground"
RECORD_THING = "seen_thing"
RECORD_LINE = "seen_line"
NOT_FOUND_LINE = "look_not_found_line"
#: The archive reason of a record a look showed to be something else.
MISREAD_WHY = "misread: a close look showed something else"

#: The glance kind (`residents.KIND_VIEW_OBJECT`), spelled here because
#: `residents` imports a great deal and this module is read on every load.
KIND_VIEW_OBJECT = "view.object"
#: A cite of his (`subconscious` cites `turns` rows by table).
HIS_TABLE = "turns"
#: Words that name him, not a thing.
_PERSON_WORDS = ("ryan", "him", "he", "his", "you", "person", "someone")

#: How much of what the look saw is kept, and quoted.
SEEN_CHARS = 240

#: **THE OPENING IS COMPETED FOR BY PRESSURE** (decisions 83 and 187). Each
#: look leaves `LOOK_W` on the next, halving every `LOOK_HL_S`; an item takes
#: an opening while its want (`agenda.item_want`, 1.0 for a plain item) clears
#: the sum. WORKING VALUES: a plain item waits one half-life after any look
#: (ten minutes), a stronger one less; a look-around opening comes every 16 to
#: 40 s (`gaze_policy.EXPLORE_PERIOD_S`), so the pressure and not the openings
#: is what paces it.
LOOK_W = 2.0
LOOK_HL_S = 600.0


# ------------------------------------------------------------ the ground


def _person(word: str) -> bool:
    w = word.strip().lower()
    return not w or w in _PERSON_WORDS or w.startswith(("id:", "person:", "anon:", "tr:"))


def named_label(text: str, labels: Sequence[str]) -> str:
    """The first of `labels` that `text` names as a whole word, or ""."""
    low = str(text or "").lower()
    for label in labels:
        word = str(label or "").strip().lower()
        if word and not _person(word) and re.search(rf"\b{re.escape(word)}s?\b", low):
            return str(label).strip()
    return ""


def record_ground(record: Mapping[str, Any] | None) -> tuple[str, str] | None:
    """`(thing, line)` when this curiosity record's ONLY ground is a scene line
    about a thing, else None. PURE.

    Three kinds, from what the record itself says: the detector's glance
    (`view.object`, its label); the subconscious's wonder citing only scene
    rows and naming an object class it saw; a mint site's stamp
    (`RECORD_GROUND`). A record he answered, or that cites any turn of his,
    is not one."""
    if not isinstance(record, Mapping):
        return None
    if record.get("resolved_source") or record.get("answer"):
        return None
    if record.get(RECORD_GROUND) == GROUND_SCENE:
        thing = str(record.get(RECORD_THING) or "").strip()
        if thing and not _person(thing):
            return thing, str(record.get(RECORD_LINE) or f"label:{thing.lower()}")
        return None
    if record.get("kind") == KIND_VIEW_OBJECT:
        thing = str(record.get("topic") or record.get("about") or "").strip()
        return (thing, f"label:{thing.lower()}") if thing and not _person(thing) else None
    cites = record.get("cites")
    if isinstance(cites, list) and cites and all(
            isinstance(c, Mapping) and str(c.get("table") or "") != HIS_TABLE
            for c in cites):
        triggers = record.get("triggers")
        classes = [str(x) for x in ((triggers or {}).get("classes") or ())
                   if isinstance(x, str)] if isinstance(triggers, Mapping) else []
        about = str(record.get("about") or "").strip()
        named = named_label(str(record.get("question") or ""), classes)
        thing = named or (about if about and not _person(about) else "")
        if thing:
            ids = ",".join(str(c.get("id")) for c in cites)
            return thing, f"cite:{ids}"
    return None


def _record(store: Any, key: str) -> dict[str, Any] | None:
    if not key.startswith("curiosity."):
        return None
    try:
        got = store.get("state", key)
    except Exception:  # noqa: BLE001 - an unread record is not stamped this time
        return None
    body = got.get("json") if isinstance(got, Mapping) else None
    if isinstance(body, str):
        import json

        try:
            body = json.loads(body)
        except ValueError:
            body = None
    return body if isinstance(body, dict) else None


def source_key(row: Mapping[str, Any]) -> str:
    """The curiosity record an item stands on (its `store_key`, else its
    family), or ""; the look record's key."""
    for name in ("store_key", "family"):
        key = str(row.get(name) or "")
        if key.startswith("curiosity."):
            return key
    return ""


def stamp(store: Any, state: dict[str, Any]) -> int:
    """Stamp every item row not stamped yet with its ground. FIRST TOUCH:
    one record read per unstamped item, the stamp kept on the row (and
    carried through `agenda.add`'s upsert). Returns how many it stamped."""
    rows = [dict(r) for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    stamped = 0
    for row in rows:
        if GROUND_FIELD in row:
            continue
        key = source_key(row)
        got = record_ground(_record(store, key)) if key else None
        if got is None:
            row[GROUND_FIELD] = ""
        else:
            row[GROUND_FIELD] = GROUND_SCENE
            row[THING_FIELD], row[LINE_FIELD] = got
        stamped += 1
    if stamped:
        state["items"] = rows
    return stamped


def stamp_record(store: Any, key: str, *, thing: str, line: str) -> bool:
    """A mint site's stamp: this curiosity record's only ground is the scene
    line `line`, about `thing`. A compare-and-set; never raises."""
    if not key.startswith("curiosity.") or not thing:
        return False

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        #: Only a record this line MADE: one noted before (`times` past one)
        #: has another ground already, his words perhaps.
        if row is None or row.get(RECORD_GROUND) or as_float(row.get("times"), 1.0) > 1:
            return None
        return {**row, RECORD_GROUND: GROUND_SCENE, RECORD_THING: thing[:64],
                RECORD_LINE: str(line)[:128]}

    try:
        from .residents import WRITER as ROW_WRITER

        return cas_row(store, key, change, writer=ROW_WRITER) is not None
    except Exception:  # noqa: BLE001 - a stamp never costs the mint
        log.warning("sighting: the ground of %s was not stamped", key, exc_info=True)
        return False


def room_labels(store: Any) -> list[str]:
    """The object labels perception's room row holds now, or []. Read through
    the mind's one room seam, `common.read_room` (306's rule)."""
    body = read_room(store)
    if not isinstance(body, Mapping):
        return []
    out: list[str] = []
    for obj in body.get("objects") or ():
        label = obj.get("label") if isinstance(obj, Mapping) else None
        if isinstance(label, str) and label.strip() and label not in out:
            out.append(label.strip())
    return out


# ------------------------------------------------------------ the gate


def is_scene(row: Mapping[str, Any]) -> bool:
    return isinstance(row, Mapping) and row.get(GROUND_FIELD) == GROUND_SCENE


def look_key(row: Mapping[str, Any]) -> str:
    return source_key(row) or str(row.get("id") or "")


def looks(state: Mapping[str, Any]) -> dict[str, Any]:
    table = state.get(LOOKS_KEY)
    return dict(table) if isinstance(table, Mapping) else {}


def look_of(state: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any] | None:
    got = looks(state).get(look_key(row))
    return dict(got) if isinstance(got, Mapping) else None


def refusal(state: Mapping[str, Any], row: Mapping[str, Any], *,
            env: Mapping[str, str] | None = None) -> str:
    """Why the decider may not raise this item yet, or "". PURE but for the
    switch. Only a scene item is ever refused here."""
    if not is_scene(row) or not enabled(env):
        return ""
    look = look_of(state, row)
    outcome = (look or {}).get("outcome")
    if outcome == SEEN:
        return ""
    if outcome == OTHER:
        return DUE_MISREAD
    return DUE_UNLOOKED


def ground_label(state: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """The console's word for what an item stands on."""
    if is_scene(row):
        return "close look" if (look_of(state, row) or {}).get("outcome") == SEEN \
            else "scene line"
    origin = str(row.get("origin") or "")
    if origin in ("intention", "ritual") or str(row.get("why") or "").startswith("he "):
        return "his words"
    if origin == "goal" or str(row.get("store_key") or "").startswith("mind.goals.finding"):
        return "reading"
    return "its own thought" if origin else ""


# ------------------------------------------------------------ the look


def look_pressure(state: Mapping[str, Any], *, now: float) -> float:
    return sum(pressure(as_float(v.get("at")) or None, now=now, weight=LOOK_W,
                        half_life=LOOK_HL_S)
               for v in looks(state).values() if isinstance(v, Mapping))


def next_look(state: Mapping[str, Any], *, now: float) -> dict[str, Any] | None:
    """The scene item this opening looks for, or None. PURE.

    Unexamined scene items still on their shelf, the highest want first; one a
    look did not find is passed over while its line is the same line. The
    chosen one's want must clear the pressure the last looks left."""
    from . import agenda

    best: tuple[float, dict[str, Any]] | None = None
    for row in state.get("items") or ():
        if not is_scene(row):
            continue
        item = agenda.from_row(row)
        created = as_float(row.get("created_ts"))
        if item is None or not created or agenda.aged_out(item, created, now):
            continue
        look = look_of(state, row) or {}
        if look.get("outcome") in (SEEN, OTHER):
            continue
        if look.get("outcome") == NOT_FOUND and look.get("line") == row.get(LINE_FIELD):
            continue
        want = agenda.item_want(state, row, now=now)
        if best is None or want > best[0]:
            best = (want, dict(row))
    if best is None or best[0] <= look_pressure(state, now=now):
        return None
    row = best[1]
    return {"key": look_key(row), "id": str(row.get("id") or ""),
            "thing": str(row.get(THING_FIELD) or ""), "line": str(row.get(LINE_FIELD) or ""),
            "want": round(best[0], 4)}


LOOK_QUESTION = (
    "You have turned to look closely at the {thing}. You had wondered: \"{question}\". "
    "Answer on one line that starts with exactly one word: SEEN if the {thing} is in the "
    "frame and is what that question takes it to be; OTHER if what is there is something "
    "else; NOTHING if no {thing} is in the frame. Then say in one plain sentence what you "
    "actually see there, the specific detail, not a label.")


def look_question(thing: str, question: str) -> str:
    return LOOK_QUESTION.format(thing=thing, question=truncate(question, 300) or thing)


_ANSWER = re.compile(r"^\W*(SEEN|OTHER|NOTHING)\b[\W_]*(.*)$", re.I | re.S)
_WORDS = {"seen": SEEN, "other": OTHER, "nothing": NOT_FOUND}


def read_answer(text: str) -> tuple[str, str] | None:
    """`(outcome, what it saw)` from the main model's answer, or None when the
    answer names none of the three (no outcome is guessed)."""
    got = _ANSWER.match(str(text or "").strip())
    if not got:
        return None
    return _WORDS[got.group(1).lower()], truncate(" ".join(got.group(2).split()), SEEN_CHARS)


def distrusts(record: Mapping[str, Any] | None, line: str) -> bool:
    """Is `line` the line a look did not find this record's thing by?"""
    return isinstance(record, Mapping) and bool(line) and \
        str(record.get(NOT_FOUND_LINE) or "") == str(line)


def record_look(store: Any, pick: Mapping[str, Any], outcome: str, seen: str, *,
                now: float) -> dict[str, Any]:
    """What one look did to its item. One agenda load and save, one ledger
    row (kinds and refs, no words); SOMETHING ELSE retires the record as a
    misreading, NOT FOUND marks its line. Never deletes. Never raises."""
    from . import agenda
    from .candidates import ref_for

    key = str(pick.get("key") or "")
    out: dict[str, Any] = {"key": key, "outcome": outcome}
    if outcome not in OUTCOMES or not key:
        return out
    ledger_id = append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT_LOOKED, "agenda_ref": ref_for(str(pick.get("id") or key)),
        "topic": key[:128], "outcome": outcome, "at": round(float(now), 3)},
        writer=WRITER)
    try:
        state = agenda.load(store, now=now)
        table = looks(state)
        table[key] = {"outcome": outcome, "at": round(float(now), 3),
                      "thing": str(pick.get("thing") or "")[:64],
                      "line": str(pick.get("line") or "")[:128],
                      "seen": truncate(seen, SEEN_CHARS)}
        state[LOOKS_KEY] = table
        agenda.save(store, state)
    except Exception:  # noqa: BLE001 - the record never costs the act
        log.warning("sighting: the look on %s was not recorded", key, exc_info=True)
        return out
    if outcome == OTHER and ledger_id is not None:
        from . import curiosity

        out["retired"] = curiosity.retire(store, key, now=now, by=int(ledger_id),
                                          why=MISREAD_WHY)
    elif outcome == NOT_FOUND:
        line = str(pick.get("line") or "")

        def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None or row.get(NOT_FOUND_LINE) == line:
                return None
            return {**row, NOT_FOUND_LINE: line}

        from .residents import WRITER as ROW_WRITER

        out["marked"] = cas_row(store, key, change, writer=ROW_WRITER) is not None
    return out


def seen_for(store: Any, key: str) -> dict[str, Any] | None:
    """The SEEN look on this record, or None. Never raises."""
    if not key:
        return None
    try:
        from . import agenda

        got = looks(agenda.load(store)).get(key)
    except Exception:  # noqa: BLE001
        return None
    return dict(got) if isinstance(got, Mapping) and got.get("outcome") == SEEN else None


def speak_from_look(note: str, look: Mapping[str, Any] | None) -> str:
    """The raise's words, from the look: what it saw first, then the question,
    the question still marked as the robot's own (654's mark rides `note`)."""
    if not look or look.get("outcome") != SEEN:
        return note
    thing = str(look.get("thing") or "thing")
    seen = str(look.get("seen") or "").strip()
    #: BRIEF 728: in the first person, as the frame that quotes it.
    head = (f"I looked closely at the {thing} with my camera and saw: {seen}"
            if seen else f"I looked closely at the {thing} with my camera")
    return (f"{head}. I speak from that look, not from a label. "
            f"What I still wonder (my inference, not a fact about his room): {note}")


__all__ = [
    "DUE_MISREAD", "DUE_UNLOOKED", "ENV", "EVENT_LOOKED", "GROUND_FIELD", "GROUND_SCENE",
    "ITEM_FIELDS",
    "LINE_FIELD", "LOOKS_KEY", "LOOK_HL_S", "LOOK_W", "NOT_FOUND", "NOT_FOUND_LINE",
    "OTHER", "OUTCOMES", "RECORD_GROUND", "RECORD_LINE", "RECORD_THING", "SEEN",
    "THING_FIELD", "distrusts", "enabled", "ground_label", "is_scene", "look_key",
    "look_of", "look_pressure", "look_question", "looks", "named_label", "next_look",
    "read_answer", "record_ground", "record_look", "refusal", "room_labels", "seen_for",
    "source_key", "speak_from_look", "stamp", "stamp_record",
]
