#!/usr/bin/env python3
"""BRIEF 952's bar: re-make the comprehend digest and the episode of given days, DRY.

For each day: the store is opened READ-ONLY (`Store.open_read_only`), the
day's corpus gathered as the night gathers it (`becoming.gather_corpus`), the
digest comprehended as the night does (`becoming.comprehend`: cited claims,
the overheard section apart, a split day joined by one final call, every
claim then read a second time against its rows (952r)), and the
episode built from it as `episodic.nightly` builds its text (summary, beats,
the digest's other fields, the claims and the overheard section; no thread
curation, which is not the episode's text). NOTHING IS STORED.

Every Tier A call carries the bench session `SESSION`, never the robot's.

The output JSON (`--out`) is one object per day: `date`, `ok`/`why`, `asked`
(calls, parts, joined, the drops by reason), `digest` (its plain fields),
`episode`, and `claims` and `overheard`, each claim `{field, name?, text,
cites: [{token, table, id, who, at (local), text (whole), overheard}]}` so a
reader judges each claim blind against the rows it CITES; and `dropped`,
every claim the Checker refused, `{field, name?, text (verbatim), reason,
cites_given}`, reason one of: uncited / cite not shown / about him without
his turn / person without ground / overheard only, outside the overheard
section / reached its length bound (cut) / second read: not in its rows /
second read: no verdict (`mind.cited.DROP_*`). 952r: `read` counts the
second read's verdicts (all / says_more / not_there / unread) and `cut_back`
lists each claim it cut back, before and after; the printed line per day
carries `read` beside `dropped`.

THE JOURNAL (`--journal PATH`): each finished day is appended as one JSON
line; a rerun with the same journal skips the days it holds.

    tools/remake_952_days.py --days 2026-12-03,2026-12-04 [--deadline S]
        [--journal P] [--out remake_952.json] [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as _dt
import json
import sys
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
#: The bench session the calls carry (CLAUDE.md: never the robot's).
SESSION = "bench952-remake-days"
CONSUMER = "tools.remake_952"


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


class BenchGateway:
    """The nightly gateway handle `call_json` expects (`complete_json`,
    blocking), over the brain's own async `ModelGateway` on a private loop:
    Tier A, tagged with the bench session. `deadline_s`, when given,
    replaces every call's own."""

    def __init__(self, gateway: Any, *, deadline_s: float | None = None) -> None:
        self.gateway = gateway
        self.deadline_s = deadline_s
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

    def complete_json(self, messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any],
                      *, schema_name: str = "response", max_tokens: int | None = None,
                      deadline_s: float | None = None, consumer: str = CONSUMER) -> Any:
        from brain.gateway import JsonRequest
        from brain.turn import sampling

        request = JsonRequest(
            tier="a", priority=2, deadline_s=self.deadline_s or deadline_s,
            tags={"consumer": f"{CONSUMER}:{consumer}", "session": SESSION,
                  "component": "bench"},
            messages=[dict(m) for m in messages], schema=dict(schema),
            schema_name=schema_name, max_tokens=max_tokens,
            **sampling.request_kwargs(sampling.JUDGING))
        future = asyncio.run_coroutine_threadsafe(self.gateway.complete_json(request),
                                                  self.loop)
        return future.result()

    def close(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)


def gateway_from(args: argparse.Namespace) -> Any:
    """The brain's own gateway client, both tiers on Tier A's address."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL") or URL
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key=env_value(args.env, "BRAIN_TIER_A_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def expand(items: Sequence[Mapping[str, Any]],
           rows: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Each claim with its cites as the rows they stand for."""
    out = []
    for item in items:
        cites = []
        for tok in item.get("cites") or ():
            row = rows.get(tok) or {}
            cites.append({"token": tok, "table": row.get("table"), "id": row.get("id"),
                          "who": row.get("who"), "at": row.get("at"),
                          "text": row.get("text"), "overheard": bool(row.get("overheard"))})
        out.append({**{k: v for k, v in item.items() if k != "cites"}, "cites": cites})
    return out


def episode_of(store: Any, digest: Any, day: _dt.date) -> dict[str, Any]:
    """The episode's text as `episodic.nightly` writes it, stored nowhere."""
    from mind.people import seen_on

    from mind import episodic

    marks = episodic.read_marks(store, day)
    detected = sorted(seen_on(store, day))
    kept, dropped = episodic.ground_people(digest, detected=detected,
                                           had_presence=bool(detected))
    beats = episodic.beats_for(digest, dropped=dropped, marks=marks)
    return {"date": day.isoformat(), "summary": digest.day_summary, "beats": beats,
            "who": kept, "texture": digest.emotional_texture,
            "learned": digest.reactions[:5],
            "digest_text": episodic.digest_text(digest, beats=beats),
            "claims": [dict(c) for c in digest.claims],
            "overheard": [dict(o) for o in digest.overheard]}


def remake(store: Any, gateway: Any, day: _dt.date) -> dict[str, Any]:
    """One day, re-made from the read-only store. Nothing is written."""
    from mind.digest import Digest
    from mind.nightly import Digest as Context

    from mind import becoming

    sections = becoming.gather_corpus(store, day)
    rows = (sections.get("log") or {}).get("rows") or {}
    ctx = Context(target_date=day, data={}, gateway=gateway)
    payload, why, asked = becoming.comprehend(ctx, sections, day, becoming.persona_note())
    asked = dict(asked)
    out: dict[str, Any] = {"date": day.isoformat(), "ok": payload is not None, "why": why,
                           "asked": {k: v for k, v in asked.items()
                                     if k not in ("dropped_claims", "cut_back")},
                           #: 952r (1): the second read's verdicts per day,
                           #: beside the drops by reason, and each claim it
                           #: cut back, before and after.
                           "read": dict(asked.get("read") or {}),
                           "cut_back": list(asked.get("cut_back") or ()),
                           #: Planning's change: every claim the Checker dropped,
                           #: verbatim, with its reason and the cites it wrote.
                           "dropped": list(asked.get("dropped_claims") or ())}
    if payload is None:
        return out
    digest = Digest.coerce(payload, date=day.isoformat())
    out["digest"] = {k: v for k, v in digest.to_payload().items()
                     if k not in ("claims", "overheard")}
    out["episode"] = episode_of(store, digest, day)
    out["claims"] = expand(digest.claims, rows)
    out["overheard"] = expand(digest.overheard, rows)
    return out


def read_journal(path: str | None) -> dict[str, dict[str, Any]]:
    if not path or not Path(path).exists():
        return {}
    done: dict[str, dict[str, Any]] = {}
    for line in Path(path).read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("date") and row.get("ok"):
            done[str(row["date"])] = row
    return done


def run(db: str, days: Sequence[_dt.date], gateway: Any, *,
        journal: str | None = None) -> list[dict[str, Any]]:
    from brain.store import Store

    done = read_journal(journal)
    out: list[dict[str, Any]] = []
    with Store.open_read_only(db) as store:
        for day in days:
            if day.isoformat() in done:
                out.append(done[day.isoformat()])
                continue
            made = remake(store, gateway, day)
            out.append(made)
            if journal and made.get("ok"):
                with open(journal, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(made, ensure_ascii=False) + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--days", required=True, help="comma-separated robot days, YYYY-MM-DD")
    ap.add_argument("--deadline", type=float, default=None,
                    help="seconds, every Tier A call's deadline (default: the call's own)")
    ap.add_argument("--journal", default="", help="append-only JSONL of finished days; "
                    "a rerun with the same path skips them")
    ap.add_argument("--out", default="remake_952.json")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    days = [_dt.date.fromisoformat(d.strip()) for d in args.days.split(",") if d.strip()]
    gateway = BenchGateway(gateway_from(args), deadline_s=args.deadline)
    try:
        result = run(args.db, days, gateway, journal=args.journal or None)
    finally:
        gateway.close()
    Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    for day in result:
        print(json.dumps({"date": day.get("date"), "ok": day.get("ok"), "why": day.get("why"),
                          "claims": len(day.get("claims") or ()),
                          "overheard": len(day.get("overheard") or ()),
                          "read": (day.get("asked") or {}).get("read"),
                          "dropped": (day.get("asked") or {}).get("dropped")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
