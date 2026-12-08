"""BRIEF 888's catch-up: t55029's candidate list, seeded from its notes and the
talk since it was asked (`tools/catch_up_888_ask_candidates.py`).

The live shape (gx10-1 store, read mode=ro, 12-07/08): his ask (55029), its
notes naming Runa and Rune ("Rune is dead"), Enya-B put to him (55253/55254),
Rune offered (55963) and scrapped on his word (55964, "I think that will get
confused with Roon"; 55965 "Scrap Rune."), and his "We could just call you
Owlbot." (56314). The rows are built here through the store's own append; the
Tier B client is a double that answers by the exchange it is shown, as the
live call would; no model is called.
"""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import write_state

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "reachy"
NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
HIS_WORDS = [
    (55223, "I think that's cute, but energy doesn't really sound like a name."),
    (55227, "Let's think on that a bit more. I like the concept of it, but calling you "
            "energy just doesn't sound like a name."),
]
NOTES = [
    "Rune is ruled out: he calls the music system Rune.",
    "The name I keep coming back to is Runa, Old Norse for rune and secret lore.",
    "Enya-B was his own suggestion, and it is still live.",
]
STANDING = "Runa stays first; Rowan the genuine second. Rune itself is now dead."
ENYA = "I meant to say Enya-B"
ROON = "I think that will get confused with Roon"
OWL = "We could just call you Owlbot."
RAIN = "Is it going to rain tomorrow?"


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "catch-up-888.db"
    with Store.open(path) as store:
        seed(store)
    return path


def turn(store: Any, role: str, text: str, run_id: str) -> int:
    row = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if role == "user":
        row["source"] = "voice"
    return int(store.append("turns", row, writer="test-888"))


def seed(store: Any) -> None:
    ask_turn = turn(store, "user", WHAT, "r-55029")
    turn(store, "assistant", "I'll think it over and come back to you.", "r-55029")
    _, item = asked.ask(store, what=WHAT, now=time.time(), session=SESSION, subject=NAME,
                        turn=ask_turn)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(item))
    now = time.time()
    held[asked.HIS] = [{"turn": t, "at": round(now, 3), "text": x} for t, x in HIS_WORDS]
    held["notes"] = [{"at": round(now, 3), "kind": "reflect", "text": n} for n in NOTES]
    held[asked.STANDING_TEXT] = STANDING
    held[asked.STANDING_AT] = round(now + 1, 3)
    held["state"] = asked.TOLD
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    #: Off the subject, and nothing on it in the talk before it.
    turn(store, "user", RAIN, "r-9")
    turn(store, "assistant", "Looks dry until the evening.", "r-9")
    turn(store, "user", ENYA, "r-55253")
    turn(store, "assistant", "Enya-B. That's a real name, not a nickname.", "r-55253")
    turn(store, "assistant", "I've been turning over the name thing, and I landed on Rune.",
         "r-55963")
    turn(store, "user", ROON, "r-55964")
    turn(store, "assistant", "Fair point, Roon's already in this house. Scrap Rune.",
         "r-55964")
    turn(store, "user", OWL, "r-56314")
    turn(store, "assistant", "Owlbot. That's the third name today and the first one that "
         "sounds like a threat.", "r-56314")


ANSWERS = {
    WHAT: [{"ask": 1, "name": "Runa", "word": "running", "by": "working"},
           #: Its own thinking calls Rune dead: not his word, never scrapped.
           {"ask": 1, "name": "Rune", "word": "scrapped", "by": "working"},
           {"ask": 1, "name": "Enya-B", "word": "running", "by": "working"},
           #: Not in its working, and a field word: neither is a candidate.
           {"ask": 1, "name": "Zephyr", "word": "running", "by": "working"},
           {"ask": 1, "name": "scrapped", "word": "scrapped", "by": "him"}],
    ENYA: [{"ask": 1, "name": "Enya-B", "word": "offered", "by": "robot"}],
    ROON: [{"ask": 1, "name": "Rune", "word": "scrapped", "by": "him"}],
    OWL: [{"ask": 1, "name": "Owlbot", "word": "running", "by": "him"}],
}


class TierB:
    """The live call's client, faked: it answers by the words he said."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        user = str(req.messages[-1]["content"])
        heard = user.split('The person said: "', 1)[1].split('"', 1)[0]
        return {"ask": ANSWERS.get(heard, [])}


def tool():
    path = Path(__file__).resolve().parents[2] / "tools/catch_up_888_ask_candidates.py"
    spec = importlib.util.spec_from_file_location("catch_up_888", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def snapshot(path: Path) -> tuple[Any, int, int]:
    with Store.open_read_only(path) as store:
        row = store.get("state", asked.STATE)
        return (json.dumps(row, sort_keys=True, default=str),
                len(store.query("turns", where={})), len(store.query("ledger", where={})))


def by_name(cands: list[dict[str, Any]], name: str) -> dict[str, Any]:
    (got,) = [c for c in cands if c["name"] == name]
    return got


def test_the_catch_up_seeds_t55029_from_its_notes_and_the_talk(db, tmp_path):
    mod = tool()
    before = snapshot(db)
    tier_b = TierB()
    out = tmp_path / "plan.json"
    got = mod.dry_run(str(db), _ask_id(db), str(out),
                      gw=mod.BenchGateway(tier_b))
    assert snapshot(db) == before, "the dry run wrote nothing"
    #: The same call the live path makes, under a bench session, one per
    #: exchange on the ask; the rain is not on it.
    assert [r.tags.get("consumer") for r in tier_b.requests] == ["curiosity_answer"] * 4
    assert {r.tags.get("session_id") for r in tier_b.requests} == {mod.BENCH_SESSION}
    assert all(r.tier == "b" for r in tier_b.requests)
    assert NOTES[0] in str(tier_b.requests[0].messages[-1]["content"]), "every note, once"
    assert RAIN not in json.dumps(got["placements"])
    with Store.open_read_only(db) as store:
        ids = {r["text"]: int(r["id"]) for r in store.query(
            "turns", where={"session_id": SESSION, "role": "user"})}
    cands = got["candidates"]
    rune = by_name(cands, "Rune")
    assert (rune["word"], rune["by"], rune["turn"]) == ("scrapped", "him", ids[ROON])
    enya = by_name(cands, "Enya-B")
    assert enya["word"] == "offered" and enya["offered_turn"] == ids[ENYA]
    owl = by_name(cands, "Owlbot")
    assert (owl["word"], owl["by"], owl["turn"]) == ("running", "him", ids[OWL])
    assert by_name(cands, "Runa")["word"] == "running"
    assert [c["name"] for c in cands].count("Rune") == 1
    assert not {"Zephyr", "scrapped"} & {c["name"] for c in cands}
    assert got["counts"]["placed"] == 4 and got["failed"] == 0

    #: --apply: refused with the brain up; the counts asserted; then rows.
    with pytest.raises(SystemExit, match="stop the brain"):
        mod.apply(str(db), str(out), active=lambda: "active")
    tampered = tmp_path / "tampered.json"
    bad = json.loads(out.read_text())
    bad["counts"]["candidates"] += 1
    tampered.write_text(json.dumps(bad))
    with pytest.raises(SystemExit, match="nothing written"):
        mod.apply(str(db), str(tampered), active=lambda: "inactive")
    assert snapshot(db) == before
    done = mod.apply(str(db), str(out), active=lambda: "inactive")
    assert done["candidates"] == got["counts"]["candidates"]
    with Store.open_read_only(db) as store:
        item = asked.find(asked.load(store), _ask_id(db))
        talk = [r for r in store.query("ledger", where={"source": asked.LEDGER_SOURCE})
                if r["json"].get("event") == asked.EV_TALK]
    held = {c["name"]: c for c in item[asked.CANDIDATES]}
    assert held["Rune"]["word"] == "scrapped" and held["Owlbot"]["by"] == "him"
    assert len(item["notes"]) == len(NOTES) and item[asked.STANDING_TEXT] == STANDING
    assert len(talk) == 4 and {r["json"]["by"] for r in talk} == {mod.BY}
    #: Nothing was written to the robot's session.
    assert snapshot(db)[1] == before[1]


def _ask_id(db: Path) -> str:
    with Store.open_read_only(db) as store:
        (item,) = asked.items(store)
    return str(item["id"])
