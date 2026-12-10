#!/usr/bin/env python3
"""Brief 932 (d): the one-word memberships judged by meaning. Nothing deleted.

personality.md 7.2 (topic pages). Before 932 route 3 (`pages.collect_matched`)
filed a row on a page when the one matcher found one of the page's words in
it; a member whose stored matched words (`words`) are EXACTLY ONE word is the
case the brief names ("This is going to work." on the Work page). Each such
member is judged here through THE NEW ROUTE (`page_reads.plan_matched`: the
nearest pages by embedding plus the member's own page, a turn shown with its
neighbours, ONE Tier B call, the code holding the answer to the candidates).

VERDICTS, per membership (a row on a page):
* `kept`       the call answered the member's own page;
* `elsewhere`  it answered other pages, not this one;
* `nowhere`    it answered no page;
* `failed`     the call failed (nothing is planned for it);
* `no_target`  the page is no longer a target (merged, forgotten, his).

The DEFAULT IS A DRY RUN: the store opened READ-ONLY (`Store.open_read_only`);
it prints the counts by verdict and up to 40 verbatim examples of each (the
member's text, at most 200 characters; the page; the words the answer rests
on), and writes the plan (`--plan`): the memberships judged not about their
page (`elsewhere`, `nowhere`).

`--apply --plan P --expect N` UNFILES, BY ROW, the plan's N memberships
(`pages.unfile`: one `page.unfiled` row each, reason `WHY`; nothing is
deleted, the raw row is untouched, nothing is filed elsewhere). A row left
on NO page is LISTED, never forced onto one. REFUSED while `brain.service`
is active (as `tools/catch_up_922_stray_pages.py`): the brain holds the page
rows and would write over this.

TIER B: the brain's own gateway client (`brain.gateway.ModelGateway`, the
in-process embedder), at `--url`, else `BRAIN_TIER_B_URL` read from `--env`
by a non-executing parser (one name each; nothing printed).

BRIEF 936 (`--all-words`): THE REST of route 3's memberships (`via:
matched`, the kinds `pages.MATCH_KINDS`), any number of matched words, are
judged by the same judgement. Skipped: a one-word member (932 judged it, and
932 wrote no ledger row, so the one-word set is the record), and a member
the new route itself filed (a `page.match_judged` row for its ref naming its
page). Its default plan is `catch_up_936_plan.json`; its reason `WHY_936`.

THE HOLD-BACK (both modes, in the plan): a `nowhere` row on a page NAMED FOR
A PERSON the robot knows (`brain.social.known_names.read`; the page's id or
name tokens against those names) whose text names that person (word
boundary) is `held_back`: it stays filed, never planned.

USAGE
    tools/catch_up_932_one_word_members.py [--db PATH] [--env PATH] [--url URL]
        [--plan PATH] [--all-words]         # dry run
    tools/catch_up_932_one_word_members.py --apply --plan PATH --expect N
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
BRAIN_UNIT = "brain.service"
PLAN = Path("catch_up_932_plan.json")
PLAN_936 = Path("catch_up_936_plan.json")
#: The unfiling's reason (a later filing may not undo it: not `REFILED_AFTER`).
WHY = "not about this page (judged by meaning, brief 932)"
WHY_936 = "not about this page (judged by meaning, brief 936)"
EXAMPLES = 40
TEXT_CHARS = 200
VERDICTS = ("kept", "elsewhere", "nowhere", "held_back", "failed", "no_target")
DROPS = ("elsewhere", "nowhere")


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


def gateway(url: str, model: str, key: str) -> Any:
    """The brain's own gateway client: Tier B, and the in-process embedder."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model, api_key=key)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def gateway_from(args: argparse.Namespace) -> Any:
    url = args.url or env_value(args.env, "BRAIN_TIER_B_URL")
    if not url:
        raise SystemExit("refused: no --url and no BRAIN_TIER_B_URL in --env")
    return gateway(url, env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b",
                   env_value(args.env, "BRAIN_TIER_B_KEY"))


def _row(store: Any, page: Any, m: Any, words: Sequence[str]) -> dict[str, Any]:
    from mind import pages

    _when, text = pages.member_text(store, m)
    return {"page": str(page.get("id") or ""), "page_name": str(page.get("name") or ""),
            "ref": str(m.get("ref") or ""), "kind": str(m.get("kind") or ""),
            "standing": str(m.get("standing") or ""), "of": m.get("at"),
            "word": " ".join(str(w) for w in words), "via": str(m.get("via") or ""),
            "text": " ".join(str(text or m.get("text") or "").split())}


def one_word_members(store: Any) -> list[dict[str, Any]]:
    """Every membership whose stored matched words list has exactly one
    word: `{page, page_name, ref, kind, standing, of, word, via, text}`."""
    from mind import pages

    out = []
    for page in pages.all_pages(store):
        for m in pages.members(page):
            words = [w for w in m.get("words") or () if str(w).strip()]
            if len(words) != 1:
                continue
            out.append(_row(store, page, m, words))
    return out


def judged_by_route(store: Any) -> set[tuple[str, str]]:
    """`(ref, page)` the new route filed and noted (`page.match_judged`)."""
    from mind import pages

    rows = store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                        "event": pages.EV_MATCH_JUDGED}, order="id")
    return {(str(r["json"].get("ref") or ""), str(p)) for r in rows
            if isinstance(r.get("json"), Mapping) for p in r["json"].get("pages") or ()}


def other_members(store: Any) -> list[dict[str, Any]]:
    """BRIEF 936: route 3's REST (`via: matched`, `MATCH_KINDS`), any number
    of words but one; less what the new route filed (`judged_by_route`)."""
    from mind import pages

    done = judged_by_route(store)
    out = []
    for page in pages.all_pages(store):
        pid = str(page.get("id") or "")
        for m in pages.members(page):
            words = [w for w in m.get("words") or () if str(w).strip()]
            if len(words) == 1 or str(m.get("via") or "") != pages.VIA_MATCHED \
                    or str(m.get("kind") or "") not in pages.MATCH_KINDS \
                    or (str(m.get("ref") or ""), pid) in done:
                continue
            out.append(_row(store, page, m, words))
    return out


def _tokens(text: Any) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", str(text or "").lower()) if t}


def person_named(row: Mapping[str, Any], known: frozenset[str] | set[str] | None) -> str:
    """The known person the row's page is named for AND its text names, or
    "". Pure."""
    if not known:
        return ""
    for name in sorted(_tokens(row.get("page")) | _tokens(row.get("page_name"))):
        if name in known and re.search(rf"\b{re.escape(name)}\b", str(row.get("text") or ""),
                                       re.I):
            return name
    return ""


def known_names(store: Any) -> frozenset[str] | None:
    from brain.social import known_names as _known
    from mind.overheard import ROBOT_NAMES

    return _known.read(store, room=None, robot_names=ROBOT_NAMES)


def hold_back(got: dict[str, Any], known: frozenset[str] | set[str] | None) -> dict[str, Any]:
    """A `nowhere` row naming the known person its page is named for is
    `held_back` (it stays filed). In place; returns `got`."""
    for r in got["rows"]:
        if r["verdict"] == "nowhere" and person_named(r, known):
            r["verdict"] = "held_back"
    return got


def item_of(store: Any, member: Mapping[str, Any], *, context: Any = None) -> dict[str, Any]:
    """The new route's item for one membership: its own page NOMINATED (a
    candidate among the nearest), a turn with its neighbours (`context`,
    when given, stands in for neighbours the store does not hold)."""
    from mind import pages

    item = pages.match_item(store, {"ref": member["ref"], "kind": member["kind"],
                                    "standing": member.get("standing") or pages.THOUGHT,
                                    "of": member.get("of"), "text": member.get("text") or ""},
                            key=f"{member['ref']}@{member['page']}", via=pages.VIA_MATCHED,
                            nominees=[str(member["page"])])
    if context and not item["before"] and not item["answers"]:
        if isinstance(context, str):
            item["answers"] = " ".join(context.split())[:pages.MATCH_LINE_CHARS]
        elif isinstance(context, Sequence):
            item["before"] = [" ".join(str(c).split())[:pages.MATCH_LINE_CHARS]
                              for c in context][-pages.MATCH_BEFORE:]
    return item


async def judge(store: Any, gw: Any, members: Sequence[Mapping[str, Any]], *,
                contexts: Sequence[Any] | None = None) -> dict[str, Any]:
    """Each membership judged by `page_reads.plan_matched`; NOTHING WRITTEN.
    `{rows: [{...member, verdict, answered: {pid: words}}], calls, ms}`."""
    from brain.context import page_reads

    items = [item_of(store, m, context=(contexts[k] if contexts else None))
             for k, m in enumerate(members)]
    got = await page_reads.plan_matched(store, gw, items)
    words: dict[str, dict[str, str]] = {}
    for item, pid, said in got["filings"]:
        words.setdefault(str(item["key"]), {})[pid] = said
    judged = {str(item["key"]): answered for item, answered, _ids in got["judged"]}
    failed = {str(item["key"]) for item, _why in got["failed"]}
    rows = []
    for m, item in zip(members, items, strict=True):
        key = str(item["key"])
        cands = got["candidates"].get(key)
        if key in failed:
            verdict = "failed"
        elif cands is not None and m["page"] not in cands:
            verdict = "no_target"
        elif m["page"] in judged.get(key, ()):
            verdict = "kept"
        elif judged.get(key):
            verdict = "elsewhere"
        else:
            verdict = "nowhere"
        rows.append({**m, "verdict": verdict, "answered": words.get(key, {})})
    return {"rows": rows, "calls": got["calls"], "ms": got["ms"]}


def report(got: Mapping[str, Any]) -> list[str]:
    """The dry run's lines: counts by verdict, then up to `EXAMPLES` of each."""
    rows = got["rows"]
    counts = Counter(r["verdict"] for r in rows)
    ms = sorted(got["ms"])
    out = [f"{got.get('what', 'one-word')} memberships: {len(rows)}; calls {got['calls']}, median "
           f"{round(ms[len(ms) // 2], 1) if ms else None} ms",
           "counts: " + ", ".join(f"{v} {counts.get(v, 0)}" for v in VERDICTS)]
    for v in VERDICTS:
        some = [r for r in rows if r["verdict"] == v][:EXAMPLES]
        if not some:
            continue
        out.append(f"--- {v} ({counts[v]}; {len(some)} shown)")
        for r in some:
            rests = r["answered"].get(r["page"]) if v == "kept" else (
                "; ".join(f"{p}: {w}" for p, w in r["answered"].items()) or "-")
            out.append(json.dumps({"page": r["page"], "ref": r["ref"], "kind": r["kind"],
                                   "word": r["word"], "rests_on": rests,
                                   "text": r["text"][:TEXT_CHARS]}, ensure_ascii=False))
    return out


def drops(got: Mapping[str, Any], *, why: str = WHY) -> list[dict[str, str]]:
    """The plan: the memberships judged not about their page, by row."""
    return [{"page": r["page"], "ref": r["ref"], "verdict": r["verdict"], "why": why}
            for r in got["rows"] if r["verdict"] in DROPS]


def apply_drops(store: Any, plan: Sequence[Mapping[str, str]], *, now: float
                ) -> dict[str, Any]:
    """Unfile each planned membership still on its page (`pages.unfile`),
    then list the rows left on NO page. Nothing deleted, nothing re-filed."""
    from mind import pages

    unfiled = 0
    for p in plan:
        page = pages.load_page(store, str(p["page"]))
        if page is None or pages.member(page, str(p["ref"])) is None:
            continue
        if pages.unfile(store, page, str(p["ref"]), why=str(p.get("why") or WHY), now=now):
            pages.save_page(store, page, now=now)
            unfiled += 1
    held = {str(m.get("ref") or "") for page in pages.all_pages(store)
            for m in pages.members(page)}
    alone = sorted({str(p["ref"]) for p in plan} - held)
    return {"planned": len(plan), "unfiled": unfiled, "on_no_page": alone}


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="", help="Tier B's base URL (else BRAIN_TIER_B_URL)")
    ap.add_argument("--plan", default="", help="written by the dry run; read by --apply "
                    f"(default {PLAN}, or {PLAN_936} with --all-words)")
    ap.add_argument("--all-words", action="store_true",
                    help="brief 936: route 3's other members (any number of words but one)")
    ap.add_argument("--apply", action="store_true", help="unfile the plan (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's plan size; with --apply")
    args = ap.parse_args(argv)
    args.plan = args.plan or str(PLAN_936 if args.all_words else PLAN)
    from brain.store import Store

    if args.apply:
        if args.expect is None:
            print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
            return 2
        plan = json.loads(Path(args.plan).read_text())
        if len(plan) != int(args.expect):
            print(f"refused: the plan holds {len(plan)}, not {args.expect}", file=sys.stderr)
            return 2
        word = brain_active()
        if word not in ("inactive", "failed"):
            print(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first", file=sys.stderr)
            return 2
        with Store.open(args.db) as store:
            print(json.dumps(apply_drops(store, plan, now=time.time()), ensure_ascii=False))
        return 0
    gw = gateway_from(args)
    with Store.open_read_only(args.db) as store:
        rows = other_members(store) if args.all_words else one_word_members(store)
        got = hold_back(asyncio.run(judge(store, gw, rows)), known_names(store))
    got["what"] = "other matched" if args.all_words else "one-word"
    print("\n".join(report(got)))
    plan = drops(got, why=WHY_936 if args.all_words else WHY)
    Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False))
    print(f"plan ({len(plan)} memberships) written to {args.plan}; apply: --apply "
          f"--plan {args.plan} --expect {len(plan)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
