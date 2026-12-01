"""BRIEF 724: a bench sends the prompt the robot sends.

Shared by every bench that replays one of his turns (`arms.py` here, and any
brief's own replay that imports it). Two defects 717 found in this harness are
closed here, and a third thing is said on every figure:

(a) THE HISTORY WAS NEVER SENT. `arms.seed` appended a turn's earlier lines to
    a store copy with fresh ids 1..8, and the copy kept the live store's
    `state.day_boundary` (`boundary_seq` in the tens of thousands); the
    history reader scopes `id > boundary_seq` (`history.HistorySource`), so
    every seeded line was outside the day. `seed_history` writes the rows
    with THEIR OWN ids, stamps and columns, and the boundary that held at the
    turn (`boundary_seq` of the dump), so the reader takes exactly what it
    took live, across the day boundary or not.

(b) THE OLD PROMPT SHAPE. `arms.py` built `HistorySource(store)`, which takes
    the non-conversation path: the recent lines inside the system message and
    the directive at the end of it. `live_assembler` CALLS the brain's own
    construction (`brain.app.build_assembler`, the one `Brain` boots with), so
    the bench is on 582's shape (recent lines as real messages, the directive
    in the last user message just above his words) and 583's tail bound,
    whatever the live defaults become.

(c) "rebuilt". A bench cannot recover a past turn's sealed prefix or its live
    blocks from the store (before 724 the row kept role, length and sha per
    message, and the engine log keeps no text), so its prompt is REBUILT, not
    the request. `label` puts that word on every figure unless the bench
    matched the live request's system AND whole-body sha (`body_matches`).

A harness module, not a test (no `test_` prefix).
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import pathlib
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]

#: The engine block the live brain booted on: `BRAIN_PREFIX_BLOCK=1600`, read
#: from the running brain's environment on 2026-12-01 (the one named variable,
#: by the 724 rule). 583's tail bound is one block, so it is part of the shape.
LIVE_BLOCK = 1600

#: The word every figure carries when its prompt was not proven to be the
#: request (`label`).
REBUILT = "rebuilt"
#: ... and when it was: system AND whole-body sha equal to the live row's.
EXACT = "exact"

#: The tables a seeded copy takes rows into, as the store's own columns.
SEED_TABLES = ("turns", "tool_calls", "speaker_bindings", "ledger")


def live_assembler(store: Any, *, block: int = LIVE_BLOCK,
                   prompts_root: str | pathlib.Path | None = None,
                   env: Mapping[str, str] | None = None, cls: type | None = None,
                   **extra: Any) -> Any:
    """The brain's own `ContextAssembler` over `store`: `Config.from_env(env)`
    (the live defaults when `env` is empty) through `build_assembler`. `cls`
    (a bench's subclass, e.g. `bench633.pairs.bench_assembler`) and `extra`
    (`count_tokens`, `prelude`) pass through."""
    from brain.app import Config, build_assembler

    cfg = Config.from_env(dict(env or {}))
    cfg = dataclasses.replace(cfg, prompts_root=str(prompts_root or REPO / "prompts"))
    return build_assembler(cfg, store, block=block, cls=cls, **extra)


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _insert(conn: sqlite3.Connection, table: str, rows: Iterable[Mapping[str, Any]]) -> int:
    cols = _columns(conn, table)
    n = 0
    for row in rows:
        keep = [c for c in cols if c in row]
        values = [row[c] if not isinstance(row[c], dict | list) else
                  json.dumps(row[c], ensure_ascii=False) for c in keep]
        conn.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(keep)}) "
                     f"VALUES ({', '.join('?' for _ in keep)})", values)
        n += 1
    return n


def seed_history(path: str | pathlib.Path, *, boundary_seq: int,
                 turns: Sequence[Mapping[str, Any]],
                 tool_calls: Sequence[Mapping[str, Any]] = (),
                 speaker_bindings: Sequence[Mapping[str, Any]] = (),
                 ledger: Sequence[Mapping[str, Any]] = (),
                 boundary_at: str = "") -> dict[str, int]:
    """Seed the store at `path` (created if new) with `turns` as they were:
    each row's OWN id, ts, session, role, source, run, speech outcome and
    marks; their runs' `tool_calls`; the speaker bindings that label his
    lines; the gateway ledger rows the tail reads (cut points, overheard
    tracks); and `state.day_boundary` at `boundary_seq`, REPLACING any
    boundary the copy carried. The day boundary is the one that held at the
    turn, so the reader takes what it took live -- the first defect was a
    copy whose boundary excluded every seeded line. Returns the counts."""
    path = pathlib.Path(path)
    with Store.open(path):
        pass
    conn = sqlite3.connect(path)
    try:
        counts = {
            "turns": _insert(conn, "turns", turns),
            "tool_calls": _insert(conn, "tool_calls", tool_calls),
            "speaker_bindings": _insert(conn, "speaker_bindings", speaker_bindings),
            "ledger": _insert(conn, "ledger", ledger),
        }
        at = boundary_at or "1970-01-01T00:00:00.000Z"
        record = {"at": at, "boundary_seq": int(boundary_seq)}
        conn.execute("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
                     "VALUES ('day_boundary', ?, ?, 'bench.724', ?)",
                     (at, at, json.dumps(record)))
        conn.commit()
    finally:
        conn.close()
    counts["boundary_seq"] = int(boundary_seq)
    return counts


def seed_turn(path: str | pathlib.Path, item: Mapping[str, Any], *,
              session: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """One replayed turn's history, seeded into the copy at `path` for the
    bench `session`: the dump's `history` (`dump.py`, 724) -- the day's rows
    with their own ids, the boundary that held -- with the session renamed;
    or, for a dump from before 724, the eight `before` lines with ids 1..n and
    boundary 0, so they are at least INSIDE the day. Returns the turns for
    `walk_day` (written one by one there, never here) and the counts."""
    hist = item.get("history")
    if isinstance(hist, Mapping):
        turns = [dict(t, session_id=session) for t in hist.get("turns") or ()]
        counts = seed_history(path, boundary_seq=int(hist.get("boundary_seq") or 0),
                              boundary_at=str(hist.get("boundary_at") or ""), turns=(),
                              tool_calls=hist.get("tool_calls") or (),
                              speaker_bindings=hist.get("speaker_bindings") or (),
                              ledger=hist.get("ledger") or ())
    else:
        turns = [{"id": i + 1, "ts": str(line.get("ts") or item.get("ts") or ""),
                  "writer": "bench.645", "session_id": session, "turn_seq": i + 1,
                  "role": line["role"], "text": line["text"],
                  "source": line.get("source") or ("voice" if line["role"] == "user"
                                                   else None)}
                 for i, line in enumerate(item.get("before") or ())]
        counts = seed_history(path, boundary_seq=0, turns=())
    counts["turns"] = len(turns)
    return turns, counts


def walk_day(path: str | pathlib.Path, assembler: Any, *, session: str,
             turns: Sequence[Mapping[str, Any]]) -> int:
    """Write `turns` into the seeded copy at `path` ONE ROW AT A TIME, in id
    order, refreshing `assembler`'s region for `session` at each of its runs'
    rows, at the row's own instant -- as the live brain did through the day.
    The region and the tail's hold are the PROCESS's state (a hold never
    moves back, a row the region took is never a tail line), so a single
    build over the finished day is not what the robot sent; this walk is.
    Returns the refreshes made."""
    conn = sqlite3.connect(path)
    n = 0
    try:
        for row in sorted(turns, key=lambda r: int(r.get("id") or 0)):
            _insert(conn, "turns", [row])
            conn.commit()
            if row.get("session_id") == session and row.get("run_id"):
                assembler.refresh_history(session, now=epoch(str(row.get("ts"))))
                n += 1
    finally:
        conn.close()
    return n


def visible(turns: Sequence[Mapping[str, Any]], boundary_seq: int) -> list[Mapping[str, Any]]:
    """The rows the history reader takes: `id > boundary_seq`."""
    return [r for r in turns if int(r.get("id") or 0) > int(boundary_seq)]


def epoch(ts: str) -> float:
    """The store's ISO stamp (`...Z`) as epoch seconds."""
    return datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()


def message_shas(messages: Sequence[Mapping[str, Any]]) -> list[str | None]:
    """Each message's sha as the `turn_request` row records it."""
    from brain.turn.rows import _message_digest

    return [_message_digest(m)["sha"] for m in messages]


def body_matches(row: Mapping[str, Any], *, messages: Sequence[Mapping[str, Any]],
                 tools: Sequence[Any]) -> dict[str, bool]:
    """Does a rebuilt request hash to the live row's system and whole-body sha?
    The body's other fields are the row's own (they are recorded whole)."""
    from brain.row_keys import system_sha
    from brain.turn.rows import body_sha

    body = body_sha(
        tier=str(row.get("tier")), messages=messages, tools=tools,
        max_tokens=row.get("max_tokens"), temperature=row.get("temperature"),
        stop=row.get("stop"), priority=int(row.get("priority") or 0),
        thinking=bool(row.get("thinking")), thinking_budget=row.get("thinking_budget"),
        continue_final_message=bool(row.get("continue_final_message")),
        sampling=row.get("sampling") or {})
    return {"system": system_sha(messages, tools) == row.get("system_sha"),
            "body": body == row.get("body_sha")}


def label(exact: bool) -> str:
    """The word a figure carries: `exact` only when matched, else `rebuilt`."""
    return EXACT if exact else REBUILT


def figure(text: str, exact: bool) -> str:
    """`text` with its label, the one way a bench prints a figure."""
    return f"{text} [{label(exact)}]"


def rows_label(rows: Iterable[Mapping[str, Any]]) -> str:
    """The label a set of bench rows' figures carry: `exact` only when EVERY
    row says its prompt was matched, else `rebuilt` (a row from before 724
    says nothing, and is rebuilt)."""
    listed = list(rows)
    return label(bool(listed) and all(r.get("prompt") == EXACT for r in listed))


def printer(rows: Iterable[Mapping[str, Any]]) -> Any:
    """A `print` for a bench's figures: every non-empty line it prints ends
    with the rows' label (`rows_label`), so no figure goes out unlabelled."""
    import builtins

    word = rows_label(rows)

    def say(*args: Any, **kwargs: Any) -> None:
        if args and any(str(a).strip() for a in args):
            args = (*args, f"[{word}]")
        builtins.print(*args, **kwargs)

    return say
