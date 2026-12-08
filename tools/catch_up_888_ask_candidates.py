#!/usr/bin/env python3
"""Brief 888: an ask's candidate list, seeded from the talk on it.

personality.md 4 (the ask paragraph), audit row 4.2. 888 keeps, on an ask,
each candidate the ask or the talk has put forward, once, with his latest word
on it and the turn it rests on (`mind.asked.CANDIDATES`), placed as his turns
happen by the exchange pass's ask part (`curiosity_answers.AskFold`). The live
ask t55029 was talked over for two days before that existed; this tool seeds
its list, by rows, deleting nothing.

THE READ. The ask's row, and every turn of his (`is_his_words`, not marked
overheard) on the robot's session since the ask was first asked, oldest first,
each as the exchange pass reads an exchange: the robot's line before, his
words, the robot's reply. An exchange the one matcher puts on the ask
(`mind.asked.talk_on`, with the list as it stands by then) gets THE SAME CALL
the live path makes (`AnswerJudge._call` with the ask's part alone, Tier B,
8 s), its request tagged with a BENCH session id (`BENCH_SESSION`): nothing is
written to the robot's session or any session. Each call is shown what a live
call is shown. A call that fails is asked again up to `ATTEMPTS` times; one
that never answers places his words and no candidate, and is counted.

PLANNING'S RULING (12-07), held by the live guard (`AskFold._grounded`,
`mind.asked.add_candidates`) and again here (`settle_words`): a candidate is
an answer to the ask's own question he or the robot put forward; the robot's
mention is `offered`, never more; `scrapped` only on his explicit rejection
by name, and no `running` at all (planning's fallback after the 12-08 run).
NOTHING FROM THE NOTES: the ask's notes are free text with no
structured candidates, and none is pulled out of them without a word list or
a model call, so the dry run seeds none from them (Rowan, named only in the
notes, is not on the list until the talk puts it forward).

--dry-run [--out PLAN]: the read and the calls; the plan (each placed
    exchange with its candidates, the list it ends with, the counts) printed,
    and written to PLAN when given. The store is opened READ-ONLY; nothing is
    written to it.
--apply PLAN: REFUSED while `brain.service` is active. The plan's placements
    are replayed on the row in memory first and the counts they make are
    asserted equal to the dry run's (and the ask's list and his words as the
    dry run found them) BEFORE the first write; then ONE row write
    (`mind.asked`) and one `asked.talk` ledger row per placed exchange (by
    `catch_up_888`). Nothing deleted.

Tier B is reached as the brain reaches it: `BRAIN_TIER_B_URL`,
`BRAIN_TIER_B_MODEL` and `BRAIN_TIER_B_KEY` from the brain's env file, ONE
NAME at a time by a parser that executes nothing and prints no value
(`--tier-b-url` overrides the address).

USAGE
    tools/catch_up_888_ask_candidates.py --dry-run [--out PLAN] [--id t55029] [--db PATH]
    tools/catch_up_888_ask_candidates.py --apply PLAN [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import dataclasses
import json
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = Path.home() / ".config/hexapod/brain.env"
DEFAULT_ID = "t55029"
SESSION = "reachy"
BY = "catch_up_888"
BRAIN_UNIT = "brain.service"
#: The calls' session: a bench one, never the robot's (CLAUDE.md).
BENCH_SESSION = "bench-888"
ATTEMPTS = 3
SAID_CHARS = 200


def env_value(path: Path, key: str) -> str:
    """ONE key, by name, out of a `KEY=value` env file: last assignment wins,
    nothing executed, no other line returned. "" when absent."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    value = ""
    for raw in lines:
        line = raw.strip()
        if line.startswith(f"{key}="):
            value = line[len(key) + 1:].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
    return value


class BenchGateway:
    """The brain's gateway, every request tagged with the bench session."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner

    async def complete_json(self, req: Any) -> Any:
        tags = {**dict(getattr(req, "tags", None) or {}), "session_id": BENCH_SESSION}
        return await self.inner.complete_json(dataclasses.replace(req, tags=tags))


def gateway(url: str, model: str, key: str) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model, api_key=key)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


# ------------------------------------------------------------- the read


def _said_after(rows: list[Mapping[str, Any]], k: int) -> str:
    """The robot's reply to his turn `rows[k]`: its run's line, else the
    robot's next line before his next turn."""
    from brain.mind_loop.curiosity_answers import _speech
    from mind.common import is_his_words

    his = rows[k]
    run = str(his.get("run_id") or "")
    nxt = ""
    for r in rows[k + 1:]:
        if is_his_words(r):
            break
        if r.get("role") == "assistant":
            if run and str(r.get("run_id") or "") == run:
                return _speech(r.get("text"))
            nxt = nxt or _speech(r.get("text"))
    return nxt


def settle_words(entries: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Planning's ruling, again: the robot's mention is offered, never more;
    nothing from the ask's own working. PURE."""
    out = []
    for entry in entries:
        e = dict(entry)
        if e.get("by") == "working":
            continue
        if e.get("by") == "robot":
            e["word"] = "offered"
        out.append(e)
    return out


def counts_of(item: Mapping[str, Any], placed: int) -> dict[str, Any]:
    from mind import asked

    cands = [c for c in item.get(asked.CANDIDATES) or () if isinstance(c, Mapping)]
    words: dict[str, int] = {}
    for c in cands:
        words[str(c.get("word"))] = words.get(str(c.get("word")), 0) + 1
    return {"placed": placed, "candidates": len(cands), "words": dict(sorted(words.items())),
            "his": len(item.get(asked.HIS) or ())}


def base_of(item: Mapping[str, Any]) -> dict[str, Any]:
    from mind import asked

    return {"candidates": sorted(asked.name_key(c.get("name"))
                                 for c in item.get(asked.CANDIDATES) or ()
                                 if isinstance(c, Mapping)),
            "his_turns": sorted(int(h.get("turn") or 0) for h in item.get(asked.HIS) or ()
                                if isinstance(h, Mapping))}


def replay(state: dict[str, Any], ident: str, placements: list[Mapping[str, Any]]) -> int:
    """The plan's placements on `state` (in place), as `place(on=)` places a
    live turn. The number placed. PURE but for `state`."""
    from mind import asked

    key = f"{asked.KEY_PREFIX}{ident}"
    placed = 0
    for p in placements:
        got, _ = asked.place(state, what="", on=key, turn=int(p["turn"]), said=str(p["heard"]),
                             candidates=list(p.get("candidates") or ()), at=float(p["at"]),
                             now=float(p["at"]), by=BY)
        placed += got == "placed"
    return placed


async def plan(store: Any, ident: str, gw: Any, *,
               sleep: Callable[[float], Any] = asyncio.sleep) -> dict[str, Any]:
    """The dry run: the read, the calls, the placements on a copy."""
    from brain.mind_loop.curiosity_answers import AnswerJudge, AskFold, robot_before
    from mind.common import epoch, is_his_words

    from mind import asked, subject, turn_marks

    state = asked.copy_state(store)
    item = asked.find(state, ident)
    if item is None:
        raise SystemExit(f"refused: no ask {ident}")
    base = base_of(item)
    key = asked.key_of(item)
    first = min([int(t) for t in item.get("turns") or () if int(t)] or [0])
    if not first:
        raise SystemExit(f"refused: ask {ident} cites no turn")
    lex = subject.lexicon(store)
    rows = [dict(r) for r in store.query(
        "turns", where={"session_id": SESSION, "id": {">=": first}}, order="id asc")]
    judge = AnswerJudge(store, gw, session_id=BENCH_SESSION)
    placements: list[dict[str, Any]] = []
    calls = failed = 0
    for k, row in enumerate(rows):
        if not is_his_words(row) or turn_marks.resolves_nothing(store, row):
            continue
        turn_id, heard = int(row["id"]), " ".join(str(row.get("text") or "").split())
        said = _said_after(rows, k)
        texts, _ = asked.talk_texts(store, session=SESSION, turn=turn_id)
        if not asked.talk_on({asked.ITEMS: [item]}, texts, reply=said, lexicon=lex):
            continue
        fold = AskFold(turn_id=turn_id, heard=heard,
                       asked=robot_before(store, SESSION, turn_id),
                       at=float(epoch(row.get("ts")) or 0.0), asks=((key, dict(item)),),
                       said=said)
        reply, error = None, "not asked"
        for attempt in range(ATTEMPTS):
            calls += 1
            try:
                reply, error = await judge._call(fold.asked, heard, said, [], 0,
                                                 ask=fold), None
                break
            except Exception as exc:  # noqa: BLE001 - counted, asked again
                error = f"{type(exc).__name__}: {exc}"[:160]
                await sleep(1.0 + attempt)
        failed += error is not None
        entries = settle_words(fold.entries(reply).get(0, [])) if error is None else []
        p = {"turn": turn_id, "at": fold.at, "heard": heard, "said": said[:SAID_CHARS],
             "candidates": entries, **({"error": error} if error else {})}
        placements.append(p)
        replay(state, ident, [p])
        item = asked.find(state, ident) or item
    return {"id": ident, "session_id": BENCH_SESSION, "base": base,
            "placements": placements, "calls": calls, "failed": failed,
            "counts": counts_of(item, len(placements)),
            "candidates": [{k: c.get(k) for k in ("name", "word", "by", "turn", "offered_turn",
                                                  "words")}
                           for c in item.get(asked.CANDIDATES) or ()]}


def dry_run(db: str, ident: str, out: str | None, *, gw: Any) -> dict[str, Any]:
    from brain.store import Store

    async def run() -> dict[str, Any]:
        try:
            with Store.open_read_only(db) as store:
                return await plan(store, ident, gw)
        finally:
            close = getattr(getattr(gw, "inner", None), "aclose", None)
            if close is not None:
                await close()

    got = asyncio.run(run())
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n")
    return got


# ------------------------------------------------------------- apply


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, plan_file: str, *, active: Callable[[], str] = brain_active
          ) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import cas_update

    from mind import asked

    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds mind.asked and would undo this")
    got = json.loads(Path(plan_file).read_text())
    ident = str(got.get("id") or "")
    placements = list(got.get("placements") or ())
    with Store.open(db) as store:
        dry = asked.copy_state(store)
        item = asked.find(dry, ident)
        if item is None:
            raise SystemExit(f"refused: no ask {ident}")
        if base_of(item) != got.get("base"):
            raise SystemExit("refused: the ask's list or his words changed since the dry run")
        placed = replay(dry, ident, placements)
        made = counts_of(asked.find(dry, ident) or {}, placed)
        if made != got.get("counts"):
            raise SystemExit(f"refused: the replay makes {made}, the dry run said "
                             f"{got.get('counts')}; nothing written")

        def op(state: dict[str, Any]) -> None:
            replay(state, ident, copy.deepcopy(placements))

        wrote = cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
        if wrote is None:
            raise SystemExit("refused: the row did not write")
        for p in placements:
            asked._ledger(store, {"event": asked.EV_TALK, "id": ident, "turn": p["turn"],
                                  "by": BY, "candidates": p.get("candidates") or []})
    return {"written": True, "id": ident, **made}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--id", default=DEFAULT_ID)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", default=None, metavar="PLAN")
    ap.add_argument("--out", default=None, metavar="PLAN")
    ap.add_argument("--tier-b-url", default=None)
    ap.add_argument("--env-file", default=str(ENV_FILE))
    args = ap.parse_args(argv)
    if args.apply is not None:
        print(json.dumps(apply(args.db, args.apply), indent=1))
        return 0
    env = Path(args.env_file)
    url = args.tier_b_url or env_value(env, "BRAIN_TIER_B_URL")
    if not url:
        raise SystemExit("refused: no Tier B address (--tier-b-url, or BRAIN_TIER_B_URL)")
    inner = gateway(url, env_value(env, "BRAIN_TIER_B_MODEL") or "tier-b",
                    env_value(env, "BRAIN_TIER_B_KEY"))
    got = dry_run(args.db, args.id, args.out, gw=BenchGateway(inner))
    print(json.dumps({k: got[k] for k in ("id", "session_id", "calls", "failed", "counts",
                                          "candidates")}, indent=1, ensure_ascii=False))
    for p in got["placements"]:
        print(json.dumps({"turn": p["turn"], "candidates": p["candidates"],
                          **({"error": p["error"]} if p.get("error") else {})},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
