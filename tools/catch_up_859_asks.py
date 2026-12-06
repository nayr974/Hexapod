#!/usr/bin/env python3
"""Brief 859: his asks to think something over, caught up over past turns.

personality.md 4 and 3.4. The backstop (`mind.asked.backstop`, the mind
loop's residents tick) reads his turns after their reply from its cursor on,
and seeds that cursor at his newest turn on first sight, so an ask made
before it ran -- or during an outage -- is never judged by it. This tool runs
THE SAME JUDGEMENT (`mind.asked.plan_turns`, `apply_plan`) over his turns in
a window: each long-tail ask (`asked.is_ask`) whose run kept no item gets
one, citing the turn; a bare "just think it over" joins the open item of
the same exchange. The live cursor is not moved.

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`):
it prints each ask it would keep (opened or joined) with the turn, its time
and his words, and N, the items it would open. `--apply --expect N` plans
again on the writable store and refuses unless N matches.

BRIEF 859b: `--subjects` derives each ask's subject (one short line naming
what he asked, from the exchange) by the live route's own call
(`brain.mind_loop.residents.derive_asked_subjects`): one Tier B call per ask
at the ambient priority, yielding to his voice as 725's backlog does (the
brain's speech-onset file; refused if it cannot be read). Asks with no
subject, or those named by `--id` again. The dry run (default) reads the store
read-only and prints the subjects it would write; `--apply` writes them. The
tiers' addresses come from the brain's env file by its own parser.

USAGE
    tools/catch_up_859_asks.py --since ISO [--until ISO] [--session reachy]
                               [--db PATH] [--json] [--apply --expect N]
    tools/catch_up_859_asks.py --subjects [--id t55029 ...] [--env-file PATH]
                               [--db PATH] [--apply]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = Path.home() / ".config/hexapod/brain.env"
SCAN = 5000


def his_turns(store: Any, *, since: str, until: str | None, session: str) -> list[dict]:
    """The session's `user` turns in [since, until], oldest first (the plan
    keeps only his words: `common.is_his_words`)."""
    ts: dict[str, Any] = {">=": since}
    if until:
        ts["<="] = until
    return [dict(r) for r in store.query(
        "turns", where={"session_id": session, "role": "user", "ts": ts},
        order="id asc", limit=SCAN)]


def plan(store: Any, *, since: str, until: str | None, session: str,
         now: float) -> dict[str, Any]:
    from mind import asked

    state = asked.copy_state(store)
    rows = his_turns(store, since=since, until=until, session=session)
    actions, last = asked.plan_turns(store, state, rows, now=now)
    return {"turns": len(rows), "last_judged": last, "actions": actions,
            "opened": sum(1 for a in actions if a["outcome"] == "opened"),
            "joined": sum(1 for a in actions if a["outcome"] == "joined")}


def words(dry: dict[str, Any]) -> str:
    out = [f"his turns judged: {dry['turns']}"]
    for a in dry["actions"]:
        out.append(f"  {a['outcome']:7} asked.{a['id']}  turn {a['turn']} at {a['at']}: "
                   f"{a['kw']['what']!r}")
    out.append(f"N (items opened) = {dry['opened']}; joined = {dry['joined']}")
    return "\n".join(out)


def _backlog_725() -> Any:
    """725's gateway builder and voice yield, by path (`tools/` is no package)."""
    import importlib.util

    path = Path(__file__).resolve().parent / "answer_backlog_725.py"
    spec = importlib.util.spec_from_file_location("answer_backlog_725", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def subjects(*, db: str, env_file: str, ids: list[str], apply: bool,
                   gateway: Any = None, call: Any = None) -> dict[str, Any]:
    """BRIEF 859b (2): the asks' subjects by the live route. `gateway` and
    `call` are the tests' seam; on the box both come from 725's tool."""
    from brain.mind_loop.residents import derive_asked_subjects
    from brain.store import Store

    if gateway is None:
        mod = _backlog_725()
        gateway, _session, env = mod.gateway(Path(env_file).expanduser())
        reader = mod.onset_reader(env)
        from perception.speech_onset import NOT_BUSY_UNREADABLE

        if reader.read().reason == NOT_BUSY_UNREADABLE:
            raise SystemExit(f"the brain's speech-onset file {reader.path} cannot be "
                             "read: refused, a call that cannot see the voice does not run")
        call = mod.VoiceYield(gateway, reader).call
    opener = Store.open if apply else Store.open_read_only
    with opener(db) as store:
        got = await derive_asked_subjects(store, gateway, time.time(), ids=ids,
                                          limit=10_000, apply=apply, call=call)
    return {"dry_run": not apply, "subjects": got}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--since", default=None, help="ISO stamp, e.g. 2026-12-06T19:29:00Z")
    ap.add_argument("--subjects", action="store_true",
                    help="859b: derive the asks' subjects (Tier B, ambient)")
    ap.add_argument("--id", dest="ids", action="append", default=[],
                    help="with --subjects: an ask's id to derive again (repeatable)")
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--until", default=None, help="ISO stamp (default: now)")
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's count; required to apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    if args.subjects:
        import asyncio

        out = asyncio.run(subjects(db=args.db, env_file=args.env_file, ids=args.ids,
                                   apply=args.apply))
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 0
    if not args.since:
        print("refused: --since is required (or --subjects)", file=sys.stderr)
        return 2

    now = time.time()
    with Store.open_read_only(args.db) as store:
        dry = plan(store, since=args.since, until=args.until, session=args.session, now=now)
    if not args.apply:
        shown = {k: v for k, v in dry.items() if k != "actions"}
        shown["actions"] = [{k: v for k, v in a.items() if k != "kw"} for a in dry["actions"]]
        print(json.dumps({"dry_run": True, **shown}, indent=1, ensure_ascii=False)
              if args.json else words(dry))
        return 0
    if args.expect is None:
        print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
        return 2
    from mind import asked

    with Store.open(args.db) as store:
        again = plan(store, since=args.since, until=args.until, session=args.session, now=now)
        if again["opened"] != int(args.expect):
            print(f"refused: the plan opens {again['opened']}, not --expect {args.expect}",
                  file=sys.stderr)
            return 3
        wrote = asked.apply_plan(store, again["actions"])
    print(json.dumps({"dry_run": False, "opened": again["opened"], "joined": again["joined"],
                      "written": wrote is not None,
                      "items": [a["id"] for a in again["actions"]]}, indent=1))
    return 0 if (wrote is not None or not again["actions"]) else 4


if __name__ == "__main__":
    sys.exit(main())
