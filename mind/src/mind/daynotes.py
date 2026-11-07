"""The day notes: `memory/<date>.md`, the files the daily prelude fences.

BRIEF 392 (3). The prelude (`brain/context/prelude.py`) has always read
"today + yesterday `memory/<date>.md`" from the memory directory beside the
store, and its guard sentence told the model those notes were "written by the
nightly jobs". Nothing wrote them. RRRobot's nightly appended to a daily log
file; the port moved the digest into the store (`mind.daily_digest`, s20) and
never wrote the file again, so on gx10-1 the directory did not exist, the
prelude listed 0 files, and the model -- told notes followed -- cited "my daily
notes, kept by the nightly pass" for a record that was not there.

So the cause is the missing writer, not a wrong path: `daily_digest` now
renders its grounded block (who was around, music, mood reasons, objects,
speech) to `<memory root>/<target date>.md`, creating the directory. The root
is ONE rule with two callers (this module and the prelude):
`BRAIN_MEMORY_DIR` when set, else `memory/` beside the store file.

The note is data the model reads inside the prelude's untrusted fence, so it
carries only what the digest measured -- names perception identified, the
mood engine's own reasons, the speech counts -- and never a model's prose.
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import pathlib
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger("mind.daynotes")

#: The override, read from the environment of the process that runs the
#: faculty -- the brain's own, inherited by a spawned nightly child.
MEMORY_DIR_ENV = "BRAIN_MEMORY_DIR"
MEMORY_DIRNAME = "memory"

#: The rows rendered, in order, with their headings. `news` is NOT among them:
#: the briefing is not a memory of the day, and it has its own line.
NOTE_ROWS: tuple[tuple[str, str], ...] = (
    ("around", "Around"),
    ("music", "Music played"),
    ("mood", "Mood, and why"),
    ("speech", "Speech"),
    ("objects", "Objects in the room"),
)
NOTE_ITEMS_PER_ROW = 12


def memory_root(store_path: Any = None, override: Any = None) -> pathlib.Path | None:
    """`override`, else `$BRAIN_MEMORY_DIR`, else `memory/` beside the store file."""
    chosen = override or os.environ.get(MEMORY_DIR_ENV) or None
    if chosen:
        return pathlib.Path(str(chosen)).expanduser()
    if not store_path:
        return None
    return pathlib.Path(str(store_path)).expanduser().parent / MEMORY_DIRNAME


def note_path(root: pathlib.Path, day: str) -> pathlib.Path:
    return root / f"{day}.md"


def render_note(day: str, rows: Mapping[str, Sequence[Any]], *, quiet: bool) -> str:
    """The note's text: a dated head and one bullet per non-empty row."""
    try:
        weekday = _dt.date.fromisoformat(day).strftime("%A")
    except ValueError:
        weekday = ""
    head = f"# {day}" + (f" ({weekday})" if weekday else "")
    lines = [head, ""]
    if quiet:
        lines.append("A quiet day: nothing was recorded.")
        return "\n".join(lines) + "\n"
    if not rows.get("around"):
        lines.append("- Around: no one was identified.")
    for key, title in NOTE_ROWS:
        items = [" ".join(str(i).split()) for i in (rows.get(key) or ()) if str(i).strip()]
        if not items:
            continue
        shown = items[:NOTE_ITEMS_PER_ROW]
        lines.append(f"- {title}: " + "; ".join(shown))
    return "\n".join(lines) + "\n"


def write_note(store: Any, day: str, rows: Mapping[str, Sequence[Any]], *,
               quiet: bool, root: Any = None) -> dict[str, Any]:
    """Write `<root>/<day>.md`, atomically. `{"path"}` or `{"error"}`. Never raises."""
    directory = memory_root(getattr(store, "path", None), root)
    if directory is None:
        return {"error": "no memory root: the store has no path and "
                         f"{MEMORY_DIR_ENV} is unset"}
    try:
        directory.mkdir(parents=True, exist_ok=True)
        target = note_path(directory, day)
        tmp = target.with_suffix(".md.tmp")
        tmp.write_text(render_note(day, rows, quiet=quiet), encoding="utf-8")
        os.replace(tmp, target)
        return {"path": str(target)}
    except OSError as exc:
        log.warning("daynotes: %s could not be written (%s)", day, exc)
        return {"error": f"{type(exc).__name__}: {exc}"}


__all__ = ["MEMORY_DIR_ENV", "memory_root", "note_path", "render_note", "write_note"]
