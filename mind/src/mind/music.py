"""Music: the scrobbler's rule, and the nightly faculty that writes the row.

`docs/rules/mind-faculties.md` s22 (`music-scrobble.py`) is the whole of the
tick side, and it is three rules:

* **Source**: `roon.sh now <zone> --json`, zone `MUSIC_ZONE` default Office
  (`any` = the first playing zone), subprocess timeout 30 s; any error -> None
  -> nothing logged, exit 0 (`music-scrobble.py:23-45,84-88`).
* **Log on change only**: skip if state != playing, no title, or the same
  title+artist as the last row (`music-scrobble.py:56-69`).
* **Row**: `{at: local ISO, artist, title, album}` (`music-scrobble.py:68-69`).

and one recorded defect, D11: "Music scrobbling and the briefing fetch consult
reachability first and record skipped. Neither does. The scrobbler swallows
every error and exits 0 silently". `REWRITE-PLAN.md` 6.4 is the correction --
"scheduler jobs that consult the integration's reachability first and record
'skipped, unreachable' in the ledger instead of failing" -- and it is new
behaviour, not a port (s26: "Reachability checks or a 'skipped, unreachable'
ledger entry for music-scrobble or briefing-fetch" is *Not found*). The consult
itself lives in `brain/mind_loop/briefing_music.py`, because reachability is
`state.integration.roon` and that row is the brain's; what lives here is what a
reading *means*: `scrobble()` decides whether a track is a new row, and
`skipped()` records the refusal.

The field the daily digest reads
--------------------------------
s20's second recorded bug is the reason this module exists as its own thing:
the daily digest "filters `music_log.jsonl` rows on `ts`, but the scrobbler
writes `at`, so the Music row is always empty" (`daily-digest.py:64`;
`music-scrobble.py:68`). `REWRITE-PLAN.md` 6.4 as corrected: "the daily digest
filters music rows on a field the scrobbler never writes ... fixed in the port,
not carried."

The fix is a contract rather than a patch. The scrobbler writes **`at`**, the
key s22 names, into a `ledger` row tagged `{"event": "scrobble"}`; every reader
of the day's music -- becoming's corpus s4.2 §4, the daily digest's Music row
s20, and `nightly()` here -- reads that one shape. `mind/becoming.py`'s
`_corpus_music` accepts `at` or `ts` (Part B's side of the same fix); this
module writes only `at`, so the two can never diverge again.

The nightly faculty
-------------------
`music` runs at the end of the window (`mind/faculties.py` ORDER 96) and
**after `daily_digest`**, and it is the authoritative writer of the digest's
music row: it reads the scrobbler's own rows for the target date and merges
`rows.music` into `state.mind.daily_digest`. Two writers agreeing is the point
-- Part B's `nightly_daily_digest` computes the same row from the same ledger
by its own path, and the cross-part test asserts they match. The faculty is
also where the day's listening is summarised into `state.mind.music` for the
readers that want more than twelve strings.

No model call: s22's job has `model: false` (`jobs.yaml:46-50`) and nothing in
the night needs one to list what played.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    epoch,
    local_dt,
    read_state,
    row_writer,
    save_guarded,
    truncate,
    write_state,
)

WRITER = "mind.music"

#: `ledger.source` is CHECK-constrained (`docs/contracts/store.md`,
#: `ledger.source`) and migration 0008 -- Part B's, and one migration per slice
#: -- adds the faculty sources without a `music` or a `briefing` one. The
#: scrobble is the Roon integration's reading of the world, recorded by the job
#: that consults `state.integration.roon` before it takes it, so `integration`
#: is the writer's *kind* here in the same sense the briefing fetch already
#: uses it (`brain/integrations/briefing.py`). `writer` says which module.
LEDGER_SOURCE = "integration"

#: The `state` row this module owns: the last reading, the last skip, and the
#: day's summary. `docs/contracts/store.md`, "`state` rows the mind writes".
MUSIC_STATE = "mind.music"

#: Part B's daily digest (`mind/becoming.py`, s20). Named here, not imported,
#: for the reason the whole package is written to: `mind` modules do not import
#: each other at module scope, so a half-written engine cannot take another
#: engine's registration down (`mind/faculties.py`).
DAILY_DIGEST_STATE = "mind.daily_digest"

#: s22: zone `MUSIC_ZONE`, default Office; `any` means the first playing zone.
ZONE_DEFAULT = "Office"
ZONE_ANY = "any"

#: s22: "subprocess timeout 30 s". The port has no subprocess -- the reading
#: comes from the Roon integration -- so this is the cap on the read.
SOURCE_TIMEOUT_S = 30.0

#: s22: the only state that logs. Anything else is "not playing".
PLAYING = "playing"

#: s4.2 §4 and s20 (`becoming.py:156-168`): "last 12 `music_log.jsonl` rows,
#: `title — artist`". `mind/becoming.py` calls the same number `MUSIC_ROWS`.
DIGEST_ROWS = 12

#: s22: "State: `state/music_log.jsonl` (ring 500)". The ring itself does not
#: carry: the port's log is the `ledger` table, which `docs/contracts/store.md`
#: rule 2 never prunes, so there is nothing to evict. The number survives as
#: the read window -- how far back a day's music is looked for -- which is what
#: the ring bounded in practice. s26 records that no reason for 500 exists.
LOG_KEEP = 500

#: The longest string kept from a track. A tag is metadata from a stranger's
#: file; it lands in a prompt (becoming's corpus §4) and in a rendered view.
TAG_CHARS = 200


# ------------------------------------------------------------- the reading


def normalise(reading: Mapping[str, Any] | None) -> dict[str, Any]:
    """One Roon reading in the shape the rest of this module speaks.

    Accepts what `roon.sh now <zone> --json` answered (`state`, `title`,
    `artist`, `album`, `zone`) and tolerates the absence of any of it: an
    unparseable reading is "not playing", which is s22's own "any error -> None
    -> nothing logged, exit 0" with the error now recorded by the caller.
    """
    row = dict(reading or {})
    state = str(row.get("state") or row.get("status") or "").strip().lower()
    return {
        "state": state,
        "title": truncate(row.get("title") or row.get("track") or "", TAG_CHARS).strip(),
        "artist": truncate(row.get("artist") or "", TAG_CHARS).strip(),
        "album": truncate(row.get("album") or "", TAG_CHARS).strip(),
        "zone": truncate(row.get("zone") or "", TAG_CHARS).strip(),
    }


def is_change(track: Mapping[str, Any], last: Mapping[str, Any] | None) -> bool:
    """s22, "log on change only": skip if state != playing, no title, or the
    same title+artist as the last row.

    The reason the rule is *change* and not *state* is recorded in s9's
    vocabulary row: "music_stop removed 2026-06-12 (the scrobbler logs track
    CHANGES, not stops)". A pause writes nothing, so nothing downstream can
    mistake a pause for a new track.
    """
    if track.get("state") != PLAYING or not track.get("title"):
        return False
    previous = dict(last or {})
    return not (
        previous.get("title") == track.get("title")
        and previous.get("artist") == track.get("artist")
    )


def local_iso(now: float, tz: str = DEFAULT_TZ) -> str:
    """s22's row key: `at` is a **local** ISO stamp (`music-scrobble.py:68`).

    Local and not UTC because that is the value the file carried and because
    every reader of it is a local-day question ("what played today"). The
    `ledger` row's own `ts` column stays the contract's UTC (`Store.append`),
    so nothing here changes what the table means.
    """
    return local_dt(now, tz).isoformat(timespec="seconds")


# ------------------------------------------------------------ the tick side


def state_row(store: StoreLike) -> dict[str, Any]:
    return read_state(store, MUSIC_STATE) or {}


@row_writer
def scrobble(
    store: StoreLike,
    reading: Mapping[str, Any] | None,
    now: float,
    *,
    tz: str = DEFAULT_TZ,
    writer: str = WRITER,
) -> dict[str, Any]:
    """One reading in, one decision out. The whole of s22's tick.

    Returns `{"logged": bool, "reason": str, "row": {...} | None}`. A logged
    track appends one `ledger` row `{event: "scrobble", at, artist, title,
    album, zone}` -- `at` being the field s20's bug proves has to be the one
    every reader agrees on -- and updates `state.mind.music`.
    """
    track = normalise(reading)
    row = state_row(store)
    last = row.get("last") if isinstance(row.get("last"), Mapping) else None
    checked = {"at": local_iso(now, tz), "state": track["state"] or "unknown",
               "zone": track["zone"]}

    if not is_change(track, last):
        reason = (
            "not playing" if track.get("state") != PLAYING
            else "no title" if not track.get("title")
            else "same track"
        )
        row.update(last_check={**checked, "status": "no change", "reason": reason})
        save_guarded(store, MUSIC_STATE, row, writer=writer)
        return {"logged": False, "reason": reason, "row": None}

    entry = {
        "at": local_iso(now, tz),
        "artist": track["artist"],
        "title": track["title"],
        "album": track["album"],
    }
    if track["zone"]:
        entry["zone"] = track["zone"]
    recent = [e for e in (row.get("recent") or []) if isinstance(e, Mapping)]
    recent.append(entry)
    row.update(
        last=entry,
        recent=recent[-DIGEST_ROWS:],
        last_check={**checked, "status": "scrobbled", "reason": "new track"},
    )
    save_guarded(store, MUSIC_STATE, row, writer=writer)
    #: BRIEF 552: the scrobble's row AFTER the save, so a re-run (the nightly
    #: moved the row) logs the track once.
    append_ledger(store, LEDGER_SOURCE, {"event": "scrobble", **entry}, writer=writer)
    return {"logged": True, "reason": "new track", "row": entry}


def playing(store: StoreLike) -> dict[str, Any] | None:
    """BRIEF 509: the track the brain last read as PLAYING, or None.

    `state.mind.music`'s `last_check` is the scrobbler's newest reading of the
    zone; a reading of `playing` names its track in `last` (a "same track"
    check keeps `last`, a new one replaces it). Anything else -- stopped, a
    skip, no reading yet -- is not playing. The reading is as fresh as the
    scrobbler's tick and no fresher: it is the brain's own record, not a probe.
    Never raises.
    """
    try:
        row = state_row(store)
    except Exception:  # noqa: BLE001 - an unread row is no track
        return None
    check = row.get("last_check") if isinstance(row.get("last_check"), Mapping) else {}
    last = row.get("last") if isinstance(row.get("last"), Mapping) else {}
    if check.get("state") != PLAYING or not last.get("title"):
        return None
    return {"title": str(last.get("title") or ""), "artist": str(last.get("artist") or "")}


@row_writer
def skipped(
    store: StoreLike,
    reason: str,
    now: float,
    *,
    detail: str = "",
    tz: str = DEFAULT_TZ,
    writer: str = WRITER,
) -> dict[str, Any]:
    """Record "skipped, <reason>" without touching the log. D11's correction.

    The record is a `state` field and not a `ledger` row **per check**: the job
    fires every ten minutes from 06:00 to 23:00 (s22, `jobs.yaml:46-50`), which
    is 103 refusals a day for a house with no Roon core, and `ledger` is never
    pruned (`docs/contracts/store.md` rule 2). The caller writes one `ledger`
    row when the *reason changes*, which is the same shape task 12 chose for
    the integration status itself ("one row per transition, because rule 2
    never prunes it").
    """
    row = state_row(store)
    record = {"at": local_iso(now, tz), "status": "skipped", "reason": reason}
    if detail:
        record["detail"] = detail
    row.update(last_check=record, last_skip=record)
    save_guarded(store, MUSIC_STATE, row, writer=writer)
    return {"logged": False, "status": "skipped", "reason": reason, "detail": detail}


# ------------------------------------------------------------ the day's row


def played(
    store: StoreLike,
    target_date: _date,
    *,
    tz: str = DEFAULT_TZ,
    limit: int = DIGEST_ROWS,
) -> list[dict[str, Any]]:
    """The target date's scrobbles, oldest first, at most `limit`.

    Reads `at` -- "the field the scrobbler writes" -- and nothing else. That
    single sentence is s20's bug fixed: the digest asked for `ts`, the file
    carried `at`, and the row was empty every day from import to extraction.

    BRIEF 420: THE ROBOT'S DAY (`daynotes.note_day_bounds`, 04:00 to 04:00),
    the day every row of the note selects by; and the read is the
    `(source, event)` index walked to the day's start
    (`becoming._object_rows`), because the newest `LOG_KEEP` ledger rows of
    every source were about four minutes of perception on 11-08, so the 10:30
    Requiem was never reached and the note had no Music line.
    """
    from . import becoming, daynotes

    start, end = daynotes.note_day_bounds(target_date, tz)
    try:
        rows, _, _ = becoming._object_rows(store, "scrobble", start, end,
                                           source=LEDGER_SOURCE)
    except Exception:  # noqa: BLE001 - a reader never kills the night
        return []
    out: list[dict[str, Any]] = []
    for payload in rows:  # newest first
        at = epoch(payload.get("at"))
        if at is None or not start <= at < end:
            continue
        out.append({
            "at": payload.get("at"),
            "title": str(payload.get("title") or ""),
            "artist": str(payload.get("artist") or ""),
            "album": str(payload.get("album") or ""),
        })
        if len(out) >= limit:
            break
    out.reverse()
    return out


#: BRIEF 658: how far back the album history looks, in rows of each kind.
#: The scrobble log is walked through the `(source, event, id)` index; the
#: play rows are the newest `roon_play_music` calls (`tool_calls`, by name).
ALBUM_SCAN = 2000
PLAY_SCAN = 500
#: The play tool's name and the `tool_calls` columns it is read by, spelled
#: here because `mind` imports no `brain` (`intentions.TOOL_CALL_SOURCE`'s
#: reason).
PLAY_TOOL = "roon_play_music"


def albums_played(store: StoreLike, *, scan: int = ALBUM_SCAN,
                  play_scan: int = PLAY_SCAN) -> list[dict[str, Any]]:
    """BRIEF 658: the albums he has played, MOST PLAYED FIRST, TIE TO MOST RECENT.

    Two sources, counted together: this module's own scrobbles (the
    `scrobble` ledger rows `scrobble()` writes, plus `state.mind.music`'s
    `recent` and `last`, deduplicated by `at`/title/artist) where a track
    carried its album, and the play rows -- `roon_play_music` calls that
    answered `ok` for an album (`type: album`, the album in `title` and its
    artist in `subtitle`) or for an artist that played one (`album`,
    `artist`, brief 658's own answer). Each row is one play.

    Returns `[{album, artist, plays, last}]` (`last` an epoch). Never
    raises: an unread source is no history, and the play falls back to the
    artist's main album.
    """
    tally: dict[str, dict[str, Any]] = {}

    def note(album: Any, artist: Any, at: Any) -> None:
        name = " ".join(str(album or "").split())
        if not name:
            return
        key = name.casefold()
        when = epoch(at) or 0.0
        row = tally.setdefault(key, {"album": name, "artist": "", "plays": 0,
                                     "last": 0.0})
        row["plays"] += 1
        if when >= row["last"]:
            row["last"] = when
            row["album"] = name
            row["artist"] = " ".join(str(artist or "").split()) or row["artist"]

    seen: set[tuple[str, str, str]] = set()

    def scrobbled(payload: Mapping[str, Any]) -> None:
        mark = (str(payload.get("at") or ""), str(payload.get("title") or ""),
                str(payload.get("artist") or ""))
        if mark in seen:
            return
        seen.add(mark)
        note(payload.get("album"), payload.get("artist"), payload.get("at"))

    try:
        cursor = None
        read = 0
        while read < scan:
            where: dict[str, Any] = {"source": LEDGER_SOURCE, "event": "scrobble"}
            if cursor is not None:
                where["id"] = {"<": cursor}
            want = min(500, scan - read)
            page = store.query("ledger", where=where, order="id desc",
                               limit=want)
            for row in page:
                payload = row.get("json")
                if isinstance(payload, Mapping):
                    scrobbled(payload)
            read += len(page)
            cursor = page[-1].get("id") if page else None
            if cursor is None or len(page) < want:
                break
    except Exception:  # noqa: BLE001 - an unread log is no history
        pass
    try:
        state = state_row(store)
        for entry in [*(state.get("recent") or ()), state.get("last")]:
            if isinstance(entry, Mapping):
                scrobbled(entry)
    except Exception:  # noqa: BLE001
        pass
    try:
        calls = store.query("tool_calls", where={"name": PLAY_TOOL},
                            order="id desc", limit=play_scan)
    except Exception:  # noqa: BLE001
        calls = []
    for call in calls:
        result = call.get("result")
        if not isinstance(result, Mapping) or result.get("ok") is not True:
            continue
        if result.get("album"):
            note(result.get("album"), result.get("artist"), call.get("ts"))
        elif str(result.get("type") or "") == "album":
            note(result.get("title"), result.get("subtitle"), call.get("ts"))
    return sorted(tally.values(), key=lambda r: (-r["plays"], -r["last"]))


def digest_row(tracks: list[dict[str, Any]]) -> list[str]:
    """s20 / s4.2 §4: the Music row, `title — artist`, last twelve."""
    return [f"{t.get('title')} — {t.get('artist')}" for t in tracks[-DIGEST_ROWS:]]


def set_digest_row(
    store: StoreLike,
    name: str,
    value: Any,
    target_date: _date,
    *,
    writer: str = WRITER,
) -> bool:
    """Merge one row into `state.mind.daily_digest` for the target date.

    Shared by this module and `mind/briefing.py` -- the two faculties that own
    a row of s20's block and run *after* the faculty that writes the block
    (Part B's `nightly_daily_digest`, ORDER 5). Merging rather than rewriting
    is what lets the digest have one writer per row: `around`, `mood` and
    `objects` are becoming's, `music` is this module's, `news` is the
    briefing's.

    A payload for another date is replaced, not merged: a digest row is a fact
    about one day, and half of yesterday's block is worse than none of it.
    """
    day = target_date.isoformat()
    row = read_state(store, DAILY_DIGEST_STATE) or {}
    if str(row.get("date") or "") != day:
        row = {"date": day, "rows": {}, "line": "", "quiet": True}
    rows = dict(row.get("rows") or {})
    rows[name] = value
    row["rows"] = rows
    row["quiet"] = not any(rows.values())
    row["line"] = "" if not row["quiet"] else "A quiet day."
    wrote = write_state(store, DAILY_DIGEST_STATE, row, writer=writer)
    #: BRIEF 411 (3): THE NOTE FOLLOWS THE ROW. The day note was written by
    #: the digest at ORDER 5 and never again, so the briefing's News row,
    #: merged twelve seconds later on 11-08, was in the counts and not in the
    #: note. The merged row is the note's input; rendering it here is the one
    #: re-run path (`daynotes.rewrite_from_digest`) every late writer shares.
    if wrote:
        from . import daynotes

        daynotes.rewrite_from_digest(store, row, only_if_exists=False)
    return wrote


# -------------------------------------------------------------- the faculty



@row_writer
def _stamp_day(store: StoreLike, day: Mapping[str, Any]) -> None:
    """The night's day row on `mind.music` (BRIEF 552: one guarded write; the
    brain's scrobbler writes the row on the loop all day)."""
    row = state_row(store)
    row.update(day=dict(day))
    save_guarded(store, MUSIC_STATE, row, writer=WRITER)

def nightly(store: StoreLike, digest: Any, target_date: _date) -> dict[str, Any]:
    """The `music` faculty: the day's listening, and the digest's music row.

    Deterministic and model-free. It runs after `daily_digest` (`deps`) so the
    merge lands on a block that already exists, and it is the row's owner: the
    row it writes comes from the scrobbler's own `at`-keyed rows, which is the
    brief's "the daily digest's music row reads the field the scrobbler
    writes".
    """
    tz = _tz_of(digest)
    tracks = played(store, target_date, tz=tz, limit=LOG_KEEP)
    rows = digest_row(tracks)
    artists = sorted({t["artist"] for t in tracks if t.get("artist")})
    day = target_date.isoformat()

    set_digest_row(store, "music", rows, target_date)
    _stamp_day(store, {"date": day, "tracks": len(tracks), "artists": artists,
                       "rows": rows, "first": tracks[0]["at"] if tracks else None,
                       "last": tracks[-1]["at"] if tracks else None})
    append_ledger(store, LEDGER_SOURCE, {
        "event": "music_nightly", "date": day,
        "tracks": len(tracks), "artists": len(artists),
    }, writer=WRITER)
    gaps = dict(getattr(digest, "gaps", None) or {})
    return {
        "ok": True,
        "date": day,
        "tracks": len(tracks),
        "artists": len(artists),
        "rows": rows,
        "gaps": gaps,
    }


def _tz_of(digest: Any) -> str:
    tz = getattr(digest, "tz", None)
    return str(tz) if tz else DEFAULT_TZ


def register_faculties() -> None:
    """`mind/faculties.py`: ORDER 96, Tier A at priority 2, after the digest.

    `deps=("daily_digest",)` and not an earlier `order` on purpose. The rules
    put briefing-summarize and music-scrobble *before* the daily digest by the
    clock (s1.1: 21:01 and every ten minutes, against 23:30), but Part B
    registers `daily_digest` at ORDER 5 -- first in the window -- and a faculty
    that merely sorted earlier would race it at pool size 2. Depending on it
    instead makes the order a fact the pool enforces, and the merge
    (`set_digest_row`) is what keeps becoming's three rows intact.

    Model-free, so the timeout is the store's, not a call's.
    """
    from .faculties import ORDER
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: music-scrobble ran as its own */10
    #: job under s1's blanket 1800 s (scheduler.py:34,255-258), the window's
    #: ceiling here. s22's 30 s (music-scrobble.py:23-45) is the `roon.sh now`
    #: subprocess deadline, not a cap on the pass; this one is model-free and
    #: makes one bounded query, so 60 s is its own number.
    register(
        Faculty(
            name="music",
            run=nightly,
            timeout_s=FACULTY_TIMEOUT_S,
            deps=("daily_digest",),
            tier="a",
            priority=2,
            order=ORDER["music"],
        )
    )


#: No model call and one bounded query: a minute is already generous. The
#: window's own cap is the scheduler's 1800 s (`scheduler.py:34`).
FACULTY_TIMEOUT_S = 60.0


__all__ = [
    "DAILY_DIGEST_STATE",
    "DIGEST_ROWS",
    "FACULTY_TIMEOUT_S",
    "LEDGER_SOURCE",
    "LOG_KEEP",
    "MUSIC_STATE",
    "PLAYING",
    "SOURCE_TIMEOUT_S",
    "TAG_CHARS",
    "WRITER",
    "ZONE_ANY",
    "ZONE_DEFAULT",
    "digest_row",
    "is_change",
    "local_iso",
    "nightly",
    "normalise",
    "played",
    "playing",
    "register_faculties",
    "scrobble",
    "set_digest_row",
    "skipped",
    "state_row",
]
