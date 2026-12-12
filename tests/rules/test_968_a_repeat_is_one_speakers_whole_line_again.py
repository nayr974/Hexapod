"""BRIEF 968: a repeat is one speaker's whole line said again.

The worker's read of 12-12 03:21Z: 216 noticing passes since 18:47Z 12-11,
20 showed a `[same words as line k]` mark, and of the nine distinct marks
ONE was a true repeat. `number_talk` gave the mark by `same_utterance` (703's
rule for an overheard partial of his turn) applied both ways across any
speaker: true when the shorter line's words sit inside the longer, or 0.75 of
the SHORTER line's words are among the other's. So "What?" was "the same
words" as "What are you doing?", "No, no." as his servo line, and his "I'd
rather." as the robot's quote of it.

Now the mark is given only between lines of the same side and speaker, on
0.75 of EACH line's words, with no substring clause. 703's
`without_his_echo` keeps its own one-way rule (its tests are untouched).

The lines are the nine live ones (turn ids as on the rows). PURE: no store,
no model.
"""

from __future__ import annotations

from mind.common import HIS_NAME

from tests.rules.test_457_the_subconscious_notices import sc


def his(tid: int, words: str):
    mod = sc()
    return mod.Said(tid, f"{HIS_NAME} (spoken): {words}", at=float(tid), words=words,
                    who=HIS_NAME, how="spoken", side=mod.SIDE_HIS)


def mine(tid: int, words: str):
    mod = sc()
    return mod.Said(tid, f"me (my reply): {words}", True, float(tid), words=words,
                    who=mod.ME, how=mod.HOW_REPLY, side=mod.SIDE_MINE)


def other(tid: int, who: str, words: str):
    mod = sc()
    return mod.Said(tid, f"{who} (spoken): {words}", at=float(tid), words=words,
                    who=who, how="spoken", side=mod.SIDE_OTHER)


def marks(talk) -> dict[int, list[int]]:
    """Each numbered line's mark, as the line numbers it names."""
    mod = sc()
    out = {}
    for s in sc().number_talk(talk):
        tail = s.line.rsplit(f"[{mod.SAME_MARK} ", 1)
        out[s.n] = ([int(k) for k in tail[1].rstrip("]").split(", ")]
                    if len(tail) == 2 else [])
    return out


def test_a_short_line_of_his_is_not_a_longer_one_holding_it():
    """t63029 "What?" was marked against t63015 and t63028; t62686 against
    t62684 "No, no." -- each the same speaker, a short line inside a longer."""
    assert marks([his(63015, "What are you doing?"),
                  his(63028, "You know what I think, Reachy?"),
                  his(63029, "What?")]) == {1: [], 2: [], 3: []}
    assert marks([his(62684, "No, no."),
                  his(62686, "Oh no, it's your replacement antenna servos.")]) \
        == {1: [], 2: []}


def test_he_finishes_his_sentence_and_it_is_not_a_repeat():
    """t62599 "I'd rather you be loud." was marked against t62597 "I'd
    rather." (and the robot's reply t62596): the same speaker finishing."""
    assert marks([mine(62596, "Go on, what would you rather?"),
                  other(62597, "speaker_1", "I'd rather."),
                  other(62599, "speaker_1", "I'd rather you be loud.")]) \
        == {1: [], 2: [], 3: []}


def test_the_robots_quote_of_his_words_is_not_a_repeat():
    """t62598, the robot quoting him, and t62887 answering an overheard
    "Hello.": another side's line is never the same words."""
    assert marks([other(62597, "speaker_1", "I'd rather."),
                  mine(62598, "Well, finish the sentence, then. You've got me "
                              "hanging on 'I'd rather.'")]) == {1: [], 2: []}
    assert marks([other(62885, "someone else", "Hello."),
                  mine(62887, "Ha, no -- I'm right here. You said hello and I answered.")]) \
        == {1: [], 2: []}


def test_his_words_said_back_by_the_robot_are_not_marked():
    """Even word for word: a mark is one speaker repeating, not an echo."""
    assert marks([mine(1, "That's the blue mug again."),
                  his(2, "That's the blue mug again.")]) == {1: [], 2: []}


def test_a_line_said_twice_by_one_speaker_is_marked():
    assert marks([his(1, "how do I tune the low string?"),
                  mine(2, "Turn the peg slowly while it rings."),
                  his(3, "How do I tune the low string"),
                  mine(4, "Turn the peg slowly while it rings."),
                  his(5, "how do I tune the low string?")]) \
        == {1: [], 2: [], 3: [1], 4: [2], 5: [1, 3]}


def test_one_misheard_word_in_a_repeat_still_holds_both_ways():
    """0.75 of EACH line: one word of five changed is 0.8 both ways."""
    assert marks([his(1, "Reachy, what's going on, buddy?"),
                  his(2, "Preachy, what's going on, buddy?")]) == {1: [], 2: [1]}


def test_the_robots_near_repeat_is_under_the_share_on_its_shown_words():
    """t62677 against t62671, the one true repeat, on the words the read
    showed: 6 of 10 and 6 of 9 shared, under 0.75 either way, so it is NOT
    marked under the both-ways rule (stated in the 968 hand-back)."""
    assert marks([mine(62671, "It's small and black with one round silver thing"),
                  mine(62677, "It's a small black box with a round silver front")]) \
        == {1: [], 2: []}


def test_703s_overheard_partial_rule_is_its_own():
    """`same_utterance` stays one way with its substring clause."""
    mod = sc()
    assert mod.same_utterance("What?", "What are you doing?")
    assert not mod.same_line(his(1, "What?"), his(2, "What are you doing?"))
