"""BRIEF 691: the chat log shows how lively the talk is and what it thought of adding.

His words: "I'd like to see the liveliness score or followup log in the console
chat log". Three quiet lines, each from rows its writers already write
(`brain.console.asides`), pushed by an append hook (`events.asides_tap`,
`noticed`'s pattern), loaded with the chips (`/api/mind/inner_life`'s
`asides`), placed by row id under their turn and hidden by one setting.

Every line's text is asserted from fixture rows shaped as gx10-1's own rows
read 2026-11-29 (read-only): `social.engagement` 7825533 and 7825175, the
`afterthought` rows 7825559 and 7811071, the `social.act` row 7776473.
"""

from __future__ import annotations

import datetime as _dt
import subprocess
from pathlib import Path

import pytest
from brain.console import asides, events
from brain.store import Store
from brain.store import store as store_mod

REPO = Path(__file__).resolve().parents[2]
SESSION = "reachy"
BENCH = "bench-691"
T0 = _dt.datetime(2026, 11, 29, 7, 0, 0, tzinfo=_dt.UTC)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-691.db") as handle:
        yield handle


@pytest.fixture
def clock(monkeypatch):
    """The store's stamp, stepped by hand (seconds after `T0`)."""
    now = {"s": 0.0}

    def stamp() -> str:
        at = T0 + _dt.timedelta(seconds=now["s"])
        return at.strftime("%Y-%m-%dT%H:%M:%S.") + f"{at.microsecond // 1000:03d}Z"

    monkeypatch.setattr(store_mod, "utcnow", stamp)
    monkeypatch.setattr(asides, "_live_session", lambda: SESSION)
    return now


def turn(store, role, text, run, *, session=SESSION, source="voice", spoken_ms=None):
    row = {"session_id": session, "role": role, "text": text, "run_id": run}
    if role == "user":
        row["source"] = source
    else:
        row["speech_outcome"] = "spoken"
        if spoken_ms is not None:
            row["spoken_ms"] = spoken_ms
    return store.append("turns", row, writer="test")


def ledger(store, source, body):
    return store.append("ledger", {"source": source, "json": body}, writer="test")


def row_of(store, rid):
    return store.query("ledger", where={"id": rid}, limit=1)[0]


def move(**kw):
    body = {"event": "social.engagement", "ts": "2026-11-29T07:00:00.000Z",
            "who": "speaker_1", "trace": 0.5, "momentum": 1.0}
    body.update(kw)
    return body


# ------------------------------------------------------------ (1) the level


def test_a_rise_reads_its_number_bar_way_and_why():
    #: gx10-1's 7825533, as written.
    body = move(move="rise", why="follow_up", before=0.8127, level=0.9509, delta=0.1383,
                trace=1.4038, momentum=3.1569, turn_id=45903)
    assert asides.tempo_of(body) == pytest.approx(1.5, abs=0.01)
    assert asides.liveliness_line(body) == (
        "liveliness 0.95 ▰▰▰▰▰▰▰▰ ↑ +0.14"
        " · contentful and quick, answering its question")
    #: 7825405: a slower answer (tempo 1.17, about 11 s) is contentful only.
    slow = move(move="rise", why="reply", before=0.8558, level=0.9438, delta=0.0879,
                trace=1.2846, momentum=3.3781)
    assert asides.liveliness_line(slow).endswith("↑ +0.09 · contentful")


def test_an_acknowledgement_a_command_a_miss_not_now_and_a_spend():
    ack = move(move="neutral", why="reply", before=0.8238, level=0.8238, delta=0.0)
    assert asides.liveliness_line(ack) == (
        "liveliness 0.82 ▰▰▰▰▰▰▰▱ = · an acknowledgement")
    command = move(move="neutral", why="command", before=0.4, level=0.4, delta=0.0)
    assert asides.liveliness_line(command).endswith("= · a command")
    miss = move(move="miss", why="follow_up", before=0.5, level=0.2, delta=-0.3)
    assert asides.liveliness_line(miss) == (
        "liveliness 0.20 ▰▰▱▱▱▱▱▱ ↓ −0.30"
        " · a miss: no real answer to its question")
    second = move(move="miss", why="volunteered", before=0.2, level=0.0, delta=-0.2)
    assert asides.liveliness_line(second).endswith(
        "a miss: a brush-off to what it brought up; the second in a row, back to nothing")
    not_now = move(move="zero", why="told_silent", before=0.6, level=0.0, delta=-0.6)
    assert asides.liveliness_line(not_now).endswith("↓ −0.60 · “not now”")
    spent = move(move="spend", why="volunteered", before=0.8, level=0.6, delta=-0.2)
    assert asides.liveliness_line(spent).endswith(
        "↓ −0.20 · a volunteered line spent some")


def test_a_turn_that_leaves_it_at_baseline_shows_nothing(store, clock):
    a = turn(store, "user", "what time is it", "r1")
    rid = ledger(store, "social", move(move="neutral", why="command", before=0.0, level=0.0,
                                       delta=0.0, turn_id=a))
    assert asides.liveliness_line(row_of(store, rid)["json"]) is None
    assert asides.entry_for(store, row_of(store, rid)) is None


def test_the_entry_sits_under_his_turn_with_three_depths(store, clock):
    a = turn(store, "user", "Miles Davis, Kind of Blue", "r1")
    rid = ledger(store, "social", move(move="rise", why="unprompted", before=0.0, level=0.15,
                                       delta=0.15, momentum=1.0, trace=0.15, turn_id=a,
                                       run_id="r1"))
    entry = asides.entry_for(store, row_of(store, rid))
    assert entry["event"] == "liveliness" and entry["turn_id"] == a and entry["id"] == rid
    assert entry["session_id"] == SESSION
    assert entry["line"].endswith("contentful, he started it")
    assert entry["fields"]["move"] == "rise" and entry["fields"]["tempo"] == pytest.approx(1.0)
    assert entry["rows"][0]["id"] == rid and entry["rows"][0]["json"]["turn_id"] == a


# --------------------------------------------------------- (2) the check


def check(**kw):
    body = {"event": "afterthought", "session_id": SESSION, "asked": 1, "ms": 900,
            "results": 1}
    body.update(kw)
    return body


def test_an_afterthought_said_reads_how_long_after_the_reply(store, clock):
    turn(store, "user", "What do you remember of Orion?", "rA")
    reply = turn(store, "assistant", "Orion is the hunter.", "rA", spoken_ms=4000)
    clock["s"] = 2.0
    cid = ledger(store, "gateway", check(run_id="rA", kind="addition",
                                         bears_on="What do you remember of Orion?",
                                         agenda_id="afterthought:-:orion", outcome="offered"))
    first = asides.entry_for(store, row_of(store, cid))
    assert first["turn_id"] == reply and first["key"] == "at:rA"
    assert first["line"] == ("after the reply · addition on “What do you remember of"
                             " Orion?” · offered, not said yet")
    clock["s"] = 6.5
    turn(store, "user", "[follow-up]", "rF", source="social")
    turn(store, "assistant", "He also has a belt of three stars.", "rF")
    aid = ledger(store, "social", {"event": "social.act", "kind": "remark", "rung": 4,
                                   "origin": "afterthought", "parts": ["rF"],
                                   "delivered": True, "outcome": "spoken",
                                   "cause": {"kind": "event", "source": "rA"}})
    said = asides.entry_for(store, row_of(store, aid))
    assert said["key"] == "at:rA" and said["id"] == cid and said["turn_id"] == reply
    assert said["line"].endswith("· said 2.5 s after the reply")
    assert said["fields"]["delay_s"] == 2.5 and said["fields"]["follow_up_run"] == "rF"
    assert [r["id"] for r in said["rows"]] == [cid, aid]
    #: Its follow-up is the check's "said", never a remark line of its own.
    assert asides.remark_line(row_of(store, aid)["json"]) is None


def test_recorded_only_dropped_with_its_reason_and_none_as_a_faint_mark(store, clock):
    turn(store, "user", "Do you like butter?", "rQ")
    rq = turn(store, "assistant", "I am still on the outside of it.", "rQ")
    #: gx10-1's 7811071: a question, judged and never offered.
    qid = ledger(store, "gateway", check(run_id="rQ", kind="question",
                                         bears_on="Do you like butter?", outcome="not_live",
                                         text="Do you want me to extend the joke?",
                                         would_drop=""))
    q = asides.entry_for(store, row_of(store, qid))
    assert q["turn_id"] == rq
    assert q["line"] == ("after the reply · question on “Do you like butter?”"
                         " · recorded only")
    turn(store, "user", "I don't remember saying that.", "rD")
    turn(store, "assistant", "Then I made it up.", "rD")
    did = ledger(store, "gateway", check(run_id="rD", kind="correction",
                                         bears_on="Then I made it up.", outcome="offered",
                                         agenda_id="afterthought:-:memory"))
    xid = ledger(store, "gateway", {"event": "afterthought.dropped", "run_id": "rX",
                                    "reason": "third_person", "for_run": "rD", "chars": 40})
    dropped = asides.entry_for(store, row_of(store, xid))
    assert dropped["key"] == "at:rD" and dropped["id"] == did
    assert dropped["line"].endswith(
        "correction on “Then I made it up.” · dropped: it spoke of him in the"
        " third person")
    assert dropped["fields"]["drop_reason"] == "third_person"
    #: gx10-1's 7825559: the check's own outcome is the drop.
    closed = asides.check_fate({"outcome": "conversation_closed"})
    assert closed == "dropped: the conversation had closed"
    turn(store, "user", "Thanks.", "rN")
    rn = turn(store, "assistant", "Any time.", "rN")
    nid = ledger(store, "gateway", check(run_id="rN", kind="none", outcome="none"))
    none = asides.entry_for(store, row_of(store, nid))
    assert none["faint"] is True and none["line"] is None and none["turn_id"] == rn
    #: A check that never answered (resting, nobody in view) draws nothing.
    rid = ledger(store, "gateway", check(run_id="rN", outcome="resting", asked=0))
    assert asides.entry_for(store, row_of(store, rid)) is None


# ------------------------------------------------------- (3) the remarks


def act(**kw):
    body = {"event": "social.act", "kind": "remark", "rung": 4, "who": "id:Ryan",
            "delivered": True, "outcome": "spoken", "unspeakable": None,
            "origin": "curiosity", "want": "curiosity whether the goose story happened",
            "engaged": True}
    body.update(kw)
    return body


def test_a_topic_turn_at_a_lull_says_what_it_was_and_its_item(store, clock):
    turn(store, "user", "[remark]", "rL", source="social")
    said = turn(store, "assistant", "On another subject, the goose?", "rL")
    lid = ledger(store, "social", act(opening="pause_after_speech", parts=["rL"]))
    entry = asides.entry_for(store, row_of(store, lid))
    assert entry["event"] == "remark" and entry["turn_id"] == said
    assert entry["line"] == ("a topic turn at a lull · on “curiosity whether the goose"
                             " story happened” (curiosity)")
    #: An ordinary opening is an unprompted remark.
    assert asides.remark_line(act(opening="arrival", parts=["rL"])).startswith(
        "an unprompted remark · on")
    #: A wordless rung is no line.
    assert asides.remark_line(act(rung=1, kind="glance")) is None


def test_an_undelivered_remark_carries_690s_outcome(store, clock):
    a = turn(store, "user", "I'm going to record something", "rH")
    clock["s"] = 3.0
    uid = ledger(store, "social", act(opening="attentive_episode", parts=[], delivered=False,
                                      outcome="dropped_unspeakable",
                                      unspeakable="third_person"))
    entry = asides.entry_for(store, row_of(store, uid))
    assert entry["turn_id"] == a
    assert entry["line"].endswith(
        "· not heard: the line was dropped unspoken (third_person)")
    assert entry["fields"]["outcome"] == "dropped_unspeakable"


# --------------------------------------- (4) the tap, its scope, its order


def test_the_tap_publishes_one_event_each_and_the_load_reads_the_same(store, clock):
    bus = events.EventBus()
    store.register_append_hook("console.asides", events.asides_tap(bus, store,
                                                                   run=lambda job: job()))
    a = turn(store, "user", "Miles Davis", "r1")
    turn(store, "assistant", "Kind of Blue?", "r1", spoken_ms=1000)
    ledger(store, "social", move(move="rise", why="unprompted", before=0.0, level=0.15,
                                 delta=0.15, momentum=1.0, trace=0.15, turn_id=a))
    ledger(store, "gateway", check(run_id="r1", kind="question", bears_on="Miles Davis",
                                   outcome="not_live"))
    turn(store, "user", "[remark]", "rL", source="social")
    turn(store, "assistant", "On another subject.", "rL")
    ledger(store, "social", act(opening="pause_after_speech", parts=["rL"]))
    #: Rows no line is drawn from publish nothing.
    ledger(store, "social", {"event": "social.act", "rung": 0, "kind": "glance"})
    ledger(store, "gateway", {"event": "tool_call", "run_id": "r1", "family": "memory"})
    pushed = [(e.name, e.data) for e in bus._ring]
    assert [n for n, _ in pushed] == ["liveliness", "afterthought", "remark"]
    assert all(e.session == SESSION for e in bus._ring)
    loaded = asides.asides(store, conversation=SESSION, since="2026-11-29T00:00:00.000Z")
    assert [x["line"] for x in loaded] == [d["line"] for _, d in pushed]
    assert [x["turn_id"] for x in loaded] == [d["turn_id"] for _, d in pushed]


def test_the_inner_life_route_answers_the_same_lines(store, clock):
    from brain.console import mind_views

    a = turn(store, "user", "Miles Davis", "r1")
    ledger(store, "social", move(move="rise", why="unprompted", before=0.0, level=0.15,
                                 delta=0.15, momentum=1.0, trace=0.15, turn_id=a))
    got = mind_views.inner_life(store, session="reachy-iv", conversation=SESSION)
    assert [x["turn_id"] for x in got["asides"]] == [a]
    assert got["asides"][0]["line"].startswith("liveliness 0.15")


def test_no_bench_session_leaks_in(store, clock):
    bus = events.EventBus()
    store.register_append_hook("console.asides", events.asides_tap(bus, store,
                                                                   run=lambda job: job()))
    b = turn(store, "user", "bench words", "rb", session=BENCH)
    turn(store, "assistant", "bench reply", "rb", session=BENCH)
    ledger(store, "social", move(move="rise", why="reply", before=0.1, level=0.3, delta=0.2,
                                 momentum=2.0, trace=0.4, turn_id=b))
    ledger(store, "gateway", {**check(run_id="rb", kind="addition", bears_on="bench words",
                                      outcome="not_live"), "session_id": BENCH})
    #: The stream's own scope withholds them from the conversation's subscriber.
    #: A row that names the conversation for a bench run's reply is scoped by
    #: the turn it is drawn under, never by what the row claims.
    ledger(store, "gateway", check(run_id="rb", kind="question", bears_on="bench words",
                                   outcome="not_live"))
    assert [e.session for e in bus._ring] == [BENCH, BENCH, BENCH]
    sub = bus.subscribe(0, sessions=frozenset({SESSION}))
    assert len(sub._queue) == 0
    #: And the load keeps the conversation's only.
    assert asides.asides(store, conversation=SESSION, since="2026-11-29T00:00:00.000Z") == []
    assert len(asides.asides(store, conversation=BENCH, since="2026-11-29T00:00:00.000Z")) == 3


def test_placement_is_by_row_id_not_by_arrival(store, clock):
    """Two lines under one turn, published in the reverse of their rows'
    order: each still names its turn and its own row id, and the load orders
    them by id; the page places by those two (below)."""
    held: list = []
    bus = events.EventBus()
    store.register_append_hook("console.asides", events.asides_tap(bus, store,
                                                                   run=held.append))
    turn(store, "user", "[remark]", "rL", source="social")
    said = turn(store, "assistant", "On another subject.", "rL")
    first = ledger(store, "social", act(opening="pause_after_speech", parts=["rL"]))
    second = ledger(store, "social", move(move="spend", why="volunteered", before=0.8,
                                          level=0.6, delta=-0.2, run_id="rL"))
    for job in reversed(held):
        job()
    arrived = [(e.data["turn_id"], e.data["id"]) for e in bus._ring]
    assert arrived == [(said, second), (said, first)]
    assert sorted(arrived) == [(said, first), (said, second)]
    loaded = asides.asides(store, conversation=SESSION, since="2026-11-29T00:00:00.000Z")
    assert [(x["turn_id"], x["id"]) for x in loaded] == [(said, first), (said, second)]


def test_the_default_worker_publishes_off_the_writers_thread(store, clock):
    import threading

    bus = events.EventBus()
    seen: list = []
    real = bus.publish

    def publish(name, data):
        seen.append(threading.current_thread().name)
        return real(name, data)

    bus.publish = publish  # type: ignore[method-assign]
    hook = events.asides_tap(bus, store)
    store.register_append_hook("console.asides", hook)
    a = turn(store, "user", "Miles Davis", "r1")
    ledger(store, "social", move(move="rise", why="unprompted", before=0.0, level=0.15,
                                 delta=0.15, momentum=1.0, trace=0.15, turn_id=a))
    hook.worker.join()
    assert seen == ["console-asides"]


def test_the_names_are_the_registers(store):
    from brain.social import rows
    from brain.turn import afterthought

    from mind import agenda, engagement

    assert asides.ASIDE_EVENTS == ("liveliness", "afterthought", "remark")
    assert set(asides.ASIDE_EVENTS) <= set(events.EXTRA_EVENTS)
    assert (asides.ENGAGEMENT_SOURCE, asides.ENGAGEMENT_EVENT) == (
        engagement.LEDGER_SOURCE, engagement.EVENT)
    assert (asides.CHECK_SOURCE, asides.CHECK_EVENT, asides.DROP_EVENT) == (
        afterthought.LEDGER_SOURCE, afterthought.LEDGER_EVENT, afterthought.DROP_EVENT)
    assert (asides.ACT_SOURCE, asides.ACT_EVENT) == (rows.SOURCE, rows.ACT)
    assert asides.AFTERTHOUGHT_ORIGIN == agenda.AFTERTHOUGHT_ORIGIN
    assert asides.LULL_OPENING == rows.OPENING_PAUSE_AFTER_SPEECH
    assert asides.SPOKEN_RUNGS == (rows.RUNG_WORDS, rows.RUNG_OPEN)
    assert set(asides._DROP_WORDS) == set(afterthought.DROP_REASONS)


def test_mount_console_registers_the_tap(tmp_path):
    from brain.console import mount_console
    from fastapi import FastAPI

    with Store.open(tmp_path / "m.db") as handle:
        mount_console(FastAPI(), store=handle, token="t" * 32, serve_static=False)
        assert "console.asides" in [n for n, _ in handle._append_hooks]


# ------------------------------------------------- (5) (6) the page


@pytest.fixture(scope="module")
def page() -> str:
    return (REPO / "console" / "index.html").read_text("utf-8")


def _between(text: str, head: str, end: str) -> str:
    return text.split(head, 1)[1].split(end, 1)[0]


def test_the_page_listens_and_places_by_row_id(page):
    listened = _between(page, 'for (const name of ["hello"', "]) {")
    for name in asides.ASIDE_EVENTS:
        assert f'"{name}"' in listened
        assert f'stream.on("{name}", keep(d => t.onAside(d)))' in page
    on = _between(page, "    onAside(a) {", "\n    },")
    assert "drawn.get(a.turn_id)" in on and "asideWait" in on and "put(" not in on
    place = _between(page, "    placeAside(anchor, a) {", "\n    },")
    assert "asideId || 0) < (a.id || 0)" in place and "log.insertBefore" in place
    assert "put(" not in place
    #: A line waiting for its turn is placed when that turn is drawn.
    row = _between(page, "    onRow(row) {", "\n    },")
    assert "t.asideWait.get(row.id)" in row and "t.placeAside(node, a)" in row
    #: A reload reads the same entries from the store, the conversation's only.
    assert "(iv || {}).asides" in page and "a.session_id === shown" in page


def test_three_depths_and_none_is_a_faint_mark(page):
    node = _between(page, "  const asideNode = a => {", "\n  };")
    assert "a.line" in node and "a.fields" in node and "a.rows" in node
    assert "the stored row" in node and "innerHTML" not in node and "html:" not in node
    place = _between(page, "    placeAside(anchor, a) {", "\n    },")
    assert "a.faint" in place and "atnone" in place


def test_the_setting_is_on_by_default_kept_in_the_page_and_hides_them(page):
    assert 'const ASIDES_KEY = "hexapod.console.asides";' in page
    shown = _between(page, "const asidesShown = () => {", "\n};")
    assert 'localStorage.getItem(ASIDES_KEY) !== "0"' in shown
    assert "catch (e) { return true; }" in shown
    save = _between(page, "const asidesSave = on => {", "\n};")
    assert "try {" in save and "catch (e)" in save
    assert 'document.body.classList.toggle("noasides", !on)' in page
    assert "body.noasides .aside, body.noasides .atnone{display:none}" in page
    dock = _between(page, "const dock = {", "\n};")
    assert "asidesBox.checked = asidesShown();" in dock and "asidesLabel" in dock


# ------------------------------------------------- no writer was edited

WRITERS = (
    "mind/src/mind/engagement.py",
    "brain/src/brain/turn/afterthought.py",
    "brain/src/brain/social/perform.py",
    "brain/src/brain/social/l4.py",
    "brain/src/brain/social/bid.py",
    "brain/src/brain/social/moment.py",
    "brain/src/brain/social/rows.py",
    "brain/src/brain/store/store.py",
)


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                             timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def test_no_writer_was_edited():
    """The lines are read off rows the writers already wrote: the change that
    adds this test (the working tree before it is committed, its own commit
    after) touches none of them."""
    me = "tests/rules/" + Path(__file__).name
    added = _git("log", "--diff-filter=A", "--format=%H", "--", me)
    if added is None:
        pytest.skip("no git here")
    added = added.strip().splitlines()
    if added:
        changed = _git("show", "--name-only", "--format=", added[-1]) or ""
    else:
        changed = (_git("diff", "--name-only", "HEAD") or "") + \
            (_git("diff", "--name-only", "--cached", "HEAD") or "")
    touched = set(changed.split())
    assert touched, "the change was not read"
    assert not touched & set(WRITERS), sorted(touched & set(WRITERS))
