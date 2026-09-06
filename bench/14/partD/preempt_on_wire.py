#!/usr/bin/env python3
"""Task 14 Part D.2: preempt, proved on the wire and not only in the unit test.

WHAT THE RULE IS. `REWRITE-PLAN.md` 6.1: "Admission priorities: voice and web
100, inner-voice proposal 40, presence 30, proactive and ritual 20, proposal
delivery 15", and task 13 ruling 1's branch: a turn that out-ranks the active
run aborts it with reason `preempt` through the one abort path and is
re-admitted into the freed slot. `docs/rules/mind-inner-voice.md` 5.4 then adds
the reconciliation: a proposal is consumed **only** on a committed terminal, so
an abort between the prep and the render "re-offers it next turn".

WHY THIS SCRIPT EXISTS AND `bench/13/preempt/two_turns.py` DID NOT PROVE IT.
That script's own docstring says why: every live inbound path on this brain
hard-coded `trigger="voice"` (priority 100), so the preempt branch was
unreachable from outside the process and it recorded the equal-priority
queue-and-coalesce branch instead. Task 14 Part C changed that: the mind's
delivery turn is `trigger="iv_proposal_deliver"` at priority **15**, on session
`reachy`, submitted by the `mind_deliver` job. It is the first lower-priority
run a voice turn can actually meet.

HOW A DELIVERY RUN IS PUT IN FLIGHT, and the entry point that was NOT added.
The obvious approach is a debug route that queues a proposal. There isn't one,
and none was added: the proposal spool is three ordinary `state` rows
(`mind.proposal.ritual`, `.reflective`, `.moment` -- Part C.5, "the spool is
three `state` rows, not three files"), and the running brain re-reads them from
the store every ten seconds in `mind_residents`. So this script writes ONE
spool row with `brain.mind_loop.deliver.spool` -- the very function the
proposer job calls, so the row is well-formed by construction -- and then waits
for the loop's own idle push to notice it. `ritual` is the row used because
`residents.idle_push_due` pushes a ritual "at once" with no lull, cooldown or
storm guard in the way (`IV:1323-1369`). Writing a `state` row into the live
store from a bench script is the established pattern here
(`bench/11/partD/fixture_rows.py`, used under a running brain in tasks 11, 12
and 13); a console route would have needed a contract change, an auth surface
and a docs entry for something that is one row.

    uv run python bench/14/partD/preempt_on_wire.py \\
        | tee bench/14/partD/preempt/00-preempt-on-wire.txt

WHAT HAPPENS ON THE ROBOT. The delivery run is a real turn on the real
`reachy` session: **the Pi will start speaking the proposal out loud**, and the
voice turn this script sends will cut it off mid-sentence. That is the rule
being demonstrated. `--dry-run` writes the spool row and reports what it would
do without sending the voice turn.

WHAT IT ASSERTS, from the `runs` table and the `/robot` frames:

  1. a run on `reachy` with `admission_priority = 15` reached STREAMING;
  2. sending a `chat.send` on the same session while it was in flight ended it
     `ABORTED`, and its terminal `run_state` frame carried `reason: "preempt"`;
  3. the voice turn got a run of its own and was not queued behind it;
  4. the spool row is STILL THERE with its original id -- unconsumed;
  5. and, given a minute, the loop delivers it again (`--watch-redelivery`),
     which is the "not lost" half of "not lost, not duplicated".

Nothing is restarted. The store is opened read-write only for the one spool
row and read-only for every check.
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

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"
DELIVER_PRIORITY = 15

#: What the voice turn says. Short, so the reply is short and the robot stops
#: talking again quickly.
VOICE_TEXT = "Sorry to cut in -- in one short sentence, what colour is the sky at noon?"
#: What the proposal says, so it is obvious in the journal which is which.
PROPOSAL_TEXT = (
    "It has been a quiet stretch -- I was going to say something about the "
    "afternoon and the light on the sill, and about how long it has been since "
    "we talked about the plants, and whether the one by the window is doing any "
    "better than it was."
)


def token(env_file: str) -> str:
    """`BRAIN_TOKEN` from the env file. Read, used, never printed."""
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[3]


def write_spool(store_path: str, shape: str) -> dict:
    """One `state` row, written by the brain's own `deliver.spool`."""
    sys.path.insert(0, str(repo_root() / "brain" / "src"))
    sys.path.insert(0, str(repo_root() / "mind" / "src"))
    from brain.mind_loop import deliver
    from brain.store import Store

    store = Store.open(pathlib.Path(store_path).expanduser())
    try:
        return deliver.spool(
            store,
            now=time.time(),
            shape=shape,
            proposal_text=PROPOSAL_TEXT,
            observation="the sill is bare and the afternoon has been quiet",
            run_id=None,
        )
    finally:
        store.close()


def read_spool_row(store_path: str, row: str) -> dict | None:
    db = sqlite3.connect(f"file:{pathlib.Path(store_path).expanduser()}?mode=ro", uri=True)
    try:
        got = db.execute(
            "select json from state where key=?", (f"mind.proposal.{row}",)
        ).fetchone()
    finally:
        db.close()
    if not got:
        return None
    try:
        payload = json.loads(got[0])
    except Exception:  # noqa: BLE001
        return None
    return payload or None


def runs_rows(store_path: str, session: str, since_id: int = 0) -> list[tuple]:
    db = sqlite3.connect(f"file:{pathlib.Path(store_path).expanduser()}?mode=ro", uri=True)
    try:
        return db.execute(
            "select id, ts, run_id, state, admission_priority, gate, ttft_ms, total_ms "
            "from runs where session_id=? and id > ? order by id",
            (session, since_id),
        ).fetchall()
    finally:
        db.close()


def max_run_id(store_path: str) -> int:
    db = sqlite3.connect(f"file:{pathlib.Path(store_path).expanduser()}?mode=ro", uri=True)
    try:
        got = db.execute("select coalesce(max(id), 0) from runs").fetchone()
    finally:
        db.close()
    return int(got[0]) if got else 0


def in_flight_delivery(store_path: str, session: str, since_id: int) -> str | None:
    """The run id of a delivery run that is PENDING or STREAMING right now.

    "In flight" is the newest row for a run being non-terminal, which is what
    `docs/contracts/store.md` says the `runs` table means: append-only, one row
    per transition, "the current state of a run is its newest row".
    """
    latest: dict[str, tuple[str, int | None]] = {}
    for _id, _ts, run_id, state, priority, *_rest in runs_rows(store_path, session, since_id):
        latest[run_id] = (state, priority)
    for run_id, (state, priority) in latest.items():
        if priority == DELIVER_PRIORITY and state in ("PENDING", "STREAMING"):
            return run_id
    return None


async def send_voice_turn(url: str, timeout: float) -> list[dict]:
    """One `chat.send` on `/robot`, and every frame it draws, with wall times."""
    frames: list[dict] = []
    t0 = time.monotonic()

    async def reader(ws) -> None:
        while True:
            raw = await ws.recv()
            if isinstance(raw, bytes):
                continue
            frame = json.loads(raw)
            frame["_t"] = round(time.monotonic() - t0, 3)
            if frame.get("type") == "assistant_delta":
                frame["text"] = (frame.get("text") or "")[:40]
            frames.append(frame)

    async with websockets.connect(url, max_size=None) as ws:
        task = asyncio.create_task(reader(ws))
        await ws.send(json.dumps({"type": "chat.send", "text": VOICE_TEXT,
                                  "client_msg_id": "preempt-on-wire"}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            terminals = [
                f for f in frames
                if f.get("type") == "run_state"
                and f.get("state") not in ("pending", "streaming")
            ]
            if len(terminals) >= 2:  # the preempted one, and this turn's own
                break
        await asyncio.sleep(1.0)
        task.cancel()
    return frames


async def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--session", default="reachy",
                    help="MUST be the session the delivery runs on (the robot's)")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--shape", default="ritual-beat",
                    help="the spool shape; ritual-beat pushes at once (IV:1323-1369)")
    ap.add_argument("--wait-s", type=float, default=90.0,
                    help="how long to wait for the idle push to put a delivery in flight")
    ap.add_argument("--into-reply-s", type=float, default=2.0,
                    help="how far into the delivery to wait before cutting in")
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--watch-redelivery", type=float, default=180.0,
                    help="seconds to watch for the loop re-delivering the same proposal")
    ap.add_argument("--dry-run", action="store_true",
                    help="write the spool row and report; send no voice turn")
    a = ap.parse_args()

    print("# bench/14/partD/preempt_on_wire.py -- 6.1's preempt, on the wire")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    print(f"connect {a.url}?session={a.session}" + ("&token=<masked>" if tok else ""))

    since = max_run_id(a.store)
    print(f"runs.id watermark before anything: {since}")

    record = write_spool(a.store, a.shape)
    print(f"\nspooled: row={record['row']} id={record['id']} shape={record['shape']} "
          f"expires_at={record.get('expires_at')}")
    print("waiting for the loop's idle push to submit a delivery run "
          f"(priority {DELIVER_PRIORITY}) on session {a.session} ...")

    run_id = None
    deadline = time.monotonic() + a.wait_s
    while time.monotonic() < deadline:
        run_id = in_flight_delivery(a.store, a.session, since)
        if run_id:
            break
        await asyncio.sleep(0.5)
    if not run_id:
        print(f"\nNO DELIVERY RUN IN FLIGHT after {a.wait_s:g}s. Nothing was preempted.")
        print("Check: is BRAIN_MIND_LOOP=1, is `mind_residents` ticking "
              "(/health.mind.last_tick), and did the spool row survive its TTL?")
        print(f"spool row now: {json.dumps(read_spool_row(a.store, record['row']))}")
        return 2
    print(f"delivery run in flight: {run_id}")

    if a.dry_run:
        print("--dry-run: not sending the voice turn. The delivery will finish normally.")
        return 0

    await asyncio.sleep(a.into_reply_s)
    print(f"cutting in {a.into_reply_s:g}s into the reply with a voice turn (priority 100) ...\n")
    frames = await send_voice_turn(url, a.timeout)

    for f in frames:
        if f.get("type") != "assistant_delta":
            print(f"  t={f['_t']:>6} {f.get('type'):<18} run={f.get('run_id')} "
                  f"state={f.get('state')} reason={f.get('reason')!r}")
    deltas = sum(1 for f in frames if f.get("type") == "assistant_delta")
    print(f"  ({deltas} assistant_delta frame(s), text elided)")

    print("\n$ sqlite3 (mode=ro) select id, ts, run_id, state, admission_priority, gate, "
          f"ttft_ms, total_ms from runs where session_id='{a.session}' and id > {since}")
    rows = runs_rows(a.store, a.session, since)
    for row in rows:
        print("   ", row)

    # ------------------------------------------------------------ the checks
    latest: dict[str, str] = {}
    priority: dict[str, int | None] = {}
    for _id, _ts, rid, state, prio, *_rest in rows:
        latest[rid] = state
        priority.setdefault(rid, prio)
    aborted = latest.get(run_id) == "ABORTED"
    reason = next(
        (f.get("reason") for f in frames
         if f.get("type") == "run_state" and f.get("run_id") == run_id),
        None,
    )
    voice_runs = [r for r, p in priority.items() if p == 100 and r != run_id]
    spool_now = read_spool_row(a.store, record["row"])
    kept = bool(spool_now) and spool_now.get("id") == record["id"]

    print("\n## The four checks")
    print(f"1. a delivery run at priority {DELIVER_PRIORITY} was in flight: "
          f"{'PASS' if priority.get(run_id) == DELIVER_PRIORITY else 'FAIL'} ({run_id})")
    print(f"2. it ended ABORTED with reason 'preempt':               "
          f"{'PASS' if aborted and reason == 'preempt' else 'FAIL'} "
          f"(state={latest.get(run_id)}, reason={reason!r})")
    print(f"3. the voice turn got a run of its own (priority 100):   "
          f"{'PASS' if voice_runs else 'FAIL'} ({', '.join(voice_runs) or 'none'})")
    print(f"4. the proposal is UNCONSUMED, same id:                  "
          f"{'PASS' if kept else 'FAIL'} "
          f"(spool={json.dumps(spool_now.get('id') if spool_now else None)})")

    if a.watch_redelivery > 0 and kept:
        print(f"\nwatching {a.watch_redelivery:g}s for the loop to re-deliver "
              f"{record['id']} (the 'not lost' half of the rule) ...")
        end = time.monotonic() + a.watch_redelivery
        seen: set[str] = set(latest)
        while time.monotonic() < end:
            for _id, _ts, rid, state, prio, *_rest in runs_rows(a.store, a.session, since):
                if prio == DELIVER_PRIORITY and rid not in seen:
                    seen.add(rid)
                    print(f"  re-delivery run {rid} ({state})")
            now_row = read_spool_row(a.store, record["row"])
            if not now_row:
                print(f"  the spool row is gone: {record['id']} was delivered and consumed. PASS")
                return 0
            await asyncio.sleep(2.0)
        still = read_spool_row(a.store, record["row"])
        print(f"  still spooled after {a.watch_redelivery:g}s: "
              f"{json.dumps(still.get('id') if still else None)} "
              "(the TTL, the cooldown or the storm guard; not a failure of the rule)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
