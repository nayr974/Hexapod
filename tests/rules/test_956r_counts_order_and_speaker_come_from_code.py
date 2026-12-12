"""BRIEF 956 REWORK: counts, order and the speaker come from code.

The bar of 1ccdc384f (42 re-made turn-citing thoughts): right 25, who swapped
1 ("he mentions Runa" citing a speaker_2 line: the model's own `who` passed),
small misread 13, mostly COUNTS and ORDER ("again", "for the seventh time",
"after I already answered" when the repeat came first); 8 of 80 calls over
the live 3 s.

(1) The shown lines are numbered 1..N in the order said, each carrying from
    the rows whose it is, spoken or typed, and `[same words as line k]` when
    its speaker said its words before among them (`same_line`, 968); the instruction
    says a repeat, a count or an order only as the marks and numbers show.
(2) The model writes no name: it files line numbers under his / mine /
    another speaker's, and code drops the thought when a line's ROW speaker
    is not the side it was filed under. A typed line is his, with his name.
(3) Cites are line numbers; the fields gone are gone from the schema and the
    cap follows; twelve lines are shown.
The tool writes `shown_lines` per moment and a latency summary.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest
from mind.common import HIS_NAME, epoch, read_state

from tests.rules.test_457_the_subconscious_notices import (
    SESSION,
    bench,
    rows,
    sc,
    store,  # noqa: F401 - the fixture
    thought,
    user_text,
)

REPO = pathlib.Path(__file__).resolve().parents[2]


def his(store, text: str, *, run_id: str = "", source: str = "voice", **extra) -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": source,
                                  "text": text, "run_id": run_id or None, **extra},
                        writer="test")


def reply(store, text: str, *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                                  "run_id": run_id or None}, writer="test")


def talk_block(text: str) -> list[str]:
    block = text.split("\nTHE TALK\n", 1)[1]
    out = []
    for line in block.splitlines():
        if not line[:1].isdigit():
            break
        out.append(line)
    return out


def now_of(store, turn_id: int) -> float:  # noqa: F811
    (row,) = store.query("turns", where={"id": turn_id})
    return float(epoch(row["ts"]))


def numbered(store, last: int):  # noqa: F811
    mod = sc()
    return mod.number_talk(mod.exchange(store, now_of(store, last), session=SESSION))


def cited(kind: str, strength: int = 6, *, his_lines=(), my_lines=(), other_lines=(),
          seen=(), text="he says my line back"):
    return {**thought(kind, strength, text=text), "his_lines": list(his_lines),
            "my_lines": list(my_lines), "other_lines": list(other_lines), "seen": list(seen)}


async def one_pass(fac) -> None:
    got = await fac.run()
    assert got["started"] is True
    await fac._task


# ---------------------------------------------- (1) counts and order: code


@pytest.mark.asyncio
async def test_the_shown_lines_are_numbered_in_order_with_whose_and_how(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("nothing", 0, text="")])
    first = his(store, "How do you rub it?", run_id="r1")
    reply(store, "With my little stubby arms.", run_id="r1")
    last = his(store, "Show me.", source="web")
    await one_pass(fac)
    text = user_text(gw.calls[0])
    assert talk_block(text) == [
        f"1. just now, {HIS_NAME} (spoken): How do you rub it?",
        "2. just now, me (my reply): With my little stubby arms.",
        f"3. just now, {HIS_NAME} (typed): Show me."]
    assert "- line 3, in THE TALK below" in text
    assert f"[t{first}]" not in text and f"[t{last}]" not in text


def test_a_repeat_is_marked_by_code_with_every_earlier_line(store):  # noqa: F811
    mod = sc()
    his(store, "how do I tune the low string?", run_id="r1")
    reply(store, "Turn the peg slowly while it rings.", run_id="r1")
    his(store, "how do I tune the low string?", run_id="r2")
    reply(store, "Same as before, slowly.", run_id="r2")
    last = his(store, "How do I tune the low string", run_id="r3")
    lines = [s.line for s in numbered(store, last)]
    assert lines[0].endswith("string?") and mod.SAME_MARK not in lines[0]
    assert lines[2].endswith(f"[{mod.SAME_MARK} 1]")
    assert lines[4].endswith(f"[{mod.SAME_MARK} 1, 3]")
    assert mod.SAME_MARK not in lines[1] and mod.SAME_MARK not in lines[3]


def test_his_words_said_back_are_not_marked_against_the_robots_line(store):  # noqa: F811
    """BRIEF 968: a mark is one speaker's line again; his words back are not."""
    mod = sc()
    reply(store, "That's the blue mug again.", run_id="r1")
    last = his(store, "The blue mug again.", run_id="r2")
    got = numbered(store, last)
    assert mod.SAME_MARK not in got[1].line
    assert [s.speaker.side for s in got] == [mod.SIDE_MINE, mod.SIDE_HIS]


def test_the_instruction_says_repeat_count_and_order_only_as_the_marks_show():
    mod = sc()
    flat = " ".join(mod.load_prompt(str(REPO / "prompts")).split())
    assert "only as the marks and numbers show" in flat
    assert "No mark, no repeat." in flat
    assert "a lower number came first" in flat
    assert '"[same words as line 1, 3]"' in flat


# --------------------------------------------- (2) the speaker is the row's


def test_a_typed_line_is_his_and_an_unbound_tag_is_another_speaker(store):  # noqa: F811
    mod = sc()
    store.set("speaker_bindings", "ep1:10:speaker_1",
              {"name": HIS_NAME, "face_id": "f", "confidence": 0.9, "bound_by": "face",
               "seq_floor": 10}, writer="test")
    his(store, "bound to him", speaker="speaker_1", speaker_epoch="ep1", turn_seq=10)
    his(store, "Runa is coming over later.", speaker="speaker_2", speaker_epoch="ep1",
        turn_seq=11)
    last = his(store, "typed on the console", source="web")
    got = numbered(store, last)
    assert [(s.who, s.how, s.speaker.side) for s in got] == [
        (HIS_NAME, "spoken", mod.SIDE_HIS),
        ("speaker_2", "spoken", mod.SIDE_OTHER),
        (HIS_NAME, "typed", mod.SIDE_HIS)]


@pytest.mark.asyncio
async def test_another_speakers_line_filed_as_his_drops_the_thought(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    his(store, "Runa is coming over later.", speaker="speaker_2", speaker_epoch="ep1",
        turn_seq=11)
    gw.replies = [cited("notice", 5, text="he mentions Runa is coming over", his_lines=[1])]
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"]) == ("nothing", mod.FILED_WHO)
    assert row["dropped"][0]["row_side"] == mod.SIDE_OTHER
    assert not (read_state(store, mod.SUBCONSCIOUS_SURFACE_KEY) or {}).get("recent")


@pytest.mark.asyncio
async def test_my_line_filed_as_his_drops_the_thought_and_the_right_sides_keep_it(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    mine = reply(store, "That's the blue mug again.", run_id="r1")
    turn = his(store, "The blue mug again.", run_id="r2")
    gw.replies = [cited("notice", 6, text="a mixup of turns", his_lines=[1], my_lines=[2]),
                  cited("notice", 6, text="he repeats my line about the blue mug",
                        his_lines=[2], my_lines=[1])]
    await one_pass(fac)
    (bad,) = rows(store)
    assert bad["filed"] == mod.FILED_WHO
    #: The next pass, same lines, the right sides.
    his(store, "Yes, the blue one.", run_id="r3")
    await one_pass(fac)
    good = rows(store)[-1]
    assert (good["kind"], good["filed"]) == ("notice", None)
    assert sorted(good["turn_ids"]) == [mine, turn]
    assert {h["who"] for h in good["heard"]} == {mod.ME, HIS_NAME}


# ---------------------------------------------------------- (3) the budget


def test_the_schema_cites_line_numbers_and_no_name():
    mod = sc()
    props = mod.schema()["properties"]
    assert "heard" not in props
    for name in ("his_lines", "my_lines", "other_lines"):
        assert props[name]["items"]["type"] == "integer"
        assert props[name]["maxItems"] == mod.CITES_MAX
    assert not any("who" in json.dumps(v) for v in props.values())


def test_the_cap_follows_the_line_number_cites():
    from mind import position as P

    mod = sc()
    longest = json.loads(mod.longest_line())
    assert list(longest) == mod.schema()["required"]
    assert longest["his_lines"] == [mod.LINE_NUMBER_MAX] * mod.CITES_MAX
    text = json.dumps(longest, indent=P.REPLY_INDENT)
    assert len(text) <= math.floor((mod.MAX_TOKENS - 8) * P.REPLY_CHARS_PER_TOKEN)
    #: Smaller than 1ccdc384f's 348 (turn ids and names).
    assert mod.MAX_TOKENS < 348


def test_twelve_lines_are_shown(store):  # noqa: F811
    mod = sc()
    ids = [his(store, f"line number {i} about something else {i}") for i in range(15)]
    got = numbered(store, ids[-1])
    assert mod.TALK_MAX == 12
    assert [s.turn_id for s in got] == ids[-12:] and [s.n for s in got] == list(range(1, 13))


# ------------------------------------------------------------- the tool


def _tool():
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import remake_956_moments as R
    finally:
        sys.path.remove(str(REPO / "tools"))
    return R


def test_the_tool_summarises_latency_against_the_live_deadline():
    R = _tool()
    got = R.summary([{"ms": float(m)} for m in (100, 200, 300, 400, 500, 600, 700, 800,
                                                 2900, 3100)] + [{"error": "x"}])
    assert (got["median_ms"], got["p90_ms"], got["over_live_deadline"]) == (500.0, 2900.0, 1)
    assert (got["calls"], got["moments"], got["errors"]) == (10, 11, 1)


def test_the_tool_writes_the_exact_shown_lines(store):  # noqa: F811
    R = _tool()
    mod = sc()
    reply(store, "That's the blue mug again.", run_id="r1")
    last = his(store, "The blue mug again.", run_id="r2", source="web")
    got = R.shown_lines_of(numbered(store, last))
    assert got[1] == {"n": 2, "turn_id": last, "speaker": HIS_NAME, "side": mod.SIDE_HIS,
                      "how": "typed",
                      "line": f"2. just now, {HIS_NAME} (typed): The blue mug again."}
