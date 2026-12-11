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

BRIEF 945 (c), `--target`: the own and shared classes (from the 930b
journal, `--from-journal catch_up_930b.jsonl`; every held item without it)
asked the write path's question in one call: what the target is (thing /
state of its own / unclear), `own_ground_found`, `target_named`; journaled
(`--journal`, its own path). The dry run prints the counts by kind, 40 of
each by name, and how many own/shared answers `own_ground_found` "no"
refused (`ground_refused`). `--apply` MOVES the states by row to
`mind.circumstance` (`circumstance.move`: nothing deleted; refused while
`brain.service` is active; idempotent). The held UNCLEAR ones are left
exactly as they are, reported by count with 40 by name (`unclear_left`).
`--replay FILE` (the bar): a JSONL of `{key, target}` lines, one
`{key, kind, target_named}` line printed per key. `--deadline SECONDS`
(default 60) is every Tier A call's deadline, in every mode.

DECISION 401, `--apply-pass JOURNAL` (the 945 full pass's journal): NO MODEL
CALL. Per field: `origin: caught` RETIRED (`taste_origin.retire`); `target_is:
state` MOVED (`circumstance.move`), a row both caught and a state retired, not
moved; the five targets in `FIVE` CORRECTED BY NAME on every row (taste,
`concept::` twin, opinion; `taste_origin.correct_sign`: the old value kept as
`sign_was`, a `taste.sign_corrected` ledger row) and never retired, a five
that is a state corrected and moved; the rest left exactly as they are. A dry
run by default (read-only): the counts by kind and the five's rows before.
`--apply --expect DRY.json`: refused while `brain.service` is active and when
the plan's counts differ from the dry run's (before the first write); prints
the five's rows after. Idempotent: a second dry run shows zeros.

USAGE
    tools/catch_up_930_taste_cull.py --apply-pass full.jsonl [--db PATH] > dry.json
    tools/catch_up_930_taste_cull.py --apply-pass full.jsonl --apply --expect dry.json
    tools/catch_up_930_taste_cull.py [--db PATH] [--env PATH] [--url URL] [--limit N]
        [--journal PATH] [--deadline S]
    tools/catch_up_930_taste_cull.py --apply [--db PATH] [--env PATH] [--url URL]
    tools/catch_up_930_taste_cull.py --target --from-journal 930b.jsonl --journal 945.jsonl
        [--apply]
    tools/catch_up_930_taste_cull.py --replay bar.jsonl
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
#: BRIEF 945 (planning's addition): every Tier A call's deadline. A
#: deferrable bulk call has no reason for the write path's 20 s
#: (`taste_verdict.ORIGIN_DEADLINE_S`): the live rerun lost 4 items to
#: "DeadlineExceeded: tier a: deadline of 20.0 s passed".
DEADLINE_S = 60.0
#: BRIEF 945 (c): the target's three answers, and the classes asked.
TARGET_KINDS = ("thing", "state", "unclear")
TARGET_CLASSES = ("own", "shared")
TARGET_CONSUMER = "tools.catch_up_945"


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
                    session_id: str, journal: str | Path | None = None,
                    deadline_s: float = DEADLINE_S, names: bool = True,
                    consumer: str = "tools.catch_up_930") -> list[dict[str, Any]]:
    """One origin judgement per held taste, in order. A call that fails is
    `failed` (never a retirement).

    THE RIDER (`journal`): each verdict is appended to the JSONL journal as
    it is made (`{key, result}`, flushed per line), and an item whose key the
    journal already holds is not judged again: its verdict is read back. A
    journal line for an item no longer held is ignored. A `failed` call is
    not journaled, so a resumed run asks it again.

    BRIEF 945: `deadline_s` is every call's (`--deadline`); `names` False
    asks the write path's `SCHEMA` (the target's kind, `own_ground_found`,
    `target_named`) instead of 930b's `TOOL_SCHEMA`."""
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
                    polarity=item["polarity"], line=item["line"], names=names,
                    tags={"consumer": consumer, "session": SESSION},
                    deadline_s=deadline_s)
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


# --------------------------------------------- BRIEF 945 (c): what the target is


def classed_keys(path: str | Path | None, classes: Sequence[str] = TARGET_CLASSES
                 ) -> set[str] | None:
    """The journal keys a 930b journal (`--from-journal`) holds in `classes`;
    None with no journal (then every held item is asked)."""
    if not path:
        return None
    return {k for k, r in read_journal(path).items() if class_of(r) in classes}


def target_of(result: Mapping[str, Any]) -> str:
    """A 945 verdict's kind, one of `TARGET_KINDS`, else `failed`/`none`."""
    if result.get("failed"):
        return "failed"
    got = result.get("target_is")
    return got if got in TARGET_KINDS else "none"


def target_report(judged: Sequence[Mapping[str, Any]], *, examples: int) -> dict[str, Any]:
    """945 (c)'s dry run: the counts by kind (thing / state / unclear),
    `examples` of each by name, the origin classes the same call answered,
    and how many own/shared answers `own_ground_found` "no" refused (on the
    first ask: `ground_refused`; still refused on the one re-ask:
    `ground_undecided`). The held UNCLEAR ones are left exactly as they are;
    their count and names are `unclear_left`."""
    by_kind = {k: 0 for k in (*TARGET_KINDS, "none", "failed")}
    by_class: dict[str, int] = {}
    names: dict[str, list[dict[str, Any]]] = {k: [] for k in TARGET_KINDS}
    ground = {"ground_refused": 0, "ground_undecided": 0}
    to_move = 0
    for j in judged:
        r = j["result"]
        kind = target_of(r)
        by_kind[kind] = by_kind.get(kind, 0) + 1
        c = class_of(r)
        by_class[c] = by_class.get(c, 0) + 1
        if int(r.get("ground_refused") or 0) >= 1:
            ground["ground_refused"] += 1
            if r.get("undecided") and r.get("ground_fault"):
                ground["ground_undecided"] += 1
        if kind == "state" and not r.get("refused"):
            to_move += 1
        if kind in names and len(names[kind]) < examples:
            names[kind].append({"target": signed(j), "what": j["what"], "key": j["key"],
                                "origin": c, "target_named": r.get("target_named") or None,
                                "why": r.get("why")})
    return {"asked": len(judged), "by_kind": by_kind, "by_class": by_class,
            "to_move": to_move, **ground,
            "unclear_left": {"count": by_kind["unclear"], "names": names["unclear"]},
            "names": names}


async def _run_target(store: Any, gateway: Any, *, apply: bool, now: float,
                      session_id: str, limit: int | None, examples: int,
                      journal: str | Path | None, from_journal: str | Path | None,
                      deadline_s: float) -> dict[str, Any]:
    from mind import circumstance, taste_origin

    items = taste_origin.held(store)
    keys = classed_keys(from_journal)
    if keys is not None:
        items = [i for i in items if journal_key(i) in keys]
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id, journal=journal,
                             deadline_s=deadline_s, names=False, consumer=TARGET_CONSUMER)
    out = {"dry_run": not apply, "mode": "945-target",
           "from_journal": str(from_journal) if from_journal else None,
           **target_report(judged, examples=examples)}
    if apply:
        #: Only the states move; the things stay tastes, and the unclear ones
        #: are left exactly as they are.
        out["moved"] = circumstance.move(store, judged, now=now)
    return out


async def _run_recheck(store: Any, gateway: Any, *, session_id: str, limit: int | None,
                       journal: str | Path | None, from_journal: str | Path | None,
                       deadline_s: float) -> dict[str, Any]:
    """BRIEF 945 RIDER (decision 396): only the items `from_journal` classed
    CAUGHT, judged again under the restated instruction (the write path's
    `SCHEMA`: the origin, the target's kind, `own_ground_found`, and 946's
    `shown_sign` in the one call), into a NEW journal. Read-only: it reports
    those that move to own or shared (by name, sign, kind) and those still
    caught; nothing is retired or restored here."""
    from mind import taste_origin

    if not from_journal:
        raise SystemExit("--recheck-caught needs --from-journal (the journal that "
                         "classed them caught)")
    if journal and Path(journal).resolve() == Path(from_journal).resolve():
        raise SystemExit("--journal must be a NEW file, not --from-journal")
    keys = classed_keys(from_journal, ("caught",)) or set()
    items = [i for i in taste_origin.held_all(store) if journal_key(i) in keys]
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id, journal=journal,
                             deadline_s=deadline_s, names=False,
                             consumer="tools.catch_up_945r")
    to_own, still, other = [], [], {}
    for j in judged:
        r, c = j["result"], class_of(j["result"])
        row = {"target": signed(j), "what": j["what"], "key": j["key"], "kind": kind_of(j),
               "origin": c, "target_is": r.get("target_is"),
               "shown_sign": r.get("shown_sign"), "why": r.get("why"),
               "grounds": [f"{g['kind']} {g['ref']}: {g['text']}"
                           for g in r.get("grounds") or ()]}
        if c in ("own", "shared"):
            to_own.append(row)
        elif c == "caught":
            still.append(row)
        else:
            other[c] = other.get(c, 0) + 1
    return {"dry_run": True, "mode": "945r-recheck-caught", "from_journal": str(from_journal),
            "asked": len(judged), "to_own_count": len(to_own),
            "still_caught_count": len(still), "other": other,
            "to_own": to_own, "still_caught": still}


def opposed(item: Mapping[str, Any], shown: Any) -> bool:
    """946: the stored sign against the shown one."""
    return (shown == "liking" and item["polarity"] < 0) or \
        (shown == "disliking" and item["polarity"] > 0)


def full_report(judged: Sequence[Mapping[str, Any]], *, examples: int) -> dict[str, Any]:
    """PLANNING'S RULING (945/946): the counts by each answer, and by name
    EVERY caught, `examples` states of its own, `examples` unclear, EVERY
    sign opposed, `examples` none-shown."""
    counts: dict[str, dict[str, int]] = {f: {} for f in (
        "origin", "target_is", "shown_sign", "own_ground_found")}
    names: dict[str, list[dict[str, Any]]] = {k: [] for k in (
        "caught", "state", "unclear", "sign_opposed", "none_shown")}
    every = ("caught", "sign_opposed")
    for j in judged:
        r = j["result"]
        answers = {"origin": class_of(r), "target_is": target_of(r),
                   "shown_sign": r.get("shown_sign") or "missing",
                   "own_ground_found": r.get("own_ground_found") or "missing"}
        for f, a in answers.items():
            counts[f][a] = counts[f].get(a, 0) + 1
        row = {"target": signed(j), "what": j["what"], "key": j["key"], "kind": kind_of(j),
               **answers, "target_named": r.get("target_named") or None,
               "why": r.get("why"), "grounds": [f"{g['kind']} {g['ref']}: {g['text']}"
                                                for g in r.get("grounds") or ()]}
        for name, hit in (("caught", answers["origin"] == "caught"),
                          ("state", answers["target_is"] == "state"),
                          ("unclear", answers["target_is"] == "unclear"),
                          ("sign_opposed", opposed(j, r.get("shown_sign"))),
                          ("none_shown", r.get("shown_sign") == "none")):
            if hit and (name in every or len(names[name]) < examples):
                names[name].append(row)
    return {"dry_run": True, "mode": "945-full-pass", "asked": len(judged),
            "counts": counts, "sign_opposed_count": len(names["sign_opposed"]),
            "names": names}


async def _run_full(store: Any, gateway: Any, *, session_id: str, limit: int | None,
                    examples: int, journal: str | Path | None,
                    deadline_s: float) -> dict[str, Any]:
    """PLANNING'S RULING: every held taste and opinion (and the cull's caught
    ones), one journaled call each under the write path's `SCHEMA` (origin
    under 396, target_is + target_named, shown_sign, own_ground_found), the
    judge shown the whole exchange. Read-only."""
    from mind import taste_origin

    items = taste_origin.held_all(store)
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id, journal=journal,
                             deadline_s=deadline_s, names=False,
                             consumer="tools.catch_up_945_full")
    return full_report(judged, examples=examples)


async def replay(store: Any, gateway: Any, lines: Sequence[Mapping[str, Any]], *,
                 session_id: str, deadline_s: float = DEADLINE_S) -> list[dict[str, Any]]:
    """BRIEF 945, THE BAR'S REPLAY: per `{key, target}` (no marks), the write
    path's judgement asked and `{key, kind, target_named}` returned. `key` is
    the journal key (`what<TAB>key`) or a held row's key; a key not held is
    asked on its target alone (polarity +, no line). Read-only."""
    from mind import taste_origin

    held = taste_origin.held(store)
    by_key = {journal_key(i): i for i in held}
    by_key.update({str(i["key"]): i for i in held if str(i["key"]) not in by_key})
    items = []
    for line in lines:
        key, target = str(line.get("key") or ""), str(line.get("target") or "")
        item = by_key.get(key) or {"what": "taste", "key": key, "target": target,
                                   "polarity": 1, "line": "", "ref": None, "gated": 0.0}
        items.append({**item, "target": target or item["target"], "_key": key})
    judged = await judge_all(store, gateway, items, session_id=session_id,
                             deadline_s=deadline_s, names=False, consumer=TARGET_CONSUMER)
    return [{"key": j["_key"], "kind": target_of(j["result"]),
             "target_named": j["result"].get("target_named") or None} for j in judged]


def read_replay(path: str | Path) -> list[dict[str, Any]]:
    out = []
    for text in Path(path).read_text(encoding="utf-8").splitlines():
        if text.strip():
            got = json.loads(text)
            out.append({"key": got.get("key"), "target": got.get("target")})
    return out


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


# ------------------------------- DECISION 401: the full pass's journal applied

#: DECISION 401 (c): the five signs corrected BY NAME (the slug of the target
#: text, so case and `concept::` do not matter): -1 disliked, +1 liked.
FIVE: Mapping[str, int] = {
    "being called richie": -1,
    "the heat": -1,
    "being called a state": -1,
    "being talked to": 1,
    "salt makes both of them taste less like punishment": 1,
}
#: The kinds the apply's counts are by (a concept twin is its own kind here).
APPLY_KINDS = ("ungated", "gated-", "gated+", "concept", "opinion")


def apply_kind(item: Mapping[str, Any]) -> str:
    """DECISION 401: `kind_of`, with a taste's `concept::` twin its own kind."""
    from mind import taste

    if item["what"] == "taste" and str(item["key"]).startswith(taste.CONCEPT_PREFIX):
        return "concept"
    return kind_of(item)


def five_sign(what: str, key: str, row: Mapping[str, Any]) -> int | None:
    """The corrected sign when the row is one of `FIVE`'s targets, else None."""
    from mind import common, taste

    names = {common.slug(str(key).removeprefix(taste.CONCEPT_PREFIX)),
             common.slug(str(row.get("label" if what == "taste" else "target") or "")
                         .removeprefix(taste.CONCEPT_PREFIX))}
    got = {FIVE[n] for n in names if n in FIVE}
    return got.pop() if len(got) == 1 else None


def five_rows(store: Any) -> list[dict[str, Any]]:
    """Every row of the five targets in the store (the taste row, its concept
    twin, the opinion): its sign, retired mark and kind."""
    from mind import becoming, taste, taste_origin

    out = []
    stores = (("taste", taste.load(store).get("targets") or {}),
              ("opinion", becoming.opinions_load(store).get("opinions") or {}))
    for what, rows in stores:
        for key, row in rows.items():
            if not isinstance(row, Mapping) or five_sign(what, key, row) is None:
                continue
            mark = row.get(taste.RETIRED)
            value = row.get("charge") if what == "taste" else row.get("stance")
            out.append({"what": what, "key": str(key),
                        "kind": apply_kind({"what": what, "key": key,
                                            "gated": taste.gated(row) if what == "taste"
                                            else 0.0}),
                        "sign": "+" if taste_origin.row_sign(what, row) > 0 else "-",
                        "value": value, "want": "+" if five_sign(what, key, row) > 0 else "-",
                        "retired": (mark.get("moved_to") and f"moved:{mark['moved_to']}"
                                    or f"retired:{mark.get('origin')}")
                        if isinstance(mark, Mapping) else bool(mark),
                        "status": row.get("status") if what == "opinion" else None,
                        "sign_was": row.get(taste_origin.SIGN_WAS)})
    return sorted(out, key=lambda r: (r["what"], r["key"]))


def pass_plan(store: Any, journal: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """DECISION 401's plan from the store and the full pass's journal, read
    only, NO MODEL CALL. Per field: CAUGHT retired; a STATE of its own moved
    (a row both caught and a state is retired, not moved); the five corrected
    by name on every row and never retired (a five that is a state is
    corrected AND moved); everything else left exactly as it is. A row
    already retired or moved is done (`held_all` leaves a moved row out, and
    its retired mark is read here), so a second plan after the apply is
    zeros."""
    from mind import becoming, taste, taste_origin

    targets = taste.load(store).get("targets") or {}
    opinions = becoming.opinions_load(store).get("opinions") or {}
    held = {journal_key(i): i for i in taste_origin.held_all(store)}
    zero = {k: 0 for k in APPLY_KINDS}
    counts = {"retire": dict(zero), "move": dict(zero), "correct": dict(zero)}
    retire, move, correct = [], [], []
    not_held = 0
    for key, result in journal.items():
        item = held.get(key)
        if item is None:
            not_held += 1
            continue
        row = (targets if item["what"] == "taste" else opinions).get(item["key"])
        if not isinstance(row, Mapping) or row.get(taste.RETIRED):
            continue
        five = five_sign(item["what"], item["key"], row)
        judged = {**item, "result": result}
        if five is not None:
            judged["polarity"] = five
        if class_of(result) == "caught" and five is None:
            retire.append(judged)
            counts["retire"][apply_kind(item)] += 1
        elif target_of(result) == "state" and not result.get("refused"):
            move.append(judged)
            counts["move"][apply_kind(item)] += 1
    for what, rows in (("taste", targets), ("opinion", opinions)):
        for key, row in rows.items():
            sign = five_sign(what, key, row) if isinstance(row, Mapping) else None
            if sign is None or taste_origin.row_sign(what, row) == sign:
                continue
            correct.append({"what": what, "key": str(key), "sign": sign})
            gated = taste.gated(row) if what == "taste" else 0.0
            counts["correct"][apply_kind({"what": what, "key": key, "gated": gated})] += 1
    return {"counts": counts, "not_held": not_held,
            "retire": retire, "move": move, "correct": correct}


def journal_summary(journal: Mapping[str, Mapping[str, Any]]) -> dict[str, int]:
    """The journal alone, by the brief's fields."""
    out = {"lines": len(journal), "caught": 0, "state": 0, "caught_and_state": 0,
           "none_shown": 0, "unclear": 0}
    for r in journal.values():
        caught, state = class_of(r) == "caught", target_of(r) == "state"
        out["caught"] += caught
        out["state"] += state
        out["caught_and_state"] += caught and state
        out["none_shown"] += r.get("shown_sign") == "none"
        out["unclear"] += target_of(r) == "unclear"
    return out


def run_apply_pass(db: str, journal_path: str, *, apply: bool, now: float,
                   expect: str | None = None, active: Any = brain_active) -> dict[str, Any]:
    """DECISION 401: `--apply-pass JOURNAL`. A DRY RUN by default (the store
    read-only): the counts to retire / move / correct by kind and every row
    of the five before. `--apply --expect DRY.json` (the dry run's output):
    refused while the brain is active; the plan computed again on the store
    it writes and ASSERTED equal to the dry run's before the first write;
    then the sign corrections, the retirements and the moves, by row; the
    five's rows after. No model is called in any mode."""
    from brain.store import Store

    from mind import circumstance, taste_origin

    journal = read_journal(journal_path)
    if not journal:
        raise SystemExit(f"refused: no journal lines read from {journal_path}")
    with Store.open_read_only(db) as store:
        plan = pass_plan(store, journal)
        out = {"dry_run": not apply, "mode": "401-apply-pass", "journal": str(journal_path),
               "journal_counts": journal_summary(journal), "counts": plan["counts"],
               "not_held": plan["not_held"], "five_before": five_rows(store)}
    if not apply:
        return out
    if not expect:
        raise SystemExit("refused: --apply needs --expect, the dry run's output")
    expected = json.loads(Path(expect).read_text(encoding="utf-8")).get("counts")
    if expected != plan["counts"]:
        raise SystemExit(f"refused: the plan's counts {plan['counts']} differ from the "
                         f"dry run's {expected}")
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste and opinion rows and would write over this")
    with Store.open(db) as store:
        plan = pass_plan(store, journal)
        if plan["counts"] != expected:
            raise SystemExit(f"refused: the plan's counts {plan['counts']} on the open "
                             f"store differ from the dry run's {expected}")
        corrected = taste_origin.correct_sign(store, plan["correct"], now=now)
        taste_origin.sign_rows(store, corrected, now=now)
        retired = taste_origin.retire(store, plan["retire"], now=now)
        moved = circumstance.move(store, plan["move"], now=now)
        out["applied"] = {"corrected": len(corrected), "retired": retired, "moved": moved}
        out["applied_equal"] = (
            len(corrected) == sum(plan["counts"]["correct"].values())
            and retired["taste"] + retired["opinion"] == sum(plan["counts"]["retire"].values())
            and moved["taste"] + moved["opinion"] == sum(plan["counts"]["move"].values()))
        out["five_after"] = five_rows(store)
    return out


async def _run(store: Any, gateway: Any, *, apply: bool, now: float, session_id: str,
               limit: int | None, examples: int,
               journal: str | Path | None = None, deadline_s: float = DEADLINE_S,
               target: bool = False, from_journal: str | Path | None = None,
               recheck_caught: bool = False, full_pass: bool = False) -> dict[str, Any]:
    from mind import taste_origin

    if full_pass:
        return await _run_full(store, gateway, session_id=session_id, limit=limit,
                               examples=examples, journal=journal, deadline_s=deadline_s)
    if recheck_caught:
        return await _run_recheck(store, gateway, session_id=session_id, limit=limit,
                                  journal=journal, from_journal=from_journal,
                                  deadline_s=deadline_s)
    if target:
        return await _run_target(store, gateway, apply=apply, now=now,
                                 session_id=session_id, limit=limit, examples=examples,
                                 journal=journal, from_journal=from_journal,
                                 deadline_s=deadline_s)
    items = taste_origin.held(store)
    if limit is not None:
        items = items[:limit]
    judged = await judge_all(store, gateway, items, session_id=session_id, journal=journal,
                             deadline_s=deadline_s)
    out = {"dry_run": not apply, **report(judged, examples=examples)}
    if apply:
        out["retired"] = taste_origin.retire(store, judged, now=now)
    return out


def run(db: str, *, apply: bool, now: float, gateway: Any, session_id: str,
        limit: int | None = None, examples: int = EXAMPLES,
        active: Any = brain_active, journal: str | Path | None = None,
        deadline_s: float = DEADLINE_S, target: bool = False,
        from_journal: str | Path | None = None,
        recheck_caught: bool = False, full_pass: bool = False) -> dict[str, Any]:
    from brain.store import Store

    kw = {"apply": apply, "now": now, "session_id": session_id, "limit": limit,
          "examples": examples, "journal": journal, "deadline_s": deadline_s,
          "target": target, "from_journal": from_journal,
          "recheck_caught": recheck_caught, "full_pass": full_pass}
    if (recheck_caught or full_pass) and apply:
        raise SystemExit("refused: --recheck-caught and --full-pass are dry runs only")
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
    ap.add_argument("--deadline", type=float, default=DEADLINE_S,
                    help="seconds, every Tier A call's deadline (brief 945)")
    ap.add_argument("--target", action="store_true",
                    help="brief 945 (c): ask what each own/shared target is (thing / "
                    "state / unclear); --apply moves the states to mind.circumstance")
    ap.add_argument("--from-journal", default="",
                    help="with --target: the 930b journal; only its own/shared are asked")
    ap.add_argument("--recheck-caught", action="store_true",
                    help="brief 945 rider: re-judge only the items --from-journal "
                    "classed CAUGHT under the restated instruction, into the NEW "
                    "--journal; a dry run (read-only)")
    ap.add_argument("--full-pass", action="store_true",
                    help="planning's ruling: every held taste and opinion (and the "
                    "caught), one journaled call each: origin, target_is, shown_sign, "
                    "own_ground_found; read-only, no apply")
    ap.add_argument("--replay", default="",
                    help="brief 945's bar: a JSONL of {key, target}; prints one "
                    "{key, kind, target_named} line per key (read-only)")
    ap.add_argument("--apply-pass", default="",
                    help="decision 401: the 945 full pass's JOURNAL applied with no "
                    "model call (caught retired, states moved, the five signs "
                    "corrected); a dry run unless --apply --expect DRY.json")
    ap.add_argument("--expect", default="",
                    help="with --apply-pass --apply: the dry run's printed output; the "
                    "apply is refused when its counts differ")
    args = ap.parse_args(argv)
    if args.apply_pass:
        print(json.dumps(run_apply_pass(args.db, args.apply_pass, apply=args.apply,
                                        now=time.time(), expect=args.expect or None),
                         indent=1, ensure_ascii=False))
        return 0
    if args.replay:
        from brain.store import Store

        with Store.open_read_only(args.db) as store:
            got = asyncio.run(replay(store, gateway_from(args), read_replay(args.replay),
                                     session_id=live_session(args.env),
                                     deadline_s=args.deadline))
        for row in got:
            print(json.dumps(row, ensure_ascii=False))
        return 0
    print(json.dumps(run(args.db, apply=args.apply, now=time.time(),
                         gateway=gateway_from(args), session_id=live_session(args.env),
                         limit=args.limit, examples=args.examples,
                         journal=args.journal or None, deadline_s=args.deadline,
                         target=args.target, from_journal=args.from_journal or None,
                         recheck_caught=args.recheck_caught, full_pass=args.full_pass),
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
