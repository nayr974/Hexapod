#!/usr/bin/env python3
"""Brief 702f (6): proof before it arms -- 702e's first live hour, replayed
through 702f's code offline.

THE HOUR: 2026-12-01 22:04:48-23:04:48Z (`--from`, `--to`), the first after
702e's repair. Its record is in the store: the look's namings
(`subconscious.look` rows, `objects`), the detector's names on each renamed
thing (`object.rename` rows carry the thing's `names` counts), the joins 702e
made (`state.perception.objects.vocabulary.joins`) and Tier B's verdicts on the
pairs it judged (`.judgements`, 86 on the row read 23:52Z).

WHAT IT REPLAYS, through the shipped classes (no second copy of a rule):

* THE JOINS. A `vocabulary.TierBook` with the fixed aliases only (702e's
  repair had retracted the rest), the encoder's cosines (`--feats`, the
  feature cache as JSON) and, in time order, every judged pair at the time it
  was judged and every near-text join at the time it was made, each put
  through `TierBook.try_join` (one level deep, no chains, the fixed aliases
  fixed). The verdicts are 702f's question ("is every A a kind of B?", both
  ways), from:
    --judge tierb     Tier B itself (`vocabulary.NameJudge` over
                      `gist.TierBClient`; its address and key from the
                      environment, as perception's unit has them). Each pair
                      is two one-word calls; every pair a join needs (an
                      alias's kinds against the general name) is asked too.
                      `--answers FILE` keeps the answers, so a re-run asks
                      nothing twice.
    --judge recorded  702e's verdicts read as kinds (a "same" with general G
                      is "the other is a kind of G"; "different" is
                      different): the OLD answers through the NEW rules --
                      it shows what the rules alone refuse. A pair no verdict
                      covers is reported as unasked and its join waits.
* THE RENAMES. Each renamed thing (`object.rename` rows), its detector names
  between two rows spread evenly over the interval, the look's names at each
  look's time, through `objects.ObjectModel` (`_vote`, `look`: 702f's weight
  rule). The same streams through 702e's rule (the look's latest word wins,
  `why: look`) are counted beside it as the calibration: that count should
  sit near the 365 the hour wrote. Only things that were renamed carry their
  names in the ledger, so a thing never renamed is not in either count.

OUTPUT: the resulting alias table VERBATIM, every refusal with its blocking
pair, every kind-of ("same") verdict, the rename counts against the hour's
rows, and (with `--json-out`) all of it as JSON.

EXTRACTING (stdlib only, read-only; run where the store is, or piped to
that box's python3 so nothing is written there: `--extract-to -` prints it):
    ssh ryan@192.168.88.1 'python3 - --db /home/ryan/.local/share/hexapod/hexapod.db \\
        --extract-to -' < tools/replay_joins_702f.py > rows-702f.json
  and the features (needs numpy; the live venv's python):
    python tools/replay_joins_702f.py --feats-npz \\
        ~/.local/state/hexapod/perception/text_feats.npz --extract-to /tmp/feats-702f.json

REPLAYING:
    tools/replay_joins_702f.py --rows ROWS.json[.gz] --feats FEATS.json[.gz] \\
        [--judge recorded|tierb] [--answers FILE] [--json-out FILE]

A name judgement is a bare chat completion (no session, no turn); it goes to
Tier B at the gist's priority and nowhere near the robot's session.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import math
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

FROM = "2026-12-01T22:04:48Z"
TO = "2026-12-01T23:04:48Z"
VOCAB_KEY = "perception.objects.vocabulary"
LOOK_EVENT = "subconscious.look"
OBJECT_EVENTS = ("object.rename", "object.enter", "object.leave", "object.re_mint")


def epoch(iso: str) -> float:
    return _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()


def _load(path: str | Path) -> Any:
    raw = Path(path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw)


# ---------------------------------------------------------------- extract


def extract_rows(db: str, since: str, until: str) -> dict[str, Any]:
    """The vocabulary row and the hour's look and object rows, read-only."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        got = con.execute("select updated_at, json from state where key=?",
                          (VOCAB_KEY,)).fetchone()
        marks = ",".join("?" * len(OBJECT_EVENTS))
        rows = con.execute(
            "select id, ts, source, json from ledger where ts >= ? and ts < ? and ("
            f"(source = 'perception' and json_extract(json, '$.event') in ({marks})) or "
            "(source = 'appraiser' and json_extract(json, '$.event') = ?)) order by id",
            (since.rstrip("Z"), until.rstrip("Z"), *OBJECT_EVENTS, LOOK_EVENT)).fetchall()
    finally:
        con.close()
    return {"from": since, "to": until,
            "vocab": {"updated_at": got[0], "json": json.loads(got[1])} if got else None,
            "ledger": [{"id": i, "ts": ts, "source": src, "json": json.loads(body)}
                       for i, ts, src, body in rows]}


def extract_feats(npz: str) -> dict[str, Any]:
    import numpy as np

    z = np.load(npz, allow_pickle=False)
    return {"names": [str(x) for x in z["names"]],
            "feats": [[round(float(v), 6) for v in row] for row in z["feats"]]}


def cosines(feats: dict[str, Any] | None):
    table: dict[str, list[float]] = {}
    if feats:
        table = dict(zip(feats["names"], feats["feats"], strict=False))

    def similar(a: str, b: str) -> float | None:
        fa, fb = table.get(a), table.get(b)
        if fa is None or fb is None:
            return None
        na = math.sqrt(sum(x * x for x in fa))
        nb = math.sqrt(sum(x * x for x in fb))
        if not na or not nb:
            return None
        return sum(x * y for x, y in zip(fa, fb, strict=False)) / (na * nb)

    return similar


# ---------------------------------------------------------------- judges


class RecordedJudge:
    """702e's verdicts, read as 702f's: the old answers through the new rules."""

    def __init__(self, judgements: dict[str, dict[str, Any]]):
        from perception.vocabulary import DIFFERENT, KIND, KIND_QUESTION, pair_key

        self.out: dict[str, dict[str, Any]] = {}
        for v in judgements.values():
            pair = [str(x) for x in v.get("pair") or ()]
            if len(pair) != 2 or v.get("by") not in ("tier_b", None):
                continue
            if v.get("verdict") == "same" and v.get("general") in pair:
                g = str(v["general"])
                s = pair[0] if pair[1] == g else pair[1]
                got = {"verdict": KIND, "general": g, "specific": s}
            else:
                got = {"verdict": DIFFERENT, "general": None, "specific": None}
            self.out[pair_key(*pair)] = {**got, "question": KIND_QUESTION,
                                         "replies": {"recorded": v.get("reply")}}
        self.unasked: list[tuple[str, str]] = []
        self._key = pair_key

    def ask(self, a: str, b: str) -> dict[str, Any] | None:
        got = self.out.get(self._key(a, b))
        if got is None:
            self.unasked.append((a, b))
        return got


class TierBJudge:
    """702f's question on Tier B, cached in `--answers`."""

    def __init__(self, answers: str | None):
        from perception.gist import TierBClient
        from perception.vocabulary import JUDGE_MAX_TOKENS, NameJudge, pair_key

        client = TierBClient()
        if not client.url:
            raise SystemExit("refused: no Tier B address in the environment "
                             "(PERCEPTION_GIST_URL or BRAIN_TIER_B_URL)")
        client.max_tokens = JUDGE_MAX_TOKENS
        self.judge = NameJudge(client)
        self.path = Path(answers) if answers else None
        self.cache: dict[str, dict[str, Any]] = (
            _load(self.path) if self.path and self.path.exists() else {})
        self._key = pair_key
        self.unasked: list[tuple[str, str]] = []
        self.failed: list[tuple[str, str, str]] = []

    def ask(self, a: str, b: str) -> dict[str, Any] | None:
        key = self._key(a, b)
        if key not in self.cache:
            try:
                self.cache[key] = self.judge.ask(a, b)
            except Exception as exc:  # noqa: BLE001 -- a failed ask is reported
                self.failed.append((a, b, f"{type(exc).__name__}: {exc}"[:120]))
                return None
            if self.path:
                self.path.write_text(json.dumps(self.cache, indent=1, sort_keys=True))
        return self.cache[key]


# ---------------------------------------------------------------- the joins


def replay_joins(vocab: dict[str, Any], similar, judge, since: str, until: str,
                 *, all_pairs: bool = True) -> dict[str, Any]:
    from perception.vocabulary import MUTUAL, TierBook, pair_key

    clock = {"t": epoch(since)}
    book = TierBook((), wall=lambda: clock["t"], similar=similar)
    book.can_judge = True
    judgements = {k: v for k, v in (vocab.get("judgements") or {}).items()
                  if isinstance(v, dict)}
    steps: list[tuple[float, str, Any]] = []
    for v in judgements.values():
        at = v.get("at")
        if at and (all_pairs or since <= at < until):
            steps.append((epoch(at), "pair", (list(v["pair"]), v.get("cos"))))
    for j in vocab.get("joins") or ():
        if j.get("rule") == "near_text" and j.get("at") and since <= j["at"] < until:
            steps.append((epoch(j["at"]), "near", (j["keep"], j["alias"], j.get("cos"))))
    steps.sort(key=lambda s: (s[0], s[1], json.dumps(s[2])))

    def give(a: str, b: str) -> bool:
        if book.verdict(a, b) is not None:
            return True
        got = judge.ask(a, b)
        if got is None:
            return False
        book.judged({"pair": [a, b], "cos": similar(a, b), **got})
        return book.verdict(a, b) is not None

    def attempt(keep: str, alias: str, rule: str, cos: Any) -> str:
        out = "wait"
        for _ in range(6):          # each round answers the pairs the join needs
            out = book.try_join(keep, alias, rule=rule, cos=cos)
            if out != "wait":
                return out
            pending = list(book.to_judge())
            if not all([give(m, h) for m, h, _c in pending]):
                return "wait"
        return out

    # Which name of a pair was the LISTED one is not on the row; 702e's own
    # join of the pair names the name it kept, else the plainer (shorter).
    kept = {pair_key(j["alias"], j["keep"]): str(j["keep"])
            for j in vocab.get("joins") or () if j.get("alias") and j.get("keep")}

    def keep_of(a: str, b: str) -> tuple[str, str]:
        k = kept.get(pair_key(a, b)) or min((a, b), key=lambda n: (len(n), n))
        return k, (b if k == a else a)

    waits: list[list[str]] = []
    joined_at: list[tuple[float, dict[str, str], list]] = [
        (clock["t"], dict(book.aliases), book.label_relations())]
    for at, kind, data in steps:
        clock["t"] = at
        if kind == "pair":
            (a, b), cos = data
            if not give(a, b):
                continue
            v = book.verdict(a, b)
            # BRIEF 702f revision (A): only a MUTUAL verdict joins; a kind is
            # a relation (`book.relations()`), never an alias.
            if v.get("verdict") != MUTUAL:
                joined_at.append((at, dict(book.aliases), book.label_relations()))
                continue
            keep, alias = keep_of(a, b)
            if attempt(keep, alias, "mutual", cos) == "wait":
                waits.append([alias, keep])
        else:
            keep, alias, cos = data
            if attempt(keep, alias, "near_text", cos) == "wait":
                waits.append([alias, keep])
        joined_at.append((at, dict(book.aliases), book.label_relations()))
    kinds = book.relations()
    from perception.vocabulary import FIXED_ALIASES, FIXED_KEEPS

    pairs_ok = []
    for alias, head in sorted(book.aliases.items()):
        how = book.same(alias, head)
        cos = similar(alias, head)
        pairs_ok.append([alias, head, how, None if cos is None else round(cos, 4)])
    arm = {
        "aliases_near_text_mutual_or_fixed": all(
            r[2] in ("near_text", "mutual", "fixed") for r in pairs_ok),
        "fixed_kept": all(book.aliases.get(a) == v for a, v in FIXED_ALIASES.items())
        and not any(k in book.aliases for k in FIXED_KEEPS),
    }
    mutual = sorted(v["pair"] for v in book.judgements.values() if v.get("verdict") == MUTUAL)
    different = sorted(v["pair"] for v in book.judgements.values()
                       if v.get("verdict") == "different")
    refusals = [{"alias": j["alias"], "keep": j["keep"], "rule": j["rule"],
                 "blocked_by": j["blocked_by"], "why": j["why"], "at": j["at"]}
                for j in book.joins if j.get("state") == "refused"]
    applied = [{"alias": j["alias"], "keep": j["keep"], "rule": j["rule"], "at": j["at"],
                "moved": j.get("moved") or []}
               for j in book.joins if j.get("state") == "applied"]
    return {"aliases": dict(sorted(book.aliases.items())), "refusals": refusals,
            "applied": applied, "relations": kinds, "mutual": mutual,
            "different": len(different), "pairs": len(judgements),
            "pairs_in_hour": sum(1 for v in judgements.values()
                                 if since <= str(v.get("at") or "") < until),
            "waiting": waits, "unasked": sorted({tuple(sorted(p)) for p in judge.unasked}),
            "failed": list(getattr(judge, "failed", [])),
            "alias_pairs": pairs_ok, "arm": arm,
            "_timeline": joined_at, "_key": pair_key}


# ---------------------------------------------------------------- the renames


def _resolver(timeline: list[tuple[float, dict[str, str]]]):
    """label -> label through the alias table as it stood at a time."""
    from perception.vocabulary import label_of

    def at(t: float):
        table = timeline[0][1]
        for when, aliases, *_rel in timeline:
            if when <= t:
                table = aliases
            else:
                break

        def resolve(name: str) -> str:
            seen = set()
            n = name.replace("_", " ")
            while n in table and n not in seen:
                seen.add(n)
                n = table[n]
            return label_of(n)

        return resolve

    return at


def live_timeline(vocab: dict[str, Any], since: str) -> list[tuple]:
    """702e's alias table through the hour, from its own join records."""
    from perception.vocabulary import FIXED_ALIASES

    table = dict(FIXED_ALIASES)
    out = [(epoch(since), dict(table))]
    for j in sorted((j for j in vocab.get("joins") or ()
                     if j.get("rule") in ("judged", "near_text") and j.get("at")),
                    key=lambda j: j["at"]):
        table[j["alias"]] = j["keep"]
        for x in j.get("moved") or ():
            table[x] = j["keep"]
        out.append((epoch(j["at"]), dict(table)))
    return out


def streams(ledger: list[dict[str, Any]], order: str = "interleave") -> tuple[dict, list]:
    """Each renamed thing's detector sightings in time order, and the looks.

    Between two of a thing's rename rows only the COUNTS are known, not the
    order of the sightings: `interleave` alternates the names evenly over the
    interval (the most flips the counts allow); `blocks` gives each name's
    sightings in one run (the fewest). The renamed-to name comes last in both,
    as the row says it led then."""
    from perception.vocabulary import clean_name

    looks = []
    per_key: dict[str, list[tuple[float, dict[str, int], str]]] = {}
    life: dict[str, list[float]] = {}
    for r in ledger:
        j, t = r["json"], epoch(r["ts"])
        ev = j.get("event")
        if ev == LOOK_EVENT:
            names = [n for n in (clean_name(x) for x in j.get("objects") or ()) if n]
            if names:
                looks.append((t, names))
            continue
        key = j.get("key")
        if not key:
            continue
        span = life.setdefault(key, [t, t])
        span[0], span[1] = min(span[0], t), max(span[1], t)
        if ev == "object.rename":
            per_key.setdefault(key, []).append((t, dict(j.get("names") or {}), j.get("to")))
    things = {}
    for key, snaps in per_key.items():
        first = key.split(":")[1]
        prev_t, prev = life[key][0], {first: 0}
        votes: list[tuple[float, str]] = []
        for t, names, to in sorted(snaps, key=lambda s: s[0]):
            deltas = sorted(((n, max(0, int(c) - prev.get(n, 0))) for n, c in names.items()),
                            key=lambda x: (x[0] == to, x[0]))
            if order == "blocks":
                seq = [n for n, d in deltas for _ in range(d)]
            else:
                left = {n: d for n, d in deltas}
                seq = []
                while any(left.values()):
                    for n, _d in deltas:
                        if left[n]:
                            seq.append(n)
                            left[n] -= 1
                if to in seq:
                    seq.remove(to)
                    seq.append(to)
            # interleave the names over the interval, the renamed-to name last
            for i, n in enumerate(seq):
                frac = (i + 1) / len(seq)
                votes.append((prev_t + (t - prev_t) * frac, n))
            prev_t, prev = t, {**prev, **{n: int(c) for n, c in names.items()}}
        last = max(snaps, key=lambda s: s[0])
        things[key] = {"first": first, "votes": votes, "life": life[key],
                       "seen": sum(int(c) for c in last[1].values()), "label_702e": last[2]}
    return things, sorted(looks)


def replay_renames(ledger, live_tl, new_tl, order: str = "interleave") -> dict[str, Any]:
    from perception import objects as obj

    things, looks = streams(ledger, order)
    live_at, new_at = _resolver(live_tl), _resolver(new_tl)

    def relations_at(t: float) -> frozenset:
        rel = new_tl[0][2] if len(new_tl[0]) > 2 else []
        for when, _aliases, *more in new_tl:
            if when > t:
                break
            rel = more[0] if more else rel
        return frozenset(tuple(r) for r in rel)

    # 702e's rule, the calibration: the look's latest word on a label wins.
    def given(label: str, t: float, resolve) -> float | None:
        best = None
        for lt, names in looks:
            if lt > t:
                break
            for n in names:
                if label in (resolve(n), "_".join(n.split())):
                    best = lt
        return best

    old_count, old_pairs = 0, Counter()
    for th in things.values():
        label, names = th["first"], {th["first"]: 0}
        for t, n in th["votes"]:
            resolve = live_at(t)
            names[n] = names.get(n, 0) + 1
            if n == label:
                continue
            g_new, g_old = given(n, t, resolve), given(label, t, resolve)
            if (resolve(label) == n
                    or (g_new is not None and (g_old is None or g_new > g_old))
                    or (names[n] > names.get(label, 0)
                        and (g_old is None or (g_new is not None and g_new >= g_old)))):
                old_pairs[(label, n)] += 1
                old_count += 1
                label = n

    # 702f's rule, through the object model itself.
    clock = {"t": 0.0}
    model = obj.ObjectModel()
    model.wall = lambda: clock["t"]
    events: list[tuple[float, int, str, Any]] = []
    for key, th in things.items():
        events.append((th["life"][0], 0, "born", key))
        events += [(t, 1, "vote", (key, n)) for t, n in th["votes"]]
        events.append((th["life"][1] + 1e-3, 3, "gone", key))
    events += [(t, 2, "look", names) for t, names in looks]
    events.sort(key=lambda e: (e[0], e[1]))
    alive: set[str] = set()
    for t, _o, kind, data in events:
        clock["t"] = t
        resolve = new_at(t)
        model.resolve_label = resolve
        model.relations = relations_at(t)
        if kind == "born":
            first = things[data]["first"]
            model.entities[data] = obj.ObjectEntity(
                key=data, label=resolve(first), first_seen=t, last_seen=t,
                persistence=0.5, bearing=0.0, sightings=0)
            model.entities[data].names = {resolve(first): 0}
            alive.add(data)
        elif kind == "vote":
            key, n = data
            entity = model.entities.get(key)
            if entity is not None:
                model._vote(entity, resolve(n))
        elif kind == "look":
            model.look([resolve(n) for n in data], in_view=lambda e: e.key in alive)
        else:
            alive.discard(data)
    new_pairs = Counter((e["from"], e["to"]) for e in model.rename_events)
    rel = model.relations
    top = sorted(things, key=lambda k: (-things[k]["seen"], k))[:30]
    thirty = []
    for key in top:
        e = model.entities[key]
        given = sorted(e.look_names)
        general = [g for g in given if (g, e.label) in rel]
        thirty.append({"key": key, "seen": things[key]["seen"],
                       "label_702e": things[key]["label_702e"], "label_702f": e.label,
                       "look_gave": given, "more_general_than_the_look": general})
    return {"things": len(things), "looks": len(looks),
            "thirty": thirty,
            "renames_702e_replayed": old_count,
            "renames_702f": model.renames,
            "renames_702f_by_why": dict(Counter(e["why"] for e in model.rename_events)),
            "top_702e_replayed": [[f"{a}->{b}", n] for (a, b), n in old_pairs.most_common(10)],
            "top_702f": [[f"{a}->{b}", n] for (a, b), n in new_pairs.most_common(10)]}


# ---------------------------------------------------------------- main


def run(rows: dict[str, Any], feats: dict[str, Any] | None, judge_kind: str,
        answers: str | None = None, *, all_pairs: bool = True) -> dict[str, Any]:
    since, until = rows.get("from") or FROM, rows.get("to") or TO
    vocab = (rows.get("vocab") or {}).get("json") or {}
    ledger = [r for r in rows.get("ledger") or () if since.rstrip("Z") <= r["ts"].rstrip("Z")
              < until.rstrip("Z")]
    similar = cosines(feats)
    judge = (TierBJudge(answers) if judge_kind == "tierb"
             else RecordedJudge(vocab.get("judgements") or {}))
    joins = replay_joins(vocab, similar, judge, since, until, all_pairs=all_pairs)
    timeline = joins.pop("_timeline")
    renames = {order: replay_renames(ledger, live_timeline(vocab, since), timeline, order)
               for order in ("interleave", "blocks")}
    joins.pop("_key", None)
    hour = Counter(r["json"].get("event") for r in ledger)
    worst = max(x["renames_702f"] for x in renames.values())
    flagged = [t["key"] for t in renames["interleave"]["thirty"]
               if t["more_general_than_the_look"]]
    bad_pairs = [p for p in joins["alias_pairs"]
                 if p[2] not in ("near_text", "mutual", "fixed")]
    arm = {
        "1 every alias pair is near-text, mutual or fixed": {
            "pass": joins["arm"]["aliases_near_text_mutual_or_fixed"],
            "evidence": f"{len(joins['alias_pairs'])} pairs, not so: {bad_pairs}"},
        "2 no fixed alias re-pointed": {
            "pass": joins["arm"]["fixed_kept"],
            "evidence": {a: joins["aliases"].get(a) for a in
                         ("laptop", "monitor", "water bottle", "screen", "bottle")}},
        "3 renames under 58": {
            "pass": worst < 58,
            "evidence": {k: v["renames_702f"] for k, v in renames.items()}},
        "4 none of the thirty more general than the look gave it": {
            "pass": not flagged, "evidence": f"flagged: {flagged}"},
    }
    return {"from": since, "to": until, "judge": judge_kind, "arm": arm,
            "hour_rows": {e: hour.get(e, 0) for e in (*OBJECT_EVENTS, LOOK_EVENT)},
            "joins": joins, "renames": renames}


def render(out: dict[str, Any]) -> str:
    j, r, h = out["joins"], out["renames"], out["hour_rows"]
    lines = [f"REPLAY 702f  {out['from']} .. {out['to']}  judge={out['judge']}",
             f"pairs on the row: {j['pairs']} ({j['pairs_in_hour']} judged in the hour)",
             "", "ALIAS TABLE (verbatim):", json.dumps(j["aliases"], indent=1),
             "", f"REFUSALS ({len(j['refusals'])}):"]
    lines += [f"  {x['alias']} -> {x['keep']} ({x['rule']}): blocked by "
              f"{x['blocked_by'][0]} / {x['blocked_by'][1]} [{x['why']}]"
              for x in j["refusals"]]
    lines += ["", f"JOINS MADE ({len(j['applied'])}):"]
    lines += [f"  {x['alias']} -> {x['keep']} ({x['rule']})" for x in j["applied"]]
    lines += ["", f"RELATIONS ({len(j['relations'])}), the kind-of verdicts, specific < general:"]
    lines += [f"  {s} < {g}" for s, g in j["relations"]]
    lines += [f"MUTUAL ({len(j['mutual'])}): {j['mutual']}",
              f"DIFFERENT: {j['different']}",
              f"WAITING ON A VERDICT ({len(j['waiting'])}): {j['waiting']}",
              f"UNASKED ({len(j['unasked'])}): {j['unasked']}",
              f"FAILED ASKS ({len(j['failed'])}): {j['failed']}",
              "", f"RENAMES: the hour wrote {h['object.rename']} object.rename rows "
              f"({r['interleave']['things']} renamed things, "
              f"{r['interleave']['looks']} looks)"]
    for order, x in r.items():
        lines += [f" streams={order}:",
                  f"  702e's rule replayed on the same streams: {x['renames_702e_replayed']}"
                  " (the calibration)",
                  f"  702f's weight rule: {x['renames_702f']}  by why: "
                  f"{x['renames_702f_by_why']}",
                  f"  top 702e replayed: {x['top_702e_replayed']}",
                  f"  top 702f: {x['top_702f']}"]
    lines += [f"the hour's other rows: enter {h['object.enter']}, leave "
              f"{h['object.leave']}, re_mint {h['object.re_mint']}"]
    x = r["interleave"]
    lines += ["", "THE THIRTY MOST-SEEN THINGS at the hour's end (streams=interleave):",
              f"  {'key':34s} {'seen':>5s}  {'702e left':22s} {'702f':22s} look gave"]
    lines += [f"  {t['key']:34s} {t['seen']:5d}  {str(t['label_702e']):22s} "
              f"{t['label_702f']:22s} {','.join(t['look_gave']) or '-'}"
              + (f"  MORE GENERAL THAN {t['more_general_than_the_look']}"
                 if t["more_general_than_the_look"] else "")
              for t in x["thirty"]]
    lines += ["", "ALIAS PAIRS (alias, head, how, cosine):"]
    lines += [f"  {a} -> {hd}: {how} {cos}" for a, hd, how, cos in j["alias_pairs"]]
    arm = out["arm"]
    lines += ["", "ARM CONDITIONS:"]
    lines += [f"  {k}: {'PASS' if v['pass'] else 'FAIL'}  {v['evidence']}"
              for k, v in arm.items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", help="extract the hour's rows from this store (read-only)")
    ap.add_argument("--feats-npz", help="extract the feature cache (needs numpy)")
    ap.add_argument("--extract-to", help="write the extract here and stop")
    ap.add_argument("--from", dest="since", default=FROM)
    ap.add_argument("--to", dest="until", default=TO)
    ap.add_argument("--rows", help="the extracted rows (JSON, .gz allowed)")
    ap.add_argument("--feats", help="the extracted features (JSON, .gz allowed)")
    ap.add_argument("--judge", choices=("recorded", "tierb"), default="recorded")
    ap.add_argument("--answers", help="tierb: the answers cache (read, then written)")
    ap.add_argument("--json-out", help="write the whole result as JSON here")
    ap.add_argument("--hour-pairs-only", action="store_true",
                    help="replay only the pairs judged inside the hour (default: every "
                         "pair on the row, at the time it was judged)")
    args = ap.parse_args(argv)
    if args.extract_to:
        if args.db:
            data = extract_rows(args.db, args.since, args.until)
        elif args.feats_npz:
            data = extract_feats(args.feats_npz)
        else:
            ap.error("--extract-to needs --db or --feats-npz")
        if args.extract_to == "-":
            sys.stdout.write(json.dumps(data))
        else:
            Path(args.extract_to).write_text(json.dumps(data))
            print(f"wrote {args.extract_to}")
        return 0
    if not args.rows:
        ap.error("--rows is required to replay")
    out = run(_load(args.rows), _load(args.feats) if args.feats else None,
              args.judge, args.answers, all_pairs=not args.hour_pairs_only)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(out, indent=1))
    print(render(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
