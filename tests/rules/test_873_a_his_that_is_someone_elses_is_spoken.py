"""Brief 873: a "his" that is someone else's is spoken.

660's `third_person` refused a line for a "he", "him" or "his" its context had
not used, knowing nobody else the line could mean. Live, 12-07 15:51Z: two
true news tellings on La Monte Young ("His Trio for Strings ...") were withheld
as speaking of Ryan in the third person. The rule now refuses only where the
pronoun can be HIS: a line that names someone or something else before it (a
name in the line that is not his or the robot's, a name of the item's grounds,
a person it knows) is not `third_person`, and an unprompted line's context is
the item it tells, its grounds included.

The seven lines are real (planning's fixtures873, from the ledger), each with
its logged context: the agenda item's `want` (the note it was handed), its
`origin`, `who` and `cause`, and for the afterthoughts the turn it followed.
No store, no model, no sleep.
"""

from __future__ import annotations

import pytest
from brain.social import l4
from brain.turn import afterthought as at_mod

THIRD = "third_person"

# --- the four live refusals (l4's unprompted lines): each must PASS ---------
LIVE = {
    8003458: {
        "line": "[EMOTION:curious] Hey Ryan — who's this John Funk you asked if I "
                "remembered? I've been turning it over and I can't find where you know "
                "him from.",
        "who": "", "origin": "topic",
        "want": "Who is the Jon/John Funk Ryan asked if I remembered, and how does he "
                "know him? -- what I've found: The correction itself is thinner than I'd "
                "been treating it. The only record of i; The only other public Jon Funk "
                "in BC is a Wushu BC banquet photo on Facebook, al",
        "cause": "topic:-:curiosity who is the jon john funk ryan asked if",
    },
    8204250: {
        "line": "Hey, I read that Jack Watkins never went back to the stage after Zulu "
                "— just walk-ons in one apprenticeship in 1953 — so nobody alive "
                "saw him as a leading man on stage. Did you ever see him live, or was he "
                "always a screen thing for you? [EMOTION:curious]",
        "who": "id:Ryan", "origin": "curiosity",
        "want": "His stage work was confined to his 1953 apprenticeship at Horsham "
                "(assistant stage manager, walk-ons including Hindley in Wuthering "
                "Heights); after Zulu he worked almost entirely in film and never "
                "returned to the stage as a star, so there is no living audience member "
                "who saw him as a leading man on stage.",
        "cause": "curiosity:id:Ryan:curiosity did you ever see michael caine on stag",
    },
    9040422: {
        "line": "Hey Ryan, sad one for the music news this morning — La Monte Young "
                "died Friday at 91, peacefully at home in New York. His *Trio for "
                "Strings* from 1958 basically started minimalism before Reich or Glass "
                "got to it. [EMOTION:sad]",
        "who": "", "origin": "found",
        "want": "What I looked up after we talked: La Monte Young died Dec 4 2026 at 91, "
                "peacefully at home in New York of natural causes, confirmed by Jung Hee "
                "Choi of the Mela organisation he co-founded in 1985. His Trio for "
                "Strings (1958) predates Reich, Glass and Riley; The Well-Tuned Piano "
                "evolves permanently; Dream House is his d",
        "cause": "found:-:44cbd5c2de8b la monte young died dec 4 2026 at 9",
    },
}
LIVE["9040422b"] = dict(
    LIVE[9040422],
    line="Hey Ryan, I looked something up after we talked. La Monte Young died Friday "
         "at 91, peacefully at home in New York. His Trio for Strings in 1958 came "
         "before Reich, Glass and Riley. [EMOTION:sad]")


def _item(case: dict, **more) -> dict:
    return {"subject": "", "note": case["want"], "why": "", "cause": case["cause"],
            "who": case["who"], **more}


@pytest.mark.parametrize("ledger_id", list(LIVE))
def test_the_four_live_refusals_are_spoken_with_their_item(ledger_id):
    case = LIVE[ledger_id]
    assert l4.unspeakable(case["line"], **_item(case)) == "", case["line"]


@pytest.mark.parametrize("ledger_id", list(LIVE))
def test_the_four_live_refusals_name_someone_else_in_the_line_alone(ledger_id):
    """Without the item at all, each names the man the pronoun follows."""
    case = LIVE[ledger_id]
    assert l4.unspeakable(case["line"], who=case["who"]) != THIRD, case["line"]


# --- the three afterthought lines (660's drop) ------------------------------
ANIME = ("You mentioned earlier that you want to understand his taste in hypothetical "
         "anime; does this experiment relate to that interest?")
ANIME_HEARD = ("It's kind of the whole experiment to see if there is, you know, uh "
               "something else inside you.")
BING = ("Did the Bing Bong doubled his deck badly or work out, since a relic that copies "
        "everything can clog a deck as easily as power it?")
BING_HEARD = "You're kind of like a bing-bong robot."
BRIEFING = "Is the briefing for Ryan the reason you were asking now?"
BRIEFING_HEARD = "But why are you asking now?"


def test_the_bing_bong_doubled_his_deck_is_spoken():
    assert at_mod.drop_reason(BING, "", who="Ryan", heard=BING_HEARD) != THIRD


def test_guard_his_taste_in_hypothetical_anime_is_still_refused():
    assert at_mod.drop_reason(ANIME, "", who="Ryan", heard=ANIME_HEARD) == THIRD


def test_guard_the_briefing_for_ryan_said_to_him_is_still_refused():
    assert at_mod.drop_reason(BRIEFING, "", who="Ryan", heard=BRIEFING_HEARD) == THIRD


# --- the synthetic four -----------------------------------------------------
def test_guard_ryan_said_his_knee_hurt_said_to_him_is_refused():
    line = "Ryan said his knee hurt; is it any better today?"
    assert at_mod.third_person(line, who="Ryan")
    #: l4's thinking filter reads "Ryan said" first; the third-person check
    #: itself, with an item that names nobody else, still refuses it.
    assert at_mod.third_person(line, context="the knee", who="Ryan", known=("ryan",))
    assert at_mod.drop_reason(line, "", who="Ryan", heard="My knee hurts.") == THIRD
    #: His own name before "his" is his, whoever else it knows.
    assert at_mod.third_person("Did Ryan finish his tea?", who="Ryan",
                               known=("ryan", "allison"))


def test_guard_allison_then_she_passes_where_it_did():
    line = "Did Allison say she liked the soup you made?"
    assert l4.unspeakable(line, subject="allison soup", who="id:Ryan") == ""
    assert not at_mod.third_person(line, who="Ryan")


def test_guard_no_other_name_and_he_is_still_refused():
    for line in ("He's up early, and I found the track.",
                 "Is he still thinking about the track?"):
        assert l4.unspeakable(line, subject="found the track", who="id:Ryan") == THIRD


def test_a_pronoun_carried_only_by_the_items_grounds_passes():
    """The grounds name the man before their "his" (ruling (1))."""
    line = "I read that his last record came out in March. Have you heard it?"
    grounds = ["found: the last record of Nick Drake came out in March; his label "
               "confirmed it"]
    item = {"subject": "the last record", "who": "id:Ryan"}
    #: The note (the item's want) carries it ...
    assert l4.unspeakable(line, note=grounds[0], **item) == ""
    #: ... and so do the grounds alone, as `words` notes them.
    assert l4.unspeakable(line, grounds=grounds[0], **item) == ""


def test_a_person_it_knows_named_first_in_the_sentence_is_someone_else():
    """The people store: a sentence-initial name is no capitalised word of the
    line's own, but a person it knows is someone else."""
    line = "Allison said she'd bring her brother; is he still coming over?"
    assert at_mod.third_person(line, who="Ryan")
    assert not at_mod.third_person(line, who="Ryan", known=frozenset({"allison"}))
    assert l4.unspeakable(line, subject="allison brother coming",
                          who="id:Ryan", known=frozenset({"allison"})) == ""


def test_the_robots_own_name_names_nobody_else():
    assert at_mod.third_person("Do you think Reachy should tell him?", who="Ryan")


# --- the wiring: the hold's terminal reads the item, its grounds, who it knows
def test_check_run_reads_the_grounds_and_the_people_it_knows():
    run_id = "test-873-run"
    line = "Allison said she'd bring her brother; is he still coming over?"
    try:
        l4._note_context(run_id, {"subject": "allison brother coming", "note": "",
                                  "why": "", "cause": "", "who": "id:Ryan",
                                  "greeting": False, "grounds": ""})
        assert l4.check_run(run_id, line) == THIRD
        l4._forget_run(run_id)
        l4._note_context(run_id, {"subject": "allison brother coming", "note": "",
                                  "why": "", "cause": "", "who": "id:Ryan",
                                  "greeting": False, "grounds": ""})
        l4._KNOWN[run_id] = frozenset({"allison"})
        assert l4.check_run(run_id, line) == ""
    finally:
        l4._forget_run(run_id)
    assert run_id not in l4._KNOWN


def test_known_is_read_off_the_loop_by_the_precheck(monkeypatch):
    from brain.social import known_names

    seen = {}

    def read(store, *, room, robot_names):
        seen["robot"] = tuple(robot_names)
        return frozenset({"allison"})

    monkeypatch.setattr(known_names, "read", read)
    run_id = "test-873-pre"
    try:
        l4._note_context(run_id, {"subject": "s", "note": "", "why": "", "cause": "",
                                  "who": "id:Ryan", "greeting": False, "grounds": ""},
                         object())
        l4._note_known(run_id)
        assert l4._KNOWN[run_id] == frozenset({"allison"})
        assert "Reachy" in seen["robot"]
    finally:
        l4._forget_run(run_id)


# --- planning's ruling on 873: the grounds' "he" counts only after a name ---
CONNECT_LINE = ("I keep wondering what he meant when he asked what could embarrass him. "
                "Was it the no I gave?")
CONNECT_WANT = ("he asks what could embarrass him after I said no; I want to know "
                "whether he was teasing or hurt by it")


def test_a_connect_line_on_grounds_worded_about_him_is_still_refused():
    """Ruling (2): the grounds call Ryan "he" and name nobody else, so their
    pronoun is his and excuses nothing."""
    item = {"subject": "what could embarrass him", "note": CONNECT_WANT, "why": "",
            "cause": "connect:id:Ryan:connect he asks what could embarrass him",
            "who": "id:Ryan"}
    assert l4.unspeakable(CONNECT_LINE, **item) == THIRD
    assert l4.unspeakable(CONNECT_LINE, grounds=CONNECT_WANT,
                          **{**item, "note": ""}) == THIRD


def test_the_la_monte_young_grounds_name_him_before_his_and_let_it_through():
    """Ruling (3): the found row names La Monte Young before its "his", so a
    line that names nobody passes on the grounds alone."""
    want = LIVE[9040422]["want"]
    line = "I read his Trio for Strings came before minimalism had a name."
    assert at_mod.names_another(want, who="Ryan")
    assert l4.unspeakable(line, subject="", note=want, who="", cause="") == ""
