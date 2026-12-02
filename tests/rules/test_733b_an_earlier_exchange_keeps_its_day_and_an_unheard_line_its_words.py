"""BRIEF 733b: a recalled exchange from an earlier day keeps its day, and the
line he did not hear is carried when he asks what it said.

`personality.md` section 4 (the reply) and section 8 (how it reaches speech).
Live 2026-12-02 (gx10-1, read-only):

* 15:42:27Z the robot volunteered "... I think it was "oranges" ... Does that
  ring a bell?" (turn 48972, run rf17ec31fa09d; `spoken` at 15:42:37, 8256901);
  his volume was down.
* 18:02:05Z, answering "Robot." (50220), it said "I just asked you something
  about oranges" -- 506's own-line block had the line (turn_request 8290753)
  and no word of when it was said, 2 h 20 min before.
* 18:02:17Z "Had your volume down. I didn't hear you if you asked it what
  orange is. What did you say?" (50222). The reply's request (8290903) had NO
  own-line block: `own_line.carried` read his turn as a change of subject
  (`subject`, three content words the matcher did not join to the line). Its
  recall held `fact.ryan.state.asked-you-had-a-bowl-there-a-minute-ago-954cfc9a`
  (told 2026-12-01T21:33:48Z, turn 48271) as `Reachy (own note, not speech) ·
  [fact...] · Asked "You had a bowl there a minute ago, what was in it?" ...`,
  with no stamp; the reply said "I asked what was in the bowl you had a minute
  ago" of yesterday.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm was seen to fail on
w735 (91b3c4e2f) except those marked PIN.
"""

from __future__ import annotations

import datetime as dt

from brain.context import recall as recall_mod
from brain.social import own_line

from tests.rules.test_582_the_conversation_as_messages import stamped_ago, store  # noqa: F401

SESSION = "reachy"
KEY = "fact.ryan.state.asked-you-had-a-bowl-there-a-minute-ago-954cfc9a"
QUESTION = "You had a bowl there a minute ago, what was in it?"
ANSWER = "Chopped up cucumber and blue cheese dressing"
DAY_S = 86400.0


def _told_yesterday(store, monkeypatch) -> None:  # noqa: F811
    """The told fact as `people.told_fact` writes it, a day ago."""
    stamped_ago(monkeypatch, DAY_S - 600)
    text = f'Asked "{QUESTION}", he said: "{ANSWER}"'
    store.set("state", KEY, {"json": {
        "who": "ryan", "fact": text, "kind": "state", "provenance": "stated",
        "pin": False, "valid_until": None, "told_in": "turn:48271",
        "question": QUESTION}}, writer="test")
    store.append("ledger", {"source": "memory", "json": {
        "event": "told_fact", "family": "memory", "key": KEY, "who": "ryan",
        "fact": text, "kind": "state", "provenance": "stated",
        "told_in": "turn:48271"}}, writer="test")
    monkeypatch.undo()


def _line_for(result) -> str:
    return next((line for line in result.block.splitlines() if "cucumber" in line), "")


# ------------------------------------ (1) an earlier exchange keeps its day


def test_a_recalled_told_fact_from_yesterday_carries_its_day(store, monkeypatch):  # noqa: F811
    """RED on 91b3c4e2f: the ledger hit had no `ts`, so the line had no stamp."""
    _told_yesterday(store, monkeypatch)
    got = recall_mod.recall(store, "what was in the bowl, cucumber dressing?",
                            session_id=SESSION, deadline_s=None)
    line = _line_for(got)
    assert line, got.block
    told = store.query("ledger", order="id desc", limit=1)[0]["ts"]
    day = dt.datetime.fromisoformat(told.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    assert line.startswith(f"- {day} "), line


def test_a_recalled_exchange_is_never_a_minute_ago(store, monkeypatch):  # noqa: F811
    """The question's own "a minute ago" was true when he was asked, not
    now: it is worded with the day it was said. RED on 91b3c4e2f: the reply
    took it as now ("the bowl you had a minute ago")."""
    _told_yesterday(store, monkeypatch)
    got = recall_mod.recall(store, "what was in the bowl, cucumber dressing?",
                            session_id=SESSION, deadline_s=None)
    line = _line_for(got)
    assert "a minute ago" not in line and "just now" not in line, line
    assert ANSWER in line


def test_relative_time_in_a_recalled_line_is_its_day():
    """`dated` words a relative time by the row's day. PURE."""
    at = "2026-12-01T21:33:48.480Z"
    out = recall_mod.dated('Asked "You had a bowl there a minute ago, what was in it?"', at)
    assert "a minute ago" not in out and "on 2026-12-01" in out, out
    assert recall_mod.dated("nothing relative here", at) == "nothing relative here"  # PIN


# --------------------------- (2) the unheard line, when he asks what it said

LINE = ("Hey Ryan, random thought: I've been turning over what that mystery word from "
        "last week was, and I think it was \"oranges\" -- you were saying it out loud that "
        "same day. Does that ring a bell?")
WANT = ("Strongest candidate yet: \"oranges\", which he was saying out loud that very day "
        "(day log 2026-11-29). Not resolved, because I have no audio and he hedged.")


def _turns(*texts: str) -> list[dict]:
    out = []
    for i, text in enumerate(texts):
        out.append({"role": "user", "source": "voice", "text": text,
                    "ts": f"2026-12-02T18:02:{3 + 14 * i:02d}.000Z"})
        out.append({"role": "assistant", "text": "(reply)"})
    return out[:-1]


def test_he_asks_what_it_said_and_the_line_is_carried():
    """RED on 91b3c4e2f: `carried` read his question as a new subject."""
    row = {"said": LINE, "want": WANT}
    live, why = own_line.carried(row, _turns(
        "Robot.",
        "Had your volume down. I didn't hear you if you asked it what orange is. "
        "What did you say?"))
    assert live, why


def test_a_new_subject_still_ends_the_line():
    """PIN (506): a turn of his on another subject is not the line's."""
    row = {"said": LINE, "want": WANT}
    live, why = own_line.carried(row, _turns(
        "Robot.", "Can you put on some Miles Davis in the kitchen?"))
    assert not live and why == "subject"


def test_the_line_says_when_it_was_said():
    """18:02:05Z "I just asked you" of a line said at 15:42: the block says
    when. RED on 91b3c4e2f: the block named no time."""
    at = dt.datetime(2026, 12, 2, 15, 42, 27, tzinfo=dt.UTC).timestamp()
    text = own_line.render({"said": LINE, "want": WANT, "at": at}, now=at + 8378)
    assert "2 hours 19 minutes ago" in text, text
    assert "just" not in text.split(LINE)[0]
