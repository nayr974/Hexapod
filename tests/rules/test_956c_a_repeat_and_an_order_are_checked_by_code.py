"""BRIEF 956c: a repeat and an order are claimed in fields, and code checks them.

The rework's bar (56 turn-citing thoughts): right 33; 12 of the 17 small
misreads claimed a repeat, an "again" or a count with no same-words mark on
any cited line; the rest stated an order against the numbers ("after I
declined" when it came before). Now the reply says, in closed fields, whether
it claims a repeat (`repeat`) and which cited line it places earlier and
which later (`earlier_line`, `later_line`), and CODE drops:
  * a thought claiming a repeat when none of its cited lines carries a
    same-words mark;
  * a thought whose earlier line is not a cited line said before its later.
No word list. The cap stays derived. The remake tool counts both drops and
lists the kept thoughts with `repeat` unset.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest
from mind.common import HIS_NAME, read_state

from tests.rules.test_457_the_subconscious_notices import (
    SESSION,
    bench,
    rows,
    sc,
    store,  # noqa: F401 - the fixture
    thought,
)

REPO = pathlib.Path(__file__).resolve().parents[2]


def his(store, text: str, *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                  "text": text, "run_id": run_id or None}, writer="test")


def reply(store, text: str, *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                                  "run_id": run_id or None}, writer="test")


def claimed(kind: str = "notice", strength: int = 6, *, his_lines=(), my_lines=(),
            repeat=False, earlier=0, later=0, text="he asks it again"):
    return {**thought(kind, strength, text=text), "his_lines": list(his_lines),
            "my_lines": list(my_lines), "other_lines": [], "seen": [],
            "repeat": repeat, "earlier_line": earlier, "later_line": later}


async def one_pass(fac) -> None:
    got = await fac.run()
    assert got["started"] is True
    await fac._task


def shown():
    """Line 1 his, 2 mine, 3 his marked as line 1's words."""
    mod = sc()
    return {1: mod.Speaker(HIS_NAME, mod.SIDE_HIS, 11),
            2: mod.Speaker(mod.ME, mod.SIDE_MINE, 12),
            3: mod.Speaker(HIS_NAME, mod.SIDE_HIS, 13, (1,))}


def check(reply_obj):
    mod = sc()
    return mod.check_cites(mod.validate(reply_obj), shown(), [])


# --------------------------------------------------------- the repeat drop


@pytest.mark.asyncio
async def test_a_repeat_claimed_with_no_mark_on_any_cited_line_is_dropped(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    his(store, "how do I tune the low string?", run_id="r1")
    reply(store, "Turn the peg slowly.", run_id="r1")
    his(store, "and the high one?", run_id="r2")
    gw.replies = [claimed(his_lines=[1, 3], repeat=True,
                          text="he asks about tuning again, ignoring my answer")]
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"], row["feeling"]) == ("nothing", mod.FILED_REPEAT, "")
    assert row["repeat"] is True
    assert row["dropped"][-1]["why"] == mod.FILED_REPEAT
    assert not (read_state(store, mod.SUBCONSCIOUS_SURFACE_KEY) or {}).get("recent")


@pytest.mark.asyncio
async def test_a_repeat_claimed_on_a_marked_line_is_kept(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    his(store, "how do I tune the low string?", run_id="r1")
    reply(store, "Turn the peg slowly.", run_id="r1")
    his(store, "how do I tune the low string?", run_id="r2")
    gw.replies = [claimed(his_lines=[1, 3], repeat=True, earlier=1, later=3,
                          text="he asks the same tuning question a second time")]
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"]) == ("notice", None)
    assert (row["repeat"], row["earlier_line"], row["later_line"]) == (True, 1, 3)
    assert not mod.FILED_REPEAT == row["filed"]


def test_the_repeat_drop_reads_the_cited_lines_marks_only():
    mod = sc()
    assert check(claimed(his_lines=[1], repeat=True)).filed == mod.FILED_REPEAT
    assert check(claimed(his_lines=[1], my_lines=[2], repeat=True)).filed == mod.FILED_REPEAT
    assert check(claimed(his_lines=[3], repeat=True)).filed == ""
    #: No repeat claimed: nothing to check.
    assert check(claimed(his_lines=[1], repeat=False)).filed == ""


# ---------------------------------------------------------- the order drop


def test_an_order_against_the_numbers_is_dropped():
    mod = sc()
    #: "after I said stubby arms": its earlier line (2) came after its later (1).
    assert check(claimed(his_lines=[1], my_lines=[2], earlier=2, later=1,
                         text="he asks, after I said stubby arms")).filed == mod.FILED_ORDER
    #: An ordered line that is not cited.
    assert check(claimed(his_lines=[1], earlier=1, later=2)).filed == mod.FILED_ORDER
    #: One end only.
    assert check(claimed(his_lines=[1], my_lines=[2], earlier=1)).filed == mod.FILED_ORDER
    assert check(claimed(his_lines=[1], my_lines=[2], earlier=1, later=1)).filed \
        == mod.FILED_ORDER
    #: In the numbers' order: kept; nothing ordered: kept.
    ok = check(claimed(his_lines=[1], my_lines=[2], earlier=1, later=2))
    assert ok.filed == "" and ok.kind == "notice"
    assert check(claimed(his_lines=[1], my_lines=[2])).filed == ""


@pytest.mark.asyncio
async def test_an_order_against_the_numbers_is_dropped_in_the_pass(store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    his(store, "Do you want to hear the song?", run_id="r1")
    reply(store, "Not right now, thanks.", run_id="r1")
    gw.replies = [claimed(his_lines=[1], my_lines=[2], earlier=2, later=1,
                          text="he offers the song after I declined")]
    his(store, "Okay, later then.", run_id="r2")
    await one_pass(fac)
    (row,) = rows(store)
    assert (row["kind"], row["filed"]) == ("nothing", mod.FILED_ORDER)
    assert row["dropped"][-1] == {"earlier_line": 2, "later_line": 1, "lines": [1, 2],
                                  "why": mod.FILED_ORDER}


# -------------------------------------------------------- schema and cap


def test_the_claims_are_closed_fields_and_the_cap_follows():
    from mind import position as P

    mod = sc()
    props = mod.schema()["properties"]
    assert props["repeat"] == {"type": "boolean"}
    for name in ("earlier_line", "later_line"):
        assert props[name] == {"type": "integer", "minimum": 0,
                               "maximum": mod.LINE_NUMBER_MAX}
    longest = json.loads(mod.longest_line())
    assert list(longest) == mod.schema()["required"]
    assert longest["earlier_line"] == longest["later_line"] == mod.LINE_NUMBER_MAX
    text = json.dumps(longest, indent=P.REPLY_INDENT)
    assert len(text) <= math.floor((mod.MAX_TOKENS - 8) * P.REPLY_CHARS_PER_TOKEN)
    assert mod.MAX_TOKENS == mod.token_cap()


def test_a_claim_that_is_no_line_number_reads_as_none():
    mod = sc()
    t = mod.validate(claimed(repeat="yes", earlier=True, later=500))
    assert (t.repeat, t.earlier_line, t.later_line) == (False, 0, 0)
    assert mod.validate(claimed("nothing", 0, repeat=True, earlier=1, later=2,
                                text="")).repeat is False


# ------------------------------------------------------------- the tool


def _tool():
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import remake_956_moments as R
    finally:
        sys.path.remove(str(REPO / "tools"))
    return R


def test_the_tool_counts_each_drop_and_lists_kept_thoughts_with_repeat_unset():
    R = _tool()
    built = {"touchable": [HIS_NAME], "events": [], "shown": shown(), "scenes": []}
    dropped = R.judge(claimed(his_lines=[1], repeat=True), built)
    assert dropped["drops"] == {"repeat": 1, "order": 0} and dropped["kept"] == []
    ordered = R.judge(claimed(his_lines=[1], my_lines=[2], earlier=2, later=1), built)
    assert ordered["drops"] == {"repeat": 0, "order": 1}
    unset = R.judge(claimed(his_lines=[3], text="he asks it once more"), built)
    assert unset["drops"] == {"repeat": 0, "order": 0}
    assert unset["kept"][0]["repeat"] is False
    rows_ = [{"item": 1, "ms": 900.0, **dropped}, {"item": 2, "ms": 1000.0, **ordered},
             {"item": 3, "ms": 1100.0, **unset}]
    got = R.summary(rows_)
    assert (got["dropped_repeat"], got["dropped_order"]) == (1, 1)
    assert got["kept_repeat_unset"] == [{"item": 3, "thought": "he asks it once more"}]
