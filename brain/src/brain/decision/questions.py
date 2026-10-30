"""The three questions, their floors, and the one helper that consumes an answer.

Task 158 steps 5 to 8. Each question is defined ONCE here -- its kind, its
instructions and its option vocabulary -- so the consumer, the row and the
results file all read the same words. A consumer that spelled its own
instructions would be a second place for the question to live, and the first
time the two drifted the rows would be unreadable as one population.

**THE ORDER IS BY THE COST OF A WRONG ANSWER, CHEAPEST FIRST**, and it is the
order they are armed in:

  1. `worth`      a wrong answer costs ONE REMARK the robot chose not to make.
  2. `response`   a wrong answer costs ONE POSTERIOR UPDATE on an act's outcome.
  3. `addressed`  a wrong answer means RYAN SPEAKS TO THE ROBOT AND IS IGNORED.
  4. `dismissal`  a wrong answer means THE SAME, FOR THIRTY MINUTES (task 253).

`addressed` is built and its knob ships OFF. RYAN-DECISIONS 61, his words:
"we can start without 'is he talking to me' until we do some baseline
measurements". The reason the question was put to him at all is results 157's
one labelled arm: the model's median margin on its CORRECT answers was 0.9953,
so it does not hedge, and a probability floor only protects a caller if being
wrong and being uncertain coincide. That coincidence is exactly what no
measurement on this box has established -- n=1 wrong answer, which happened to
land at 0.538. The floor is not known to be a guard, so the question whose
wrong answer he would FEEL does not get armed on the strength of it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .client import Decision, Question

# ---------------------------------------------------------------- D3, worth

#: `raise` lets the L4 call run -- it is the DO-NOTHING option, and it is named
#: so that the engine saying "go ahead" is indistinguishable in effect from the
#: engine not being asked. Both leave the robot on today's path.
WORTH_RAISE = "raise"
WORTH_HOLD = "hold"
WORTH_DROP = "drop"

WORTH = Question(
    kind="worth",
    instructions=(
        "A robot has something of its own it could say to the person in the "
        "room, and is deciding whether now is the moment. Say whether it "
        "should raise it now, hold it for later, or drop it for today."
    ),
    options=(WORTH_RAISE, WORTH_HOLD, WORTH_DROP),
)

# ------------------------------------------------------------- D2, response

RESPONSE_ENGAGED = "engaged"
RESPONSE_BRUSH_OFF = "brush_off"
RESPONSE_UNRELATED = "unrelated"

RESPONSE = Question(
    kind="response",
    instructions=(
        "A robot said something to a person and the person then spoke. Say "
        "whether the person engaged with what the robot said, brushed it off, "
        "or said something unrelated to it."
    ),
    options=(RESPONSE_ENGAGED, RESPONSE_BRUSH_OFF, RESPONSE_UNRELATED),
)

#: The outcome writer's own vocabulary, which a consumed answer maps ONTO. The
#: mapping is here and not at the call site because it is part of the
#: question's meaning: `unrelated` scoring neutral rather than negative is a
#: claim that talking about something else is not a rebuff.
#:
#: **THE THIRD VALUE IS `neutral`, NOT `none`, AND THE FIRST VERSION OF THIS
#: TABLE SAID `none`.** Brief 158 step 6 writes the writer's classes as
#: "(`positive`, `negative`, `none`)" and the writer's actual vocabulary is
#: `social_rows.OUTCOME_VERDICTS` = positive, neutral, negative --
#: `bid.outcome_row` RAISES `ValueError` on anything else. So a consumed
#: `unrelated` would have raised at the one moment the engine's answer mattered,
#: on a path whose caller catches and falls back, i.e. it would have degraded
#: silently to the live class and the fallback counter would not have moved
#: either. Found by reading the writer's vocabulary before spending it, not by a
#: test; pinned below by one that asserts these values ARE the writer's, so the
#: two can never drift again.
RESPONSE_TO_VERDICT: Mapping[str, str] = {
    RESPONSE_ENGAGED: "positive",
    RESPONSE_BRUSH_OFF: "negative",
    RESPONSE_UNRELATED: "neutral",
}

# ------------------------------------------------------------ D1, addressed

ADDRESSED_ROBOT = "robot"
ADDRESSED_ROOM = "room"
ADDRESSED_OTHER_PERSON = "other_person"
ADDRESSED_SELF = "self"

ADDRESSED = Question(
    kind="addressed",
    instructions=(
        "Someone in a room with a robot has just spoken. Say who they were "
        "talking to: the robot, the room in general, another person, or "
        "themselves."
    ),
    options=(ADDRESSED_ROBOT, ADDRESSED_ROOM, ADDRESSED_OTHER_PERSON,
             ADDRESSED_SELF),
)

#: **THE LIVE PATH'S OWN VOCABULARY, AND IT IS NOT A FIFTH OPTION.** 255 step 1
#: asks this question in shadow beside the addressing gate and writes the live
#: path's answer on the same row. That path is two-valued: it either answers
#: the person or stores the turn as overheard, and when it overhears it has NO
#: word for which of `room`, `other_person` or `self` it meant. Spelling that
#: as one of the engine's four would be exactly the subject mismatch results
#: 253 section 7.6 names -- a real reading, correctly populated, whose subject
#: is not the question's. So the live answer is `robot` or this, the row's
#: `options` carry the engine's four, and the two vocabularies are visibly
#: different sizes to anyone reading the rows.
#:
#: It is deliberately NOT in `ADDRESSED.options` and NOT in
#: `ADDRESSED_SUPPRESSING`: `consume` can never return it, so no floor and no
#: gate can ever spend it.
ADDRESSED_LIVE_NOT_ROBOT = "not_robot"

#: **THE ASYMMETRY, AS DATA AND NOT AS AN `if` AT THE CALL SITE.** `robot` at
#: any probability changes nothing: it is the live path's own default, so
#: agreeing with it can never suppress a reply. Only these three can, and only
#: at or above the floor. Written as a set so the one-sided-ness is a fact a
#: test can assert rather than a branch a reader has to trace.
ADDRESSED_SUPPRESSING: frozenset[str] = frozenset({
    ADDRESSED_ROOM, ADDRESSED_OTHER_PERSON, ADDRESSED_SELF,
})

# ------------------------------------------------------- D4, dismissal (253)

DISMISSAL_YES = "dismissal"
DISMISSAL_NO = "not_dismissal"
DISMISSAL_UNCLEAR = "unclear"

DISMISSAL = Question(
    kind="dismissal",
    instructions=(
        "A person in a room with a robot has just spoken, and their words "
        "contain a phrase that can mean 'be quiet'. Say whether this person "
        "is telling the robot to be quiet or to leave them alone, whether "
        "they are not, or whether it cannot be told from the sentence."
    ),
    options=(DISMISSAL_YES, DISMISSAL_NO, DISMISSAL_UNCLEAR),
)

#: **271, DECISION 106 (a): ONLY `not_dismissal` SAVES, AND THE ASYMMETRY
#: FLIPS BACK.** Ryan's ruling, verbatim: a hedge on a candidate phrase now
#: ACTS. So the acting set is every option but one, and the engine's job is
#: no longer to ENABLE a withdrawal but to VETO one.
#:
#: 253 built it the other way (`frozenset({DISMISSAL_YES})`) on decision 98,
#: where the worry was phrases "caught out of turn"; 261 then measured what
#: that cost -- the engine hedged on BOTH of his real dismissals and neither
#: acted. An `unclear` on a sentence he aimed at the robot is the common
#: case, not the exceptional one, because the phrase list only fires on
#: sentences that already look like dismissals.
#:
#: **THE FAILURE DIRECTION IS NOW THE OTHER ONE, AND THAT IS THE RULING.**
#: Under 253 a dismissal he had to repeat cost him a sentence; under 271 a
#: false friend costs him `DISMISSAL_FOR_S` of a quiet robot. He chose the
#: second after living with the first.
#:
#: Note what this set does NOT cover: no answer, an unreachable engine and
#: no service configured are not options and cannot appear here. They
#: withdraw too (106 (a) names them), and they do it at the gate, in branches
#: `brain/social/rows.py:DISMISSAL_BRANCHES` enumerates -- `consume` can only
#: ever speak about an answer it was given.
DISMISSAL_WITHDRAWING: frozenset[str] = frozenset({
    DISMISSAL_YES, DISMISSAL_UNCLEAR,
})

#: **WHAT AN UNREACHABLE ENGINE COSTS, SAID HERE RATHER THAN DISCOVERED.**
#: Because the engine can only enable, a box whose engine is down stops
#: honouring "be quiet" entirely -- pre-253 the regex alone withdrew. That is a
#: real loss and it is the direction RYAN-DECISIONS 98 chose: he asked for the
#: engine to confirm because bare phrases "get caught out of turn", and the
#: failure that leaves the robot talking is the one he can correct by saying it
#: again. The row says which happened, so the loss is countable rather than
#: silent.

# --------------------------------------------------------- D5, verdict (300)

#: **TASK 300. THE TASTE MINER'S CLASSIFIER, AND IT IS A FIVE-VALUED QUESTION
#: BECAUSE THE MINER NEEDS THREE STATES AND NOT TWO.**
#:
#: `mind/taste.py`'s `tick` has had a `classify` argument since task 14 and no
#: producer; this is it. The miner's own type (`taste.Verdict`) wants a
#: polarity in {1, -1, 0} and a sincerity, and both come out of this one
#: vocabulary, so there is one call per spoken line and one place the question
#: lives -- 253's shape.
#:
#: **`neither` AND `unclear` ARE DIFFERENT ANSWERS AND THE DISTINCTION IS THE
#: POINT.** `neither` is the engine saying the line carried no verdict;
#: `unclear` is the engine saying it cannot tell. Collapsing the second into
#: the first is this repository's most expensive recurring fault -- a reading
#: taken without establishing that its subject was observable -- and it would
#: be invisible here, because both decline to mint. They are kept apart so the
#: shadow row can be grouped by them, and NEITHER of them is the fourth state:
#: a call that got NO ANSWER (service down, refused, malformed) is not an
#: option of this question and cannot appear here. That one stops the scan
#: (rule 125); these two advance the cursor past the line.
VERDICT_LIKES = "likes"
VERDICT_DISLIKES = "dislikes"
VERDICT_NEITHER = "neither"
VERDICT_NOT_SINCERE = "not_sincere"
VERDICT_UNCLEAR = "unclear"

#: **TASK 314: THIS QUESTION IS NO LONGER ASKED OF THE DECISION SERVICE, AND
#: ITS WORDING NO LONGER CONSTRAINS THE TARGET.** Results 306 part 8: the
#: robot's verdicts are about situations, its own condition and abstractions
#: and almost never about an object in the room's candidate list, so "LIKES
#: ONE OF THOSE THINGS" -- which is what the first sentence below used to say
#: -- was asking a question the robot's speech does not answer. The target is
#: now asked for as a short noun phrase in the robot's own words, which is
#: GENERATED TEXT: `client.Question` admits 2 to 6 closed options and
#: `client.py` says "nothing is sampled and nothing is generated", so the ask
#: moved to the model gateway's Tier B (`mind_loop/taste_verdict.py`, which
#: records the measurement: 6 of 9 and no target on the service at the best
#: wording, 9 of 9 with a target on Tier B).
#:
#: **IT STAYS DECLARED HERE, ONCE.** The five words are a closed vocabulary
#: whatever answers them, `row_keys.DECISION_KINDS` carries the kind, and the
#: shadow row's `answer` column is grouped by these names. What changed is the
#: consumer, and `DEFAULT_MIN_P` below says what that costs the floor.
VERDICT = Question(
    kind="verdict",
    instructions=(
        "A robot has just said something out loud. Say which of these the "
        "sentence is, by name. "
        "`likes`: the robot plainly voiced that it likes, loves, enjoys or "
        "prefers something. "
        "`dislikes`: the robot plainly voiced that it dislikes, hates or "
        "cannot stand something. "
        "`neither`: the robot voiced no liking or disliking at all. "
        "Describing something, reporting what happened, being pleased or "
        "relieved about an event, or saying that something is true, right or "
        "finished is NOT a liking or a disliking -- answer `neither` unless a "
        "liking or a disliking was plainly voiced. "
        "`not_sincere`: the robot was joking, quoting someone else, "
        "play-acting or speaking hypothetically, so the liking is not its "
        "own. "
        "`unclear`: it cannot be told from the sentence. "
        "A stated preference, a comparison or a superlative -- \"I would "
        "rather X than Y\", \"X is better than Y\", \"the best X all day\" -- IS "
        "a liking or a disliking. "
        "IT MUST BE VOICED AND NOT IMPLIED: if the liking has to be inferred "
        "from a metaphor, a simile, a tone, or from the robot reporting a "
        "difficulty, an eagerness or how something made it feel, answer "
        "`neither`. The thing it likes or dislikes may be "
        "anything it was talking about: something in the room, a situation, "
        "its own condition, or an idea, and it does not have to be on any "
        "list."
    ),
    options=(VERDICT_LIKES, VERDICT_DISLIKES, VERDICT_NEITHER,
             VERDICT_NOT_SINCERE, VERDICT_UNCLEAR),
)

#: **THE ACTING SET, AS DATA.** Only these two mint a taste charge and an
#: opinion; the other three decline. Written here rather than as an `if` at the
#: call site for the reason `ADDRESSED_SUPPRESSING` is: the one-sidedness is
#: then a fact a test asserts instead of a branch a reader traces.
VERDICT_MINTING: frozenset[str] = frozenset({VERDICT_LIKES, VERDICT_DISLIKES})

#: The polarity `taste.Verdict` takes, for the two options that carry one.
#: Every other option is polarity 0, which `accept_verdict` drops.
VERDICT_POLARITY: Mapping[str, int] = {
    VERDICT_LIKES: 1,
    VERDICT_DISLIKES: -1,
}

#: The one option that means THE ENGINE COULD NOT TELL. Its own name because a
#: reader counting declines has to be able to separate "no verdict in the line"
#: from "cannot say", and because a rate of this is the signal that the
#: question is wrong rather than that the robot is neutral.
VERDICT_CANNOT_TELL: frozenset[str] = frozenset({VERDICT_UNCLEAR})

ALL_QUESTIONS: tuple[Question, ...] = (
    WORTH, RESPONSE, ADDRESSED, DISMISSAL, VERDICT,
)

#: **255 STEP 3: THREE OF THE FOUR ARE NOT USABLE AND SAY SO, AND THE FOURTH'S
#: FLOOR COMES FROM A MEASURED DISTRIBUTION FOR THE FIRST TIME.**
#:
#: Every figure below 253 was 0.9 or 0.8, and results 255 §1.3/§1.4 traced
#: those to results 157's labelled arm -- median margin 0.9953 on a BINARY
#: question -- applied to three- and four-option ones. A number measured on
#: one quantity governing another. gx10-1's step 2 run (160 calls, 160
#: answered, `bench/255/step2-run.json`) is the first distribution any of
#: these floors has been set against.
#:
#: **NOT USABLE IS A FIRST-CLASS STATE, NOT A FLOOR SET HIGH.** A question
#: whose held-out set shows no separating value is recorded here rather than
#: given a number that would read as a choice. Step 4's inert-floor line
#: reads this map.
NOT_USABLE: Mapping[str, str] = {
    #: 0 of 10 positives act at its f* of 0.84, and its distribution is
    #: nearly flat over three options. **TWO POPULATIONS, AND THE FIRST
    #: VERSION OF THIS COMMENT FUSED THEM.** It read "live range 0.3571-0.8430
    #: over 598 decisions", which is the HELD-OUT TWENTY's range (results 255
    #: line 836, items 14 and 15) wearing the live population's denominator.
    #: The live range is 0.3534-0.7088, median 0.4036 (results 255 line 741),
    #: and the distinction is load-bearing in the direction that hides the
    #: fault: 0.8430 against a floor of 0.8 reads as a question that DID
    #: clear, which would make "never cleared in 598 decisions" false. Caught
    #: by `tests/rules/test_decision_inert.py` going red on the fused figure.
    #: There is no value that admits a positive and rejects a false friend,
    #: so there is no floor to choose.
    WORTH.kind: "flat: no value separates positives from false friends",
    #: 3 of 10 at f* 0.81, and its false-friend class could not be built as
    #: the brief defines one: `response`'s acting set is ALL THREE options,
    #: so departure is a property of the pair (engine answer, live attentive
    #: level) and not of an item. gx10-1 split its twenty on the operative
    #: subset {`brush_off`} instead and recorded both sets.
    RESPONSE.kind: "no false-friend class exists for a three-option acting set",
    #: **A DIFFERENT REASON FROM THE OTHER TWO, AND THE DENOMINATOR IS THE
    #: TELL.** Those two have a measured twenty and no separating floor;
    #: this has NO TWENTY AT ALL. `BRAIN_DECIDE_ADDRESSED` is unset on both
    #: boxes -- gx10-1 refused to write `brain.env` on a peer's ruling and
    #: handed Ryan the one-line append (decision 100) -- so the shadow ask
    #: 255 step 1 built has been asked by nobody and the distribution does
    #: not exist. Collapsing this into "not usable" alongside the other two
    #: would be one word over two subjects: one sentence can carry a figure
    #: and the other can carry none.
    #: **CORRECTED 2026-10-23 (gx10-1's step line for the 14:5xZ publish).**
    #: This read "never asked: the shadow knob is unset, so there is no
    #: distribution", which is a claim about the ENVIRONMENT in a constant
    #: string. `/health.social.decision` copies it verbatim and never
    #: reconciles it against the counters, so the hour Ryan runs decision 100
    #: the page would have gone on saying the knob is unset while `asked`
    #: climbed on every voice turn. A static assertion about live state, on a
    #: health surface, inside the module built to catch exactly that.
    #:
    #: The reason now states what is PERMANENTLY true of this question in
    #: this tree -- it has no consumer -- and the live half ("is it being
    #: asked") is left to `asked` and `max_top_p`, which are read. The
    #: denominator point above still holds and is still the tell: the other
    #: two have a measured twenty and no separating floor, this one has no
    #: twenty at all.
    ADDRESSED.kind: "no consumer by ruling 61: the shadow ask accumulates a "
                    "distribution and nothing spends it",
}

#: The floors. DEFAULTS: each is read from the env at the call site so a floor
#: can be raised without a deploy. A kind in `NOT_USABLE` keeps a number only
#: so a caller has something to compare against; it is not a chosen value and
#: nothing consumes those three.
DEFAULT_MIN_P: Mapping[str, float] = {
    WORTH.kind: 0.8,
    RESPONSE.kind: 0.8,
    ADDRESSED.kind: 0.9,
    #: **271: THIS NUMBER NO LONGER GATES ANYTHING, AND THE ACTING SET IS NOW
    #: THE WHOLE MECHANISM.** Decision 106 (a) took the floor off this
    #: question: `consume(..., gated=False)` reads it, reports it to 255
    #: step 4's watch, and does not spend it. A hedge BELOW 0.55 acts.
    #:
    #: 255's own comment here already said the floor was not what protected
    #: him: of the held-out twenty's ten false friends, NINE were rejected
    #: by the acting set alone and **exactly one reached the floor**, at
    #: top_p 0.4424 -- a 1-of-10 contribution against the set's 9 of 10,
    #: with a margin whose denominator was one observation. 271 removes that
    #: single point's veto and nothing else.
    #:
    #: **WHAT THAT COSTS, STATED RATHER THAN DISCOVERED.** That one false
    #: friend now acts, because `unclear` is in the acting set and the floor
    #: no longer stops it. On the held-out twenty that is the whole measured
    #: cost of 106 (a): one item in ten. Against it, 261's two live rows --
    #: both of Ryan's real dismissals, both hedged, both inert under 253 --
    #: now act. The figure is kept here because it is the only measured
    #: thing either ruling has to stand on.
    #:
    #: The value stays 0.55 rather than being deleted: `inert` compares
    #: against it, `/health.social.decision` publishes it, and a floor
    #: removed from the map would read as a question that never had one.
    #:
    #: f* -- the lowest value rejecting every false friend -- is 0.47, a
    #: margin of 0.0276 over that single point. RYAN-DECISIONS 99, his
    #: words: "sure, err toward talking is fine", so the margin goes UP and
    #: never down. 0.55 gives 0.1076, about four times f*'s, and honours 4
    #: of 10 held-out positives where 0.47 honours 7.
    #:
    #: **THE MARGIN'S DENOMINATOR IS ONE.** It is a gap to a single
    #: observation, not a separation between two populations, and no
    #: arithmetic on twenty items can make it more than that. That is the
    #: reason to err upward rather than a caveat on having done so.
    #:
    #: **AND THERE IS A CEILING ON RULING 99 HERE:** at 0.78 and above, 0 of
    #: 10 positives act and the question joins the three in `NOT_USABLE`.
    #: Erring toward talking past that point does not make the robot
    #: politer, it deletes the feature Ryan asked for in decision 98.
    #:
    #: Revisited on the first week of live rows (step 6). There are none
    #: today: `social.dismissal` is 0 all-time, and the "40" of the earlier
    #: ruling were 253's step 3 RUN calls, which write no row.
    DISMISSAL.kind: 0.55,
    #: **300: ZERO, AND IT IS NOT A FLOOR SET LOW -- IT IS THE ABSENCE OF ONE,
    #: WRITTEN AS THE ONLY VALUE THAT CANNOT PRETEND TO BE A CHOICE.**
    #:
    #: CLAUDE.md, after 255: "A DECISION FLOOR IS SET FROM THE QUESTION'S
    #: MEASURED DISTRIBUTION ON A HELD-OUT SET, never by analogy or from the
    #: cost of a wrong answer." This question has no measured distribution:
    #: gx10-2 built it and has no `brain.env`, so nothing on this box has ever
    #: asked it. 253 shipped 0.9 by analogy with a BINARY question's margin and
    #: the feature was inert on all forty of its calls; copying 0.55 from
    #: `dismissal` -- a three-option question about a different subject --
    #: would be the same mistake with a different number.
    #:
    #: So no floor is spent. The ACTING SET (`VERDICT_MINTING`) is the whole
    #: mechanism, as 271 made it for `dismissal`, and 0.0 is what makes the
    #: reported floor say so: `clears()` is `>=`, so every answer clears, the
    #: inert watch reports `live` rather than a false `inert`, and `max_top_p`
    #: in `/health.social.decision` accumulates the distribution that a real
    #: floor would have to be set from.
    #:
    #: **WHAT IT COSTS, STATED RATHER THAN DISCOVERED.** A hedged `likes` at
    #: top_p 0.3 mints a 0.7-magnitude charge and an opinion. The charge decays
    #: on a 21-day half-life (`taste.CHARGE_HL_D`) and needs confidence 0.35 to
    #: be felt at all (rule 112), so one wrong verdict is not a lasting state;
    #: that is the ground for erring toward minting while the distribution is
    #: being collected, and it is the arithmetic a later floor has to beat.
    #: Results 300 section 3 pre-registers the run that sets it.
    #:
    #: **TASK 314 MAKES THE TWO SENTENCES ABOVE PAST TENSE, AND THEY ARE
    #: CORRECTED RATHER THAN LEFT TO READ AS THE PRESENT.** The verdict ask is
    #: a generated `{verdict, target}` object on Tier B from 314, so there is
    #: no `probs`, no `top_p`, no `clears()` and no `consume` call on this
    #: path: the inert watch no longer has a verdict feed and
    #: `/health.social.decision` accumulates no verdict distribution. The
    #: number below is kept for the reason this map's own header gives for the
    #: three in `NOT_USABLE` -- a caller with something to compare against --
    #: and `taste_verdict.VerdictClassifier` deliberately carries no `min_p`
    #: so a floor that cannot be spent cannot be reported as one.
    VERDICT.kind: 0.0,
}


def consume(decision: Decision | None, *, min_p: float,
            allowed: frozenset[str] | None = None,
            gated: bool = True) -> str | None:
    """The one place an answer becomes an ACTION, or does not.

    Returns the chosen option when the engine's answer should decide, and None
    when today's path should. None covers all four of: no client, no answer,
    below the floor, and an answer outside `allowed`.

    `allowed` is how D1's asymmetry is expressed -- `robot` is simply not in
    the set, so it can never be consumed and the live path runs. Passing it
    here rather than branching at the call site means the rule is testable in
    one place and cannot be half-applied by a second consumer later.

    **`gated=False` IS 271: THE FLOOR IS STILL READ AND NO LONGER DECIDES.**
    Decision 106 (a) takes the floor off `dismissal` -- a hedge UNDER the
    floor acts -- and the obvious way to write that is to stop calling this
    function for that question. That would be wrong twice over: the acting
    set would move to the call site, which this docstring's own paragraph
    above forbids, and 255 step 4's inert-floor watch would lose its feed,
    because `observe_consume` below is fed from here and nowhere else.

    So the floor keeps being COMPUTED and REPORTED at its real value, and
    only its veto is dropped. `inert`'s "this floor has not cleared in N
    decisions" therefore goes on being true of `dismissal` -- it simply
    stops being a statement about what the robot did. Results 271 says what
    inert means for a question the floor no longer gates.

    The default is the gated behaviour, so the other three questions are
    untouched by construction rather than by review.
    """
    if decision is None:
        return None
    cleared = decision.clears(min_p)
    #: **255 STEP 4 FEEDS FROM HERE AND NOWHERE ELSE.** This is the only place
    #: all three consumable questions meet, and it has the kind, the `top_p`
    #: and the floor in one frame -- so "how many decisions since this floor
    #: cleared" cannot be half-counted by a caller that forgot. Imported
    #: lazily because `decision.inert` reads `NOT_USABLE` and
    #: `DEFAULT_MIN_P` from this module.
    #:
    #: `addressed` never reaches this function (it has no consumer, ruling
    #: 61), so its figures are fed from its shadow row instead: two sources,
    #: both named, rather than one that pretends to be universal.
    from .inert import observe_consume
    observe_consume(decision, min_p=min_p, cleared=cleared)
    if gated and not cleared:
        return None
    if allowed is not None and decision.chosen not in allowed:
        return None
    return decision.chosen


def knob_on(get: Any, name: str) -> bool:
    """The ALLOWLIST form, as `app.py:_on` reads it: only an explicit yes.

    A typo leaves the question OFF, which is the safe direction for every one
    of the three -- CLAUDE.md, 2026-10-02, after a denylist knob read a
    misspelling as enabled.
    """
    return str(get(name, "") or "").strip().lower() in {"1", "true", "yes", "on"}
