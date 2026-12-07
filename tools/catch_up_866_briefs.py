#!/usr/bin/env python3
"""Brief 866 (1): the short form, `brief`, for the positions held before it.

personality.md 5.3 (the position paragraph) and 7.2; decision 374. From 866
the FORM call writes `brief` (one or two sentences, at most 240 characters)
and a revising TEST rewrites it; a TESTED page's view rides beside its card
only through it ("What I think: <brief>"). A position held before 866 has
none, so it rides nothing; this tool writes it, in three steps.

THE POSITIONS: every live page (not merged, not forgotten) holding a
position, whatever its state (an untested one rides nothing, but a test that
holds it writes no brief, so it needs one too), by page id.

--dry (the default): lists them, each with its state, claim and whether it
    holds a brief. The store is opened READ-ONLY; nothing is written.

--draft [OUT]: ONE ambient Tier A JSON call per position (the tier FORM uses,
    `position_pass.gateway_ask`, sampled THINKING, priority 1) with a BENCH
    session id (`BENCH_SESSION`), never the robot's: the soul the 865 prompt
    opens with (`bootstrap.soul_section` over the prompts the brain loads,
    its override included), `position.BRIEF_SYSTEM`, and the stored view; NO
    state line, no conversation, no tool. Before each call it prints the
    seconds since his last voice turn. The store is opened READ-ONLY. The
    briefs go to OUT, or `DRAFT_DIR/briefs-<UTC stamp>.json`; its path is
    printed. A brief over 240 characters is kept in the file as refused
    (`raw`) with an empty `brief`, and is not applied.

--apply FILE --expect N: REFUSED while `brain.service` is active, and
    REFUSED unless the file holds exactly N briefs to write, each within the
    bound. Each is written by `position.write_brief`: `brief` on the position
    and nothing else, only when the position is still the one drafted on (its
    `call`), and ONE `page.position` ledger row (`what: "brief"`). Nothing is
    deleted.

USAGE
    tools/catch_up_866_briefs.py [--dry] [--db PATH]
    tools/catch_up_866_briefs.py --draft [OUT] [--db PATH] [--tier-a-url URL]
        [--env-file PATH]
    tools/catch_up_866_briefs.py --apply FILE --expect N [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = Path.home() / ".config/hexapod/brain.env"
DRAFT_DIR = Path.home() / "build/catch_up_866"
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
BY = "catch_up_866"
BRAIN_UNIT = "brain.service"
#: The calls' session: a bench one, never the robot's (CLAUDE.md).
BENCH_SESSION = "bench-866"
LIVE_SESSION = "reachy"
CONSUMER = "catch_up_866.brief"
MAX_TOKENS = 300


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


# ------------------------------------------------------------- the positions


def held_positions(store: Any) -> list[dict[str, Any]]:
    """Every live page holding a position, by id: `{page, name, state, call,
    claim, has_brief}`. Reads only."""
    from mind import pages
    from mind import position as P

    out = []
    for page in pages.all_pages(store):
        held = page.get(P.FIELD)
        if (not isinstance(held, Mapping) or not held.get("claim")
                or page.get("merged_into") or page.get("forgotten")):
            continue
        out.append({"page": str(page.get("id") or ""), "name": page.get("name"),
                    "state": held.get("state"), "call": held.get("call"),
                    "claim": held.get("claim"),
                    "has_brief": bool(P.read_brief(held.get(P.BRIEF_FIELD)))})
    return sorted(out, key=lambda r: r["page"])


def dry(db: str) -> dict[str, Any]:
    from brain.store import Store

    with Store.open_read_only(db) as store:
        found = held_positions(store)
    return {"positions": found, "count": len(found),
            "tested": sum(1 for r in found if r["state"] in ("held", "revised"))}


def since_his_voice(store: Any, now: float) -> float | None:
    """Seconds since his last voice turn on the live session, or None."""
    from mind.common import epoch

    rows = store.query("turns", where={"session_id": LIVE_SESSION, "role": "user",
                                       "source": "voice"}, order="id desc", limit=1)
    at = epoch(rows[0].get("ts")) if rows else None
    return None if at is None else round(now - float(at), 1)


# ------------------------------------------------------------- the draft


def soul() -> str:
    """The soul's section as the mull carries it: the prompts the brain loads
    (the state dir's override first), `bootstrap.soul_section`."""
    from brain.context import bootstrap
    from brain.tools.camera import prompt_variables

    return bootstrap.soul_section(bootstrap.load_bootstrap(PROMPTS), prompt_variables(None))


def gateway(url: str, model: str) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


async def ask_brief(ask: Any, page: Mapping[str, Any], position: Mapping[str, Any],
                    self_block: str) -> str:
    """ONE call: the reply's `brief`, as said (unchecked)."""
    from mind import position as P

    got = await ask(P.brief_messages(page, position, self_block=self_block), P.BRIEF_SCHEMA,
                    schema_name="position_brief", consumer=CONSUMER, max_tokens=MAX_TOKENS)
    return " ".join(str((got or {}).get("brief") or "").split())


def draft(db: str, out: str | None, *, url: str, model: str, ask: Any = None,
          self_block: str | None = None) -> dict[str, Any]:
    """Read, one call per position, the briefs written to a file. `ask`
    (tests) stands in for the gateway's."""
    from brain.mind_loop import position_pass
    from brain.store import Store
    from mind.common import iso

    from mind import pages
    from mind import position as P

    with Store.open_read_only(db) as store:
        found = held_positions(store)
        loaded = {r["page"]: pages.load_page(store, r["page"]) for r in found}
    head = soul() if self_block is None else self_block
    if not head:
        raise SystemExit("refused: no soul section loaded; nothing asked")
    started = time.time()

    async def run() -> list[dict[str, Any]]:
        gw = None
        call = ask
        if call is None:
            if not url:
                raise SystemExit("refused: no Tier A address (--tier-a-url, or "
                                 "BRAIN_TIER_A_URL in the env file)")
            gw = gateway(url, model)
            call = position_pass.gateway_ask(gw, session_id=BENCH_SESSION)
        rows = []
        try:
            for r in found:
                page = loaded[r["page"]] or {}
                with Store.open_read_only(db) as store:
                    quiet = since_his_voice(store, time.time())
                print(f"{iso(time.time())} {r['page']}: {quiet} s since his last voice "
                      "turn; asking", flush=True)
                raw = await ask_brief(call, page, page.get(P.FIELD) or {}, head)
                brief = P.read_brief(raw)
                rows.append({**r, "brief": brief, "chars": len(raw),
                             **({} if brief else {"raw": raw, "refused": True})})
        finally:
            if gw is not None:
                await gw.aclose()
        return rows

    briefs = asyncio.run(run())
    path = Path(out) if out else DRAFT_DIR / f"briefs-{iso(started)[:19].replace(':', '')}Z.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"drafted_at": iso(started), "session_id": BENCH_SESSION, "tier": "a",
              "soul_chars": len(head), "briefs": briefs,
              "to_write": sum(1 for b in briefs if b["brief"])}
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return {**record, "path": str(path)}


# ------------------------------------------------------------- apply


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def write_briefs(store: Any, record: Mapping[str, Any], *, expect: int, now: float
                 ) -> dict[str, Any]:
    """Every drafted brief written, REFUSED before any write unless there are
    exactly `expect` and each is within the bound."""
    from mind import position as P

    todo = [b for b in record.get("briefs") or () if str(b.get("brief") or "").strip()]
    bad = [b.get("page") for b in todo if not P.read_brief(b.get("brief"))]
    if bad:
        raise SystemExit(f"refused: briefs over {P.BRIEF_CHARS} characters: {bad}")
    if len(todo) != expect:
        raise SystemExit(f"refused: {len(todo)} briefs in the file, --expect {expect}")
    done = [str(b["page"]) for b in todo
            if P.write_brief(store, str(b["page"]), str(b["brief"]), now=now, by=BY,
                             expect_call=str(b.get("call") or ""))]
    if len(done) != expect:
        raise SystemExit(f"stopped: {len(done)} of {expect} written: {done}")
    return {"written": done}


def apply(db: str, draft_file: str, *, expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the page rows")
    record = json.loads(Path(draft_file).read_text())
    with Store.open(db) as store:
        return write_briefs(store, record, expect=expect, now=now)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="list only (the default)")
    mode.add_argument("--draft", nargs="?", const="", default=None, metavar="OUT")
    mode.add_argument("--apply", default=None, metavar="FILE")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--tier-a-url", default=None)
    ap.add_argument("--env-file", default=str(ENV_FILE))
    args = ap.parse_args(argv)
    if args.apply is not None:
        if args.expect is None:
            ap.error("--apply needs --expect N (the draft's to_write count)")
        out = apply(args.db, args.apply, expect=args.expect, now=time.time())
    elif args.draft is not None:
        env = Path(args.env_file)
        url = args.tier_a_url or env_value(env, "BRAIN_TIER_A_URL")
        model = env_value(env, "BRAIN_TIER_A_MODEL") or "tier-a"
        got = draft(args.db, args.draft or None, url=url, model=model)
        out = {k: got[k] for k in ("path", "drafted_at", "session_id", "to_write")}
        out["briefs"] = [{k: b.get(k) for k in ("page", "state", "brief", "refused")}
                         for b in got["briefs"]]
    else:
        out = dry(args.db)
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
