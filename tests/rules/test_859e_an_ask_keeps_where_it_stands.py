"""BRIEF 859e (personality.md 4, the ask paragraph; audit 4.2): an ask carries
ONE standing note, where its thinking stands.

t55029 has held about fifty distinct notes against a window of twelve, so
every pass built on the last hour only and its first findings were out of its
sight. Now the item holds one standing text beside his words and outside the
twelve: every pass is shown it after his words, and the console card, the
agenda item and the warm route read it as the ask's state. A pass on an ask
whose window has lost a note since the text was last written (a fact on the
item) is asked, in the same call and the same REFLECT form, to restate it;
the reply replaces it and the old text stays in the ledger (`asked.standing`).
Other passes leave it alone; an empty or intent-only reply (859c's slip rule)
leaves it. No count and no interval decides it.

The pass runs through the inner life's own mull (`InnerLife.mull`) on a Tier
A drive double (859c's harness); no engine is reached.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import cas_update

from mind import asked
from tests.rules.test_859c_an_ask_spends_what_caused_it_and_waits_out_a_dead_engine import (
    THINKS,
    Drive,
    Launcher,
    ledger_events,
    sent,
)

NOW = 1_796_608_536.103
OLD = ("Enya-B leads, because he corrected the transcript to say it; Rune is out, "
       "it is his music software.")
NEW = ("Enya-B still leads because he said it and corrected it himself; Nix stays live "
       "as the short one. Perch and the shelf test are ruled out. I lean to Enya-B.")
RESTATES = f"REFLECT STANDING: {NEW}\nREFLECT Nix is short.\nTHOUGHT Enya-B it is."
INTENT_ONLY = "I'll go back over everything I have on the name before I say where it stands."
HIS = "Could be EB."
RESTATE_ASK = "write one line REFLECT STANDING:"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-859e.db") as handle:
        yield handle


def seed(store: Any, *, notes: int, standing: str = "", lost: bool = False,
         state: str = asked.OPEN) -> dict[str, Any]:
    """The name ask as it stands on the row: its notes, his words, its
    standing text and whether a note has left the twelve since."""
    _, item = asked.ask(store, what="I was wondering if you might think about it.",
                        turn=55029, now=NOW - 7200.0, by=asked.BY_BACKSTOP,
                        subject="a new name for itself")

    def op(rows: dict[str, Any]) -> None:
        it = asked.find(rows, item["id"])
        for k in range(notes):
            asked._note(it, kind="reflect", text=f"Note {k} on the name: candidate {k * 7}.",
                        now=NOW - 7000.0 + k)
        asked.add_his(it, [{"turn": 55249, "at": NOW - 5000.0, "text": HIS}])
        if standing:
            #: BRIEF 968: with its list (969), so only a loss owes the restate.
            asked.write_standing(it, standing, now=NOW - 4000.0, candidates=[])
        if lost:
            it[asked.LOST_SINCE] = True
        it["state"] = state
        if state == asked.HAS:
            it["came_to"] = {"at": NOW - 100.0, "text": "Enya-B.", "ran_out": False}

    cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
    return asked.by_key(store, asked.key_of(item))


def pass_on(store: Any, item: dict[str, Any], *replies: str,
            at: float = NOW) -> tuple[Drive, dict[str, Any]]:
    drive = Drive(*replies)
    launcher = Launcher(store, drive, at)
    asyncio.run(launcher.mull(at, [f"{asked.WANT_PREFIX}{item['id']}"]))
    return drive, asked.by_key(store, asked.key_of(item))


def test_a_pass_with_nothing_lost_since_the_standing_text_is_not_asked_and_leaves_it(store):
    item = seed(store, notes=5, standing=OLD)
    assert not asked.standing_owed(item)
    drive, got = pass_on(store, item, RESTATES)
    prompt = sent(drive.requests[0])
    assert RESTATE_ASK not in prompt, "nothing lost: no restate ask"
    assert OLD in prompt
    assert got[asked.STANDING_TEXT] == OLD, "other passes leave it alone"
    assert ledger_events(store, asked.EV_STANDING) == []
    assert not any(n["text"].startswith("STANDING") for n in got["notes"])


def test_a_note_has_left_the_twelve_the_restate_is_asked_and_the_reply_replaces_it(store):
    item = seed(store, notes=asked.NOTES_KEPT, standing=OLD)
    assert not asked.standing_owed(item)
    #: one more kept note pushes the oldest out of the twelve
    assert asked.on_line(store, asked.key_of(item), kind="DETAIL", text="Enya is an artist "
                         "in his library.", source="roon", now=NOW - 60.0)
    item = asked.by_key(store, asked.key_of(item))
    assert asked.standing_owed(item), "a note left the window since the text was written"
    drive, got = pass_on(store, item, RESTATES)
    prompt = sent(drive.requests[0])
    assert RESTATE_ASK in prompt
    assert "the candidates still live, with the reason for each" in prompt
    assert got[asked.STANDING_TEXT] == NEW
    [row] = ledger_events(store, asked.EV_STANDING)
    assert row["old"] == OLD and row["text"] == NEW and row["id"] == item["id"]
    assert not any(n["text"].startswith("STANDING") for n in got["notes"]), \
        "the restatement is never a kept note"


@pytest.mark.parametrize("reply", ["", INTENT_ONLY,
                                   "REFLECT STANDING:\nREFLECT Nix is short."],
                         ids=["empty", "intent-only", "empty-standing-line"])
def test_an_empty_or_intent_only_reply_leaves_the_old_standing_text(store, reply):
    item = seed(store, notes=asked.NOTES_KEPT, standing=OLD, lost=True)
    drive, got = pass_on(store, item, reply)
    assert RESTATE_ASK in sent(drive.requests[0])
    assert got[asked.STANDING_TEXT] == OLD
    assert asked.standing_owed(got), "still owed: the next pass is asked again"
    assert ledger_events(store, asked.EV_STANDING) == []


def test_the_standing_text_reaches_the_next_pass_after_his_words_and_the_console_card(store):
    item = seed(store, notes=asked.NOTES_KEPT, standing=OLD, lost=True)
    pass_on(store, item, RESTATES)
    drive, got = pass_on(store, item, THINKS, at=NOW + 7200.0)
    prompt = sent(drive.requests[0])
    assert NEW in prompt and OLD not in prompt
    assert prompt.index(HIS) < prompt.index(NEW), "shown after his words"
    from brain.console import domain_views

    [row] = domain_views.mind_domain(store, "asked", now=NOW + 7300.0)["items"]
    assert NEW in row["text"]
    assert NEW in asked.state_line(got)


def test_the_agenda_item_carries_the_standing_text(store):
    item = seed(store, notes=3, standing=OLD, state=asked.HAS)
    made = asked.item_for(item)
    assert made is not None and OLD in made.why


def test_joining_a_twin_keeps_the_held_asks_standing_text(store):
    item = seed(store, notes=3, standing=OLD)
    how, joined = asked.ask(store, what="Well, let's keep thinking it over. There's some "
                            "good options.", turn=55255, now=NOW, by=asked.BY_BACKSTOP)
    assert how in ("joined", "reopened") and joined["id"] == item["id"]
    assert asked.by_key(store, asked.key_of(item))[asked.STANDING_TEXT] == OLD
    #: and a twin merged in after both were kept
    state = asked.copy_state(store)
    twin = {**{k: v for k, v in item.items() if k not in (asked.STANDING_TEXT,)},
            "id": "t55084", "turns": [55084], "notes": [], asked.HIS: []}
    state[asked.ITEMS].append(twin)
    assert asked.merge_plan(state, "t55084", item["id"], now=NOW) is not None
    assert asked.find(state, item["id"])[asked.STANDING_TEXT] == OLD


# ---------------------------------------------------------------- the catch-up


def tool():
    path = Path(__file__).resolve().parents[2] / "tools/catch_up_859e_standing.py"
    spec = importlib.util.spec_from_file_location("catch_up_859e", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_drafts_from_every_note_held_then_applies_only_with_the_brain_down(
        store, tmp_path, monkeypatch):
    item = seed(store, notes=asked.NOTES_KEPT, standing="")
    #: the notes a merge named as leaving the twelve, in the ledger
    left = [{"why": "older", "at": NOW - 9000.0 + k, "run_id": "r1",
             "text": f"Early finding {k}: Perch was first."} for k in range(3)]
    left.append({"why": "repeat", "at": NOW - 8000.0, "run_id": "r1",
                 "text": "A repeat of a kept one."})
    asked._ledger(store, {"event": asked.EV_MERGED, "id": "t55084", "into": item["id"],
                          "by": "catch_up_859d", "turns": [], "notes_taken": 0,
                          "his_added": 0, "reopened": False, "left": left})
    mod = tool()
    db = str(tmp_path / "hexapod-859e.db")
    seen: list[str] = []

    def call(system: str, user: str) -> str:
        seen.append(user)
        return f"REFLECT STANDING: {NEW}"

    out = str(tmp_path / "draft.json")
    got = mod.draft(db, item["id"], out, url="", model="tier-a", call=call)
    assert got["notes"] == 3 + asked.NOTES_KEPT and got["his"] == 1
    assert got["standing"] == NEW and got["session_id"] != "reachy"
    [user] = seen
    assert user.index("Early finding 0") < user.index("Note 0 on the name")
    assert "A repeat of a kept one" not in user and HIS in user
    assert json.loads(Path(out).read_text())["standing"] == NEW
    assert asked.by_key(store, asked.key_of(item)).get(asked.STANDING_TEXT) is None, \
        "the draft writes nothing to the store"

    monkeypatch.setattr(mod, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        mod.apply(db, out, now=NOW)
    assert ledger_events(store, asked.EV_STANDING) == []
    monkeypatch.setattr(mod, "brain_active", lambda: "inactive")
    mod.apply(db, out, now=NOW)
    assert asked.by_key(store, asked.key_of(item))[asked.STANDING_TEXT] == NEW
    [row] = ledger_events(store, asked.EV_STANDING)
    assert row["by"] == "catch_up_859e" and row["old"] == "" and row["text"] == NEW
