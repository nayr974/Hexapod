"""BRIEF 661b (1): the speech box's `/health` says how full its disk is.

The unit is `tts-qwen3-vc.service` on gx10-2, and the code is
`deploy/tts-qwen3-vc/run_server.py`, THE PROJECT'S OWN WRAPPER, mounted into the
container from this repo. The other units on that box are third-party engines
(`llama-server` for the decision engine on :8020, `nemo-speech` on :18801 and
:18804, vLLM in a container for Tier B on :8004) and are never patched for this.
`/health` itself is upstream's route; the wrapper adds the two fields on the way
out, as it already adds its key check on the way in.

The server is imported for real (`tests/deploy/tts_server.py`); the one stand-in
is upstream's `openai_server`, whose `/health` here answers the body the live
engine answered on 2026-11-28 (`{"status":"ok","model_loaded":true}`).
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from tests.deploy.tts_server import KEY, load_server, seed_store

FREE, TOTAL = "disk_root_free_bytes", "disk_root_total_bytes"


@pytest.fixture
def served(tmp_path, monkeypatch):
    root = tmp_path / "store"
    seed_store(root)
    mod = load_server(monkeypatch, root, KEY)
    yield TestClient(mod.openai_server.app), mod


def test_health_carries_the_roots_free_and_total_bytes_as_statvfs_reads_them(served,
                                                                              monkeypatch):
    client, mod = served
    real = os.statvfs
    seen: list[tuple[str, os.statvfs_result]] = []

    def recording(path):
        got = real(path)
        seen.append((path, got))
        return got

    monkeypatch.setattr(mod.os, "statvfs", recording)
    r = client.get("/health")
    assert r.status_code == 200, r.text
    body = r.json()
    #: upstream's own fields are untouched
    assert body["status"] == "ok" and body["model_loaded"] is True, body
    #: ONE statvfs, of `/`, at request time, and the fields are exactly it
    assert [p for p, _ in seen] == ["/"], seen
    st = seen[0][1]
    assert body[FREE] == st.f_bavail * st.f_frsize, body
    assert body[TOTAL] == st.f_blocks * st.f_frsize, body
    #: and that is this filesystem's root, read again here
    again = real("/")
    assert body[TOTAL] == again.f_blocks * again.f_frsize
    assert isinstance(body[FREE], int) and isinstance(body[TOTAL], int)
    assert 0 <= body[FREE] <= body[TOTAL]


def test_every_request_reads_again_and_nothing_is_cached(served, monkeypatch):
    client, mod = served
    figures = iter([(10, 4096, 100), (7, 4096, 100)])

    class Fake:
        def __init__(self, bavail, frsize, blocks):
            self.f_bavail, self.f_frsize, self.f_blocks = bavail, frsize, blocks

    monkeypatch.setattr(mod.os, "statvfs", lambda path: Fake(*next(figures)))
    first = client.get("/health").json()
    second = client.get("/health").json()
    assert (first[FREE], second[FREE]) == (10 * 4096, 7 * 4096)
    assert first[TOTAL] == second[TOTAL] == 100 * 4096


def test_health_stays_open_with_the_key_set_and_a_failed_read_adds_nothing(served,
                                                                           monkeypatch):
    """`/health` is the readiness barriers' and stays keyless; a statvfs that
    fails leaves upstream's body as it was (the brain reads the absence as
    `unknown`), never a 500 on the barrier's route."""
    client, mod = served

    def broken(path):
        raise OSError("gone")

    monkeypatch.setattr(mod.os, "statvfs", broken)
    r = client.get("/health")
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "ok", "model_loaded": True}


def test_only_health_is_touched(served):
    client, _ = served
    r = client.get("/v1/models", headers={"Authorization": f"Bearer {KEY}"})
    assert r.status_code == 200
    assert FREE not in r.text and TOTAL not in r.text
