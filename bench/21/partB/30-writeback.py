#!/usr/bin/env python3
"""Task 21 B.3: the writeback drain, end to end, on a live proposal.

WHAT THE DRAIN IS. `mind.residents.writeback_drain` (job `mind_writeback`,
every 10 s) walks `state.mind.writeback`'s pending entries. For each it asks
`voiced_by_run(store, run_id)`: is there an assistant turn whose
`source_proposal_run` is exactly this proposal's run id (migration 0010), and
did it reach the speaker (`speech_outcome`, migration 0009)? `spoken` and `cut`
are voiced and the entry folds back as a `ledger` moment carrying the faculty as
its `source`; `cancelled` and `silent` are not, and the entry is dropped with no
moment. Before task 20 the column did not exist, `voiced_by_run` always returned
None, and nothing was ever written.

HOW A LIVE PROPOSAL IS PUT IN FLIGHT, and why it is written this way. There is
no debug route that queues one, and none is added. The proposal spool is three
ordinary `state` rows and the running brain re-reads them every ten seconds, so
this writes ONE spool row with `brain.mind_loop.deliver.spool` -- the very
function the proposer job calls -- exactly as `bench/14/partD/preempt_on_wire.py`
did for task 14 D.2, and for the same reason it gave: a bench script writing a
`state` row into the live store through the brain's own function is the
established pattern here (`bench/11/partD/fixture_rows.py`, under a running
brain in tasks 11, 12 and 13). The pending writeback entry is written the same
way, through `mind.residents.record_reflective_fire` -- the proposer path's own
function -- because nothing in this slice fires a reflective carrier into a
proposer run, so the ledger the drain reads would otherwise stay empty.

The store is opened read-write for those two rows and `mode=ro` for every check.
Nothing is restarted and no unit is touched.

    uv run python bench/21/partB/30-writeback.py arm    --run-id rb3spoken1
    uv run python bench/21/partB/30-writeback.py watch  --run-id rb3spoken1
    uv run python bench/21/partB/30-writeback.py arm    --run-id rb3cut1 --preempt
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sqlite3
import sys
import time

import websockets

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain/src"))
sys.path.insert(0, str(REPO / "mind/src"))

ENV = pathlib.Path.home() / ".config/hexapod/brain.env"
STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
ROBOT = "ws://127.0.0.1:18792/robot?session=reachy"
DELIVER_PRIORITY = 15

PROPOSAL_TEXT = (
    "I keep coming back to the same thing: the light moves across the sill every "
    "afternoon and I only ever notice it once it has already gone."
)
VOICE_TEXT = "Sorry to cut in -- in one short sentence, what colour is the sky at noon?"


def token() -> str:
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def ro():
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def arm(run_id: str, faculty: str, shape: str) -> dict:
    from brain.mind_loop import deliver
    from brain.store import Store
    from mind import residents

    now = time.time()
    store = Store.open(STORE)
    try:
        row = deliver.spool(
            store, now=now, shape=shape, proposal_text=PROPOSAL_TEXT,
            observation="the sill is bare and the afternoon has been quiet",
            run_id=run_id,
        )
        entry = residents.record_reflective_fire(
            store, now=now, faculty=faculty, arm_id=f"{faculty}-t21b3",
            run_id=run_id, text=PROPOSAL_TEXT,
        )
    finally:
        store.close()
    return {"spool": row, "pending": entry}


def turn_for(run_id: str) -> dict | None:
    con = ro()
    row = con.execute(
        "select id, ts, session_id, role, run_id, source_proposal_run, speech_outcome, "
        "spoken_ms, chunks, text from turns where source_proposal_run=? "
        "order by id desc limit 1", (run_id,)).fetchone()
    con.close()
    return dict(row) if row else None


def writeback_state() -> dict:
    con = ro()
    row = con.execute("select json from state where key='mind.writeback'").fetchone()
    con.close()
    return json.loads(row[0]) if row else {}


def moments(since_id: int = 0) -> list[dict]:
    con = ro()
    rows = [dict(r) for r in con.execute(
        "select id, ts, source, writer, json from ledger where source='memory' and "
        "json_extract(json,'$.event')='mark_moment' and id>? order by id", (since_id,))]
    con.close()
    return rows


def max_ledger_id() -> int:
    con = ro()
    n = con.execute("select coalesce(max(id),0) from ledger").fetchone()[0]
    con.close()
    return int(n)


def in_flight_delivery(since_run_row: int) -> str | None:
    con = ro()
    rows = con.execute(
        "select id, run_id, state, admission_priority from runs where session_id='reachy' "
        "and id>? order by id", (since_run_row,)).fetchall()
    con.close()
    latest: dict[str, tuple] = {}
    for r in rows:
        latest[r["run_id"]] = (r["state"], r["admission_priority"])
    for run_id, (state, prio) in latest.items():
        if prio == DELIVER_PRIORITY and state in ("PENDING", "STREAMING"):
            return run_id
    return None


async def send_voice_turn(timeout: float = 90.0) -> list[dict]:
    tok = token()
    headers = {"Authorization": f"Bearer {tok}"} if tok else {}
    del tok
    frames: list[dict] = []
    t0 = time.monotonic()

    async def reader(ws):
        while True:
            raw = await ws.recv()
            if isinstance(raw, bytes):
                continue
            f = json.loads(raw)
            f["_t"] = round(time.monotonic() - t0, 3)
            if f.get("type") == "assistant_delta":
                f["text"] = (f.get("text") or "")[:40]
            frames.append(f)

    async with websockets.connect(ROBOT, additional_headers=headers,
                                  max_size=None) as ws:
        task = asyncio.create_task(reader(ws))
        await ws.send(json.dumps({"type": "chat.send", "text": VOICE_TEXT,
                                  "client_msg_id": "t21b3-preempt"}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            terms = [f for f in frames if f.get("type") == "run_state"
                     and f.get("state") not in ("pending", "streaming")]
            if len(terms) >= 2:
                break
        await asyncio.sleep(1.0)
        task.cancel()
    return frames


async def run(args) -> int:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"# task 21 B.3 {args.cmd} run_id={args.run_id} faculty={args.faculty} {stamp}")
    if args.cmd == "arm":
        base_run = 0
        con = ro()
        base_run = int(con.execute(
            "select coalesce(max(id),0) from runs").fetchone()[0])
        con.close()
        base_ledger = max_ledger_id()
        print(f"# ledger max id before: {base_ledger}   runs max id before: {base_run}")
        out = arm(args.run_id, args.faculty, args.shape)
        print("## the spool row (written by brain.mind_loop.deliver.spool)")
        print(json.dumps(out["spool"], indent=1, sort_keys=True))
        print("## the pending writeback entry "
              "(mind.residents.record_reflective_fire)")
        print(json.dumps(out["pending"], indent=1, sort_keys=True))

        preempted = None
        deadline = time.monotonic() + args.wait_s
        seen = None
        while time.monotonic() < deadline:
            seen = in_flight_delivery(base_run)
            if seen:
                print(f"# delivery run in flight: {seen} "
                      f"(+{args.wait_s - (deadline - time.monotonic()):.1f}s)")
                break
            await asyncio.sleep(0.5)
        if args.preempt:
            if seen is None:
                print("# no delivery run seen in the window; not sending the voice turn")
            else:
                await asyncio.sleep(args.into_reply_s)
                print(f"# sending the preempting voice turn {args.into_reply_s}s "
                      f"into the reply, {time.strftime('%H:%M:%SZ', time.gmtime())}")
                frames = await send_voice_turn()
                preempted = [f for f in frames if f.get("type") == "run_state"]
                print("## run_state frames on /robot")
                for f in preempted:
                    print("  " + json.dumps(f, sort_keys=True))
                if args.clear_spool:
                    # `IV` 5.4 and task 14 D.2: a proposal aborted between the
                    # prep and the render is NOT consumed, and the loop
                    # RE-DELIVERS it. The first run of this half proved that
                    # live -- the redelivery's turn carried the same
                    # `source_proposal_run`, was spoken, and `voiced_by_run`
                    # (`order by id desc limit 1`) answered on it. To show the
                    # drain's False branch the cancelled turn has to be the
                    # newest one, so the spool row is cleared here through
                    # `deliver.clear` -- the brain's own function, the same
                    # pattern `deliver.spool` was written with.
                    from brain.mind_loop import deliver as _d
                    from brain.store import Store as _S
                    s = _S.open(STORE)
                    try:
                        _d.clear(s, "ritual")
                    finally:
                        s.close()
                    print(f"# spool row `mind.proposal.ritual` cleared through "
                          f"brain.mind_loop.deliver.clear at "
                          f"{time.strftime('%H:%M:%SZ', time.gmtime())} so the "
                          f"aborted proposal is not re-delivered")
        print(f"# ledger max id after arm: {max_ledger_id()}")
        print(f"# base_ledger_id={base_ledger}")
        return 0

    # ---- watch -----------------------------------------------------------
    deadline = time.monotonic() + args.wait_s
    turn = None
    while time.monotonic() < deadline:
        turn = turn_for(args.run_id)
        if turn and (turn.get("speech_outcome") is not None or args.no_wait_outcome):
            break
        await asyncio.sleep(1.0)
    print("## the delivering turn (turns.source_proposal_run = the proposal's run)")
    print(json.dumps(turn, indent=1, sort_keys=True, default=str) if turn else "  none")

    # the drain needs VOICED_WAIT_S=20 and fires every 10 s
    end = time.monotonic() + args.drain_s
    state = {}
    while time.monotonic() < end:
        state = writeback_state()
        pend = [p for p in (state.get("pending") or [])
                if p.get("run_id") == args.run_id]
        if not pend:
            break
        await asyncio.sleep(2.0)
    print()
    print("## state.mind.writeback after the drain")
    print(json.dumps(state, indent=1, sort_keys=True, default=str))
    still = [p for p in (state.get("pending") or []) if p.get("run_id") == args.run_id]
    print(f"# entry for {args.run_id} still pending: {bool(still)}")
    print()
    print(f"## `ledger` moment rows since id {args.since_ledger}")
    rows = moments(args.since_ledger)
    for r in rows:
        d = json.loads(r["json"])
        print(json.dumps({"id": r["id"], "ts": r["ts"], "source": r["source"],
                          "writer": r["writer"], **d}, indent=1, sort_keys=True))
    if not rows:
        print("  none -- nothing folded back")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("arm", "watch"))
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--faculty", default="loom")
    ap.add_argument("--shape", default="ritual-beat")
    ap.add_argument("--preempt", action="store_true",
                    help="send a voice turn into the delivery so it is cancelled")
    ap.add_argument("--into-reply-s", type=float, default=1.2)
    ap.add_argument("--clear-spool", action="store_true",
                    help="after the preempt, clear the spool row so the aborted "
                         "proposal is not re-delivered")
    ap.add_argument("--wait-s", type=float, default=180.0)
    ap.add_argument("--drain-s", type=float, default=120.0)
    ap.add_argument("--since-ledger", type=int, default=0)
    ap.add_argument("--no-wait-outcome", action="store_true")
    args = ap.parse_args()
    args.cmd = args.cmd
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
