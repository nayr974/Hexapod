"""BRIEF 403: the daily notes are findable.

`docs/architecture/personality.md` 3.6 (the tool loop) and 7.2 (the
autobiography). Ryan, 2026-11-08: "what does 'recall_memory' check? The robot
doesn't seem to be able to search it's digests from the nightly summaries",
and, on the amendment: "if the robot specifically searches for a day or time
period, why would there be a 10 line cap?"

Three parts, one behaviour:

* A DAY ASKED FOR IS RETURNED WHOLE -- `kind` day or week, a date, a week, a
  weekday or a range -- every day in it, under a TOKEN budget, saying how many
  were cut; under `any` the days keep at least three of the ten lines and each
  says how to get the day whole.
* THE WHOLE DIGEST IS THE CORPUS -- the episode writer stores the digest's
  other fields on the episode as one bounded `digest_text`, and `episode_text`
  searches it; an old episode without it searches as before.
* THE DESCRIPTION SAYS SO -- one clause in `RECALL_DESCRIPTION`, "your notes on
  a day" in the `kind` description.

NO DATE LITERAL: every day is derived from the box's clock in the same call
(CLAUDE.md), so `make test-clock`'s shifted runs exercise the same arms.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import DEFAULT_TZ

from mind import episodic

aio = pytest.mark.asyncio


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def local_today() -> _dt.date:
    """The robot's own day, the one the nightly writes dates in."""
    return _dt.datetime.now(ZoneInfo(DEFAULT_TZ)).date()


def tools(**overrides) -> dict[str, Any]:
    cfg = dataclasses.replace(ToolsConfig.from_env({}), **overrides)
    return {tool.name: tool for tool in memory_tool.build(cfg)}


def ctx(store) -> ToolContext:
    return ToolContext(store=store, session_id="reachy", run_id="run-403")


async def recall(store, **args):
    return await tools()["recall_memory"].executor(args, ctx(store))


def seed(store, *episodes: dict[str, Any]) -> None:
    state = episodic.empty_state()
    state["episodes"] = [{"beats": [], "salience": 0.4, **e} for e in episodes]
    episodic.save(store, state)


def ago(days: int) -> str:
    return (local_today() - _dt.timedelta(days=days)).isoformat()


def recall_rows(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", {"source": "memory"})
            if r["json"].get("event") == "recall_memory"]


# --------------------------------------------------------------------------
# (1) a day asked for is returned whole
# --------------------------------------------------------------------------


@aio
async def test_A_DAY_CALL_FOR_A_DATE_RETURNS_ITS_SUMMARY_AND_ITS_BEATS(store):
    """Before 403 a day rendered as ONE line, its date and summary: a direct
    lookup handed the model a sentence and kept the beats back."""
    day = ago(3)
    seed(store, {"date": day, "summary": "a slow grey morning",
                 "beats": ["he fixed the kitchen tap", "the kettle sang twice"]})

    got = await recall(store, query=day, kind="day")

    assert got["found"] == 1, got
    whole = got["memories"][0]
    assert whole.startswith(day)
    assert "a slow grey morning" in whole
    assert "he fixed the kitchen tap" in whole
    assert "the kettle sang twice" in whole


@aio
async def test_A_REPEATED_BEAT_IS_SHOWN_ONCE_WITH_ITS_COUNT(store):
    """The live 11-06 had 56 beats, 46 of them two doze marks: the day is
    rendered whole, and a repeated line is one line with how many times."""
    day = ago(2)
    seed(store, {"date": day, "summary": "a dozy day",
                 "beats": ["the walk to the window"] + ["settled into a doze"] * 5})

    whole = (await recall(store, query=day, kind="day"))["memories"][0]

    assert whole.count("settled into a doze") == 1, whole
    assert "x5" in whole, whole


@aio
async def test_A_RANGE_OF_TWELVE_DAYS_RETURNS_ALL_TWELVE_UNDER_THE_BUDGET(store):
    """Every day in the range, newest first -- no line cap, no cut."""
    days = [ago(30 - i) for i in range(12)]
    seed(store, *({"date": d, "summary": f"an ordinary day number {i}",
                   "beats": [f"beat one of day {i}", f"beat two of day {i}"]}
                  for i, d in enumerate(days)))

    got = await recall(store, kind="day", since=days[0], until=days[-1])

    assert got["found"] == 12, got["memories"]
    assert [m.split(" · ")[0] for m in got["memories"]] == list(reversed(days))
    assert got.get("cut_days", 0) == 0
    assert "beat two of day 11" in got["memories"][0]


@aio
async def test_WHEN_THE_BUDGET_BITES_THE_ANSWER_SAYS_HOW_MANY_DAYS_WERE_CUT(store):
    """Each day here is a third of the budget, so twelve cannot fit; the
    newest are kept and the answer names the count it left out."""
    budget = memory_tool.RECALL_STORY_BUDGET_INNER_TOKENS
    from brain.context.blocks import WORDS_PER_TOKEN

    words = int(budget / 3 * WORDS_PER_TOKEN)
    days = [ago(30 - i) for i in range(12)]
    seed(store, *({"date": d, "summary": " ".join(["word"] * words)}
                  for d in days))

    got = await recall(store, kind="day", since=days[0], until=days[-1])

    assert 0 < got["found"] < 12
    assert got["cut_days"] == 12 - got["found"]
    assert str(got["cut_days"]) in got["note"]
    assert got["memories"][0].startswith(days[-1]), "the newest is kept"
    row = recall_rows(store)[-1]
    assert row["whole"] is True and row["cut"] == got["cut_days"]


@aio
async def test_A_WEEKDAY_IS_A_DIRECT_LOOKUP_OF_THE_LAST_SUCH_DAY(store):
    """The description promises "a date or a weekday is a direct lookup"."""
    target = local_today() - _dt.timedelta(days=3)
    older = target - _dt.timedelta(days=7)
    seed(store, {"date": older.isoformat(), "summary": "the week before"},
         {"date": target.isoformat(), "summary": "the one he means"})

    got = await recall(store, query=target.strftime("%A"), kind="day")

    assert got["found"] == 1, got["memories"]
    assert got["memories"][0].startswith(target.isoformat())
    assert recall_rows(store)[-1]["direct"] is True


@aio
async def test_A_WEEK_QUERY_LISTS_THE_DAYS_OF_THAT_WEEK(store):
    """`2026-W45` under `day` is the seven days it covers, not a word search."""
    day = local_today() - _dt.timedelta(days=14)
    monday = day - _dt.timedelta(days=day.weekday())
    inside = [(monday + _dt.timedelta(days=i)).isoformat() for i in (0, 3)]
    outside = (monday - _dt.timedelta(days=1)).isoformat()
    seed(store, *({"date": d, "summary": f"day {d}"} for d in (outside, *inside)))

    got = await recall(store, query=episodic._iso_week(day.isoformat()), kind="day")

    assert [m.split(" · ")[0] for m in got["memories"]] == list(reversed(inside))


@aio
async def test_UNDER_ANY_TWO_DAYS_SURVIVE_FOUR_FACTS_FOUR_MOMENTS_FOUR_LINES(store):
    """The day leg ran LAST and the ten were cut after it, so twelve earlier
    hits left no day at all. The days keep up to three of the ten."""
    t = tools()
    for i in range(4):
        await t["remember_fact"].executor(
            {"who": "ryan", "fact": f"the marimba fact number {i}"}, ctx(store))
        await t["mark_moment"].executor(
            {"moment": f"the marimba moment number {i}", "rests_on": "guess"}, ctx(store))
        store.append("turns", {"session_id": "reachy", "role": "user",
                               "text": f"the marimba line number {i}"}, writer="test")
    days = [ago(4), ago(2)]
    seed(store, *({"date": d, "summary": f"we played the marimba on {d}"}
                  for d in days))

    got = await recall(store, query="marimba", kind="any")

    assert got["found"] == memory_tool.RECALL_MAX_LINES, got["memories"]
    blob = "\n".join(got["memories"])
    for d in days:
        assert f"ask kind=day for {d}" in blob, blob
    story = [m for m in got["memories"] if "ask kind=day" in m]
    assert len(story) == 2 and all(m.endswith(")") for m in story)


# --------------------------------------------------------------------------
# (2) the whole digest is the corpus
# --------------------------------------------------------------------------


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)

    def complete_json(self, messages, schema, *, schema_name="response",
                      max_tokens=None, deadline_s=None, consumer="nightly"):
        if not self.replies:
            raise RuntimeError("no reply queued")
        return self.replies.pop(0)


CURATION: dict[str, Any] = {"threads": [], "today_threads": [], "revise": [],
                            "lately": "", "lately_line": ""}

DIGEST: dict[str, Any] = {
    "day_summary": "a quiet afternoon at the desk",
    "events": ["he moved the lamp"],
    "people": [],
    "emotional_texture": "calm",
    "themes": ["the lamp"],
    "reactions": ["loved the glockenspiel recording he played"],
    "questions": ["why does the lamp hum"],
    "intentions": [],
}


def write_night(store, day: _dt.date) -> dict[str, Any]:
    from mind.nightly import Digest as Context

    context = Context(target_date=day, gateway=Gateway(CURATION), data=dict(DIGEST))
    return episodic.nightly(store, context, day)


@aio
async def test_A_WORD_ONLY_IN_THE_REACTIONS_FINDS_THE_DAY_ONCE_WRITTEN(store):
    """The same day, before and after: as an old episode (summary and beats
    only) the reaction's word finds nothing; written by the nightly it does."""
    day = local_today() - _dt.timedelta(days=1)
    seed(store, {"date": day.isoformat(), "summary": DIGEST["day_summary"],
                 "beats": list(DIGEST["events"])})
    assert (await recall(store, query="glockenspiel", kind="day"))["found"] == 0

    write_night(store, day)

    [episode] = episodic.load(store)["episodes"]
    assert "glockenspiel" in episode["digest_text"]
    assert len(episode["digest_text"]) <= episodic.DIGEST_TEXT_MAX_CHARS
    assert episode["beats"] == list(DIGEST["events"]), "the beats are unchanged"
    assert episode["summary"] == DIGEST["day_summary"]
    got = await recall(store, query="glockenspiel", kind="day")
    assert got["found"] == 1, got["memories"]
    assert "glockenspiel" in got["memories"][0], "rendered whole, notes too"


def test_THE_DIGEST_TEXT_IS_BOUNDED_AND_ITS_LABELS_ARE_NOT_SEARCHED():
    big = {**DIGEST, "reactions": ["x" * 500] * 40}
    from mind.digest import Digest

    text = episodic.digest_text(Digest.coerce(big, date="2000-01-01"), beats=[])
    assert len(text) <= episodic.DIGEST_TEXT_MAX_CHARS
    labelled = episodic.digest_text(Digest.coerce(DIGEST, date="2000-01-01"),
                                    beats=DIGEST["events"])
    assert "Reactions:" in labelled
    corpus = episodic.episode_text({"summary": "s", "digest_text": labelled})
    assert "Reactions" not in corpus and "glockenspiel" in corpus


@aio
async def test_AN_OLD_EPISODE_WITHOUT_THE_FIELD_STILL_MATCHES_ON_ITS_SUMMARY(store):
    old = {"date": ago(40), "summary": "the radiator finally went quiet",
           "beats": ["he bled it"]}
    seed(store, old)

    assert episodic.episode_text(old) == "the radiator finally went quiet he bled it"
    got = await recall(store, query="radiator", kind="day")
    assert got["found"] == 1 and "radiator" in got["memories"][0]


# --------------------------------------------------------------------------
# (3) the description says so
# --------------------------------------------------------------------------


def test_THE_DESCRIPTION_NAMES_THE_DAILY_NOTES():
    built = tools()["recall_memory"]

    assert memory_tool.RECALL_NOTES_CLAUSE in built.description
    assert "notes on each day and week" in memory_tool.RECALL_NOTES_CLAUSE
    assert "a date, a weekday" in memory_tool.RECALL_NOTES_CLAUSE
    assert "your notes on a day" in built.parameters["properties"]["kind"]["description"]


def test_THE_KNOB_OFF_DESCRIPTION_DOES_NOT_PROMISE_DAYS():
    """OFF is the pre-317 tool: no days to look up, so no clause saying so."""
    built = tools(story_recall=False)["recall_memory"]

    assert memory_tool.RECALL_NOTES_CLAUSE not in built.description
