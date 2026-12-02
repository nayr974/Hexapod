"""`SELF.md` and `ROOM.md`: rendered views, written and never read back.

`docs/contracts/store.md`, Scope: "The markdown surfaces the model reads
(`SELF.md`, `STORY.md`, `ROOM.md`, `memory/*.md`) are rendered views written
by the brain from these tables. **They are never read back as sources of
truth.**" Rule 4: "Rendered markdown views are regenerated on a timer and on
the writes that change them; a render failure is logged and never blocks a
write."

This module is the "on the writes that change them" half. It registers one
hook through `Store.register_view_hook` -- the attachment point task 08 Part A
left for exactly this -- scoped to the two tables the two files are made of:
`state` and `entities`. The timer half belongs to the scheduler (Part E) and
is the same `render_all` call.

The one rule that matters
-------------------------

The files are an *export*. The prompt is built from the rows, by
`brain/context/blocks.py`, on the same data in the same turn; these files are
for a person with a text editor, for `scp`, for a diff after a night of
nightly jobs, and for the day a mind process wants to read the robot's state
without opening the database. Nothing in `brain/` opens them. There is a test
that asserts it (`test_nothing_reads_the_rendered_views`), because the failure
mode is silent and slow: a reader appears, the file goes stale by one hook
failure, and the robot is answering from a surface the store no longer agrees
with. Two sources of truth is one too many.

Where they go
-------------

The state directory, beside `hexapod.db`, never the repo -- `BRAIN_VIEWS_DIR`
overrides it. A rendered view checked into git is a rendered view somebody
edits.

The file is not the block
-------------------------

`ROOM.md` and the `## Room model (live)` block come from the same rows through
the same renderers, but they are not the same text and are not meant to be.
The block is budgeted to about a hundred tokens and withholds the roster when
the camera is dark, because it rides a prompt. The file has no budget and
shows the stale roster *under* its staleness, because a person reading it is
debugging perception and the ghost roster is the evidence.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import datetime as _dt
import logging
import os
import pathlib
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any

from mind.people import (
    NOT_HIS_STATEMENT_FIELD,
    NOT_HIS_STATEMENT_MARK,
    THOUGHT_MARK,
    THOUGHTS_FIELD,
)

from mind import route as _route

from ..row_keys import ROOM_CAMERA_OK, ROOM_UNKNOWNS
from .blocks import (
    INTEGRATION_PREFIX,
    ROOM_FRESH_S,
    SELF_EXTRA_KEYS,
    SELF_LINES,
    ago,
    as_epoch,
    render_room,
    render_self,
)

_LOG = logging.getLogger(__name__)

SELF_FILENAME = "SELF.md"
ROOM_FILENAME = "ROOM.md"

#: The mind's own rendered views (task 18 Part B). One file per faculty whose
#: state row is a page a person would read: the night's digest, the people, the
#: beats, the story, the standing intentions. `docs/rules/mind-faculties.md`
#: names four of them in RRRobot's own words -- `RITUALS.md` (s5),
#: `STORY.md` (s6), `INTENTIONS.md` (s8) -- and `STORY.md` is in the store
#: contract's Scope list beside `SELF.md` and `ROOM.md`. `BECOMING.md` and
#: `PEOPLE.md` are the port's: RRRobot kept the first as `state/becoming.json`
#: and the second as `people.py show`, and both are exactly the kind of thing
#: the Scope rule is for -- "for a person with a text editor, for `scp`, for a
#: diff after a night of nightly jobs".
#:
#: They obey the module's one rule the same way `SELF.md` does: written, never
#: read back. The state row is the source of truth, `mind/` reads the row, and
#: `test_nothing_reads_the_rendered_views` holds the line.
BECOMING_FILENAME = "BECOMING.md"
PEOPLE_FILENAME = "PEOPLE.md"
RITUALS_FILENAME = "RITUALS.md"
STORY_FILENAME = "STORY.md"
INTENTIONS_FILENAME = "INTENTIONS.md"

#: `(filename, state key, renderer name)` for the five. The renderer takes the
#: row's `json` payload -- a plain dict -- so this module never imports `mind`:
#: the brain renders what the store holds, and an engine that has not run yet
#: renders as "no row yet" rather than as an import error.
MIND_VIEWS: tuple[tuple[str, str, str], ...] = (
    (BECOMING_FILENAME, "mind.becoming", "becoming"),
    (PEOPLE_FILENAME, "mind.people", "people"),
    (RITUALS_FILENAME, "mind.rituals", "rituals"),
    (STORY_FILENAME, "mind.episodic", "story"),
    (INTENTIONS_FILENAME, "mind.intentions", "intentions"),
)

#: The tables whose writes can change either file. `register` scopes the hook
#: to these, so a `turns` append -- the hottest write on the box -- does not
#: re-render two markdown files on the turn's own critical path.
VIEW_TABLES = ("state", "entities")

#: The header every rendered view carries. It is addressed to the person who
#: found the file, because that person is the only reader it has.
BANNER = (
    "<!-- Rendered by the brain from the store. Never read back: edits here "
    "are overwritten on the next matching write. The source of truth is "
    "hexapod.db. -->"
)


def default_views_dir(store_path: str | os.PathLike[str] | None) -> pathlib.Path | None:
    """`views/` beside the store file, or None when there is no store."""
    if store_path is None:
        return None
    return pathlib.Path(store_path).expanduser().parent / "views"


def _atomic_write(path: pathlib.Path, text: str) -> None:
    """Write via a temp file in the same directory, then rename.

    A reader is not supposed to exist, but `scp` and a person's editor both
    are, and half a file is worse than a stale one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def render_room_view(room: Mapping[str, Any] | None,
                     entities: Sequence[Mapping[str, Any]], *, now: float,
                     provisional: Mapping[str, str] = MappingProxyType({})) -> str:
    """`ROOM.md`: the whole roster, and the staleness above it.

    Unlike the prompt block this never withholds. The blind rule exists so a
    ghost roster cannot reach the *model*; a person reading this file wants to
    see the ghost and how old it is.

    **`provisional` is not optional decoration and the default is a trap the
    2026-09-12 walk-in fell into.** The `As the prompt sees it` fence below
    calls `render_room`, and it used to call it with no `provisional` -- so
    with a live unexpired provisional name for `anon:450ed9` this file said
    *"One person not yet introduced is here."* while the model was being shown
    *"Probably Vg is here."* The file is the artefact a person reads to find
    out what the model saw, and for the whole life of task 32 Part C.2 it has
    been reporting the one line that block exists to produce as absent. It is
    the view that was broken, not the block.
    """
    stamp = _dt.datetime.fromtimestamp(now, _dt.UTC).isoformat(timespec="milliseconds")
    out = [BANNER, "", "# Room", "", f"Rendered {stamp}.", ""]
    if not isinstance(room, Mapping):
        out += ["No `state.room_now` row has been written yet.", ""]
    else:
        seen = as_epoch(room.get("ts"))
        age = None if seen is None else max(0.0, now - seen)
        fresh = age is not None and age <= ROOM_FRESH_S and bool(room.get(ROOM_CAMERA_OK))
        out += [
            f"- observed: {room.get('ts')} ({ago(age)})",
            f"- camera_ok: {bool(room.get(ROOM_CAMERA_OK))}",
            f"- people: {room.get('people')}, unknowns: {room.get(ROOM_UNKNOWNS)}",
            f"- fresh for the prompt: {'yes' if fresh else 'no'} "
            f"(window {int(ROOM_FRESH_S)} s)",
            "",
        ]
    out += ["## Entities", ""]
    if not entities:
        out.append("None.")
    for entity in entities:
        seen = as_epoch(entity.get("last_seen"))
        out.append(
            f"- `{entity.get('key')}` {entity.get('label') or ''} "
            f"({entity.get('kind') or 'unknown'}) "
            f"pose=({entity.get('x')}, {entity.get('y')}, {entity.get('z')}, "
            f"yaw={entity.get('yaw')}, frame={entity.get('frame')}) "
            f"seen={entity.get('last_seen')} "
            f"({ago(None if seen is None else max(0.0, now - seen))}) "
            f"confidence={entity.get('confidence')} source={entity.get('source')}"
        )
    out += ["", "## As the prompt sees it", "",
            "```", render_room(room, entities, now=now, provisional=provisional),
            "```", ""]
    return "\n".join(out)


def render_self_view(state: Mapping[str, Any], *, now: float) -> str:
    """`SELF.md`: every row the Self block reads, and every integration.

    That is the keys `SELF_LINES` names -- the `mind.*` rows task 14 Part A's
    engines write, the `self.*` placeholders they have not replaced yet, and
    `state.rest` -- each printed whole, followed by the block as the prompt
    sees it. A row that is `_unset_` here and a line that is missing from the
    block below it are the same fact seen twice, which is the file's whole use:
    it says *which* row is empty, and the block cannot.

    Task 12 Part D: the `integration.*` rows are listed whole -- `reachable`,
    `since`, `last_error`, `detail` -- and not only the one sentence the prompt
    block prints. The block is budgeted and speaks to the model; this file is
    for the person debugging why the lights did not come on, and the
    `last_error` is the thing they came for.
    """
    stamp = _dt.datetime.fromtimestamp(now, _dt.UTC).isoformat(timespec="milliseconds")
    out = [BANNER, "", "# Self", "", f"Rendered {stamp}.", ""]
    keys = [k for k, _ in SELF_LINES]
    keys += sorted(k for k in state
                   if k.startswith(INTEGRATION_PREFIX) and k not in set(keys))
    labels = dict(SELF_LINES)
    for key in keys:
        value = state.get(key)
        name = labels.get(key) or key.split(".")[-1]
        out.append(f"- **{name}** (`state.{key}`): "
                   + ("_unset_" if value is None else f"`{value!r}`"))
    out += ["", "## As the prompt sees it", "",
            "```", render_self(state, now=now), "```", ""]
    return "\n".join(out)


# -- the mind's views (task 18 Part B) --------------------------------------


def _head(title: str, now: float) -> list[str]:
    stamp = _dt.datetime.fromtimestamp(now, _dt.UTC).isoformat(timespec="milliseconds")
    return [BANNER, "", f"# {title}", "", f"Rendered {stamp}.", ""]


def _empty(title: str, key: str, now: float) -> str:
    return "\n".join([*_head(title, now),
                      f"No `state.{key}` row has been written yet.", ""])


def render_becoming_view(row: Mapping[str, Any] | None, *, now: float) -> str:
    """`BECOMING.md`: the night's digest, field by field, and what consumed it.

    The eight fields are `docs/rules/mind-faculties.md` s4.3's schema; the
    `integrated` map is s4.4's stamp ("a LIVE integrator returning 0 writes
    `integrated[name] = iso()`"), and `gaps` is the pool's "run with what
    exists and record the gap". A person reading this after a night wants
    three things in order: what the robot decided the day was, which faculties
    consumed it, and which did not and why. That is the order below.
    """
    if not isinstance(row, Mapping) or not row:
        return _empty("Becoming", "mind.becoming", now)
    out = _head("Becoming", now)
    out += [f"- target date: `{row.get('date')}`",
            f"- generated at: `{row.get('generated_at')}`"]
    if row.get("persona"):
        out.append(f"- persona: {row['persona']}")
    out.append("")
    digest = row.get("digest") if isinstance(row.get("digest"), Mapping) else {}
    out += ["## The digest", ""]
    if not digest:
        out.append("None written.")
    for key in ("day_summary", "emotional_texture"):
        if digest.get(key):
            out.append(f"**{key}**: {digest[key]}")
            out.append("")
    for key in ("events", "themes", "reactions", "questions", "intentions"):
        values = digest.get(key)
        if values:
            out += [f"**{key}**:", *(f"- {v}" for v in values), ""]
    if digest.get("people"):
        out += ["**people**:",
                *(f"- {p.get('name')}: {p.get('note')}" for p in digest["people"]
                  if isinstance(p, Mapping)), ""]
    out += ["## Integrated", ""]
    integrated = row.get("integrated") if isinstance(row.get("integrated"), Mapping) else {}
    out += [f"- {name}: {at}" for name, at in sorted(integrated.items())] or ["None yet."]
    gaps = row.get("gaps") if isinstance(row.get("gaps"), Mapping) else {}
    out += ["", "## Gaps", ""]
    out += [f"- {name}: {why}" for name, why in sorted(gaps.items())] or ["None."]
    out.append("")
    return "\n".join(out)


def render_people_view(row: Mapping[str, Any] | None, *, now: float) -> str:
    """`PEOPLE.md`: the L1 card per person, and the L2 facts under it.

    L3 -- the archive -- is deliberately absent: "never auto-surfaced"
    (`docs/rules/mind-faculties.md` s7). The file is an export of the tiers,
    and exporting the tier the rules say is never surfaced would defeat it.
    """
    if not isinstance(row, Mapping) or not row:
        return _empty("People", "mind.people", now)
    people = row.get("people") if isinstance(row.get("people"), Mapping) else {}
    out = _head("People", now)
    if not people:
        out += ["Nobody is enrolled.", ""]
    for key, person in sorted(people.items()):
        if not isinstance(person, Mapping):
            continue
        out += [
            f"## {person.get('display') or key}",
            "",
            f"- status: {person.get('status')} · familiarity"
            f" {person.get('familiarity')} · warmth {person.get('warmth')}",
            f"- first met {person.get('first_met')}, last seen"
            f" {person.get('last_seen')}, cadence {person.get('cadence_days')} d",
        ]
        if person.get("summary"):
            out.append(f"- {person['summary']}")
        facts = person.get("facts") or ()
        out += ["", "Facts:", *(f"- ({f.get('kind')}/{f.get('provenance')})"
                                f" {f.get('text')} [{f.get('salience')}]"
                                for f in facts if isinstance(f, Mapping))] if facts else []
        #: BRIEF 597: what the robot worked out itself, beside his facts and
        #: marked as its own thought (`people.THOUGHTS_FIELD`).
        thoughts = person.get(THOUGHTS_FIELD) or ()
        #: BRIEF 738 (1): one whose words were retracted as his says so.
        out += ["", "My own thoughts:", *(f"- ({t.get('kind')}/{t.get('standing')})"
                                          f" {t.get('text')} [{_thought_mark(t)}]"
                                          for t in thoughts if isinstance(t, Mapping))
                ] if thoughts else []
        out.append("")
    out += ["## Forgotten", "",
            ", ".join(str(n) for n in (row.get("forgotten") or ())) or "None.", ""]
    return "\n".join(out)


def _thought_mark(thought: Mapping[str, Any]) -> str:
    """BRIEF 738 (1): the mark a thought of the people record is shown with."""
    return NOT_HIS_STATEMENT_MARK if thought.get(NOT_HIS_STATEMENT_FIELD) else THOUGHT_MARK


def render_rituals_view(row: Mapping[str, Any] | None, *, now: float) -> str:
    """`RITUALS.md`: the beats by status, their evidence, and the last log rows.

    `rituals.py:831-843` rendered the same file. Evidence is what makes the
    lifecycle legible -- a beat is confirmed on three occasions over three
    days and fades on seven skips -- so the counts are printed rather than the
    verdicts alone.
    """
    if not isinstance(row, Mapping) or not row:
        return _empty("Rituals", "mind.rituals", now)
    out = _head("Rituals", now)
    rituals = [r for r in (row.get("rituals") or ()) if isinstance(r, Mapping)]
    for status in ("confirmed", "candidate", "faded", "retired"):
        rows = [r for r in rituals if r.get("status") == status]
        out += [f"## {status.title()} ({len(rows)})", ""]
        if not rows:
            out += ["None.", ""]
        for ritual in rows:
            trigger = ritual.get("trigger") or {}
            out += [
                f"### {ritual.get('title')} (`{ritual.get('id')}`)",
                "",
                f"- trigger: {trigger.get('kind')} · person"
                f" {trigger.get('person')} · window"
                f" {trigger.get('window_start')}-{trigger.get('window_end')}"
                f" · min absence {trigger.get('min_absence_hours')} h",
                f"- priority {ritual.get('priority')} · warmth {ritual.get('warmth')}"
                f" · origin {ritual.get('origin')}",
                f"- occasions {len(ritual.get('occasions') or ())} · honour days"
                f" {len(ritual.get('honor_days') or ())} · skips"
                f" {ritual.get('skip_recent')}",
                f"- confirmed {ritual.get('confirmed_at')} · demoted"
                f" {ritual.get('last_demoted_at')} · relational"
                f" {ritual.get('relational_confirmed_at')}",
                "",
            ]
    out += ["## Log (most recent last)", ""]
    log_rows = [r for r in (row.get("log") or ()) if isinstance(r, Mapping)]
    out += [f"- {r.get('event')} `{r.get('id')}` {r.get('person') or ''}"
            f" {('“' + str(r.get('said')) + '”') if r.get('said') else ''}"
            for r in log_rows] or ["None."]
    out.append("")
    return "\n".join(out)


def render_story_view(row: Mapping[str, Any] | None, *, now: float,
                      archive: Mapping[str, Any] | None = None) -> str:
    """`STORY.md`: lately, the live threads, the last fourteen days, the chapters.

    `docs/rules/mind-faculties.md` s6 (`episodic.py:48,478-508`) fixes the
    contents and the star: "last 14 days (⭐ at ≥0.7 or pinned), last 8
    chapters". The selection rule lives in `mind/episodic.story_view`; this is
    the formatter, and it re-derives the same numbers from the row so the
    brain still renders a story with `mind` uninstalled.
    """
    if not isinstance(row, Mapping) or not row:
        return _empty("Story", "mind.episodic", now)
    archive = archive if isinstance(archive, Mapping) else {}
    out = _head("Story", now)
    if row.get("lately_line"):
        out += [f"*{row['lately_line']}*", ""]
    if row.get("lately"):
        out += [str(row["lately"]), ""]
    threads = [t for t in (row.get("threads") or {}).values()
               if isinstance(t, Mapping) and t.get("status") in ("open", "developing")]
    threads.sort(key=lambda t: -float(t.get("salience") or 0.0))
    out += ["## Threads", ""]
    out += [f"- **{t.get('title')}** (`{t.get('id')}`, {t.get('kind')},"
            f" {t.get('status')}, salience {t.get('salience')}, heat"
            f" {t.get('heat')}): {t.get('summary')}" for t in threads] or ["None."]
    out += ["", "## The last days", ""]
    days = sorted((e for e in (row.get("episodes") or ()) if isinstance(e, Mapping)),
                  key=lambda e: str(e.get("date")))[-14:]
    for day in days:
        star = "⭐ " if float(day.get("salience") or 0.0) >= 0.7 or day.get("pinned") else ""
        out.append(f"### {star}{day.get('date')} ({day.get('salience')})")
        out += ["", str(day.get("summary") or ""), ""]
        out += [f"- {b}" for b in (day.get("beats") or ())]
        if day.get("who"):
            out.append(f"- who: {', '.join(str(w) for w in day['who'])}")
        out.append("")
    if not days:
        out += ["None.", ""]
    out += ["## Chapters", ""]
    chapters = [c for c in (archive.get("chapters") or ()) if isinstance(c, Mapping)][-8:]
    out += [f"- **{c.get('title')}** ({c.get('week') or c.get('month')},"
            f" {c.get('from')}..{c.get('to')}): {c.get('summary')}"
            for c in chapters] or ["None."]
    out.append("")
    return "\n".join(out)


def render_intentions_view(row: Mapping[str, Any] | None, *, now: float,
                           durable: Mapping[str, Any] | None = None) -> str:
    """`INTENTIONS.md`: the robot's own "when X, do Y", and the durable ledger.

    Both, in one file and under two headings, because the whole difficulty
    with these two ledgers is that they share a word (`docs/rules/
    mind-faculties.md` s8, and migration 0007's and 0008's headers). Seeing
    them side by side is the point: the first is what the robot will do, the
    second is what somebody else said they would.
    """
    if not isinstance(row, Mapping) or not row:
        row = {}
    durable = durable if isinstance(durable, Mapping) else {}
    if not row and not durable:
        return _empty("Intentions", "mind.intentions", now)
    out = _head("Intentions", now)
    out += ["## Mine (when X, do Y)", ""]
    rows = [r for r in (row.get("intentions") or ()) if isinstance(r, Mapping)]
    for status in ("open", "fired", "expired", "cancelled"):
        chosen = [r for r in rows if r.get("status") == status]
        if not chosen:
            continue
        out += [f"### {status} ({len(chosen)})", ""]
        for entry in chosen:
            trigger = entry.get("trigger") or {}
            out.append(
                f"- `{entry.get('id')}` {entry.get('do')} — on"
                f" {', '.join(str(c) for c in (trigger.get('classes') or ())) or 'any'}"
                f" / {', '.join(str(v) for v in (trigger.get('verbs') or ())) or 'any'}"
                f" · {entry.get('fire_mode')} · {entry.get('origin')}"
                f" · fired {entry.get('fired_count')}×"
                + (f" · quote verified: {entry.get('speaker_verified')}"
                   if entry.get("quote") else "")
            )
        out.append("")
    if not rows:
        out += ["None.", ""]
    out += ["## Theirs (the durable intent ledger)", ""]
    durable_rows = [r for r in (durable.get(_route.DURABLE_MEMBER) or ())
                    if isinstance(r, Mapping)]
    out += [f"- [{r.get('status')}] {r.get('speaker')}: {r.get('intent') or r.get('text')}"
            f" ({r.get('when_hint')}, {r.get('date')})"
            + (" · due" if r.get("due") else "")
            for r in durable_rows] or ["None."]
    out.append("")
    return "\n".join(out)


#: `render_all` dispatches through this, so adding a view is one tuple in
#: `MIND_VIEWS` and one function here.
_MIND_RENDERERS: dict[str, Callable[..., str]] = {
    "becoming": render_becoming_view,
    "people": render_people_view,
    "rituals": render_rituals_view,
    "story": render_story_view,
    "intentions": render_intentions_view,
}


@dataclasses.dataclass
class RenderedViews:
    """Writes `SELF.md` and `ROOM.md` from the same rows the blocks use.

    Construct, then `register(store)`. `render_all()` is the timer path and
    the hook path both; it is idempotent and cheap enough to call on every
    `state` write (two keyed reads, one small query, two file writes to a
    tmpfs-speed NVMe), and it is debounced so a burst of perception writes
    renders once.
    """

    store: Any
    directory: pathlib.Path
    clock: Callable[[], float] = time.time
    entity_limit: int = 64
    #: A perception frame can write several `entities` rows in a row. Rendering
    #: per row would be correct and wasteful; this collapses a burst into one
    #: render. Zero renders every time, which is what the tests want.
    debounce_s: float = 0.5
    log: logging.Logger = dataclasses.field(default_factory=lambda: _LOG)
    renders: int = dataclasses.field(default=0, init=False)
    failures: int = dataclasses.field(default=0, init=False)
    _last: float = dataclasses.field(default=0.0, init=False)
    #: BRIEF 483: a render holds this; `stop()` waits on it, so the store is
    #: never closed under a render in flight. Reentrant: a render never writes.
    _render_lock: Any = dataclasses.field(default_factory=threading.RLock, init=False)
    stopped: bool = dataclasses.field(default=False, init=False)

    @classmethod
    def for_store(cls, store: Any, directory: str | os.PathLike[str] | None = None,
                  **kw: Any) -> RenderedViews:
        path = pathlib.Path(directory) if directory is not None else \
            default_views_dir(getattr(store, "path", None))
        if path is None:
            raise ValueError("no views directory and no store path to derive one from")
        return cls(store=store, directory=pathlib.Path(path).expanduser(), **kw)

    @property
    def self_path(self) -> pathlib.Path:
        return self.directory / SELF_FILENAME

    @property
    def room_path(self) -> pathlib.Path:
        return self.directory / ROOM_FILENAME

    def register(self, store: Any = None) -> None:
        """Attach to the store's view hook, scoped to `state` and `entities`."""
        target = store or self.store
        target.register_view_hook("markdown_views", self.on_write, tables=VIEW_TABLES)
        self.log.info("views: SELF.md and ROOM.md render to %s", self.directory)

    def on_write(self, table: str, key: str | None) -> None:
        """The hook. Contract rule 4: a render failure is logged, never raised.

        `Store._fire_view_hooks` already swallows and logs, but a hook that
        relies on its caller's exception handler is a hook that behaves
        differently on a timer. It handles its own.
        """
        if self.stopped:
            return
        now = self.clock()
        if self.debounce_s and (now - self._last) < self.debounce_s:
            return
        self._last = now
        #: BRIEF 490 (3): a write made ON THE LOOP renders on a worker thread.
        #: The hook runs inside the writer's call, so a `state` write from a
        #: loop task paid every keyed read and file write of the render there
        #: (the live loop watch: 215 and 244 ms in `_state`, under
        #: `_provisional` and `_self_rows`). A write on any other thread
        #: renders where it is, as before; `render_all`'s lock and `stopped`
        #: hold either way.
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:
            try:
                loop.run_in_executor(None, self._render_after_write, now, table)
                return
            except RuntimeError:  # the executor is shut down: the loop is going
                return
        self._render_after_write(now, table)

    def _render_after_write(self, now: float, table: str) -> None:
        try:
            self.render_all(now=now)
        except Exception:  # noqa: BLE001 - contract rule 4
            self.failures += 1
            self.log.exception("views: render failed after a write to %s", table)

    def stop(self, timeout_s: float = 2.0) -> bool:
        """BRIEF 483: no render after this returns. Called before the store
        closes (`Brain.stop`'s `stop.views`): a render in flight on another
        thread is waited for (bounded, a render is milliseconds), and every
        later hook or timer call renders nothing. True when no render was
        left running. Idempotent."""
        self.stopped = True
        got = self._render_lock.acquire(timeout=max(0.0, float(timeout_s)))
        if got:
            self._render_lock.release()
        else:
            self.log.warning("views: a render was still running after %.1f s at stop",
                             timeout_s)
        return got

    def render_all(self, *, now: float | None = None) -> dict[str, pathlib.Path]:
        """Write every file. Returns the paths, for the log and the tests.
        BRIEF 483: nothing once `stop()` has been called."""
        with self._render_lock:
            if self.stopped:
                return {}
            return self._render_all(now=now)

    def _render_all(self, *, now: float | None = None) -> dict[str, pathlib.Path]:
        stamp = self.clock() if now is None else now
        _atomic_write(self.room_path,
                      render_room_view(self._state("room_now"),
                                       self._entities(), now=stamp,
                                       provisional=self._provisional(stamp)))
        _atomic_write(self.self_path,
                      render_self_view(self._self_rows(), now=stamp))
        written = {SELF_FILENAME: self.self_path, ROOM_FILENAME: self.room_path}
        written.update(self._render_mind(stamp))
        self.renders += 1
        self._last = stamp
        return written

    def _render_mind(self, stamp: float) -> dict[str, pathlib.Path]:
        """The five `mind.*` views (task 18 Part B).

        Each is written even when its row is absent -- the file then says which
        row has not been written yet, which is the same service `SELF.md`'s
        `_unset_` performs and the reason a person opens it after a night that
        did not run. A renderer that raises costs its own file and not the
        other four: contract rule 4 is per view, not per hook.
        """
        out: dict[str, pathlib.Path] = {}
        extra = {
            "story": {"archive": self._state("mind.episodic_archive")},
            "intentions": {"durable": self._state("mind.route_intents_durable")},
        }
        for filename, key, name in MIND_VIEWS:
            path = self.directory / filename
            try:
                text = _MIND_RENDERERS[name](self._state(key), now=stamp,
                                             **extra.get(name, {}))
                _atomic_write(path, text)
            except Exception:  # noqa: BLE001 - contract rule 4, per view
                self.failures += 1
                self.log.exception("views: %s could not be rendered", filename)
                continue
            out[filename] = path
        return out

    # -- reads -------------------------------------------------------------
    def _self_rows(self) -> dict[str, Any]:
        """The `state` rows `SELF.md` is made of.

        The keys `SELF_LINES` names, plus **every** `integration.*` row the
        store holds (task 12 Part D). The second query is what makes the file
        right for an integration that was added after `blocks.SELF_LINES` was
        last edited: the prompt block renders the ones it knows, the export
        renders the ones that exist.
        """
        rows = {key: self._state(key) for key, _ in SELF_LINES}
        rows.update({key: self._state(key) for key in SELF_EXTRA_KEYS})
        try:
            found = self.store.query("state", where={"key": {"like": INTEGRATION_PREFIX + "%"}})
        except Exception:  # noqa: BLE001 - a view is never worth a failed read
            self.log.debug("views: integration rows unreadable", exc_info=True)
            found = []
        for row in found:
            key = row.get("key")
            if key:
                rows[key] = row.get("json")
        return rows

    def _state(self, key: str) -> Any:
        row = self.store.get("state", key)
        return None if row is None else row.get("json")

    def _entities(self) -> list[dict[str, Any]]:
        """The same two reads the prompt path makes (`assembly.scan_entities`).

        Not `store.query(...)` flat, which is what this was: the fence below
        the listing is headed "As the prompt sees it", and a flat scan has not
        been what the prompt sees since the roster started scanning people and
        objects at different widths. One reader, two callers -- the note on
        `render_room_view` about `provisional` is the same lesson.
        """
        from .assembly import scan_entities

        return scan_entities(self.store, objects=self.entity_limit)

    def _provisional(self, now: float) -> dict[str, str]:
        """The unconfirmed names, read exactly as the prompt reads them.

        Imported from `assembly` rather than re-derived: the file's job is to
        say what the model is being shown, and a second implementation of that
        is a second thing that can be wrong about it.
        """
        from .assembly import ENROLMENT_PROVISIONAL_KEY, provisional_names

        try:
            return provisional_names(self._state(ENROLMENT_PROVISIONAL_KEY), now)
        except Exception:  # noqa: BLE001 - a view is never worth a failed read
            self.log.debug("views: provisional names unreadable", exc_info=True)
            return {}
