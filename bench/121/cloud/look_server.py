"""A throwaway brain and speech box on loopback, for looking at task 119 Part E.

    uv run --no-sync python bench/121/cloud/look_server.py [port] [--old]

Its own temp store and token, 127.0.0.1 only. The "speech box" is the real
`deploy/tts-qwen3-vc/run_server.py` app, loaded in-process over a temp voice
store the way `tests/deploy/tts_server.py` loads it (upstream's openai_server
replaced by a bare app), and the console's `voice_post` calls it. Nothing leaves
this process. `--old` mounts a brain with no voice config, the shape of a brain
before Part D, so the look can see the form withheld.
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import types
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
import uvicorn  # noqa: E402
from brain.console import mount_console  # noqa: E402
from brain.store import Store  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from tests.deploy import tts_server  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 18798
OLD = "--old" in sys.argv
TOKEN = "c1-local-look-not-a-secret"
d = pathlib.Path(tempfile.mkdtemp(prefix="look121-"))
store = Store.open(d / "hexapod.db")
store.day_boundary(writer="look", session_id="reachy")

root = d / "gx10-2-store"
tts_server.seed_store(root)


class _Env:
    """monkeypatch's two calls, for a process that is not a test."""

    def setitem(self, mapping, key, value):
        mapping[key] = value

    def setenv(self, key, value):
        os.environ[key] = value


far = tts_server.load_server(_Env(), root, tts_server.KEY)
post = tts_server.poster(far.openai_server.app)
brain = SimpleNamespace(health=lambda: {"status": "ok"})
if not OLD:
    brain.config = SimpleNamespace(voice=SimpleNamespace(
        tts_url="http://192.168.200.2:8013", tts_key=tts_server.KEY))
app = FastAPI()
mount_console(app, store=store, token=TOKEN, brain=brain, session_id="reachy",
              voice_post=post, mint_crops_dir=d / "mints")
print("STORE", root, flush=True)
_ = types
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
