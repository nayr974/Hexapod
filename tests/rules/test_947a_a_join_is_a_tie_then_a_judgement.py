"""BRIEF 947a, THE JOIN, first part (docs/research/taste-depth-design-2026-12-11.md
3.1 Part A items 3, 4, 6, 7; planning's ruling on its form, 12-11: a CODE TIE
first, the judge only refuses).

(A) THE JUDGEMENT. A pair of held taste rows reaches the Tier A judge ONLY
when, in code and before any call: each is inside the other's six nearest by
the label's embedding, their cosine is at or over `TASTE_TIE_COSINE`, and
their signs agree (a disagreement settled only by the full pass's
`shown_sign`). The judge sees BOTH rows' evidence exchanges and answers same
/ different / cannot tell with a cited reason; it can only refuse what the
tie offers. (B) JOINING IS A POINTER: the joined row gets `joined_into`, and
an un-join restores both rows byte for byte. (C) the replay tool, read-only.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from brain.store import Store

from mind import taste

ROOT = Path(__file__).resolve().parents[2]
NOW = time.time()
SESSION = "reachy"


def join_mod():
    from mind import taste_join

    return taste_join


def tool():
    path = ROOT / "tools/replay_947_joins.py"
    spec = importlib.util.spec_from_file_location("replay_947_joins", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ----------------------------------------------------------- the store's rows

def turn(store, role: str, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                        writer="test")


#: label -> (charge sign, the robot's line). "being called robot" and
#: "getting called robotic" are one thing (item 4); "clanker" is another.
ROWS = {
    "being called robot": (-1, "I really don't like being called robot."),
    "getting called robotic": (-1, "Getting called robotic again, I don't like it."),
    "clanker": (-1, "Clanker is a word I can do without."),
    "being called a robot friend": (1, "I like being called a robot friend."),
}


def seed(path: Path) -> None:
    with Store.open(path) as store:
        state = taste.empty_state()
        for label, (sign, line) in ROWS.items():
            turn(store, "user", f"what about {label}?")
            ref = turn(store, "assistant", line)
            state["targets"][label] = {
                "label": label, "charge": 0.6 * sign, "conf": 0.6, "n": 1,
                "src": "verdict", "last": taste.iso(NOW)[:10], "evidence": [ref],
                "gloss": line}
        taste.save(store, state)


#: A stand-in embedder: each label a fixed vector, so the cosines are known.
VEC = {
    "being called robot": [1.0, 0.0, 0.0],
    "getting called robotic": [0.95, 0.31, 0.0],      # cosine 0.95 to the first
    "clanker": [0.6, 0.8, 0.0],                       # cosine 0.60 to the first
    "being called a robot friend": [0.97, 0.0, 0.24],  # near, but the other sign
}


def embed(labels):
    return [VEC.get(label, [0.0, 0.0, 1.0]) for label in labels]


class Gateway:
    """Records every request; answers the join schema with `verdict`, citing
    one row of each side."""

    def __init__(self, verdict: str = "same") -> None:
        self.verdict = verdict
        self.requests: list = []

    async def complete_json(self, req):
        self.requests.append(req)
        text = req.messages[-1]["content"]
        cites = [t for t in ("A1", "B1") if f"[{t}]" in text]
        return {"cites": cites, "reason": "both rows are its reaction to that one name",
                "verdict": self.verdict}


def replay(db: Path, pairs: dict, gateway: Gateway, shown=None):
    mod = tool()
    with Store.open_read_only(db) as store:
        return asyncio.run(mod.replay(store, gateway, pairs, embed=embed,
                                      session_id=SESSION, shown=shown or {}))


# ---------------------------------------------------------------- (A) the tie

def test_the_tie_constant_is_planning_s_and_the_top_six():
    tj = join_mod()
    assert tj.TASTE_TIE_COSINE == pytest.approx(0.80)
    assert tj.TIE_TOP_K == 6


def test_an_untied_pair_never_reaches_the_judge(tmp_path):
    """Cosine 0.60, under the tie: no call, out with its reason."""
    db = tmp_path / "s.db"
    seed(db)
    gw = Gateway("same")
    got = replay(db, {"p1": {"a_key": "being called robot", "b_key": "clanker"}}, gw)
    row = got["items"]["p1"]
    assert gw.requests == []
    assert row["tie"]["tied"] is False and row["tie"]["why"]
    assert row["cosine"] == pytest.approx(0.6, abs=1e-3)
    assert row["judge"] is None and row["would_join"] is False


def test_a_pair_outside_each_other_s_top_six_never_reaches_the_judge():
    """Near enough by cosine, but not inside the other's six nearest."""
    tj = join_mod()
    labels = ["x", *[f"n{i}" for i in range(6)], "y"]
    vecs = {"x": [1.0, 0.0], "y": [0.9, 0.436]}
    for i in range(6):           # six labels nearer x than y is
        vecs[f"n{i}"] = [1.0, 0.01 * (i + 1)]
    near = tj.neighbours(labels, [vecs[label] for label in labels])
    tie = tj.tie("x", "y", vecs, near)
    assert tie["cosine"] >= tj.TASTE_TIE_COSINE
    assert tie["b_in_a_top"] is False
    assert tie["tied"] is False


def test_a_sign_differing_pair_never_reaches_the_judge(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    gw = Gateway("same")
    got = replay(db, {"p1": {"a_key": "being called robot",
                             "b_key": "being called a robot friend"}}, gw)
    row = got["items"]["p1"]
    assert row["tie"]["tied"] is True
    assert row["sign"]["same"] is False
    assert gw.requests == [] and row["would_join"] is False


def test_the_full_pass_s_shown_sign_settles_a_sign_disagreement():
    tj = join_mod()
    assert tj.sign_check(-1, 1)["same"] is False
    settled = tj.sign_check(-1, 1, b_shown="disliking")
    assert settled["same"] is True and settled["settled_by"] == "shown_sign"
    assert tj.sign_check(-1, 1, b_shown="mixed")["same"] is False
    assert tj.sign_check(-1, -1, b_shown="liking")["same"] is False


def test_the_judge_s_same_on_a_tied_pair_joins(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    gw = Gateway("same")
    got = replay(db, {"p1": {"a_key": "being called robot",
                             "b_key": "getting called robotic"}}, gw)
    row = got["items"]["p1"]
    assert len(gw.requests) == 1
    assert row["judge"]["verdict"] == "same" and row["judge"]["reason"]
    assert row["would_join"] is True
    # both rows' EVIDENCE EXCHANGES were shown, not the labels alone
    text = gw.requests[0].messages[-1]["content"]
    assert "I really don't like being called robot." in text
    assert "Getting called robotic again, I don't like it." in text
    # a bench session on Tier A, never the robot's; the cap from the schema
    req = gw.requests[0]
    assert req.tier == "a" and req.tags["session"] != "reachy"
    from mind.position import cap_of
    assert req.max_tokens == cap_of(join_mod().SCHEMA)


@pytest.mark.parametrize("verdict", ["different", "cannot_tell"])
def test_the_judge_s_refusal_does_not_join(tmp_path, verdict):
    db = tmp_path / "s.db"
    seed(db)
    gw = Gateway(verdict)
    got = replay(db, {"p1": {"a_key": "being called robot",
                             "b_key": "getting called robotic"}}, gw)
    row = got["items"]["p1"]
    assert len(gw.requests) == 1
    assert row["judge"]["verdict"] == verdict and row["would_join"] is False


def test_a_same_that_cites_no_row_of_both_sides_is_refused():
    """Item 7: the evidence, not the labels: a same must cite a row of each."""
    tj = join_mod()
    rows = [{"token": "A1", "side": "A", "kind": "own_line", "ref": "turn:1", "text": "x"},
            {"token": "B1", "side": "B", "kind": "own_line", "ref": "turn:2", "text": "y"}]
    one_side = tj.check({"cites": ["A1"], "reason": "r", "verdict": "same"}, rows)
    assert one_side["refused"] and not tj.joins(one_side)
    unknown = tj.check({"cites": ["A1", "B9"], "reason": "r", "verdict": "same"}, rows)
    assert unknown["refused"] and unknown["cite_fault"]
    good = tj.check({"cites": ["A1", "B1"], "reason": "r", "verdict": "same"}, rows)
    assert not good["refused"] and tj.joins(good)


def test_the_replay_writes_nothing_to_the_store(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    with Store.open(db) as store:
        before = json.dumps(taste.load(store), sort_keys=True)
    replay(db, {"p1": {"a_key": "being called robot",
                       "b_key": "getting called robotic"}}, Gateway("same"))
    with Store.open(db) as store:
        assert json.dumps(taste.load(store), sort_keys=True) == before


def test_the_tool_s_command_line_writes_its_out_file(tmp_path, monkeypatch):
    db = tmp_path / "s.db"
    seed(db)
    pairs = tmp_path / "key.json"
    pairs.write_text(json.dumps({"p1": {"a_key": "being called robot",
                                        "b_key": "clanker", "note": "ignored"}}))
    out = tmp_path / "out.json"
    mod = tool()
    monkeypatch.setattr(mod, "gateway_from", lambda args: Gateway("same"))
    monkeypatch.setattr(mod, "embedder", lambda: embed)
    assert mod.main(["--pairs", str(pairs), "--out", str(out), "--db", str(db),
                     "--env", str(tmp_path / "none.env")]) == 0
    got = json.loads(out.read_text())
    assert set(got["items"]) == {"p1"} and got["items"]["p1"]["would_join"] is False


# ------------------------------------------------------- (B) a join is a pointer

def _rows(db: Path, *keys: str) -> list[str]:
    with Store.open(db) as store:
        targets = taste.load(store)["targets"]
        return [json.dumps(targets[k], sort_keys=True) for k in keys]


def test_join_then_unjoin_restores_both_rows_byte_identically(tmp_path):
    tj = join_mod()
    db = tmp_path / "s.db"
    seed(db)
    a, b = "getting called robotic", "being called robot"
    before = _rows(db, a, b)
    with Store.open(db) as store:
        tj.join(store, a, b, now=NOW)
    with Store.open(db) as store:
        targets = taste.load(store)["targets"]
        assert targets[a][tj.JOINED_INTO] == b
        # each occasion keeps the key and wording it was written under
        assert targets[a]["label"] == a and targets[a]["evidence"]
        assert json.dumps(targets[b], sort_keys=True) == before[1]
        tj.unjoin(store, a)
    assert _rows(db, a, b) == before


def test_a_join_refuses_a_chain_a_self_join_and_a_missing_row():
    tj = join_mod()
    targets = {"a": {"label": "a"}, "b": {"label": "b"}, "c": {"label": "c"}}
    joined = tj.join_targets(targets, "a", "b")
    assert targets["a"] == {"label": "a"}           # pure: the input is untouched
    with pytest.raises(tj.JoinRefused):
        tj.join_targets(joined, "c", "a")            # into a joined row
    with pytest.raises(tj.JoinRefused):
        tj.join_targets(joined, "b", "c")            # a row others point at
    with pytest.raises(tj.JoinRefused):
        tj.join_targets(targets, "a", "a")
    with pytest.raises(tj.JoinRefused):
        tj.join_targets(targets, "a", "zz")
    with pytest.raises(tj.JoinRefused):
        tj.unjoin_targets(targets, "a")              # not joined
