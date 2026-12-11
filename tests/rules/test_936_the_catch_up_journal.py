"""BRIEF 936's RIDER: the catch-up tools that judge in bulk write EACH VERDICT
TO A FILE AS IT IS MADE and RESUME from it, so a stop loses nothing.

`tools/catch_up_930_taste_cull.py` and `tools/catch_up_932_one_word_members.py`
(with 936's `--all-words`) take `--journal PATH`: an append-only JSONL file,
one line per judged item with its key and verdict, flushed per line. On
start the items the journal holds are skipped and their verdicts read back
into the counts, the examples and the plan; the final output is a single
run's. A journal line for an item no longer held is ignored.

Each test fails on its own assertions before the rider: a tool without the
journal is called without it (`_journal_kw`), so it judges every item again
and writes no line.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store

from tests.rules import test_930_the_taste_cull_tool as T930
from tests.rules.test_932_what_goes_on_a_page_is_judged_by_meaning import (
    Gateway,
    _page,
    _row,
    _tool,
)
from tests.rules.test_936_the_rest_of_route_3_is_judged import _member


class Stop(BaseException):
    """A stop mid-run (as a kill or a ^C): not an `Exception`, so no tool
    catches it as a failed call."""


def _journal_kw(fn: Any, path: Path) -> dict[str, Any]:
    return {"journal": str(path)} if "journal" in inspect.signature(fn).parameters else {}


def _lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


# ------------------------------------------------------------------ 930


class StoppingEngine(T930.Engine):
    def __init__(self, after: int | None = None) -> None:
        super().__init__()
        self.after = after

    async def complete_json(self, req):
        if self.after is not None and len(self.tags) >= self.after:
            raise Stop
        return await super().complete_json(req)


def _cull(mod: Any, db: Path, engine: Any, journal: Path | None = None) -> dict[str, Any]:
    kw = _journal_kw(mod.run, journal) if journal else {}
    return mod.run(str(db), apply=False, now=T930.NOW, gateway=engine,
                   session_id=T930.SESSION, **kw)


def test_930_a_stopped_cull_resumes_from_its_journal(tmp_path) -> None:
    mod = T930.tool()
    db = tmp_path / "journal930.db"
    T930.synthesize(db)
    whole = _cull(mod, db, StoppingEngine())
    assert whole["held"] == 3

    journal = tmp_path / "cull930.jsonl"
    with pytest.raises(Stop):
        _cull(mod, db, StoppingEngine(after=1), journal)
    assert len(_lines(journal)) == 1, "the first verdict was not written as it was made"

    engine = StoppingEngine()
    again = _cull(mod, db, engine, journal)
    assert len(engine.tags) == 2, "the restart judged again what the journal held"
    for key in ("held", "by_class", "by_what", "to_retire", "examples"):
        assert again[key] == whole[key], key
    assert len(_lines(journal)) == 3


def test_930_a_journal_line_for_an_item_no_longer_held_is_ignored(tmp_path) -> None:
    mod = T930.tool()
    db = tmp_path / "ghost930.db"
    T930.synthesize(db)
    whole = _cull(mod, db, StoppingEngine())
    journal = tmp_path / "ghost930.jsonl"
    ghost = {"key": "taste\tconcept::gone", "result": {"origin": "caught", "grounds": [],
                                                      "why": "", "refused": ""}}
    journal.write_text(json.dumps(ghost) + "\n", encoding="utf-8")
    engine = StoppingEngine()
    got = _cull(mod, db, engine, journal)
    assert len(engine.tags) == 3
    assert got["by_class"] == whole["by_class"] and got["held"] == 3
    assert len(_lines(journal)) == 4, "the verdicts made were not journaled"


# ------------------------------------------------------------- 932 / 936


class StoppingGateway(Gateway):
    def __init__(self, answer: Any, after: int | None = None) -> None:
        super().__init__(answer)
        self.after = after

    async def complete_json(self, request):
        if self.after is not None and len(self.requests) >= self.after:
            raise Stop
        return await super().complete_json(request)


def _seed(store) -> tuple[dict, dict]:
    work, espresso = _page(store, "Work"), _page(store, "Espresso")
    _member(store, work, "The espresso machine at work makes a fine espresso.",
            ["work", "machine"])
    _member(store, work, "My work at the job is going well.", ["work", "job"])
    _member(store, work, "The weather was grey and the bus was late.", ["grey", "bus"])
    return work, espresso


def _model(work: dict, espresso: dict):
    def answer(request):
        row = _row(request).lower()
        if "espresso" in row:
            return {"pages": [{"page": espresso["id"], "words": "espresso"}]}
        if "job" in row:
            return {"pages": [{"page": work["id"], "words": "my work at the job"}]}
        return {"pages": []}
    return answer


def _dry(store, tool: Any, gw: Any, journal: Path | None = None) -> dict[str, Any]:
    kw = _journal_kw(tool.judge, journal) if journal else {}
    got = asyncio.run(tool.judge(store, gw, tool.other_members(store), **kw))
    return tool.hold_back(got, tool.known_names(store))


def _same(tool: Any, got: dict, whole: dict) -> None:
    assert [(r["ref"], r["page"], r["verdict"], r["answered"]) for r in got["rows"]] == \
        [(r["ref"], r["page"], r["verdict"], r["answered"]) for r in whole["rows"]]
    assert got["calls"] == whole["calls"]
    assert tool.report(got)[1:] == tool.report(whole)[1:], "counts or examples differ"
    assert tool.drops(got) == tool.drops(whole), "the plan differs"


def test_936_a_stopped_judgement_resumes_from_its_journal(tmp_path) -> None:
    tool = _tool()
    with Store.open(tmp_path / "journal936.db") as store:
        work, espresso = _seed(store)
        whole = _dry(store, tool, StoppingGateway(_model(work, espresso)))
        assert sorted(r["verdict"] for r in whole["rows"]) == ["elsewhere", "kept", "nowhere"]

        journal = tmp_path / "judge936.jsonl"
        with pytest.raises(Stop):
            _dry(store, tool, StoppingGateway(_model(work, espresso), after=1), journal)
        assert len(_lines(journal)) == 1, "the first verdict was not written as it was made"

        gw = StoppingGateway(_model(work, espresso))
        got = _dry(store, tool, gw, journal)
        assert len(gw.requests) == 2, "the restart judged again what the journal held"
        _same(tool, got, whole)
        assert len(_lines(journal)) == 3


def test_936_a_journal_line_for_a_member_no_longer_held_is_ignored(tmp_path) -> None:
    tool = _tool()
    with Store.open(tmp_path / "ghost936.db") as store:
        work, espresso = _seed(store)
        whole = _dry(store, tool, StoppingGateway(_model(work, espresso)))
        journal = tmp_path / "ghost936.jsonl"
        ghost = {"key": f"t999999@{work['id']}", "verdict": "nowhere", "answered": {},
                 "calls": 1, "ms": [1.0]}
        journal.write_text(json.dumps(ghost) + "\n", encoding="utf-8")
        gw = StoppingGateway(_model(work, espresso))
        got = _dry(store, tool, gw, journal)
        assert len(gw.requests) == 3
        _same(tool, got, whole)
        assert len(_lines(journal)) == 4, "the verdicts made were not journaled"
