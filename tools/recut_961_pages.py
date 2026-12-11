#!/usr/bin/env python3
"""BRIEF 961's check: re-cut the given pages' cards DRY with the new code.

For each page id (`--pages a,b,c`): the store is opened READ-ONLY
(`Store.open_read_only`), the page read as stored, and its card asked for
ONCE as the night asks it (`page_cards.ask_card`: the rows the writer is
shown, `rows_shown`, which no longer holds an overheard row; the frame; the
proposed links; the night's retry rules), on Tier A, every call tagged with
the BENCH session `SESSION`, never the robot's. The reply is read by the
night's own rules (`read_reply`, `stamp`) and the overheard section cut by
code (`cut_overheard`) ON A COPY of the page. NOTHING IS STORED: no ruling
applied, no row filed or unfiled, no version written.

NOT DONE (said per page): a digest the page is owed is not distilled first
(`digest_owed` says when the night would have); the writer is shown the
digests the page holds.

The output JSON (`--out`) is one object per page: `id`, `name`, `kind`,
`ok`/`why`, `ms`, `tries` (each call's why), `before` (the card as stored:
gist, summary, known lines), `card` (the new card: gist, summary, its
`standing` when no line is kept, known lines each with its refs and standing,
missing, unsure, names, the `not_about` rulings it WOULD apply, the refused
counts), `overheard` (the section: mark, items with ref, when and text),
`members` (EVERY member: ref, kind, `tag` told or heard as the 961 rule reads
it, its standing, held, whether the writer was shown it, and its text), and
`counts` (members, heard, shown).

    tools/recut_961_pages.py --pages the-number-one,code-review --out recut_961.json
        [--deadline S] [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import datetime as _dt
import json
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
#: The bench session the calls carry (CLAUDE.md: never the robot's).
SESSION = "bench961-recut-pages"
CONSUMER = "tools.recut_961"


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
    Tier A, tagged with the bench session (`tools/remake_952_days.py`'s)."""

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


def members_of(store: Any, page: Mapping[str, Any], shown: Sequence[Mapping[str, Any]],
               *, day: str) -> list[dict[str, Any]]:
    """Every member with its told/heard tag (961's rule: the standing set
    from its row's source), whether the writer was shown it, and its text."""
    from mind import page_cards, pages

    seen = {str(r["ref"]) for r in shown}
    out = []
    for m in pages.members(page):
        when, text = pages.member_text(store, m, day=day)
        out.append({"ref": m.get("ref"), "kind": m.get("kind"),
                    "tag": "heard" if page_cards.is_heard(m) else "told",
                    "standing": m.get("standing"), "held": m.get("held"),
                    "shown": str(m.get("ref")) in seen, "when": when, "text": text})
    return out


def before_of(page: Mapping[str, Any]) -> dict[str, Any]:
    from mind import page_cards

    return {"carded": page_cards.has_card(page), "gist": page.get("gist") or "",
            "summary": page.get("summary") or "",
            "known": [k.get("text") for k in (page.get("known") or ())
                      if isinstance(k, Mapping)]}


def card_of(page: Mapping[str, Any], reply: Mapping[str, Any],
            shown: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The new card, read by the night's rules on a COPY: `(card, the copy)`."""
    from mind import page_cards

    card, counts = page_cards.read_reply(page, reply, shown)
    new = copy.deepcopy(dict(page))
    card["known"] = [s for s in (page_cards.stamp(k, new) for k in card["known"])
                     if s is not None]
    new.update(card)
    standing = "" if card["known"] else page_cards.card_standing(new, shown)
    by_token = {str(r["token"]): str(r["ref"]) for r in shown}
    rulings = [{"ref": by_token.get(str(i.get("ref")).strip("[]"), i.get("ref")),
                "reason": i.get("reason"), "belongs_to": i.get("belongs_to")}
               for i in (reply.get("not_about") or ()) if isinstance(i, Mapping)]
    return ({"gist": card.get("gist"), "summary": card.get("summary"),
             "standing": standing,
             "known": [{"text": k["text"], "refs": k["refs"], "standing": k["standing"],
                        "line": page_cards.known_line(k, new)} for k in card["known"]],
             "missing": list(card.get("missing") or ()),
             "unsure": list(card.get("unsure") or ()),
             "names": list(reply.get("names") or ()),
             "not_about_would_apply": rulings, "refused": counts}, new)


def recut(store: Any, gateway: Any, pid: str, *, now: float) -> dict[str, Any]:
    """One page re-cut DRY. Reads only."""
    from mind.nightly import Digest
    from mind.reach_out import robot_day

    from mind import page_cards, pages

    day = robot_day(now)
    head: dict[str, Any] = {"id": pid, "ok": False}
    page = pages.load_page(store, pid)
    if page is None:
        return {**head, "why": "no such page"}
    head.update({"name": page.get("name"), "kind": page.get("kind"),
                 "before": before_of(page),
                 "digest_owed": page_cards.digest_span(
                     page, page_cards.all_rows(store, page, day=day)) is not None})
    shown = page_cards.rows_shown(store, page, day=day)
    members = members_of(store, page, shown, day=day)
    head["counts"] = {"members": len(members),
                      "heard": sum(1 for m in members if m["tag"] == "heard"),
                      "shown": len(shown)}
    head["members"] = members
    section = copy.deepcopy(dict(page))
    page_cards.cut_overheard(store, section, day=day)
    head["overheard"] = {"mark": page_cards.OVERHEARD_MARK,
                         "items": section.get(page_cards.OVERHEARD_FIELD) or [],
                         "lines": page_cards.overheard_lines(section)}
    if not shown and not page_cards.digest_lines_shown(page):
        return {**head, "why": "nothing but overheard talk (or day frames): no card is cut"}
    ctx = Digest(target_date=_dt.date.fromisoformat(day), data={}, gateway=gateway,
                 session_id=SESSION)
    t0 = time.monotonic()
    reply, why, tries = page_cards.ask_card(store, ctx, page, shown, pid=pid,
                                            started=page_cards.turn_clock())
    head["ms"] = round((time.monotonic() - t0) * 1000, 1)
    head["tries"] = [{k: t.get(k) for k in ("why", "error", "finish_reason", "reply_chars")}
                     for t in tries]
    if reply is None:
        return {**head, "why": why or "no reply"}
    card, _ = card_of(page, reply, shown)
    refused = page_cards.card_refused(page, reply, shown)
    return {**head, "ok": not refused, "why": refused, "card": card, "reply": reply}


def run(db: str | Path, pids: Sequence[str], gateway: Any) -> list[dict[str, Any]]:
    from brain.store import Store

    out = []
    with Store.open_read_only(db) as store:
        for pid in pids:
            out.append(recut(store, gateway, pid, now=time.time()))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--pages", required=True, help="comma-separated page ids")
    ap.add_argument("--out", required=True)
    ap.add_argument("--deadline", type=float, default=None,
                    help="seconds, every Tier A call's deadline (default: the call's own)")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    pids = [p.strip() for p in args.pages.split(",") if p.strip()]
    gateway = BenchGateway(gateway_from(args), deadline_s=args.deadline)
    try:
        result = run(args.db, pids, gateway)
    finally:
        gateway.close()
    Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    for page in result:
        print(json.dumps({"id": page.get("id"), "ok": page.get("ok"), "why": page.get("why"),
                          "counts": page.get("counts"), "ms": page.get("ms")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
