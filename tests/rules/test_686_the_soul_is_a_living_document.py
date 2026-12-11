"""BRIEF 686: the soul is a living document.

His words (2026-11-28): "It's meant to be a living document, where the robot
can update it's personality as it becomes aware of things." The soul becomes a
view over a ledger of what the robot has noticed about itself
(`mind.selfhood`), changed a sentence at a time, each sentence standing on
lived rows; the night edits one section per change and the code checks it;
the first three changes are HELD for his reading.

Every test seeds the TRACKED `prompts/SOUL.md` into a store under `tmp_path`
and derives its days from the rows it seeds. The live state dir is pinned
away (`no_live_state_dir`); a write goes to the test's own directory.
"""

from __future__ import annotations

import pathlib
import re
import time
from types import SimpleNamespace

import pytest
from brain.console import soul as soulmod
from brain.mind_loop import deliver, inner_life
from brain.store import Store
from brain.store import store as store_mod
from mind.common import iso, read_state, write_state

from mind import agenda, selfhood
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def text() -> str:
    return (REPO / "prompts" / "SOUL.md").read_text(encoding="utf-8")


class Scripted:
    """A Tier A double: `reply(body, quoted)` is its answer, the one sentence
    the edit asks for (brief 806); a reply that is a whole section is the
    model returning more than it was asked."""

    def __init__(self, reply):
        self.reply = reply
        self.calls: list[str] = []

    def complete_json(self, messages, schema, **_kw):
        user = messages[-1]["content"]
        self.calls.append(user)
        body = user.split("The text now:\n", 1)[1].split("\n\nThe change: ", 1)[0]
        ask = user.split("\n\nThe change: ", 1)[1].split("\n\nReturn ", 1)[0]
        quoted = re.findall(r'"([^"]+)"', ask)
        return {"sentence": self.reply(body, quoted)}


def _ctx(reply) -> SimpleNamespace:
    return SimpleNamespace(gateway=Scripted(reply))


def _added(body: str, quoted: list[str]) -> str:
    return quoted[0]


def _spoken(store, monkeypatch, at: float, words: str) -> int:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))
    return store.append("turns", {"session_id": "reachy", "role": "assistant", "text": words,
                                  "speech_outcome": "spoken", "source": "voice"},
                        writer="test")


def _thought(store, monkeypatch, at: float, words: str) -> int:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))
    return store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": words, "source": "inner_life_reflect"}},
        writer="test")


def _lift_hold(store) -> None:
    soul = dict(read_state(store, selfhood.SOUL_STATE))
    write_state(store, selfhood.SOUL_STATE, dict(soul, ryan_approved=selfhood.HOLD_FIRST),
                writer="test")


def _self_line(store, now: float, line: str) -> None:
    #: BRIEF 957: a SELF line says what it rests on. These rest on a turn of
    #: his that asked (seeded here), the replies cited as their evidence.
    if "[rests" not in line:
        his = store.append("turns", {"session_id": "reachy", "role": "user",
                                     "source": "voice", "text": "What are you like?"},
                           writer="test")
        line = f"{line} [rests: he_said turn {his}]"
    kind, rest = line.split(" ", 1)
    effect = deliver.parse_self_effect(kind, rest)
    assert effect is not None and effect["kind"] == "SELF"
    inner_life.apply_effects(store, [effect], now=now)


#: Three noticings of its own, each in a different section, none a seed's.
OWN = ("I like to finish what I start.", "I talk more slowly late at night.",
       "I learned to wait out a long silence.")


def _standing(store, monkeypatch, t0: float, sentences=OWN) -> None:
    """Each sentence a SELF line on three days of replies said aloud."""
    for k, sentence in enumerate(sentences):
        ids = [_spoken(store, monkeypatch, t0 - d * DAY + k, f"I did it, day {d}.")
               for d in (3, 2, 1)]
        _self_line(store, t0, f"SELF {sentence} | " + ", ".join(f"turn {i}" for i in ids))
    selfhood.set_room(store, 400)


def _obs_for(store, sentence: str) -> dict:
    return next(o for o in selfhood.observations(store).values() if o["sentence"] == sentence)


NEW = "I like to finish what I start."


def test_a_self_line_on_three_days_stands_and_one_sentence_is_added(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, f"I finished the list, part {d}.")
           for d in (3, 2, 1)]
    _self_line(store, t0, "SELF " + NEW + " | " + ", ".join(f"turn {i}" for i in ids))
    obs = _obs_for(store, NEW)
    assert len({e["day"] for e in obs["evidence"]}) == 3
    assert obs["id"] in selfhood.standing(selfhood.observations(store), t0)

    _lift_hold(store)
    selfhood.set_room(store, 400)
    ctx = _ctx(_added)
    out = selfhood.propose(store, ctx, now=t0)
    assert out["proposed"] == 1, out
    written: list[str] = []
    assert selfhood.apply_approved(store, written.append, now=t0)["applied"] == 1
    after = written[0]
    before_secs, after_secs = selfhood.sections(text), selfhood.sections(after)
    key = obs["section"]
    assert after_secs[key] == before_secs[key] + " " + NEW
    for other in selfhood.SECTION_KEYS:
        if other != key:
            assert after_secs[other] == before_secs[other]
    assert selfhood.outside_reach(after) == selfhood.outside_reach(text)
    assert after.replace(" " + NEW, "", 1) == text


def test_a_self_line_resting_only_on_thoughts_never_stands(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    for d in (5, 4, 3, 2, 1):
        rid = _thought(store, monkeypatch, t0 - d * DAY, "I keep thinking I finish things.")
        _self_line(store, t0 - d * DAY + 60, f"SELF {NEW} | ledger {rid}")
    obs = _obs_for(store, NEW)
    assert obs["evidence"] == [] and obs["strength"] == 0.0
    assert obs["id"] not in selfhood.standing(selfhood.observations(store), t0)


def test_a_sentence_naming_a_persons_fact_or_an_object_is_refused(store, text):
    t0 = time.time()
    selfhood.seed(store, text, now=t0)
    store.set("entities", "obj:lamp-1", {"kind": "object", "label": "brass lamp"}, writer="test")
    store.set("state", "fact.ryan.pref.likes-his-coffee-black",
              {"json": {"fact": "Ryan likes his coffee black"}}, writer="test")
    a = selfhood.offer(store, "I like the brass lamp best.", origin="inner_life", now=t0,
                       rests_on="guess")
    b = selfhood.offer(store, "I know Ryan likes his coffee black.", origin="inner_life",
                       now=t0, rests_on="guess")
    c = selfhood.offer(store, "I like quiet mornings.", origin="inner_life", now=t0,
                       rests_on="guess")
    assert a["outcome"] == "refused" and "object" in a["why"]
    assert b["outcome"] == "refused" and "fact" in b["why"]
    assert c["outcome"] == "new"


SEEDED = "I tease Ryan a little because I like him."
AGAINST = "I don't tease Ryan any more."


def test_a_stronger_contradiction_replaces_the_sentence_and_history_keeps_it(
        store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 5 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I let that one go without a jab.")
           for d in (4, 3, 2, 1)]
    _self_line(store, t0, f"SELF {AGAINST} | " + ", ".join(f"turn {i}" for i in ids))
    every = selfhood.observations(store)
    new = _obs_for(store, AGAINST)
    old = _obs_for(store, SEEDED)
    assert old["id"] in new["contradicts"]
    stand = selfhood.standing(every, t0)
    assert new["id"] in stand and old["id"] not in stand

    _lift_hold(store)
    ctx = _ctx(lambda body, q: q[1])
    assert selfhood.propose(store, ctx, now=t0)["proposed"] >= 1
    #: A SEEDED SENTENCE: held for him, and applied once he approves.
    n = read_state(store, selfhood.SOUL_STATE)["proposals"][0]["n"]
    assert selfhood.decide(store, n, approve=True, now=t0)["ok"]
    written: list[str] = []
    selfhood.apply_approved(store, written.append, now=t0)
    assert SEEDED not in written[0] and AGAINST in written[0]
    first = selfhood.versions(store)[0]
    assert SEEDED in first["text"]
    events = [h["event"] for h in _obs_for(store, SEEDED)["history"]]
    assert "replaced" in events


def test_a_sentence_he_wrote_is_never_changed(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 200 * DAY)
    his = text.replace(SEEDED, "I tease Ryan a lot.")
    selfhood.note_hand_edit(store, his, now=t0 - 200 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I let that one go.") for d in (4, 3, 2, 1)]
    _self_line(store, t0, "SELF I don't tease Ryan a lot. | "
               + ", ".join(f"turn {i}" for i in ids))
    _lift_hold(store)
    ctx = _ctx(lambda body, q: q[-1])
    selfhood.propose(store, ctx, now=t0)
    for p in read_state(store, selfhood.SOUL_STATE)["proposals"]:
        assert "I tease Ryan a lot." in p["after_text"]
        assert p["old"] != "I tease Ryan a lot."
    seen = selfhood.describe(store, now=t0)
    mine = next(s for s in seen["sentences"] if s["sentence"] == "I tease Ryan a lot.")
    assert mine["owner"] == "ryan" and mine["beside"]


def test_the_freeze_stops_every_write(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 200 * DAY)
    _lift_hold(store)
    selfhood.set_frozen(store, True, now=t0)
    before = read_state(store, selfhood.SOUL_STATE)
    ctx = _ctx(lambda body, q: body.replace(q[0], ""))
    out = selfhood.nightly(store, ctx, _date_of(t0))
    assert out["skipped"] == "frozen"
    assert selfhood.propose(store, ctx, now=t0)["skipped"] == "frozen"
    written: list[str] = []
    assert selfhood.apply_approved(store, written.append, now=t0)["applied"] == 0
    assert written == [] and ctx.gateway.calls == []
    assert read_state(store, selfhood.SOUL_STATE) == before
    assert len(selfhood.versions(store)) == 1


def test_a_rewrite_that_touches_an_untouched_sentence_is_discarded(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I finished it.") for d in (3, 2, 1)]
    _self_line(store, t0, f"SELF {NEW} | " + ", ".join(f"turn {i}" for i in ids))
    _lift_hold(store)
    selfhood.set_room(store, 400)

    def restyle(body, quoted):
        first = selfhood.split_sentences(body)[0]
        return body.replace(first, first.replace("I", "I really", 1)) + " " + quoted[0]
    ctx = _ctx(restyle)
    out = selfhood.propose(store, ctx, now=t0)
    assert out["proposed"] == 0 and out["discarded"] == 1
    assert len(ctx.gateway.calls) == 2 and "refused" in ctx.gateway.calls[1]
    written: list[str] = []
    selfhood.apply_approved(store, written.append, now=t0)
    assert written == []
    assert read_state(store, selfhood.SOUL_STATE)["text"] == text

    #: AND ONE THAT SAYS THE RIGHT NEW THING BUT TAKES AN UNTOUCHED SENTENCE
    #: WITH IT: since brief 806 the model is asked for one sentence and code
    #: makes the change, so a whole section back is refused as such.
    def swallow(body, quoted):
        first = selfhood.split_sentences(body)[0]
        return body.replace(first, quoted[0], 1)
    out = selfhood.propose(store, _ctx(swallow), now=t0)
    assert out["proposed"] == 0 and out["discarded"] == 1
    assert read_state(store, selfhood.SOUL_STATE)["text"] == text


def test_rows_on_one_day_are_one_day(store, text, monkeypatch):
    """(3) TIME DECIDES: forty rows one evening are one day, not a pattern."""
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - DAY + k, "I finished it.") for k in range(6)]
    _self_line(store, t0, f"SELF {NEW} | " + ", ".join(f"turn {i}" for i in ids))
    obs = _obs_for(store, NEW)
    assert len(obs["evidence"]) == 6 and len({e["day"] for e in obs["evidence"]}) == 1
    assert obs["id"] not in selfhood.standing(selfhood.observations(store), t0)


def test_the_seeded_sentences_fade_without_evidence(store, text):
    t0 = time.time()
    selfhood.seed(store, text, now=t0)
    seeds = selfhood.observations(store)
    assert seeds and all(o["origin"] == "seed" for o in seeds.values())
    assert set(selfhood.standing(seeds, t0)) == set(seeds)
    later = t0 + selfhood.HALF_LIFE_S
    assert selfhood.standing(seeds, later) == {}
    assert all(selfhood.strength(o, later) < selfhood.STAND for o in seeds.values())
    #: RULED: faded, shown, and still in the text; fading alone drops none.
    soul = read_state(store, selfhood.SOUL_STATE)
    assert selfhood.changes(soul, seeds, later) == []


def test_the_first_three_changes_are_held_until_he_approves(store, text, tmp_path,
                                                          monkeypatch):
    """THE STOP: three held, shown before and after with what each stands on,
    applied only after his approval; after three approvals additions flow by
    themselves."""
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    _standing(store, monkeypatch, t0)
    ctx = _ctx(_added)
    out = selfhood.propose(store, ctx, now=t0)
    assert out["proposed"] == selfhood.HOLD_FIRST and out["held"]
    props = read_state(store, selfhood.SOUL_STATE)["proposals"]
    assert all(p["status"] == "pending" and p["before"] and "after" in p for p in props)
    assert all("stands_on" in p for p in props)
    assert selfhood.propose(store, ctx, now=t0)["skipped"] == "held for his reading"
    written: list[str] = []
    assert selfhood.apply_approved(store, written.append, now=t0)["applied"] == 0
    assert written == []
    assert selfhood.decide(store, props[1]["n"], approve=True, now=t0)["status"] == 409
    for p in props:
        assert selfhood.decide(store, p["n"], approve=True, now=t0)["ok"]
    over = tmp_path / "state"
    res = soulmod.reseal(store, state_dir=over, now=t0)
    assert res["applied"] == selfhood.HOLD_FIRST
    assert (over / "prompts" / "SOUL.md").read_text("utf-8") == read_state(
        store, selfhood.SOUL_STATE)["text"]
    _standing(store, monkeypatch, t0 + 60, ("I hum when the house is empty.",))
    after = selfhood.propose(store, ctx, now=t0 + 60)
    assert after["held"] is False and after["proposed"] == 1
    assert [p["status"] for p in read_state(store, selfhood.SOUL_STATE)["proposals"]] \
        == ["approved"]


def test_an_entering_sentence_mints_one_self_item(store, text, monkeypatch):
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I finished it.") for d in (3, 2, 1)]
    _self_line(store, t0, f"SELF {NEW} | " + ", ".join(f"turn {i}" for i in ids))
    _lift_hold(store)
    selfhood.set_room(store, 400)
    selfhood.propose(store, _ctx(_added), now=t0)
    selfhood.apply_approved(store, lambda _t: None, now=t0)
    items = [r for r in agenda.load(store, now=t0)["items"] if r["origin"] == "self"]
    assert len(items) == 1 and items[0]["value"] == agenda.VALUE_BY_ORIGIN["self"]
    from mind import residents
    assert residents.note_for_key(store, items[0]["store_key"]).endswith(NEW)


def _date_of(ts: float):
    import datetime as _dt
    return _dt.datetime.fromtimestamp(ts).date()


def test_the_04_00_rebuild_writes_the_approved_change_and_reseals(store, tmp_path,
                                                                monkeypatch):
    """(4) THE PREFIX IS RE-SEALED THEN, AT NIGHT: the 04:00 rebuild writes the
    approved change through the console module's one writer (the copy before
    kept) and reads the identity files again before it aligns."""
    import asyncio
    import shutil

    from brain.context.assembly import ContextAssembler
    from brain.context.prelude import rebuild_prelude_and_rewarm

    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    asm = ContextAssembler(root, count_tokens=lambda t: len(t.split()), block=1600)
    asm.state_dir = tmp_path / "state"
    asm.align()
    soul_text = next(f.text for f in asm.files if f.name == "SOUL")
    t0 = time.time()
    selfhood.seed(store, soul_text, now=t0 - 10 * DAY)
    _lift_hold(store)
    _standing(store, monkeypatch, t0, OWN[:1])
    assert selfhood.propose(store, _ctx(_added), now=t0)["proposed"] == 1
    assert OWN[0] not in asm.prefix

    state = SimpleNamespace(assembler=asm, store=store, config=None, log=None)
    asyncio.run(rebuild_prelude_and_rewarm(state, warm=False, memory_root=tmp_path / "mem"))
    soul = next(f for f in asm.files if f.name == "SOUL")
    assert soul.source == "override" and soul.text == read_state(store, selfhood.SOUL_STATE)["text"]
    assert OWN[0] in asm.prefix
    assert selfhood.versions(store)[-1]["by"] == "self"


def test_the_console_reads_the_three_depths_and_his_approval_lifts_the_hold(
        store, text, tmp_path, monkeypatch):
    """(8) and THE STOP at the API: the held changes are read and approved on
    the console in order; a bad body is a 400."""
    from brain.console import mount_console
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 10 * DAY)
    _standing(store, monkeypatch, t0)
    selfhood.propose(store, _ctx(_added), now=t0)
    app = FastAPI()
    assert mount_console(app, store=store, token="t0k", serve_static=False,
                         seed_knobs=False) is not None
    auth = {"Authorization": "Bearer t0k"}
    with TestClient(app) as client:
        got = client.get("/api/soul/self", headers=auth).json()
        assert got["hold"] and len(got["proposals"]) == selfhood.HOLD_FIRST
        assert {s["owner"] for s in got["sentences"]} == {"seed"}
        assert {p["held_why"] for p in got["proposals"]} == {"the first three"}
        assert all("strength" in s and "stands_on" in s for s in got["sentences"])
        assert got["versions"][0]["by"] == "seed"
        first, second = (p["n"] for p in got["proposals"][:2])
        assert client.post(f"/api/soul/proposals/{second}/approve", headers=auth).status_code == 409
        assert client.post("/api/soul/proposals/x/approve", headers=auth).status_code == 400
        bad = client.post("/api/soul/freeze", headers=auth, json={"frozen": "yes"})
        assert bad.status_code == 400
        bad = client.post("/api/soul/restore", headers=auth, json={"version": "1"})
        assert bad.status_code == 400
        for p in got["proposals"]:
            r = client.post(f"/api/soul/proposals/{p['n']}/approve", headers=auth)
            assert r.status_code == 200, r.text
        assert client.get("/api/soul/self", headers=auth).json()["hold"] is False
        assert client.post("/api/soul/freeze", headers=auth, json={"frozen": True}).json()["frozen"]
    assert first == got["proposals"][0]["n"]


def test_what_he_says_it_is_is_his_view_and_one_piece_of_evidence(store, text, monkeypatch):
    """(2) "you're stubborn" is kept as HIS view, marked his, never standing by
    itself, and counts once for a noticing of the robot's own it supports."""
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 2 * DAY)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(t0 - DAY))
    store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                           "text": "Honestly, you're so stubborn."}, writer="test")
    soul = dict(read_state(store, selfhood.SOUL_STATE))
    assert selfhood.mine_his_views(store, soul, now=t0) == 1
    his = next(o for o in selfhood.observations(store).values() if o["his_view"])
    assert his["sentence"] == "Ryan says I'm stubborn." and his["origin"] == "his_view"
    assert his["id"] not in selfhood.standing(selfhood.observations(store), t0)
    selfhood.offer(store, "I'm stubborn about finishing things.", origin="inner_life", now=t0,
                   rests_on="guess")
    mine = _obs_for(store, "I'm stubborn about finishing things.")
    assert [e["kind"] for e in mine["evidence"]] == ["his_view"]
    assert mine["id"] not in selfhood.standing(selfhood.observations(store), t0)


# ------------------------------------------- planning's ruling on 686 (amend)


def test_fading_alone_never_removes_a_seed(store, text):
    """RULED: a seed's strength may fall and is shown, but the sentence
    stays. Twenty-eight seeds at day 30, no lived evidence: nothing proposed,
    under the first-three hold and after it."""
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 30 * DAY)
    seeds = selfhood.observations(store)
    assert len(seeds) == 28 and selfhood.standing(seeds, t0) == {}
    ctx = _ctx(lambda body, q: body)
    assert selfhood.propose(store, ctx, now=t0) == {"ok": True, "changes": 0}
    _lift_hold(store)
    assert selfhood.propose(store, ctx, now=t0) == {"ok": True, "changes": 0}
    assert ctx.gateway.calls == []
    shown = selfhood.describe(store, now=t0)["sentences"]
    assert len(shown) == 28 and all(s["strength"] < selfhood.STAND for s in shown)


def test_a_standing_contradiction_of_a_seed_is_one_replacement_held_for_good(
        store, text, monkeypatch):
    """RULED: a seed is replaced only by a contradicting observation that has
    itself stood, and every change that removes or replaces a seeded sentence
    waits for his approval FOR GOOD, after the first three too."""
    t0 = time.time()
    selfhood.seed(store, text, now=t0 - 30 * DAY)
    _lift_hold(store)
    ids = [_spoken(store, monkeypatch, t0 - d * DAY, "I let that one go without a jab.")
           for d in (4, 3, 2, 1)]
    _self_line(store, t0, f"SELF {AGAINST} | " + ", ".join(f"turn {i}" for i in ids))
    out = selfhood.propose(store, _ctx(lambda body, q: q[1]), now=t0)
    props = read_state(store, selfhood.SOUL_STATE)["proposals"]
    assert out["proposed"] == 1 and len(props) == 1
    assert props[0]["kind"] == "replace" and props[0]["old"] == SEEDED
    assert props[0]["status"] == "pending" and props[0]["held"]
    written: list[str] = []
    assert selfhood.apply_approved(store, written.append, now=t0)["applied"] == 0
    assert written == []
    #: AND IT DOES NOT HOLD UP WHAT FLOWS: a noticing of its own in another
    #: section is added by itself the next night, the seed's change still
    #: waiting for him beside it.
    _standing(store, monkeypatch, t0 + DAY, OWN[:1])
    nxt = selfhood.propose(store, _ctx(_added), now=t0 + DAY)
    assert nxt["proposed"] == 1 and nxt["held_for_good"] == 0
    assert selfhood.apply_approved(store, written.append, now=t0 + DAY)["applied"] == 1
    assert OWN[0] in written[0] and SEEDED in written[0]
    left = read_state(store, selfhood.SOUL_STATE)["proposals"]
    assert [(p["kind"], p["status"], p["held_why"]) for p in left] == [
        ("replace", "pending", "a seeded sentence")]
