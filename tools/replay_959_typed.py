#!/usr/bin/env python3
"""Brief 959's replay: his typed turns asked again with the old rendering and the new.

For each of his TYPED (`web`) turn ids on the live session, the reply's
context is rebuilt as it stood at that turn -- the session's `turns` rows up
to and including it, split into the history region and the conversation's
tail by the brain's own `tail_start`, rendered by the brain's own renderers
(`SessionHistory`, `tail_lines`, `tail_messages`, `assembly.his_words_line`)
-- and Tier A is asked TWICE on a bench session (`SESSION`, never 'reachy'):

  old  the pre-959 bytes: no standing sentence (`mind.common.TYPED_LINE`
       taken out of the prefix) and no `(typed)` mark (each typed row of his
       rendered as the voice row it was indistinguishable from before 959);
  new  this tree's: the sentence in the sealed prelude, his typed lines marked.

Each pair is written verbatim side by side with the turn and the voice turn
of his before it. NOTHING IS STORED: the store is opened read-only
(`Store.open_read_only`) and the gateway client has no store, so no ledger
row is written.

What is REBUILT, not recovered (no past prompt is kept): the identity files
(this box's, overrides included) and the prelude are read NOW, not as they
stood at the turn; the live tail blocks (room, Self, recall, the directive)
are not rendered -- only `## Now` at the turn's instant and the conversation
itself; no tools are offered. Both arms share every one of those, so the pair
differs by 959 alone.

TURN SELECTION (no `--turns`): his web turns on the live session since
`--since` that came within `--window` seconds after a voice turn of his
(`select_turns`).

USAGE (on gx10-1, from the tree that carries 959)
    tools/replay_959_typed.py --out OUT.json [--turns ID ...]
        [--since 2026-12-04T16:00:00Z] [--window 60] [--db PATH] [--env PATH]
        [--url URL] [--prompts DIR] [--rows N]
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as _dt
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

#: The bench session: never his ('reachy').
SESSION = "bench-959"
LIVE_SESSION = "reachy"
CONSUMER = "bench.959"
SINCE = "2026-12-04T16:00:00Z"
WINDOW_S = 60.0
#: How many of the session's rows up to the turn are read for its context.
ROWS = 120
BLOCK = 1600
DEADLINE_S = 120.0
MAX_TOKENS = 400
WEB, VOICE = "web", "voice"


def _at(row: Mapping[str, Any]) -> float | None:
    from mind.common import epoch

    return epoch(row.get("ts"))


def select_turns(rows: Sequence[Mapping[str, Any]], *, since: float,
                 window_s: float = WINDOW_S) -> list[tuple[int, int]]:
    """`(typed turn id, the voice turn before it)` for each of his web turns at
    or after `since` that came within `window_s` after a voice turn of his
    (the newest voice turn before it). `rows` are his user rows, any order.
    PURE."""
    his = sorted((r for r in rows if r.get("role") == "user"
                  and r.get("source") in (WEB, VOICE) and _at(r) is not None),
                 key=lambda r: int(r["id"]))
    out: list[tuple[int, int]] = []
    last_voice: Mapping[str, Any] | None = None
    for row in his:
        at = float(_at(row) or 0.0)
        if row.get("source") == VOICE:
            last_voice = row
            continue
        if at < since or last_voice is None:
            continue
        gap = at - float(_at(last_voice) or 0.0)
        if 0.0 <= gap <= window_s:
            out.append((int(row["id"]), int(last_voice["id"])))
    return out


def old_prefix(prefix: str) -> str:
    """The prefix without 959's standing sentence."""
    from mind.common import TYPED_LINE

    return prefix.replace("\n\n" + TYPED_LINE, "").replace(TYPED_LINE, "")


def old_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The rows as the pre-959 renderers saw them: his typed rows rendered as
    the voice rows they were indistinguishable from (no mark, no name)."""
    return [{**r, "source": VOICE} if r.get("role") == "user" and r.get("source") == WEB
            else dict(r) for r in rows]


def _speaker(row: Mapping[str, Any]) -> str | None:
    from brain.context.history import SPEAKER_LABEL_KEY

    return (str(row.get(SPEAKER_LABEL_KEY) or "") or str(row.get("speaker") or "")) or None


def arm_messages(prefix: str, rows: Sequence[Mapping[str, Any]], *, new: bool,
                 tz: str = "", robot_label: str = "") -> list[dict[str, Any]]:
    """The reply's messages for the LAST row of `rows` (his turn; the rows are
    the session's, oldest first, labelled), in the `new` or the old rendering.
    PURE: the brain's renderers over the rows handed in."""
    from brain.context import history as H
    from brain.context.assembly import his_words_line
    from brain.context.blocks import render_now
    from mind.common import DEFAULT_TZ

    tz = tz or DEFAULT_TZ
    robot = robot_label or H.DEFAULT_ROBOT_LABEL
    rows = [dict(r) for r in rows] if new else old_rows(rows)
    prefix = prefix if new else old_prefix(prefix)
    turn, before = rows[-1], rows[:-1]
    at = float(_at(turn) or time.time())
    start = H.tail_start(rows, now=at, robot_label=robot)
    region = H.SessionHistory(SESSION, block=BLOCK, tz=ZoneInfo(tz), robot_label=robot,
                              layout=H.LAYOUT_PER_TURN)
    region.append_rows([r for r in before if int(r.get("id") or 0) < start])
    lines_text = region.lines_text()
    system = prefix + ("\n\n" + lines_text if lines_text else "")
    lines = H.tail_lines([r for r in before if int(r.get("id") or 0) >= start] + [turn],
                         robot_label=robot)
    hand = H.in_hand(lines)
    tail, owed = H.tail_messages(lines[:len(lines) - hand] if hand else lines)
    typed = new and turn.get("source") == WEB
    words = his_words_line(str(turn.get("text") or ""), _speaker(turn), typed=typed)
    said = "\n".join(t for t in (owed, words) if t)
    if tail and tail[-1]["role"] == "user":
        said = f"{tail.pop()['content']}\n{said}"
    return [{"role": "system", "content": system}, *tail,
            {"role": "user", "content": f"{render_now(at, tz)}\n\n{said}"}]


def _view(row: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {"id": row.get("id"), "ts": row.get("ts"), "source": row.get("source"),
            "text": row.get("text")}


async def ask(gw: Any, messages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """ONE Tier A call on the bench session, thinking off. Never raises."""
    from brain.gateway import AMBIENT_PRIORITY, CompletionRequest

    req = CompletionRequest(
        tier="a", priority=AMBIENT_PRIORITY, deadline_s=DEADLINE_S,
        messages=[dict(m) for m in messages], max_tokens=MAX_TOKENS, thinking=False,
        tags={"consumer": CONSUMER, "component": "bench", "session_id": SESSION})
    t0 = time.monotonic()
    try:
        done = await gw.complete(req)
    except Exception as exc:  # noqa: BLE001 - a failed call is a row of the output
        return {"reply": None, "error": f"{type(exc).__name__}: {exc}",
                "ms": round((time.monotonic() - t0) * 1000.0, 1)}
    return {"reply": getattr(done, "text", None), "error": None,
            "ms": round((time.monotonic() - t0) * 1000.0, 1)}


def _session_rows(store: Any, row: Mapping[str, Any], limit: int) -> list[Mapping[str, Any]]:
    from brain.context.history import HistorySource

    rows = list(reversed(store.query(
        "turns", where={"session_id": row.get("session_id"), "id": {"<=": int(row["id"])}},
        order="id desc", limit=limit) or []))
    try:
        return HistorySource(store).labelled(rows)
    except Exception:  # noqa: BLE001 - unlabelled is the tag, as the brain falls back
        return rows


async def replay(store: Any, gw: Any, ids: Sequence[int], *, prefix: str,
                 prelude: str = "", rows: int = ROWS) -> list[dict[str, Any]]:
    """Each typed turn asked old then new; one record per turn. Reads only."""
    full = prefix + ("\n\n" + prelude if prelude else "")
    out: list[dict[str, Any]] = []
    for tid in ids:
        found = store.query("turns", where={"id": int(tid)}, limit=1)
        if not found:
            out.append({"turn": {"id": int(tid)}, "error": "no such turn"})
            continue
        turn = found[0]
        if turn.get("session_id") != LIVE_SESSION or turn.get("source") != WEB:
            out.append({"turn": _view(turn), "error": "not his typed turn on the live session"})
            continue
        session = _session_rows(store, turn, rows)
        voice = next((r for r in reversed(session[:-1]) if r.get("role") == "user"
                      and r.get("source") == VOICE), None)
        record: dict[str, Any] = {"turn": _view(turn), "voice_before": _view(voice)}
        for arm, new in (("old", False), ("new", True)):
            messages = arm_messages(full, session, new=new)
            last = str(messages[-1]["content"])
            record[arm] = {**await ask(gw, messages),
                           "last_line": last.rsplit("\n", 1)[-1],
                           "last_message": last,
                           "system_chars": len(str(messages[0]["content"])),
                           "messages": len(messages)}
        out.append(record)
    return out


def main(argv: list[str] | None = None) -> int:
    import catch_up_935_links as C

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--turns", nargs="*", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--window", type=float, default=WINDOW_S)
    ap.add_argument("--db", default=str(C.DB))
    ap.add_argument("--env", default=str(C.ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--prompts", default=str(HERE.parent / "prompts"))
    ap.add_argument("--rows", type=int, default=ROWS)
    args = ap.parse_args(argv)
    from brain.context.bootstrap import load_bootstrap, render_bootstrap
    from brain.context.prelude import prelude_for_store
    from brain.store import Store
    from mind.common import epoch

    gw = C.gateway_from(args)
    with Store.open_read_only(args.db) as store:
        ids = list(args.turns or [])
        if not ids:
            since = float(epoch(args.since) or 0.0)
            #: From one window earlier, so a voice turn just before `since` counts.
            floor = _dt.datetime.fromtimestamp(since - args.window, _dt.UTC).isoformat(
                timespec="milliseconds").replace("+00:00", "Z")
            his = []
            for source in (VOICE, WEB):
                his += store.query("turns", where={"session_id": LIVE_SESSION,
                                                   "role": "user", "source": source,
                                                   "ts": {">=": floor}},
                                   order="id", limit=20000) or []
            ids = [t for t, _v in select_turns(his, since=since, window_s=args.window)]
        print(json.dumps({"turns": ids}), file=sys.stderr)
        prefix = render_bootstrap(load_bootstrap(args.prompts))
        prelude = prelude_for_store(store).text
        records = asyncio.run(replay(store, gw, ids, prefix=prefix, prelude=prelude,
                                     rows=args.rows))
    Path(args.out).write_text(json.dumps({"since": args.since, "window_s": args.window,
                                          "session": SESSION, "turns": records},
                                         ensure_ascii=False, indent=1))
    print(json.dumps({"written": args.out, "pairs": len(records)}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
