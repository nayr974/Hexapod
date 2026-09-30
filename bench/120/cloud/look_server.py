"""A throwaway brain serving /console/ on loopback, for looking at task 120.

    uv run --no-sync python bench/120/cloud/look_server.py [port]

Its own temp store and token, 127.0.0.1 only, never the live store. The voice
turns are written in the exact field set the engine's own voice path writes
(`brain/turn/engine.py`, the `turns` append beside `speaker_epoch`), through
`Store.append`, the one call that path makes; the text is placeholder words,
not anybody's. The health dot needs no seed: with no brain config the engines
are probed at their loopback defaults, where nothing listens in this
container, so the look sees the "down" path.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

import uvicorn
from brain.console import mount_console
from brain.store import Store
from fastapi import FastAPI

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18797
TOKEN = "c1-local-look-not-a-secret"
d = pathlib.Path(tempfile.mkdtemp(prefix="look120-"))
store = Store.open(d / "hexapod.db")
store.day_boundary(writer="look", session_id="reachy")

EPOCH = "f3484d44"
for seq, speaker, text in (
    (1, "speaker_0", "placeholder words one"),
    (2, "speaker_1", "placeholder words two"),
    (3, "speaker_0", "placeholder words three"),
):
    store.append("turns", {
        "session_id": "reachy", "turn_seq": seq, "role": "user", "text": text,
        "speaker": speaker, "speaker_epoch": EPOCH, "source": "voice", "run_id": None,
    }, writer="look")
# A typed turn: no diarizer tag, so the page must not offer it.
store.append("turns", {"session_id": "reachy", "turn_seq": 4, "role": "user",
                       "text": "typed", "speaker": None, "speaker_epoch": None,
                       "source": "web", "run_id": None}, writer="look")

app = FastAPI()
api = mount_console(app, store=store, token=TOKEN, session_id="reachy",
                    mint_crops_dir=d / "mints", seed_knobs=True)
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
