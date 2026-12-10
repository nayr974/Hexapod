"""BRIEF 922 (data): the stray pages set back to candidates, by rows.

`tools/catch_up_922_stray_pages.py` on a synthesized store: a dry run says
what it would write and writes nothing; an apply sets the page back (its
entry held and faded, one `page.candidate` row naming its first read, every
member unfiled, its page-born question withdrawn, nothing deleted); a second
dry run has nothing to do. The write is refused while the brain is active.
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from brain.store import Store

from mind import curiosity, interests, page_cards, pages
from tests.rules import pages_harness as H

ROOT = pathlib.Path(__file__).resolve().parents[2]
PID = "against-the-day-novel"


def _tool():
    path = ROOT / "tools/catch_up_922_stray_pages.py"
    spec = importlib.util.spec_from_file_location("catch_up_922_stray_pages", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed(db: pathlib.Path) -> dict:
    with Store.open(db) as store:
        at = H.wall(store)
        state = interests.load(store)
        interests.touch(state, "Against the Day novel", source=interests.SOURCE_FILED,
                        ref="tool_calls:1", now=at, ident=PID)
        interests.save(store, state, now=at)
        hits = ("Web search results for 'heat pumps'.\n"
                "- Against the Day [https://www.alpha.example.com/a]: a novel.")
        rid = store.append("tool_calls", {"run_id": "r-1", "name": "web_search",
                                          "arguments": {"query": "heat pumps"},
                                          "result": {"ok": True, "text": hits}},
                           writer="brain.turn")
        page = pages.empty_page(PID, name="Against the Day novel")
        read_ref = f"{pages.READ_PREFIX}{rid}"
        assert pages.file(store, page, read_ref, kind=pages.K_READ, via=pages.VIA_MATCHED,
                          standing=pages.FOUND, now=at, text="I searched for heat pumps",
                          hosts=["alpha.example.com"])
        made = curiosity.add(store, "About Against the Day: who wrote it?", now=at,
                             resolve_via="lookup", origin=page_cards.ASK_ORIGIN)
        key = str(made["key"])
        assert pages.file(store, page, key, kind=pages.K_CURIOSITY, via=pages.VIA_KEY,
                          standing=pages.THOUGHT, now=at, dirty=False)
        assert pages.file(store, page, "mind.goals.finding:g1#1", kind=pages.K_FINDING,
                          via=pages.VIA_KEY, standing=pages.FOUND, now=at,
                          text="Pynchon wrote it.")
        page["asks"] = {"l1": {"key": key, "route": "lookup", "status": "open"}}
        pages.save_page(store, page, now=at)
        return {"read": read_ref, "key": key}


def _ledger_count(db) -> int:
    with Store.open_read_only(db) as store:
        return len(list(store.query("ledger", where={})))


def test_dry_run_apply_then_nothing_to_do(tmp_path, monkeypatch) -> None:
    db = tmp_path / "922.db"
    seeded = _seed(db)
    tool = _tool()
    before = _ledger_count(db)
    dry = tool.run(str(db), apply=False, now=0.0)
    assert dry["to_do"] == 1, dry
    mine = next(p for p in dry["pages"] if p["id"] == PID)
    assert mine["first_read"] == seeded["read"] and mine["withdraw"] == [seeded["key"]]
    assert len(mine["unfile"]) == 3 and mine["findings_kept"] == 1
    assert {p["state"] for p in dry["pages"] if p["id"] != PID} == {"absent"}
    assert _ledger_count(db) == before, "a dry run wrote"

    monkeypatch.setattr(tool, "brain_active", lambda: "inactive")
    with Store.open(db) as store:
        now = H.wall(store)
    got = tool.run(str(db), apply=True, now=now)
    assert got["wrote"]["entries_held"] == 1, got
    with Store.open_read_only(db) as store:
        entry = interests.by_id(interests.load(store), PID)
        assert entry[interests.HELD_FIELD] and entry["status"] == interests.FADED
        assert PID in pages.forgotten_ids(store)
        page = pages.load_page(store, PID)
        assert page["candidate"] is True and pages.members(page) == []
        cand = pages.candidate_for(store, entry_id=PID)
        assert cand["ref"] == seeded["read"] and cand["query"] == "heat pumps"
        row = store.get("state", seeded["key"])["json"]
        assert row["retracted_by"] is not None and row["status"] != "open"
        why = {r["ref"]: r["why"] for r in H.events(store, pages.EV_UNFILED)}
        assert why["mind.goals.finding:g1#1"] == pages.WHY_SET_BACK
    assert _ledger_count(db) > before

    after = _ledger_count(db)
    again = tool.run(str(db), apply=False, now=now)
    assert again["to_do"] == 0, again
    assert tool.run(str(db), apply=True, now=now)["wrote"] == {"pages": {},
                                                                "entries_held": 0}
    assert _ledger_count(db) == after, "a second run wrote"


def test_the_write_is_refused_while_the_brain_is_active(tmp_path, monkeypatch) -> None:
    db = tmp_path / "922.db"
    _seed(db)
    tool = _tool()
    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(db), apply=True, now=0.0)
