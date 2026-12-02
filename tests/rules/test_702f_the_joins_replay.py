"""BRIEF 702f (6): `tools/replay_joins_702f.py`, the proof before it arms.

A small hour of the live shape: a record chain judged pair by pair with
record collection / record player DIFFERENT, a fixed alias the old judge
re-pointed, the look alternating two names for one thing that the detector
calls both. The replay must refuse the chain and the fixed override, print
the alias table and every refusal, rename far less than 702e's rule on the
same streams, extract read-only from a real Store, and ask Tier B each pair
once (cached across runs).
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import sqlite3

from brain.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[2]
T0 = _dt.datetime(2026, 12, 1, 22, 4, 48, tzinfo=_dt.UTC)


def _tool():
    path = ROOT / "tools" / "replay_joins_702f.py"
    spec = importlib.util.spec_from_file_location("replay_joins_702f", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _iso(s: float) -> str:
    return (T0 + _dt.timedelta(seconds=s)).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")


def _same(a, b, general, at):
    return {"pair": sorted([a, b]), "verdict": "same", "general": general, "cos": 0.9,
            "reply": "FIRST", "at": _iso(at)[:19] + "Z", "by": "tier_b"}


def _diff(a, b, at):
    return {"pair": sorted([a, b]), "verdict": "different", "general": None, "cos": 0.85,
            "reply": "DIFFERENT", "at": _iso(at)[:19] + "Z", "by": "tier_b"}


def _rows():
    pairs = [
        _same("vinyl record", "record player", "record player", 10),
        _same("record", "record player", "record", 20),
        _same("record", "vinyl record", "record", 21),
        _same("record", "records", "records", 30),
        _same("record player", "records", "records", 31),
        _same("records", "vinyl record", "records", 32),
        _diff("record collection", "record player", 39),
        _same("record collection", "records", "record collection", 40),
        _same("monitor", "monitor arm", "monitor arm", 50),
    ]
    judgements = {"|".join(v["pair"]): v for v in pairs}
    ledger, n = [], 0

    def row(at, source, body):
        nonlocal n
        n += 1
        ledger.append({"id": n, "ts": _iso(at), "source": source, "json": body})

    key = "obj:model_airplane:7"
    row(1, "perception", {"event": "object.re_mint", "key": key, "label": "model_airplane"})
    counts = {"model_airplane": 0, "spaceship_model": 0}
    label = "model_airplane"
    for k in range(20):
        t = 60 + 150 * k
        name = "model airplane" if k % 2 == 0 else "spaceship model"
        row(t, "appraiser", {"event": "subconscious.look", "objects": [name]})
        to = "_".join(name.split())
        counts[to] += 3
        if to != label:
            row(t + 5, "perception", {"event": "object.rename", "key": key, "from": label,
                                      "to": to, "names": dict(counts), "why": "look"})
            label = to
    row(3100, "perception", {"event": "object.leave", "key": key, "label": label})
    return {"from": "2026-12-01T22:04:48Z", "to": "2026-12-01T23:04:48Z",
            "vocab": {"updated_at": "x", "json": {
                "judgements": judgements, "joins": [], "aliases": {}}},
            "ledger": ledger}


def test_the_replay_refuses_the_chain_and_the_fixed_override():
    """CHANGED BY 702f revision: a kind verdict (702e's "same", read as one)
    is a relation, never an alias: the chain and the monitor override cannot
    form at all, the table is the fixed three, and the arm conditions say
    so."""
    mod = _tool()
    out = mod.run(_rows(), None, "recorded")
    j = out["joins"]
    assert j["aliases"] == {"laptop": "screen", "monitor": "screen", "water bottle": "bottle"}
    assert ["record player", "records"] in j["relations"]
    assert ["monitor", "monitor arm"] in j["relations"]
    assert all(c["pass"] for k, c in out["arm"].items() if not k.startswith("3")), out["arm"]
    text = mod.render(out)
    assert "ALIAS TABLE (verbatim):" in text and "REFUSALS (" in text
    assert "RELATIONS (" in text and "ARM CONDITIONS:" in text
    assert "THE THIRTY MOST-SEEN THINGS" in text


def test_the_replay_counts_renames_against_the_hour():
    mod = _tool()
    out = mod.run(_rows(), None, "recorded")
    r = out["renames"]["interleave"]
    assert out["hour_rows"]["object.rename"] == 19
    assert r["renames_702e_replayed"] >= 15            # the calibration: the storm
    assert r["renames_702f"] <= 1                      # the weight: one label
    (thing,) = r["thirty"]
    assert thing["label_702f"] in ("model_airplane", "spaceship_model")
    assert thing["look_gave"] == ["model_airplane", "spaceship_model"]
    assert out["arm"]["3 renames under 58"]["pass"] is True


def test_extract_reads_the_store_read_only(tmp_path):
    mod = _tool()
    path = tmp_path / "hexapod.db"
    rows = _rows()
    with Store.open(path) as store:
        store.set("state", "perception.objects.vocabulary", {"json": rows["vocab"]["json"]},
                  writer="test")
        ids = [store.append("ledger", {"source": r["source"], "json": r["json"]},
                            writer="test") for r in rows["ledger"]]
    # The store stamps `ts` itself; the hour's rows carry the hour's.
    con = sqlite3.connect(path)
    with con:
        for i, r in zip(ids, rows["ledger"], strict=True):
            con.execute("update ledger set ts = ? where id = ?", (r["ts"], i))
    con.close()
    before = path.stat().st_mtime_ns
    got = mod.extract_rows(str(path), rows["from"], rows["to"])
    assert path.stat().st_mtime_ns == before
    assert got["vocab"]["json"]["judgements"].keys() == rows["vocab"]["json"][
        "judgements"].keys()
    events = [r["json"]["event"] for r in got["ledger"]]
    assert events.count("subconscious.look") == 20 and "object.rename" in events


def test_the_tier_b_judge_asks_each_pair_once_and_caches(tmp_path, monkeypatch):
    mod = _tool()
    from perception import gist

    calls = []

    class _Client:
        url = "http://bench.invalid"
        max_tokens = 0
        store = None

        def complete(self, messages):
            calls.append(messages[-1]["content"])
            text = messages[-1]["content"]
            yes = text.startswith('Is every "record player" a kind of "records"')
            return ("YES" if yes else "NO"), {}, "stop"

    monkeypatch.setattr(gist, "TierBClient", _Client)
    answers = tmp_path / "answers.json"
    judge = mod.TierBJudge(str(answers))
    got = judge.ask("record player", "records")
    assert got["verdict"] == "kind" and got["general"] == "records"
    assert len(calls) == 2
    again = mod.TierBJudge(str(answers))
    assert again.ask("records", "record player")["verdict"] == "kind"
    assert len(calls) == 2
    assert json.loads(answers.read_text())
