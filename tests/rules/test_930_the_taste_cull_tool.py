"""BRIEF 930 (b): `tools/catch_up_930_taste_cull.py` on a synthesized store: a
dry run (read-only) prints the counts by class and examples with their cited
grounds; the apply retires the caught ones by row; a second dry run shows 0
to retire; the apply is refused while the brain is active."""

from __future__ import annotations

import importlib.util
import re
import sys
import time
from pathlib import Path

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import becoming, taste

ROOT = Path(__file__).resolve().parents[2]
SESSION = MindConfig().session_id
NOW = time.time()
ROW = re.compile(r"^\[(E\d+)\] \((\w+)\) ", re.M)


def tool():
    path = ROOT / "tools/catch_up_930_taste_cull.py"
    spec = importlib.util.spec_from_file_location("catch_up_930_taste_cull", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class Engine:
    """Own when a line of its own is shown, else caught on his turn."""

    def __init__(self) -> None:
        self.tags: list[dict] = []

    async def complete_json(self, req):
        self.tags.append(dict(req.tags))
        rows = ROW.findall(req.messages[-1]["content"])
        own = [{"row": t, "kind": k} for t, k in rows if k == "own_line"]
        if own:
            return {"origin": "own", "cites": own[:1], "why": "it said so first"}
        return {"origin": "caught", "cites": [{"row": t, "kind": k} for t, k in rows
                                              if k == "his_turn"][:2],
                "why": "his liking, repeated"}


def turn(store, role: str, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                        writer="test")


def synthesize(path: Path) -> None:
    with Store.open(path) as store:
        his = turn(store, "user", "I really love jazz")
        echo = turn(store, "assistant", "I love jazz too")
        turn(store, "assistant", "rain on the window is my favourite sound")
        mine = turn(store, "assistant", "I like the rain")
        assert his < echo < mine
        state = taste.empty_state()
        day = taste.iso(NOW)[:10]
        taste.note_concept(state, "jazz", now_date=day, felt=0.7, moment_id=echo,
                           label="jazz", gloss="I love jazz too")
        taste.note_concept(state, "rain", now_date=day, felt=0.7, moment_id=mine,
                           label="rain", gloss="I like the rain")
        taste.save(store, state)
        ops = becoming.opinions_load(store)
        becoming.opinion_add(ops, "jazz", kind="opinion", subject="reachy", stance=0.7,
                             summary="I love jazz too", source="verdict", date=day, ref=echo)
        becoming.opinions_save(store, ops)


def test_dry_run_apply_and_a_second_dry_run(tmp_path):
    mod = tool()
    db = tmp_path / "cull930.db"
    synthesize(db)
    engine = Engine()

    dry = mod.run(str(db), apply=False, now=NOW, gateway=engine, session_id=SESSION)
    assert dry["dry_run"] and dry["held"] == 3
    assert dry["by_class"]["caught"] == 2 and dry["by_class"]["own"] == 1, dry["by_class"]
    caught = dry["examples"]["caught"]
    assert {e["key"] for e in caught} == {"concept::jazz", "jazz"}
    assert all(e["grounds"] and e["grounds"][0].startswith("his_turn ") for e in caught)
    assert all(t.get("session") == mod.SESSION != SESSION for t in engine.tags)
    with Store.open_read_only(str(db)) as store:
        assert not taste.retired(taste.load(store)["targets"]["concept::jazz"]), \
            "the dry run wrote"

    with pytest.raises(SystemExit, match="refused"):
        mod.run(str(db), apply=True, now=NOW, gateway=engine, session_id=SESSION,
                active=lambda: "active")

    done = mod.run(str(db), apply=True, now=NOW, gateway=engine, session_id=SESSION,
                   active=lambda: "inactive")
    assert done["retired"] == {"taste": 1, "opinion": 1, "skipped": 0}
    with Store.open_read_only(str(db)) as store:
        row = taste.load(store)["targets"]["concept::jazz"]
        assert taste.retired(row) and row["receipts"], "retired by row, history kept"
        assert not taste.retired(taste.load(store)["targets"]["concept::rain"])
        assert becoming.opinions_load(store)["opinions"]["jazz"]["status"] == "retired"

    again = mod.run(str(db), apply=False, now=NOW, gateway=engine, session_id=SESSION)
    assert again["to_retire"] == 0 and again["held"] == 1
