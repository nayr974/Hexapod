#!/usr/bin/env python3
"""Task 111 D.2: how often does ONE PERSON become TWO KEYS within a visit?

Read-only against the live store. Prints ids, counts and timings only; no
`turns.text`, no ledger text field, no `SELECT *`, no `SELECT json` printed.

A VISIT is built from the presence timeline, not from a fixed clock bucket:

  * per-key EPISODES: every `person.enter` / `person.reappear` opens an episode
    for that `key`; the next `person.leave` for the same key closes it; an
    unclosed episode is closed at its last event + GRACE_S.
  * a VISIT is a maximal union of episodes that overlap or are separated by
    less than GAP_S of nobody-present. Reported at four GAP_S so the number is
    not an artefact of one boundary.

CHURN, two ways, because they answer different questions:
  raw      = distinct `key` values in the visit
  residual = distinct keys after collapsing the migration edges the store DOES
             record: `person.identity_resolved.was_key` (anon: -> id:) and
             `person.enter.retired_from` (anon: -> id:). The `tr:` -> `anon:`
             edge is recorded NOWHERE, which is why it cannot be collapsed.

Both are reported all-time AND for the last 7 days, in the same run, as the
all-time control CLAUDE.md's ts rule asks for.

RUN BY ITS AUTHOR on gx10-1, 2026-09-25 23:4xZ, exit 0. A script published unrun
is a claim, not an artefact (CLAUDE.md). Its output is quoted in
`docs/results/111-phase-5-carried-items.md` section 7.2 (task 111 Part D).

THE HEADLINE IT PRODUCED: at GAP_S 30, 201 of 1,187 visits all-time (16.9 %) and
75 of 387 in the last 7 days (19.4 %) carry more than one person key -- and ALL
of them resolved to at most ONE identity, so every multi-key visit is one person
becoming N keys, not a crowd. Collapsing every migration edge the store records
removes only 4 of the 201. All 86 `tr:` episodes are joined to nothing, and all
136 `tr:` presence rows carry `pid` NULL.
"""
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
EVENTS = ("person.enter", "person.reappear", "person.leave",
          "person.identity_resolved")
GRACE_S = 4.0        # rules 1's in-view grace, for an episode with no leave
GAPS_S = (30.0, 120.0, 600.0, 1800.0)

SQL = """
SELECT id, ts, json_extract(json,'$.event')        AS ev,
           json_extract(json,'$.key')              AS key,
           json_extract(json,'$.pid')              AS pid,
           json_extract(json,'$.identity')         AS identity,
           json_extract(json,'$.was_key')          AS was_key,
           json_extract(json,'$.retired_from')     AS retired_from,
           json_extract(json,'$.present_s')        AS present_s,
           json_extract(json,'$.away_s')           AS away_s
  FROM ledger
 WHERE source='perception'
   AND json_extract(json,'$.event') IN
       ('person.enter','person.reappear','person.leave','person.identity_resolved')
 ORDER BY ts, id;
"""


def parse_ts(s):
    # The store's ts is ISO with a trailing Z. Strip it explicitly rather than
    # letting a bound drop its own boundary second (CLAUDE.md's four ts traps).
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class Union:
    def __init__(self):
        self.parent = {}

    def find(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def main():
    db = sqlite3.connect(DB, uri=True)
    rows = list(db.execute(SQL))
    cols = ("id", "ts", "ev", "key", "pid", "identity", "was_key",
            "retired_from", "present_s", "away_s")
    recs = [dict(zip(cols, r)) for r in rows]

    # ---- the migration edges the store records, collected first -------------
    edges = Union()
    n_was_key = n_retired = 0
    for r in recs:
        if r["was_key"] and r["key"]:
            edges.join(r["was_key"], r["key"]); n_was_key += 1
        if r["retired_from"] and r["key"]:
            edges.join(r["retired_from"], r["key"]); n_retired += 1

    # ---- per-key episodes ---------------------------------------------------
    pid_of = defaultdict(set)
    ident_of = defaultdict(set)
    open_ep = {}
    episodes = []          # (key, start, end)
    for r in recs:
        if r["ev"] == "person.identity_resolved":
            continue
        k, t = r["key"], parse_ts(r["ts"])
        if r["pid"]:
            pid_of[k].add(r["pid"])
        if r["identity"]:
            ident_of[k].add(r["identity"])
        if r["ev"] in ("person.enter", "person.reappear"):
            if k in open_ep:            # an enter with no leave: close the old
                episodes.append((k, open_ep[k][0], open_ep[k][1]))
            open_ep[k] = [t, t]
        else:                            # person.leave
            start = open_ep.pop(k, [t, t])[0]
            episodes.append((k, start, t))
        if k in open_ep:
            open_ep[k][1] = t
    for k, (s, e) in open_ep.items():
        episodes.append((k, s, e + timedelta(seconds=GRACE_S)))
    episodes.sort(key=lambda e: e[1])

    print(f"presence rows read: {len(recs)}  "
          f"(episodes built: {len(episodes)})")
    print(f"migration edges collapsed: was_key {n_was_key}, "
          f"retired_from {n_retired}")
    prefixes = defaultdict(int)
    for k, _, _ in episodes:
        prefixes[k.split(':')[0] if ':' in k else '<noprefix>'] += 1
    print("episode key prefixes:", dict(sorted(prefixes.items())))
    print()

    now = max(parse_ts(r["ts"]) for r in recs)
    win_start = now - timedelta(days=7)

    for gap in GAPS_S:
        visits = []
        cur = None
        for k, s, e in episodes:
            if cur is None or s > cur["end"] + timedelta(seconds=gap):
                cur = {"start": s, "end": e, "keys": set()}
                visits.append(cur)
            cur["end"] = max(cur["end"], e)
            cur["keys"].add(k)

        def report(label, vs):
            if not vs:
                print(f"  {label}: no visits"); return
            raw = [len(v["keys"]) for v in vs]
            res = [len({edges.find(k) for k in v["keys"]}) for v in vs]
            multi_raw = sum(1 for n in raw if n > 1)
            multi_res = sum(1 for n in res if n > 1)
            # THE DISCRIMINATOR: a multi-key visit is only "one person, many
            # keys" if the visit resolved to at most one identity. Without it,
            # a crowd reads as churn.
            multi = [v for v in vs if len(v["keys"]) > 1]
            one_id = 0
            for v in multi:
                ids = set()
                for k in v["keys"]:
                    ids |= ident_of[k]
                if len(ids) <= 1:
                    one_id += 1
            hist = {}
            for n in raw:
                hist[n] = hist.get(n, 0) + 1
            print(f"  {label}: visits {len(vs)}"
                  f" | raw keys/visit mean {sum(raw)/len(raw):.2f}"
                  f" max {max(raw)}"
                  f" | visits with >1 raw key {multi_raw}"
                  f" ({100*multi_raw/len(vs):.1f}%)"
                  f" | visits with >1 RESIDUAL key {multi_res}"
                  f" ({100*multi_res/len(vs):.1f}%)"
                  f" | residual mean {sum(res)/len(res):.2f} max {max(res)}")
            print(f"      of the {len(multi)} multi-key visits, "
                  f"{one_id} resolved to <=1 identity (one person, many keys)")
            print(f"      raw keys/visit histogram: {dict(sorted(hist.items()))}")

        print(f"GAP_S = {gap:g}")
        report("all-time    ", visits)
        report("last 7 days ", [v for v in visits if v["start"] >= win_start])
        print()

    # ---- the tr: -> anon: edge, which nothing records -----------------------
    tr_keys = {k for k, _, _ in episodes if k.startswith("tr:")}
    tr_joined = {k for k in tr_keys if edges.find(k) != k}
    print(f"tr: keys with an episode: {len(tr_keys)}; "
          f"of those joined to any other key by a recorded edge: "
          f"{len(tr_joined)}")
    pid_null_tr = sum(1 for r in recs
                      if (r["key"] or "").startswith("tr:") and not r["pid"])
    pid_any_tr = sum(1 for r in recs if (r["key"] or "").startswith("tr:"))
    print(f"tr: presence rows: {pid_any_tr}, of which pid IS NULL: "
          f"{pid_null_tr}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
