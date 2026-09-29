"""A throwaway brain serving /console/ on loopback, for looking at task 116.

    uv run --no-sync python bench/116/cloud/look_server.py [port]

Its own temp store and token, 127.0.0.1 only, never the live store. Rows are
written by their writers: strangers by perception's `LedgerStore.save`, their
crops by `MintCrops.capture`, one named person by the enrolment tool's
`write_enrolment`, knobs by the console's own seed. The two edges that would
reach outside this process are STUBBED, because this container must not run
them: the wipe's `systemd-run` launcher records its argv and starts nothing,
and the Pi daemon is a state machine in memory.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

import numpy as np
import uvicorn
from brain.console import mount_console
from brain.store import Store
from brain.tools import enrolment
from fastapi import FastAPI
from perception import mint_crops as mc
from perception.persons import AnonLedger, Person, Prototype
from perception.persons_store import LedgerStore

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18796
TOKEN = "c1-local-look-not-a-secret"
d = pathlib.Path(tempfile.mkdtemp(prefix="look116-"))
store = Store.open(d / "hexapod.db")
store.day_boundary(writer="look", session_id="reachy")
now = __import__("time").time()


def vec(i: int) -> np.ndarray:
    v = np.zeros(512, dtype=np.float32)
    v[i] = 1.0
    return v


ledger = AnonLedger()
for i, pid in enumerate(("a1b2c3", "d4e5f6", "0a0b0c", "9f8e7d")):
    ledger.persons[pid] = Person(pid=pid, first_seen=now - 3600 * (i + 1), last_seen=now - 60 * i,
                                 prototypes=[Prototype(bucket=(0, 0, k), vector=vec(i * 8 + k),
                                                       ts=now, quality=None) for k in range(i + 1)])
LedgerStore(store, wall=lambda: now).save(ledger, now)
enrolment.write_enrolment(store, name="Ryan", pid="9f8e7d", anon="anon:9f8e7d")

crops = mc.MintCrops(d / "mints")
for pid, tone in (("a1b2c3", (70, 120, 200)), ("d4e5f6", (60, 160, 90))):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :] = (40, 44, 52)
    yy, xx = np.mgrid[0:1080, 0:1920]
    face = ((xx - 920) / 90.0) ** 2 + ((yy - 510) / 120.0) ** 2 <= 1.0
    frame[face] = tone
    crops.capture(pid, frame, (820, 380, 1020, 640), meta={"bearing_deg": 12.0})
crops.flush()
crops.close()

for text in ("a turn about the weather", "and another"):
    store.append("turns", {"session_id": "reachy", "role": "user", "text": text,
                           "source": "voice"}, writer="look")
for key in ("mind.mood", "curiosity.look-slug"):
    store.set("state", key, {"json": {"look": True}}, writer="look")
store.set("state", "mute", {"json": True}, writer="look")

app = FastAPI()
api = mount_console(app, store=store, token=TOKEN, session_id="reachy",
                    mint_crops_dir=d / "mints")
api.wipe_backup_dir = d / "backups"
api.wipe_log = d / "wipe.log"
LAUNCHED: list[list[str]] = []


def launch(argv):
    LAUNCHED.append(argv)
    api.wipe_log.write_text("begin look\nstop perception.service rc=0\n", encoding="utf-8")
    return 0, "Running as unit (stub: nothing was started)"


api.danger_launch = launch
states = iter(["running", "stopping", None, "starting", "running"])


def daemon(base, path, method="GET"):
    if path.endswith("current-app-status"):
        state = next(states, "running")
        return 200, (None if state is None else {"state": state})
    return 200, {"ok": True}


api.pi_call = daemon
api.pi_sleep = lambda _s: None


@app.get("/look/launched")
async def launched():
    return {"launched": LAUNCHED}


print(f"serving http://127.0.0.1:{PORT}/console/ from {d}", flush=True)
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
