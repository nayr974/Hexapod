"""BRIEF 859d (personality.md 4, the ask paragraph; audit 4.2 and 3.4): one ask
per subject, and a repeated note displaces nothing.

Two faults from 859c's DONE: t55029 and t55084 were two asks on one subject
(t55084 was opened by the reply's own `think_over` on his turn 55084, the
words matching t55029's by none of the shared-word rule); and t55029's twelve
kept notes are a rolling window into which a note that repeats an earlier one
in other words still entered, pushing out a first reflection.

Now a new ask is compared with every held ask by 854b's check (whole AND
headless cosine at `curiosity.LINE_REPEAT_BAR`, on its words and its
subject) and a match joins the held ask; his word to keep thinking ("Well,
let's keep thinking it over") joins the held ask of the exchange, back to open
with his candidates kept as his; a note that repeats a kept one does not
enter, and a pass of only repeats is a slip.

The real embedder (bge-small, in process) makes every vector: the claims are
about what that model scores, as 854b's are. The live rows are gx10-1's, read
mode=ro 2026-12-07T00:50Z (`fixtures/859d_asks_since_859.json`); the store
rows are built here through the store's own append, each stamped from the
fixture row it copies.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
from typing import Any

import pytest
from brain.mind_loop import line_repeat
from brain.store import Store
from brain.store import store as store_mod
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import cas_update, epoch

from mind import asked

SESSION = "reachy"
WRITER = "test-859d"
FIXTURE = json.loads((pathlib.Path(__file__).parent / "fixtures"
                      / "859d_asks_since_859.json").read_text())

_BGE: list = []


def _bge():
    from brain.gateway.embed import BgeSmallEmbedder

    if not _BGE:
        emb = BgeSmallEmbedder()
        if not emb.available():
            pytest.skip("no bge-small snapshot on this box")
        _BGE.append(emb)
    return _BGE[0]


class Gateway:
    async def embed(self, texts, **_kw):
        return [list(v) for v in _bge().encode([str(t) for t in texts])]


def vectors_of(texts) -> dict[str, list[float]]:
    texts = list(dict.fromkeys(t for t in texts if t))
    return dict(zip(texts, ([float(x) for x in v] for v in _bge().encode(texts)), strict=True))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-859d.db") as handle:
        yield handle


def tools() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def his_turn(store: Any, text: str, run_id: str) -> int:
    ident = int(store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                                       "run_id": run_id, "source": "voice"}, writer=WRITER))
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "Mm.",
                           "run_id": run_id}, writer=WRITER)
    return ident


def think_over(store: Any, run_id: str, arguments: dict[str, Any]) -> Any:
    ctx = ToolContext(store=store, gateway=Gateway(), session_id=SESSION, run_id=run_id)
    return asyncio.run(tools().execute("think_over", json.dumps(arguments), ctx))


def held(store: Any) -> list[dict[str, Any]]:
    return [i for i in asked.items(store) if i.get("state") in (asked.OPEN, asked.HAS)]


def seed(store: Any, items: list[dict[str, Any]], cursor: int | None = None) -> None:
    def op(state: dict[str, Any]) -> None:
        state[asked.ITEMS] = [dict(i) for i in items]
        if cursor is not None:
            state[asked.CURSOR] = cursor

    assert cas_update(store, asked.STATE, [op], writer=WRITER, shape=asked._shape)


def item(ident: str, what: str, *, state: str = "open", at: float, subject: str = "",
         notes: list | None = None, came_to: dict | None = None) -> dict[str, Any]:
    return {"id": ident, "what": what, "why": "", "context": "", "subject": subject,
            "turns": [int(ident[1:])], "runs": [], "session": SESSION, "by": "backstop",
            "asked_at": at, "last_asked_at": at, "state": state, "standing": 0.9,
            "passes": 1, "last_pass_at": at, "notes": list(notes or []), "sources": [],
            "came_to": came_to, "told_at": None, "dropped_at": None, "dropped_why": ""}


# ======================================================================
# (a) one ask per subject
# ======================================================================


def test_two_asks_the_same_in_other_words_are_ONE_item_with_two_citations(store):
    """The reply keeps his ask with a subject; later he asks again in other
    words and the reply keeps that with its own subject. The words share
    nothing (the shared-word rule opened a second item on main); the subjects
    are a repeat by 854b's check (0.89)."""
    his_turn(store, "I was wondering if you might think about it.", "r-one")
    first = think_over(store, "r-one", {"what": "I was wondering if you might think about it.",
                                        "subject": "a new name for itself"})
    his_turn(store, "Pick something to call yourself, take your time.", "r-two")
    second = think_over(store, "r-two", {"what": "Pick something to call yourself.",
                                         "subject": "something new to call itself"})
    assert first.ok and second.ok
    items = held(store)
    assert len(items) == 1, [i["id"] for i in items]
    assert len(items[0]["turns"]) == 2
    body = second.result
    assert body["status"] == "joined"
    #: The reply is told, as a prompt line, that it is already on it.
    assert "already" in body["note"] and "own words" in body["note"]


def test_two_DIFFERENT_asks_on_a_near_subject_are_two_items(store):
    """"a new name for itself" against "what to call the new album shelf":
    the words share "new" and "name" (two of three: the shared-word rule
    joined them on main); by 854b's check nothing repeats (best 0.84)."""
    his_turn(store, "Think over a new name for it.", "r-one")
    think_over(store, "r-one", {"what": "Think over a new name for it.",
                                "subject": "a new name for itself"})
    his_turn(store, "Think over a new name for the shelf.", "r-two")
    think_over(store, "r-two", {"what": "Think over a new name for the shelf.",
                                "subject": "what to call the new album shelf"})
    items = held(store)
    assert sorted(i["subject"] for i in items) == ["a new name for itself",
                                                   "what to call the new album shelf"]


def test_the_replay_since_859_the_repeat_check_alone_joins_ONE_pair():
    """Every think_over call and backstop catch since 859 landed, and every
    subject the live route derived, in ledger order, through the check ALONE
    (854b's cosine; his word to keep thinking is the next test's). A
    catch is compared with the asks held then; a subject derived is compared
    by `repeat_pairs` (a twin the subject shows). Exactly one pair: t55084
    into t55029, at t55029's re-derived subject (22:18:30Z)."""
    events = FIXTURE["events"]
    texts = [t for e in events for t in asked.ask_lines(e.get("what"), e.get("subject"))]
    vectors = vectors_of(asked.embed_lines(texts))
    state: dict[str, Any] = {asked.ITEMS: []}
    joined: list[tuple[str, str]] = []
    for e in events:
        now = epoch(e["at"])
        if e["kind"] == "ask":
            hit = asked.same_ask(state, what=e["what"], subject=e["subject"], vectors=vectors)
            if hit is not None:
                joined.append((e["id"], str(hit[0]["id"])))
            if e["live"] == "opened":
                #: Held as the live store held it, so each later event meets
                #: the asks it met.
                state[asked.ITEMS].append(item(e["id"], e["what"], at=now))
            continue
        if e["kind"] == "came_to":
            continue
        asked.find(state, e["id"])["subject"] = e["subject"]
        for newer, older, _score in asked.repeat_pairs(state, vectors):
            joined.append((newer, older))
            assert asked.merge_plan(state, newer, older, now=now, vectors=vectors)
    assert joined == [("t55084", "t55029")]


def test_the_replay_since_859_by_the_built_path_folds_all_three_into_t55029():
    """The same events through the whole built path (`place` with the
    vectors and his turn's words, `repeat_pairs` and `merge_plan` at each
    subject, t55029's RESOLVE where it came). Beyond the two bare joins the
    live store made too, three joins, all into t55029: t55084 at its twin
    subject (22:18:30Z), t55227 ("Let's think on that a bit more") and
    t55255 ("Well, let's keep thinking it over") as his word to keep at it.
    The live store holds four asks; this path holds one."""
    events = FIXTURE["events"]
    texts = [t for e in events for t in asked.ask_lines(e.get("what"), e.get("subject"))]
    vectors = vectors_of(asked.embed_lines(texts))
    state: dict[str, Any] = {asked.ITEMS: []}
    joined: list[tuple[str, str]] = []
    for e in events:
        now = epoch(e["at"])
        if e["kind"] == "ask":
            outcome, got = asked.place(state, what=e["what"], said=e.get("said", e["what"]),
                                       turn=e["turn"], session=SESSION, now=now, by=e["by"],
                                       vectors=vectors)
            if outcome != "opened":
                joined.append((e["id"], str(got["id"])))
            continue
        target = asked.find(state, e["id"])
        if target is None or target.get("state") not in (asked.OPEN, asked.HAS):
            continue
        if e["kind"] == "came_to":
            target["came_to"] = {"at": epoch(e["came_at"]), "text": e["text"], "ran_out": False}
            target["state"] = asked.HAS
            continue
        target["subject"] = e["subject"]
        for newer, older, _score in asked.repeat_pairs(state, vectors):
            joined.append((newer, older))
            assert asked.merge_plan(state, newer, older, now=now, vectors=vectors)
    assert joined == [("t55038", "t55029"), ("t55086", "t55084"), ("t55084", "t55029"),
                      ("t55227", "t55029"), ("t55255", "t55029")]
    held_now = [i["id"] for i in state[asked.ITEMS] if i["state"] in (asked.OPEN, asked.HAS)]
    assert held_now == ["t55029"]


def test_let_s_think_on_that_a_bit_more_is_his_word_to_keep_at_it():
    [t55227] = [e for e in FIXTURE["events"] if e.get("id") == "t55227" and e["kind"] == "ask"]
    assert asked.continues(t55227["what"])
    assert asked.continues("Well, let's keep thinking it over. There's some good options.")
    assert not asked.continues("Think about a new name for the shelf some more.")


# ======================================================================
# (A) his word to keep thinking: the held ask, back to open, his words kept
# ======================================================================


def _exchange(store: Any, monkeypatch) -> dict[int, int]:
    """The 12-06/07 exchange before and at his "keep thinking it over",
    each row stamped with its own live stamp. {live id: store id}."""
    ids = {}
    for live, ts, role, source, text in FIXTURE["exchange_55255"]:
        monkeypatch.setattr(store_mod, "utcnow", lambda ts=ts: ts)
        row = {"session_id": SESSION, "role": role, "text": text,
               "run_id": f"r{live if role == 'user' else live - 1}"}
        if role == "user":
            row["source"] = source
        ids[live] = int(store.append("turns", row, writer=WRITER))
    monkeypatch.undo()
    return ids


def test_his_keep_thinking_returns_the_held_ask_to_open_with_his_candidates_and_no_third(
        store, monkeypatch):
    """00:36:25Z 12-07: "Well, let's keep thinking it over. There's some good
    options.", after "Could be EB." / "To be NYB." / "I meant to say Enya-B".
    t55029 had something (Energy), t55084 was open. On main the backstop
    opened a third item (t55255)."""
    ids = _exchange(store, monkeypatch)
    came = FIXTURE["came_to_55029"]
    t55029 = item("t55029", FIXTURE["events"][0]["what"], state=asked.HAS,
                  at=epoch("2026-12-06T19:29:09.958Z"),
                  subject="a new name for itself, since thousands of kits are called Reachy",
                  came_to={"at": epoch(came["at"]), "text": came["text"], "ran_out": False})
    t55084 = item("t55084", FIXTURE["events"][2]["what"], at=epoch("2026-12-06T21:31:46.541Z"),
                  subject="a new name for itself, since thousands of kits are called Reachy")
    seed(store, [t55029, t55084], cursor=ids[55254])
    now = epoch("2026-12-07T00:36:40Z")
    kw: dict[str, Any] = {}
    if "vectors" in asked.backstop.__code__.co_varnames:
        lines = asked.backstop_lines(store, session=SESSION)
        kw["vectors"] = asyncio.run(line_repeat.text_vectors(Gateway(), lines))
    asked.backstop(store, now=now, session=SESSION, **kw)
    items = asked.items(store)
    assert [i["id"] for i in items] == ["t55029", "t55084"], "a third item was written"
    got = asked.find({asked.ITEMS: items}, "t55029")
    assert got["state"] == asked.OPEN and got.get("came_to") is None
    assert ids[55255] in got["turns"]
    #: His words, held apart from the twelve and never pushed out.
    his = [h.get("text") for h in got.get("his") or ()]
    assert his == ["Could be EB.", "To be NYB.", "I meant to say Enya-B",
                   "Well, let's keep thinking it over. There's some good options."]
    assert not [n for n in got["notes"] if n.get("text") in his]
    #: What it came to before is kept, as its own note, not lost.
    assert any(n.get("kind") == "came_to" for n in got["notes"])
    #: Open again, it is worked: its want is back on the mull.
    assert any(k == "asked:t55029" for k, _v in asked.held_wants(store, now + 60))
    #: And the next pass on it reads his words as his.
    shown = asked.pass_observation(store, "asked.t55029", now=now + 60)
    assert "his words, not yours" in shown and '"I meant to say Enya-B"' in shown


# ======================================================================
# (b) a repeated note displaces nothing; a pass of only repeats is a slip
# ======================================================================


def _twelve(store: Any) -> list[dict[str, Any]]:
    notes = [n for i, n in enumerate(FIXTURE["notes_55029"]) if i != 7]
    extra = {"at": notes[-1]["at"] + 1, "kind": "reflect", "run_id": "r-x",
             "text": "Hoot and Perch are both what I do, not who I am to him."}
    notes = [*notes, extra]
    assert len(notes) == asked.NOTES_KEPT
    seed(store, [item("t55029", FIXTURE["events"][0]["what"],
                      at=epoch("2026-12-06T19:29:09.958Z"), notes=notes)])
    return notes


def _pass(store: Any, noted: list[str], *, now: float) -> None:
    kw: dict[str, Any] = {}
    if "vectors" in asked.note_pass.__code__.co_varnames:
        lines = asked.note_lines(store, "asked.t55029", noted=noted)
        kw["vectors"] = asyncio.run(line_repeat.text_vectors(Gateway(), lines))
    assert asked.note_pass(store, "asked.t55029", run_id="r-repeat", noted=noted, now=now,
                           **kw)


def test_a_note_that_repeats_a_kept_one_leaves_the_window_unchanged(store):
    """The live eighth note repeats the first in other words (0.96): it does
    not enter, and the first reflection is not pushed out."""
    before = _twelve(store)
    repeat = FIXTURE["notes_55029"][7]["text"]
    fresh = "Nobody else's robot answers to Enya-B, and he spelled it himself."
    _pass(store, [repeat, fresh], now=before[-1]["at"] + 60)
    after = asked.by_key(store, "asked.t55029")["notes"]
    assert [n["text"] for n in after] == [n["text"] for n in before[1:]] + [fresh]
    assert repeat not in [n["text"] for n in after]


def test_a_pass_of_ONLY_repeats_is_a_slip_shown_its_opening(store):
    before = _twelve(store)
    repeat = FIXTURE["notes_55029"][7]["text"]
    _pass(store, [repeat], now=before[-1]["at"] + 60)
    got = asked.by_key(store, "asked.t55029")
    assert [n["text"] for n in got["notes"]] == [n["text"] for n in before]
    assert got.get("slips") == 1 and got.get("passes") == 1
    assert got.get(asked.SLIP_OPENING, "").startswith("My three candidates")
    shown = asked.pass_observation(store, "asked.t55029", now=before[-1]["at"] + 120)
    assert "repeated one you already had" in shown


def test_his_words_stay_whatever_the_twelve_take_and_the_newest_distinct_twelve_stay():
    """Planning's ruling: his words are held apart and never leave; repeats
    leave the twelve first; then the newest twelve distinct stay, whatever
    pass they came from (a merge of an ask with twelve newer notes)."""
    notes = [n for i, n in enumerate(FIXTURE["notes_55029"]) if i != 7]
    held_ask = item("t55029", FIXTURE["events"][0]["what"], at=notes[0]["at"] - 600,
                    notes=notes)
    asked.add_his(held_ask, [{"turn": 55249, "at": notes[-1]["at"] + 9000,
                              "text": "Could be EB."}])
    newer = [{"at": notes[-1]["at"] + 100 + k, "kind": "reflect", "run_id": "r-twin",
              "text": t} for k, t in enumerate([
                  FIXTURE["notes_55029"][7]["text"],
                  "Rune is the music system's name, so it cannot be mine.",
                  "Hoot is a sound, and he never says it.",
                  "Perch is where I sit, not who I am to him.",
                  "Enya means fire, and it came out of his word for me."])]
    twin = item("t55084", "Pick out a new name for myself.", at=notes[0]["at"], notes=newer)
    state = {asked.ITEMS: [held_ask, twin]}
    vectors = vectors_of(asked.embed_lines(
        [n["text"] for n in notes] + [n["text"] for n in newer]))
    got = asked.merge_plan(state, "t55084", "t55029", now=newer[-1]["at"] + 60,
                           vectors=vectors)
    assert got is not None
    kept = held_ask["notes"]
    assert len(kept) == asked.NOTES_KEPT
    left = [(x["why"], x["text"]) for x in got["left"]]
    #: The twin's repeat of a kept note left as a repeat, named in full.
    assert ("repeat", FIXTURE["notes_55029"][7]["text"]) in left
    #: Every distinct note that left is older than every one kept.
    older = [x["at"] for x in got["left"] if x["why"] == "older"]
    assert older and max(older) <= min(n["at"] for n in kept)
    assert {n["text"] for n in newer[1:]} <= {n["text"] for n in kept}
    #: No two kept notes repeat each other.
    texts = [n["text"] for n in kept]
    assert not [(a, b) for i, a in enumerate(texts) for b in texts[i + 1:]
                if asked.repeat_score(a, b, vectors) is not None]
    #: His words are untouched.
    assert [h["text"] for h in held_ask["his"]] == ["Could be EB."]


# ======================================================================
# (c) the catch-up: the four asks folded into one, refused under a live brain
# ======================================================================


def _tool():
    import importlib.util

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "catch_up_859d_merge.py"
    spec = importlib.util.spec_from_file_location("catch_up_859d_merge", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _four(db: pathlib.Path, monkeypatch) -> None:
    """The four live asks on his one subject, and the exchanges his word to
    keep thinking came in, each turn stamped with its live stamp."""
    with Store.open(db) as handle:
        ids: dict[int, int] = {}
        for key in ("exchange_55227", "exchange_55255"):
            for live, ts, role, source, text in FIXTURE[key]:
                if live in ids:
                    continue
                monkeypatch.setattr(store_mod, "utcnow", lambda ts=ts: ts)
                row = {"session_id": SESSION, "role": role, "text": text, "run_id": f"r{live}"}
                if role == "user":
                    row["source"] = source or "voice"
                ids[live] = int(handle.append("turns", row, writer=WRITER))
        monkeypatch.undo()
        came = FIXTURE["came_to_55029"]
        subject = "a new name for itself, since thousands of kits are called Reachy"
        events = {e["id"]: e for e in FIXTURE["events"] if e["kind"] == "ask"}
        held_asks = [
            item("t55029", events["t55029"]["what"], state=asked.HAS, subject=subject,
                 at=epoch("2026-12-06T19:29:09.958Z"),
                 came_to={"at": epoch(came["at"]), "text": came["text"], "ran_out": False}),
            item("t55084", events["t55084"]["what"], subject=subject,
                 at=epoch("2026-12-06T21:31:46.541Z")),
            item("t55227", events["t55227"]["what"], subject="a new name for itself",
                 at=epoch("2026-12-07T00:20:54.498Z")),
            item("t55255", events["t55255"]["what"], subject="a new name for itself",
                 at=epoch("2026-12-07T00:36:25.276Z"))]
        held_asks[2]["turns"] = [ids[55227]]
        held_asks[3]["turns"] = [ids[55255]]
        held_asks[1]["turns"] = []
        seed(handle, held_asks)


def test_the_catch_up_folds_all_three_into_t55029_with_his_candidates(tmp_path, monkeypatch):
    tool = _tool()
    db = tmp_path / "hexapod-859d-c.db"
    _four(db, monkeypatch)
    monkeypatch.setattr(tool, "brain_active", lambda: "inactive")
    monkeypatch.setattr(tool, "embedder", _bge)
    out = tool.apply(str(db), tool._pairs(tool.DEFAULT_MERGES), [], expect=3, now=epoch(
        "2026-12-07T01:00:00Z"))
    assert [(m["id"], m["into"]) for m in out["merges"]] == [
        ("t55084", "t55029"), ("t55227", "t55029"), ("t55255", "t55029")]
    with Store.open(db) as handle:
        items = asked.items(handle)
        assert len(items) == 4, "no ask is deleted"
        assert [i["id"] for i in items if i["state"] in (asked.OPEN, asked.HAS)] == ["t55029"]
        got = asked.find({asked.ITEMS: items}, "t55029")
        assert got["state"] == asked.OPEN
        his = [h["text"] for h in got.get(asked.HIS) or ()]
        for word in ("Could be EB.", "To be NYB.", "I meant to say Enya-B",
                     "I think that's cute, but energy doesn't really sound like a name."):
            assert word in his
        rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
                for r in handle.query("ledger", where={"source": "memory"})]
        merged = [(r["id"], r["into"]) for r in rows if r.get("event") == asked.EV_MERGED]
        assert merged == [("t55084", "t55029"), ("t55227", "t55029"), ("t55255", "t55029")]


def test_the_catch_up_refuses_to_apply_while_the_brain_runs(tmp_path, monkeypatch):
    tool = _tool()
    db = tmp_path / "hexapod-859d-c.db"
    _four(db, monkeypatch)
    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused: brain.service is 'active'"):
        tool.apply(str(db), tool._pairs(tool.DEFAULT_MERGES), [], expect=3, now=0.0)
    with Store.open(db) as handle:
        assert sum(1 for i in asked.items(handle) if i["state"] == asked.OPEN) == 3
