"""BRIEF 944 (rider, planning): engagement's mood pushes have a cause key of
their OWN.

Before, a lively rise was pushed as `"<who>:talking with me"`, the very key
the exchange appraisal mints for a liked talk: on 12-06, 260 lively rises
compounded that shared trace before the appraisal's push met it. Now the
engagement causes are `"<who>:lively talk"` and `"<who>:left hanging"`,
kept apart from the appraisal's: the appraisal is not shown them as standing
causes, and one it mints in those words is kept under their line words
instead. The mood line still reads them in the old words ("Ryan talking with
me"). Pure.
"""

from __future__ import annotations

from brain.mind_loop import exchange_appraisal as X

from mind import engagement, mood


def _rise(who: str = "ryan") -> dict:
    return {"who": who, "move": engagement.RISE, "level": engagement.LIVELY_AT}


def test_an_engagement_rise_and_an_appraisal_push_do_not_share_a_trace() -> None:
    rise = engagement.heard(_rise())
    miss = engagement.heard({"who": "ryan", "move": engagement.MISS})
    assert rise is not None and miss is not None
    assert rise[2] == "ryan:lively talk" and miss[2] == "ryan:left hanging"
    liked = X.validate({"landed": mood.LANDED_LIKED, "strength": 1,
                        "cause": "talking with me", "feeling": ""})
    assert liked is not None
    appraisal_key = f"{X.who_key('Ryan')}:{liked.cause}"
    assert appraisal_key not in (rise[2], miss[2])
    for minted in (engagement.LIVELY_CAUSE, engagement.MISS_CAUSE):
        got = X.validate({"landed": mood.LANDED_LIKED, "strength": 1, "cause": minted,
                          "feeling": ""})
        assert got is not None and f"ryan:{got.cause}" not in (rise[2], miss[2])
    state: dict = {}
    mood.push(state, *rise[:2], cause=rise[2], now=1000.0)
    mood.push(state, 0.1, 0.0, cause=appraisal_key, now=1001.0)
    assert {rise[2], appraisal_key} <= set(state["traces"]), "two traces, not one"


def test_the_appraisal_is_not_shown_engagement_causes_as_its_own() -> None:
    state: dict = {}
    rise = engagement.heard(_rise())
    mood.push(state, *rise[:2], cause=rise[2], now=1000.0)
    mood.push(state, 0.1, 0.0, cause="ryan:the joke", now=1000.0)
    assert X.standing_causes(state, "ryan", 1000.0) == ["the joke"]


def test_the_mood_line_keeps_the_words() -> None:
    assert mood.cause_words("ryan:lively talk", 0.0) == "Ryan talking with me"
    assert mood.cause_words("ryan:left hanging", 0.0) == "Ryan leaving me hanging"
