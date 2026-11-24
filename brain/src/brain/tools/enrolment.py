"""enrol_face: the model puts a name on the person it is looking at.

Task 32 Part B.1 and B.2. Ryan, 2026-09-12 02:37: the robot saw him, described
him, asked his name, he said "I'm Ryan" -- and it asked again on the next turn,
and the next, because nothing in the system could bind a spoken name to a seen
face. This is the binding. It is also, and more importantly, the thing that
refuses to bind: on 2026-09-11 the same robot heard "Reachy" as "Rich", and a
name heard once must never become a permanent label.

--------------------------------------------------------------------------
THE TRANSPORT, AND WHY IT IS NOT THE ONE THE BRIEF NAMES
--------------------------------------------------------------------------

The brief (Part B.1) says the tool "asks perception over the socket for the pid
of the single unknown person currently attentive". **There is no such socket.**
`docs/rules/perception.md` section 14 dropped the old FRS HTTP service and put
nothing in its place: perception is a client of the brain's store socket and
listens on nothing at all. Inventing a listener for one call would be a second
transport for a fact that is already published.

What is already published is `faces.json` -- `perception/faces_feed.py`, written
atomically every tick to `$XDG_RUNTIME_DIR/hexapod/faces.json`, carrying per face
`track_id, status, label, pid, attentive, bbox, landmarks` and a top-level `ts`
in epoch seconds. Its staleness window, `faces_feed.STALE_S`, is 1.5 s, which is
**the same 1.5 s rules 12 gives the face snapshot** and the same window the
brain's own console route already refuses to serve past
(`brain/console/api.py:FACES_STALE_S`). So this tool reads the document the Pi
reads, under the freshness rule rules 12 already wrote, and writes the name
through the store, which is the one writer-per-artefact the system already has.

`state.room_now.roster[]` was the other candidate and is **wrong for this**: it
is written on a 5 s heartbeat (`perception/room.py:HEARTBEAT_S`), so on a
perfectly healthy tick it can be 5 s old and cannot satisfy a 1.5 s rule.

--------------------------------------------------------------------------
WHERE "PROVISIONAL" LIVES, AND WHY IT IS NOT `enrolled_by`
--------------------------------------------------------------------------

`entities.enrolled_by` is CHECK-constrained by migration 0011 to
`conversation` / `console` / NULL, so a third value is not available -- but that
is the small reason. The real one:

**A provisional name must not be in `entities.label` at all.** Perception's
gallery (`perception/gallery.py:load_gallery`) takes *every* person row with a
non-empty label as an enrolment, so a provisional label in that column is a
label -- the robot would start greeting "Rich" by name off one mis-heard
utterance, which is precisely the failure B.2 exists to prevent. A flag beside
it would only be respected by whoever remembered to read the flag.

So the provisional name lives in the brain, in one `state` row,
`enrolment.provisional`, and `entities` is written **only on confirmation**.
`enrolled_by` is then the honest thing it was defined to be: a column that says
a person made a decision, written at the moment the person made it.

Three properties fall out of that and none of them need code to enforce:

  * "dropped if not confirmed within the session" is free -- an unconfirmed
    name was never a label, and the row is keyed by session and expires;
  * `confirmed=true` cannot be reached in the same run as the proposal (see
    `_confirm`), so one utterance can never enrol;
  * a provisional name renders as "probably Ryan"
    (`brain/context/blocks.py`), from the same state row.

--------------------------------------------------------------------------
THE ACL, WHICH THIS TOOL IS INSIDE OF RATHER THAN UNDER
--------------------------------------------------------------------------

`brain/store/acl.py` is enforced at the socket and nowhere else: `ctx.store` is
the brain's in-process `Store` and is deliberately unpoliced. `acl.ENROLMENT`
is therefore the ceiling this tool is *held to* and not a wall around it, and
the way it is held to it is `ENROLMENT.check("set", ...)` immediately before the
write -- the same call `StoreServer` makes, from the one place that knows the
write is an enrolment. That is Part A.1's instruction, verbatim, and a test
pins it.

--------------------------------------------------------------------------
WHAT IS **NOT** GATED HERE: THE USABLE-CROP FLOOR
--------------------------------------------------------------------------

The old service's `/enroll/{name}` gate (`~/Repos/RRRobot/service/app/presence.py:860-871`,
read-only, cited not ported) is sharpness >= 40, detector >= strict-0.2, eye
angle <= 45 degrees, yaw <= 0.6. Three of those four are already applied, and
earlier, by `detect_faces.Detection.identifiable` -- a face that fails the roll,
yaw or score gates is never embedded at all (`faces_stage.identify_stage`), so
it can never reach a prototype bank and never reach this tool.

The fourth, **sharpness, is deliberately not given a floor here**, and the
reason is not timidity:

  * this tool does not choose a crop. The old service enrolled from ONE crop
    and needed a floor to reject a blurred one. Here perception has already
    banked up to 12 prototypes bucketed by brightness, yaw and roll over many
    frames (rules 5), and the tool names that bank. A per-frame quality floor
    is not a gate on the thing being named;
  * `faces.json` carries no `quality` field and must not gain one -- its seven
    per-face keys are the deployed Pi client's parse list and the compatibility
    claim is pinned by a test (`faces_feed.FACE_FIELDS`);
  * the numbers do not support a floor. Part A.2 measured six real faces on this
    box at min 81.3 / p50 202.0 / max 303.3 on the fixed 112x112 aligned tile
    (`bench/32/gx10-1/quality-probe.json`). Every one of them clears the old 40
    and the old 100. A floor fitted to a sample with **no negatives in it** is a
    floor fitted to nothing: it would reject none of the six and nobody has
    measured what a blurred face scores on this geometry. Part A.2's reason for
    carrying the operator and neither floor stands unchanged.

What IS reported instead, because it is the quality signal this box actually
has: `banked_prototypes`, the number of `face_prototypes` rows the store holds
for this person. It is reported and not gated, because perception saves the bank
on its 60 s consolidate pass, so a person enrolled in their first minute
legitimately has zero rows yet and the name lands correctly when the pass runs.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
import os
import pathlib
import re
import time
from collections.abc import Mapping
from typing import Any

from mind.common import spelled

from ..store.acl import ENROLMENT
from . import reserved_names
from .config import ToolsConfig
from .registry import Tool, unknown_arguments

log = logging.getLogger(__name__)

FAMILY = "enrolment"

#: `docs/contracts/store.md`: "`writer` is the process or module name".
WRITER = "brain.tools.enrolment"

#: The one `state` row the provisional names live in. One row and not one per
#: person: the brain's event loop is its only writer, a `get` is cheaper than a
#: `like` scan on every room render, and the whole point of the row is that it
#: is small and short-lived.
PROVISIONAL_STATE_KEY = "enrolment.provisional"

#: The one `state` row that remembers "I refused this name for this person, and
#: told them to say it again" -- the other half of `reserved_names`' insistable
#: list (task 33 E.1.3).
#:
#: **WHY A NEW KEY AND NOT SOMEWHERE THAT ALREADY EXISTS.** It cannot live in
#: `enrolment.provisional`: that row is post-call state, the names that WERE
#: accepted, and it is read by `brain/context/blocks.py` to render "probably
#: Ryan" -- a refused name put in there would be spoken as a provisional, which
#: is precisely the thing being refused. It cannot live in the pending-wake row
#: either: that belongs to the mind loop, and this tool is not its writer. So a
#: row of its own, under the `enrolment.` prefix the provisional row already
#: established, written only by `WRITER` and read by nothing outside this
#: module.
#:
#: Keyed **pid first, then the squeezed name** (`reserved_names.squeeze`), so
#: "the same person said the same name again" is what it can answer and
#: "somebody in this session said it" is not: two people in the room must not be
#: able to insist on each other's behalf. The session id is carried on each
#: entry and checked at lookup, for the reason `_propose`'s cross-session rule
#: exists -- another conversation's refusal is not this one's to spend.
REFUSED_STATE_KEY = "enrolment.refused"

#: The payload's shape version (`persons_store.STATE_VERSION`'s rule: bumped
#: when a field changes meaning, never when one is added).
STATE_VERSION = 1

#: `entities.enrolled_by`, migration 0011's CHECK: `conversation` | `console`.
#: This tool is the `conversation` one; Phase 7's console view is the other.
ENROLLED_BY = "conversation"

#: `ledger.source`. There is no `enrolment` value in the schema's CHECK and
#: this does not add one: `acl.py`'s `ENROLMENT` docstring already settled it --
#: "the enrolment row belongs to the brain's own accounting, written in-process
#: with `source: gateway`".
LEDGER_SOURCE = "gateway"

#: How the provisional name is spoken about before it is confirmed (B.2:
#: 'Provisional labels render as "probably Ryan"'). `brain/context/blocks.py`
#: renders the same words from the same row; a test holds the two together.
PROVISIONAL_PREFIX = "probably "

#: **The same regex `brain/mind_loop/presence.py` uses to decide whether an
#: `arrival:<name>` wake may be spoken at all**, duplicated rather than imported
#: so the tools package does not pull in the mind loop, and pinned equal to it
#: by a test. This is not decoration: `people.py` builds the wake kind as
#: `f"arrival:{entity.identity}"` straight from the label, and
#: `presence.vocabulary` returns None -- the wake is consumed and never spoken --
#: for any name this does not fullmatch. A name enrolled here that fails it
#: would greet nobody, silently, for as long as the row survived.
#: BRIEF 613: how many words a greetable name may have, the number the tool
#: description and the refusal state, read by both and built into the regex.
NAME_WORDS_MAX = 3
NAME_RE = re.compile(r"[^\W\d_][\w'\-]{0,23}(?: [^\W\d_][\w'\-]{0,23})"
                     f"{{0,{NAME_WORDS_MAX - 1}}}")

#: `perception/persons_store.py:ANON_KEY_PREFIX`, and rules 5's key grammar
#: (`id:<name>` else `anon:<pid>` else `tr:<track_id>`). The label goes on the
#: `anon:<pid>` row **because that is the row that owns the prototypes**:
#: `load_gallery` joins `face_prototypes.person_key` to the entity key, so a
#: label written anywhere else is a named person with an empty bank, which
#: matches no face ever.
ANON_KEY_PREFIX = "anon:"

#: rules 5's top rung, and **since task 34 Part C the key a named person
#: survives under**. `perception/people.py:entity_key` keys a matched track
#: `id:<name>`, `perception/room.py` writes that row, the `arrival:<name>`
#: wake and the console person page both speak it -- so it is the one key
#: every name-shaped consumer already builds, and the merge makes it the one
#: that has the label, the pid and (through the pid) the bank.
ID_KEY_PREFIX = "id:"

#: `perception/faces_feed.py:STALE_S`, which is rules 12's own 1.5 s and the
#: brain console route's `FACES_STALE_S`. Duplicated for the same reason
#: `console/api.py` duplicates the path default: perception is a different
#: package on a different venv and the brain never imports it.
FACES_STALE_S = 1.5
FACES_FILENAME = "faces.json"

#: How long an unconfirmed name may sit in the row. `IDENTITY_LINGER_S`
#: (`perception/people.py`, rules 6): 600 s is how long the room model will go
#: on believing a person it can no longer see is still about. Past it the robot
#: has stopped claiming that person is here, so an unconfirmed name about them
#: has nothing left to attach to. It is a ceiling on the session rule, not a
#: replacement for it -- `_confirm` refuses a pending row from another session
#: however young it is.
PROVISIONAL_TTL_S = 600.0

#: A name the model may not put on a person. `MAX_TEXT` is `memory.py`'s cap;
#: this is much tighter because `NAME_RE` bounds it to three 24-character words
#: anyway and the failure mode of a long "name" is a greeting that reads as a
#: paragraph.
MAX_NAME = 72


class SchemaError(Exception):
    """A validation failure. Always becomes a result, never an exception."""


class RefusedName(SchemaError):
    """A name `reserved_names` will not let onto a person. Task 33 E.1.3.

    A `SchemaError` subclass so every existing caller still turns it into a
    result, and its own class so the executor can tell it apart from a
    malformed argument and write the ledger row the decision asks for: a name
    refused is a fact about the conversation, where `"confidence" is not a
    known argument` is a fact about the call.
    """

    def __init__(self, refusal: reserved_names.Refusal, name: str) -> None:
        super().__init__(refusal.message(name))
        self.refusal = refusal
        self.name = name


def default_faces_path() -> pathlib.Path:
    """`$XDG_RUNTIME_DIR/hexapod/faces.json`, else the state directory.

    The two-branch default `perception.faces_feed.default_faces_path` and
    `brain.console.api.default_faces_path` both compute, duplicated here for
    the third time and for the same recorded reason: the brain's venv is the
    one `brain.service` runs from and perception is a separate package
    (CLAUDE.md). `PERCEPTION_FACES_PATH` in both env files is what pins it.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return pathlib.Path(runtime) / "hexapod" / FACES_FILENAME
    return pathlib.Path("~/.local/state/hexapod/" + FACES_FILENAME).expanduser()


def faces_path(config: ToolsConfig) -> pathlib.Path:
    raw = (config.enrolment_faces_path or "").strip()
    return pathlib.Path(raw).expanduser() if raw else default_faces_path()


def provisional_label(name: str) -> str:
    """"Ryan" -> "probably Ryan"."""
    return f"{PROVISIONAL_PREFIX}{name}"


def entity_key(pid: str) -> str:
    """`anon:<pid>` -- `perception.persons_store.person_entity_key`."""
    return f"{ANON_KEY_PREFIX}{pid}"


def named_key(name: str) -> str:
    """`id:<name>` -- `perception.people.entity_key`'s top rung.

    The key a confirmed enrolment survives under (task 34 Part C). `name` has
    already been through `_name`, so it matches `NAME_RE` and carries no
    colon: the key grammar cannot be confused by it.
    """
    return f"{ID_KEY_PREFIX}{name}"


def _now_iso() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _name(arguments: Mapping[str, Any]) -> str:
    value = arguments.get("name")
    if not isinstance(value, str) or not value.strip():
        raise SchemaError("name is required")
    name = " ".join(value.strip().split())[:MAX_NAME]
    if not NAME_RE.fullmatch(name):
        raise SchemaError(
            f"{name!r} is not a name this robot can greet: at most "
            f"{spelled(NAME_WORDS_MAX)} words, "
            "each starting with a letter, letters, digits, apostrophes and hyphens "
            "only. Ask them how they spell it, or leave them unnamed."
        )
    # THE HOLE `bb7cf7c` PINNED, CLOSED HERE. `anon` passes `NAME_RE` -- it is
    # exactly as name-shaped as `Ryan` -- and on 2026-09-12 at 20:23:52Z the
    # model sent it straight to this tool, bypassing every filter route 2 runs.
    # This is the gate that bites, and it bites before the feed is read and
    # before any row is touched.
    #
    # Only the ALWAYS-refused words are checked here. The robot's own names are
    # refused in `_propose`, where the pid is known, because "the same person
    # said it again" is a fact about a person and this function has no idea who
    # is in the room.
    final = reserved_names.final_refusal_for(name)
    if final is not None:
        raise RefusedName(final, name)
    return name


#: What the model is allowed to spell a boolean as, casefolded.
#:
#: **Why this exists, 2026-09-12.** Three consecutive `enrol_face` calls died
#: on `"confirmed must be true or false"` -- the model sent `"true"`, then
#: `"True"`, then `"true"` again, and then gave up and re-proposed the name
#: instead of confirming it. The JSON schema says `"type": "boolean"` and is
#: correct; the model sent a string anyway, three times, and a tool a model
#: cannot call is a tool the robot does not have.
#:
#: So the strings are accepted HERE, at the edge, and the schema is left
#: saying `boolean` -- the schema is what a correct caller reads, and this is
#: what an incorrect one gets away with. It is a one-way leniency: nothing in
#: the brain ever *writes* these spellings, and `_flag` still refuses anything
#: that is not on one of these two lists, so "confirmed": "maybe" is still an
#: error and not a quiet False.
_TRUE_WORDS = frozenset({"true", "yes", "y", "1"})
_FALSE_WORDS = frozenset({"false", "no", "n", "0"})


def _flag(arguments: Mapping[str, Any], key: str) -> bool:
    """A boolean argument, tolerant of the way this model actually sends one.

    `True`/`False`, `"true"`/`"True"`/`"false"`/`"False"` (and yes/no/1/0),
    and the integers 1 and 0. Absent is False. Anything else is a
    `SchemaError` whose message now says what IS accepted, because the old one
    ("must be true or false") was literally what the model had just sent.
    """
    value = arguments.get(key)
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        word = value.strip().casefold()
        if word in _TRUE_WORDS:
            return True
        if word in _FALSE_WORDS:
            return False
    elif isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise SchemaError(
        f"{key} must be a boolean -- true or false, or the strings \"true\" "
        f'or "false". I got {value!r}.'
    )


def _unknown(arguments: Mapping[str, Any], allowed: Mapping[str, Any]) -> None:
    """`additionalProperties: false`, enforced. See `memory._unknown` and 320.

    Formats from `registry.UNKNOWN_ARGUMENT`: this refusal reaches the model
    from here, from `memory._unknown` and from `ToolRegistry.execute`, and one
    refusal with three wordings is three things for the model to learn.
    """
    message = unknown_arguments(arguments, {"properties": dict(allowed),
                                            "additionalProperties": False})
    if message:
        raise SchemaError(message)


# --------------------------------------------------------------------------
# faces.json
# --------------------------------------------------------------------------


class FeedError(Exception):
    """The feed cannot be read, parsed, or is stale. Becomes a result body."""


def read_feed(path: pathlib.Path, *, stale_s: float, now: float) -> tuple[dict[str, Any], float]:
    """The document and its age, or `FeedError` with the sentence to say.

    The three failures are kept apart the way `console/api.read_faces_feed`
    keeps them apart, because they mean different things to the model: nobody
    is looking (no file), something is wrong (not JSON), and the camera or the
    tick has stopped (stale). None of them is "there is nobody in the room".
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise FeedError(
            "I cannot see anyone: perception has not written a face list "
            "(it may not be running)."
        ) from None
    except OSError as exc:
        raise FeedError(f"I cannot read the face list ({exc.__class__.__name__}).") from None
    try:
        document = json.loads(raw)
    except ValueError:
        raise FeedError("the face list is not readable (malformed).") from None
    if not isinstance(document, Mapping):
        raise FeedError("the face list is not readable (not an object).")
    ts = document.get("ts")
    if not isinstance(ts, (int, float)) or isinstance(ts, bool):
        raise FeedError("the face list carries no timestamp.")
    age = max(0.0, now - float(ts))
    if age > stale_s:
        raise FeedError(
            f"what I can see is {age:.1f} s old and I only trust it for "
            f"{stale_s:.1f} s -- I am not looking at anyone right now."
        )
    return dict(document), age


def attentive_people(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every attentive face that has been assigned to a person, named or not.

    * **attentive** is rules 3's yaw ratio -- median `<= ATTENTION_YAW_MAX`
      (0.35), held to 0.35+0.12 by hysteresis. It is *not* recomputed here:
      `Track.set_attention` already applied it and `faces.json` carries the
      flag, so there is one implementation of the rule and this reads it.
    * **a pid** is required because the pid is the person. A track that has not
      been assigned to an anonymous person yet is not yet somebody to name or
      to bind a voice to.

    `label` is carried through rather than filtered on, because the two
    consumers want opposite halves of it: `enrol_face` wants the people it does
    NOT know (`attentive_unknowns`), and task 32 Part C.1's speaker binder
    wants everyone in frame -- a room with one stranger and one Ryan in it is
    two people, and the binder must refuse it (`brain/turn/binder.py`).
    """
    out: list[dict[str, Any]] = []
    faces = document.get("faces")
    if not isinstance(faces, list):
        return out
    for face in faces:
        if not isinstance(face, Mapping):
            continue
        if not face.get("attentive"):
            continue
        pid = str(face.get("pid") or "").strip()
        if not pid:
            continue
        out.append({"pid": pid, "track_id": face.get("track_id"),
                    "status": face.get("status"),
                    "label": str(face.get("label") or "").strip()})
    return out


def attentive_unknowns(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """`attentive_people` minus the ones the tracker has already resolved.

    **unknown** is "carries no label". A face the tracker has resolved to a
    name is already someone; rules 2's `status` (`identifying` /
    `unknown_stable` / `known`) is a tracker state and an `identifying` face
    with no label is exactly the stranger we mean.
    """
    return [face for face in attentive_people(document) if not face["label"]]


# --------------------------------------------------------------------------
# the provisional row
# --------------------------------------------------------------------------


def read_provisional(store: Any, *, now: float) -> dict[str, dict[str, Any]]:
    """The live pending names, by pid. Expired entries are not returned."""
    try:
        row = store.get("state", PROVISIONAL_STATE_KEY)
    except Exception:  # noqa: BLE001 -- a read that fails is not a pending name
        log.warning("enrolment: %s unreadable", PROVISIONAL_STATE_KEY, exc_info=True)
        return {}
    payload = row.get("json") if isinstance(row, Mapping) else None
    pending = payload.get("pending") if isinstance(payload, Mapping) else None
    if not isinstance(pending, Mapping):
        return {}
    live: dict[str, dict[str, Any]] = {}
    for pid, entry in pending.items():
        if not isinstance(entry, Mapping):
            continue
        expires = entry.get("expires_at")
        if not isinstance(expires, (int, float)) or isinstance(expires, bool):
            continue
        if float(expires) <= now:
            continue
        live[str(pid)] = dict(entry)
    return live


def drop_provisional(store: Any, *, pid: str, session_id: str, now: float) -> bool:
    """Forget one unconfirmed name. True when there was one to forget.

    The row's owner is this module, so the one other caller that has to remove
    an entry -- `RunEngine._confirm_presence_wake`, when the person says the
    name is wrong -- goes through here rather than rewriting the row itself.

    Scoped to the session that wrote it, for the same reason `_propose` is: a
    name another conversation is still waiting on is not this one's to drop.
    """
    pending = read_provisional(store, now=now)
    entry = pending.get(str(pid))
    if not isinstance(entry, Mapping):
        return False
    if str(entry.get("session_id")) != str(session_id):
        return False
    _write_provisional(store, {p: e for p, e in pending.items() if p != str(pid)})
    return True


def read_refusals(store: Any, *, now: float) -> dict[str, dict[str, dict[str, Any]]]:
    """Names refused-once-already, by pid then by squeezed name. Task 33 E.1.3.

    Expired entries are not returned: insisting is something a person does in
    the same conversation, a sentence or two later, not something a stale row
    does for them an hour after they left the room.
    """
    try:
        row = store.get("state", REFUSED_STATE_KEY)
    except Exception:  # noqa: BLE001 -- a read that fails is not a remembered refusal
        log.warning("enrolment: %s unreadable", REFUSED_STATE_KEY, exc_info=True)
        return {}
    payload = row.get("json") if isinstance(row, Mapping) else None
    refused = payload.get("refused") if isinstance(payload, Mapping) else None
    if not isinstance(refused, Mapping):
        return {}
    live: dict[str, dict[str, dict[str, Any]]] = {}
    for pid, names in refused.items():
        if not isinstance(names, Mapping):
            continue
        kept: dict[str, dict[str, Any]] = {}
        for squeezed, entry in names.items():
            if not isinstance(entry, Mapping):
                continue
            expires = entry.get("expires_at")
            if not isinstance(expires, (int, float)) or isinstance(expires, bool):
                continue
            if float(expires) <= now:
                continue
            kept[str(squeezed)] = dict(entry)
        if kept:
            live[str(pid)] = kept
    return live


def _write_refusals(store: Any, refused: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> None:
    store.set(
        "state",
        REFUSED_STATE_KEY,
        {"json": {"version": STATE_VERSION, "at": _now_iso(),
                  "refused": {pid: {name: dict(entry) for name, entry in names.items()}
                              for pid, names in refused.items()},
                  "note": "names refused once because they sound like the robot's "
                          "own; the same person saying one again is taken. NOT "
                          "names, NOT labels, never rendered. Written only by "
                          f"{WRITER}."}},
        writer=WRITER,
    )


def _write_provisional(store: Any, pending: Mapping[str, Mapping[str, Any]]) -> None:
    store.set(
        "state",
        PROVISIONAL_STATE_KEY,
        {"json": {"version": STATE_VERSION, "at": _now_iso(),
                  "pending": {k: dict(v) for k, v in pending.items()},
                  "note": "unconfirmed names heard in conversation; they are NOT "
                          "labels and perception never sees them. Written only by "
                          f"{WRITER}."}},
        writer=WRITER,
    )


# --------------------------------------------------------------------------
# the tool
# --------------------------------------------------------------------------

DESCRIPTION = (
    "Registers the face currently in view under a name. A person you know well by "
    "voice still has no registered face until you call this: faces are registered "
    "only here, and after a wake saying a face is not registered, calling this is "
    "the normal next step and not an exception. If you have their name -- they just "
    "gave it, or you already know them by it -- call it. "
    "Call it with confirmed omitted the moment you have the name: that records "
    "the name as provisional and tells you to say it back to them ('Ryan, is that "
    "right?'). When they agree, on a LATER turn, call it again with the same name "
    "and confirmed=true, and only then is the name kept. Never pass confirmed=true "
    "on the same turn you first heard the name -- a name heard once and not checked "
    "is how a robot ends up calling someone Rich for a year. If nobody is looking "
    "at you, or more than one person is, the tool says so and you should say so too "
    "rather than guess which of them you have just been talking to."
)

PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "description": ("The name they gave, as they gave it. One to "
                            f"{spelled(NAME_WORDS_MAX)} words."),
        },
        "confirmed": {
            "type": "boolean",
            "description": (
                "True only after you said the name back and they agreed, on an "
                "earlier turn than the one you first heard it. A JSON boolean: "
                "true or false, not \"true\" in quotes (the quoted spellings "
                "are accepted, but the bare boolean is what this field is)."
            ),
        },
    },
    "required": ["name"],
    "additionalProperties": False,
}

#: One local file read plus one or two SQLite statements. Below `SLOW_TOOL_S`,
#: so no placeholder and no announcement: the robot is mid-conversation with
#: the person it is naming and a "one moment" there would be absurd.
EXPECTED_S = 0.0
PLACEHOLDER = ""


def write_enrolment(store: Any, *, name: str, pid: str, anon: str,
                    enrolled_by: str = ENROLLED_BY, writer: str = WRITER) -> str:
    """ONE ENTITY PER PERSON. Task 34 Part C, and the reason it is here.

    MODULE LEVEL SINCE TASK 116, so the console's enrolment (`POST
    /api/perception/enroll`, `enrolled_by="console"`) writes through THIS
    function and not a copy of it: a second writer of the same column is how
    one of the two forgets the merge. `enrolled_by` and `writer` are the only
    things that differ between the two callers.

    Migration 0011 rekeys and does not delete, and this tool was half of
    why: it put the label on the `anon:<pid>` row, and perception then
    keyed the same live track `id:<name>` as soon as the gallery matched
    the face -- two rows, both truthfully displaying "Ryan", one of them
    with the bank and the other with the key every name-shaped consumer
    builds. This makes the confirm write BOTH sides of that seam in one
    act, so the pair is never created again.

    **The surviving key is `id:<name>`** (migration 0012's header carries
    the whole argument). It gets the label, the provenance and **the
    pid**, which is what lets `gallery.load_gallery` find the bank: the
    bank stays keyed `anon:<pid>` for ever, because that is perception's
    key and perception never learns the name.

    **The anonymous row is retired, not deleted** -- nothing in this
    system can delete an `entities` row, and it should not be deleted
    anyway: perception writes it every time this person is in frame before
    their face locks. Its `label` is cleared so nothing lists them twice,
    `merged_into` points at the survivor so a consumer holding the old key
    is one `get` from the name, and `face_person_id` is left exactly where
    it is.

    Returns the surviving key. The retirement is best-effort and logged:
    the name is on the right row the instant the first write lands, and a
    person's name must not be lost to a second write that failed.
    """
    key = named_key(name)
    row: dict[str, Any] = {"kind": "person", "label": name,
                           "enrolled_by": enrolled_by}
    if pid:
        row["face_person_id"] = pid
    # THE ACL, HELD TO FROM INSIDE. `acl.py` and `docs/contracts/store.md`:
    # the ceiling is enforced at the socket and this tool is in the brain, so
    # it makes the server's own call itself. A `WriteRefused` here is a bug in
    # this tool, not in the model's arguments -- it is caught by the executor
    # and reported like any other failure rather than raised.
    ENROLMENT.check("set", {"table": "entities", "key": key, "value": row})
    store.set("entities", key, row, writer=writer)
    if not anon or anon == key:
        return key
    tomb = {"kind": "person", "label": None, "merged_into": key}
    try:
        ENROLMENT.check("set", {"table": "entities", "key": anon, "value": tomb})
        store.set("entities", anon, tomb, writer=writer)
    except Exception:  # noqa: BLE001 -- the name is already on the right row
        log.warning("enrolment: %s was not retired into %s", anon, key,
                    exc_info=True)
    return key


def build(config: ToolsConfig) -> list[Tool]:
    """The enrolment family: `enrol_face`."""
    path = faces_path(config)
    stale_s = float(config.enrolment_stale_s)
    ttl_s = float(config.enrolment_provisional_ttl_s)

    def _ledger(ctx: Any, event: str, **fields: Any) -> None:
        try:
            ctx.store.append(
                "ledger",
                {"source": LEDGER_SOURCE,
                 "json": {"event": event, "family": FAMILY, "run_id": ctx.run_id,
                          "session_id": ctx.session_id, "at": _now_iso(), **fields}},
                writer=WRITER,
            )
        except Exception:  # noqa: BLE001 -- accounting must not cost the enrolment
            log.warning("enrolment: ledger row for %s failed", event, exc_info=True)

    def _banked(store: Any, key: str, pid: str = "") -> int:
        """How many prototype rows the store holds for this person.

        Reported, never gated -- see the module header. Reads are unrestricted
        by the ACL (`acl.READ_METHODS`).

        **Task 34 Part C: the bank is keyed on the pid, not on the person's
        surviving entity key.** `persons_store.save` writes every slot under
        `person_entity_key(pid)` -- `anon:<pid>` -- on its 60 s pass and never
        learns the name, so that is where the bank is before the enrolment and
        where it stays after. Both keys are asked for and the answer is the
        larger: `person_key == key` is the shape a row named before this
        change has, and every fixture written against it still counts.
        """
        keys = {k for k in (key, entity_key(pid) if pid else "") if k}
        best = -1
        for candidate in sorted(keys):
            try:
                rows = store.query("face_prototypes",
                                   where={"person_key": candidate}, limit=32)
            except Exception:  # noqa: BLE001 -- a store at schema 10 has no such table
                log.info("enrolment: face_prototypes unreadable (pre-0011 store?)",
                         exc_info=True)
                return -1
            best = max(best, len(rows))
        return best

    # ---- the two halves, both on a worker thread ---------------------------

    def _propose(ctx: Any, name: str, now: float) -> dict[str, Any]:
        try:
            document, age = read_feed(path, stale_s=stale_s, now=now)
        except FeedError as exc:
            return {"ok": False, "error": str(exc), "attentive_unknowns": None}
        candidates = attentive_unknowns(document)
        if len(candidates) != 1:
            # THE WHOLE SAFETY PROPERTY OF THE TOOL (brief B.1): "if there are
            # none or more than one, the tool returns that and the model says so
            # rather than guessing".
            if not candidates:
                error = ("nobody is looking at me who I do not already know, so I "
                         "cannot tell who you mean. Say so, and ask them to look at "
                         "me if you want me to learn their face.")
            else:
                error = (f"{len(candidates)} people I do not know are looking at me, "
                         "so I cannot tell which of them you named. Say so rather "
                         "than guessing.")
            return {"ok": False, "error": error, "attentive_unknowns": len(candidates),
                    "faces_age_s": round(age, 3)}
        pid = candidates[0]["pid"]
        key = entity_key(pid)
        pending = read_provisional(ctx.store, now=now)
        held = pending.get(pid)
        if isinstance(held, Mapping) and str(held.get("session_id")) != str(ctx.session_id):
            # THE CROSS-SESSION RULE, AND WHY IT IS A REFUSAL AND NOT A MERGE.
            #
            # 2026-09-12, tonight: Ryan said "I'm Ryan", the conversation wrote
            # `Ryan` provisionally against pid 450ed9 -- and ninety seconds
            # later the INNER VOICE's own run, on session `reachy-iv`, called
            # this tool and replaced it with `Vg`, the speech-to-text's
            # mishearing of the robot's own wake word. The person in the room
            # had assented to a name and a run they did not start took it away.
            #
            # The inner voice no longer holds this tool (`brain/turn/engine.py`
            # refuses a call the turn was not offered), but that is a config
            # and this is the property: **a provisional belongs to the session
            # that heard it.** Another session may not overwrite it while it is
            # live, whatever it thinks the name is. It expires on its own TTL
            # and the next session is free to propose then.
            #
            # The SAME session proposing a different name DOES overwrite, and
            # must: that is the person correcting the robot ("no, with a Y"),
            # which is the whole reason the row is provisional.
            return {"ok": False, "pid": pid,
                    "error": (f"another conversation is already calling this person "
                              f"{held.get('name')!r} and has not been answered yet; "
                              "I am not overwriting that from here."),
                    "held_by": str(held.get("session_id") or ""),
                    "faces_age_s": round(age, 3)}
        # THE INSISTABLE LIST: THE ROBOT'S OWN NAMES, REFUSED ONCE. Task 33
        # E.1.3. `Rich` and `Reggie` are real given names as well as the way
        # this house's speech-to-text writes "Reachy", so a flat refusal would
        # mean a man called Rich could never be enrolled by voice at all. The
        # first statement is refused with a reason that ASKS HIM TO SAY IT
        # AGAIN; the second is taken -- **on a later turn, said by the person,
        # not by the model calling twice** (the run-id check below, task 35).
        # It costs a real Rich one sentence and costs a mishearing everything,
        # because nobody insists on a mishearing.
        #
        # Here and not in `_name` because the memory is keyed on the PID: two
        # people in one room must not be able to insist on each other's behalf.
        insisted = False
        refusal = reserved_names.refusal_for(name)
        if refusal is not None and not refusal.insistable:
            # Defence in depth, and unreachable through the executor: `_name`
            # refused these before the feed was even read. It is here so that a
            # future caller reaching `_propose` by some other door cannot turn
            # an always-refused word into an insistable one by accident.
            _ledger(ctx, "enrol_face.refused", name=name, pid=pid, entity_key=key,
                    rule=refusal.rule, insistable=False, because=refusal.because,
                    faces_age_s=round(age, 3))
            return {"ok": False, "status": "refused", "name": name, "pid": pid,
                    "rule": refusal.rule, "insistable": False,
                    "error": refusal.message(name), "faces_age_s": round(age, 3)}
        if refusal is not None:
            squeezed = reserved_names.squeeze(name)
            refusals = read_refusals(ctx.store, now=now)
            before = refusals.get(pid, {}).get(squeezed)
            remembered = (isinstance(before, Mapping)
                          and str(before.get("session_id")) == str(ctx.session_id))
            # **A SECOND STATEMENT IS A SECOND TURN, AND THE RUN ID IS WHAT
            # KNOWS THAT.** Task 35.
            #
            # The rule is that a PERSON says the name again. Without this
            # check, the thing that satisfies it is a second CALL, and a model
            # that ignores what it was told can make two calls on one turn --
            # which writes a provisional from ONE human sentence, the exact
            # state this list exists to prevent, reachable by a model that
            # simply does not do as it is told. That is not theoretical: the
            # `anon` enrolment of 2026-09-12 at 20:23:52Z was two calls on one
            # run, and the only thing that stopped a permanent label was
            # `_confirm`'s same-run rule catching the second one.
            #
            # So this is that same rule, applied to the other half of the tool:
            # `_confirm` already says a confirmation must be a later run than
            # the proposal, for the reason the mis-hearing of 2026-09-11 gave
            # it. An insistence must be a later run than the refusal, for the
            # same reason and by the same comparison. Two run ids that are both
            # empty compare equal and are therefore NOT an insistence, which is
            # the safe direction and is also what `_confirm` does.
            #
            # It costs a real Rich nothing he was not already paying: he was
            # always going to say it on his next sentence, which is his next
            # turn, which is a different run.
            insisting = (remembered
                         and str(before.get("run_id")) != str(ctx.run_id))
            if not insisting:
                if not remembered:
                    # The FIRST statement. The row is written once and not
                    # refreshed by a repeat, so the 600 s runs from the refusal
                    # the person was actually told about and a model calling in
                    # a loop cannot keep its own refusal alive.
                    for_pid = dict(refusals.get(pid, {}))
                    for_pid[squeezed] = {
                        "name": name,
                        "pid": pid,
                        "session_id": ctx.session_id,
                        "run_id": ctx.run_id,
                        "rule": refusal.rule,
                        "at": _now_iso(),
                        "expires_at": now + ttl_s,
                    }
                    _write_refusals(ctx.store, {**refusals, pid: for_pid})
                error = refusal.message(name)
                if remembered:
                    # The same turn, asked twice. Not a second reason -- the
                    # same reason, with the part the caller has got wrong said
                    # plainly, because a model that has just been told "say it
                    # again and I will take it" will otherwise read this
                    # refusal as the rule having failed.
                    error += (" You have already asked once on this turn. It is "
                              "the PERSON saying it again that takes it, on a "
                              "later turn -- not this call being repeated.")
                _ledger(ctx, "enrol_face.refused", name=name, pid=pid,
                        entity_key=key, rule=refusal.rule, insistable=True,
                        because=refusal.because, faces_age_s=round(age, 3),
                        **({"same_run": True} if remembered else {}))
                return {"ok": False, "status": "refused", "name": name, "pid": pid,
                        "rule": refusal.rule, "insistable": True,
                        "error": error,
                        **({"same_run": True} if remembered else {}),
                        "faces_age_s": round(age, 3)}
            # They said it again, on a later turn. It is theirs. The remembered
            # refusal has done its work and is dropped, so a LATER mis-hearing
            # in the same conversation is refused on its own merits rather than
            # waved through by this one.
            insisted = True
            remaining_names = {n: e for n, e in refusals.get(pid, {}).items()
                               if n != squeezed}
            kept = {p: dict(n) for p, n in refusals.items() if p != pid}
            if remaining_names:
                kept[pid] = remaining_names
            _write_refusals(ctx.store, kept)
        pending[pid] = {
            "name": name,
            "pid": pid,
            "entity_key": key,
            "session_id": ctx.session_id,
            "run_id": ctx.run_id,
            "at": _now_iso(),
            "expires_at": now + ttl_s,
            "insisted": insisted,
        }
        _write_provisional(ctx.store, pending)
        banked = _banked(ctx.store, key, pid)
        # TWO ROWS A READER CAN TELL APART: `enrol_face.refused` above is the
        # first statement, this one is the second. `insisted: true` and the
        # rule that was overridden say which of the two this was, so nobody
        # reading the ledger later has to infer from timing that a name which
        # sounds like the robot's own got in.
        _ledger(ctx, "enrol_face.provisional", name=name, pid=pid, entity_key=key,
                banked_prototypes=banked, faces_age_s=round(age, 3),
                insisted=insisted,
                **({"rule": refusal.rule, "accepted_on": "insistence"}
                   if insisted and refusal is not None else {}))
        return {
            "ok": True,
            "status": "provisional",
            "name": name,
            "renders_as": provisional_label(name),
            "pid": pid,
            "banked_prototypes": banked,
            "faces_age_s": round(age, 3),
            "insisted": insisted,
            "note": (f"I have {name} written down as a guess, not a name. Say it back "
                     "to them now and ask if that is right; when they say yes, on your "
                     "next turn, call this again with confirmed=true. If they never "
                     "confirm it, it is dropped and nothing was learned."),
        }

    def _merge(ctx: Any, *, name: str, pid: str, anon: str) -> str:
        """The conversation's enrolment: `write_enrolment` as `conversation`."""
        return write_enrolment(ctx.store, name=name, pid=pid, anon=anon)

    def _confirm(ctx: Any, name: str, now: float) -> dict[str, Any]:
        pending = read_provisional(ctx.store, now=now)
        # "dropped if not confirmed within the session" (B.2): a pending name
        # from an earlier conversation is not evidence about this one, whatever
        # its clock says. And when two people have been proposed under the SAME
        # name in one session -- two strangers, two single-person moments, both
        # called Ryan -- the confirmation belongs to the one proposed LAST,
        # which is the one the model just said back. `expires_at` orders them
        # because it is `proposed_at + ttl` and the ttl does not change.
        candidates = [e for e in pending.values()
                      if str(e.get("name", "")).casefold() == name.casefold()
                      and str(e.get("session_id")) == str(ctx.session_id)]
        candidates.sort(key=lambda e: float(e.get("expires_at") or 0.0), reverse=True)
        match = candidates[0] if candidates else None
        if match is None:
            return {"ok": False, "error": (
                f"I have no unconfirmed name {name!r} from this conversation to "
                "confirm. Ask their name and call this without confirmed first.")}
        if str(match.get("run_id")) == str(ctx.run_id):
            # THE MIS-HEARD-NAME RULE, ENFORCED RATHER THAN ASKED FOR. "Rich"
            # for "Reachy", 2026-09-11: one utterance, one run. The confirmation
            # has to be a SECOND turn or it is not a confirmation at all, and
            # the run id is the only thing here that knows which turn it is.
            return {"ok": False, "error": (
                "I only heard that name a moment ago, on this same turn. Say it back "
                "to them and confirm it on your next turn, not this one.")}
        pid = str(match.get("pid") or "")
        anon = str(match.get("entity_key") or entity_key(pid))
        key = _merge(ctx, name=name, pid=pid, anon=anon)
        remaining = {p: e for p, e in pending.items() if p != pid}
        _write_provisional(ctx.store, remaining)
        banked = _banked(ctx.store, key, pid)
        retired = anon if anon != key else None
        _ledger(ctx, "enrol_face.confirmed", name=name, pid=pid, entity_key=key,
                merged_from=retired,
                banked_prototypes=banked, enrolled_by=ENROLLED_BY)
        return {
            "ok": True,
            "status": "enrolled",
            "name": name,
            "pid": pid,
            "entity_key": key,
            "merged_from": retired,
            "enrolled_by": ENROLLED_BY,
            "banked_prototypes": banked,
            "note": (f"{name} is kept. I will know that face from now on; it reaches my "
                     "eyes on their next gallery pass, within a minute."),
        }

    async def enrol_face(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        if ctx.store is None:
            return {"ok": False, "error": "I cannot learn a face right now (no store)."}
        try:
            _unknown(arguments, PARAMETERS["properties"])
            name = _name(arguments)
            confirmed = _flag(arguments, "confirmed")
        except RefusedName as exc:
            # BEFORE ANY ROW IS TOUCHED. No feed read, no provisional, no
            # entity -- the only thing this call leaves behind is the ledger
            # row saying it was asked and refused, which is the record the
            # 20:23:52Z call never had.
            _ledger(ctx, "enrol_face.refused", name=exc.name,
                    rule=exc.refusal.rule, insistable=False,
                    because=exc.refusal.because, confirmed=bool(
                        arguments.get("confirmed")))
            return {"ok": False, "status": "refused", "name": exc.name,
                    "rule": exc.refusal.rule, "insistable": False,
                    "error": str(exc)}
        except SchemaError as exc:
            return {"ok": False, "error": str(exc)}
        now = time.time()
        work = _confirm if confirmed else _propose
        try:
            return await asyncio.to_thread(work, ctx, name, now)
        except Exception as exc:  # noqa: BLE001 -- a refused write is a fact, not a raise
            log.warning("enrol_face failed (confirmed=%s)", confirmed, exc_info=True)
            return {"ok": False,
                    "error": f"I could not write that down: {type(exc).__name__}: {exc}"}

    return [
        Tool(
            name="enrol_face",
            description=DESCRIPTION,
            parameters=PARAMETERS,
            executor=enrol_face,
            family=FAMILY,
            expected_s=EXPECTED_S,
            placeholder=PLACEHOLDER,
            read_only=False,
        )
    ]


__all__ = [
    "ANON_KEY_PREFIX",
    "ID_KEY_PREFIX",
    "named_key",
    "drop_provisional",
    "ENROLLED_BY",
    "FACES_STALE_S",
    "FAMILY",
    "NAME_RE",
    "PROVISIONAL_PREFIX",
    "PROVISIONAL_STATE_KEY",
    "PROVISIONAL_TTL_S",
    "REFUSED_STATE_KEY",
    "FeedError",
    "RefusedName",
    "SchemaError",
    "read_refusals",
    "reserved_names",
    "attentive_people",
    "attentive_unknowns",
    "build",
    "default_faces_path",
    "entity_key",
    "faces_path",
    "write_enrolment",
    "provisional_label",
    "read_feed",
    "read_provisional",
]
