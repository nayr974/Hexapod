"""Brief 725: a question he has answered is closed.

12-01 05:45Z, the live session: his "Tell me all the things you're curious
about." (turn 47985) closed 24 questions because the robot's reply listed
them, his 47981 closed his job's name, and four raises closed the row their
agenda item named with words that answered the question the line actually
asked (bench/725). This file holds the one-shot cleanup
(`tools/answer_retire_725.py`).
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from brain.store import Store

from mind import curiosity

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _tool():
    path = ROOT / "tools" / "answer_retire_725.py"
    spec = importlib.util.spec_from_file_location("answer_retire_725", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


#: A row the live store shows closed since by something else: left alone.
MOVED = "curiosity.about-magic-the-gathering-what-sleeve-brand-has"


def _seed(store, mod) -> None:
    """The live rows as they stood at 05:56Z 12-01, by their own fields."""
    for key, (source, _why) in mod.REOPEN.items():
        words = "Tell me all the things you're curious about."
        store.set("state", key, {"json": {
            "question": f"Q of {key}?", "status": "resolved", "kind": "question",
            "answer": words, "resolved_at": "2026-12-01T05:45:42.467Z",
            "resolve_via": "asked", "resolved_source": source,
            "resolved_why": f"he answered it in {source}", "resolved_frivolous": False}},
            writer="test")
    store.set("state", MOVED, {"json": {
        "question": "Which sleeve brand?", "status": "resolved", "answer": "Dragon Shield.",
        "resolve_via": "asked", "resolved_source": "turn:48100"}}, writer="test")
    for key, (cur, turn, _action, _why) in mod.FACTS.items():
        words = ("It's kind of the whole experiment to see if there is, you know, uh "
                 "something else inside you.") if turn == "turn:47402" else "What do you want?"
        store.set("state", key, {"json": {
            "who": "ryan", "fact": f'Asked "Q of {cur}?", he said: "{words}"',
            "kind": "state", "provenance": "stated", "told_in": turn,
            "question": f"Q of {cur}?", "curiosity": cur}}, writer="test")


def test_the_725_cleanup_dry_runs_then_reopens_by_the_routes(store):
    mod = _tool()
    _seed(store, mod)
    plan = mod.plan(store)
    assert list(plan) == ["facts", "keys"], "the facts are listed first"
    assert [f["would_act"] for f in plan["facts"]] == [True] * 4
    acts = {k["key"]: k["would_act"] for k in plan["keys"]}
    assert len(acts) == 29 and not acts[MOVED] and sum(acts.values()) == 28
    unlink = [f for f in plan["facts"] if f["action"] == mod.UNLINK]
    assert [f["his_words"] for f in unlink] == [
        "It's kind of the whole experiment to see if there is, you know, uh something "
        "else inside you."]
    # the dry run wrote nothing
    assert all(store.get("state", k)["json"]["status"] == "resolved" for k in mod.REOPEN)

    done = mod.apply(store, now=1796104000.0)
    assert all(d["done"] for d in done["facts"]) and all(d["done"] for d in done["keys"])
    for key, (source, why) in mod.REOPEN.items():
        row = store.get("state", key)["json"]
        if key == MOVED:
            assert row["status"] == "resolved" and row["answer"] == "Dragon Shield."
            continue
        assert curiosity.is_open(row) and not curiosity.answered_by_him(row), key
        for gone in ("answer", "resolved_at", "resolved_source", "resolved_why"):
            assert gone not in row, (key, gone)
        assert row["reopened"]["why"] == why and row["reopened"]["resolved_source"] == source
        assert row["answer_was"] and row["resolve_via"] == "asked"
    for key, (_cur, _turn, action, why) in mod.FACTS.items():
        row = store.get("state", key)["json"]
        if action == mod.RETRACT:
            assert row["status"] == "retracted" and row["why"] == why
        else:
            assert row["status"] == "superseded"
            new = store.get("state", row["superseded_by"])["json"]
            assert new["fact"].startswith("It's kind of the whole experiment")
            assert new["question"] == "" and new["curiosity"] == ""
            assert new["told_in"] == "turn:47402"
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "memory"})]
    assert events.count(mod.EVENT) == 1
    # idempotent
    again = mod.plan(store)
    assert not any(f["would_act"] for f in again["facts"])
    assert not any(k["would_act"] for k in again["keys"])


# ===================================================================== part 2
#
# THE INSTANCES (gx10-1, read-only, bench/725/a3_raises.out, a6, a7): each
# test below is one of them, its words verbatim, through the production entry
# points: `perform._mark_raised` for a raise, the answer judgement
# (`AnswerJudge.judge`, what the reply terminal's hook runs) for his turn,
# `agenda.collect` for the raise's settle. Tier B and the embedder are faked:
# the judgement's reply is a function of what it is shown, and the embedder
# reads a text's SUBJECT from a small table, so two texts on one subject are
# near (cosine 1.0) and on two subjects are not (0.0), whatever their words.

import asyncio  # noqa: E402
import math  # noqa: E402
import time  # noqa: E402
from typing import Any  # noqa: E402

from brain.social import perform  # noqa: E402

from mind import agenda, cooling  # noqa: E402

from .test_638_an_answer_he_gives_resolves_it import stated  # noqa: E402

try:  # the tests read red, one by one, on the tree before 725
    from mind import voiced
except ImportError:  # pragma: no cover - pre-725
    voiced = None

SESSION = "reachy"
WRITER = "test.725"

#: subject -> the words that put a text on it.
SUBJECTS = {
    "mic": ("mic", "microphone", "karaoke", "record"),
    "redbox": ("red box",),
    "alec": ("alec", "alex"),
    "typing": ("typing", "notes to change"),
    "standing": ("standing",),
    "coastal": ("coastal", "animal"),
    "transcriber": ("transcriber", "spelling"),
    "sleeves": ("sleeve",),
}


def _vector(text: str) -> list[float]:
    low = str(text).lower()
    hits = [i for i, words in enumerate(SUBJECTS.values()) if any(w in low for w in words)]
    vec = [0.0] * 384
    for i in hits:
        vec[i] = 1.0
    if not hits:
        vec[383] = 1.0
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec]


class Gateway:
    """Tier B and the embedder, faked. `answer(req)` is the judgement."""

    def __init__(self, answer) -> None:
        self.answer = answer
        self.requests: list[Any] = []
        self.embedded: list[str] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return stated(req, self.answer(req))

    async def embed(self, texts, **_kw) -> list[list[float]]:
        self.embedded.extend(texts)
        return [_vector(t) for t in texts]


def _numbered(req: Any) -> list[tuple[int, str, bool]]:
    """(number, text, in the questions section) for each numbered line."""
    out, questions = [], True
    for line in str(req.messages[-1]["content"]).splitlines():
        if line.startswith("The robot's own conclusions"):
            questions = False
        head, _, rest = line.partition(". ")
        if head.isdigit():
            out.append((int(head), rest, questions))
    return out


def answers_on(*needles: str):
    """A judgement that answers every QUESTION shown on these words."""
    def answer(req):
        return {"answered": [n for n, text, q in _numbered(req)
                             if q and any(w in text.lower() for w in needles)],
                "settled": []}
    return answer


def answers_all(req):
    """A careless judgement: every question shown is answered."""
    return {"answered": [n for n, _t, q in _numbered(req) if q], "settled": []}


def nothing(_req):
    return {"answered": [], "settled": []}


def _turn(store, role: str, text: str, *, run_id: str, source: str | None = None,
          outcome: str | None = "spoken") -> int:
    payload = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if source:
        payload["source"] = source
    if role == "assistant" and outcome:
        payload["speech_outcome"] = outcome
    return int(store.append("turns", payload, writer=WRITER))


def _row(store, key: str) -> dict:
    return store.get("state", key)["json"]


def _question(store, text: str, *, kind: str = "question", key: str = "") -> str:
    key = key or "curiosity." + "-".join(text.lower().split()[:6]).strip("?.,")
    store.set("state", key, {"json": {
        "question": text, "status": "open", "kind": kind, "salience": 0.6,
        "first_seen": "2026-12-01T00:00:00.000Z", "last_touched_ts": time.time(),
        "origin": "live"}}, writer=WRITER)
    return key


def _judge(store, gw):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    return AnswerJudge(store, gw, hold=lambda: None, now=time.time, session_id=SESSION)


def _his(store, judge, heard: str, said: str, run_id: str) -> dict:
    """His turn and the robot's reply to it, then the judgement the hook runs."""
    from brain.mind_loop.curiosity_answers import PASS_EXCHANGE, Exchange

    turn_id = _turn(store, "user", heard, run_id=run_id, source="voice")
    _turn(store, "assistant", said, run_id=run_id)
    return asyncio.run(judge.judge(Exchange(heard=heard, said=said, who="Ryan",
                                            run_id=run_id, session_id=SESSION,
                                            turn_id=turn_id), pass_name=PASS_EXCHANGE))


def _facts(store) -> list[dict]:
    return [r["json"] for r in store.query("state")
            if str(r.get("key") or "").startswith("fact.")]


# ---- (C1) the row the line voiced is always shown --------------------------

def test_C1_karaoke_answers_the_mic_question_the_line_asked(store):
    """11-28 04:11Z, turn 45074/45075: "What are you doing with that mic,
    holding it in both hands like it owes you money?" -- "Karaoke." The mic
    question shared one content word with the exchange and was never shown
    (judgement 7682861 saw two loom lines). RED before 725."""
    mic = _question(store, "Whether he's about to record something, or settling the "
                           "mic before a call, given he adjusted it twice and then laughed.")
    _question(store, "Is the typing burst a form or a search box?")
    _turn(store, "assistant", "Thinking about that goose story, honestly. What are you "
          "doing with that mic, holding it in both hands like it owes you money?",
          run_id="r-line")
    gw = Gateway(answers_on("mic", "record"))
    row = _his(store, _judge(store, gw), "Karaoke.", "Karaoke. What are you singing?", "r-his")
    assert _row(store, mic)["status"] == "resolved"
    assert _row(store, mic)["answer"] == "Karaoke."
    assert row["voiced"] == [mic] and row["shown"][0] == mic
    booked = voiced.booked(voiced.entry(store, "r-line"))
    assert booked and booked[0]["key"] == mic and booked[0]["how"] == voiced.MEANING


def test_C1_an_answer_in_passing_reaches_the_row_nearest_in_meaning(store):
    """The in-passing case rides on C1: "I was making some notes to change
    your code." (45895) to "What are you still typing at seven?" closes the
    typing question by meaning, not by shared words."""
    typing = _question(store, "Is the typing burst a form or a search box, given the "
                              "mouse comes back inside a minute each time?")
    _turn(store, "assistant", "Good. What are you still typing at seven in the evening?",
          run_id="r-line")
    gw = Gateway(answers_on("typing"))
    _his(store, _judge(store, gw), "I was making some notes to change your code.",
         "Ah, notes on me.", "r-his")
    assert _row(store, typing)["status"] == "resolved"


# ---- (C2) a raise is tied to what was spoken -------------------------------

def _raise(store, key: str, line: str, run_id: str, *, outcome: str = "spoken") -> float:
    """The speech path's order: the line, then the raise marked with its run."""
    at = time.time() - 20.0
    item = agenda.Item(subject=key, origin="curiosity", target="id:Ryan",
                       best_moment=agenda.MOMENT_ANY, why="curiosity", store_key=key,
                       family=key)
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    _turn(store, "assistant", line, run_id=run_id, outcome=outcome)
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "curiosity"},
                                at=at, session_id=SESSION, run_id=run_id)
    return at


def test_C2_a_line_that_asked_something_else_closes_nothing_on_the_named_row(store):
    """11-29 21:31Z, raise 7877794: the item named the transcriber question;
    the line asked about the coastal animal; his "What do you want, robot?"
    closed the transcriber row with a told fact. RED before 725."""
    names = _question(store, "Does he have opinions about which of his own names for "
                             "people the transcriber mangles, given he invented a spelling "
                             "for a person I invented?")
    at = _raise(store, names, "Ryan, quick one. Do you have an opinion on which coastal "
                "animal is the best one, or is that a question I'm not supposed to ask?",
                "r-raise")
    _his(store, _judge(store, Gateway(nothing)), "What do you want, robot?",
         "Just curious.", "r-his")
    agenda.collect(store, now=at + cooling.WINDOW_S + 1.0)
    assert curiosity.is_open(_row(store, names)), _row(store, names)
    assert not _facts(store)
    booked = voiced.booked(voiced.entry(store, "r-raise"))
    assert [b["how"] for b in booked] == [voiced.MINTED], booked
    assert "coastal animal" in _row(store, booked[0]["key"])["question"]


def test_C2_the_line_that_asked_its_row_is_answered_by_the_judgement(store):
    """The control, 12-01 04:26Z (raise 8039982): the line asked the row it
    named and his correction answers it."""
    dragon = _question(store, "Is the sealed Dragon Age Origins a red box new purchase?")
    at = _raise(store, dragon, "You held up that red box. Is that a new grab or something "
                "you've had boxed up a while?", "r-raise")
    _his(store, _judge(store, Gateway(answers_on("red box"))),
         "You misread it, it was a box of card protectors.", "Ah.", "r-his")
    agenda.collect(store, now=at + cooling.WINDOW_S + 1.0)
    row = _row(store, dragon)
    assert row["status"] == "resolved"
    assert row["resolved_why"].startswith("he answered it in turn")


# ---- (C3) every question voiced is booked; one with no row is minted ---------

def test_C3_alec_with_a_c_closes_a_question_minted_from_the_line(store):
    """11-28 00:21Z, raise 7656310 (an afterthought: no curiosity): "Actually,
    I keep calling him Alec and you've said Alex twice now. Which one is it?"
    -- "It's Alec with a C." Nothing held the question, so nothing closed.
    RED before 725."""
    _turn(store, "assistant", "Actually, I keep calling him Alec and you've said Alex "
          "twice now. Which one is it?", run_id="r-line")
    _his(store, _judge(store, Gateway(answers_on("alec"))), "It's Alec with a C.",
         "Alec with a C, got it.", "r-his")
    (b,) = voiced.booked(voiced.entry(store, "r-line"))
    assert b["how"] == voiced.MINTED
    row = _row(store, b["key"])
    assert row["status"] == "resolved" and row["answer"] == "It's Alec with a C."
    assert row["origin"] == voiced.MINT_ORIGIN
    (fact,) = _facts(store)
    assert fact["fact"].endswith('he said: "It\'s Alec with a C."')


def test_C3_a_reply_offer_is_not_minted():
    assert not voiced.mintable("Want me to put something on?", origin=voiced.ORIGIN_REPLY)
    assert not voiced.mintable("Could you say it again?", origin=voiced.ORIGIN_REPLY)
    assert voiced.mintable("What are you eating, by the way -- salad at your desk again?",
                           origin=voiced.ORIGIN_REPLY)
    assert voiced.questions_in("Alec with a C. How's the typing going, then?") == [
        "Alec with a C. How's the typing going, then?"]


# ---- (C4) a loom row voiced is answerable ------------------------------------

def test_C4_a_loom_row_the_line_asked_closes_with_his_answer(store):
    """12-01 03:22Z, raise 8031610: a loom row put to him as "I still don't
    know what you were standing up at the desk for." It was shown only as a
    conclusion and the asked route skipped arms. RED before 725."""
    loom = _question(store, "His standing at the desk was a break from the call.",
                     kind="loom", key="curiosity.loom-1a22ace9299")
    at = _raise(store, loom, "On another subject. What were you standing up at the "
                "desk for?", "r-raise")
    _his(store, _judge(store, Gateway(answers_on("standing"))),
         "I was standing to stretch my back.", "Fair.", "r-his")
    agenda.collect(store, now=at + cooling.WINDOW_S + 1.0)
    row = _row(store, loom)
    assert row["status"] == "resolved" and row["answer"] == "I was standing to stretch my back."


# ---- (C5) his words only, a request answers nothing, the unspoken raise none --

def test_C5_a_listing_request_closes_nothing_and_the_ledger_names_what_was_shown(store):
    """12-01 05:45Z, judgement 8049078: "Tell me all the things you're curious
    about." closed 24 rows the robot's reply then listed. RED before 725."""
    from brain.mind_loop.curiosity_answers import asks_the_robot

    assert asks_the_robot("Tell me all the things you're curious about.")
    assert asks_the_robot("Okay, tell me what's on your mind.")
    assert not asks_the_robot("It's Alec with a C.")
    alec = _question(store, "About Alec/Alex: Does Alec exist as a separate person from Alex?")
    #: the line before asked the Alec question, so the row is shown first; a
    #: careless judgement answers it anyway
    _turn(store, "assistant", "Is Alec a separate person from Alex?", run_id="r-l")
    row = _his(store, _judge(store, Gateway(answers_all)),
               "Tell me all the things you're curious about.",
               "Alright, the real list. Whether Alec is a real separate person from Alex.",
               "r-his")
    assert curiosity.is_open(_row(store, alec))
    assert row["reading"] == "request" and row["answered"] == []
    assert row["shown"] == [alec] and row["voiced"] == [alec]


def test_C5_an_unspoken_raise_books_nothing_and_closes_nothing(store):
    """11-30 19:52Z, raise 7989587: its line's outcome was `silent`, and his
    next words closed its row. RED before 725."""
    believe = _question(store, "Whether I believe in you was said about the empty house.")
    at = _raise(store, believe, "Do you keep a note of what I got wrong?", "r-raise",
                outcome="silent")
    _turn(store, "user", "It's kind of the whole experiment.", run_id="r-his", source="voice")
    agenda.collect(store, now=at + cooling.WINDOW_S + 1.0)
    assert curiosity.is_open(_row(store, believe))
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "social"})]
    assert cooling.EVENT_UNSPOKEN in events


def test_C5_a_row_already_resolved_is_never_raised(store):
    """11-26 22:15Z, raise 7523214 raised a loom row resolved 8.5 h before.
    Held since 654 (4) (`agenda.load`'s `drop_closed_sources`); pinned here."""
    glow = _question(store, "The green light is a mouse charger.", kind="loom",
                     key="curiosity.loom-1a207969e19")
    now = time.time()
    state = agenda.load(store, now=now)
    agenda.add(state, agenda.Item(subject=glow, origin="topic", best_moment=agenda.MOMENT_ANY,
                                  why="topic", store_key=glow), now=now)
    assert agenda.save(store, state)
    curiosity.resolve(store, glow, "It's a mouse charger.", now=now, via="asked",
                      source="turn:39450")
    assert not [r for r in agenda.load(store, now=now)["items"] if r.get("store_key") == glow]


# ---- the backlog: dry first --------------------------------------------------

def test_the_backlog_dry_run_names_its_closings_and_writes_nothing(store):
    red = _question(store, "the red box on his desk this morning | ask what it was")
    _turn(store, "assistant", "And there's a red box in your hand -- what is it?",
          run_id="r-line")
    _turn(store, "user", "No, I don't have a red box.", run_id="r-his", source="voice")
    _turn(store, "assistant", "Right, I made it up.", run_id="r-his")
    before_state = sorted((r["key"], str(r["json"])) for r in store.query("state"))
    before_ledger = len(store.query("ledger"))
    report = asyncio.run(_judge(store, Gateway(answers_on("red box"))).backlog())
    assert report["turns"] == 1 and report["judged"] == 1
    assert [c["key"] for c in report["closes"]] == [red]
    assert report["closes"][0]["heard"] == "No, I don't have a red box."
    assert sorted((r["key"], str(r["json"])) for r in store.query("state")) == before_state
    assert len(store.query("ledger")) == before_ledger


# ---- the backlog yields to the voice (decision 216) --------------------------
#
# The tool runs outside the brain; it reads the speech-onset file the brain
# publishes (`busy`: his voice; `reply_coming`: 598's reply hold). Doubles:
# the reader's states are scripted, the gateway's call waits until answered
# or aborted (`abort_deferrable`, as the real gateway's closes the request).


def _backlog_tool():
    path = ROOT / "tools" / "answer_backlog_725.py"
    spec = importlib.util.spec_from_file_location("answer_backlog_725", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _State:
    def __init__(self, busy: bool = False, reply_coming: tuple = ()) -> None:
        self.busy, self.reply_coming = busy, reply_coming


class Onset:
    """The onset file, scripted: each read takes the next state; then clear."""

    def __init__(self, *states: _State) -> None:
        self.states = list(states)
        self.reads = 0

    def read(self) -> _State:
        self.reads += 1
        return self.states.pop(0) if self.states else _State()


class SlowGateway:
    """Each call waits until `answer()` or `abort_deferrable()`; `starts`
    holds the onset reads made before each call began."""

    def __init__(self, onset: Onset, *, hang_first: bool) -> None:
        self.onset = onset
        self.hang_first = hang_first
        self.starts: list[int] = []
        self.aborts = 0
        self.pending: list[asyncio.Future] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        from brain.gateway import AmbientAborted

        self.starts.append(self.onset.reads)
        if self.hang_first and len(self.starts) == 1:
            fut = asyncio.get_running_loop().create_future()
            self.pending.append(fut)
            try:
                return await fut
            except asyncio.CancelledError:
                raise AmbientAborted("aborted", tier="b", priority=1,
                                     consumer="curiosity_answer") from None
        return {"answered": [], "settled": []}

    def abort_deferrable(self, *, reason: str = "") -> list[str]:
        self.aborts += 1
        for fut in self.pending:
            fut.cancel()
        return ["curiosity_answer"]


def test_the_backlog_starts_no_call_while_the_voice_is_up(store):
    """RED before the yield: the backlog's call went at once, with his voice
    and a coming reply on the onset file."""
    mod = _backlog_tool()
    onset = Onset(_State(busy=True), _State(reply_coming=("r1",)), _State(busy=True))
    gw = SlowGateway(onset, hang_first=False)
    voice = mod.VoiceYield(gw, onset, poll_s=0.001)
    got = asyncio.run(voice.call(lambda: gw.complete_json(None)))
    assert got == {"answered": [], "settled": []}
    assert gw.starts == [4], "the call began only on the first clear read"
    assert voice.waits == 3 and voice.abandoned == 0


def test_a_call_the_voice_needs_is_abandoned_and_issued_again(store):
    """RED before the yield: a call in flight when his voice rose kept the
    GPU. Now it is closed and asked again once the voice is down."""
    mod = _backlog_tool()
    onset = Onset(_State(), _State(busy=True), _State(busy=True))
    gw = SlowGateway(onset, hang_first=True)
    voice = mod.VoiceYield(gw, onset, poll_s=0.001)
    #: bounded: a call that is never abandoned hangs, which is the defect
    got = asyncio.run(asyncio.wait_for(voice.call(lambda: gw.complete_json(None)), 5.0))
    assert got == {"answered": [], "settled": []}
    assert len(gw.starts) == 2 and gw.aborts == 1 and voice.abandoned == 1
    assert gw.starts[1] > gw.starts[0] + 1, "issued again only after the voice was down"


def test_the_backlog_judgement_goes_through_the_yield(store):
    mod = _backlog_tool()
    red = _question(store, "the red box on his desk this morning | ask what it was")
    _turn(store, "assistant", "And there's a red box in your hand -- what is it?",
          run_id="r-line")
    _turn(store, "user", "No, I don't have a red box.", run_id="r-his", source="voice")
    _turn(store, "assistant", "Right, I made it up.", run_id="r-his")
    gw = Gateway(answers_on("red box"))
    gw.abort_deferrable = lambda **_kw: []
    onset = Onset(_State(busy=True))
    from brain.mind_loop.curiosity_answers import AnswerJudge

    judge = AnswerJudge(store, gw, hold=lambda: None, now=time.time, session_id=SESSION,
                        yielding=mod.VoiceYield(gw, onset, poll_s=0.001))
    report = asyncio.run(judge.backlog())
    assert [c["key"] for c in report["closes"]] == [red]
    assert judge.yielding.calls == 1 and judge.yielding.waits == 1
