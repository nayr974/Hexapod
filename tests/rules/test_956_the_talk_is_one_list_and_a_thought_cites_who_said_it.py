"""BRIEF 956: the subconscious's talk is one list, and a thought cites who said it.

Ryan, 12-11: the console's noticed lines "are often slightly incorrect ...
Sometimes it inverses me and the robot or similar small misreads". The read:
HE SAID cut his turns and the robot's replies APART, his lines carried no
speaker, a cut did not show, his turn was shown twice; the measure (80 notice
thoughts citing a live turn): who swapped 4 (all invert who repeated whom),
small misread 16, not in the turns 17 (camera clauses riding a turn cite).

(a) ONE LIST IN ORDER: both sides cut together, oldest first, each line
    labelled with who spoke it FROM THE ROW and how it came; a cut line says
    so and holds a sentence; his turn that started the pass is pointed at,
    not rendered twice.
(b) A THOUGHT CITES THE TURNS IT RESTS ON (`heard`, each with who): a cite to
    a turn not shown is dropped; a thought naming a turn's speaker other than
    the row's is dropped whole.
(c) WHAT IT SEES IS CITED APART (`seen`): a camera clause cites its scene,
    never a turn.
Caps: the derived cap still fits the longest valid line, cites at their bound.
The bar tool (`tools/remake_956_moments.py`): its pure parts, stub gateway.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import asyncio
import json
import math
import pathlib
import sys

import pytest
from mind.common import append_ledger, epoch, read_state

from tests.rules.test_457_the_subconscious_notices import (
    SESSION,
    bench,
    rows,
    sc,
    sev,
    store,  # noqa: F401 - the fixture
    thought,
    user_text,
)

REPO = pathlib.Path(__file__).resolve().parents[2]


def his(store, text: str = "Good morning.", *, run_id: str = "", source: str = "voice",  # noqa: F811
        **extra) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": source,
                                  "text": text, "run_id": run_id or None, **extra},
                        writer="test")


def reply(store, text: str = "Morning.", *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                                  "run_id": run_id or None}, writer="test")


def unasked(store, text: str, *, run_id: str) -> int:  # noqa: F811
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "social",
                           "text": "(nothing was said to you)", "run_id": run_id},
                 writer="test")
    return reply(store, text, run_id=run_id)


def talk_block(text: str) -> list[str]:
    block = text.split("\nTHE TALK\n", 1)[1]
    out = []
    for line in block.splitlines():
        if not line.startswith("["):
            break
        out.append(line)
    return out


def now_of(store, turn_id: int) -> float:  # noqa: F811
    (row,) = store.query("turns", where={"id": turn_id})
    return float(epoch(row["ts"]))


def cite(turn: int, who: str) -> dict[str, str]:
    return {"turn": f"t{turn}", "who": who}


def cited(kind: str, strength: int = 6, *, heard=(), seen=(), text="he says my line back"):
    return {**thought(kind, strength, text=text), "heard": list(heard), "seen": list(seen)}


async def one_pass(fac) -> None:
    got = await fac.run()
    assert got["started"] is True
    await fac._task


# ------------------------------------------------- (a) one list, in order


@pytest.mark.asyncio
async def test_the_robots_line_before_his_reply_is_shown_labelled_in_one_ordered_list(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("nothing", 0, text="")])
    mine = unasked(store, "That blue mug again!", run_id="r1")
    turn = his(store, "Yes, the blue one.", run_id="r2")
    await one_pass(fac)
    lines = talk_block(user_text(gw.calls[0]))
    assert lines == [f"[t{mine}] just now, me (unasked): That blue mug again!",
                     f"[t{turn}] just now, he (spoken): Yes, the blue one."]
    assert "\nHE SAID\n" not in user_text(gw.calls[0])


def test_both_sides_are_cut_together_not_apart(store):  # noqa: F811
    mod = sc()
    old = [unasked(store, f"remark {i}", run_id=f"u{i}") for i in range(2)]
    turns = [his(store, f"line {i}", run_id=f"h{i}") for i in range(mod.TALK_MAX + 4)]
    got = mod.exchange(store, now_of(store, turns[-1]), session=SESSION)
    #: The last TALK_MAX lines of the one sequence: the old remarks fall off
    #: together with his oldest lines (pre-956 kept 8 of his and both remarks).
    assert [s.turn_id for s in got] == turns[-mod.TALK_MAX:]
    assert not set(old) & {s.turn_id for s in got}
    assert [s.turn_id for s in got] == sorted(s.turn_id for s in got)


def test_who_and_how_come_from_the_row(store):  # noqa: F811
    mod = sc()
    store.set("speaker_bindings", "ep1:10:speaker_1",
              {"name": "Allison", "face_id": "f", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 10}, writer="test")
    bound = his(store, "is the kettle on?", speaker="speaker_1", speaker_epoch="ep1",
                turn_seq=10)
    tagged = his(store, "and the lights", speaker="speaker_2", speaker_epoch="ep1",
                 turn_seq=11)
    typed = his(store, "typed this one", source="web")
    lines = [s.line for s in mod.exchange(store, now_of(store, typed), session=SESSION)]
    assert lines == [f"[t{bound}] just now, Allison (spoken): is the kettle on?",
                     f"[t{tagged}] just now, speaker_2 (spoken): and the lights",
                     f"[t{typed}] just now, he (typed): typed this one"]


def test_a_cut_line_says_it_is_cut_and_a_sentence_is_whole(store):  # noqa: F811
    mod = sc()
    sentence = ("I was thinking we could move the speaker over to the shelf by the window "
                "so the sound fills the room better, and then put the lamp where the "
                "speaker was, because the desk is getting crowded with all the cables.")
    assert 200 < len(sentence) < mod.LINE_CHARS
    long = " ".join(["and then another clause about the desk"] * 20)
    whole = his(store, sentence)
    cut = his(store, long)
    got = {s.turn_id: s.line for s in mod.exchange(store, now_of(store, cut), session=SESSION)}
    assert got[whole].endswith(sentence)
    assert got[cut].endswith(f" {mod.CUT_MARK}")
    assert len(got[cut].split("): ", 1)[1]) <= mod.LINE_CHARS
    assert mod.cut_line(sentence) == sentence


@pytest.mark.asyncio
async def test_his_turn_that_started_the_pass_is_shown_once(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("nothing", 0, text="")])
    turn = his(store, "the green notebook is full")
    await one_pass(fac)
    text = user_text(gw.calls[0])
    assert text.count("the green notebook is full") == 1
    events = text.split("\nEVENTS\n", 1)[1].split("\n", 1)[0]
    assert events == f"- [t{turn}] {sc().IN_TALK}"


# ----------------------------------------- (b) a thought cites who said it


@pytest.mark.asyncio
async def test_a_thought_citing_a_turn_of_the_robots_as_his_is_dropped(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    mine = reply(store, "That's the blue mug again.", run_id="r1")
    turn = his(store, "The blue mug again.", run_id="r2")
    #: The swap: its own line named as his, his named as its own.
    gw.replies = [cited("notice", 6, text="I say his words about the blue mug back to him",
                        heard=[cite(mine, "Ryan"), cite(turn, "me")])]
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"], row["feeling"]) == ("nothing", mod.FILED_WHO, "")
    assert row["turn_ids"] == []
    assert {d["why"] for d in row["dropped"]} == {mod.FILED_WHO}
    assert not (read_state(store, mod.SUBCONSCIOUS_SURFACE_KEY) or {}).get("recent")


@pytest.mark.asyncio
async def test_the_right_speakers_keep_the_thought(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    mine = reply(store, "That's the blue mug again.", run_id="r1")
    turn = his(store, "The blue mug again.", run_id="r2")
    gw.replies = [cited("notice", 6, text="he says my words about the blue mug back to me",
                        heard=[cite(mine, "me"), cite(turn, "he")])]
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"]) == ("notice", None)
    assert row["turn_ids"] == [mine, turn]
    assert [h["side"] for h in row["heard"]] == [mod.SIDE_MINE, mod.SIDE_HIS]
    surface = read_state(store, mod.SUBCONSCIOUS_SURFACE_KEY) or {}
    assert surface["recent"][-1][mod.NOTICED_SOURCE] == mod.NOTICED_FROM_HIS


@pytest.mark.asyncio
async def test_a_cite_to_a_turn_not_shown_is_dropped(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    turn = his(store, "Good morning again.")
    gw.replies = [cited("notice", 6, text="the same greeting a second time",
                        heard=[cite(turn + 500, "he"), cite(turn, "he")])]
    await one_pass(fac)
    (row,) = rows(store)
    assert row["kind"] == "notice"
    assert [h["turn"] for h in row["heard"]] == [f"t{turn}"]
    assert row["dropped"] == [{"heard": cite(turn + 500, "he"), "why": mod.DROP_NOT_SHOWN}]


def test_a_cite_names_a_speaker_by_the_rows_side_never_the_words():
    mod = sc()
    his_line = mod.Speaker("Ryan", mod.SIDE_HIS)
    mine = mod.Speaker(mod.ME, mod.SIDE_MINE)
    heard = mod.Speaker("someone else", mod.SIDE_OVERHEARD)
    assert mod.names_speaker("Ryan", his_line) and mod.names_speaker("he", his_line)
    assert not mod.names_speaker("me", his_line) and not mod.names_speaker("Allison", his_line)
    assert mod.names_speaker("me", mine) and not mod.names_speaker("Ryan", mine)
    assert not mod.names_speaker("he", mine)
    assert mod.names_speaker("someone else", heard) and not mod.names_speaker("me", heard)
    t = mod.validate(cited("notice", heard=[{"turn": "12", "who": " Ryan "}]))
    assert t.heard == [{"turn": "t12", "who": "Ryan"}]
    #: `nothing` cites nothing.
    assert mod.validate(cited("nothing", 0, heard=[cite(1, "he")], text="")).heard == []


def test_the_instruction_asks_for_the_earlier_turn_too():
    mod = sc()
    flat = " ".join(mod.load_prompt(str(REPO / "prompts")).split())
    rule = flat.split("CITE WHAT THE THOUGHT RESTS ON", 1)[1].split("KIND:", 1)[0]
    assert '"again", a count' in rule and '"after"' in rule
    assert "cite the earlier turn too" in rule
    assert "the name on that line" in rule and '"me" for a line of your own' in rule
    assert "never a turn" in rule
    #: Every worked line carries both cite fields.
    examples = mod.load_prompt(str(REPO / "prompts")).split("EXAMPLES.", 1)[1]
    lines = [json.loads(x[x.index("{"):]) for x in examples.splitlines()
             if x.startswith(("{", "BAD: {"))]
    assert lines and all({"heard", "seen"} <= set(x) for x in lines)


# ----------------------------- (c) what it sees and hears are cited apart


@pytest.mark.asyncio
async def test_a_camera_clause_cites_its_scene_never_a_turn(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    turn = his(store, "Back to the code.")
    seen_id = sev(store, "Ryan lifts a green mug")
    gw.replies = [cited("notice", 6, text="a green mug in his hand",
                        seen=[f"t{turn}", f"e{seen_id}"])]
    await one_pass(fac)
    text = user_text(gw.calls[0])
    assert f"- [e{seen_id}] Ryan lifts a green mug" in text
    (row,) = rows(store)
    assert row["seen"] == [f"e{seen_id}"] and row["heard"] == []
    #: No turn rides the camera's clause.
    assert row["turn_ids"] == []
    assert row["dropped"] == [{"seen": f"t{turn}", "why": mod.DROP_A_TURN_IS_HEARD}]
    surface = read_state(store, mod.SUBCONSCIOUS_SURFACE_KEY) or {}
    assert surface["recent"][-1][mod.NOTICED_SOURCE] == mod.NOTICED_FROM_CAMERA


def test_a_scene_not_shown_is_dropped():
    mod = sc()
    t = mod.check_cites(mod.validate(cited("notice", seen=["e5", "room", "frame"])),
                        {}, ["e5", "room"])
    assert t.seen == ["e5", "room"]
    assert t.dropped == [{"seen": "frame", "why": mod.DROP_NOT_SHOWN}]
    assert mod.cited_source(t) == mod.NOTICED_FROM_CAMERA


# ------------------------------------------------------------------ caps


def test_the_cap_fits_the_longest_valid_line_with_every_cite_at_its_bound():
    from mind import position as P

    mod = sc()
    schema = mod.schema()
    assert schema["properties"]["heard"]["maxItems"] == mod.CITES_MAX
    assert schema["properties"]["seen"]["maxItems"] == mod.CITES_MAX
    assert mod.LINE_INDENT == P.REPLY_INDENT
    longest = json.loads(mod.longest_line())
    assert len(longest["heard"]) == len(longest["seen"]) == mod.CITES_MAX
    assert list(longest) == schema["required"]
    text = json.dumps(longest, indent=P.REPLY_INDENT)
    #: 942r's room: the cap less the engine's own tokens, at its ratio.
    room = math.floor((mod.MAX_TOKENS - 8) * P.REPLY_CHARS_PER_TOKEN)
    assert len(text) <= room, (len(text), room)
    assert mod.MAX_TOKENS == mod.token_cap()


# -------------------------------------------------------- the bar's tool


def _tool():
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import remake_956_moments as R
    finally:
        sys.path.remove(str(REPO / "tools"))
    return R


class StubGateway:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def complete_json(self, req):
        self.calls.append(req)
        return self.replies.pop(0)


def test_the_bar_tool_rebuilds_the_pass_as_at_its_moment_and_stores_nothing(
        tmp_path, monkeypatch):
    from brain.store import Store
    from brain.store import store as store_mod
    from mind.common import iso

    R = _tool()
    mod = sc()
    path = tmp_path / "bar.db"
    with Store.open(path) as w:
        mine = w.append("turns", {"session_id": "reachy", "role": "assistant",
                                  "text": "[EMOTION:happy] That's the blue mug again."},
                        writer="test")
        turn = w.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                                  "text": "The blue mug again."}, writer="test")
        (t_row,) = w.query("turns", where={"id": turn})
        at = float(epoch(t_row["ts"]))
        lid = append_ledger(w, mod.LEDGER_SOURCE, {
            "event": mod.LEDGER_EVENT, "origin": mod.SOURCE, "at": at,
            "thought": "I repeat his words", "kind": "notice", "strength": 6,
            "cites": [{"table": "turns", "id": turn, "kind": mod.EV_HIS_TURN}]},
            writer="test")
        #: A turn said a minute after the pass: not in the talk it was shown.
        monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at + 60.0))
        later = w.append("turns", {"session_id": "reachy", "role": "user",
                                   "source": "voice", "text": "said after the pass"},
                         writer="test")
        monkeypatch.undo()
        counts = {t: len(w.query(t, limit=10000)) for t in ("turns", "ledger")}
    gw = StubGateway([cited("notice", 6, text="he says my words back to me",
                            heard=[cite(mine, "me"), cite(turn, "he"), cite(later, "he")])])
    with Store.open_read_only(path) as ro:
        out = asyncio.run(R.remake(ro, gw, [{"item": 1, "ledger_id": lid, "at": "x"}]))
    (got,) = out
    (req,) = gw.calls
    assert req.tier == "b" and req.tags["session_id"] == R.SESSION != "reachy"
    assert req.schema == mod.schema() and req.max_tokens == mod.MAX_TOKENS
    talk = talk_block(got["input"])
    assert talk == [f"[t{mine}] just now, me (my reply): That's the blue mug again.",
                    f"[t{turn}] just now, he (spoken): The blue mug again."]
    assert f"- [t{turn}] {mod.IN_TALK}" in got["input"]
    (kept,) = got["kept"]
    assert [h["turn"] for h in kept["heard"]] == [f"t{mine}", f"t{turn}"]
    assert got["dropped"] == [{"heard": cite(later, "he"), "why": mod.DROP_NOT_SHOWN}]
    assert got["not_rebuilt"] and "ms" in got
    with Store.open(path) as again:
        assert {t: len(again.query(t, limit=10000)) for t in ("turns", "ledger")} == counts


def test_the_bar_tool_judges_a_swapped_cite_as_dropped():
    R = _tool()
    mod = sc()
    built = {"touchable": ["Ryan"], "events": [],
             "shown": {"t1": mod.Speaker(mod.ME, mod.SIDE_MINE),
                       "t2": mod.Speaker("Ryan", mod.SIDE_HIS)},
             "scenes": []}
    got = R.judge(cited("notice", heard=[cite(1, "Ryan"), cite(2, "me")]), built)
    assert got["kept"] == [] and got["filed"] == mod.FILED_WHO
    ok = R.judge(cited("notice", heard=[cite(1, "me"), cite(2, "Ryan")]), built)
    assert ok["kept"][0]["source"] == mod.NOTICED_FROM_HIS
