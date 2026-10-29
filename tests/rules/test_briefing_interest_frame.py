"""223: the briefing picks the stories he would want.

`mind/briefing.py`'s `interest_frame` and the selection sentence it feeds.

RYAN-DECISIONS 91, his words: "5 stories is a good guide, but the robot should
be directed to base the choices by things it thinks I would like or be
interested in based on what it's learned of my personality or recent
conversations."

**EVERY FIXTURE IS BUILT BY CALLING THE WRITER.** `people.new_record` and
`people.add_fact` for the record, `Digest.to_state` for the nightly row,
`residents.arm_curiosity` for the arms. A hand dict shaped like a row is this
repo's most expensive fixture fault: the reader and the fixture would share
the reader's invented spelling and agree with each other about a shape no
writer produces.
"""

from __future__ import annotations

from datetime import date as _date

import pytest
from brain.store import Store
from mind.common import read_state, write_state
from mind.digest import BECOMING_STATE, Digest

from mind import briefing as be
from mind import people as people_mod
from mind import residents as residents_mod

DAY = _date(2026, 9, 6)
NOW = 1757160000.0
ISO = DAY.isoformat()


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def seed_person(store, *, summary: str = "", facts: tuple[str, ...] = (),
                notes: tuple[str, ...] = ()) -> None:
    """Through `new_record` and `add_fact`, never a dict shaped like one."""
    state = people_mod.empty_state()
    record = people_mod.new_record("Ryan", date=ISO)
    record["summary"] = summary
    for text in facts:
        people_mod.add_fact(record, text, kind="preference",
                            provenance="conversation", date=ISO)
    for text in notes:
        record.setdefault("notes", []).append({"text": text, "date": ISO})
    state["people"][people_mod.PRIMARY] = record
    assert people_mod.save(store, state)


def seed_digest(store, *, themes=(), note: str = "") -> None:
    """Through the Digest's own `to_state`, which is what the nightly writes."""
    day = Digest(date=ISO, themes=list(themes),
                 people=[{"name": "ryan", "note": note}] if note else [])
    write_state(store, BECOMING_STATE, day.to_state(), writer="mind.becoming")


def seed_arm(store, question: str, *, arm_id: str = "loom-aaaa") -> None:
    residents_mod.arm_curiosity(
        store, now=NOW, faculty="loom", kind="loom", arm_id=arm_id, question=question,
        watch_terms=("x",), refractory_s=60.0, expires_in_s=86400.0)


# ------------------------------------------------------------- the empty case


def test_AN_EMPTY_STORE_SAYS_SO_HONESTLY_AND_INVENTS_NOTHING(store):
    """Day one of a fresh store is the live path until something writes.

    An invented interest here would be indistinguishable in the prompt from a
    real one, which is the whole reason the honest line exists.
    """
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert lines == [be.FRAME_EMPTY_LINE]
    assert prov["known"] is False
    assert prov["surfaces"] == []
    assert prov["lines"] == 1 and prov["chars"] == len(be.FRAME_EMPTY_LINE)


def test_THE_EMPTY_FRAME_STILL_ASKS_FOR_ABOUT_FIVE(store):
    """The count is his ruling and does not depend on knowing him."""
    lines, _ = be.interest_frame(store, now=NOW, target_date=DAY)
    system = be.prompt([{"title": "A storm"}], DAY, frame=lines)[0]["content"]
    assert f"about {be.STORIES_MIN} stories" in system
    assert be.FRAME_EMPTY_LINE in system


# ------------------------------------------------------------ the four surfaces


def test_THE_PEOPLE_RECORD_REACHES_THE_FRAME(store):
    seed_person(store, summary="He builds robots and dislikes being read to.",
                facts=("He takes his coffee black",))
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert "people" in prov["surfaces"]
    assert any("builds robots" in line for line in lines)
    assert any("coffee black" in line for line in lines)
    assert prov["known"] is True


def test_THE_NIGHTLY_DIGEST_REACHES_THE_FRAME(store):
    seed_digest(store, themes=("the kitchen tap",), note="He seemed tired.")
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert "digest" in prov["surfaces"]
    assert any("kitchen tap" in line for line in lines)
    assert any("seemed tired" in line for line in lines)


def test_THE_EPISODIC_ROW_REACHES_THE_FRAME(store):
    write_state(store, "mind.episodic", {
        "lately": "A lot of talk about the hexapod.",
        "threads": {"t1": {"title": "the leg linkage", "status": "open"},
                    "t2": {"title": "a closed one", "status": "closed"}},
    }, writer="mind.episodic")
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert "episodic" in prov["surfaces"]
    assert any("hexapod" in line for line in lines)
    assert any("leg linkage" in line for line in lines)
    assert not any("a closed one" in line for line in lines), (
        "a closed thread is not something still going")


def test_THE_OPEN_CURIOSITIES_REACH_THE_FRAME(store):
    seed_arm(store, "Does he prefer the long route home?")
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert "curiosity" in prov["surfaces"]
    assert any("long route home" in line for line in lines)


# --------------------------------------------------------------- the bounds


def test_THE_BLOCK_IS_BOUNDED_ON_AN_OVER_FULL_STORE(store):
    """Forty facts must not become forty lines in a prompt about the day."""
    seed_person(store, summary="S" * 400,
                facts=tuple(f"fact number {n} " + "y" * 300 for n in range(40)))
    seed_digest(store, themes=tuple(f"theme {n}" for n in range(20)))
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert len(lines) == be.FRAME_MAX_LINES
    assert prov["lines"] == be.FRAME_MAX_LINES
    assert all(len(line) <= be.FRAME_LINE_CHARS for line in lines), (
        [len(line) for line in lines])


def test_THE_ORDER_IS_THE_PRIORITY_WHEN_THE_BLOCK_IS_FULL(store):
    """Most durable first; the robot's own questions last.

    With every surface over-full, the people record must be represented and
    the curiosity arms must not: a thin store otherwise fills the block with
    the robot's own wondering rather than anything he said.
    """
    seed_person(store, summary="He builds robots.",
                facts=tuple(f"told me {n}" for n in range(40)))
    seed_arm(store, "A question that should not fit")
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert len(lines) == be.FRAME_MAX_LINES
    assert "people" in prov["surfaces"]
    assert "curiosity" not in prov["surfaces"]
    assert not any("should not fit" in line for line in lines)


# ------------------------------------------------------------- into the prompt


def test_THE_PROMPT_CARRIES_THE_FRAME_AND_THE_NEW_SELECTION_SENTENCE(store):
    seed_person(store, summary="He builds robots.")
    lines, _ = be.interest_frame(store, now=NOW, target_date=DAY)
    messages = be.prompt([{"title": "A storm"}], DAY, frame=lines)
    system, user = messages[0]["content"], messages[1]["content"]

    assert "He builds robots" in system, "the frame never reached the prompt"
    assert "What you have learned of him:" in system
    assert "what HE would most want to hear" in system
    assert "no obligation to cover every heading" in system
    #: THE FLOOR IS GONE (RYAN-DECISIONS 91). Pinned as an absence so a
    #: re-added floor reds this arm.
    assert "AT LEAST ONE from every heading" not in system
    #: SYSTEM, not user: standing knowledge about the listener is not part of
    #: today's headlines, and a model handed it in the user turn reads it as
    #: something to summarise.
    assert "He builds robots" not in user


def test_THE_FRAME_IS_ABSENT_FROM_THE_PROMPT_WHEN_NOT_PASSED():
    """`prompt` is unchanged for every caller that does not pass one."""
    system = be.prompt([{"title": "A storm"}], DAY)[0]["content"]
    assert "What you have learned of him:" not in system


# -------------------------------------------------------------- the row's half


def test_THE_ROW_CARRIES_PROVENANCE_AND_NEVER_THE_FRAMES_TEXT(store):
    """THE PRIVACY LINE OF THIS TASK, asserted rather than intended.

    The block may carry his subjects into a prompt on the local engine. It
    may not reach a row, and the row's own fields are counts and names of
    surfaces.
    """
    secret = "He is worried about the mortgage"
    seed_person(store, summary=secret)
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert any(secret in line for line in lines), "the fixture proves nothing"

    assert prov == {"surfaces": ["people"], "lines": prov["lines"],
                    "chars": prov["chars"], "known": True}
    import json
    assert secret not in json.dumps(prov)
    assert "mortgage" not in json.dumps(prov)


def test_THE_SUMMARY_ROW_CARRIES_THE_FRAMES_PROVENANCE_AND_NOT_ITS_TEXT(store):
    """End to end through `nightly`, because the row is what a reader sees."""
    import json

    from tests.rules.test_mind_briefing import Gateway, cache_row, ctx

    secret = "He is worried about the mortgage"
    seed_person(store, summary=secret)
    cache_row(store)
    out = be.nightly(store, ctx(Gateway("A day.")), DAY, now=NOW)

    assert out["frame"]["known"] is True
    assert out["frame"]["surfaces"] == ["people"]
    row = read_state(store, be.BRIEFING_STATE)
    assert row["frame"]["lines"] >= 1
    assert secret not in json.dumps(row), "his words reached the state row"
    assert "mortgage" not in json.dumps(row)


def test_A_BROKEN_SURFACE_COSTS_THE_BRIEFING_NOTHING(store, monkeypatch):
    """A frame never stops the morning.

    Driven through a reader made to raise, because the handler is only worth
    having if it is seen to catch something.
    """
    def boom(*_a, **_k):
        raise RuntimeError("the people row is unreadable")

    monkeypatch.setattr(people_mod, "load", boom)
    lines, prov = be.interest_frame(store, now=NOW, target_date=DAY)
    assert lines == [be.FRAME_EMPTY_LINE]
    assert prov["known"] is False


def test_THE_OWED_INTERESTS_ENGINE_IS_NAMED_AND_NOT_INVENTED(store):
    """`mind.interests` has no engine (results 218); the frame must not fake one.

    The design's own home for this block is the interests integrator, which is
    one of the four with no engine. This arm pins that 223 did NOT write a row
    for it: a frame that quietly minted `mind.interests` would make the owed
    engine look built.
    """
    seed_person(store, summary="He builds robots.")
    be.interest_frame(store, now=NOW, target_date=DAY)
    assert read_state(store, "mind.interests") is None
