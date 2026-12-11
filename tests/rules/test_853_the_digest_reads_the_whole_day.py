"""BRIEF 853: the digest reads the whole note day, his conversation first.

Note day 12-05's log was cut at 200,000 characters, at turn 53300 (about
23:05Z): half the day, and ~290k of its characters were the inner life's own
session (`reachy-iv`). Now:

(1) no cap on the day: the digest reads the whole note day in as many parts as
    its size needs, and joins them;
(2) his conversation is the spine and is never crowded out; the inner life is
    read as what it kept (its mull rows), in its own part, never as its
    transcript;
(3) what was not said to it is marked: an overheard turn (and, on a day before
    843, a line 843's rule refuses) is rendered as overheard, and a canned
    fault line or an engine-down ack is not rendered as its talk to him.

THE DOUBLE IS THE ENGINE, as in 850: an SSE stream at the transport under the
REAL `ModelGateway`, `gateway_caller`, the pool's `_serve` and the child's
`GatewayProxy`. Every day here is derived from the rows it seeds (the note day
of the first row, by `nightly.target_date_for`); nothing reaches a live store.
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
from mind.common import iso
from mind.nightly import Digest as Context
from mind.nightly import GatewayProxy, NightlyPool

from mind import becoming, cited, daynotes, nightly

TZ_NAME = becoming.DEFAULT_TZ
TZ = ZoneInfo(TZ_NAME)
TALK = re.compile(r"\bw(\d+)x\b")
THOUGHT = re.compile(r"\bt(\d+)y\b")
#: BRIEF 952: a line's row token and its marker; a joined call's claim line.
TALK_ROW = re.compile(r"\[(t\d+)\][^\n]*?\bw(\d+)x\b")
THOUGHT_ROW = re.compile(r"\[(m\d+)\][^\n]*?\bt(\d+)y\b")
JOINED = re.compile(r"^- (\w+):(?: [^\[\n]*)? \[([^\]]*)\] (.*)$", re.MULTILINE)
LIVE = "reachy"
INNER = "reachy-iv"
LOST = "Sorry, I lost that. Could you say it again?"


def _section(user: str, head: str) -> str:
    if head not in user:
        return ""
    return user.split(head, 1)[1].split("\n## ", 1)[0]


class Engine:
    """Tier A at the transport. Each reply names the first and the last of
    the talk lines (`wNx`) and the thoughts (`tNy`) it was shown, so the
    joined digest says which stretches of the day were read."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def user(self, i: int) -> str:
        return "\n".join(str(m.get("content") or "") for m in self.sent[i]["messages"]
                         if m.get("role") == "user")

    def talk_seen(self) -> set[int]:
        return {int(n) for i in range(len(self.sent))
                for n in TALK.findall(_section(self.user(i), "## Today, whole"))}

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if cited.READ_HEAD in str(body["messages"][0]["content"]):
            #: BRIEF 952r (1): the second read, each claim kept as written.
            asked = "\n".join(str(m.get("content") or "") for m in body["messages"]
                              if m.get("role") == "user")
            return self.stream(json.dumps({"verdicts": [
                {"n": int(n), "verdict": "all", "text": ""}
                for n in re.findall(r"^Claim (\d+) ", asked, re.M)]}))
        self.sent.append(body)
        user = self.user(len(self.sent) - 1)
        talk = [int(n) for n in TALK.findall(_section(user, "## Today, whole"))]
        thought = [int(n) for n in THOUGHT.findall(_section(user, "## What it thought"))]
        #: BRIEF 952: each event cites its line's token; the join call (one
        #: final call over the parts' cited claims) keeps their events.
        talk_rows = {int(n): t for t, n in TALK_ROW.findall(_section(user, "## Today, whole"))}
        thought_rows = {int(n): t for t, n in THOUGHT_ROW.findall(
            _section(user, "## What it thought"))}
        events = [{"text": f"talk {n}", "cites": [talk_rows[n]]}
                  for n in (talk[:1] + talk[-1:])]
        events += [{"text": f"thought {n}", "cites": [thought_rows[n]]}
                   for n in (thought[:1] + thought[-1:])]
        if "once." in str(body["messages"][0]["content"]).split("\n", 1)[0]:
            joined = [{"text": text, "cites": [c.strip() for c in cites.split(",")]}
                      for field, cites, text in JOINED.findall(user) if field == "events"]
            events = joined[:1] + joined[-1:]  # the day's first and last line
        first = events[0]["cites"] if events else []
        content = json.dumps({
            "day_summary": {"text": f"{len(talk)} lines.", "cites": first}, "events": events,
            "people": [], "emotional_texture": {"text": "even", "cites": first},
            "themes": [], "reactions": [], "questions": [], "intentions": [],
            "subjects": [], "overheard": []})
        return self.stream(content)

    @staticmethod
    def stream(content: str) -> httpx.Response:
        half = len(content) // 2
        chunks = [{"choices": [{"index": 0, "delta": {"content": part},
                                "finish_reason": None}]}
                  for part in (content[:half], content[half:])]
        chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 10,
                                                "completion_tokens": 10,
                                                "total_tokens": 20}})
        text = "".join(f"data: {json.dumps({'id': 'chatcmpl-853', **c})}\n\n"
                       for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, content=text.encode(),
                              headers={"content-type": "text/event-stream"})


@pytest.fixture()
def loop():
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


def morning() -> _dt.datetime:
    """09:00 local on a calendar day well over, from the clock (never typed)."""
    day = (_dt.datetime.now(TZ) - _dt.timedelta(days=5)).date()
    return _dt.datetime(day.year, day.month, day.day, 9, 0, tzinfo=TZ)


class Seeder:
    """Rows into `turns` (and `ledger`) at stamps that advance."""

    def __init__(self, store) -> None:
        self.conn = sqlite3.connect(str(store.path))
        self.store = store
        self.at = morning()
        self.first: _dt.datetime | None = None

    def turn(self, *, role: str, text: str, session: str = LIVE, source: str | None = None,
             speaker: str | None = None, outcome: str | None = None,
             step_s: float = 60.0) -> int:
        self.first = self.first or self.at
        cur = self.conn.execute(
            "INSERT INTO turns (ts, writer, session_id, role, text, speaker, source,"
            " speech_outcome) VALUES (?,?,?,?,?,?,?,?)",
            (iso(self.at.timestamp()), "test", session, role, text, speaker, source, outcome))
        self.at += _dt.timedelta(seconds=step_s)
        return int(cur.lastrowid)

    def gap(self, minutes: int) -> None:
        self.at += _dt.timedelta(minutes=minutes)

    def done(self) -> _dt.date:
        self.conn.commit()
        self.conn.close()
        assert self.first is not None
        return nightly.target_date_for(self.first)


# ------------------------------------------- (1) no cap: its last hour is read


def test_a_500k_character_day_yields_a_digest_naming_its_last_hour(store, loop) -> None:
    """500 lines of ~1,000 characters each, a span every 25 lines. Before
    853 the log stopped at 200,000 characters and nothing after it reached
    the model; now the day is asked in parts as its size needs and the joined
    digest names a line of its last hour."""
    seed = Seeder(store)
    pad = " ".join(["word"] * 195)
    for n in range(500):
        if n and n % 25 == 0:
            seed.gap(30)
        seed.turn(role="user", source="voice", speaker="Ryan", text=f"w{n}x {pad}",
                  step_s=50.0)
    day = seed.done()
    engine = Engine()
    out = becoming.nightly(store, context(engine, loop, day), day)
    assert out.get("ok") is True, out
    digest = (becoming.load_row(store).get("digest") or {})
    assert "talk 499" in digest.get("events", []), digest.get("events")
    assert engine.talk_seen() == set(range(500))
    assert out.get("parts", 1) >= 5, out


# ------------------------------- (2) his conversation is the day's spine


def test_his_turns_all_reach_the_digest_when_the_inner_session_is_60_percent(
        store, loop) -> None:
    """His 120 lines and its replies, interleaved with the inner life's own
    session at 60% of the day's characters. Every line of his reaches the
    model; none of the inner transcript does (it is read by what it kept)."""
    seed = Seeder(store)
    pad = " ".join(["word"] * 300)
    his = []
    for n in range(120):
        his.append(n)
        seed.turn(role="user", source="voice", speaker="Ryan", text=f"w{n}x I said this")
        seed.turn(role="assistant", text=f"reply {n} {pad[:600]}", outcome="spoken")
        seed.turn(role="assistant", session=INNER, text=f"innertranscript {pad}")
    day = seed.done()
    rows_chars = sqlite3.connect(str(store.path)).execute(
        "SELECT session_id, SUM(LENGTH(text)) FROM turns GROUP BY 1").fetchall()
    chars = dict(rows_chars)
    assert chars[INNER] / (chars[INNER] + chars[LIVE]) >= 0.6, chars
    engine = Engine()
    out = becoming.nightly(store, context(engine, loop, day), day)
    assert out.get("ok") is True, out
    assert engine.talk_seen() == set(his)
    assert not any("innertranscript" in engine.user(i) for i in range(len(engine.sent)))


def test_the_inner_life_is_read_as_what_it_kept(store) -> None:
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="w0x hello")
    seed.turn(role="assistant", session=INNER, text="innertranscript long musing")
    at = seed.at.timestamp()
    day = seed.done()
    store.append("ledger", {"source": becoming.MULL_SOURCE, "json": {
        "event": becoming.MULL_EVENT, "at": iso(at), "ts": iso(at), "about": "quiet",
        "ran": True, "left": "finding", "detail": "t7y the parkrun has no record"}},
        writer="brain.mind_loop")
    store.append("ledger", {"source": becoming.MULL_SOURCE, "json": {
        "event": becoming.MULL_EVENT, "at": iso(at), "ts": iso(at), "about": "quiet",
        "ran": True, "left": "nothing", "detail": "t8y nothing came of it"}},
        writer="brain.mind_loop")
    #: The ledger's own stamp is the write time; a live mull row's is its pass.
    conn = sqlite3.connect(str(store.path))
    conn.execute("UPDATE ledger SET ts=? WHERE source=?", (iso(at), becoming.MULL_SOURCE))
    conn.commit()
    conn.close()
    sections = becoming.gather_corpus(store, day)
    text = becoming.render_corpus(sections, day)
    assert "t7y the parkrun has no record" in _section(text, "## What it thought")
    assert "t8y" not in text and "innertranscript" not in text


# ------------------------------------------- (3) what was not said to it


def test_an_overheard_turn_is_rendered_as_overheard(store) -> None:
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="w0x hello robot")
    seed.turn(role="user", source="overheard", speaker="speaker_1",
              text="Grab the one on the left.")
    day = seed.done()
    today = becoming.gather_corpus(store, day)["log"]["today"]
    line = next(x for x in today.splitlines() if "Grab the one" in x)
    assert "overheard" in line and "not said to it" in line, line


def test_a_canned_line_is_not_rendered_as_its_talk(store) -> None:
    seed = Seeder(store)
    seed.turn(role="user", source="voice", speaker="Ryan", text="w0x hello robot")
    seed.turn(role="assistant", text=LOST, outcome="spoken")
    seed.turn(role="assistant", text="[glanced at him; my thinking was offline]")
    day = seed.done()
    today = becoming.gather_corpus(store, day)["log"]["today"]
    assert LOST not in today and "my thinking was offline" not in today, today
    assert today.count("fixed fault line") == 2, today


def test_a_pre_843_line_843_refuses_is_rendered_as_overheard(store) -> None:
    """A day gated before 843 (no `renewal` on the gate rows): the robot's
    lost line, then, past the reply window, a room line admitted on the
    window alone (`open`). The landed rule refuses it (858: the lost line
    moves no window, so the conversation had closed); the corpus renders it
    as overheard. A line he opened by name stays his."""
    seed = Seeder(store)
    rows = []
    for text, why in (("w0x Hey robot, you there?", "name"), ("w1x Grab the one on the left.",
                                                                "open"),
                      ("w2x Nice, that was close.", "open")):
        at = seed.at.timestamp()
        seed.turn(role="user", source="voice", speaker="speaker_1", text=text, step_s=5)
        seed.turn(role="assistant", text=LOST, outcome="spoken", step_s=120)
        rows.append((at, why))
    day = seed.done()
    for at, why in rows:
        store.append("ledger", {"source": "gateway", "json": {
            "kind": "gate", "session_id": LIVE, "speaker": "speaker_1", "trigger": "voice",
            "admit": True, "gate": "addressing", "reason": "",
            "detail": {"addressing": {"from": "open", "to": "open", "why": why}}}},
            writer="brain.turn")
        conn = sqlite3.connect(str(store.path))
        conn.execute("UPDATE ledger SET ts=? WHERE id=(SELECT MAX(id) FROM ledger)",
                     (iso(at + 0.01),))
        conn.commit()
        conn.close()
    sections = becoming.gather_corpus(store, day)
    lines = sections["log"]["today"].splitlines()
    named = next(x for x in lines if "w0x" in x)
    assert "overheard" not in named, named
    for token in ("w1x", "w2x"):
        line = next(x for x in lines if token in x)
        assert "overheard" in line, line
    assert sections["log"].get("refused_843") == 2, sections["log"]


def test_a_line_843_itself_gated_is_not_replayed(store) -> None:
    """The same lines on gate rows that carry `renewal` (843 gated them and
    admitted them): nothing is replayed, they stay his."""
    seed = Seeder(store)
    rows = []
    for text in ("w1x Grab the one on the left.", "w2x Nice, that was close."):
        at = seed.at.timestamp()
        seed.turn(role="user", source="voice", speaker="speaker_1", text=text, step_s=5)
        seed.turn(role="assistant", text=LOST, outcome="spoken", step_s=5)
        rows.append(at)
    day = seed.done()
    for at in rows:
        store.append("ledger", {"source": "gateway", "json": {
            "kind": "gate", "session_id": LIVE, "speaker": "speaker_1", "trigger": "voice",
            "admit": True, "gate": "addressing", "reason": "",
            "detail": {"addressing": {"why": "open", "renewal": "answer"}}}},
            writer="brain.turn")
        conn = sqlite3.connect(str(store.path))
        conn.execute("UPDATE ledger SET ts=? WHERE id=(SELECT MAX(id) FROM ledger)",
                     (iso(at + 0.01),))
        conn.commit()
        conn.close()
    sections = becoming.gather_corpus(store, day)
    assert "overheard" not in sections["log"]["today"], sections["log"]["today"]
    assert sections["log"].get("refused_843") == 0


# ------------------------------------------- the copies held to their owners


def test_the_copied_names_equal_their_owners() -> None:
    from brain.context.canned import CANNED_LINES
    from brain.mind_loop.inner_life import MULL_EVENT

    from mind import recount, selfhood
    assert becoming.CANNED_LINES == CANNED_LINES
    assert becoming.MULL_EVENT == MULL_EVENT
    assert becoming.LIVE_SESSION == recount.LIVE_SESSION
    assert becoming.THINKING_SESSION == selfhood.THINKING_SESSION
