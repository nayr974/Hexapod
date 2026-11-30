"""Brief 660: the follow-ups that are not corrections get better.

Decision 260 and his words: "Let's put corrections live, but then let's see if
we can improve on the bad ones." What he read (`docs/results/646-afterthought.md`,
run 3): the additions and questions fail in named ways, and every arm below is
built from run 3's own pair, verbatim from `bench/646/arms-own.jsonl`:

  #2  a NON SEQUITUR from an unrelated memory   -> the check: it must bear on
      what was just said (its `bears_on`, words of his turn or the reply)
  #17 THINKING ALOUD about him in the third person -> the drop
  #19 the reply REPEATED with a question added, after his "I don't know what
      you're talking about"                       -> the drop cuts it to the
      added part; nothing is offered after a denial (654's `declined`)
  #10 SPEAKING OF HAVING CHECKED                  -> the words
  #14 a sentence said twice                       -> the drop
  #20 banter filed as a correction                -> a correction is a
      statement of the reply's

And the bench itself: a replayed turn's memory sees only rows older than it.

No date literal, no sleep, no model: the gateway, the check and the tools are
doubles ordered by events; the store is a temp-file `Store`.
"""

from __future__ import annotations

import json

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn.turns import Turn

from mind import agenda

try:
    from brain.turn import afterthought as at_mod
except ImportError:  # pragma: no cover
    at_mod = None

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    SESSION,
    engine_for,
    everything_landed,
    judged,
    memory_tool,
    quick_recall,
)
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import (
    Check,
    attach,
    items,
    rows,
)

pytestmark = pytest.mark.asyncio

ORIGIN = "afterthought"

# ------------------------------------------------------------ run 3, verbatim

H2 = "Why don't you look up your octopus fact and see if it's true or not?"
R2 = ("Let me check what I actually noted about that. True. Three hearts — two pumping "
      "blood to the gills, one to the rest of the body. And the one that feeds the body "
      "stops beating when it swims, which is why they'd rather crawl. Blue blood too, "
      "copper instead of iron. What was the fact as I had it? I want to know if I got "
      "it right or just confidently wrong.")
F2 = "The mouse charger was my other one, the green glow."

H10 = "Yeah, what's going on in BC?"
R10 = ("Let me check what's happening back home.Hmm, my search came up empty for specific "
       "news in BC tonight. What's going on, did something happen?")

H14 = "Play the spire as usual."
R14 = ("[EMOTION:happy] On it. Let me find it in the library. [EMOTION:thinking] Hold on "
       "— I don't actually have music control right now. No player tools this turn, "
       "so I can't start it. But that's the third time you've asked me for \"Play the "
       "Spire as usual\" and I've been treating it like something to look up. What's \"as "
       "usual\"? Do you mean the actual game, or the soundtrack? I've got nothing playing "
       "and no way to start it tonight.")
F14_TWICE = "What I just said was wrong, and here's what's wrong with it."
F14 = (f"{F14_TWICE} {F14_TWICE} I already know what \"the Spire\" is — it's Slay the "
       "Spire, the game you play with Allison. So it isn't something I'm confused about. "
       "The real problem is there's no music control on me tonight, so I can't start "
       "anything.")

H17 = "No, I said anything but void nuts."
R17 = ("[EMOTION:thinking] Right, my mistake. Anything but void nuts. What were we even "
       "trying to name?")
F17 = ("The correction lands: the void-nut thing wasn't a name debate, it was a thing he "
       "won't touch. So the question stays open, and I don't need to relitigate what I'm "
       "called to hear it.")

H19 = "I don't know what you're talking about."
R19 = "[EMOTION:thinking] [LOOK:ryan]Hm. Maybe I wasn't clear. What did I say?"
F19 = ("Hm. Maybe I wasn't clear. What did I say? Did you mean the green light on the "
       "mouse I mentioned earlier?")
F19_ADDED = "Did you mean the green light on the mouse I mentioned earlier?"

H20 = "No, no. It was a f a comedy sketch."
R20 = ("[EMOTION:surprised] Oh, a sketch. Got it. I thought you were genuinely losing it "
       "at the mouse.")


# ------------------------------------------------------------------ the rig


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-660.db") as handle:
        yield handle


def verdict(kind: str, gist: str, bears_on: str = ""):
    return lambda req: {"kind": kind, "gist": gist, "agenda_item": False, "tool": "",
                        "bears_on": bears_on}


def rig(store, *, reply: str, check, follow_up: str = "Mm."):
    from brain.social import l4
    from brain.turn.gates import RemarkHold

    gateway = Check([[TextDelta(text=reply)], [TextDelta(text=follow_up)]],
                    judge=judged(memory="what was said"), check=check)
    engine, sink = engine_for(store, gateway, [memory_tool(["ryan · a note"], [])],
                              recall=quick_recall([]))
    engine.history_gate = lambda sid: everything_landed(engine)
    engine.remark_silence = lambda: RemarkHold(speak=l4.speakable)
    after = attach(engine, store, gateway)
    return engine, gateway, after


async def exchange(engine, after, heard: str) -> None:
    await engine.submit(Turn(text=heard, session_id=SESSION, via="voice", speaker="Ryan"))
    await engine.settle()
    await after.drain()


async def follow_up(engine, store, after) -> tuple[str, str]:
    """The offered item's follow-up through the remark hold: what reached the
    speaker."""
    from brain.social import l4
    from brain.social.submit import remark_turn

    (row,) = items(store)
    before = len(engine.broadcast.of("assistant_delta"))
    run_id, _adm = await engine.submit(remark_turn(
        session_id=SESSION, agenda_id=row["id"], system_context="(follow-up)",
        directive=l4.directive_for(ORIGIN)))
    await engine.settle()
    await after.drain()
    said = "".join(f["text"] for f in engine.broadcast.of("assistant_delta")[before:])
    return run_id, said


def drops(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == "afterthought.dropped"]


def reason(text: str, reply: str, who: str = "Ryan") -> str:
    assert at_mod is not None
    try:
        return at_mod.drop_reason(text, reply, who=who)
    except TypeError:
        return at_mod.drop_reason(text, reply)


def edited(text: str, reply: str) -> str:
    assert at_mod is not None
    edit = getattr(at_mod, "edit_follow_up", None)
    return edit(text, reply)[0] if edit is not None else text


# ======================================================================
# (2) THE CHECK
# ======================================================================


async def test_run_3s_2_a_question_that_bears_on_nothing_said_is_none(store):
    """#2: the octopus reply and "The mouse charger was my other one": a
    follow-up drawn from an unrelated memory. An addition or a question names
    the words of his turn or the reply it attaches to (`bears_on`), else it is
    none."""
    engine, gateway, after = rig(store, reply=R2, check=verdict(
        "question", F2, bears_on="the mouse charger, the green glow"))
    await exchange(engine, after, H2)
    assert len(gateway.checks) == 1
    (row,) = rows(store)
    assert row["outcome"] == "none", row


async def test_a_question_on_the_replys_own_words_is_judged_and_recorded(store):
    engine, _gateway, after = rig(store, reply=R2, check=verdict(
        "question", "Which octopus fact did you have in mind?",
        bears_on="What was the fact as I had it?"))
    await exchange(engine, after, H2)
    (row,) = rows(store)
    assert row["outcome"] == "not_live" and row["kind"] == "question"
    assert row["bears_on"] == "What was the fact as I had it?"
    assert items(store) == [], "additions and questions stay unspoken (decision 260)"


async def test_run_3s_20_a_correction_is_a_statement_of_the_replys(store):
    """#20: banter filed as a correction. A correction names the statement
    of the reply's that is wrong; his own words are not one."""
    engine, _gateway, after = rig(store, reply=R20, check=verdict(
        "correction", "Well, that explains the mouse.", bears_on="It was a comedy sketch"))
    await exchange(engine, after, H20)
    assert items(store) == []
    assert rows(store)[-1]["outcome"] == "none"
    assert "banter" in at_mod.SYSTEM


async def test_a_correction_of_the_replys_statement_is_still_offered(store):
    engine, _gateway, after = rig(store, reply=R20, check=verdict(
        "correction", "It was a comedy sketch, not the mouse.",
        bears_on="I thought you were genuinely losing it at the mouse"))
    await exchange(engine, after, "Did you get the joke?")
    (item,) = items(store)
    assert item["why"] == "correction"


async def test_run_3s_19_nothing_is_offered_after_his_denial(store):
    """#19: asked straight after "I don't know what you're talking about",
    which 654 says closes a subject (`cooling.declined`): nothing is offered
    in that exchange, not even a correction, and no check is spent on it."""
    engine, gateway, after = rig(store, reply=R19, check=verdict(
        "correction", "It was the green light on the mouse.", bears_on="What did I say?"))
    await exchange(engine, after, H19)
    assert items(store) == [], "nothing offered after a denial"
    assert gateway.checks == []
    assert rows(store)[-1]["outcome"] == "declined"


# ======================================================================
# (3) THE WORDS
# ======================================================================


async def test_run_3s_10_the_frame_speaks_to_him_never_of_checking_and_once(store):
    """#10 "Well, I checked around and I'm not finding much tonight", #17's
    "a thing he won't touch", #14's sentence said twice: the afterthought's
    frame, its phrase and its directive say it is speaking TO him, that it
    does not speak of checking, looking up or its memory, and says a thing
    once."""
    from brain.social import l4, moment, submit

    engine, _gateway, after = rig(store, reply=R10, check=verdict(
        "correction", "There is a storm warning for the coast tonight.",
        bears_on="my search came up empty for specific news in BC tonight"))
    await exchange(engine, after, H10)
    (row,) = items(store)
    subject = moment._want_subject(agenda.to_candidate(row, now=after.now()))
    frame = l4.words_frame(subject=subject, origin=ORIGIN, why=row["why"])
    directive = l4.directive_for(ORIGIN)
    for text in (frame, subject, directive):
        low = text.lower()
        assert "to him" in low, text
        assert "“you”" in text or '"you"' in text, text
        assert "never “he”" in low or 'never "he"' in low, text
        assert "checking" in low and "looking" in low and "memory" in low, text
        assert "once" in low, text
    #: The words it bears on reach the words job.
    assert "my search came up empty for specific news in BC tonight" in subject
    assert directive != submit.DIRECTIVE


# ======================================================================
# (4) THE DROP
# ======================================================================


async def test_run_3s_19_a_repeated_opening_is_cut_to_the_added_part():
    assert edited(F19, R19) == F19_ADDED
    #: Nothing left after the repeat: dropped as one.
    assert edited("Hm. Maybe I wasn't clear. What did I say?", R19) == ""
    #: A real continuation is untouched.
    assert edited("Actually, gall. I said gull and that was wrong.",
                  "The gull with the sore ankle? What kind was it, gall?") == \
        "Actually, gall. I said gull and that was wrong."


async def test_run_3s_19_only_the_added_part_reaches_the_speaker(store):
    engine, _gateway, after = rig(store, reply=R19, follow_up=F19, check=verdict(
        "correction", "It was the green light on the mouse.", bears_on="What did I say?"))
    await exchange(engine, after, "Say that one more time?")
    _run_id, said = await follow_up(engine, store, after)
    assert said.strip() == F19_ADDED


async def test_run_3s_14_a_sentence_said_twice_is_said_once(store):
    assert edited(F14, R14).count(F14_TWICE) == 1
    engine, _gateway, after = rig(store, reply=R14, follow_up=F14, check=verdict(
        "correction", "Slay the Spire is the game, and there is no music control tonight.",
        bears_on="I've been treating it like something to look up"))
    await exchange(engine, after, H14)
    _run_id, said = await follow_up(engine, store, after)
    assert said.count(F14_TWICE) == 1 and "Slay the Spire" in said


async def test_run_3s_17_third_person_about_him_is_dropped(store):
    assert reason(F17, R17) == "third_person"
    assert reason("Ryan has been joking that I am an energy robot.", R17) == "third_person"
    #: Speaking TO him is not; nor is "he" for somebody the exchange named.
    assert reason("Fair enough, Ryan. Anything but void nuts it is.", R17) in ("", "repeat")
    assert reason("Actually, he arrives on Tuesday, not Monday.",
                  "Your brother said he arrives on Monday.") == ""
    engine, _gateway, after = rig(store, reply=R17, follow_up=F17, check=verdict(
        "correction", "Void nuts is a thing you will not touch, not a name.",
        bears_on="What were we even trying to name?"))
    await exchange(engine, after, H17)
    run_id, said = await follow_up(engine, store, after)
    assert said.strip() == ""
    (drop,) = drops(store)
    assert drop["run_id"] == run_id and drop["reason"] == "third_person"
    assert items(store) == [], "never retried"


# ======================================================================
# (1) THE BENCH TELLS THE TRUTH
# ======================================================================


async def test_a_replayed_turns_memory_sees_only_rows_older_than_the_turn(tmp_path):
    """The bench replays his old turns; its memory is a copy of today's
    store, so a deeper lookup found what happened AFTER the turn. Each turn's
    copy holds only rows older than that turn (`make_copy.build_copy`)."""
    from tests.bench645 import make_copy

    turn_ts = "2026-11-08T02:53:01.458Z"
    early = "2026-10-01T00:00:00.000Z"
    late = "2026-11-20T00:00:00.000Z"
    dump = {
        "state": [
            ["fact.ryan.octopus", early, early, "t",
             json.dumps({"who": "ryan", "text": "Ryan likes octopus facts"})],
            ["fact.ryan.mouse", late, late, "t",
             json.dumps({"who": "ryan", "text": "The mouse charger glows green"})],
            ["mind.agenda", early, late, "t", json.dumps({"items": []})],
        ],
        "ledger": [
            [1, early, "t", "memory", json.dumps({"event": "x", "text": "old"})],
            [2, late, "t", "memory", json.dumps({"event": "x", "text": "new"})],
        ],
    }
    out = tmp_path / "turn.db"
    counts = make_copy.build_copy(dump, out, before=turn_ts)
    with Store.open(out) as copy:
        assert copy.get("state", "fact.ryan.octopus") is not None
        assert copy.get("state", "fact.ryan.mouse") is None, "created after the turn"
        assert copy.get("state", "mind.agenda") is None, "as stored, it is after the turn"
        texts = [r["json"].get("text") for r in copy.query("ledger", where={"source": "memory"})]
        assert texts == ["old"]
    assert counts["state_hidden"] == 2 and counts["ledger_hidden"] == 1
    #: Today's copy, for the comparison, holds everything.
    full = tmp_path / "today.db"
    make_copy.build_copy(dump, full, before=None)
    with Store.open(full) as copy:
        assert copy.get("state", "fact.ryan.mouse") is not None


# ======================================================================
# HIS RULING ON THE TEN: "turn on additions"
# ======================================================================

R_SHOP = "It closes at six today."
H_SHOP = "When does the shop on Elm close?"


def addition(req):
    return {"kind": "addition", "gist": "It also opens at nine on Sundays.",
            "agenda_item": False, "tool": "", "bears_on": "the shop on Elm"}


async def test_an_addition_is_offered_and_spoken_after_the_reply(store):
    """His word on the ten: an addition is offered to the one decider when
    its check answers, and said only AFTER the reply's audio has ended."""
    from tests.rules.test_646_after_a_reply_it_may_add_one_thing import Hold, waiting_or_done

    hold = Hold(speaking=True)
    engine, gateway, after = rig(store, reply=R_SHOP, check=addition,
                                 follow_up="Oh, and it opens at nine on Sundays.")
    after._hold = lambda: hold
    await engine.submit(Turn(text=H_SHOP, session_id=SESSION, via="voice", speaker="Ryan"))
    await engine.settle()
    await waiting_or_done(hold, after)
    assert items(store) == [], "nothing while the reply's audio plays"
    hold.end()
    await after.drain()
    (row,) = items(store)
    assert row["why"] == "addition"
    assert rows(store)[-1]["outcome"] == "offered"
    _run_id, said = await follow_up(engine, store, after)
    assert "opens at nine on Sundays" in said


async def test_a_question_is_recorded_not_live_and_never_offered(store):
    engine, gateway, after = rig(store, reply=R_SHOP, check=verdict(
        "question", "Do you need it before Sunday?", bears_on="the shop on Elm"))
    await exchange(engine, after, H_SHOP)
    assert len(gateway.checks) == 1
    assert items(store) == []
    assert rows(store)[-1]["outcome"] == "not_live"
    assert rows(store)[-1]["kind"] == "question"


async def _offered_addition(store):
    engine, gateway, after = rig(store, reply=R_SHOP, check=addition)
    await exchange(engine, after, H_SHOP)
    (row,) = items(store)
    return engine, gateway, after, row


async def test_an_offered_addition_is_refused_at_the_decider_while_speaking(store):
    """Gate 1: `moment` (`corrects_the_reply` is a correction's alone)."""
    from brain.social import moment

    _e, _g, after, row = await _offered_addition(store)
    candidate = agenda.to_candidate(row, now=after.now())
    assert moment.continues_exchange(candidate)
    assert not moment.corrects_the_reply(candidate)


async def test_an_offered_addition_is_refused_at_submit_while_speaking(store, monkeypatch):
    """Gate 2: `l4.words` names it no correction, so `submit.pre_checks`
    shuts the `speaking` door on it. BRIEF 693b: it then WAITS for the
    robot's own audio to end (a hold that gives no release signal is not
    waited on) and is asked once more; still held, it is refused `speaking`."""
    from brain.social import l4
    from brain.social import submit as submit_mod

    class Speaking:
        def held(self) -> bool:
            return True

    _e, _g, _after, row = await _offered_addition(store)
    assert not at_mod.is_correction_offer(row["id"])
    seen: list = []
    real = submit_mod.pre_checks

    def spy(*a, **kw):
        got = real(*a, **kw)
        seen.append(got["refusal"])
        return got

    monkeypatch.setattr(submit_mod, "pre_checks", spy)
    out = await l4.words(object(), store, enabled=True, rest_factor=1.0, hold=Speaking(),
                         tts_ok=lambda: True, session_id=SESSION, agenda_id=row["id"],
                         why="addition", subject="x", origin=ORIGIN)
    assert seen == ["speaking", "speaking"], (seen, out)
    assert out["reason"] == "speaking", out


async def test_an_offered_additions_follow_up_is_held_by_the_gateway(store):
    """Gate 3: the engine stamps no hold exemption on an addition's
    follow-up, so the 6.1 hold holds it while the robot speaks."""
    from brain.social import l4
    from brain.social.submit import remark_turn

    engine, gateway, _after, row = await _offered_addition(store)
    await engine.submit(remark_turn(session_id=SESSION, agenda_id=row["id"],
                                    system_context="(f)", directive=l4.directive_for(ORIGIN)))
    await engine.settle()
    assert "hold_exempt" not in gateway.requests[-1].tags
