#!/usr/bin/env python3
"""Brief 947a (decision 414): THE JOINS, a full dry run, then an apply by name.

docs/research/taste-depth-design-2026-12-11.md 3.1 Part A (items 3, 4, 6, 7);
decision 414 (Ryan): 947a lands with the judged join as built (the tie in
code, the judge only refuses) AND the code-only twin collapse; nothing is
joined live. `mind.taste_join` holds every rule; this is its one tool.

DRY RUN (`--dry-run --out OUT.json`), the store opened READ-ONLY
(`Store.open_read_only`), NOTHING WRITTEN to it:

  1. THE TWIN COLLAPSE (code only): held taste rows whose labels are equal
     once folded, same sign; mixed-sign folds listed apart.
  2. Over the collapsed NODES: every pair inside each other's six nearest by
     the recall embedder's vector of the label (`BgeSmallEmbedder`), both
     ways, at or over `TASTE_TIE_COSINE`, with the same sign (stored, settled
     by the full pass's `shown_sign` with `--full-pass JOURNAL`) -- all in
     code -- is put to the judge.
  3. THE JUDGE: ONE Tier A batch, one call at a time, under
     `tools/benchguard.py` (refused unless his last voice turn is 600 s old;
     at his onset the call in flight is cancelled and the run stops, nothing
     written: rerun it, `--journal` keeps the pairs already judged). Every
     call carries the bench session `SESSION`, never the robot's.
  4. The `same` edges form GROUPS (connected components): each member's
     label, key, sign, rows and occasions, and per edge the judge's reason.

`OUT.json` holds the plan and every judged pair; `OUT.md` (or `--md`) the
same by name, for a page.

APPLY (`--apply --from OUT.json [--strike STRIKES.txt] --expect N`): the
twin collapses and the judged `same` edges of the dry run, less the pairs
struck by name ('A / B' per line, by label, either order). A group split by
a strike joins only what stays connected. Refused while `brain.service` is
active, for a strike that names no judged pair, and unless the plan, made
again on the store it writes, sets exactly N pointers; then one guarded
write and one `taste.joined` row per pointer (the old keys and wordings
kept; `taste_join.unjoin` undoes any one). No model call in this mode.

NAMED PAIR (`--join LABEL --into LABEL --expect 1`, brief 970): the one
held row of each label, the first joined into the second by
`taste_join.join` (one pointer, one `taste.joined` row; rows already joined
into the first follow it). Refused while `brain.service` is active and
unless exactly that one pointer is new afterwards. No model call.

USAGE
    tools/catch_up_947a_joins.py --join "the name" --into "Runa" --expect 1 [--db PATH]
    tools/catch_up_947a_joins.py --dry-run --out joins947a.json
        [--md joins947a.md] [--journal joins947a.jsonl] [--full-pass full945.jsonl]
        [--db PATH] [--env PATH] [--url URL] [--deadline S]
    tools/catch_up_947a_joins.py --apply --from joins947a.json
        [--strike struck.txt] --expect N [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
URL = "http://127.0.0.1:18300/v1"
BRAIN_UNIT = "brain.service"
#: The bench session every call carries (CLAUDE.md: never the robot's).
SESSION = "bench947a-joins"
CONSUMER = "tools.catch_up_947a_joins"
DEADLINE_S = 60.0
#: How long the guard's watch is waited on for one run (its own bound).
WATCH_S = 6 * 3600.0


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
    """The brain's own gateway client on Tier A's address."""
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_A_URL") or URL
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_A_MODEL") or "tier-a",
                      api_key=env_value(args.env, "BRAIN_TIER_A_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def live_session(env: str | Path) -> str:
    from brain.mind_loop.loop import MindConfig

    return env_value(env, "BRAIN_SESSION_ID") or MindConfig().session_id


def embedder() -> Callable[[Sequence[str]], list[list[float]]]:
    """The recall embedder's encode (bge-small, CPU)."""
    from brain.gateway.embed import BgeSmallEmbedder

    return BgeSmallEmbedder().encode


def bench_guard() -> Any:
    """`tools/benchguard.py`'s guard (refused here if he spoke recently)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import benchguard

    return benchguard.start()


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def read_shown(path: str | Path | None) -> dict[str, str]:
    """The full pass's `shown_sign` by journal key (`what<TAB>key`)."""
    out: dict[str, str] = {}
    if not path:
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and isinstance(got.get("result"), dict) and got.get("key"):
            out[str(got["key"])] = str(got["result"].get("shown_sign") or "")
    return out


def read_journal(path: str | Path | None) -> dict[str, dict[str, Any]]:
    """The pairs already judged (`{pair, result}` lines), by pair key."""
    out: dict[str, dict[str, Any]] = {}
    if not path or not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and got.get("pair") and isinstance(got.get("result"), dict):
            out[str(got["pair"])] = got["result"]
    return out


def tied_pairs(ns: Sequence[Mapping[str, Any]], vectors: Mapping[str, Any],
               shown: Mapping[str, str]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Every node pair the code offers the judge: inside each other's six
    nearest, at or over the tie cosine, the same sign. Pure."""
    from mind import taste_join

    labels = sorted({str(n["label"]) for n in ns})
    near = taste_join.neighbours(labels, [vectors[label] for label in labels])
    by_label: dict[str, list[Mapping[str, Any]]] = {}
    for n in ns:
        by_label.setdefault(str(n["label"]), []).append(n)
    out: list[dict[str, Any]] = []
    counted = {"mutual_top": 0, "tied": 0, "sign_apart": 0}
    seen: set[tuple[str, str]] = set()
    for a_label in labels:
        for b_label in near.get(a_label) or ():
            if a_label not in (near.get(b_label) or ()):
                continue
            tied = taste_join.tie(a_label, b_label, vectors, near)
            for a in by_label[a_label]:
                for b in by_label[b_label]:
                    pair = tuple(sorted((str(a["key"]), str(b["key"]))))
                    if pair in seen:
                        continue
                    seen.add(pair)
                    counted["mutual_top"] += 1
                    if not tied["tied"]:
                        continue
                    counted["tied"] += 1
                    signs = taste_join.sign_check(
                        int(a["sign"]), int(b["sign"]),
                        a_shown=shown.get(f"taste\t{a['key']}"),
                        b_shown=shown.get(f"taste\t{b['key']}"))
                    if not signs["same"]:
                        counted["sign_apart"] += 1
                        continue
                    out.append({"a_key": str(a["key"]), "b_key": str(b["key"]),
                                "a_label": a_label, "b_label": b_label,
                                "cosine": tied["cosine"], "sign": signs})
    return out, counted


async def judge_pairs(store: Any, gateway: Any, guard: Any,
                      pairs: Sequence[dict[str, Any]], ns: Sequence[Mapping[str, Any]], *,
                      session_id: str, journal: str | Path | None,
                      deadline_s: float) -> list[dict[str, Any]]:
    """ONE batch, ONE call at a time, under the guard: checked before every
    call, the call in flight cancelled at his onset (`guard.check()` then
    raises `Stopped`). Each verdict journaled as it is made."""
    from brain.mind_loop.taste_verdict import judge_join

    from mind import taste_join, taste_origin

    by_key = {str(n["key"]): n for n in ns}
    done = read_journal(journal)
    loop = asyncio.get_running_loop()
    current: dict[str, Any] = {"task": None}

    def watch() -> None:
        if guard.wait_stopped(WATCH_S) and guard.stopped is not None:
            try:
                loop.call_soon_threadsafe(
                    lambda: current["task"] is not None and current["task"].cancel())
            except RuntimeError:  # the run already ended: nothing in flight
                pass

    threading.Thread(target=watch, name="947a-guard-watch", daemon=True).start()
    fh = open(journal, "a", encoding="utf-8") if journal else None  # noqa: SIM115
    out = []
    try:
        for p in pairs:
            pair = f"{p['a_key']}\t{p['b_key']}"
            if pair in done:
                out.append({**p, "judge": done[pair]})
                continue
            a, b = by_key[p["a_key"]], by_key[p["b_key"]]

            def evidence(n: Mapping[str, Any]) -> list[dict[str, Any]]:
                return taste_origin.gather(store, target=str(n["label"]),
                                           session_id=session_id, ref=n.get("ref"))

            rows = taste_join.pair_rows(evidence(a), evidence(b))
            guard.check()
            task = asyncio.ensure_future(judge_join(
                gateway.complete_json, {"target": a["label"], "polarity": a["sign"]},
                {"target": b["label"], "polarity": b["sign"]}, rows,
                tags={"consumer": CONSUMER, "session": SESSION}, deadline_s=deadline_s))
            current["task"] = task
            try:
                result = await task
            except asyncio.CancelledError:
                guard.check()
                raise
            except Exception as exc:  # noqa: BLE001 - a failed call is reported, never a join
                guard.check()
                result = {"verdict": None, "reason": "", "grounds": [], "refused": "",
                          "failed": f"{type(exc).__name__}: {exc}"[:200]}
            finally:
                current["task"] = None
            guard.check()
            judged = {k: result.get(k) for k in (
                "verdict", "reason", "grounds", "refused", "asked", "failed") if k in result}
            if fh is not None and not result.get("failed"):
                fh.write(json.dumps({"pair": pair, "result": judged},
                                    ensure_ascii=False) + "\n")
                fh.flush()
            out.append({**p, "judge": judged})
    finally:
        if fh is not None:
            fh.close()
    return out


def edges_of(judged: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The judged pairs whose `same` stands, as `join_plan` edges."""
    from mind import taste_join

    return [{"a_key": j["a_key"], "b_key": j["b_key"], "a_label": j["a_label"],
             "b_label": j["b_label"], "reason": (j.get("judge") or {}).get("reason") or ""}
            for j in judged if taste_join.joins(j.get("judge"))]


def render_md(out: Mapping[str, Any]) -> str:
    """The plan by name, for a page."""
    def sign(s: Any) -> str:
        return "+" if int(s) > 0 else "-"

    t = out["totals"]
    lines = ["# 947a joins: the dry run", "",
             f"{t['held_rows']} held rows, {t['nodes']} after the twin collapse; "
             f"{t['pairs_judged']} pairs judged, {t['judged_edges']} judged the same; "
             f"{t['judged_groups']} judged groups; {t['twin_joins']} twin joins, "
             f"{t['judged_joins']} judged joins, {t['joins']} pointers in all.", "",
             "## Joined by the judge", ""]
    for n, g in enumerate(out["groups"], 1):
        names = ", ".join(f"{m['label']} ({sign(m['sign'])}, {m['occasions']} occasions)"
                          for m in g["members"])
        lines.append(f"{n}. into **{g['survivor']['label']}**: {names}")
        lines += [f"   - {e['a']} / {e['b']}: {e['reason']}" for e in g["edges"]]
    lines += ["", "## Judged different or cannot tell", ""]
    lines += [f"- {j['a_label']} / {j['b_label']}: {(j.get('judge') or {}).get('verdict')}"
              f" -- {(j.get('judge') or {}).get('reason') or ''}"
              for j in out["pairs"] if (j.get("judge") or {}).get("verdict") != "same"]
    lines += ["", "## Twins collapsed (code)", ""]
    lines += [f"- **{g['survivor']['label']}** ({g['survivor']['key']}) <- "
              + ", ".join(f"{m['label']} ({m['key']})" for m in g["joined"])
              for g in out["twins"]]
    lines += ["", "## Left apart: twins of mixed sign", ""]
    lines += ["- " + ", ".join(f"{r['label']} ({r['key']}, {sign(r['sign'])})"
                               for r in m["rows"]) for m in out["mixed"]]
    return "\n".join(lines) + "\n"


async def dry_run(store: Any, gateway: Any, *, embed: Callable[[Sequence[str]], Any],
                  guard_factory: Callable[[], Any], session_id: str,
                  shown: Mapping[str, str] | None = None, journal: str | Path | None = None,
                  deadline_s: float = DEADLINE_S) -> dict[str, Any]:
    """The full dry run. Reads only."""
    from mind import taste, taste_join

    targets = taste.load(store).get("targets") or {}
    ns = taste_join.nodes(targets)
    labels = sorted({str(n["label"]) for n in ns})
    vectors = dict(zip(labels, embed(labels), strict=True)) if labels else {}
    pairs, counted = tied_pairs(ns, vectors, shown or {})
    judged: list[dict[str, Any]] = []
    if pairs:
        guard = guard_factory()
        try:
            judged = await judge_pairs(store, gateway, guard, pairs, ns,
                                       session_id=session_id, journal=journal,
                                       deadline_s=deadline_s)
            guard.check()
        finally:
            guard.close()
    plan = taste_join.join_plan(targets, edges_of(judged))
    out = {"dry_run": True, "mode": "947a-joins", "tie_cosine": taste_join.TASTE_TIE_COSINE,
           "top_k": taste_join.TIE_TOP_K, **{k: plan[k] for k in (
               "twins", "mixed", "held_apart", "groups")},
           "pairs": judged,
           "totals": {**plan["totals"], **counted, "pairs_judged": len(judged)}}
    return out


def apply(db: str, *, dry: Mapping[str, Any], strikes_text: str, expect: int | None,
          now: float, active: Callable[[], str] = brain_active) -> dict[str, Any]:
    """The apply: the dry run's twin collapses and judged edges, less the
    strikes; refused unless the plan sets `expect` pointers."""
    from brain.store import Store

    from mind import taste, taste_join

    if expect is None:
        raise SystemExit("refused: --apply needs --expect N")
    edges = edges_of(dry.get("pairs") or ())
    try:
        strikes = taste_join.read_strikes(strikes_text)
        with Store.open_read_only(db) as store:
            plan = taste_join.join_plan(taste.load(store).get("targets") or {}, edges, strikes)
    except taste_join.JoinRefused as exc:
        raise SystemExit(f"refused: {exc}") from exc
    if plan["totals"]["joins"] != expect:
        raise SystemExit(f"refused: the plan joins {plan['totals']['joins']} rows; "
                         f"--expect is {expect}")
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste row and would write over this")
    with Store.open(db) as store:
        try:
            applied = taste_join.apply_plan(store, edges=edges, strikes=strikes,
                                            expect=expect, now=now)
        except taste_join.JoinRefused as exc:
            raise SystemExit(f"refused: {exc}") from exc
        held = taste_join.pointers(taste.load(store).get("targets") or {})
    return {"dry_run": False, "mode": "947a-joins-apply", "struck": applied["struck"],
            "totals": applied["totals"], "pointers_held": len(held)}


def apply_named(db: str, *, label: str, into_label: str, expect: int | None, now: float,
                active: Callable[[], str] = brain_active) -> dict[str, Any]:
    """BRIEF 970, THE NAMED PAIR: the held row labelled `label` joined into
    the held row labelled `into_label` by `taste_join.join` (one pointer, one
    `taste.joined` row, old keys and wordings kept; the rows already joined
    into it follow it). Refused unless `expect` is 1, while `brain.service`
    is active, for a label that names no single held row, and unless exactly
    that one pointer is new afterwards (nothing else joined)."""
    from brain.store import Store

    from mind import taste, taste_join

    if expect != 1:
        raise SystemExit(f"refused: a named pair sets one pointer; --expect is {expect}")
    try:
        with Store.open_read_only(db) as store:
            targets = taste.load(store).get("targets") or {}
            key, into, _ = taste_join.named_pair_targets(targets, label, into_label)
            before = set(taste_join.pointers(targets))
    except taste_join.JoinRefused as exc:
        raise SystemExit(f"refused: {exc}") from exc
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste row and would write over this")
    with Store.open(db) as store:
        try:
            again = taste_join.held_by_label(taste.load(store).get("targets") or {}, label)
            if again != key or taste_join.held_by_label(
                    taste.load(store).get("targets") or {}, into_label) != into:
                raise taste_join.JoinRefused("the rows moved since the read")
            taste_join.join(store, key, into, now=now, carry=True,
                            why=f"named pair (brief 970): {label!r} is {into_label!r}")
        except taste_join.JoinRefused as exc:
            raise SystemExit(f"refused: {exc}") from exc
        after = set(taste_join.pointers(taste.load(store).get("targets") or {}))
    new = sorted(after - before)
    if new != [(key, into)] or not before <= after:
        raise SystemExit(f"FAILED: the pointers changed by {new} (lost "
                         f"{sorted(before - after)}); undo with taste_join.unjoin({key!r})")
    return {"dry_run": False, "mode": "970-named-join", "key": key, "into": into,
            "pointers_held": len(after),
            "follow": sorted(k for k, i in after if i == key)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--join", default="", help="970: a named pair, the label joined")
    ap.add_argument("--into", default="", help="970: the label it is joined into")
    ap.add_argument("--out", default="")
    ap.add_argument("--md", default="")
    ap.add_argument("--journal", default="")
    ap.add_argument("--full-pass", default="", help="the 945 full pass's journal (shown_sign)")
    ap.add_argument("--from", dest="source", default="")
    ap.add_argument("--strike", default="")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--deadline", type=float, default=DEADLINE_S)
    args = ap.parse_args(argv)

    if args.join:
        if not args.into:
            raise SystemExit("refused: --join needs --into")
        got = apply_named(args.db, label=args.join, into_label=args.into,
                          expect=args.expect, now=time.time())
        print(json.dumps(got, indent=2, ensure_ascii=False))
        return 0
    if args.apply:
        if not args.source:
            raise SystemExit("refused: --apply needs --from, the dry run's json")
        dry = json.loads(Path(args.source).read_text(encoding="utf-8"))
        strikes = Path(args.strike).read_text(encoding="utf-8") if args.strike else ""
        got = apply(args.db, dry=dry, strikes_text=strikes, expect=args.expect,
                    now=time.time())
        print(json.dumps(got, indent=2, ensure_ascii=False))
        return 0
    if not args.out:
        raise SystemExit("refused: --dry-run needs --out")
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        got = asyncio.run(dry_run(store, gateway_from(args), embed=embedder(),
                                  guard_factory=bench_guard,
                                  session_id=live_session(args.env),
                                  shown=read_shown(args.full_pass),
                                  journal=args.journal or None, deadline_s=args.deadline))
    Path(args.out).write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    md = Path(args.md) if args.md else Path(args.out).with_suffix(".md")
    md.write_text(render_md(got), encoding="utf-8")
    print(json.dumps(got["totals"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
