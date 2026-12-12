"""Becoming's digest: the nine fields, field by field, and nothing else.

BRIEF 471 added the ninth, `subjects` (the interest engine's source).

`docs/rules/mind-faculties.md` s4.3 (`DIGEST_SCHEMA`, `becoming.py:236-245`,
present at import 2026-06-10): "The model returns bare JSON with exactly these
keys." This module is that schema as a type, plus the two things every consumer
of it needs and nobody should write twice: the coercion from whatever the model
returned into those keys, and the bridge from the nightly pool's context object
to the payload.

Three names, and the difference matters
---------------------------------------

* `mind.nightly.Digest` (task 18 Part A) is the **context**: the target date,
  the gateway handle, the tier and priority of this faculty's calls, the
  upstream outcomes, the gaps. Its `data` attribute is the digest payload.
* `mind.digest.Digest` (here) is the **payload**: the eight fields of s4.3
  plus the date they describe. It is what "the digest" means in the rules.
* `Digest.of(store, ctx, target_date)` is the bridge. Every faculty starts
  with it, and it is why a faculty works both inside the pool (the context
  carries the digest) and on its own (the context is empty or None and the
  payload is read back from `state.mind.becoming`).

`of()` reading the store when the context is empty is not a fallback bolted
on: it is what RRRobot does, and discrepancy D14 records it -- "the digest is
consumed by people.py outside becoming's argument passing: people.py re-reads
`state/becoming.json` itself (`people.py:312-325`), as does episodic
(`episodic.py:543`). The 'in-memory digest passed to integrators'
(`becoming.py:1027`) is only true for the five prompt integrators." The port
passes the digest to all of them **and** keeps the read, because a faculty
resumed on its own the next night has no context to be passed.

The date is on the payload
--------------------------

`Digest.date` is the target date as `YYYY-MM-DD`, and every consumer grounds
its "today" on it. That is the whole of extraction bug 1 (D2 and D3): "at
03:15 every visitor from the digested day is 'not seen today' and their
familiarity decays instead of growing". A payload without a date is not a
digest; `of()` refuses to build one from a state row whose `date` is not the
target date, exactly as the re-run guard does (s4.4).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date as _date
from typing import Any

from .common import StoreLike, as_float, read_state, truncate

#: The `state` row becoming writes and every consumer reads back.
#: `docs/contracts/store.md`, "`state` rows the mind writes": every mind row is
#: keyed `mind.` plus its name. `state/becoming.json` (`becoming.py:291-294`).
BECOMING_STATE = "mind.becoming"


@dataclass(frozen=True)
class Field:
    """One row of s4.3's table, carried as data so a test can assert it."""

    name: str
    type: str
    meaning: str
    consumed_by: tuple[str, ...]


#: s4.3, `becoming.py:236-245`. The order is the schema's own. `consumed_by`
#: is the rules' "Consumed by" column verbatim, so a reader can see from here
#: which faculty loses what when a field comes back empty.
FIELDS: tuple[Field, ...] = (
    Field(
        "day_summary",
        "string, a plain sentence or two",
        "what happened today",
        ("mood", "curiosity", "goals", "interests", "intents", "people", "episodic"),
    ),
    Field(
        "events",
        "list of strings",
        "a real thing that happened",
        ("curiosity", "goals", "interests", "intents", "people", "episodic"),
    ),
    Field(
        "people",
        "list of {name, note}",
        "who and what was noticed or shared",
        ("people", "episodic", "rituals"),
    ),
    Field(
        "emotional_texture",
        "short phrase",
        "the day's overall feel",
        ("mood", "episodic"),
    ),
    Field(
        "themes",
        "list of strings",
        "what was engaged with",
        ("mood", "goals", "interests"),
    ),
    Field(
        "reactions",
        "list of strings",
        "like/dislike/verdict with target named",
        ("curiosity", "interests", "episodic"),
    ),
    Field(
        "questions",
        "list of strings",
        "something unexplained",
        ("curiosity",),
    ),
    Field(
        "intentions",
        "list of strings",
        "bearing on what is being worked toward",
        ("goals",),
    ),
    #: BRIEF 471 (2): `themes` came back as sentences about the robot ("The
    #: robot's struggle to trust its own perception ..."), and 4 of 4 failed
    #: 450's carried-by-his-turns test (results 462 B). The interest engine's
    #: theme source is this field instead: short noun phrases for the things
    #: in the world that came up in HIS turns. The sentence themes stay for
    #: mood and goals.
    Field(
        "subjects",
        "list of short noun phrases",
        "the things in the world that came up in his turns",
        ("interests",),
    ),
)

#: The eight keys, in schema order. "exactly these keys" (s4.3).
SCHEMA_KEYS: tuple[str, ...] = tuple(f.name for f in FIELDS)

#: The three string fields; everything else is a list.
_STRING_KEYS = frozenset({"day_summary", "emotional_texture"})
_PEOPLE_KEY = "people"

#: `becoming.py:250-275`, the prompt rules that shape the fields. Carried as
#: data because becoming renders them into the prompt and a test asserts the
#: prompt still carries all six.
PROMPT_RULES: tuple[str, ...] = (
    "Use only today's record.",
    "Yesterday, the roster and the story are context, not today's events.",
    "Never infer a visitor: if presence does not show them, they were not here.",
    "Prefer empty lists on a quiet day.",
    "Always surface an identity or self resolution as its own `events` item.",
    "Always surface news about a person or work named in goals or threads as"
    " its own `events` item.",
    # Task 20 Part A.2. Without this the model reads a day of cancelled replies
    # as the person repeating themselves -- which is exactly what task 18's
    # first digest did on 2026-09-06 (results 18, F.8.3).
    "A reply marked `[not spoken: ...]` or `[cut off: ...]` was never heard, or"
    " was heard only in part; an unmarked reply was spoken in full. Repetition"
    " in the record may be the robot's own replies being cut off and retried,"
    " not the person repeating themselves.",
    # BRIEF 957: its own reply is something it SAID. Reply t61682 (12-11)
    # told of a diary and a dream "last night"; nothing of the kind happened.
    "A reply of the robot's is something it said, not a record of what"
    " happened: a dream, a diary, a memory or something it did that a reply"
    " tells of is not an event of the day unless another row shows it.",
    # BRIEF 471 (2): the interest engine's source. The themes came back as
    # sentences about the robot and none was carried by his turns (results 462 B).
    #: BRIEF 613: "one to four words" was a bound nothing kept.
    "`subjects` lists short noun phrases of a few words, for the things in"
    " the world that came up in the person's own turns today (a record, a bin,"
    " his meeting, a game); never the robot's own workings, memory, search or"
    " perception. `themes` stays what the day was about, in sentences.",
)

#: `becoming.py:236-245`: the model returns **bare JSON**. Caps are the port's
#: own guard against a model that answers with a transcript, and are generous
#: enough that no honest digest is trimmed (a busy day ran ~10 events, s6).
MAX_LIST_ITEMS = 40
MAX_ITEM_CHARS = 600
MAX_SUMMARY_CHARS = 2000
MAX_NAME_CHARS = 80
#: BRIEF 974: above a person's note's guard (`cited`: 2 x 240), so a note
#: kept whole is not hard-cut here.
MAX_NOTE_CHARS = 600


@dataclass
class Digest:
    """The eight fields of s4.3, plus the date they describe.

    Constructed three ways: `from_payload` (a state row), `coerce` (what the
    model returned), and `of` (the pool's context, or the store behind it).
    """

    #: `YYYY-MM-DD`, the target date. Never `date.today()` (D2, D3).
    date: str
    day_summary: str = ""
    events: list[str] = field(default_factory=list)
    people: list[dict[str, str]] = field(default_factory=list)
    emotional_texture: str = ""
    themes: list[str] = field(default_factory=list)
    reactions: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    intentions: list[str] = field(default_factory=list)
    #: BRIEF 471 (2): see `FIELDS`.
    subjects: list[str] = field(default_factory=list)
    #: BRIEF 952: each stood claim `{field, text, cites}` (a person's with
    #: `name`), its cites the row tokens it rests on (`t123`, `m45`); and the
    #: day's overheard talk, its own short section, never one of the fields
    #: above. Outside `SCHEMA_KEYS`: the faculties read the fields.
    claims: list[dict[str, Any]] = field(default_factory=list)
    overheard: list[dict[str, Any]] = field(default_factory=list)
    #: Epoch seconds of the comprehension that produced it, when known.
    generated_at: float | None = None
    #: s4.3's port note for task 18: becoming's voice reads `prompts/SOUL.md`
    #: and `prompts/IDENTITY.md`, which are placeholders until Ryan's real
    #: files land. When they are, this says so and the outcome carries it, so
    #: the results can report a digest written against the placeholder rather
    #: than pretend it had a persona.
    persona: str = ""

    # -- construction ------------------------------------------------------

    @classmethod
    def coerce(cls, raw: Any, *, date: str, generated_at: float | None = None,
               persona: str = "") -> Digest:
        """What the model returned, reduced to exactly the eight keys.

        Unknown keys are dropped, a missing key is its empty value, a string
        where a list belongs becomes a one-item list, and `people` is coerced
        to `{name, note}` rows. Nothing raises: a malformed field costs that
        field, never the digest (s4.4, "an integrator that raises is logged
        and skipped; the others run" -- the same principle one level up).
        """
        payload = raw if isinstance(raw, Mapping) else {}
        out = cls(date=str(date), generated_at=generated_at, persona=persona)
        for key in SCHEMA_KEYS:
            value = payload.get(key)
            if key in _STRING_KEYS:
                setattr(out, key, truncate(_as_text(value), MAX_SUMMARY_CHARS))
            elif key == _PEOPLE_KEY:
                out.people = _as_people(value)
            else:
                setattr(out, key, _as_list(value))
        out.claims = _as_cited(payload.get("claims"))
        out.overheard = _as_cited(payload.get("overheard"))
        return out

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any] | None, *,
                     date: str | None = None) -> Digest:
        """A `state.mind.becoming` row (or its `digest` sub-object) as a Digest."""
        row = payload if isinstance(payload, Mapping) else {}
        inner = row.get("digest")
        body = inner if isinstance(inner, Mapping) else row
        return cls.coerce(
            body,
            date=str(date or row.get("date") or body.get("date") or ""),
            generated_at=_as_epoch(row.get("generated_at")),
            persona=str(row.get("persona") or body.get("persona") or ""),
        )

    @classmethod
    def of(cls, store: StoreLike | None, ctx: Any, target_date: _date | str) -> Digest:
        """The bridge every faculty starts with. Never raises.

        Order: the context's payload if it has one, else the `state` row if it
        is *for this target date*, else an empty digest stamped with the date.
        A row for another date is not a digest for this one -- s4.4's re-run
        guard turns on exactly that comparison, and D14 is why the read exists
        at all.
        """
        day = target_date.isoformat() if isinstance(target_date, _date) else str(target_date)
        data = getattr(ctx, "data", None)
        if isinstance(ctx, Mapping):
            data = ctx
        if isinstance(data, Mapping) and data:
            return cls.from_payload(data, date=day)
        if store is not None:
            row = read_state(store, BECOMING_STATE)
            if isinstance(row, Mapping) and str(row.get("date") or "") == day:
                return cls.from_payload(row, date=day)
        return cls(date=day)

    @classmethod
    def newest(cls, store: StoreLike | None) -> Digest | None:
        """The stored digest WHATEVER ITS DATE, or None if none was ever written.

        **TASK 238, AND RYAN'S WORD IS THE WHOLE SPECIFICATION.** RYAN-DECISIONS
        96, verbatim: *"the last successful is fine, no matter how old. I might
        go on vacation for a week, that doesn't mean what's there is wrong."*

        `of` refuses a row for another date and returns an EMPTY digest, which
        is right for the seven nightly legs that call it -- each is integrating
        ONE target date and a row for another day is not that day's digest
        (s4.4's re-run guard turns on exactly that comparison). It is wrong for
        a reader asking "what does the robot know of him", which is the
        briefing's interest frame: on any morning whose nightly failed, 223's
        frame lost its richest surface in silence and filled from the people
        record alone. Measured over 2026-10-17 to 19 in results 223 section 7,
        and the cause was a leg that could never be retried, which task 232 has
        since fixed -- but a nightly that fails is always possible and his
        ruling does not depend on the retry.

        **A SEPARATE ENTRY POINT, NOT A LOOSENED GUARD**, because the two
        questions are different and both are live. The guard stays exactly as
        it is for the legs; this is for the readers that want the newest thing
        there is. The caller gets the digest's own `date` on it and is expected
        to carry it where it renders, so neither the model nor a reader has to
        assume the day.

        NO AGE LIMIT, deliberately. A week old is his own example of a digest
        that is still right.
        """
        if store is None:
            return None
        try:
            row = read_state(store, BECOMING_STATE)
        except Exception:  # noqa: BLE001 - a read never stops the briefing
            return None
        if not isinstance(row, Mapping):
            return None
        day = str(row.get("date") or "")
        if not day:
            #: A row with no date is not a digest anybody can place in time, and
            #: the frame's whole job here is to say how old the day is. Absent
            #: rather than guessed.
            return None
        return cls.from_payload(row, date=day)

    # -- reading -----------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        """One schema field by name; `default` for anything else."""
        return getattr(self, key) if key in SCHEMA_KEYS else default

    @property
    def empty(self) -> bool:
        """s4.4: "else if the saved digest is a non-empty dict".

        A digest with no `day_summary` and no `events` is not one a consumer
        can integrate; episodic states the strict form of the same rule
        ("returns 0 without writing if the digest has no `day_summary`",
        `episodic.py:541-549`).
        """
        return not any(self.get(key) for key in SCHEMA_KEYS)

    @property
    def names(self) -> list[str]:
        """The `people` field's names, in order, deduplicated."""
        out: list[str] = []
        for row in self.people:
            name = str(row.get("name") or "").strip()
            if name and name not in out:
                out.append(name)
        return out

    def note_for(self, name: str) -> str:
        """That person's `note`, or "" -- what the people curator is handed."""
        target = str(name or "").strip().lower()
        for row in self.people:
            if str(row.get("name") or "").strip().lower() == target:
                return str(row.get("note") or "")
        return ""

    # -- writing -----------------------------------------------------------

    def to_payload(self) -> dict[str, Any]:
        """The eight keys as a plain dict: what the `state` row's `digest` is.
        BRIEF 952: with the claims and the overheard section beside them."""
        out = {key: _copy(self.get(key)) for key in SCHEMA_KEYS}
        out["claims"] = [dict(c) for c in self.claims]
        out["overheard"] = [dict(o) for o in self.overheard]
        return out

    def to_state(self, *, integrated: Mapping[str, Any] | None = None,
                 gaps: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """The whole `state.mind.becoming` row.

        `{date, generated_at, digest, integrated: {faculty: iso}}`
        (`becoming.py:291-294,976`), plus `persona` and `gaps`, which are the
        port's: the first says the voice ran against a placeholder, the second
        is D1's "record the gap" made durable so the next night can read it.
        """
        return {
            "version": 1,
            "date": self.date,
            "generated_at": self.generated_at,
            "digest": self.to_payload(),
            "integrated": dict(integrated or {}),
            "gaps": dict(gaps or {}),
            "persona": self.persona,
        }


# ------------------------------------------------------------------ helpers


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return " ".join(str(item).strip() for item in value if str(item).strip())
    return "" if value is None else str(value).strip()


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [truncate(text, MAX_ITEM_CHARS)] if text else []
    if isinstance(value, Mapping):
        value = list(value.values())
    if not isinstance(value, Sequence):
        return [truncate(str(value), MAX_ITEM_CHARS)]
    out: list[str] = []
    for item in value:
        text = _as_text(item) if not isinstance(item, Mapping) else _as_text(
            item.get("text") or item.get("event") or ""
        )
        if text:
            out.append(truncate(text, MAX_ITEM_CHARS))
        if len(out) >= MAX_LIST_ITEMS:
            break
    return out


def _as_people(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes):
        return []
    out: list[dict[str, str]] = []
    for item in value:
        if isinstance(item, Mapping):
            name = _as_text(item.get("name"))
            note = _as_text(item.get("note"))
        else:
            name, note = _as_text(item), ""
        if not name:
            continue
        out.append({
            "name": truncate(name, MAX_NAME_CHARS),
            "note": truncate(note, MAX_NOTE_CHARS),
        })
        if len(out) >= MAX_LIST_ITEMS:
            break
    return out


def _as_cited(value: Any) -> list[dict[str, Any]]:
    """BRIEF 952: items as checked (`mind.cited`), each with its cites (data,
    unchecked: an item with none is kept)."""
    out: list[dict[str, Any]] = []
    for item in value if isinstance(value, list) else ():
        if isinstance(item, Mapping) and _as_text(item.get("text")):
            row = {k: item[k] for k in ("field", "name", "text") if item.get(k)}
            row["cites"] = [str(c) for c in item.get("cites") or ()]
            out.append(row)
        if len(out) >= MAX_LIST_ITEMS * 2:
            break
    return out


def _as_epoch(value: Any) -> float | None:
    if value is None:
        return None
    number = as_float(value, float("nan"))
    return None if number != number else number


def _copy(value: Any) -> Any:
    if isinstance(value, list):
        return [dict(v) if isinstance(v, dict) else v for v in value]
    return value


__all__ = [
    "BECOMING_STATE",
    "FIELDS",
    "MAX_ITEM_CHARS",
    "MAX_LIST_ITEMS",
    "PROMPT_RULES",
    "SCHEMA_KEYS",
    "Digest",
    "Field",
]
