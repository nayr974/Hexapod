"""BRIEF 957 (rework) (4): the dry-run tool's pure parts, on a stub gateway.

`tools/replay_957_writes.py` is run by the parent on gx10-1; here its
collection, its rebuilt input, its judgement and its summary are driven on a
seeded store with a scripted `ask`, and nothing is written. Every instant is
the clock read once (`t0`) and the rows seeded; no date literal.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import time

import pytest
from brain.store import Store
from brain.store import store as store_mod
from mind.common import iso, write_state

REPO = pathlib.Path(__file__).resolve().parents[2]


def _tool():
    path = REPO / "tools" / "replay_957_writes.py"
    spec = importlib.util.spec_from_file_location("replay_957_writes", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _seed(store, monkeypatch, t0: float) -> dict[str, int]:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(t0 - 60))
    his = store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                                 "text": "Do you dream?", "run_id": "r1"}, writer="test")
    reply = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                   "text": "I got a bit of one last night about the shelf.",
                                   "run_id": "r1", "speech_outcome": "spoken"}, writer="test")
    act = store.append("tool_calls", {"run_id": "r1", "name": "music_play", "arguments": {},
                                      "result": {}, "ms": 3}, writer="test")
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(t0 - 30))
    store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": "I dreamed of the shelf.", "run_id": "r1",
        "source": None}}, writer="test")
    store.append("ledger", {"source": "memory", "json": {
        "event": "note_curiosity", "question": "What does the diary say?", "run_id": "r1"}},
        writer="test")
    store.append("ledger", {"source": "route", "json": {
        "event": "mind.inner_life", "gist": "The shelf made it into last night's diary.",
        "run_id": "r1"}}, writer="test")
    write_state(store, "mind.self.inne-1", {"id": "inne-1", "sentence": "I play him records."},
                writer="test")
    store.append("ledger", {"source": "becoming", "json": {
        "event": "self.offered", "obs": "inne-1"}}, writer="test")
    store.append("ledger", {"source": "memory", "json": {
        "event": "remember_fact", "who": "ryan", "fact": "Ryan likes tea."}}, writer="test")
    return {"his": his, "reply": reply, "act": act}


def test_it_collects_the_gated_writes_newest_first(store, monkeypatch):
    t0 = time.time()
    _seed(store, monkeypatch, t0)
    items = _tool().collect(store, 60)
    assert [i["site"] for i in items] == [
        "selfhood", "inner_life.gist", "note_curiosity", "mark_moment"], items
    assert items[0]["text"] == "I play him records."


def test_the_replay_judges_each_reply_and_stores_nothing(store, monkeypatch):
    t0 = time.time()
    ids = _seed(store, monkeypatch, t0)
    tool = _tool()
    items = tool.collect(store, 60)
    answers = {
        "selfhood": {"rests_on": "he_said", "rests_ref": f"turn {ids['his']}"},
        "inner_life.gist": {"rests_on": "happened", "rests_ref": f"turn {ids['reply']}"},
        "note_curiosity": {"rests_on": "guess", "rests_ref": ""},
        "mark_moment": {"rests_on": "i_said", "rests_ref": ""},
    }
    seen: list[str] = []

    def ask(messages):
        user = messages[-1]["content"]
        seen.append(user)
        site = user.rsplit("THE LINE YOU WROTE (", 1)[1].split(")", 1)[0]
        return json.dumps(answers[site]), None

    before = (len(store.query("ledger")), len(store.query("state")))
    records = tool.replay(store, items, ask)
    assert (len(store.query("ledger")), len(store.query("state"))) == before
    by = {r["site"]: r for r in records}
    assert (by["selfhood"]["outcome"], by["selfhood"]["ref_in_input"]) == ("stored", True)
    assert (by["inner_life.gist"]["outcome"], by["inner_life.gist"]["why"]) == \
        ("refused", "happened_on_its_own_reply")
    assert by["note_curiosity"]["outcome"] == "stored as guess"
    assert (by["mark_moment"]["outcome"], by["mark_moment"]["why"]) == \
        ("refused", "i_said_alone")
    #: its own reply is shown to the pass as something it said, with its id
    assert f"[turn {ids['reply']}] you said (out loud):" in seen[0]
    got = tool.summary(records)
    assert got["by_outcome"] == {"stored": 1, "refused": 2, "stored as guess": 1}
    assert got["by_field"] == {"he_said": 1, "happened": 1, "guess": 1, "i_said": 1}
    assert got["ref_in_input"] == 2


def test_an_unparseable_reply_is_refused_and_kept_as_its_row(store, monkeypatch):
    t0 = time.time()
    _seed(store, monkeypatch, t0)
    tool = _tool()
    items = tool.collect(store, 1)
    (rec,) = tool.replay(store, items, lambda m: ("not json", None))
    assert (rec["outcome"], rec["why"], rec["error"]) == ("refused", "no_rests_on", None)


def test_the_call_carries_the_tier_b_key_from_the_env_file(tmp_path):
    """gx10-1's first run: all 60 calls 401 Unauthorized, no key was sent.
    The key is read by name from --env (`env_value`) and sent as a Bearer
    header; a stub guard takes the request, nothing reaches a server."""
    tool = _tool()
    env = tmp_path / "brain.env"
    env.write_text("BRAIN_TIER_B_URL=http://tier-b.invalid:9/v1\n"
                   "BRAIN_TIER_B_KEY=k-957-stub\n", encoding="utf-8")
    sent = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": json.dumps(
                {"rests_on": "guess", "rests_ref": ""})}}]}).encode()

    class Guard:
        def urlopen(self, req, timeout):
            sent.append(req)
            return Resp()

    key = tool.tier_b_key(str(env))
    ask = tool.guarded_ask(Guard(), "http://tier-b.invalid:9/v1", "tier-b", key=key)
    raw, error = ask([{"role": "user", "content": "x"}])
    assert error is None and json.loads(raw)["rests_on"] == "guess"
    assert sent[0].get_header("Authorization") == "Bearer k-957-stub"
    assert sent[0].full_url == "http://tier-b.invalid:9/v1/chat/completions"


def test_a_failed_call_is_an_error_never_a_refusal(store, monkeypatch):
    t0 = time.time()
    _seed(store, monkeypatch, t0)
    tool = _tool()
    items = tool.collect(store, 2)
    records = tool.replay(store, items, lambda m: (None, "HTTPError: HTTP Error 401"))
    assert {r["outcome"] for r in records} == {"error"}
    got = tool.summary(records)
    assert got["by_outcome"] == {"error": 2} and got["errors"] == 2


def test_the_cap_is_the_schemas():
    from mind.position import cap_of

    tool = _tool()
    assert cap_of(tool.schema()) > 0
    src = (REPO / "tools" / "replay_957_writes.py").read_text(encoding="utf-8")
    assert "cap_of(schema())" in src and "benchguard.start(" in src
    assert tool.SESSION != "reachy"
