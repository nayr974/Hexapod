"""BRIEF 945 (c): `tools/catch_up_930_taste_cull.py --target` over the held
list's own and shared classes (from the 930b journal): the dry run's counts by
kind with names and the `own_ground_found` refusals; `--apply` moves the
states by row to `mind.circumstance` (nothing deleted, refused while the
brain is active, idempotent); the held unclear ones are left exactly as they
are. The bar's replay: `{key, target}` in, `{key, kind, target_named}` out.
And planning's addition: every call carries `--deadline` (default 60 s)."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
from pathlib import Path

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import becoming, circumstance, taste

ROOT = Path(__file__).resolve().parents[2]
SESSION = MindConfig().session_id
NOW = time.time()
ROW = re.compile(r"^\[(E\d+)\] \((\w+)\) ", re.M)
TARGET = re.compile(r"^The robot (?:likes|dislikes): (.+)$", re.M)
KINDS = {"rain": "thing", "being left alone": "state", "the best option": "unclear",
         "jazz": "thing", "kettle": "thing"}
C = taste.CONCEPT_PREFIX


def tool():
    path = ROOT / "tools/catch_up_930_taste_cull.py"
    spec = importlib.util.spec_from_file_location("catch_up_930_taste_cull", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class Engine:
    """Answers the write path's schema by target: its kind from `KINDS`, own
    on its own line; `jazz` says no row of its own shows it (own_ground_found
    "no") while still answering own."""

    def __init__(self) -> None:
        self.requests: list = []

    async def complete_json(self, req):
        self.requests.append(req)
        text = req.messages[-1]["content"]
        target = TARGET.search(text).group(1).strip()
        own = [{"row": t, "kind": k} for t, k in ROW.findall(text) if k == "own_line"][:1]
        return {"target_is": KINDS.get(target, "thing"),
                "own_ground_found": "no" if target == "jazz" else "yes",
                "origin": "own", "cites": own, "why": f"its own line on {target}",
                **({"target_named": "the cheaper flight"}
                   if target == "the best option" else {})}


def turn(store, role: str, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                        writer="test")


def synthesize(path: Path, journal: Path) -> None:
    with Store.open(path) as store:
        state = taste.empty_state()
        day = taste.iso(NOW)[:10]
        for words in KINDS:
            ref = turn(store, "assistant", f"I keep coming back to {words}, I like {words}")
            taste.note_concept(state, words, now_date=day, felt=0.7, moment_id=ref + 1,
                               label=words, gloss=f"I like {words}")
            turn(store, "assistant", f"I like {words}")
        taste.save(store, state)
        ops = becoming.opinions_load(store)
        becoming.opinion_add(ops, "being left alone", kind="opinion", subject="reachy",
                             stance=-0.7, summary="I don't like being left alone",
                             source="verdict", date=day, ref=10_000)
        becoming.opinions_save(store, ops)
    #: the 930b journal: kettle is caught, so it is not asked.
    lines = [{"key": f"taste\t{C}{w}", "result": {"origin": "caught" if w == "kettle"
                                                  else "own", "refused": ""}}
             for w in KINDS]
    lines.append({"key": "opinion\tbeing left alone",
                  "result": {"origin": "shared", "refused": ""}})
    journal.write_text("\n".join(json.dumps(x) for x in lines) + "\n")


def kw(mod, gw, **more):
    return {"now": NOW, "gateway": gw, "session_id": SESSION, "target": True, **more}


def test_the_dry_run_counts_by_kind_with_names_and_ground_refusals(tmp_path):
    mod = tool()
    db, j930 = tmp_path / "t945.db", tmp_path / "930b.jsonl"
    synthesize(db, j930)
    gw = Engine()
    out = mod.run(str(db), apply=False, from_journal=str(j930),
                  journal=str(tmp_path / "945.jsonl"), **kw(mod, gw))
    assert out["asked"] == 5, out  # four tastes and one opinion; kettle (caught) not asked
    assert out["by_kind"]["thing"] == 2 and out["by_kind"]["state"] == 2
    assert out["by_kind"]["unclear"] == 1
    assert {n["target"] for n in out["names"]["state"]} == {"being left alone +",
                                                            "being left alone -"}
    assert out["unclear_left"]["count"] == 1
    assert out["unclear_left"]["names"][0]["target_named"] == "the cheaper flight"
    assert out["ground_refused"] == 1, "jazz's own with own_ground_found no"
    assert all(r.schema_name and "target_is" in r.schema["properties"] for r in gw.requests)
    assert out["to_move"] == 2
    lines = (tmp_path / "945.jsonl").read_text().splitlines()
    assert len(lines) == 5, "journaled, one line per asked item"


def test_the_apply_moves_the_states_by_row_and_leaves_the_unclear(tmp_path):
    mod = tool()
    db, j930 = tmp_path / "t945.db", tmp_path / "930b.jsonl"
    synthesize(db, j930)
    with Store.open_read_only(db) as store:
        unclear_before = taste.load(store)["targets"][C + "the best option"]
    with pytest.raises(SystemExit, match="refused"):
        mod.run(str(db), apply=True, from_journal=str(j930), active=lambda: "active",
                **kw(mod, Engine()))
    out = mod.run(str(db), apply=True, from_journal=str(j930), active=lambda: "inactive",
                  **kw(mod, Engine()))
    assert out["moved"] == {"taste": 1, "opinion": 1, "felt": 2, "skipped": 0}, out
    with Store.open_read_only(db) as store:
        targets = taste.load(store)["targets"]
        row = targets[C + "being left alone"]
        assert taste.retired(row) and row[taste.RETIRED]["moved_to"] == circumstance.STATE
        assert row["gloss"] == "I like being left alone", "history kept"
        assert targets[C + "the best option"] == unclear_before, "unclear left as it is"
        assert not taste.retired(targets[C + "rain"])
        op = becoming.opinions_load(store)["opinions"]["being left alone"]
        assert op["status"] == "moved"
        assert "being left alone" in circumstance.load(store)["feelings"]
        assert C + "being left alone" not in taste.load_standing(store)["targets"]
    again = mod.run(str(db), apply=True, from_journal=str(j930), active=lambda: "inactive",
                    **kw(mod, Engine()))
    assert again["by_kind"]["state"] == 0 and again["moved"]["felt"] == 0, "idempotent"


def test_every_call_carries_the_deadline(tmp_path):
    mod = tool()
    assert mod.DEADLINE_S == 60.0
    db, j930 = tmp_path / "t945.db", tmp_path / "930b.jsonl"
    synthesize(db, j930)
    gw = Engine()
    mod.run(str(db), apply=False, from_journal=str(j930), **kw(mod, gw))
    assert gw.requests and {r.deadline_s for r in gw.requests} == {60.0}
    gw = Engine()
    mod.run(str(db), apply=False, deadline_s=45.0, **kw(mod, gw, target=False))
    assert gw.requests and {r.deadline_s for r in gw.requests} == {45.0}, "930b mode too"


def test_the_replay_answers_kind_and_name_per_key(tmp_path):
    mod = tool()
    db, j930 = tmp_path / "t945.db", tmp_path / "930b.jsonl"
    synthesize(db, j930)
    bar = [{"key": f"taste\t{C}being left alone", "target": "being left alone"},
           {"key": f"{C}the best option", "target": "the best option"},
           {"key": "not-held", "target": "rain"}]
    path = tmp_path / "bar.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in bar) + "\n")
    import asyncio

    with Store.open_read_only(db) as store:
        got = asyncio.run(mod.replay(store, Engine(), mod.read_replay(path),
                                     session_id=SESSION))
    assert got == [
        {"key": f"taste\t{C}being left alone", "kind": "state", "target_named": None},
        {"key": f"{C}the best option", "kind": "unclear",
         "target_named": "the cheaper flight"},
        {"key": "not-held", "kind": "thing", "target_named": None}]
