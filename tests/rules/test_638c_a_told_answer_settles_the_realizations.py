"""Brief 638c: what he told it settles the realizations on that topic.

THE INSTANCE (read on gx10-1 after 638's one-time pass): nineteen open rows
about the green glow stood after he said "It's a mouse charger". Fourteen
were the loom's REALIZATIONS -- statements, not questions ("the persistent
belief in a green light was a projection of the monitor's glow", "the green
lamp is the same lamp he works under") -- and 638 only ever asked whether his
words ANSWER a question, so a statement his answer settles, or one it
contradicts, was never closed by it. Five were distinct questions his answer
does not settle. The fixtures are synthetic and shaped like those rows.

The planning ruling: a loom or reverie realization on a topic his answer has
settled closes with it, reason "settled by what he told me"; one that
contradicts what he told it is closed the same way (a told fact outranks an
inference, decision 214); the inner life is shown the told answer on that
topic so it stops circling it; the five questions stay open; run once over
the standing rows; nothing deleted.

The Tier B judgement is faked: it settles the conclusions the prompt lists
that are about the glow, and answers none of the questions. No date literal:
every instant is derived from a row this test's store stamped. No sleeps.
"""

from __future__ import annotations

from typing import Any

import pytest
from mind.common import epoch, iso, write_state

from mind import curiosity, loom, residents, reverie

from .test_638_an_answer_he_gives_resolves_it import (
    TierB,
    answered_rows,
    exchange,
    judge,
    row,
    seed,
    start,
    told_facts,
    turn,
)

SETTLED_WHY = "settled by what he told me"

#: His words, verbatim, and the robot's lines either side of them (shaped
#: like turns 40858 / 40867 / 40868).
BEFORE = ("Right. Not a lamp, a green light. You said it was a mouse charger, then I "
          "looked and couldn't find it, so I filed it as a lamp.")
HEARD = "You already had the answer. It's a mouse charger."
SAID = "A mouse charger. Right, it's the same green glow as last week."

#: The loom's fourteen statements about the glow: some his answer settles,
#: some it contradicts (the monitor, a lamp, a hallucination).
REALIZATIONS = (
    "The green light identified as a mouse or monitor glow is likely the same lamp "
    "he works under most evenings.",
    "The persistent belief in a green light was a projection of the room's ambient "
    "evening glow onto a non-existent object.",
    "The persistent belief in a specific green indicator light was a hallucination "
    "born from misinterpreting ambient monitor glow.",
    "The persistent belief in a green light was a projection of the monitor glow "
    "rather than a specific device indicator.",
    "The search for a non-existent green light was a misinterpretation of ambient "
    "monitor glow, rooted in accepting his naming of it.",
    "I built a persistent theory about a green mouse light on a single mention, and "
    "repeated looks could not find the object.",
    "The persistent belief in a green mouse light was a hallucination built on one "
    "misinterpreted turn.",
    "The persistent belief in a green light was a projection of my own narrative, as "
    "every look at the desk came back without it.",
    "His casual confirmation of the monitor theory reframes the green light as the "
    "screen's own colour, not a physical LED.",
    "His greeting confirms he is present, validating the earlier sighting of the mouse "
    "light as a real-time event.",
    "The green lamp that survived the day's failed searches is the same light source "
    "behind his mood tonight.",
    "My internal record of the green lamp's location conflicts with what the camera "
    "shows on the desk.",
    "Seeing him at the desk with a green light in the small hours gives the earlier "
    "talk about the lamp its context.",
    "My fixation on the green light anomaly shifts into a playful exchange once he "
    "names the mouse charger.",
)

#: BRIEF 738 (2): his words ("It's a mouse charger.") address only the
#: realizations that share a content word with them: those settle; the rest
#: (the monitor glow, the lamp) stay open, however the judgement read them.
#: Until 738 all fourteen closed on his three words.
ADDRESSED = tuple(r for r in REALIZATIONS if {"mouse", "charger"} & set(
    r.lower().replace(".", " ").replace(",", " ").split()))


#: The five distinct questions his answer does not settle.
QUESTIONS = (
    "About Green Light: the exact date and time of the original observation.",
    "What is the small black cylindrical thing with a green LED on top, on the top "
    "shelf by the airplane model?",
    "How many times has the green I keep reporting come from the big cycling display "
    "rather than a device?",
    "Ask whether the screen behind him goes green during the graphics part of its "
    "cycle.",
    "What is the bright blue glowing box on the middle shelf of the bookcase?",
)

#: A realization on another topic: nothing he said settles it.
ELSEWHERE = "The record he puts on after supper is the one he played every evening."

CONCLUSIONS = "The robot's own conclusions"


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-638c.db") as handle:
        yield handle


def conclusions_in(req: Any) -> dict[int, str]:
    """The numbered lines after the prompt's conclusions header."""
    out: dict[int, str] = {}
    seen = False
    for line in str(req.messages[-1]["content"]).splitlines():
        if line.startswith(CONCLUSIONS):
            seen = True
            continue
        head, _, rest = line.partition(". ")
        if seen and head.isdigit():
            out[int(head)] = rest
    return out


def questions_listed(req: Any) -> list[str]:
    """The numbered lines before the conclusions header."""
    out = []
    for line in str(req.messages[-1]["content"]).splitlines():
        if line.startswith(CONCLUSIONS):
            break
        head, _, rest = line.partition(". ")
        if head.isdigit():
            out.append(rest)
    return out


def settles_the_glow(req: Any) -> dict[str, Any]:
    """The faked judgement: his words settle (or contradict) every conclusion
    about the green light, lamp or glow; they answer none of the questions."""
    if req.tags.get("consumer") == "exchange_appraisal":
        return {"landed": "nothing", "strength": 0, "cause": "", "feeling": ""}
    settled = {n: next(w for w in ("green", "glow", "lamp", "light") if w in text)
               for n, text in conclusions_in(req).items()
               if any(w in text for w in ("green", "glow", "lamp", "light"))}
    #: BRIEF 725c: one statement per conclusion, his answer said of its subject.
    return {"answered": [], "settled": list(settled),
            "statements": [{"number": n, "statement": f"The {w} is a mouse charger."}
                           for n, w in settled.items()]}


def seed_the_glow(store: Any, *, born: float) -> tuple[list[str], list[str], str]:
    """The fourteen realizations, the five questions and one realization on
    another topic, shaped as the loom and the live path leave them."""
    thoughts = []
    for n, text in enumerate(REALIZATIONS):
        at = born + 60.0 * n
        thoughts.append(seed(
            store, f"curiosity.loom-{int(at * 1000):x}", text, born=at,
            kind=residents.KIND_LOOM, origin="loom", why="loom", salience=0.95,
            expires_at=iso(at + loom.ARM_TTL_S)))
    asks = [seed(store, f"curiosity.glow-question-{n}", text, born=born - 3600.0,
                 kind=residents.KIND_QUESTION, ephemeral=True)
            for n, text in enumerate(QUESTIONS)]
    other = seed(store, f"curiosity.reverie-{int(born * 1000):x}", ELSEWHERE, born=born,
                 kind=residents.KIND_REVERIE, origin="reverie", why="reverie",
                 expires_at=iso(born + reverie.ARM_TTL_S))
    return thoughts, asks, other


def curiosity_count(store: Any) -> int:
    return len(store.query("state", where={"key": {"like": "curiosity.%"}}))


# ------------------------------------------------- the exchange: settled


@pytest.mark.asyncio
async def test_THE_FOURTEEN_GLOW_REALIZATIONS_CLOSE_AFTER_ITS_A_MOUSE_CHARGER_AND_THE_FIVE_QUESTIONS_DO_NOT(store):  # noqa: E501
    """His answer, after the robot's line about the green light: the
    fourteen realizations about the glow are shown to the judgement as the
    robot's own conclusions and close, settled or contradicted by what he
    said, with his turn as their source; the five questions are shown as
    questions and stay open; the realization on another topic is not shown
    and stays open. On the pre-fix code nothing closes (a statement was only
    ever asked whether his words ANSWER it).

    MUTATION IT REDS ON: realizations put among the questions (or left out);
    the `settled` numbers not applied; the reason not written; a realization
    closed as an answered question with a second fact in his name."""
    t0 = start(store)
    thoughts, asks, other = seed_the_glow(store, born=t0 - 1800.0)
    tier_b = TierB(settles_the_glow)
    app = judge(store, tier_b, t0)
    turn(store, "assistant", BEFORE, run_id="r-before", source=None)

    await exchange(app, store, HEARD, SAID, "r-charger")

    his = store.query("turns", where={"run_id": "r-charger", "role": "user"})[0]
    addressed = [k for k, text in zip(thoughts, REALIZATIONS, strict=True)
                 if text in ADDRESSED]
    still_open = [key for key in thoughts if curiosity.is_open(row(store, key))]
    assert 0 < len(addressed) < len(thoughts)
    assert sorted(still_open) == sorted(set(thoughts) - set(addressed)), \
        "738 (2): only what his words address settles"
    thoughts = addressed
    for key in thoughts:
        got = row(store, key)
        assert got["status"] == curiosity.RESOLVED, key
        assert got["resolved_why"] == SETTLED_WHY
        assert got["resolved_source"] == f"turn:{his['id']}"
        assert got["answer"] == HEARD
    for key in asks:
        assert curiosity.is_open(row(store, key)), key
    assert curiosity.is_open(row(store, other))
    (req,) = tier_b.requests
    assert "contradict" in str(req.messages[0]["content"]), "a contradiction is settled too"
    shown = conclusions_in(req)
    assert sorted(shown.values()) == sorted(REALIZATIONS), "the realizations as conclusions"
    assert not set(questions_listed(req)) & set(REALIZATIONS), "a statement is no question"
    assert ELSEWHERE not in shown.values()
    assert told_facts(store) == [], "a realization is not a question he answered"
    from brain.mind_loop import inner_life

    assert not any(text in inner_life.answered_block(store) for text in REALIZATIONS), \
        "a settled thought is not listed as his answer"
    (ledger,) = answered_rows(store)
    assert sorted(ledger["settled"]) == sorted(thoughts) and ledger["answered"] == []


@pytest.mark.asyncio
async def test_A_REALIZATION_HIS_WORDS_DO_NOT_SETTLE_STAYS_OPEN(store):
    """The judgement settles nothing: every realization stays open.

    MUTATION IT REDS ON: every realization close to the exchange closed
    without the judgement's yes."""
    t0 = start(store)
    thoughts, asks, _other = seed_the_glow(store, born=t0 - 1800.0)
    tier_b = TierB(lambda req: {"answered": [], "settled": []})
    app = judge(store, tier_b, t0)
    turn(store, "assistant", BEFORE, run_id="r-before", source=None)

    await exchange(app, store, HEARD, SAID, "r-charger")

    assert len(tier_b.requests) == 1
    for key in (*thoughts, *asks):
        assert curiosity.is_open(row(store, key)), key


# ------------------------------------------- the standing rows, run once


@pytest.mark.asyncio
async def test_THE_STANDING_REALIZATIONS_ARE_SETTLED_ONCE_AND_NOTHING_IS_DELETED(store):
    """The live case: 638's pass is done, his answer is on the turns table,
    and the loom kept minting about the glow after it. The boot's one-time
    pass judges his turns once more for the realizations alone: the fourteen
    close, the five questions are not put to it and stay open, nothing is
    deleted, and a second boot asks nothing.

    MUTATION IT REDS ON: no second pass (638's `done` stops it); the pass
    puts the questions again; no cursor (a second boot judges again); a
    window that starts at the realizations' birth, after his answer."""
    from brain.mind_loop import curiosity_answers as ca

    start(store)
    turn(store, "assistant", BEFORE, run_id="r-before", source=None)
    turn(store, "user", HEARD, run_id="r-charger", source="voice")
    turn(store, "assistant", SAID, run_id="r-charger", source=None)
    said_at = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    assert said_at is not None
    #: Born after his answer: the inner life went on circling it.
    thoughts, asks, other = seed_the_glow(store, born=said_at + 600.0)
    last = store.query("turns", order="id desc", limit=1)[0]["id"]
    write_state(store, ca.STATE, {"sweep": {"upto": last, "through": last, "judged": 1,
                                            "closed": 0, "done": True}}, writer="test.638c")
    before = curiosity_count(store)
    tier_b = TierB(settles_the_glow, settles_the_glow)
    app = judge(store, tier_b, said_at + 3600.0)

    task = app.start_sweep()
    assert task is not None
    await task

    addressed = [k for k, text in zip(thoughts, REALIZATIONS, strict=True)
                 if text in ADDRESSED]
    still_open = [key for key in thoughts if curiosity.is_open(row(store, key))]
    assert sorted(still_open) == sorted(set(thoughts) - set(addressed)), \
        "738 (2): only what his words address settles"
    thoughts = addressed
    (req,) = tier_b.requests
    assert HEARD in str(req.messages[-1]["content"])
    assert questions_listed(req) == [], "the questions had their pass"
    assert sorted(conclusions_in(req).values()) == sorted(REALIZATIONS)
    for key in thoughts:
        got = row(store, key)
        assert got["status"] == curiosity.RESOLVED and got["resolved_why"] == SETTLED_WHY
    for key in (*asks, other):
        assert curiosity.is_open(row(store, key)), key
    assert curiosity_count(store) == before, "nothing deleted"
    (ledger,) = answered_rows(store)
    assert ledger["pass"] == "settle" and len(ledger["settled"]) == len(ADDRESSED)

    again = judge(store, tier_b, said_at + 7200.0).start_sweep()
    assert again is not None
    await again
    assert len(tier_b.requests) == 1, "run once"


# ------------------------------------ the inner life is shown what he told


def test_LOOM_AND_REVERIE_ARE_SHOWN_WHAT_HE_TOLD_ON_THAT_TOPIC(store):
    """The pass that minted the fourteen is shown his told answer on the
    topic of its beats, so it stops circling it; a told answer on another
    topic is not shown, and a settled realization is not shown as one.

    MUTATION IT REDS ON: no told block in the loom's prompt; every told
    answer shown whatever the beats are about."""
    t0 = start(store)
    his = turn(store, "user", HEARD, run_id="r-charger", source="voice")
    seed(store, "curiosity.what-is-the-green-glow-on-the-desk", "What is the green glow "
         "on the desk at night?", born=t0 - 7200.0, status=curiosity.RESOLVED,
         answer=HEARD, resolve_via=curiosity.ROUTE_ASKED, resolved_source=f"turn:{his}",
         resolved_at=iso(t0 - 3600.0))
    seed(store, "curiosity.does-he-take-his-tea-black", "Does he take his tea black "
         "in the afternoon?", born=t0 - 7200.0, status=curiosity.RESOLVED,
         answer="Black, no sugar.", resolve_via=curiosity.ROUTE_ASKED,
         resolved_source=f"turn:{his}", resolved_at=iso(t0 - 3000.0))
    seed(store, "curiosity.loom-settled", REALIZATIONS[1], born=t0 - 7200.0,
         kind=residents.KIND_LOOM, origin="loom", status=curiosity.RESOLVED,
         answer=HEARD, resolve_via=curiosity.ROUTE_ASKED, resolved_source=f"turn:{his}",
         resolved_why=SETTLED_WHY, resolved_at=iso(t0 - 1800.0))
    for n, text in enumerate(("the green glow on the desk is on again",
                              "a small green light by the mouse on the desk",
                              "the desk lamp is off and the green glow stays",
                              "he looked at the green glow on the desk")):
        residents.admit_moment(store, text, now=t0 - 600.0 + n, source="felt_unnamed")

    for spec in (loom.LOOM, reverie.REVERIE):
        pass_ = loom.prepare(store, t0, spec)
        assert pass_ is not None, spec.name
        assert HEARD in pass_.user, spec.name
        assert "What is the green glow on the desk at night?" in pass_.user
        assert "Black, no sugar." not in pass_.user, "another topic"
        assert REALIZATIONS[1] not in pass_.user, "a settled thought is not his answer"
