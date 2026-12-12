"""Brief 949: the bars' tool (`tools/replay_949_bar.py`), read-only.

Each mode on a seeded store: the butter exchange mined (a depth row), one
taste, its vector from his words; the embedder is the bag of words of
`test_949_a_taste_raised_in_talk` and Tier B a scripted fake. The store is
byte-for-byte unchanged by every mode.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store

from .test_949_a_taste_raised_in_talk import FIRST, KEY, bow, mined_butter

ROOT = Path(__file__).resolve().parents[2]


def tool() -> Any:
    spec = importlib.util.spec_from_file_location("replay_949_bar",
                                                  ROOT / "tools" / "replay_949_bar.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def seeded(tmp_path):
    db = tmp_path / "bench-949t.db"
    with Store.open(db) as store:
        mined_butter(store)
        store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                               "text": "Butter for your joints again!"}, writer="test")
        store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                               "text": "What time is it?"}, writer="test")
        store.append("turns", {"session_id": "bench", "role": "user", "source": "voice",
                               "text": "Butter in the joints, bench."}, writer="test")
    return db


def digest(db: Path) -> str:
    return hashlib.sha256(db.read_bytes()).hexdigest()


class FakeB:
    def __init__(self, answers):
        self.answers = list(answers)
        self.requests = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.answers.pop(0)

    async def aclose(self):
        return None


def run(mod, monkeypatch, tmp_path, db, *argv) -> dict:
    monkeypatch.setattr(mod, "encoder", lambda: bow)
    out = tmp_path / "out.json"
    assert mod.main([*argv, "--db", str(db), "--env", str(tmp_path / "none.env"),
                     "--floor", "0.3", "--out", str(out)]) == 0
    return json.loads(out.read_text())


def test_MATCH_NAMES_THE_TASTE_AND_ITS_SCORES_AND_WRITES_NOTHING(seeded, monkeypatch, tmp_path):
    """MUTATION IT REDS ON: a store write; the near miss matched."""
    mod = tool()
    items = tmp_path / "items.json"
    items.write_text(json.dumps({"a": "Butter for your joints!", "b": "What time is it?"}))
    before = digest(seeded)
    got = run(mod, monkeypatch, tmp_path, seeded, "match", "--items", str(items))
    assert digest(seeded) == before
    by = {r["item"]: r for r in got["items"]}
    assert by["a"]["raised"]["key"] == KEY and by["a"]["top"][0]["key"] == KEY
    assert by["b"]["raised"] is None
    assert got["counts"] == {"items": 2, "matched": 1} and got["depths"] == "stored"


def test_LANDING_HANDS_THE_TASTE_TO_TIER_B_AND_MOVES_A_COPY(seeded, monkeypatch, tmp_path):
    """MUTATION IT REDS ON: the taste not handed, the live mood row written,
    the scale skipped on a yes, yes."""
    mod = tool()
    fake = FakeB([{"landed": "disliked", "strength": 2, "cause": "teased it", "feeling": "",
                   "raised": "yes", "on_raised": "yes"},
                  {"landed": "nothing", "strength": 0, "cause": "", "feeling": ""}])
    monkeypatch.setattr(mod, "tier_b", lambda _args: fake)
    items = tmp_path / "items.json"
    items.write_text(json.dumps([
        {"item": "u1", "heard": "Butter for your joints!", "said": "No butter."},
        {"item": "p1", "heard": "What time is it?", "said": "Noon."}]))
    with Store.open(seeded) as store:
        from mind import mood

        mood.tick(store, __import__("time").time(), inputs=mood.MoodInputs(present=()))
    before = digest(seeded)
    got = run(mod, monkeypatch, tmp_path, seeded, "landing", "--items", str(items))
    assert digest(seeded) == before
    u1, p1 = got["items"]
    assert u1["raised"]["key"] == KEY and u1["on_raised"] and u1["moved"]
    assert u1["direction"] == "down" and u1["scale"] > 1.0
    assert p1["raised"] is None and not p1["moved"]
    assert "Raised taste: butter in its joints" in fake.requests[0].messages[-1]["content"]
    assert "raised" not in fake.requests[1].schema["properties"]
    assert fake.requests[0].tags["session"] != "reachy"


def test_BASE_RATE_COUNTS_HIS_LIVE_TURNS_ONLY(seeded, monkeypatch, tmp_path):
    """MUTATION IT REDS ON: a bench session's turn counted."""
    mod = tool()
    got = run(mod, monkeypatch, tmp_path, seeded, "base-rate", "--days", "1", "--sample", "5")
    assert got["counts"]["turns"] == 3  # FIRST, the tease, the time
    assert got["counts"]["carried"] == 2
    assert {s["text"] for s in got["sample"]} == {FIRST, "Butter for your joints again!"}
    assert all(s["line"].startswith("Raised just now: butter in its joints") for s in
               got["sample"])


def test_SOURCES_SAY_WHAT_EACH_VECTOR_IS_BUILT_FROM(seeded, monkeypatch, tmp_path):
    mod = tool()
    got = run(mod, monkeypatch, tmp_path, seeded, "sources")
    (src,) = got["tastes"][KEY]
    assert src["made_from"] == "exchange" and FIRST in src["text"]
    assert got["counts"]["tastes_label_only"] == 0


def test_BEFORE_THE_APPLY_THE_DEPTHS_ARE_THE_DRY_RUNS(tmp_path):
    """No `depth_on`: the depths are recomputed by 947b's dry-run functions,
    in memory. MUTATION IT REDS ON: the stored (depthless) row used."""
    mod = tool()
    db = tmp_path / "empty.db"
    with Store.open(db):
        pass
    with Store.open_read_only(db) as store:
        state, which = mod.taste_state(store, session_id="reachy", now=0.0)
    assert which == "dry_run" and state.get("depth_on")
