"""Brief 571: his reply counts as a reply when it was filed as overheard.

`personality.md` section 10. On 11-17 the robot asked "Who's Allison?" and he
answered "She's my partner." sixteen seconds later; the turn was filed
`overheard`, the question's settle read only `voice`/`web`, and the raise was
cooled as unanswered. One predicate now decides "he replied to this act"
(`mind.cooling.is_reply`, through `reply` / `first_reply`), and every reader of
take-up goes through it:

* the question settle (`cooling.settle` under `agenda.collect`: answered or
  cooled), and curiosity's asked-and-answered (`agenda.resolve_asked`);
* the let-pass settle of an attention act (`attention.settle`);
* `social.outcome`'s positive by reply (`decide.first_utterance_in_window`
  under `bid.Answerer`), and the receptivity counts behind the welcome draw,
  which fold those rows (`receptivity.fold`);
* the bid cause slot's take-up (556, `last_bid`), and the empty-bid run's
  reset, which reads that take-up (`moment.Gate._reset_empty_bid_run`).

PLANNING'S RULING, (a): no voice enrolment ties an overheard turn's speaker
to him (`turns.speaker` is the diarizer's per-socket index; a
`speaker_bindings` name is the face in frame), so room speech is his reply
only to an act that put words to him -- the settle, the asked join, a spoken
act's outcome, a spoken attention act -- and never to a wordless one: an
attention glance, a wordless bid, 556's cause line, the empty-bid reset.
Attributed or not, the speaker label changes nothing.

Every instant is derived from a row the test seeded: `turns.ts` is the store's
own stamp, so a raise or an act is placed behind it, never typed.
"""

from __future__ import annotations

import ast
import pathlib
import time
from typing import Any

import pytest
from brain.mind_loop import route_effects
from brain.social import last_bid, perform, rows
from brain.store import Store

from brain import row_keys as rk
from mind import agenda, attention, cooling, curiosity, receptivity

SESSION = "reachy"
QUESTION = "Who's Allison, and how does he know her?"
ANSWER = "She's my partner."
ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _turn(store, text: str, source: str, *, role: str = "user", run_id: str = "",
          speaker: str = "") -> dict:
    """One row where a turn goes. `speaker`: "" none; "ryan" the diarizer's
    `speaker_1` with a `speaker_bindings` row naming Ryan (the attribution
    the store carries); anything else that tag, unbound."""
    row = {"session_id": SESSION, "role": role, "text": text}
    if source:
        row["source"] = source
    if run_id:
        row["run_id"] = run_id
    if speaker:
        row.update(speaker="speaker_1" if speaker == "ryan" else speaker,
                   speaker_epoch="d8263d36", turn_seq=26210)
        if speaker == "ryan":
            store.set("speaker_bindings", "d8263d36:26210:speaker_1",
                      {"name": "Ryan", "face_id": "p571", "confidence": 0.98,
                       "bound_by": "face"}, writer="brain.turn.engine")
    turn_id = store.append("turns", row, writer="brain.turn.engine")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _said(store, text: str, *, run_id: str = "") -> dict:
    """The robot's own spoken line, as the run writes it."""
    row = {"session_id": SESSION, "role": "assistant", "text": text}
    if run_id:
        row["run_id"] = run_id
    turn_id = store.append("turns", row, writer="brain.turn.engine")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _hook(store) -> None:
    """The `turns` hook the live brain binds (`app._bind_last_bid_take_up`),
    on a loop that runs what it is handed at once."""
    watch = last_bid.TakeUpWatch(store, session_id=SESSION)

    class _Loop:
        def call_soon_threadsafe(self, fn, *args):
            fn(*args)

    watch.bind_loop(_Loop())
    watch.hook("turns")


def _ledger(store, event: str, source: str = "social") -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": source},
                                           order="id asc")
            if (r.get("json") or {}).get("event") == event]


# ------------------------------------------------------- one rig per reader
#
# Each reader is driven through its production entry point. `act(store, at)`
# makes the robot's act at `at`; `turn(store)` is what he (or the room, or the
# robot) then says; `judge(store, at)` closes the act's window and returns
# True when the reader scored it answered / taken up.


class _Question:
    """The question settle: a keyed curiosity raised in words (`perform.
    _mark_raised`), settled by `agenda.collect` -> `cooling.settle`."""

    window_s = cooling.WINDOW_S

    def act(self, store, at: float) -> None:
        self.key = route_effects.note_curiosity(store, QUESTION, now=at - 600.0,
                                                why="inner_life idea", rests_on="guess")
        item = agenda.Item(subject=self.key, origin="topic",
                           best_moment=agenda.MOMENT_ANY, why="topic",
                           store_key=self.key, topic_key=cooling.topic_key(QUESTION))
        state = agenda.load(store, now=at)
        agenda.add(state, item, now=at)
        assert agenda.save(store, state)
        #: BRIEF 725 (C2): the raise's own line asked this question (the
        #: speech path writes the line, then marks the raise).
        store.append("turns", {"session_id": SESSION, "role": "assistant",
                               "text": QUESTION, "speech_outcome": "spoken"}, writer="test")
        assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "topic"},
                                    at=at, session_id=SESSION)

    def judge(self, store, at: float) -> bool:
        agenda.collect(store, now=max(at, time.time()) + cooling.WINDOW_S + 1.0)
        #: the raise's own check (`topic_key`), not 368's family rows
        events = [r["event"] for r in _ledger(store, cooling.EVENT_ANSWERED)
                  + _ledger(store, cooling.EVENT_COOLED) if r.get("topic_key")]
        assert len(events) == 1, events
        return events == [cooling.EVENT_ANSWERED]


class _Asked(_Question):
    """Curiosity's asked-and-answered: the same settle's `asked`, closed by
    `agenda.resolve_asked` inside `cooling.ASKED_WINDOW_S`."""

    window_s = cooling.ASKED_WINDOW_S

    def judge(self, store, at: float) -> bool:
        agenda.collect(store, now=max(at, time.time()) + cooling.WINDOW_S + 1.0)
        row = curiosity._raw_row(store, self.key)
        return row is not None and not curiosity.is_open(row)


class _Attention:
    """The let-pass settle of an attention act (`attention.settle`), on a
    spoken rung (`spoken`) or a wordless one."""

    window_s = cooling.WINDOW_S

    def __init__(self, spoken: bool) -> None:
        self.spoken = spoken

    def act(self, store, at: float) -> None:
        attention.add(store, "mug", 9.0, now=at, thought="the mug is new")
        attention.note_act(store, target="mug", now=at, session_id=SESSION,
                           spoken=self.spoken)

    def judge(self, store, at: float) -> bool:
        settled = attention.settle(store, now=max(at, time.time()) + cooling.WINDOW_S + 1.0)
        assert len(settled) == 1, settled
        return settled[0]["event"] == cooling.EVENT_ANSWERED


class _Outcome:
    """`social.outcome`'s positive by reply: a spoken act through the real
    `perform` and `Answerer`, its speech end, then the window's score."""

    window_s = rows.SPOKEN_OUTCOME_WINDOW_S
    said = "I keep wondering who Allison is to you."

    def act(self, store, at: float) -> None:
        from tests.rules.test_327_the_decider_reads_the_same_window_the_outcome_does import (
            Rig327,
        )

        self.rig = Rig327(store)
        self.rig.wall[0] = at
        self.rig.raise_once(self.said, now=at - 20.0)
        assert self.rig.speech_ends() is True

    def judge(self, store, at: float) -> bool:
        del at
        self.rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
        (row,) = self.rig.score(attentive={"id:Ryan": False})
        self.row = row
        return row["verdict"] == rows.OUTCOME_POSITIVE and \
            row["verdict_by"] == rows.OUTCOME_BY_REPLY


class _Receptivity(_Outcome):
    """The receptivity counts behind the welcome draw: `receptivity.fold`
    over the outcome row the reply scored."""

    def judge(self, store, at: float) -> bool:
        super().judge(store, at)
        seen: list[str] = []
        real = receptivity.update

        def update(counts, *, verdict, context=""):
            seen.append(verdict)
            return real(counts, verdict=verdict, context=context)

        receptivity.update = update
        try:
            receptivity.fold(store, now=time.time())
        finally:
            receptivity.update = real
        assert seen, "the fold read no outcome"
        return seen == [receptivity.POSITIVE]


class _BidCause:
    """The bid cause slot's take-up (556): a kept wordless act, then his turn,
    through the `turns` hook (`TakeUpWatch`) as the live brain binds it."""

    window_s = last_bid.DEFAULT_WINDOW_S

    def act(self, store, at: float) -> None:
        act = {"delivered": True, "rung": rows.RUNG_COMPOSED, "kind": "composed",
               "who": "id:Ryan", "parts": ["glance", "emotion"],
               "cause": {"kind": "curiosity", "why": "who Allison is"}}
        assert last_bid.record(store, act, at=at) is not None
        assert last_bid.block(store, now=at + 1.0)[0], "the slot carries the cause"

    def judge(self, store, at: float) -> bool:
        _hook(store)
        row = last_bid.read(store) or {}
        return bool(row.get("taken_up"))


class _EmptyBidReset:
    """The empty-bid run's reset (374): two want-less bids not taken up, then
    his turn takes the last one up and the gate's next decision resets the
    run on that take-up."""

    window_s = last_bid.DEFAULT_WINDOW_S

    def __init__(self, monkeypatch) -> None:
        self.monkeypatch = monkeypatch

    def act(self, store, at: float) -> None:
        del at
        from tests.rules import test_374_an_empty_bid_not_taken_up_makes_the_next_dearer as t374

        self.t374 = t374
        self.r = t374._rig(store, self.monkeypatch)
        t374._two_unanswered(self.r)
        self.r.advance(30.0)

    def judge(self, store, at: float) -> bool:
        del at
        _hook(store)
        self.r.advance(150.0)
        self.t374._offer(self.r)
        run = self.r.moment.describe()["empty_bid_run"]
        return run.get("reset_by") == self.t374._empty_bid().RESET_TAKE_UP


#: The acts that put words to him: room speech may answer them (ruling (a)).
SPOKEN = ("question_settle", "asked_answered", "attention_spoken", "social_outcome",
          "receptivity_welcome")
#: The wordless ones: only his channels answer them.
WORDLESS = ("attention_wordless", "bid_cause_take_up", "empty_bid_reset")
READERS = SPOKEN + WORDLESS
#: Attributed to him by the store (a binding naming Ryan), unattributed, and
#: another speaker's tag.
SPEAKERS = ("ryan", "", "speaker_2")


def _reader(name: str, monkeypatch) -> Any:
    return {"question_settle": _Question, "asked_answered": _Asked,
            "attention_spoken": lambda: _Attention(True),
            "attention_wordless": lambda: _Attention(False),
            "social_outcome": _Outcome,
            "receptivity_welcome": _Receptivity, "bid_cause_take_up": _BidCause,
            "empty_bid_reset": lambda: _EmptyBidReset(monkeypatch)}[name]()


def _inside(reader) -> float:
    """The act's instant, so a turn written now lands inside its window."""
    return time.time() - min(8.0, reader.window_s / 4.0)


# ------------------------------------------- 1: his overheard reply counts


@pytest.mark.parametrize("speaker", SPEAKERS)
@pytest.mark.parametrize("name", SPOKEN)
def test_an_act_followed_in_its_window_by_his_overheard_turn_settles_as_answered(
        store, monkeypatch, name, speaker) -> None:
    """THE 11-17 EXCHANGE AT EACH READER OF WORDS. RED on pre-571 code: every
    reader filtered `voice`/`web`, so his "She's my partner." (overheard,
    `speaker_1`, no binding) was a silent window: cooled, open,
    `level`-scored, a negative into the welcome counts. Under (a) the label
    is not his identity, so attributed, unattributed and another tag alike
    answer a spoken act."""
    reader = _reader(name, monkeypatch)
    at = _inside(reader)
    reader.act(store, at)
    _turn(store, ANSWER, cooling.OVERHEARD_SOURCE, speaker=speaker)
    assert reader.judge(store, at) is True


@pytest.mark.parametrize("speaker", SPEAKERS)
@pytest.mark.parametrize("name", WORDLESS)
def test_a_wordless_act_is_never_taken_up_by_an_overheard_turn(
        store, monkeypatch, name, speaker) -> None:
    """RULING (a): a wordless bid, 556's cause line, the empty-bid reset and
    an attention glance are not answered by room speech, even one the store
    binds to Ryan's face: no voice enrolment ties it to him. RED on 2a2ea7773,
    which took every overheard turn inside the window as his."""
    reader = _reader(name, monkeypatch)
    at = _inside(reader)
    reader.act(store, at)
    _turn(store, ANSWER, cooling.OVERHEARD_SOURCE, speaker=speaker)
    assert reader.judge(store, at) is False
    if name == "bid_cause_take_up":
        assert last_bid.block(store, now=time.time())[0], "the cause line is unspent"


@pytest.mark.parametrize("name", READERS)
def test_his_voice_reply_still_counts_at_each_reader(store, monkeypatch, name) -> None:
    """The control: the one decision kept his own channels."""
    reader = _reader(name, monkeypatch)
    at = _inside(reader)
    reader.act(store, at)
    if name in ("bid_cause_take_up", "empty_bid_reset"):
        #: his voice turn is taken up at its reply's terminal (355), as before
        _turn(store, ANSWER, "voice", run_id="r-571")
        _said(store, "Oh, nice.", run_id="r-571")
    else:
        _turn(store, ANSWER, "voice")
    assert reader.judge(store, at) is True


# ---------------------------------- 2: outside any window it changes nothing


WINDOWED = ("question_settle", "asked_answered", "attention_spoken")


@pytest.mark.parametrize("name", WINDOWED)
def test_an_overheard_turn_outside_the_acts_window_changes_nothing(
        store, monkeypatch, name) -> None:
    """An overheard line past the act's window has no standing: the act is
    scored as it was before 571, unanswered."""
    reader = _reader(name, monkeypatch)
    at = time.time() - reader.window_s - 30.0
    reader.act(store, at)
    _turn(store, ANSWER, cooling.OVERHEARD_SOURCE)
    assert reader.judge(store, at) is False


def test_an_overheard_turn_past_a_spoken_acts_ten_seconds_scores_on_the_level(store) -> None:
    reader = _Outcome()
    at = time.time() - rows.SPOKEN_OUTCOME_WINDOW_S - 5.0
    reader.act(store, at)
    _turn(store, ANSWER, cooling.OVERHEARD_SOURCE)
    assert reader.judge(store, at) is False
    assert reader.row["verdict_by"] == rows.OUTCOME_BY_LEVEL


def test_with_no_act_an_overheard_turn_touches_no_ledger(store) -> None:
    """No act, no window: an overheard line settles, takes up and resets
    nothing; it stays room speech."""
    before = len(store.query("ledger"))
    turn = _turn(store, ANSWER, cooling.OVERHEARD_SOURCE)
    agenda.collect(store, now=time.time() + cooling.WINDOW_S + 1.0)
    assert attention.settle(store, now=time.time() + cooling.WINDOW_S + 1.0) == []
    assert turn["source"] == cooling.OVERHEARD_SOURCE
    _hook(store)
    assert last_bid.read(store) is None
    events = {(r.get("json") or {}).get("event")
              for r in store.query("ledger", order="id asc")[before:]}
    assert not events & {cooling.EVENT_ANSWERED, cooling.EVENT_COOLED}, events


# ------------------------------- 3: the robot's own speech never counts


OWN_ROWS = (("social", "user"), ("inner_life", "user"), ("presence", "user"),
            ("", "user"), ("", "assistant"))


@pytest.mark.parametrize("name", READERS)
@pytest.mark.parametrize("own", OWN_ROWS, ids=lambda o: f"{o[1]}:{o[0] or 'null'}")
def test_the_robots_own_rows_in_the_window_never_count(store, monkeypatch, name, own) -> None:
    reader = _reader(name, monkeypatch)
    at = _inside(reader)
    reader.act(store, at)
    source, role = own
    _turn(store, "Ryan, quick question. Who's Allison?", source, role=role)
    assert reader.judge(store, at) is False


@pytest.mark.parametrize("name", SPOKEN)
def test_the_robots_own_line_heard_back_as_room_speech_never_counts(
        store, monkeypatch, name) -> None:
    """Its own voice through the microphone, filed overheard inside the
    window, is not his reply (`cooling.heard_back`)."""
    reader = _reader(name, monkeypatch)
    at = _inside(reader)
    reader.act(store, at)
    line = getattr(reader, "said", "")
    if not line:
        line = "Ryan, quick question. Who's Allison? She keeps showing up."
        _said(store, f"[EMOTION:curious] {line}")
    _turn(store, " ".join(cooling._words(line)), cooling.OVERHEARD_SOURCE)
    assert reader.judge(store, at) is False


def test_a_short_reply_naming_a_word_of_the_question_is_not_an_echo() -> None:
    """The heard-back test needs a run of words, so "Allison?" answering
    "Who's Allison?" is still his."""
    assert cooling.heard_back("Allison?", ["Who's Allison?"]) is False
    assert cooling.heard_back("She's my partner.", ["Who's Allison?"]) is False
    assert cooling.heard_back("who's Allison she keeps", ["Who's Allison? She keeps it."])


def test_his_channels_are_the_brains_own_spelling() -> None:
    assert cooling.HIS_CHANNELS == rk.HIS_TURN_SOURCES
    assert cooling.REPLY_ROLE == rk.TURN_ROLE_HIS
    assert cooling.REPLY_SOURCES == (*rk.HIS_TURN_SOURCES, cooling.OVERHEARD_SOURCE)


# --------------------- 4: the census: no take-up reader filters sources itself


#: Every reader of "he replied to this act" / "he took it up", by module and
#: qualified name. Each reads whose turn counts from `mind.cooling` only.
TAKE_UP_READERS: dict[str, tuple[str, ...]] = {
    "mind/src/mind/cooling.py": ("reply", "settle", "_answered", "_asked"),
    "mind/src/mind/agenda.py": ("collect", "resolve_asked", "goal_heard"),
    "mind/src/mind/attention.py": ("settle",),
    "mind/src/mind/people.py": ("reply_to_question", "asked_replies"),
    "mind/src/mind/receptivity.py": ("fold",),
    "brain/src/brain/social/decide.py": ("response_window_read",
                                         "first_utterance_in_window"),
    "brain/src/brain/social/bid.py": ("Answerer._utterances", "Answerer._replied_in"),
    "brain/src/brain/social/last_bid.py": ("take_up_run", "_take_up",
                                           "TakeUpWatch.hook", "TakeUpWatch.take_up"),
    "brain/src/brain/social/moment.py": ("Gate._reset_empty_bid_run",),
    "brain/src/brain/mind_loop/subconscious.py": ("Subconscious.settle_attention",),
}

#: The names and strings that ARE a source filter.
VOCABULARY = {"HIS_TURN_SOURCES", "HIS_SOURCES", "HIS_TURN_SOURCES_", "OVERHEARD"}
LITERALS = {"voice", "web", "overheard", "social", "inner_life", "presence"}

#: Readers whose name says reply or take-up and that DO filter by source, each
#: with why it is not a reader of "he replied to this act": none has a reply
#: window, so an overheard line there would have no window to be inside.
NOT_TAKE_UP: dict[tuple[str, str], str] = {
    ("brain/src/brain/app.py", "Brain._addressing_answered"):
        "releases the head's addressing claim; no window, nothing scored",
    ("brain/src/brain/social/question_floor.py", "_his"):
        "whose next line gets the floor (routing), not a score of an act",
    ("mind/src/mind/overheard.py", "_his"):
        "858: the digest's copy of question_floor._his, held equal to it; "
        "routing for the replayed floor, not a score of an act",
    ("brain/src/brain/social/own_line.py", "take_up_run"):
        "506's line is carried until a subject change, no reply window",
    ("brain/src/brain/mind_loop/deliver.py", "is_his_turn"):
        "may a row begin a conversation or be cited; no act behind it",
    ("brain/src/brain/mind_loop/residents.py", "mine_utterances"):
        "mines his words for the substrate; no act behind it",
    ("brain/src/brain/tools/memory.py", "_reply_before"):
        "677: finds the robot's line his turn answers, so a withdrawal can be "
        "checked against what it named; skips an overheard row, scores no act",
}


def _functions(path: str) -> dict[str, ast.AST]:
    tree = ast.parse((ROOT / path).read_text("utf-8"))
    out: dict[str, ast.AST] = {}

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + child.name] = child
                walk(child, prefix + child.name + ".")
            elif isinstance(child, ast.ClassDef):
                walk(child, prefix + child.name + ".")

    walk(tree, "")
    return out


def _filters(node: ast.AST) -> set[str]:
    """The source vocabulary a function spells itself (docstrings aside)."""
    body = list(getattr(node, "body", []))
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    hits: set[str] = set()
    for stmt in body:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Name) and n.id in VOCABULARY:
                hits.add(n.id)
            elif isinstance(n, ast.Attribute) and n.attr in VOCABULARY:
                hits.add(n.attr)
            elif isinstance(n, ast.Constant) and n.value in LITERALS:
                hits.add(repr(n.value))
    return hits


@pytest.mark.parametrize("path", sorted(TAKE_UP_READERS))
def test_no_take_up_reader_filters_sources_itself(path) -> None:
    """RED on pre-571 code: `cooling._reply` and `settle` took `his_sources`
    from their callers (`HIS_TURN_SOURCES` in `loop`, `HIS_SOURCES` in
    `subconscious`), `decide` and `last_bid` spelled `HIS_TURN_SOURCES`."""
    found = _functions(path)
    for name in TAKE_UP_READERS[path]:
        assert name in found, f"{path}:{name} is gone; the census must follow it"
        node = found[name]
        assert not _filters(node), f"{path}:{name} filters sources itself: {_filters(node)}"
        args = {a.arg for a in ast.walk(node) if isinstance(a, ast.arg)}
        assert "his_sources" not in args, f"{path}:{name} takes a population handed in"


def test_the_readers_that_read_turns_go_through_the_one_decision() -> None:
    calls = {"is_reply", "first_reply", "reply", "settle", "take_up_run",
             "take_up", "_take_up", "first_utterance_in_window"}
    for path, names in TAKE_UP_READERS.items():
        found = _functions(path)
        for name in names:
            node = found[name]
            reads = any(isinstance(n, ast.Constant) and n.value == "turns"
                        for n in ast.walk(node))
            if not reads:
                continue
            called = ({n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
                      | {n.id for n in ast.walk(node) if isinstance(n, ast.Name)})
            assert called & calls or name == "response_window_read", (path, name, called)


def test_every_reply_or_take_up_function_that_filters_sources_is_named() -> None:
    """The sweep: any function in `brain/` or `mind/` whose name is about a
    reply, an answer or a take-up and which spells a source filter is either
    the one decision or named in `NOT_TAKE_UP` with why."""
    import re

    about = re.compile(r"reply|replied|take_up|taken_up|answered|settle|utterance|_his$")
    allowed = {("mind/src/mind/cooling.py", "is_reply"),
               ("mind/src/mind/cooling.py", "reply"),
               ("brain/src/brain/social/decide.py", "first_utterance_in_window"),
               ("brain/src/brain/social/last_bid.py", "_take_up"),
               ("brain/src/brain/social/last_bid.py", "TakeUpWatch.hook"),
               *NOT_TAKE_UP}
    strays = []
    for root in ("brain/src", "mind/src"):
        for p in sorted((ROOT / root).rglob("*.py")):
            path = str(p.relative_to(ROOT))
            for name, node in _functions(path).items():
                if not about.search(name.rsplit(".", 1)[-1]):
                    continue
                hits = _filters(node) - {"'social'", "'inner_life'", "'presence'"}
                hits.discard("OVERHEARD")
                if hits and (path, name) not in allowed:
                    strays.append((path, name, hits))
    assert strays == [], strays


def test_every_call_of_the_decision_says_whether_the_act_was_spoken() -> None:
    """RULING (a) lives in the one decision, and no caller can forget it:
    `spoken` has no default on `is_reply` or `first_reply`, every call in the
    tree passes it, and the wordless take-up passes False."""
    import inspect

    for fn in (cooling.is_reply, cooling.first_reply):
        assert inspect.signature(fn).parameters["spoken"].default is inspect.Parameter.empty
    calls = []
    for root in ("brain/src", "mind/src"):
        for p in sorted((ROOT / root).rglob("*.py")):
            for n in ast.walk(ast.parse(p.read_text("utf-8"))):
                if isinstance(n, ast.Call) and isinstance(n.func, (ast.Attribute, ast.Name)) \
                        and (getattr(n.func, "attr", None) or getattr(n.func, "id", None)) \
                        in ("is_reply", "first_reply"):
                    calls.append((str(p.relative_to(ROOT)), n))
    assert calls
    for path, n in calls:
        assert "spoken" in {k.arg for k in n.keywords}, (path, n.lineno)
    (take_up,) = [n for path, n in calls if path.endswith("last_bid.py")]
    (kw,) = [k for k in take_up.keywords if k.arg == "spoken"]
    assert isinstance(kw.value, ast.Constant) and kw.value.value is False


def test_the_569_repair_still_takes_allisons_overheard_answer() -> None:
    """29631 ("She's my partner.", overheard) answers 29630, the robot's own
    spoken question: the people repair's check is a spoken one."""
    src = (ROOT / "mind/src/mind/people.py").read_text("utf-8")
    fn = _functions("mind/src/mind/people.py")["reply_to_question"]
    keys = {k.value for n in ast.walk(fn) if isinstance(n, ast.Dict)
            for k in n.keys if isinstance(k, ast.Constant)}
    assert "spoken" in keys and '"spoken": True' in src
