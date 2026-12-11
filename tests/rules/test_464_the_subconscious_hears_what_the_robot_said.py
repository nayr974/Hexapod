"""BRIEF 464: the subconscious hears what the robot said.

463's finding: the subconscious never saw the robot's own replies (the echo
cut removed them with the echo), so in the loop of 2026-11-12 15:21-15:23Z the
eleven identical "Morning." replies, the plainest sign, were invisible to it.

1. The robot's spoken replies enter as TEXT from the live session's turn rows
   (the saved reply, emotion tags stripped; never the microphone): each of his
   turns under HE SAID is followed by the reply given to it, `I said: ...`,
   at most 30 words; the day's stream keeps them as one-line entries under
   the same token budget.
2. A robot reply never STARTS a pass.
3. Prompt rule 7 names both sides, and the loop fixture carries the replies
   and expects the notice by the third identical reply.
4. Unprompted lines enter the same way, `I said, unasked: ...`.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest
from mind.common import epoch, read_state

from tests.rules.test_457_the_subconscious_notices import (
    SESSION,
    bench,
    sc,
    sev,
    store,  # noqa: F401 - the fixture
    thought,
    user_text,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "subconscious_scenarios.json"


def his(store, text: str = "Good morning.", *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                  "text": text, "run_id": run_id or None}, writer="test")


def reply(store, text: str = "Morning.", *, run_id: str = "") -> int:  # noqa: F811
    return store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                                  "run_id": run_id or None}, writer="test")


def unasked(store, text: str, *, run_id: str, source: str = "social") -> int:  # noqa: F811
    """A remark: the robot's own directive row (role user, a robot source) and
    the line it spoke."""
    store.append("turns", {"session_id": SESSION, "role": "user", "source": source,
                           "text": "(nothing was said to you)", "run_id": run_id},
                 writer="test")
    return reply(store, text, run_id=run_id)


def he_said(text: str) -> list[str]:
    """BRIEF 956: both sides of the talk, one list, under THE TALK."""
    block = text.split("\nTHE TALK\n", 1)[1]
    out = []
    for line in block.splitlines():
        if not line[:1].isdigit():
            break
        out.append(line)
    return out


def words(line: str) -> str:
    """A talk line's words (after `<who> (<how>): `)."""
    return line.split("): ", 1)[1]


def is_mine(line: str) -> bool:
    return ", me (" in line


# ------------------------------------------- (1) a reply renders as text


@pytest.mark.asyncio
async def test_a_turn_after_a_reply_renders_that_reply_as_text(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("notice")])
    first = his(store, run_id="r1")
    reply(store, "[EMOTION:happy] Morning.", run_id="r1")
    second = his(store, run_id="r2")
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    lines = he_said(user_text(gw.calls[0]))
    #: BRIEF 956 REWORK: numbered in order (the ids are the rows').
    assert first < second
    assert lines[0].startswith("1. ") and not is_mine(lines[0])
    assert is_mine(lines[1]) and words(lines[1]).startswith("Morning.")
    assert lines[2].startswith("3. ") and not is_mine(lines[2])
    assert len(lines) == 3, "his turn not yet answered has no reply under it"


@pytest.mark.asyncio
async def test_the_reply_text_carries_no_emotion_tag_and_at_most_30_words(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("notice")])
    his(store, "what's new?", run_id="r1")
    long = " ".join(f"w{i}" for i in range(45))
    reply(store, f"[EMOTION:curious] Morning, Ryan. [LOOK:left] {long}", run_id="r1")
    his(store, "and?", run_id="r2")
    await fac.run()
    await fac._task
    (mine,) = [words(line) for line in he_said(user_text(gw.calls[0])) if is_mine(line)]
    assert "EMOTION" not in mine and "LOOK" not in mine
    assert mine.startswith("Morning, Ryan. w0 w1")
    #: BRIEF 956 (a): cut by the talk's one rule, which says it is cut.
    assert len(mine) <= sc().LINE_CHARS


# ------------------------------------- (2) a reply row alone starts no pass


@pytest.mark.asyncio
async def test_a_reply_row_alone_starts_no_pass_and_the_next_pass_hears_it(store):  # noqa: F811
    fac, gw, _box = bench(store, [thought("notice")])
    reply(store, "Morning.", run_id="r1")
    unasked(store, "[EMOTION:happy] That mug again!", run_id="r2")
    got = await fac.run()
    assert got["started"] is False and got["events"] == 0
    assert gw.calls == [] and fac.waiting == []
    #: The camera starts the next one, and it hears both lines.
    sev(store)
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    lines = he_said(user_text(gw.calls[0]))
    assert [(is_mine(x), words(x)) for x in lines] == [(True, "Morning."),
                                                       (True, "That mug again!")]
    assert "(my reply)" in lines[0] and "(unasked)" in lines[1]


# --------------------------------------------------- (1) the day's stream


@pytest.mark.asyncio
async def test_the_stream_keeps_each_line_once_as_one_line_under_the_budget(store):  # noqa: F811
    mod = sc()
    fac, gw, box = bench(store, [thought("notice"), thought("feel", text="a second sight")])
    his(store, run_id="r1")
    reply(store, "[EMOTION:happy] Morning.", run_id="r1")
    his(store, "how are you?", run_id="r2")
    await fac.run()
    await fac._task
    state = read_state(store, mod.STATE) or {}
    said = [e for e in state["stream"] if e.get("said")]
    assert [e["said"] for e in said] == ["I said: Morning."]
    #: The next pass shows it in YOUR DAY SO FAR as one line, and does not add it twice.
    box[0] += 5
    sev(store, "Ryan sets down a blue mug")
    await fac.run()
    await fac._task
    day = user_text(gw.calls[1]).split(mod.H_DAY, 1)[1].split(mod.H_FRESH, 1)[0]
    assert "\n- I said: Morning.\n" in day
    state = read_state(store, mod.STATE) or {}
    assert [e["said"] for e in state["stream"] if e.get("said")] == ["I said: Morning."]
    #: The same token budget counts it.
    assert mod.stream_tokens(said) > 0
    #: The carry-over is built from thoughts only.
    assert "I said: Morning." not in mod.carry_over(state["stream"])


# ----------------------------------------------- (3) the prompt and fixture


def test_prompt_rule_7_names_his_words_repeating_and_the_robots_own_answer():
    mod = sc()
    text = mod.load_prompt(str(REPO / "prompts"))
    flat = " ".join(text.split())
    rule7 = flat.split("7. ", 1)[1].split("KIND:", 1)[0]
    assert "his words repeating" in rule7
    assert "your own answer repeating" in rule7
    assert "I said:" in flat and "I said, unasked:" in flat


def test_three_identical_replies_in_the_loop_fixture_expect_a_notice_of_6_or_more(store):  # noqa: F811
    scenarios = {s["id"]: s for s in json.loads(FIXTURE.read_text("utf-8"))}
    loop = scenarios["greeting_loop"]
    mine = [words(line).split(" [", 1)[0] for line in loop["changed"].splitlines()
            if line[:1].isdigit() and is_mine(line)]
    assert mine == ["Morning."] * 3, "by the third identical reply"
    assert loop["robot_replies"] == ["Morning."] * 3
    assert loop["expect_kind"] == ["notice"]
    assert loop["expect_strength_range"][0] >= 6
    #: The fixture speaks what the renderer renders from the same rows.
    mod = sc()
    for i in range(3):
        his(store, run_id=f"r{i}")
        reply(store, "[EMOTION:happy] Morning.", run_id=f"r{i}")
    last = his(store, run_id="r3")
    (row,) = store.query("turns", where={"id": last})
    now = epoch(row["ts"])
    rendered = mod.render_fresh([], room="", here=[], turns=[
        s.line for s in mod.number_talk(mod.exchange(store, now, session=SESSION))])

    def shape(lines: list[str]) -> list[str]:
        #: BRIEF 956 REWORK: numbered, the time left out.
        return [re.sub(r"^(\d+)\. [^,]+, ", r"\1. ", x) for x in lines]

    fixture_block = loop["changed"].split("THE TALK\n", 1)[1].split("\nME\n", 1)[0]
    assert shape(he_said(rendered)) == shape(fixture_block.splitlines())
