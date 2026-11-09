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

BRIEF 411: THE NOTE'S LINES. The first note (`memory/2026-11-07.md`, read on
every turn since the 11-08 08:58Z reseal) said "the room's quiet now" five
times, listed glasses six times, labelled its Speech line `reachy:` (the
session id), and its digest counted news=3 with no News line. What the note
says five times the model believes five times, so:

1. EVERY LIST IS A SET WITH COUNTS (`as_set`): `glasses (6)`, never glasses
   six times. Applied here, at render, as well as by the digest's writer, so
   a digest stored before 411 renders as a set too.
2. SPEECH IS BY PERSON: the digest writes `Ryan: ...` / `someone: ...`
   (`becoming._speech_lines`); this module renders what it is given.
3. A COUNT HAS ITS LINE: `news` is a rendered row now (BRIEF 415: the
   cache's feed headlines, `briefing.headlines`), and the briefing's late merge re-renders
   the note (`music.set_digest_row` -> `write_note`) so the file and the
   counts are written from the same row.
4. THE BUDGET IS STATED HERE (`NOTE_TOKENS`) and spent by whole items: the
   longest line loses its last item, with a "+N more" tail, until the note
   fits. Nothing is cut mid-word.

BRIEF 415: THE NEWS AND THE OBJECTS ARE FACTS. 411's News row was the
briefing model's story sentences, in the second person ("Because you enjoy
gaming, you ..."), and its Objects row counted the twelve newest object entity
rows. News is now the cache's feed headlines with their sources
(`briefing.headlines`); Objects are the day's `object.enter` sightings,
counted (`becoming._objects_seen`). This module renders what it is given.

BRIEF 419: AN OBJECT'S DAY IS A SPAN. The count was re-admission churn
(`glasses (945)`); the Objects row is now each object with WHEN it was in
view, in words (`glasses (all day)`, `mug (briefly at 09:12)`, `bottle (from
14:10 to 16:40)`), ordered by hours in view (`becoming._objects_seen`).

BRIEF 420: THE NOTE'S DAY IS THE ROBOT'S DAY. 419 framed the Objects row in
the robot's day (04:00 to 04:00) while every other row took the calendar day
(`becoming.on_day`), so a sighting at 00:30 was in one row's yesterday and
another's today. Every row now selects its rows through ONE function owned
here (`note_day_bounds` / `in_note_day`), the boundary the prelude and the
nightly's service day use (`nightly.DAY_BOUNDARY_HOUR`, held equal by a
test); the calendar `on_day` is not called from the note. And a gap in which
the stage saw nothing does not split an object's span: where the camera was
away the note says so once, at its foot (`(camera away 15:02 to 16:28)`, the
`away` row, rendered by `render_note` and never a bullet).
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import pathlib
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import DEFAULT_TZ, epoch

log = logging.getLogger("mind.daynotes")

#: BRIEF 420: THE NOTE'S DAY. The robot's day runs 04:00 to 04:00 local, the
#: nightly's service day (`nightly.DAY_BOUNDARY_HOUR`, repeated because
#: `nightly` imports `becoming`, which imports this; held equal by a test), so
#: 00:30 on the 9th is the 8th's, in every row of the note alike.
NOTE_DAY_START_HOUR = 4


def note_day_bounds(day: Any, tz: str = DEFAULT_TZ) -> tuple[float, float]:
    """`[04:00 day, 04:00 next)` local, as epochs. `day` is a date or `YYYY-MM-DD`.

    THE ONE DAY SELECTION OF THE NOTE (BRIEF 420): every row of the note --
    Around, Music, Mood, Speech, Objects, the counts -- selects its rows by
    these bounds and by nothing else.
    """
    from zoneinfo import ZoneInfo

    if not isinstance(day, _dt.date):
        day = _dt.date.fromisoformat(str(day))
    start = _dt.datetime(day.year, day.month, day.day, tzinfo=ZoneInfo(tz)) \
        + _dt.timedelta(hours=NOTE_DAY_START_HOUR)
    return start.timestamp(), (start + _dt.timedelta(days=1)).timestamp()


def in_note_day(value: Any, day: Any, tz: str = DEFAULT_TZ) -> bool:
    """Is this timestamp (epoch or ISO) inside the note's day (`note_day_bounds`)?"""
    at = epoch(value)
    if at is None:
        return False
    start, end = note_day_bounds(day, tz)
    return start <= at < end


#: The override, read from the environment of the process that runs the
#: faculty -- the brain's own, inherited by a spawned nightly child.
MEMORY_DIR_ENV = "BRAIN_MEMORY_DIR"
MEMORY_DIRNAME = "memory"

#: The rows rendered, in order, with their headings. BRIEF 411 (3): `news` IS
#: among them now. It was left out ("the briefing is not a memory of the day")
#: while the digest's counts went on saying news=3, so the ledger described a
#: line the note did not have. A row the digest counts is a row the note shows;
#: the digest's whole row set is `NOTE_ROWS`' keys, asserted by a test.
NOTE_ROWS: tuple[tuple[str, str], ...] = (
    ("around", "Around"),
    ("music", "Music played"),
    ("mood", "Mood, and why"),
    ("speech", "Speech"),
    ("objects", "Objects in the room"),
    ("news", "News"),
)
NOTE_ITEMS_PER_ROW = 12
#: BRIEF 420 (2): the note's FOOT. `away` is the intervals in which the stage
#: saw nothing and an object's span was bridged across it; rendered once, as
#: the note's last line, `(camera away 15:02 to 16:28)`. Not a bullet and not
#: a set: the digest stores it beside its rows (`away=N` in its counts).
NOTE_FOOT_ROW = "away"

#: BRIEF 411 (3): THE NOTE'S BUDGET, in the prelude's own unit (words / 0.75,
#: `brain/context/blocks.approx_tokens`, repeated below because `mind` imports
#: no `brain`). The prelude gives one memory file `PRELUDE_FILE_TOKENS` = 300
#: and charges the fence, the title and -- for the first note -- the untrusted
#: guard sentence against it (`brain/context/prelude.py`), about 60 tokens on
#: 11-08. 220 leaves that wrapper room, so the prelude never has to clip a
#: note this module wrote: a test renders the wrapper and asserts the sum.
NOTE_TOKENS = 220
NOTE_WORDS_PER_TOKEN = 0.75

#: One item's ceiling in words. A story title or a mood reason longer than
#: this is cut at a word, with an ellipsis -- never mid-word.
NOTE_ITEM_WORDS = 18


def note_tokens(text: str) -> int:
    """The prelude's count: words / 0.75, rounded (`blocks.approx_tokens`)."""
    return int(round(len(str(text or "").split()) / NOTE_WORDS_PER_TOKEN))


def clean_item(item: Any, *, max_words: int = NOTE_ITEM_WORDS) -> str:
    """One item on one line, at most `max_words` whole words."""
    words = str(item if item is not None else "").split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:") + "…"


def as_set(items: Iterable[Any]) -> list[str]:
    """BRIEF 411 (1): a list as a set with counts. `glasses (6)`, once.

    Most frequent first, ties in order of first appearance; a count is
    written only when it is more than one. Whitespace-normalised before
    counting, so `glasses` and ` glasses ` are one item.
    """
    counts: dict[str, int] = {}
    for raw in items or ():
        text = clean_item(raw)
        if text:
            counts[text] = counts.get(text, 0) + 1
    order = {text: i for i, text in enumerate(counts)}
    ranked = sorted(counts, key=lambda t: (-counts[t], order[t]))
    return [t if counts[t] == 1 else f"{t} ({counts[t]})" for t in ranked]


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


def render_note(day: str, rows: Mapping[str, Sequence[Any]], *, quiet: bool,
                budget: int = NOTE_TOKENS) -> str:
    """The note's text: a dated head and one bullet per non-empty row.

    Every row is a set (`as_set`), and the whole note fits `budget` tokens:
    while it does not, the line with the most tokens gives up its last item
    and says how many it gave up (`+3 more`). A line keeps at least one item.
    """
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
    bullets: list[tuple[str, list[str], int]] = []  # (title, shown, dropped)
    for key, title in NOTE_ROWS:
        items = as_set(rows.get(key) or ())
        if not items:
            continue
        bullets.append((title, items[:NOTE_ITEMS_PER_ROW],
                        max(0, len(items) - NOTE_ITEMS_PER_ROW)))

    def bullet(title: str, shown: list[str], dropped: int) -> str:
        tail = f"; +{dropped} more" if dropped else ""
        return f"- {title}: " + "; ".join(shown) + tail

    away = [clean_item(a) for a in (rows.get(NOTE_FOOT_ROW) or ()) if clean_item(a)]
    foot = [f"(camera away {', '.join(away)})"] if away else []

    def text() -> str:
        return "\n".join(lines + [bullet(*b) for b in bullets] + foot) + "\n"

    while note_tokens(text()) > budget:
        cuttable = [i for i, b in enumerate(bullets) if len(b[1]) > 1]
        if not cuttable:
            break
        i = max(cuttable, key=lambda j: note_tokens(bullet(*bullets[j])))
        title, shown, dropped = bullets[i]
        bullets[i] = (title, shown[:-1], dropped + 1)
    return text()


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


def rewrite_from_digest(store: Any, digest: Mapping[str, Any] | None, *,
                        root: Any = None, only_if_exists: bool = True,
                        rows: Mapping[str, Sequence[Any]] | None = None) -> dict[str, Any]:
    """BRIEF 411 (4): THE RE-RUN PATH. A stored digest's note, rendered again.

    `digest` is a `state.mind.daily_digest` payload (`{date, rows, quiet}`);
    `rows`, when given, replaces its rows (the caller's freshly re-derived
    ones). With `only_if_exists` the note is rewritten only when its file is
    there already -- the nightly re-renders the note it wrote last night, and
    never mints a note for a day that had none. `{"path"}`, `{"skipped"}` or
    `{"error"}`. Never raises.
    """
    if not isinstance(digest, Mapping) or not digest.get("date"):
        return {"skipped": "no stored digest"}
    day = str(digest.get("date"))
    directory = memory_root(getattr(store, "path", None), root)
    if directory is None:
        return {"error": f"no memory root: the store has no path and {MEMORY_DIR_ENV} is unset"}
    if only_if_exists and not note_path(directory, day).is_file():
        return {"skipped": f"no note for {day}"}
    chosen = rows if rows is not None else (digest.get("rows") or {})
    quiet = bool(digest.get("quiet")) and not any(chosen.values())
    out = write_note(store, day, chosen, quiet=quiet, root=root)
    if out.get("path"):
        log.info("daynotes: %s re-rendered from its digest (%s)", day, out["path"])
    return {**out, "date": day}


__all__ = ["MEMORY_DIR_ENV", "NOTE_DAY_START_HOUR", "NOTE_FOOT_ROW", "NOTE_ROWS",
           "NOTE_TOKENS", "as_set", "clean_item", "in_note_day", "memory_root",
           "note_day_bounds", "note_path", "note_tokens", "render_note",
           "rewrite_from_digest", "write_note"]
