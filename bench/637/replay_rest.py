"""Brief 637: the sleep need replayed over the live rest rows.

Two halves, so the store is read where it lives and the scalar runs where the
code is:

  ssh ryan@192.168.88.1 'timeout 120 python3 - --dump 2026-11-16 2026-11-25' \
      < bench/637/replay_rest.py > /tmp/rest-rows.jsonl
  python bench/637/replay_rest.py --replay 2026-11-17 2026-11-25 < /tmp/rest-rows.jsonl

`--dump FROM TO` (stdlib only, the store opened `mode=ro`) prints the
`body.rest` rows (source `gateway`) and the `person.enter` rows (source
`perception`) between local midnight of FROM and the end of local day TO,
one JSON object a line. Both reads are the expression index
`ledger_source_event_id` (source, event, id) from an id floor found on
`ledger_source_ts`; no self-join.

`--replay FROM TO` drives the REAL `RestScalar` of this tree (the need, the
doze floor, the self-wake) on a fake clock through the same stretch, ticking
every 20 s as `RestWatcher` does. What moved W from outside in the rows is
replayed at the row's instant: a rise to a wake's level is `wake`, a smaller
rise while resting is `stir`, a fall to a doze is the `rest` tool's doze.
Everything else is the scalar's own. The dump starts a day before FROM so
the need is warmed up by real history (it starts full at the dump's start).

Prints, per local day, the rests as they were (the rows' own `resting` runs)
and as they would be, every self-wake with its local time, and per night the
local time it surfaced against his first `person.enter` that morning.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Vancouver")
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"


def _bounds(day_from: str, day_to: str) -> tuple[float, float]:
    a = dt.datetime.combine(dt.date.fromisoformat(day_from), dt.time(0), ZONE)
    b = dt.datetime.combine(dt.date.fromisoformat(day_to), dt.time(0), ZONE) + dt.timedelta(days=1)
    return a.timestamp(), b.timestamp()


def _iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _epoch(ts: str) -> float:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def dump(day_from: str, day_to: str) -> None:
    import sqlite3

    lo, hi = _bounds(day_from, day_to)
    con = sqlite3.connect(DB, uri=True, timeout=30)
    try:
        for source, event in (("gateway", "body.rest"), ("perception", "person.enter")):
            floor = con.execute(
                "SELECT id FROM ledger WHERE source = ? AND ts >= ? ORDER BY ts LIMIT 1",
                (source, _iso(lo))).fetchone()
            if floor is None:
                continue
            for ts, raw in con.execute(
                    "SELECT ts, json FROM ledger WHERE source = ? "
                    "AND json_extract(json, '$.event') = ? AND id >= ? ORDER BY id",
                    (source, event, floor[0])):
                t = _epoch(ts)
                if t >= hi:
                    break
                row = json.loads(raw)
                keep = {"t": t, "event": event}
                for k in ("w", "resting", "reason", "tau_mult", "key", "identity", "retired_from"):
                    if k in row:
                        keep[k] = row[k]
                print(json.dumps(keep))
    finally:
        con.close()


def _local(t: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(t, ZONE)


def _runs(points: list[tuple[float, bool]]) -> list[tuple[float, float]]:
    out, start = [], None
    for t, resting in points:
        if resting and start is None:
            start = t
        elif not resting and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, points[-1][0]))
    return out


def replay(day_from: str, day_to: str) -> None:
    import dataclasses
    import math

    from brain.turn import ManualClock, gates
    from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar

    rows = [json.loads(line) for line in sys.stdin if line.strip()]
    rest_rows = [r for r in rows if r["event"] == "body.rest" and "w" in r]
    enters = [r for r in rows if r["event"] == "person.enter"]
    lo, hi = _bounds(day_from, day_to)
    t0 = rest_rows[0]["t"]
    clock = ManualClock(t0)
    config = dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE, rest_circadian=True)
    rest = RestScalar(config, clock, localtime=lambda: _local(clock.now()).timetuple(),
                      wall_clock=clock.now)
    rest.w = float(rest_rows[0]["w"])
    rest.last_tick = t0
    rest._recompute(t0)
    wakes: list[tuple[float, str]] = []
    rest.on_woke = lambda how, reason, who: wakes.append((clock.now(), how))
    sim: list[tuple[float, bool]] = [(t0, rest.resting)]
    old: list[tuple[float, bool]] = [(t0, bool(rest_rows[0]["resting"]))]
    applied = {"wake": 0, "stir": 0, "doze": 0}
    prev = rest_rows[0]
    for row in rest_rows[1:]:
        t = row["t"]
        while clock.now() + 20.0 < t:
            clock.advance(20.0)
            rest.tick()
            sim.append((clock.now(), rest.resting))
        clock.advance(max(0.0, t - clock.now()))
        rest.tick()
        # the old scalar's own decay from the last row, at the row's tau
        tau = 3600.0 / max(1.0, float(row.get("tau_mult") or 1.0))
        expect = float(prev["w"]) * math.exp(-max(0.0, t - prev["t"]) / tau)
        w = float(row["w"])
        if w >= gates.REST_DROWSY_AT + 0.2 and w > expect + 0.02:
            rest.wake("replay")
            applied["wake"] += 1
        elif w > expect + 0.05 and rest.resting:
            rest.stir("replay")
            applied["stir"] += 1
        elif w < expect - 0.05 and w <= gates.REST_REST_AT:
            rest.request_doze("doze")
            rest.consume_doze_intent()
            applied["doze"] += 1
        sim.append((clock.now(), rest.resting))
        old.append((t, bool(row["resting"])))
        prev = row
    self_wakes = [t for t, how in wakes if how == gates.WOKE_RESTED]
    print(f"rows {len(rest_rows)} body.rest, {len(enters)} person.enter; "
          f"replayed from outside: {applied}")
    print(f"rates: build {gates.REST_NEED_BUILD_MIN} min, spend {gates.REST_NEED_SPEND_MIN} min, "
          f"hold at mult {gates.REST_NEED_HOLD_MULT}, doze floor W {gates.REST_DOZE_FLOOR_W}")

    def fmt(a: float, b: float) -> str:
        return f"{_local(a):%H:%M}-{_local(b):%H:%M} ({(b - a) / 60:.0f}m)"

    old_runs, new_runs = _runs(old), _runs(sim)
    day = dt.date.fromisoformat(day_from)
    while day <= dt.date.fromisoformat(day_to):
        a, b = _bounds(day.isoformat(), day.isoformat())
        o = [r for r in old_runs if a <= r[0] < b]
        n = [r for r in new_runs if a <= r[0] < b]
        s = [t for t in self_wakes if a <= t < b]
        print(f"\n## {day} (local)")
        print(f"  was : {len(o)} rests, {sum(y - x for x, y in o) / 60:.0f} min: "
              + ", ".join(fmt(*r) for r in o))
        print(f"  now : {len(n)} rests, {sum(y - x for x, y in n) / 60:.0f} min: "
              + ", ".join(fmt(*r) for r in n))
        print("  self-wakes: " + (", ".join(f"{_local(t):%H:%M}" for t in s) or "none"))
        day += dt.timedelta(days=1)

    print("\n## daytime dozes ending by themselves (start 08:00-21:00 local)")
    dozes = []
    for x, y in new_runs:
        if lo <= x < hi and 8 <= _local(x).hour < 21 and any(abs(t - y) < 1 for t in self_wakes):
            dozes.append((y - x) / 60)
    print(f"  n={len(dozes)} min={min(dozes, default=0):.1f} max={max(dozes, default=0):.1f} "
          f"outside 15-60: {[round(d, 1) for d in dozes if not 15 <= d <= 60]}")
    bad = [t for t in self_wakes if lo <= t < hi and _local(t).hour < 5]
    print("  self-wakes between 00:00 and 05:00 local: "
          f"{[f'{_local(t):%m-%d %H:%M}' for t in bad]}")

    print("\n## mornings: the night's rest (the one running at 05:00 local), how it ended,")
    print("## and the first person.enter after 05:00 local")
    print("  arrival = first person.enter after 05:00 with no retired_from (a re-key is not")
    print("  an arrival); his = the first whose key is id:Ryan or identity Ryan, re-key or not")
    day = dt.date.fromisoformat(day_from)
    firsts, his_firsts, quiet_nights = [], [], []

    def hm(t: float | None) -> str:
        return f"{_local(t):%H:%M}" if t is not None else "-"

    while day <= dt.date.fromisoformat(day_to):
        a = dt.datetime.combine(day, dt.time(0), ZONE).timestamp()
        five = a + 5 * 3600
        night = next(((x, y) for x, y in new_runs if x <= five < y), None)
        end = night[1] if night else None
        by_self = end is not None and any(abs(t - end) < 1 for t in self_wakes)
        first = next((r["t"] for r in enters if five <= r["t"] < a + 86400
                      and not r.get("retired_from")), None)
        his = next((r["t"] for r in enters if five <= r["t"] < a + 86400
                    and (r.get("key") == "id:Ryan" or r.get("identity") == "Ryan")), None)
        anyone = [r for r in enters if a <= r["t"] < (end or a + 12 * 3600)]
        for t, out in ((first, firsts), (his, his_firsts)):
            if t is not None:
                out.append(_local(t).hour + _local(t).minute / 60)
        if night and by_self and not anyone:
            quiet_nights.append((day, end))
        how = ("surfaced by itself" if by_self else "woken") if night else "awake at 05:00"
        print(f"  {day}: {how} {hm(end)}; person.enter 00:00-then {len(anyone)}; "
              f"first arrival {hm(first)}; his first {hm(his)}")
        day += dt.timedelta(days=1)

    def med(xs: list[float]) -> str:
        if not xs:
            return "-"
        xs = sorted(xs)
        m = xs[len(xs) // 2]
        return (f"median {int(m):02d}:{round(m % 1 * 60):02d}, range "
                f"{int(xs[0]):02d}:{round(xs[0] % 1 * 60):02d}-"
                f"{int(xs[-1]):02d}:{round(xs[-1] % 1 * 60):02d} over {len(xs)} days")

    print(f"  first arrival: {med(firsts)}")
    print(f"  his first (id:Ryan): {med(his_firsts)}")
    print("  nights with nobody there (no person.enter from 00:00 to the surfacing): "
          + (", ".join(f"{d} surfaced {hm(t)}" for d, t in quiet_nights) or "none"))


if __name__ == "__main__":
    mode, day_from, day_to = sys.argv[1:4]
    (dump if mode == "--dump" else replay)(day_from, day_to)
