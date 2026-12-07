"""BRIEF 697, landing B: the agenda names things it could say (how the
faculties are asked).

664's proposals 2, 4 and 6 (`docs/results/664-agenda-audit.md`, Ryan: "All
the suggestions"), and planning's added item (7):

(2) loom, reverie and preoccupation are shown their beats by WHO -- his turn
    by his name, the robot's own rows as "I" (`residents.render_beats`,
    `BEATS_ARE`; 664: 0 of 89 answerable, 44 in system's words). Planning's
    ruling on the first build: the realization is written as before, first
    person, and kept as the thought it is (`THOUGHT_LINE`); SEPARATELY, in the
    same call, a line TO HIM or NONE (`TO_HIM_LINE`, `to_him_line`), and the
    arm -- so every agenda item -- is minted ONLY from that line.
(4) a notice carries, beside the caption, WHAT MADE IT NEW: its nearest
    earlier line and how far this is from it (`notice.tie`), and the remark
    is asked for the new thing, not the motion (`notice.REMARK`).
(6) his spoken words carry the MACHINE-HEARD mark where a minting faculty is
    shown them (the goals' nightly prompt, the inner-life ended pass), and a
    want resting on a phrase it cannot place is asked as a CHECK
    (`mind.common.CHECK_PHRASE_LINE`).
(7) the inner-life pass's history shows an earlier IDEA line only when it
    is a sentence (`history.idea_examples`): RENDERING
    only, no stored row is rewritten.

NOTHING ALREADY MINTED IS REWRITTEN. DOUBLES ONLY: a real `Store` under
tmp_path, never the live one. Every instant is derived from a row seeded here.
Every arm was seen red on c4581b2ef.
"""

from __future__ import annotations

import time

import pytest
from brain.context import history
from brain.mind_loop import inner_life as il
from brain.mind_loop import notice
from brain.row_keys import HIS_TURN_SOURCES
from brain.social import moment as moment_mod
from brain.store import Store
from brain.store import store as store_mod
from mind.common import CHECK_PHRASE_LINE, MACHINE_HEARD, epoch, iso
from mind.residents import BEAT_VOICE_UNMATCHED as _UNMATCHED  # BRIEF 879 (b)

from mind import agenda, goals, loom, preoccupation, residents, reverie
from tests.rules import pages_harness as H
from tests.rules import test_592_what_is_very_new_is_a_want_to_speak as n592
from tests.rules import test_inner_life_sees_the_conversation as conv

SESSION = "reachy"
#: 664's loom name for the 2026-11-27 pass, verbatim: the shape (2) ends.
LOOM_664 = ("The robot's internal reflection on the assignment and the user's "
            "dismissal of its questions both center on the concept of a 'vague "
            "question'")
HIS = "The thermos is my lunch, I fill it before I leave."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-697b.db") as handle:
        yield handle


def _his_turn(store, text: str, source: str = "voice") -> tuple[str, float]:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": source, "text": text}, writer="test")
    row = store.query("turns", where={"id": turn_id}, limit=1)[0]
    return f"t{turn_id}", float(epoch(row["ts"]))


def _beats(store) -> tuple[float, dict[str, str]]:
    turn, at = _his_turn(store, HIS)
    typed, _ = _his_turn(store, "the silver one", source="web")
    ids = {
        "turn": turn, "typed": typed,
        "thought": f"m{residents.admit_moment(store, 'The thermos came back to the desk.', now=at - 300, source='inner_life')}",  # noqa: E501
        "rest": f"m{residents.admit_moment(store, 'settled into a doze', now=at - 200, source='rest')}",  # noqa: E501
        "marked": f"m{residents.admit_moment(store, 'He showed me the silver thermos.', now=at - 100, source='conversation')}",  # noqa: E501
    }
    return at + 1, ids


# ------------------------------------- (2) by name and "I", in words to him


def _prepared(store, faculty: str):
    at, ids = _beats(store)
    if faculty == "preoccupation":
        pass_ = preoccupation.prepare(store, at, session_id=SESSION,
                                      his_sources=HIS_TURN_SOURCES)
        system = preoccupation.SYSTEM
    else:
        spec = loom.LOOM if faculty == "loom" else reverie.REVERIE
        pass_ = loom.prepare(store, at, spec, session_id=SESSION,
                             his_sources=HIS_TURN_SOURCES)
        system = spec.system
    assert pass_ is not None
    return pass_, system, ids, at


@pytest.mark.parametrize("faculty", ["loom", "reverie", "preoccupation"])
def test_the_beats_are_shown_by_his_name_and_its_own_as_i(store, faculty):
    """RED on c4581b2ef: `t12 (turn): ...`, `m3 (inner_life): ...`. MUTATION:
    render `({b.source})` again and the source names are back."""
    pass_, _system, ids, _at = _prepared(store, faculty)
    lines = {line.split(" ", 1)[0]: line for line in pass_.user.splitlines() if line}
    assert lines[ids["turn"]] == f'{ids["turn"]} Ryan said {MACHINE_HEARD} [{_UNMATCHED}]: "{HIS}"'
    #: a typed turn of his is his words, not machine-heard
    assert lines[ids["typed"]] == f'{ids["typed"]} Ryan said [{_UNMATCHED}]: "the silver one"'
    assert lines[ids["thought"]].startswith(f'{ids["thought"]} I thought to myself: ')
    assert lines[ids["marked"]] == f'{ids["marked"]} I noted: He showed me the silver thermos.'
    if ids["rest"] in lines:
        assert lines[ids["rest"]].startswith(f'{ids["rest"]} I, dozing: ')
    for source_name in ("(turn)", "(inner_life)", "(rest)", "(conversation)"):
        assert source_name not in pass_.user, pass_.user


@pytest.mark.parametrize("faculty", ["loom", "reverie", "preoccupation"])
def test_the_faculty_is_asked_for_its_thought_and_separately_a_line_to_him(store, faculty):
    """RED on c4581b2ef: "moments the robot marked", one sentence and no line
    to him. MUTATION: drop `TO_HIM_LINE` from a SYSTEM and this reds."""
    pass_, system, _ids, _at = _prepared(store, faculty)
    assert residents.BEATS_ARE in system and residents.THOUGHT_LINE in system
    assert residents.TO_HIM_LINE in system
    assert residents.TO_HIM_FIELD in pass_.schema["required"]
    assert "moments the robot marked" not in system
    for word in ('"the robot"', '"the user"', '"the human"'):
        assert word in residents.THOUGHT_LINE  # named as what never to write
    assert f"at most {residents.TO_HIM_WORDS} words" in residents.TO_HIM_LINE
    assert "write NONE" in residents.TO_HIM_LINE
    assert "Never a reading of his attitude" in residents.TO_HIM_LINE


def test_the_word_limit_is_the_subconscious_own():
    from brain.mind_loop import subconscious

    assert residents.TO_HIM_WORDS == subconscious.THOUGHT_WORDS


@pytest.mark.parametrize(("line", "kept"), [
    ("Did you move the thermos back to the desk?", True),
    ("Ryan, did you fill the thermos before you left?", True),
    ("NONE", False),
    ("none.", False),
    ("", False),
    #: 697 B's own after-name 17, a reading of his attitude: never the line
    ("Ryan is dismissing my questions as nonsense and vague.", False),
    ("He seems tired of my questions, are you?", False),
    #: said of him with no "I" in it: the third-person check alone
    ("Ryan seems tired of the headphones today.", False),
    ("Are the headphones still under the desk?", True),
    ("The thermos is back on the desk.", True),
    ("Did you " + "really " * 14 + "mean it?", False),
])
def test_only_a_short_line_said_to_him_is_a_line_to_him(line, kept):
    """RED on c4581b2ef: no `to_him_line`. MUTATION: drop the third-person
    check and the attitude reading is kept."""
    got, why = residents.to_him_line(line)
    assert bool(got) is kept, (got, why)
    assert (got == " ".join(line.split())) if kept else why


#: PLANNING'S SECOND RULING: the line is about him and his world. The three
#: groups that stay thoughts, each from 697 B's first amended run (bench/697b,
#: the first amend's twenty), refused by the cheap
#: check (a line about the robot says "I", "me", "my", "we", "our"); whether a
#: line is about his world at all, and whether it checks a phrase rather than
#: knowing it, is the prompt's alone.
@pytest.mark.parametrize(("line", "kept"), [
    #: its own errors or mishearings
    ("Did I just call your CRT monitor a mouse charger again?", False),
    ("Did you notice I kept mishearing Slay the Spire?", False),
    #: his feelings or intentions toward it
    ("Do you fear I might become more than a tool?", False),
    ("Did the power cut change how you see our conversations?", False),
    ("Did you take the drugs before or after deciding I wasn't ready?", False),
    #: its workings
    ("Should I keep the emotion tags off for your tests?", False),
    #: his world, and a check of his phrase that quotes him
    ("Is the silver thermos your coffee mug?", True),
    ("Which non-Indian curry would you try first?", True),
    ('Did you say "I\'ll all the people"?', True),
])
def test_a_line_about_the_robot_is_not_a_line_to_him(line, kept):
    """RED on 1b72dd23a (the first amend): these minted. MUTATION: drop the
    first-person check and they are kept."""
    got, why = residents.to_him_line(line)
    assert bool(got) is kept, (got, why)
    if not kept:
        assert why == residents.WHY_TO_HIM_ABOUT_ME


def test_the_line_is_asked_about_his_world_with_no_example():
    """The prompt half: his world, the three groups as thoughts, and no
    example line to copy. BRIEF 740 (2, 5) rewrote it: the line is said to him
    as "you" and may say what it realised as "I"; its machinery and its own
    mishearings (a word it may have misheard included: the orange item) stay
    the thought, so a phrase it cannot place is no longer asked as a check."""
    text = residents.TO_HIM_LINE
    assert 'said to him as "you"' in text and 'said as "I"' in text
    assert ("about my machinery, my own errors or mishearings (a word I may have "
            "misheard included), or his feelings or intentions toward me") in text
    assert "asks him whether he said them" not in text
    assert "may ask what he may not know" in text
    assert "?" not in text and "Did you" not in text


def test_the_split_the_thought_is_kept_and_the_arm_is_the_line_to_him(store):
    """The realization is the thought, kept on the pass row and on the arm;
    the arm -- what the agenda is minted from -- is asked by the line to him.
    RED on c4581b2ef: the arm's question was the realization. MUTATION: arm
    with `question=realization` and this reds."""
    pass_, _system, ids, at = _prepared(store, "loom")
    assert f'{ids["turn"]} Ryan said ' in pass_.user and " I noted: " in pass_.user
    thought = "I keep seeing the silver thermos come back: Ryan fills it before he leaves."
    line = "Do you fill the thermos every morning before you leave?"
    out = loom.apply(store, at, {"realization": thought, "beat_ids": [ids["turn"], ids["marked"]],
                                 "watch_terms": ["thermos"], residents.TO_HIM_FIELD: line}, pass_)
    assert out["armed"] and out["thought"] == thought, out
    ((key, row),) = residents.read_curiosities(store, prefix=loom.LOOM.prefix)
    assert row["question"] == line and row["thought"] == thought
    (item,) = loom.agenda_items(store, now=at, spec=loom.LOOM)
    assert item.store_key == key
    assert residents.note_for_key(store, key).startswith(line)


@pytest.mark.parametrize("faculty", ["loom", "reverie", "preoccupation"])
@pytest.mark.parametrize("to_him", ["NONE", "Ryan is dismissing my questions as nonsense."])
def test_a_thought_with_none_mints_no_arm_and_no_agenda_item(store, faculty, to_him):
    """NONE (or a line refused) mints no curiosity arm, so no agenda item by
    any route, and the thought is still kept: the pass row's `thought` (loom,
    reverie), the concern (preoccupation). RED on c4581b2ef: every grounded
    realization armed a row. MUTATION: arm when `line` is empty and this reds."""
    pass_, _system, ids, at = _prepared(store, faculty)
    thought = "I keep seeing the silver thermos come back to the desk after lunch."
    reply = {"beat_ids": [ids["turn"], ids["marked"]], "watch_terms": ["thermos"],
             residents.TO_HIM_FIELD: to_him}
    if faculty == "preoccupation":
        out = preoccupation.apply(store, at, {**reply, "concern": thought}, pass_)
        assert [c["concern"] for c in preoccupation.load(store)["concerns"]] == [thought]
        assert out["armed"] is None and out["why"], out
    else:
        out = loom.apply(store, at, {**reply, "realization": thought}, pass_)
        assert out["armed"] is None and out["thought"] == thought, out
        assert loom.agenda_items(store, now=at, spec=pass_.spec) == []
    assert residents.read_curiosities(store, prefix=f"{faculty}-") == []
    assert residents.read_curiosities(store) == []
    assert agenda.load(store, now=at)["items"] == []


# ------------------------------------------------ (4) a notice's newness


@pytest.mark.asyncio
async def test_a_notice_item_carries_what_made_it_new(store, monkeypatch):
    """The fern, the next day in other words (592's scene): its item's why is
    the nearest earlier line and how far this is from it, and the remark is
    asked for the new thing. RED on c4581b2ef: "It is like what you saw ...",
    no distance. MUTATION: drop `far` from `tie` and the percentage is gone."""
    base = n592.seeded_now(store)
    await n592._stored(store, n592.USUAL, base)
    first = base + n592.SINCE_HIS_TURN_S
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(first))
    await n592._notice_at(store, n592.NOVEL, first)
    later = first + n592.DAY
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(later))
    await n592._notice_at(store, n592.NEXT_DAY, later)

    today = n592._notices(store)[-1]
    item = next(i for i in n592._items(store, later) if i["event_text"] == n592.NEXT_DAY[0])
    #: the subject is still the caption (its ident); the why says what is new
    assert agenda.slug(n592.NEXT_DAY[0]).startswith(agenda.slug(item["subject"]))
    why = item["why"]
    #: BRIEF 728: in the first person.
    assert why.startswith("What made it new: the nearest thing I saw before")
    assert f"“{today['nearest']}”" in why
    assert f"{today['novelty']:.0%} new against it" in why
    words = moment_mod._want_subject(agenda.to_candidate(item, now=later))
    assert words.startswith("A remark that needs no answer, on what is NEW in what I "
                            "just saw (the new thing, not the motion): ")
    assert why in words


def test_a_notice_like_nothing_says_so():
    assert notice.tie(notice.Novelty(novelty=1.0), now=time.time()) == notice.UNLIKE
    assert notice.UNLIKE.startswith("What made it new: ")


# -------------------------------------- (6) machine-heard words, and a check


def test_the_goals_night_quotes_his_spoken_words_as_machine_heard(store):
    """RED on c4581b2ef: `- [t12] I'll all the people` with no mark and no
    check. MUTATION: drop `heard` from `his_turns` and the mark is gone."""
    at = H.wall(store)
    spoken = H.his_turn(store, "I'll all the people tonight")
    typed = H.his_turn(store, "the silver thermos", source="web")
    sources = goals.mint_sources(store, H.day_of(at), session=H.SESSION)
    #: the citation still matches his words alone
    assert sources[f"t{spoken}"]["text"] == "I'll all the people tonight"
    (system, user) = (m["content"] for m in goals.nightly_messages({}, None, sources))
    assert f"- [t{spoken}] I'll all the people tonight {MACHINE_HEARD}\n" in user
    assert f"- [t{typed}] the silver thermos\n" in user
    assert CHECK_PHRASE_LINE in system
    assert '"did you say ...?"' in CHECK_PHRASE_LINE


def test_the_inner_life_ended_pass_quotes_his_spoken_words_as_machine_heard(store):
    """RED on c4581b2ef: `Ryan: so the thermos ...` unmarked. MUTATION: drop
    `heard=True` from `_frame_for` and the mark is gone."""
    ended_at = conv.NOW - conv.ENDED_AGO_S
    conv.write_conversation(store, ended_at=ended_at)
    conv.write_scene(store, ended=True, ts=conv.NOW, since_s=conv.ENDED_AGO_S)
    context = conv.frame_for(store, conv.ended_trigger(store))
    for line in conv.HIS_LINES:
        assert f"Ryan: {MACHINE_HEARD} {line}" in context
    for line in conv.ITS_LINES:
        assert f"{MACHINE_HEARD} {line}" not in context
    assert CHECK_PHRASE_LINE in il.frame()


# ------------------------------- (7) the IDEA history teaches the sentence


PASS_OUT = ("FEEL curious 0.6\n"
            "IDEA the Enterprise models | next time he's at the shelf\n"
            "IDEA Which Enterprise is the Aztec one he calls his favourite? | any\n"
            "THOUGHT the shelf again.")
#: The moment in the subject's slot, named by what follows it (697 A's
#: `idea_parts`): a sentence there is shown, a bare phrase is not.
MOMENT_FIRST = ("IDEA noticed | Ask what the graphics screens look like, since he offered.\n"
                "IDEA any | the black case")


def test_an_earlier_bare_idea_line_is_not_shown_as_an_example():
    """RED on c4581b2ef: no `idea_examples`. MUTATION: keep every IDEA line.
    The bare line is left out, not shown in another form: bench/697b's first
    rendering, "(a thing I meant to raise: ...)", was copied by the pass in
    place of IDEA lines."""
    got = history.idea_examples(PASS_OUT).splitlines()
    assert got == ["FEEL curious 0.6", PASS_OUT.splitlines()[2], "THOUGHT the shelf again."]
    assert "meant to raise" not in history.idea_examples(PASS_OUT)
    assert history.idea_examples(MOMENT_FIRST) == MOMENT_FIRST.splitlines()[0]
    assert history.idea_examples("NOTE nothing\nTHOUGHT x") == "NOTE nothing\nTHOUGHT x"


def test_the_pass_history_renders_it_and_the_row_is_untouched(store):
    """Through the history the pass is shown (`SessionHistory`), on its own
    `reachy-iv` rows: the bare line is not there; the `turns` row keeps every
    byte. MUTATION: drop `inner=` at `_entry` and the bare line is back."""
    iv = "reachy-iv"
    store.append("turns", {"session_id": iv, "role": "user", "source": "inner_life",
                           "run_id": "r697b", "text": "[inner life] think"}, writer="test")
    rid = store.append("turns", {"session_id": iv, "role": "assistant", "run_id": "r697b",
                                 "text": PASS_OUT}, writer="test")
    hist = history.SessionHistory(iv, block=1600)
    hist.append_rows(store.query("turns", where={"session_id": iv}, order="id asc"))
    text = hist.lines_text()
    assert "the Enterprise models" not in text
    assert "IDEA Which Enterprise is the Aztec one he calls his favourite? | any" in text
    assert store.query("turns", where={"id": rid}, limit=1)[0]["text"] == PASS_OUT
