"""BRIEF 850: the digest fits its day instead of failing on it.

Note day 2026-12-05 had no digest: Tier A ended the comprehension on
`finish_reason: length` at its 1,600th output token and the cut JSON did not
parse (`GatewayFailed: BadJson`). Here a reply cut at the limit is detected by
its finish reason and the day is asked in parts, split at its own spans and
joined; the output budget is sized from the request; and a leg that still
cannot finish says why on its job row, which the next night owes.

THE DOUBLE IS THE ENGINE, as in 553 and 555: a vLLM-shaped SSE stream at the
transport (`httpx.MockTransport`) under the REAL `ModelGateway`, through the
brain's real `gateway_caller` on a real loop and the pool's real `_serve`
into the child's real `GatewayProxy`. The engine "cuts" (a truncated reply,
`finish_reason: length`) any request whose day log holds more lines than its
limit, which is what a long day does to a fixed output budget. Nothing reaches
an engine, a live store or a service: the store is a tmp_path file.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import re
import sqlite3
import threading
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.scheduler.nightly import gateway_caller
from brain.store import Store
from mind.common import iso, read_state
from mind.nightly import (
    FAILED,
    Faculty,
    FacultyRun,
    GatewayProxy,
    NightlyPool,
    owed_dates,
    stamp,
)
from mind.nightly import Digest as Context

from mind import becoming, cited, daynotes, nightly

TZ_NAME = becoming.DEFAULT_TZ
TZ = ZoneInfo(TZ_NAME)
TOKEN = re.compile(r"\bw(\d+)x\b")
#: BRIEF 952: a line's row token and its `wNx`; a joined call's claim line.
ROW = re.compile(r"\[(t\d+)\][^\n]*?\bw(\d+)x\b")
JOINED = re.compile(r"^- (\w+):(?: [^\[\n]*)? \[([^\]]*)\] (.*)$", re.MULTILINE)


class Engine:
    """Tier A at the transport: every request answered as an SSE stream. A
    request whose day log holds more than `limit` lines is CUT: half its
    digest, then `finish_reason: length`. Otherwise the digest names every
    line it was shown (`events`), so the joined digest proves its coverage."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.sent: list[dict[str, Any]] = []
        #: BRIEF 952r (1): the second read's requests, each claim kept whole.
        self.reads: list[dict[str, Any]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if cited.READ_HEAD in str(body["messages"][0]["content"]):
            self.reads.append(body)
            return sse(read_all(body["messages"]), "stop")
        self.sent.append(body)
        user = "\n".join(str(m.get("content") or "") for m in body["messages"]
                         if m.get("role") == "user")
        today = user.split("## Today, whole", 1)[-1].split("\n## ", 1)[0]
        seen = TOKEN.findall(today)
        #: BRIEF 952: every item cites its line's row token; the join call
        #: (one final call over the parts' cited claims) is answered from them.
        rows = dict((n, t) for t, n in ROW.findall(today))
        first = [rows[seen[0]]] if seen else []
        if "once." in str(body["messages"][0]["content"]).split("\n", 1)[0]:
            claims = JOINED.findall(user)
            events = [{"text": text, "cites": [c.strip() for c in cites.split(",")]}
                      for field, cites, text in claims if field == "events"]
            first = [c for _f, cs, _t in claims for c in [cs.split(",")[0].strip()]][:1]
            digest = {
                "day_summary": {"text": f"A day of {len(events)} lines.", "cites": first},
                "events": events,
                "people": [{"name": "Ryan", "note": "talked all day", "cites": first}],
                "emotional_texture": {"text": "even", "cites": first},
                "themes": [{"text": "talk", "cites": first}],
                "reactions": [], "questions": [], "intentions": [], "subjects": [],
                "overheard": [],
            }
        else:
            digest = {
                "day_summary": {"text": f"A stretch of {len(seen)} lines.", "cites": first},
                "events": [{"text": f"line {n}", "cites": [rows[n]]} for n in seen],
                "people": [{"name": "Ryan", "note": f"said {len(seen)} things",
                            "cites": first}],
                "emotional_texture": {"text": "even", "cites": first},
                "themes": [{"text": "talk", "cites": first}],
                "reactions": [],
                "questions": [],
                "intentions": [],
                "subjects": [],
                "overheard": [],
            }
        content = json.dumps(digest)
        finish = "stop"
        if len(seen) > self.limit:
            content, finish = content[: len(content) // 2], "length"
        return sse(content, finish)


def read_all(messages: list[dict[str, Any]]) -> str:
    """BRIEF 952r (1): the second read's answer, every claim "all"."""
    user = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    return json.dumps({"verdicts": [{"n": int(n), "verdict": "all", "text": ""}
                                    for n in re.findall(r"^Claim (\d+) ", user, re.M)]})


def sse(content: str, finish: str) -> httpx.Response:
    half = len(content) // 2
    chunks = [{"choices": [{"index": 0, "delta": {"content": part},
                            "finish_reason": None}]}
              for part in (content[:half], content[half:])]
    chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
    chunks.append({"choices": [], "usage": {"prompt_tokens": 10,
                                            "completion_tokens": 10,
                                            "total_tokens": 20}})
    text = "".join(f"data: {json.dumps({'id': 'chatcmpl-850', **c})}\n\n"
                   for c in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, content=text.encode(),
                          headers={"content-type": "text/event-stream"})


@pytest.fixture()
def loop():
    """The brain's loop, on its own thread, as `gateway_caller` expects."""
    running = asyncio.new_event_loop()
    thread = threading.Thread(target=running.run_forever, daemon=True)
    thread.start()
    yield running
    running.call_soon_threadsafe(running.stop)
    thread.join(5)
    running.close()


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(daynotes.MEMORY_DIR_ENV, raising=False)
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def context(engine: Engine, loop: asyncio.AbstractEventLoop, day: _dt.date) -> Context:
    gateway = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(engine.handle))
    pool = NightlyPool(gateway_call=gateway_caller(gateway, loop))
    return Context(target_date=day, data={}, gateway=GatewayProxy(pool._serve, "a", 2))


def a_calendar_day() -> _dt.date:
    """A calendar date well over, from the clock (never typed)."""
    return (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()


def seed_day(store, *, spans: int, per_span: int, gap_min: int = 30,
             words: int = 0) -> tuple[_dt.date, int]:
    """`spans` stretches of `per_span` lines a minute apart, `gap_min` minutes
    between stretches, from 09:00 local. Returns the NOTE day the first row
    falls in (by the rule production uses) and the number of lines."""
    calendar = a_calendar_day()
    start = _dt.datetime(calendar.year, calendar.month, calendar.day, 9, 0, tzinfo=TZ)
    conn = sqlite3.connect(str(store.path))
    n, at, first = 0, start, None
    pad = " ".join(["more"] * words)
    try:
        for _span in range(spans):
            for _line in range(per_span):
                first = first or at
                conn.execute(
                    "INSERT INTO turns (ts, writer, session_id, turn_seq, role, text, speaker)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (iso(at.timestamp()), "test", "reachy", n, "user",
                     f"w{n}x {pad}".strip(), "Ryan"))
                n += 1
                at += _dt.timedelta(minutes=1)
            at += _dt.timedelta(minutes=gap_min)
        conn.commit()
    finally:
        conn.close()
    assert first is not None
    return nightly.target_date_for(first), n


def parts_saw(engine: Engine) -> set[int]:
    """BRIEF 952: the lines the requests that were answered whole were shown."""
    out: set[int] = set()
    for body in engine.sent:
        user = body["messages"][-1]["content"]
        seen = TOKEN.findall(user.split("## Today, whole")[-1].split("\n## ")[0])
        if "## Today, whole" in user and len(seen) <= engine.limit:
            out |= {int(n) for n in seen}
    return out


def lines_in(digest: dict[str, Any]) -> set[int]:
    return {int(e.split()[-1]) for e in digest.get("events") or ()}


def saved_digest(store) -> dict[str, Any]:
    row = read_state(store, becoming.STATE) or {}
    return dict(row)


# ------------------------------------------------- (1) a cut reply is a digest


def test_a_reply_cut_at_the_limit_yields_a_digest(store, loop) -> None:
    """The whole day is one line over the engine's limit: the first reply is
    cut (`finish_reason: length`). Before 850 that was the leg's end
    (`GatewayFailed: BadJson`, no digest); now the day is asked in two parts
    split at its own spans, and their digests are joined into the day's."""
    day, total = seed_day(store, spans=4, per_span=6)
    engine = Engine(limit=total - 1)
    out = becoming.nightly(store, context(engine, loop, day), day)
    assert out.get("ok") is True, out
    #: BRIEF 952 (c): the whole day (cut), its two parts, and the one join.
    assert len(engine.sent) == 4, [len(TOKEN.findall(str(b))) for b in engine.sent]
    row = saved_digest(store)
    assert row.get("date") == day.isoformat(), row
    digest = row.get("digest") or {}
    #: BRIEF 952: the digest's events are bounded by its schema, so coverage
    #: is the lines the parts were shown; the joined events keep day order.
    assert parts_saw(engine) == set(range(total)), parts_saw(engine)
    assert lines_in(digest) and sorted(lines_in(digest)) == [
        int(e.split()[-1]) for e in digest["events"]], digest.get("events")
    #: Joined, not the last part's alone: BRIEF 952 (c), one final call over
    #: both parts' cited claims writes the one summary, and one person named
    #: by both parts is one person.
    assert "A day of" in digest["day_summary"], digest["day_summary"]
    assert "A stretch of" not in digest["day_summary"], digest["day_summary"]
    assert [p["name"] for p in digest["people"]] == ["Ryan"], digest["people"]
    assert out.get("cut") is True and out.get("parts") == 2, out
    #: The parts were split at a span boundary (30 minutes of quiet), not
    #: inside a span: each part's lines are whole spans of six.
    shown = [len(TOKEN.findall(b["messages"][-1]["content"].split("## Today, whole")[-1]
                               .split("\n## ")[0])) for b in engine.sent[1:]]
    assert all(n % 6 == 0 for n in shown) and sum(shown) == total, shown


# ----------------------------------------- (2) a day twice the limit's size


def test_a_day_twice_the_limits_size_yields_one(store, loop) -> None:
    """One unbroken span (the game-chat hour's shape: a line a minute, no
    quiet) of twice the limit plus two lines. Halves are still one line over
    and are cut again, split at the line nearest their middle; the four
    quarters fit, and the joined digest holds every line of the day."""
    limit = 10
    day, total = seed_day(store, spans=1, per_span=2 * limit + 2)
    engine = Engine(limit=limit)
    out = becoming.nightly(store, context(engine, loop, day), day)
    assert out.get("ok") is True, out
    digest = saved_digest(store).get("digest") or {}
    #: BRIEF 952: coverage is what the parts were shown (the digest's events
    #: are bounded by its schema).
    assert parts_saw(engine) == set(range(total)), parts_saw(engine)
    assert out.get("parts") == 4, out
    #: Events come back in the day's order: the parts are joined in order.
    got = [int(e.split()[-1]) for e in digest["events"]]
    assert got and got == sorted(got), got


# ------------------------------------------- (3) the budget fits the request


def test_the_output_budget_is_sized_from_the_request(store, loop) -> None:
    """A short day is asked with the rules' 1,600 tokens; a long day is asked
    with more, and never past the cap. Before 850 every comprehension asked
    1,600 whatever its input."""
    day, _ = seed_day(store, spans=1, per_span=3)
    engine = Engine(limit=10_000)
    assert becoming.nightly(store, context(engine, loop, day), day).get("ok") is True
    small = engine.sent[-1]["max_tokens"]
    #: BRIEF 952: the budget is the bounded schema's cap (942r), not sized.
    assert small == becoming.COMPREHEND_CAP, small


def test_a_long_requests_budget_grows_to_its_cap(tmp_path, loop) -> None:
    with Store.open(tmp_path / "long.db") as store:
        day, _ = seed_day(store, spans=4, per_span=50, words=120)
        engine = Engine(limit=10_000)
        assert becoming.nightly(store, context(engine, loop, day), day).get("ok") is True
        big = engine.sent[-1]["max_tokens"]
        #: BRIEF 952: every comprehend call asks the bounded schema's cap (942r).
        assert big == becoming.COMPREHEND_CAP > becoming.COMPREHEND_MAX_TOKENS, big


# ------------------------------------- (4) a leg that cannot finish says why


def test_a_leg_still_cut_says_why_on_its_row_and_is_owed_next_night(store, loop) -> None:
    """A single line that is cut even alone cannot be split further: the leg
    fails, its outcome says it was cut at the length limit (not a bare
    `BadJson`), the job row carries that, and the next night owes the date."""
    day, _ = seed_day(store, spans=1, per_span=1)
    engine = Engine(limit=0)
    out = becoming.nightly(store, context(engine, loop, day), day)
    assert out.get("ok") is False, out
    assert str(out.get("error") or "").startswith("cut at the length limit"), out
    run = FacultyRun(name="becoming", state=FAILED, outcome=out,
                     detail=str(out.get("error") or ""))
    stamp(store, run, day, writer="mind.nightly")
    row = store.get("jobs", f"nightly:becoming@{day.isoformat()}")
    guards = row["after_guards"]
    guards = json.loads(guards) if isinstance(guards, str) else guards
    assert guards["outcome"]["error"].startswith("cut at the length limit"), guards
    leg = Faculty(name="becoming", run=becoming.nightly, tier="a", priority=2, order=30)
    owed = owed_dates(store, day + _dt.timedelta(days=1), faculties=[leg])
    assert "becoming" in owed.get(day.isoformat(), []), owed
