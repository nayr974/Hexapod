"""Brief 638 (5): the standing duplicates and the rows of the instance are
closed by the same rule, run once.

The instance's rows were open when this landed: his two answers were already
on the turns table and nothing would ever judge them again. The one-time
pass (`AnswerJudge.sweep`, started at boot) takes his voice and web turns
since the oldest live curiosity was born, oldest first, each rebuilt from the
turns table as the hook hands an exchange on, and judges each by the same
rule. Its cursor is the last turn judged, so a restart resumes it; once done
it never runs again. Nothing is deleted: every row is still there, resolved,
with its reason on the row and on the ledger.

Synthetic fixtures shaped like the instance; the Tier B client is faked. No
date literal: the rows are born relative to a turn's own stamp.
"""

from __future__ import annotations

from typing import Any

import pytest
from mind.common import epoch

from mind import curiosity

from .test_638_an_answer_he_gives_resolves_it import (
    ANSWER,
    OTHER_WORDS,
    RAISED,
    SIBLING,
    UNRELATED,
    TierB,
    answered_rows,
    judge,
    numbers_of,
    row,
    seed,
    turn,
)


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-638d.db") as handle:
        yield handle


def history(store: Any) -> float:
    """The instance's turns: a remark of the robot's about the glow, his
    first answer in ordinary conversation; later an unrelated exchange; then
    the raise and his second answer. Returns the first turn's stamp."""
    first = turn(store, "user", "Is that green glow on the desk a lamp?", run_id="r-o",
                 source="overheard")
    turn(store, "assistant", "The green glow on the desk is still going.",
         run_id="r-a", source=None)
    turn(store, "user", "Mm, there's a little green light from a mouse charger.",
         run_id="r-b", source="voice")
    turn(store, "assistant", "A mouse charger. I'll take it.", run_id="r-b", source=None)
    turn(store, "user", "I'm going to make soup.", run_id="r-c", source="voice")
    turn(store, "assistant", "Soup sounds good.", run_id="r-c", source=None)
    turn(store, "assistant", "That green glow on your desk, is it a lamp?", run_id="r-d",
         source=None)
    turn(store, "user", ANSWER, run_id="r-e", source="voice")
    turn(store, "assistant", "The mouse charger, then.", run_id="r-e", source=None)
    stamp = epoch(store.query("turns", where={"id": first})[0]["ts"])
    assert stamp is not None
    return stamp


def curiosity_count(store: Any) -> int:
    return len(store.query("state", where={"key": {"like": "curiosity.%"}}))


@pytest.mark.asyncio
async def test_THE_STANDING_ROWS_ARE_CLOSED_ONCE_AND_NOTHING_IS_DELETED(store):
    """His past answers close the rows that stand -- the question and its
    duplicates under other idents -- and an unrelated one stays open. The
    pass runs once: a second boot asks nothing.

    MUTATION IT REDS ON: no pass at boot (the instance's rows stay open); a
    pass with no cursor (a second boot judges again); a row deleted rather
    than resolved; overheard speech taken as his."""
    t0 = history(store)
    for key, question in ((("curiosity.is-the-green-glow-on-his-desk-a-lamp"), RAISED),
                          ("curiosity.what-is-the-green-glow-on-the-desk", SIBLING),
                          ("curiosity.that-green-glow-on-his-desk", OTHER_WORDS),
                          ("curiosity.does-he-take-his-tea-black", UNRELATED)):
        seed(store, key, question, born=t0 - 3600)
    rows_before = curiosity_count(store)
    tier_b = TierB(*[lambda req: {"answered": numbers_of(req, "green glow")}] * 4)
    app = judge(store, tier_b, t0 + 600)

    swept = await app.sweep()

    assert swept["done"] is True
    #: His two answers are judged; the soup is close to nothing; the
    #: overheard line is not his.
    heard = [str(r.messages[-1]["content"]) for r in tier_b.requests]
    assert len(heard) == 1, heard
    assert "a little green light from a mouse charger" in heard[0]
    for key in ("curiosity.is-the-green-glow-on-his-desk-a-lamp",
                "curiosity.what-is-the-green-glow-on-the-desk",
                "curiosity.that-green-glow-on-his-desk"):
        got = row(store, key)
        assert got["status"] == curiosity.RESOLVED, key
        assert got["resolved_source"].startswith("turn:") and got["resolved_why"]
    assert curiosity.is_open(row(store, "curiosity.does-he-take-his-tea-black"))
    assert curiosity_count(store) == rows_before, "nothing deleted"
    (ledger,) = answered_rows(store)
    assert ledger["pass"] == "sweep" and len(ledger["closed"]) == 3

    #: A row born since: the live rule judges it; the pass never runs again.
    seed(store, "curiosity.green-glow-on-the-desk-again", "What is that green glow by "
         "the desk at night?", born=t0 + 700)
    again = await judge(store, tier_b, t0 + 900).sweep()
    assert again["done"] is True and len(tier_b.requests) == 1, "run once"


@pytest.mark.asyncio
async def test_THE_PASS_RESUMES_FROM_ITS_CURSOR(store):
    """A boot that stopped mid-pass resumes after the last turn it judged,
    and never judges past the turn that was last when it started (the live
    hook has those).

    MUTATION IT REDS ON: a pass that starts over at each boot; one that runs
    on into turns the hook already judges."""
    from brain.mind_loop import curiosity_answers as ca
    from mind.common import read_state, write_state

    t0 = history(store)
    seed(store, "curiosity.what-is-the-green-glow-on-the-desk", SIBLING, born=t0 - 3600)
    users = [r["id"] for r in store.query("turns", where={"role": "user", "source": "voice"},
                                          order="id")]
    last = store.query("turns", order="id desc", limit=1)[0]["id"]
    #: The first boot judged his first answer and stopped.
    write_state(store, ca.STATE, {"sweep": {"upto": last, "through": users[0],
                                            "judged": 1, "closed": 0}}, writer="test.638")
    turn(store, "user", "The green glow? Still the mouse charger.", run_id="r-late",
         source="voice")
    tier_b = TierB(lambda req: {"answered": numbers_of(req, "green glow")})

    swept = await judge(store, tier_b, t0 + 600).sweep()

    assert len(tier_b.requests) == 1
    assert ANSWER in str(tier_b.requests[0].messages[-1]["content"])
    assert swept["done"] and swept["through"] == users[-1]
    assert read_state(store, ca.STATE)["sweep"]["done"] is True
