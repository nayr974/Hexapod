"""BRIEF 970 (personality.md 5.3): "the name" IS Runa, a repeated line is not
a return, and how near one taste's occasions are.

(1) A named pair is joined by the join tool's own pointer (one pointer, one
`taste.joined` row, rows already joined into it follow it; un-join restores),
and 947b's rebuild counts an exchange ONCE for a joined taste.
(2) An occasion whose robot line is 968's same words as an EARLIER occasion's
of the same taste is kept and marked `repeat_of`, in the rebuild and the
live miner, and moves no depth.
(3) The nearness list: read-only, embedded text stated, sorted by the lowest
pair cosine.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import taste, taste_join

ROOT = Path(__file__).resolve().parents[2]
SESSION = MindConfig().session_id
NOW = time.time()
DAY = 86400.0
RUNA, THE_NAME, THAT_NAME = "concept::runa", "concept::the name", "concept::that name"
#: The marks as an occasion stores them (`taste.SAME_EXCHANGE_OF`, `REPEAT_OF`, `LINE`).
SAME_EXCHANGE_OF, REPEAT_OF, LINE = "same_exchange_of", "repeat_of", "line"
#: t61548 and t61628 (12-11 04:00Z and 06:49Z): the same sentence, word for word.
SAME = ("No, they don't -- a notetaker and a shopping agent aren't competition for an "
        "owl, they're just noise on the same letters. The name's still the one I'd want.")


def load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def turn(store, role: str, text: str, *, at: float, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def verdict(store, turn_id: int, target: str) -> None:
    from mind.common import append_ledger

    append_ledger(store, "taste", {
        "event": "verdict_shadow", "id": turn_id, "target": target, "polarity": 1,
        "minted": True, "concept": True, "ts": NOW}, writer="mind.taste")


def rows(**extra) -> dict:
    return {RUNA: {"label": "Runa", "charge": 0.7, "conf": 0.9, "src": "verdict"},
            THE_NAME: {"label": "the name", "charge": 0.7, "conf": 0.9, "src": "verdict"},
            THAT_NAME: {"label": "that name", "charge": 0.7, "conf": 0.9, "src": "verdict",
                        "joined_into": THE_NAME}, **extra}


def rebuilt_of(db: Path) -> dict:
    mod = load("catch_up_947b_depth")
    with Store.open_read_only(db) as store:
        time_of, exchange_of = mod.turn_reader(store, SESSION)
        lines = {"line_of": mod.line_reader(store)} if hasattr(mod, "line_reader") else {}
        return mod.rebuild(taste.load(store)["targets"], mod.verdict_rows(store),
                           time_of=time_of, exchange_of=exchange_of, **lines)


def counted(o: dict) -> bool:
    return not (o.get(SAME_EXCHANGE_OF) or o.get(REPEAT_OF))


# ------------------------------------------------------------ (1) the name is Runa

def runa_store(db: Path, *, joined: bool) -> dict:
    """t61539's exchange holds a Runa line AND a "the name" line; a later
    exchange a "that name" line (joined into "the name")."""
    with Store.open(db) as store:
        state = taste.empty_state()
        state["targets"] = rows()
        if joined:
            state["targets"][THE_NAME] = {**state["targets"][THE_NAME],
                                          "joined_into": RUNA}
        taste.save(store, state)
        at = NOW - 2 * DAY
        first = turn(store, "user", "Are those apps competition for Runa?", at=at)
        verdict(store, turn(store, "assistant", "Runa is a name I keep liking.",
                            at=at + 5), "Runa")
        verdict(store, turn(store, "assistant", "The name is still the one I want.",
                            at=at + 9), "the name")
        later = NOW - DAY
        turn(store, "user", "Still on the name?", at=later)
        verdict(store, turn(store, "assistant", "I kept going back to that name I liked.",
                            at=later + 5), "that name")
    return {"exchange": first}


def test_a_joined_taste_counts_a_shared_exchange_once(tmp_path):
    db = tmp_path / "runa.db"
    seeded = runa_store(db, joined=True)
    got = rebuilt_of(db)
    assert got["totals"]["occasions"] == 2          # one exchange, once; one later
    marked = got["occasions"][THE_NAME][0]
    assert marked["exchange"] == seeded["exchange"]
    assert marked.get(SAME_EXCHANGE_OF) == RUNA   # kept and marked, not dropped
    mod = load("catch_up_947b_depth")
    with Store.open_read_only(db) as store:
        after = mod.depth_state(taste.load(store), got, now=NOW)
    #: the survivor's replay holds both exchanges, "that name"'s through its
    #: pointer to "the name" (which points at Runa)
    assert taste.depth_view(after["targets"][RUNA])["occasion_count"] == 2
    held = {h["key"]: h for h in mod.held_view(after, now=NOW)}
    assert THE_NAME not in held and THAT_NAME not in held


def test_the_named_pair_joins_one_pointer_and_its_followers_follow(tmp_path):
    db = tmp_path / "pair.db"
    runa_store(db, joined=False)
    mod = load("catch_up_947a_joins")
    got = mod.apply_named(str(db), label="the name", into_label="Runa", expect=1,
                          now=NOW, active=lambda: "inactive")
    assert (got["key"], got["into"]) == (THE_NAME, RUNA)
    assert got["follow"] == [THAT_NAME]
    with Store.open_read_only(db) as store:
        targets = taste.load(store)["targets"]
        joined = [r["json"] for r in store.query("ledger", where={"source": "taste"},
                                                 limit=1000)
                  if r["json"].get("event") == taste_join.EV_JOINED]
    assert taste_join.pointers(targets) == sorted([(THAT_NAME, THE_NAME), (THE_NAME, RUNA)])
    assert taste.survivor(targets, THAT_NAME) == RUNA
    assert targets[THE_NAME]["label"] == "the name"            # old wording kept
    assert [(j["key"], j["into"]) for j in joined] == [(THE_NAME, RUNA)]
    with Store.open(db) as store:
        taste_join.unjoin(store, THE_NAME, now=NOW)
        back = taste.load(store)["targets"]
    assert back == {**targets, THE_NAME: {k: v for k, v in targets[THE_NAME].items()
                                          if k != "joined_into"}}


@pytest.mark.parametrize("expect,word,label", [(1, "active", "the name"),
                                              (2, "inactive", "the name"),
                                              (1, "inactive", "no such taste")])
def test_the_named_pair_is_refused_and_writes_nothing(tmp_path, expect, word, label):
    db = tmp_path / "refused.db"
    runa_store(db, joined=False)
    before = db.read_bytes()
    mod = load("catch_up_947a_joins")
    with pytest.raises(SystemExit, match="refused"):
        mod.apply_named(str(db), label=label, into_label="Runa", expect=expect, now=NOW,
                        active=lambda: word)
    assert db.read_bytes() == before


# ------------------------------------------------------------ (2) a repeat is no return

def test_a_repeated_line_is_kept_marked_and_not_counted_in_the_rebuild(tmp_path):
    db = tmp_path / "repeat.db"
    with Store.open(db) as store:
        state = taste.empty_state()
        state["targets"] = {THE_NAME: {"label": "the name", "charge": 0.7, "conf": 0.9,
                                       "src": "verdict"}}
        taste.save(store, state)
        ids = []
        for at in (NOW - 2 * DAY, NOW - 2 * DAY + 3 * 3600):      # 04:00Z, 06:49Z
            turn(store, "user", "Do the other apps called Runa matter?", at=at)
            ids.append(turn(store, "assistant", SAME, at=at + 5))
            verdict(store, ids[-1], "the name")
    got = rebuilt_of(db)
    assert got["totals"]["occasions"] == 1
    assert got["totals"]["repeats"] == 1
    first, again = got["occasions"][THE_NAME]
    assert counted(first) and not counted(again)
    assert again[REPEAT_OF]["turn"] == ids[0]
    mod = load("catch_up_947b_depth")
    with Store.open_read_only(db) as store:
        after = mod.depth_state(taste.load(store), got, now=NOW)
    assert len(after["targets"][THE_NAME][taste.OCCASIONS]) == 2   # nothing deleted
    assert taste.depth_view(after["targets"][THE_NAME])["occasion_count"] == 1


def says_the_name(text, candidates):
    return taste.Verdict(target="the name", polarity=1, sincere=True, kind="topic",
                         answer="likes")


def test_the_live_miner_marks_a_repeated_line_and_moves_no_depth(tmp_path):
    with Store.open(tmp_path / "miner.db") as store:
        turn(store, "user", "Do the other apps matter?", at=NOW - 2 * DAY)
        turn(store, "assistant", SAME, at=NOW - 2 * DAY + 5, voiced=True)
        taste.tick(store, NOW, session_id=SESSION, classify=says_the_name, limit=500)
        state = taste.load(store)
        taste.replay_all(state)
        state[taste.DEPTH_ON] = {"at": "t", "by": "test"}
        taste.save(store, state)
        turn(store, "user", "And now?", at=NOW - DAY)
        turn(store, "assistant", SAME.replace("--", ","), at=NOW - DAY + 5, voiced=True)
        taste.tick(store, NOW, session_id=SESSION, classify=says_the_name, limit=500)
        row = taste.load(store)["targets"][THE_NAME]
    first, again = row[taste.OCCASIONS]
    assert (again.get(REPEAT_OF) or {}).get("exchange") == first["exchange"]
    assert again[LINE] and counted(first)
    assert row[taste.DEPTH]["n"] == 1


def test_a_different_line_is_a_return():
    one = {"exchange": 1, "turns": [2], LINE: SAME}
    other = {"exchange": 9, "turns": [10],
             LINE: "I kept going back to that name I liked, Runa."}
    assert (taste.SAME_EXCHANGE_OF, taste.REPEAT_OF, taste.LINE) == (
        SAME_EXCHANGE_OF, REPEAT_OF, LINE)
    assert taste.mark_of([(THE_NAME, one)], THE_NAME, other) == {}
    #: one rule: the brain's same_line reads mind.common's words half
    from brain.mind_loop import subconscious
    from mind.common import same_words

    mine = subconscious.Said(turn_id=1, line="", mine=True, words=SAME, side="mine",
                             who="me")
    again = subconscious.Said(turn_id=2, line="", mine=True, words=SAME, side="mine",
                              who="me")
    assert subconscious.same_line(mine, again) == same_words(SAME, SAME) is True


# ------------------------------------------------------------ (3) the nearness list

def test_the_nearness_list_embeds_his_line_and_the_robot_s_and_sorts_by_the_lowest(
        tmp_path):
    db = tmp_path / "near.db"
    with Store.open(db) as store:
        state = taste.empty_state()
        state["targets"] = {"concept::the whole thing": {
            "label": "the whole thing", "charge": -0.7, "conf": 0.9, "src": "verdict"}}
        taste.save(store, state)
        for n, (his, mine) in enumerate([("Akira again?", "I hate the whole thing."),
                                         ("Quit it?", "Fine. Then it sits. I'll quit on it."),
                                         ("Samsung health?", "The whole thing is grim.")]):
            at = NOW - (5 - n) * DAY
            turn(store, "user", his, at=at)
            verdict(store, turn(store, "assistant", mine, at=at + 5), "the whole thing")
    before = db.read_bytes()
    mod = load("taste_one_thing_970")
    with Store.open_read_only(db) as store:
        got = mod.export(store, session_id=SESSION, now=NOW)
    assert db.read_bytes() == before                        # read-only
    (whole,) = got["tastes"]
    assert [o["his"] for o in whole["occasions"]] == ["Akira again?", "Quit it?",
                                                      "Samsung health?"]
    assert mod.exchange_text(whole["occasions"][1]) == \
        "Quit it?\nFine. Then it sits. I'll quit on it."
    assert mod.exchange_text({"his": "", "mine": "alone"}) == "alone"
    json.dumps(got)                                         # it streams as JSON

    vec = {"Akira": [1.0, 0.0], "Quit": [0.0, 1.0], "Samsung": [1.0, 0.0]}

    def encode(texts):
        return [vec[t.split()[0].rstrip("?")] for t in texts]

    near = {"label": "near", "K": 0.5,
            "occasions": [{"his": "Akira", "mine": "x"}, {"his": "Samsung", "mine": "y"}]}
    rows_ = mod.nearness([near, {**whole, "K": 0.296}], encode)
    assert [r["label"] for r in rows_] == ["the whole thing", "near"]
    assert rows_[0]["occasions"] == 3 and rows_[0]["lowest"] == 0.0
    assert rows_[0]["median"] == 0.0 and rows_[1]["lowest"] == 1.0
    assert "the whole thing\t3\t0.000\t0.000\t0.296" in mod.render(rows_)
