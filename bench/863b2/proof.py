"""863b2 proof (uncollected): the same 2,053 host-bearing reads judged by the
landed code (`tools/catch_up_863b2_file_hosts.py` -> `page_reads.plan`), on
gx10-2, against the rows `stream_rows.py` streamed read-only from gx10-1.

    python bench/863b2/proof.py ROWS.jsonl WORKDIR

Tier B: BRAIN_TIER_B_URL / _MODEL / _KEY read from gx10-1's brain.env ONE
NAME PER READ by a non-executing parser over ssh; the key is held in this
process only, never printed. The calls carry the bench session id
`bench-863b2` at the nightly's priority. Before each step of STEP calls the
seconds since his last voice turn (gx10-1, read-only) are printed, and a step
waits while that is under HOLD_S (benches on a live engine).
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools import catch_up_863b2_file_hosts as T  # noqa: E402

N_READS = 2053
STEP = 25
HOLD_S = 600.0
SESSION = "bench-863b2"
RO = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
PARSE = ("import sys\nk=sys.argv[1]\nfor l in open('/home/ryan/.config/hexapod/brain.env'):\n"
         "    l=l.strip()\n    if l.startswith(k+'='):\n"
         "        sys.stdout.write(l.split('=',1)[1].strip().strip('\"').strip(\"'\"))\n")


def env_one(name: str) -> str:
    got = subprocess.run(["ssh", "ryan@192.168.88.1", "python3", "-", name], input=PARSE,
                         capture_output=True, text=True, timeout=30, check=True)
    return got.stdout


def since_voice() -> float:
    got = subprocess.run(["ssh", "ryan@192.168.88.1",
                          f"sqlite3 '{RO}' \"select max(ts) from turns where source='voice' "
                          "and session_id='reachy'\""],
                         capture_output=True, text=True, timeout=30, check=True)
    from mind.common import epoch

    return time.time() - float(epoch(got.stdout.strip()) or 0.0)


def load(rows_path: str, db: str) -> int:
    from brain.store import Store

    with Store.open(db):
        pass
    con = sqlite3.connect(db)
    n = 0
    for line in open(rows_path):
        item = json.loads(line)
        t = item["t"]
        if t == "since":
            con.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?,?,?,?)",
                        (item["ts"], "bench", "becoming",
                         json.dumps({"event": "page.filed", "ref": "since-marker"})))
        elif t == "tool_calls":
            r = item["row"]
            con.execute("INSERT INTO tool_calls (id, ts, writer, run_id, name, arguments, "
                        "result) VALUES (?,?,?,?,?,?,?)",
                        (r["id"], r["ts"], r["writer"], r["run_id"], r["name"],
                         r["arguments"], r["result"]))
            n += 1
        elif t == "state":
            con.execute("INSERT INTO state (key, ts, updated_at, writer, json) VALUES "
                        "(?,?,?,?,?)", (item["key"], item["ts"], item["updated_at"],
                                        item["writer"], json.dumps(item["json"])))
        elif t == "mull":
            con.execute("INSERT INTO ledger (id, ts, writer, source, json) VALUES (?,?,?,?,?)",
                        (item["id"], item["ts"], "bench", "route", json.dumps(item["json"])))
    con.commit()
    con.close()
    return n


async def main(rows_path: str, work: str) -> None:
    from brain.store import Store

    out = Path(work)
    out.mkdir(parents=True, exist_ok=True)
    db = str(out / "proof.db")
    if not Path(db).exists() or Path(db).stat().st_size < 100_000:
        Path(db).unlink(missing_ok=True)
        print("loaded tool_calls rows:", load(rows_path, db), flush=True)
    url, model = env_one("BRAIN_TIER_B_URL"), env_one("BRAIN_TIER_B_MODEL")
    key = env_one("BRAIN_TIER_B_KEY")
    print(f"tier b {url} model {model} key set {bool(key)}", flush=True)
    gw = T.gateway(url, model, key)

    async def on_step(k: int, n: int) -> None:
        if k % STEP:
            return
        while True:
            quiet = since_voice()
            print(f"step {k}/{n}: {quiet:.0f} s since his last voice turn "
                  f"({time.strftime('%H:%M:%SZ', time.gmtime())})", flush=True)
            if quiet >= HOLD_S:
                return
            await asyncio.sleep(HOLD_S - quiet + 1)

    with Store.open_read_only(db) as store:
        every = T.reads(store)
        todo = every[:N_READS]
        print(f"host-bearing reads since the first filing: {len(every)}; judged: "
              f"{len(todo)} (to {todo[-1]['ref']})", flush=True)
        got = await T.plan(store, gw, todo, session=SESSION, on_step=on_step)
        seen = T.census(store, got["filings"], now=time.time())
    plan = T.as_json(got)
    plan["eligible_before"] = seen["eligible_before"]
    plan["eligible_after"] = seen["eligible_after"]
    plan["names"] = seen["names"]
    plan["upto"] = todo[-1]["ref"]
    (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    print(f"filed {len(got['filings'])}, nowhere {len(got['nowhere'])}, failed "
          f"{len(got['failed'])}, calls {plan['calls']}, median {plan['median_ms']} ms; "
          f"eligible {len(seen['eligible_before'])} -> {len(seen['eligible_after'])}",
          flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 3:
        N_READS = int(sys.argv[3])
    asyncio.run(main(sys.argv[1], sys.argv[2]))
