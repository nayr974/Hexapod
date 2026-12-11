#!/usr/bin/env python3
"""Brief 930 (b): the cull. The tastes held now, judged for their origin; the
caught ones retired by row. Nothing is deleted.

Decision 391, Ryan: "yes, let's cull that list - I'd rather them not be
recorded". personality.md 5.3 (tastes): the robot's likes are its own, not
mirrored. The judgement is the miner's own at the write (`mind.taste_origin`:
the evidence by row, `SCHEMA`, `check`; the request `brain.mind_loop.
taste_verdict.origin_request`): OWN, SHARED or CAUGHT, every cited row checked
to exist and be of the kind claimed; a judgement that fails the check is
REFUSED and is never a retirement.

What is judged: every `mind.taste` target not retired, and every active
`mind.opinions` row not retired (`taste_origin.held`). For a held taste its
own row and its opinion are what is being judged, so they are not its own
grounds; its evidence is his turns before its first verdict, his facts, its
own earlier lines, findings, positions and the soul.

The default is a DRY RUN: the store opened READ-ONLY (`Store.open_read_only`)
and the counts by class printed, with `--examples` (40) of each class
verbatim with their cited grounds. `--apply` judges again on the store and
RETIRES each caught one by row (`taste_origin.retire`: `retired` on the taste
row, `status: retired` on the opinion, a `taste.retired` ledger row, the
gated lines rebuilt); it is REFUSED while `brain.service` is active (the
brain holds the taste and opinion rows and would write over this).
IDEMPOTENT: a retired row is not held, so a second dry run after the apply
shows `to_retire: 0`.

Tier A: `--url`, else `BRAIN_TIER_A_URL` read (one name, a non-executing
parser) from `--env`, else `http://127.0.0.1:18300/v1` (gx10-1). Every call
is tagged with the bench session `SESSION`, never the robot's. The evidence
reads his turns in the robot's live session (`BRAIN_SESSION_ID` in `--env`,
else the loop's default) -- a read, never a turn.

THE JOURNAL (`--journal PATH`, brief 936's rider): each verdict is appended
to an append-only JSONL file as it is made (one line per judged item, its key
and verdict, flushed per line); a rerun with the same journal skips the items
it holds and reads their verdicts back, so a stop loses nothing and the final
output is a single run's. A line for an item no longer held is ignored; a
failed call is not journaled (it is asked again).

BRIEF 930b: the cap is reckoned on the reply as the engine writes it
(indented), so a reply at every bound is never cut; a judgement whose cite
the check refuses is asked again ONCE with the cite rule restated, and
refused twice is `undecided` (never retired). The same call answers
`names_a_thing` (the tool's own `TOOL_SCHEMA`; the write path's has no such
field). The output carries the FULL caught list by kind (`caught_by_kind`:
ungated / gated- / gated+ / opinion, each `target +/-`), every example
tagged with its kind, and `names_a_thing` counts by class and by kind with
`NAMES_NO` of the "no" by name.

USAGE
    tools/catch_up_930_taste_cull.py [--db PATH] [--env PATH] [--url URL] [--limit N]
        [--journal PATH]
    tools/catch_up_930_taste_cull.py --apply [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
BRAIN_UNIT = "brain.service"
#: The bench session the calls carry (CLAUDE.md: never the robot's).
SESSION = "bench930-taste-cull"
EXAMPLES = 40
CLASSES = ("own", "shared", "caught", "refused", "undecided", "failed")
#: BRIEF 930b: the kinds every held item is tagged with.
KINDS = ("ungated", "gated-", "gated+", "opinion")
#: BRIEF 930b: how many of the `names_a_thing` "no" are listed by name.
NAMES_NO = 40


def env_value(path: str | Path, name: str) -> str:
    """ONE name's value from an env file, by a non-executing parser."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        text = line.strip()
        if text.startswith("export "):
            text = text[len("export "):].strip()
        if text.startswith(f"{name}="):
            return text.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def gateway_from(args: argparse.Namespace) -> Any:
    """The brain's own gateway client, both tiers on Tier A's address."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL") or URL
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key=env_value(args.env, "BRAIN_TIER_A_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def live_session(env: str | Path) -> str:
    from brain.mind_loop.loop import MindConfig

    return env_value(env, "BRAIN_SESSION_ID") or MindConfig().session_id


def class_of(result: Mapping[str, Any]) -> str:
    if result.get("failed"):
        return "failed"
    if result.get("undecided"):
        return "undecided"
    if result.get("refused"):
        return "refused"
    return str(result.get("origin"))


def journal_key(item: Mapping[str, Any]) -> str:
    """The journal's key for a held item: `what` and `key` (a taste target
    and an opinion may share a key)."""
    return f"{item['what']}\t{item['key']}"


def read_journal(path: str | Path | None) -> dict[str, dict[str, Any]]:
    """THE RIDER: the verdicts already made, by `journal_key`. A missing file
    is empty; a line that does not parse (a stop mid-write) is skipped; the
    last line for a key wins."""
    out: dict[str, dict[str, Any]] = {}
    if not path:
        return out
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and isinstance(got.get("result"), dict) and got.get("key"):
            out[str(got["key"])] = got["result"]
    return out


async def judge_all(store: Any, gateway: Any, items: Sequence[dict[str, Any]], *,
                    session_id: str, journal: str | Path | None = None
                    ) -> list[dict[str, Any]]:
    """One origin judgement per held taste, in order. A call that fails is
    `failed` (never a retirement).

    THE RIDER (`journal`): each verdict is appended to the JSONL journal as
    it is made (`{key, result}`, flushed per line), and an item whose key the
    journal already holds is not judged again: its verdict is read back. A
    journal line for an item no longer held is ignored. A `failed` call is
    not journaled, so a resumed run asks it again."""
    from brain.mind_loop.taste_verdict import judge_origin

    from mind import taste_origin

    done = read_journal(journal)
    fh = open(journal, "a", encoding="utf-8") if journal else None  # noqa: SIM115
    out = []
    try:
        for item in items:
            key = journal_key(item)
            if key in done:
                out.append({**item, "result": done[key]})
                continue
            evidence = taste_origin.subject_evidence(store, item, session_id=session_id)
            try:
                #: BRIEF 930b: a refused cite asked again once; `names_a_thing`
                #: in the same call (the tool's own schema).
                result = await judge_origin(
                    gateway.complete_json, evidence, target=item["target"],
                    polarity=item["polarity"], line=item["line"], names=True,
                    tags={"consumer": "tools.catch_up_930", "session": SESSION})
            except Exception as exc:  # noqa: BLE001 - a failed call is counted, not retired
                result = {"origin": None, "grounds": [], "why": "",
                          "refused": "", "failed": f"{type(exc).__name__}: {exc}"[:200]}
            if fh is not None and not result.get("failed"):
                fh.write(json.dumps({"key": key, "result": result}, ensure_ascii=False) + "\n")
                fh.flush()
            out.append({**item, "result": result})
    finally:
        if fh is not None:
            fh.close()
    return out


def kind_of(item: Mapping[str, Any]) -> str:
    """BRIEF 930b: an item's kind, one of `KINDS`."""
    if item["what"] != "taste":
        return "opinion"
    return "gated+" if item["gated"] > 0 else "gated-" if item["gated"] < 0 else "ungated"


def signed(item: Mapping[str, Any]) -> str:
    """BRIEF 930b: the target with its sign, `jazz +`."""
    return f"{item['target']} {'+' if item['polarity'] > 0 else '-'}"


def report(judged: Sequence[Mapping[str, Any]], *, examples: int) -> dict[str, Any]:
    """The counts by class and kind, `examples` of each class (each tagged
    with its kind), and (BRIEF 930b) the FULL caught list by kind and the
    `names_a_thing` counts by class and kind with `NAMES_NO` of the "no"."""
    by_class = {c: 0 for c in CLASSES}
    by_what: dict[str, dict[str, int]] = {}
    shown: dict[str, list[dict[str, Any]]] = {c: [] for c in CLASSES}
    caught: dict[str, list[str]] = {k: [] for k in KINDS}
    names_class: dict[str, dict[str, int]] = {}
    names_kind: dict[str, dict[str, int]] = {}
    names_no: list[dict[str, str]] = []
    for j in judged:
        c = class_of(j["result"])
        by_class[c] = by_class.get(c, 0) + 1
        kind = kind_of(j)
        what = f"taste:{kind}" if j["what"] == "taste" else "opinion"
        by_what.setdefault(what, {}).setdefault(c, 0)
        by_what[what][c] += 1
        if c == "caught":
            caught[kind].append(signed(j))
        named = j["result"].get("names_a_thing")
        if named in ("yes", "no"):
            for table, at in ((names_class, c), (names_kind, kind)):
                table.setdefault(at, {"yes": 0, "no": 0})[named] += 1
            if named == "no" and len(names_no) < NAMES_NO:
                names_no.append({"target": signed(j), "kind": kind})
        if len(shown.setdefault(c, [])) < examples:
            r = j["result"]
            shown[c].append({"kind": kind, "what": j["what"], "key": j["key"],
                             "target": j["target"], "names_a_thing": named,
                             "polarity": j["polarity"], "line": j["line"],
                             "why": r.get("why"), "refused": r.get("refused") or None,
                             "failed": r.get("failed"),
                             "grounds": [f"{g['kind']} {g['ref']}: {g['text']}"
                                         for g in r.get("grounds") or ()]})
    return {"held": len(judged), "by_class": by_class, "by_what": by_what,
            "to_retire": by_class["caught"], "caught_by_kind": caught,
            "names_a_thing": {"by_class": names_class, "by_kind": names_kind,
                              "no": names_no},
            "examples": shown}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


async def _run(store: Any, gateway: Any, *, apply: bool, now: float, session_id: str,
               limit: int | None, examples: int,
               journal: str | Path | None = None) -> dict[str, Any]:
    from mind import taste_origin

    items = taste_origin.held(store)
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id, journal=journal)
    out = {"dry_run": not apply, **report(judged, examples=examples)}
    if apply:
        out["retired"] = taste_origin.retire(store, judged, now=now)
    return out


def run(db: str, *, apply: bool, now: float, gateway: Any, session_id: str,
        limit: int | None = None, examples: int = EXAMPLES,
        active: Any = brain_active, journal: str | Path | None = None) -> dict[str, Any]:
    from brain.store import Store

    kw = {"apply": apply, "now": now, "session_id": session_id, "limit": limit,
          "examples": examples, "journal": journal}
    if not apply:
        with Store.open_read_only(db) as store:
            return asyncio.run(_run(store, gateway, **kw))
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste and opinion rows and would write over this")
    with Store.open(db) as store:
        return asyncio.run(_run(store, gateway, **kw))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--examples", type=int, default=EXAMPLES)
    ap.add_argument("--journal", default="", help="append-only JSONL of the verdicts made; "
                    "a rerun with the same path resumes from it")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, apply=args.apply, now=time.time(),
                         gateway=gateway_from(args), session_id=live_session(args.env),
                         limit=args.limit, examples=args.examples,
                         journal=args.journal or None),
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
