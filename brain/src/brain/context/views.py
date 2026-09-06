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

import contextlib
import dataclasses
import datetime as _dt
import logging
import os
import pathlib
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .blocks import (
    INTEGRATION_PREFIX,
    ROOM_FRESH_S,
    SELF_LINES,
    ago,
    as_epoch,
    render_room,
    render_self,
)

_LOG = logging.getLogger(__name__)

SELF_FILENAME = "SELF.md"
ROOM_FILENAME = "ROOM.md"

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
                     entities: Sequence[Mapping[str, Any]], *, now: float) -> str:
    """`ROOM.md`: the whole roster, and the staleness above it.

    Unlike the prompt block this never withholds. The blind rule exists so a
    ghost roster cannot reach the *model*; a person reading this file wants to
    see the ghost and how old it is.
    """
    stamp = _dt.datetime.fromtimestamp(now, _dt.UTC).isoformat(timespec="milliseconds")
    out = [BANNER, "", "# Room", "", f"Rendered {stamp}.", ""]
    if not isinstance(room, Mapping):
        out += ["No `state.room_now` row has been written yet.", ""]
    else:
        seen = as_epoch(room.get("ts"))
        age = None if seen is None else max(0.0, now - seen)
        fresh = age is not None and age <= ROOM_FRESH_S and bool(room.get("camera_ok"))
        out += [
            f"- observed: {room.get('ts')} ({ago(age)})",
            f"- camera_ok: {bool(room.get('camera_ok'))}",
            f"- people: {room.get('people')}, unknowns: {room.get('unknowns')}",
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
            "```", render_room(room, entities, now=now), "```", ""]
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
        now = self.clock()
        if self.debounce_s and (now - self._last) < self.debounce_s:
            return
        self._last = now
        try:
            self.render_all(now=now)
        except Exception:  # noqa: BLE001 - contract rule 4
            self.failures += 1
            self.log.exception("views: render failed after a write to %s", table)

    def render_all(self, *, now: float | None = None) -> dict[str, pathlib.Path]:
        """Write both files. Returns the paths, for the log and the tests."""
        stamp = self.clock() if now is None else now
        _atomic_write(self.room_path,
                      render_room_view(self._state("room_now"),
                                       self._entities(), now=stamp))
        _atomic_write(self.self_path,
                      render_self_view(self._self_rows(), now=stamp))
        self.renders += 1
        self._last = stamp
        return {SELF_FILENAME: self.self_path, ROOM_FILENAME: self.room_path}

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
        return self.store.query("entities", order="last_seen desc", limit=self.entity_limit)
