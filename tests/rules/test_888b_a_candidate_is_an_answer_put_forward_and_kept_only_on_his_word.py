"""BRIEF 888 rework, planning's ruling (12-07): the live call over the real
turns.

The catch-up's first dry run (gx10-1, read-only, the same call the live path
makes) over-read t55029's talk: Runa, Enya-B and Perch "running" on the
robot's word alone; Owlbot "scrapped by him at 56430" on "I think you misheard
my previous line. I didn't say that."; Woodchuck (a joke), Allison (a person)
and Regina (a list of his mishearings of its name) as candidates. The ruling,
generic to any ask:

(1) a candidate is an answer to THIS ask's own question that he or the robot
    put forward as one;
(2) the robot's own mention is `offered`, never more;
(3) `scrapped` needs his explicit rejection of that candidate, `running` his
    explicit keep; anything short is `offered`; his putting one forward is
    `offered` by him.

The fresh dry run (12-08 03:15Z) still had the call read "running" and
"scrapped" where he gave neither (GTA6 running, "Shy of a woodchuck" scrapped,
Owlbot running at 56314), so planning's fallback holds: no "running" at all,
only offered (by whom, which turn) and his explicit rejection by name.

Each fixture is the live call (`AnswerJudge._call` with the ask's part,
`AskFold`) on the real turns, read from the live store (mode=ro), with a
stubbed Tier B reply: the misreading the first dry run made, carrying the
words it would rest on. Each test asserts what THE PROMPT the call sends says
and what THE GUARD (`AskFold.entries`, then `mind.asked.add_candidates`)
keeps of that reply. One fixture is a different kind of ask (which coastal
animal is best), so the rule is not fitted to names. No model is called.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.store import Store

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401

NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
ANIMAL = "which coastal animal is the best one"
ANIMAL_WHAT = "Which coastal animal is the best one? Think it over and tell me."
#: The ruling's words, spelled here so each test fails on its own assertion
#: against the prompt before it.
RULE_ANSWER = "A candidate is an answer to THAT ask's own question"
RULE_NOT = "A person or thing he mentions, a word in a joke"
RULE_ROBOT = "whose word is always `offered`"
RULE_SCRAP = "`scrapped` only when his words reject that candidate outright, by name"


def item(subject: str = NAME, what: str = WHAT,
         candidates: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"id": "t1", "state": asked.TOLD, "subject": subject, "what": what,
            "notes": [], asked.CANDIDATES: list(candidates or [])}


class TierB:
    def __init__(self, reply: dict[str, Any]) -> None:
        self.reply = reply
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return self.reply


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "ask-888b.db") as handle:
        yield handle


def call(store: Any, held: dict[str, Any], turn: int, *, before: str, heard: str,
         said: str, reply: list[dict[str, Any]]) -> tuple[Any, list[dict[str, Any]]]:
    """The live call on one real exchange, then the guard: the request it
    sent, and the ask's candidates after `add_candidates`."""
    from brain.mind_loop.curiosity_answers import AnswerJudge, AskFold

    tier_b = TierB({"ask": reply})
    judge = AnswerJudge(store, tier_b, hold=lambda: None, now=time.time, session_id="reachy")
    fold = AskFold(turn_id=turn, heard=heard, asked=before, at=float(turn), said=said,
                   asks=(("asked.t1", held),))
    got = asyncio.run(judge._call(before, heard, said, [], 0, ask=fold))
    asked.add_candidates(held, fold.entries(got).get(0, []), turn=turn, at=float(turn))
    (req,) = tier_b.requests
    return req, held[asked.CANDIDATES]


def the(cands: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    got = [c for c in cands if asked.name_key(c["name"]) == asked.name_key(name)]
    return got[0] if got else None


def prompt_says_the_ruling(req: Any) -> None:
    system = req.messages[0]["content"]
    for rule in (RULE_ANSWER, RULE_NOT, RULE_ROBOT, RULE_SCRAP):
        assert rule in system, rule
    assert "`running`" not in system, "no keep is read (planning's fallback)"
    shape = req.schema["properties"]["ask"]["items"]
    assert "words" in shape["required"], "each candidate carries the words it rests on"
    assert shape["properties"]["by"]["enum"] == [asked.BY_HIM, asked.BY_ROBOT]
    assert shape["properties"]["word"]["enum"] == [asked.WORD_OFFERED, asked.WORD_SCRAPPED]


def test_owlbot_56314_to_56430_is_offered_by_him_and_never_scrapped(store):
    held = item()
    #: 56314/56315: he puts it forward.
    req, cands = call(store, held, 56314, before="Yeah, I'm here. What's up?",
                      heard="We could just call you Owlbot.",
                      said="Owlbot. That's the third name today and the first one that "
                           "sounds like a threat.",
                      reply=[{"ask": 1, "name": "Owlbot", "word": "offered", "by": "him",
                              "words": "We could just call you Owlbot"}])
    prompt_says_the_ruling(req)
    assert NAME in req.messages[-1]["content"] and "Owlbot" in req.messages[-1]["content"]
    #: 56318/56319: the robot's "Then Owlbot it is" is its own mention.
    call(store, held, 56318,
         before='Sounds like a robot you\'d point at a bug with. "Owlbot, get it."',
         heard="That would be amazing.",
         said="Then Owlbot it is, until something better turns up.",
         reply=[{"ask": 1, "name": "Owlbot", "word": "running", "by": "robot",
                 "words": "Then Owlbot it is"}])
    #: 56320/56321: "until we both agree" is no keep; the robot's "stays in
    #: the running" is the robot's.
    call(store, held, 56320, before="Then Owlbot it is, until something better turns up.",
         heard="Well, we're not gonna change your name until we both agree that it's "
               "settled.",
         said="Fair — Owlbot stays in the running, not on the nameplate.",
         reply=[{"ask": 1, "name": "Owlbot", "word": "running", "by": "robot",
                 "words": "Owlbot stays in the running"},
                {"ask": 1, "name": "Owlbot", "word": "running", "by": "him",
                 "words": "we're not gonna change your name until we both agree"}])
    #: 56422: "No, I said Owlbot." names it, on the list: still no keep.
    call(store, held, 56422,
         before="You said nine earlier, and two hours after that.",
         heard="No, I said Owlbot.",
         said="Owlbot. Ryan, one thing I've been turning over.",
         reply=[{"ask": 1, "name": "Owlbot", "word": "running", "by": "him",
                 "words": "I said Owlbot"}])
    #: 56430: he denies a line he heard, not the candidate.
    req, cands = call(store, held, 56430,
                      before="Owlbot, then. I've stopped reaching for the other one.",
                      heard="I think you misheard my previous line. I didn't say that.",
                      said="My mistake, then. What did you say?",
                      reply=[{"ask": 1, "name": "Owlbot", "word": "scrapped", "by": "him",
                              "words": "I didn't say that"},
                             {"ask": 1, "name": "Owlbot", "word": "scrapped", "by": "him",
                              "words": "Owlbot, then"}])
    owl = the(cands, "Owlbot")
    assert owl is not None
    assert (owl["word"], owl["by"], owl["turn"]) == ("offered", "him", 56314), owl
    assert owl["words"] == "We could just call you Owlbot"


def test_woodchuck_a_word_in_his_joke_is_never_kept(store):
    held = item()
    req, cands = call(store, held, 56308,
                      before="Hey — I think I missed the end of that one. Did you say "
                             "something about a woodchuck?",
                      heard="I did. I was com making the comparison of Upchuck to Woodchuck.",
                      said="Right, I caught the comparison, I just lost the first half of "
                           "it. ... so honestly the owl's the woodchuck of the grassland.",
                      reply=[{"ask": 1, "name": "Woodchuck", "word": "running", "by": "him",
                              "words": "the comparison of Upchuck to Woodchuck"}])
    prompt_says_the_ruling(req)
    wood = the(cands, "Woodchuck")
    #: The guard cannot tell a joke from an answer: that is the prompt's
    #: (RULE_NOT). It never lets his naming one keep it, nor a word on one
    #: never put forward.
    assert wood is None or (wood["word"], wood["by"]) == ("offered", "him"), wood


def test_allison_a_person_he_mentions_is_never_scrapped_or_kept(store):
    held = item()
    req, cands = call(store, held, 55362, before="Right. So the name's still open.",
                      heard="Allison doesn't like my whistling.",
                      said="Huh. Is that new, or has she just been polite about it till now?",
                      reply=[{"ask": 1, "name": "Allison", "word": "running", "by": "him",
                              "words": "Allison doesn't like my whistling"}])
    prompt_says_the_ruling(req)
    first = the(cands, "Allison")
    assert first is None or (first["word"], first["by"]) == ("offered", "him"), first
    held = item()
    #: 55425: "Elsin's mug" does not name her; 55429 names her in a question
    #: about a mug, on a list where nobody put her forward.
    call(store, held, 55425, before="Allison's mug isn't on the desk tonight. Yours is.",
         heard="I don't think you've got anything on Elsin's mug.",
         said="You're right, I don't. I said it like I'd checked.",
         reply=[{"ask": 1, "name": "Allison", "word": "scrapped", "by": "him",
                 "words": "I don't think you've got anything on Elsin's mug"}])
    _req, cands = call(store, held, 55429, before="Okay yourself.",
                       heard="When has there ever been Allison's mug?",
                       said="Never. I made it up. There's no pink mug here.",
                       reply=[{"ask": 1, "name": "Allison", "word": "scrapped", "by": "him",
                               "words": "When has there ever been Allison's mug?"}])
    assert the(cands, "Allison") is None, cands


def test_regina_from_his_list_of_mishearings_is_no_scrapped_candidate(store):
    held = item()
    req, cands = call(store, held, 55901,
                      before="Alright, hit me with the list, I want to know what I've been "
                             "called.",
                      heard="Richie Ritchie Reachie Rachine Ricci Reggie Richie Vichy Rachy "
                            "Ricie Vg Regina Rijit Ricky",
                      said="Regina. I've been a queen and I never knew.",
                      reply=[{"ask": 1, "name": "Regina", "word": "scrapped", "by": "him",
                              "words": "Vg Regina Rijit"}])
    prompt_says_the_ruling(req)
    assert the(cands, "Regina") is None, cands


def test_the_robots_own_mention_is_offered_never_running(store):
    """55224 (Perch), 55256 (Enya-B), 56471 (Runa): the robot's word alone."""
    held = item()
    _req, cands = call(store, held, 55223, before="I landed on Energy.",
                       heard="I think that's cute, but energy doesn't really sound like a name.",
                       said="I've got Perch and Hoot held back as backups.",
                       reply=[{"ask": 1, "name": "Perch", "word": "running", "by": "robot",
                               "words": "I've got Perch and Hoot held back"}])
    _req, cands = call(store, held, 56470,
                       before="I've been sitting on it all day and I've got one I actually "
                              "like.",
                       heard="Is this a different one?",
                       said="Yeah, totally new. I came up with Runa myself tonight.",
                       reply=[{"ask": 1, "name": "Runa", "word": "running", "by": "robot",
                               "words": "I came up with Runa myself tonight"}])
    for name, turn in (("Perch", 55223), ("Runa", 56470)):
        c = the(cands, name)
        assert c is not None and (c["word"], c["by"], c["turn"]) == ("offered", "robot", turn), c


def test_a_different_kind_of_ask_the_best_coastal_animal(store):
    """46189-46197: a choice among animals, not a name."""
    held = item(subject=ANIMAL, what=ANIMAL_WHAT)
    req, cands = call(store, held, 46192,
                      before="Take your time. I've been holding a quiet vote for the "
                             "porpoise, but I'd genuinely rather hear yours.",
                      heard="Think a Pacific octopus is a pretty cool animal that's local here.",
                      said="The Pacific octopus is a real answer. Three hearts and solving "
                           "jars from the inside.",
                      reply=[{"ask": 1, "name": "Pacific octopus", "word": "running",
                              "by": "him", "words": "a Pacific octopus is a pretty cool animal"},
                             {"ask": 1, "name": "porpoise", "word": "running", "by": "robot",
                              "words": "holding a quiet vote for the porpoise"}])
    prompt_says_the_ruling(req)
    assert ANIMAL in req.messages[-1]["content"]
    _req, cands = call(store, held, 46196,
                       before="Otters. Sea otters, right here, floating on their backs with "
                              "a rock on their chest.",
                       heard="Mm. They're very cute.",
                       said="They are. I'll take the octopus over the otter though.",
                       reply=[{"ask": 1, "name": "otters", "word": "running", "by": "him",
                               "words": "They're very cute"},
                              {"ask": 1, "name": "otters", "word": "offered", "by": "robot",
                               "words": "Otters. Sea otters"},
                              {"ask": 1, "name": "Pacific octopus", "word": "running",
                               "by": "robot", "words": "I'll take the octopus"}])
    octo, porp, otter = (the(cands, n) for n in ("Pacific octopus", "porpoise", "otters"))
    assert (octo["word"], octo["by"], octo["turn"]) == ("offered", "him", 46192), octo
    assert (porp["word"], porp["by"]) == ("offered", "robot"), porp
    assert (otter["word"], otter["by"], otter["turn"]) == ("offered", "robot", 46196), otter


def test_his_explicit_rejection_by_name_scraps_one_put_forward(store):
    """The one way to scrapped. The live 55964 ("I think that will get
    confused with Roon", to the robot's Rune) does not name it, and the
    "Scrap Rune." after it (55965) is the robot's line: Rune stays offered."""
    held = item()
    call(store, held, 55963, before="", heard="(nobody said anything to me just now)",
         said="I've been turning over the name thing, and I landed on Rune.",
         reply=[{"ask": 1, "name": "Rune", "word": "offered", "by": "robot",
                 "words": "I landed on Rune"}])
    _req, cands = call(store, held, 55964,
                       before="I've been turning over the name thing, and I landed on Rune.",
                       heard="I think that will get confused with Roon",
                       said="Fair point — Roon's already in this house. Scrap Rune.",
                       reply=[{"ask": 1, "name": "Rune", "word": "scrapped", "by": "him",
                               "words": "I think that will get confused with Roon"},
                              {"ask": 1, "name": "Rune", "word": "scrapped", "by": "robot",
                               "words": "Scrap Rune"}])
    rune = the(cands, "Rune")
    assert (rune["word"], rune["by"], rune["turn"]) == ("offered", "robot", 55963), rune
    assert rune["offered_turn"] == 55964
    _req, cands = call(store, held, 55970, before="Rune's still sitting right.",
                       heard="No, scrap Rune. It's the music system.",
                       said="Got it, Rune's out.",
                       reply=[{"ask": 1, "name": "Rune", "word": "scrapped", "by": "him",
                               "words": "No, scrap Rune"}])
    rune = the(cands, "Rune")
    assert (rune["word"], rune["by"], rune["turn"]) == ("scrapped", "him", 55970), rune
