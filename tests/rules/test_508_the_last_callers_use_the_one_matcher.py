"""BRIEF 508: the callers 504 left behind use the one subject matcher.

`personality.md` sections 4 (goals, interests) and 8 (subject pressure). 504
made ONE function say whether two texts are on one subject (`mind.subject.
match`, over word sets `match_words`) and moved four callers onto it; three
still decided "same subject" by their own rule:

  - `subject.turn_on` (500 (3): whether the goal line reaches a reply; 502's
    tail of held On-my-mind items): any ONE shared content word;
  - `goals.duplicates` (495: a newcomer that is a live goal again):
    `ECHO_BAR` of the larger word set, over `topics.words`;
  - `goals.same_ask` (497: a goal whose title is a live step, a question
    already waiting): half the stems and two, over `interests._stems`.

Now each calls the one matcher with the store's lexicon and answers with the
words it matched, which the rows carry. A turn against a subject (a long text
against a short one) is the matcher's one extra mode (`subject.turn_on_words`:
`match_words`, or every word of the shorter is in the longer, `VIA_WITHIN`)
-- 500's pressure read his turns half that way (`_his_on`) -- and 500's
pressure, 506's `own_line.carried` and both of `turn_on`'s callers share it.

THE WIRING UNDER TEST: `self_block._goal` (the lexicon from the rows it
already holds) -> `subject.turn_on`; `assembly` -> `blocks.
render_on_my_mind_on_turn` / `on_my_mind_on_turn_matched` (the store's
lexicon, `LiveBlockSource.subject_lexicon`); `goals._take_new` ->
`duplicates` / `same_ask` (`words`, `via` on the refused row);
`do_before_ask` -> `same_ask`; `own_line.carried` -> `turn_on_words`.

DOUBLES ONLY: plain dicts for the rows, a real `Store` under tmp_path where a
store is read. No model call. Every test here was SEEN TO FAIL on the pre-508
tree.
"""

from __future__ import annotations

import datetime as _dt
import inspect
import re
from pathlib import Path

import pytest
from brain.context import blocks
from brain.context import self_block as sb
from brain.social import own_line
from brain.store import Store

from mind import goals, subject
from tests.rules.test_504_one_subject_matcher import ALIASED_ROW, INTERESTS_ROW, PAIRS, _lex

REPO = Path(__file__).resolve().parents[2]


# ------------------------------------- 504's pairs: one answer everywhere


@pytest.mark.parametrize(("a", "b", "same"), PAIRS)
def test_the_last_three_callers_give_the_matchers_answer(a, b, same):
    lex = _lex(ALIASED_ROW)
    want = subject.match(a, b, lex)
    assert bool(want) is same, want

    # 500 (3) / 502: a turn against a subject.
    on = subject.turn_on(a, b, lexicon=lex)
    assert bool(on) is same, on
    if same:
        assert on.words == want.words and on.via == want.via, on

    # 495: a newcomer that is a live goal again.
    dup = goals.duplicates(a, [b], lexicon=lex)
    assert bool(dup) is same, dup
    if same:
        assert dup.words == want.words, dup

    # 497: the same ask.
    ask = goals.same_ask(a, [b], lexicon=lex)
    assert bool(ask) is same, ask
    if same:
        assert ask.words == want.words, ask


def test_a_turn_against_a_subject_joins_when_the_shorter_is_inside_the_longer():
    """The one extra mode: a long text against a short one. Neither "roon" nor
    "plant" is distinctive in an empty store, but every word of the shorter
    is in the longer, whichever side the turn is."""
    long_turn = "I was playing music through Roon all evening"
    found = subject.turn_on(long_turn, "Roon", lexicon=subject.EMPTY)
    assert found and found.words == ("roon",) and found.via == subject.VIA_WITHIN, found
    assert not subject.match(long_turn, "Roon", subject.EMPTY), \
        "PIN: match alone needs two shared words or a distinctive one"
    short = subject.turn_on("which plants are these?", "Learn the names of the plants",
                            lexicon=subject.EMPTY)
    assert short and short.words == ("plant",), short
    assert not subject.turn_on("I was playing music records all evening", "Roon music",
                               lexicon=subject.EMPTY), "one shared word is not enough"


# -------------------------------------------------------- the rows carry it


def _sources():
    return {"i1": {"kind": goals.CITE_TURN, "ref": "turn:1", "text": "I bought sleeves today."}}


def _take(state, item, lex, waiting=()):
    counts = {"minted": 0, "matched": 0, "uncited_archived": 0, "meta_refused": 0}
    refused: list[dict] = []
    goals._take_new(state, [{"cites": ["i1"], "about": "him", **item}], _sources(),
                    allowed=1, counts=counts, refused=refused, now=2_000_000.0,
                    waiting=waiting, lexicon=lex)
    return counts, refused


def test_a_duplicate_goal_is_refused_on_the_words_matched():
    """"Dragon Shield sleeves" is the matte sleeve goal again by the store's
    distinctive "sleeve". RED on pre-508: one word of three shared was under
    `ECHO_BAR`, so a second sleeve goal was minted."""
    state = goals.empty_state()
    assert goals.mint(state, title="Identify the matte sleeve brand", now=1_999_000.0,
                      next_step="Look up matte sleeve brands.")
    counts, refused = _take(state, {"title": "Which Dragon Shield sleeves he trusts",
                                    "next_step": "Look up Dragon Shield reviews."}, _lex())
    assert counts["minted"] == 0, (counts, refused)
    assert refused[-1]["why"] == goals.REFUSED_DUPLICATE, refused
    assert refused[-1]["words"] == ["sleev"], refused
    assert refused[-1]["via"] == subject.VIA_DISTINCT, refused


def test_a_goal_that_is_a_live_step_and_an_asked_question_carry_the_words():
    state = goals.empty_state()
    assert goals.mint(state, title="Learn his coffee", now=1_999_000.0,
                      next_step="Ask Ryan which Dragon Shield sleeves he trusts.")
    _, refused = _take(state, {"title": "Dragon Shield sleeve trust",
                               "next_step": "Look it up."}, subject.EMPTY)
    assert refused[-1]["why"] == goals.REFUSED_STEP_OF_GOAL, refused
    assert refused[-1]["words"] == ["dragon", "shield", "sleev", "trust"], refused

    state = goals.empty_state()
    _, refused = _take(state, {"title": "Card storage",
                               "next_step": "Ask Ryan about the matte sleeve brand."},
                       _lex(), waiting=["Ask Ryan whether Dragon Shield sleeves hold up."])
    assert refused[-1]["why"] == goals.REFUSED_ASKED, refused
    assert refused[-1]["words"] == ["sleev"], refused


def test_a_step_already_waiting_is_judged_by_the_matcher():
    """`do_before_ask`: a question waiting on the distinctive word is not
    written again. RED on pre-508: one shared stem was under `ASK_MIN_SHARED`."""
    step, own, why = goals.do_before_ask(
        "Ask Ryan about the matte sleeve brand.", "Look up matte sleeve brands.", True,
        ["Ask Ryan whether Dragon Shield sleeves hold up."], lexicon=_lex())
    assert why == goals.ASKED_ALREADY, (step, own, why)


# ------------------------------------------------------ the turn's callers


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-508.db") as handle:
        yield handle


def _goal_rows(store, title: str):
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=1_999_000.0, next_step="Look it up.")
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=2_000_000.0)
    return goals.load(store)


def test_the_goal_line_reaches_a_turn_by_the_matcher(store):
    """The focus goal is the tribble card. "card" is carried by three of the
    store's subjects, so a turn on the Common Land card is not on it. RED on
    pre-508: one shared word gave the goal line to that turn."""
    #: BRIEF 943 (d): the Self block reads the goals' standing row.
    rows = {"mind.standing.goals": _goal_rows(store,
                                              "identify the tribble card in magic gathering"),
            "mind.interests": INTERESTS_ROW}
    line = "Working toward: identify the tribble card in magic gathering"

    def shown(turn: str) -> bool:
        return any(ln.startswith(line) for ln in sb.compose(
            {**rows, sb.TURN_TEXT_KEY: turn}, now=2_000_000.0))

    assert shown("Did you see the tribble one?")
    assert not shown("Which one is the Common Land card?")


def test_the_held_tail_gives_a_turn_only_what_the_matcher_joins():
    held = (("curiosity.a", "Which Tribble Card printing is rarest?"),
            ("curiosity.b", "Are the Dragon Shield sleeves worth it?"))
    turn = "Which one is the Common Land card?"
    lex = _lex()
    assert blocks.render_on_my_mind_on_turn(held, turn, lexicon=lex) == "", \
        "RED on pre-508: one shared word ('card') gave him the tribble item"
    sleeves = "I bought matte sleeves today."
    assert "Dragon Shield" in blocks.render_on_my_mind_on_turn(held, sleeves, lexicon=lex)
    assert blocks.on_my_mind_on_turn_matched(held, sleeves, lexicon=lex) == [
        {"key": "curiosity.b", "words": ["sleev"], "via": subject.VIA_DISTINCT}]


def test_the_live_source_hands_the_tail_the_stores_lexicon(store):
    from brain.context.assembly import LiveBlockSource
    from mind.common import write_state

    write_state(store, subject.INTERESTS_STATE, INTERESTS_ROW, writer="test.508")
    assert LiveBlockSource(store).subject_lexicon() == subject.lexicon(store)


def test_own_lines_subject_check_is_the_turn_mode():
    """506's carried: his turn that names the whole of a short line is on it.
    RED on pre-508: `match_words` alone needed two shared words."""
    row = {"said": "Roon?", "at": 1_000.0}
    ts = _dt.datetime.fromtimestamp(row["at"] + 10.0, _dt.UTC).isoformat()
    turns = [{"role": "user", "source": "voice", "ts": ts,
              "text": "I was playing music through Roon all evening"}]
    assert own_line.carried(row, turns, lexicon=subject.EMPTY) == (True, "")


# ------------------------------------------------- no fourth implementation


def test_no_caller_keeps_its_own_subject_rule():
    goals_src = (REPO / "mind/src/mind/goals.py").read_text()
    for gone in ("def _ask_stems", "ASK_BAR", "ASK_MIN_SHARED", "_ASK_FRAME"):
        assert gone not in goals_src, gone
    dup = inspect.getsource(goals.duplicates)
    assert "ECHO_BAR" not in dup and "topics.words" not in dup, dup
    assert "subject.match" in dup
    assert "subject.same_question" in inspect.getsource(goals.same_ask)
    subject_src = (REPO / "mind/src/mind/subject.py").read_text()
    for gone in ("def on_subject", "def _his_on", "QUESTION_MIN_SHARED", "\nMIN_SHARED"):
        assert gone not in subject_src, gone
    for rel in ("brain/src/brain/social/own_line.py", "mind/src/mind/subject.py"):
        src = (REPO / rel).read_text()
        assert not re.search(r"not subject\.match_words\(mine", src), rel
    assert "turn_on_words" in inspect.getsource(own_line.carried)
