"""Brief 638: a curiosity he answers is resolved, however it came up.

THE INSTANCE (decision 239, read on gx10-1 before the build): the robot held
a question about a green glow on his desk under dozens of idents. He answered
it twice -- once after the robot brought it up inside an ordinary reply, once
after an agenda raise -- and no row closed: the only route that bound an
answer was the raise's own row inside its 60 s window, and that row had been
archived; nothing bound an answer given in conversation, and the open siblings
of the same question were never touched. The fixtures here are synthetic and
shaped like that case: a raised question, its siblings under other idents, and
his answer a couple of exchanges later.

After each exchange of his, the live curiosities close to what was said go to
ONE Tier B judgement (faked here: the answer names the questions it judged
answered by their numbers in the prompt). On a yes the curiosity is resolved
with his words as a `fact.*` row whose source is his turn, every open sibling
closes with it, and 626's lift is felt once.

No date literal: every instant is a local time on the day of a row this test's
store stamped. No sleeps: the faked call answers at once and the task is
awaited.
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, iso, read_state

from mind import curiosity, mood, residents

SESSION = "reachy"
EXACT = 1e-9
WRITER = "test.638"

#: The instance's shape, in synthetic words.
RAISED = "Is the green glow on his desk a lamp, or some other light?"
SIBLING = "What is the green glow on the desk that keeps showing up at night?"
#: The same words in another order: 310's topic key is the same.
REORDERED = "That keeps showing up at night: the green glow on the desk, what is it?"
OTHER_WORDS = "That green glow on his desk at night: what is it?"
UNRELATED = "Does he take his tea black in the afternoon?"
ANSWER = "It's not a lamp. That green glow is the mouse charger."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-638.db") as handle:
        yield handle


def day_of(store: Any) -> _dt.date:
    """The local day of a row the store stamped: no date literal."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.638"}},
                 writer=WRITER)
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()


def at(day: _dt.date, hour: int, minute: int = 0) -> float:
    return _dt.datetime.combine(day, _dt.time(hour, minute), ZoneInfo(DEFAULT_TZ)).timestamp()


def start(store: Any) -> float:
    """A mood row at 14:00 (the lift is read off it); returns the instant."""
    t0 = at(day_of(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    return t0


def seed(store: Any, key: str, question: str, *, born: float, kind: str = "question",
         status: str = "open", **extra: Any) -> str:
    """One curiosity row as the inner life's writers leave it."""
    row = {"question": question, "status": status, residents.KIND_FIELD: kind,
           "origin": "live", "ephemeral": False, "salience": 0.8,
           "first_seen": iso(born), "last_touched_ts": born, "last_decay_ts": born,
           **extra}
    store.set("state", key, {"json": row}, writer=WRITER)
    return key


def row(store: Any, key: str) -> dict[str, Any]:
    got = store.get("state", key)
    return dict(got["json"]) if got else {}


def turn(store: Any, role: str, text: str, *, run_id: str, source: str | None) -> int:
    payload = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if role == "assistant":
        #: BRIEF 715 (6): a line he heard; only an asking he heard files a fact.
        payload["speech_outcome"] = "spoken"
    if source is not None:
        payload["source"] = source
    return int(store.append("turns", payload, writer=WRITER))


def heard_replies(store: Any) -> None:
    """BRIEF 715 (6): the robot's replies so far reached him to their end (no
    speech engine here records it): only an asking he heard files a fact."""
    for r in store.query("turns", where={"session_id": SESSION, "role": "assistant"}):
        if not r.get("speech_outcome"):
            store.set_speech_outcome(int(r["id"]), outcome="spoken", writer=WRITER)


def numbers_of(req: Any, *needles: str) -> list[int]:
    """The numbers the prompt gave the questions containing these words."""
    out = []
    for line in str(req.messages[-1]["content"]).splitlines():
        head, _, rest = line.partition(". ")
        if head.isdigit() and any(n in rest for n in needles):
            out.append(int(head))
    return out


def questions_in(req: Any) -> list[str]:
    return [line.partition(". ")[2] for line in str(req.messages[-1]["content"]).splitlines()
            if line.partition(". ")[0].isdigit()]


class TierB:
    """The Tier B client, faked: each answer is a function of the request;
    every request is kept."""

    def __init__(self, *answers: Callable[[Any], dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return stated(req, self.answers.pop(0)(req))


def stated(req: Any, reply: dict[str, Any]) -> dict[str, Any]:
    """BRIEF 725c: the judgement writes, per number it gives, one statement
    of his answer; these doubles write his words, as said, after (725d) the
    row's own words naming what it is about."""
    if "statements" in reply:
        return reply
    text = str(req.messages[-1]["content"])
    head = 'The person said: "'
    his = text[text.index(head) + len(head):].split('"\n', 1)[0] if head in text else ""
    shown = {}
    for line in text.splitlines():
        number, _, rest = line.partition(". ")
        if number.isdigit():
            shown[int(number)] = rest.split(" (asked him aloud", 1)[0]
    numbers = [*reply.get("answered", ()), *reply.get("settled", ())]
    return {**reply, "statements": [{"number": n, "statement": f"{shown.get(n, '')}: {his}"}
                                    for n in numbers]}


def judge(store: Any, tier_b: Any, now: float, *, hold: Any = None):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    return AnswerJudge(store, tier_b, hold=lambda: hold, now=lambda: now,
                       session_id=SESSION)


async def exchange(app: Any, store: Any, heard: str, said: str, run_id: str, *,
                   source: str = "voice") -> None:
    """His turn and the reply, as the engine leaves them, then the hook."""
    turn(store, "user", heard, run_id=run_id, source=source)
    turn(store, "assistant", said, run_id=run_id, source=None)
    assert app.exchange(heard=heard, said=said, who="Ryan", run_id=run_id,
                        session_id=SESSION, final=True)
    await app.task


def answered_rows(store: Any) -> list[dict[str, Any]]:
    from brain.mind_loop import curiosity_answers as ca

    return [r["json"] for r in store.query("ledger", where={"source": ca.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == ca.LEDGER_EVENT]


def told_facts(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("state", where={"key": {"like": "fact.%"}})
            if r["json"].get("told_in")]


def slow(store: Any) -> float:
    return float((read_state(store, mood.STATE) or {})["slow_valence"])


# --------------------------------------------------------------- (1) raised


def wired(store: Any, engine: Any, tier_b: Any, now: float) -> Any:
    """The brain's own wiring of the reply terminal, on a stand-in host: 628's
    appraisal, and the answer judgement where the app builds one."""
    from types import SimpleNamespace

    from brain.app import Brain

    host = SimpleNamespace(
        mind=SimpleNamespace(config=SimpleNamespace(tz=DEFAULT_TZ, session_id=SESSION),
                             now=lambda: now),
        engine=engine, store=store, gateway=tier_b, _speech_hold=lambda: None)
    host.exchange_appraisal = Brain._build_exchange_appraisal(host)
    build = getattr(Brain, "_build_curiosity_answers", None)
    host.curiosity_answers = build(host) if build is not None else None
    return host


async def settled(engine: Any, host: Any) -> None:
    import asyncio

    await asyncio.wait_for(engine.settle(), 5.0)
    for _ in range(50):
        await asyncio.sleep(0)
    for faculty in (host.exchange_appraisal, host.curiosity_answers):
        task = getattr(faculty, "task", None)
        if task is not None:
            await asyncio.wait_for(task, 5.0)


@pytest.mark.asyncio
async def test_AN_AGENDA_RAISED_QUESTION_HE_ANSWERS_IS_RESOLVED(store):
    """The instance, through the brain's own wiring of the reply terminal:
    the agenda raises the question, his first reply is not the answer
    ("there's no green lamp"), his answer comes an exchange later -- past the
    raise's window, which is all the pre-638 route bound. It resolves, in his
    words, with his turn as its source. On the pre-fix code it stays open.

    MUTATION IT REDS ON: no judgement after his exchange (the pre-fix code,
    where nothing reads an exchange for an answer); the answer stored as the
    model's or the robot's words rather than his turn's; no source on it."""
    from brain.turn import ManualClock, Turn

    from .test_tool_loop import ScriptedGateway, make_engine, text

    t0 = start(store)
    raised = seed(store, "curiosity.is-the-green-glow-on-his-desk-a-lamp", RAISED,
                  born=t0 - 7200)
    other = seed(store, "curiosity.does-he-take-his-tea-black", UNRELATED, born=t0 - 7200)
    #: The raise, on the turns table as the social turn leaves it.
    turn(store, "assistant", "[EMOTION:curious] Quick question: that green glow on "
         "your desk, is it a lamp?", run_id="r-raise", source=None)
    replies = ScriptedGateway([text("Right, not a lamp. A green light, then. What is it?"),
                               text("A mouse charger. Got it.")])
    engine, _sink = make_engine(store, replies, ManualClock(1_000.0))
    asked: list[Any] = []

    def answer(req: Any) -> dict[str, Any]:
        if req.tags.get("consumer") == "exchange_appraisal":
            return {"landed": "nothing", "strength": 0, "cause": "", "feeling": ""}
        asked.append(req)
        return {"answered": numbers_of(req, "green glow") if len(asked) == 2 else []}

    tier_b = TierB(*[answer] * 4)
    host = wired(store, engine, tier_b, t0)

    await engine.submit(Turn(text="There's no green lamp on my desk. What are you on about?"))
    await settled(engine, host)
    assert curiosity.is_open(row(store, raised)), "his first reply was not the answer"
    heard_replies(store)
    run2, _ = await engine.submit(Turn(text=ANSWER))
    await settled(engine, host)

    got = row(store, raised)
    assert got["status"] == curiosity.RESOLVED, "his answer did not close the question"
    his = store.query("turns", where={"run_id": run2, "role": "user"})[0]
    assert got["answer"] == ANSWER
    assert got["resolve_via"] == curiosity.ROUTE_ASKED
    assert got["resolved_source"] == f"turn:{his['id']}"
    assert curiosity.is_open(row(store, other))
    assert len(asked) == 2 and asked[0].tier == "b"
    first = str(asked[0].messages[-1]["content"])
    assert "Quick question: that green glow" in first, "the raise is in the exchange"
    assert RAISED in questions_in(asked[0])
    assert UNRELATED not in questions_in(asked[0]), "only close curiosities"
    (fact,) = told_facts(store)
    assert ANSWER in fact["fact"] and fact["told_in"] == f"turn:{his['id']}"
    assert fact["curiosity"] == raised
    rows = answered_rows(store)
    assert [r["outcome"] for r in rows] == ["judged", "judged"]
    assert rows[0]["closed"] == [] and rows[1]["answered"] == [raised]


# ------------------------------------------------- (2) inside a conversation


@pytest.mark.asyncio
async def test_AN_ANSWER_INSIDE_ORDINARY_CONVERSATION_RESOLVES_IT(store):
    """No raise: the robot brings the glow up inside a reply to something
    else, he asks what it means and answers it himself. It resolves, and
    626's lift is felt.

    MUTATION IT REDS ON: an answer bound only to an agenda raise; the
    robot's line before his turn left out of the exchange; resolve's lift
    suppressed for the question he answered."""
    t0 = start(store)
    key = seed(store, "curiosity.what-is-the-green-glow-on-the-desk", SIBLING, born=t0 - 3600)
    turn(store, "user", "Things and stuff.", run_id="r-0", source="voice")
    turn(store, "assistant", "Right. The green glow on the desk is still going, which is "
         "the most interesting thing over here.", run_id="r-0", source=None)
    tier_b = TierB(lambda req: {"answered": numbers_of(req, "green glow")})
    app = judge(store, tier_b, t0)
    before = slow(store)

    await exchange(app, store, "Oh, that's just the mouse charger.",
                   "A mouse charger. I'll take it.", "r-1")

    assert "the most interesting thing over here" in str(tier_b.requests[0].messages[-1])
    got = row(store, key)
    assert got["status"] == curiosity.RESOLVED
    assert got["answer"] == "Oh, that's just the mouse charger."
    assert slow(store) - before == pytest.approx(curiosity.RESOLVE_MOOD[0], abs=EXACT)


# ------------------------------------------------------- (3) unprompted


@pytest.mark.asyncio
async def test_AN_UNPROMPTED_STATEMENT_THAT_ANSWERS_IT_RESOLVES_IT(store):
    """Nobody asked: the robot's last line is about something else, and he
    volunteers the answer. It resolves; a web turn counts as his.

    MUTATION IT REDS ON: candidates taken only from what the robot said; his
    web turns left out."""
    t0 = start(store)
    key = seed(store, "curiosity.what-is-the-green-glow-on-the-desk", SIBLING, born=t0 - 3600)
    turn(store, "assistant", "Good morning. Coffee first, I take it?", run_id="r-0",
         source=None)
    tier_b = TierB(lambda req: {"answered": numbers_of(req, "green glow")})
    app = judge(store, tier_b, t0)

    await exchange(app, store, "By the way, the green glow you see on my desk at night "
                   "is the mouse charger.", "Good to know.", "r-1", source="web")

    assert row(store, key)["status"] == curiosity.RESOLVED


# ------------------------------------------------------ not an answer


@pytest.mark.asyncio
async def test_A_REPLY_THAT_DOES_NOT_ANSWER_RESOLVES_NOTHING(store):
    """"Not now" to the raised question: judged, and nothing closes. An
    unrelated remark is close to no curiosity and costs no call at all.

    MUTATION IT REDS ON: every close curiosity resolved without a judgement
    (closeness taken for an answer); a judgement asked of an exchange close
    to nothing."""
    t0 = start(store)
    key = seed(store, "curiosity.is-the-green-glow-on-his-desk-a-lamp", RAISED, born=t0 - 3600)
    turn(store, "assistant", "That green glow on your desk, is it a lamp?", run_id="r-0",
         source=None)
    tier_b = TierB(lambda req: {"answered": []})
    app = judge(store, tier_b, t0)

    await exchange(app, store, "Not now.", "Okay, later.", "r-1")
    assert len(tier_b.requests) == 1
    assert curiosity.is_open(row(store, key))

    await exchange(app, store, "I think I'll make soup for dinner.",
                   "Soup sounds good.", "r-2")
    assert len(tier_b.requests) == 1, "an unrelated remark is close to no curiosity"
    assert curiosity.is_open(row(store, key))
    assert told_facts(store) == []
    assert all(r["closed"] == [] for r in answered_rows(store))


# ------------------------------------------------------ two idents


@pytest.mark.asyncio
async def test_TWO_IDENTS_OF_ONE_QUESTION_BOTH_CLOSE(store):
    """The instance's dozens of idents, in miniature: the judged question,
    the same words under its `-2` key, the same question in other words,
    and one merged into it. All close with his answer; one fact, one lift.
    An unrelated row and a different question on the topic stay open.

    MUTATION IT REDS ON: only the judged ident closed; siblings by key
    spelling alone (the other words left open); a fact or a lift per
    sibling."""
    t0 = start(store)
    base = curiosity.add(store, SIBLING, now=t0 - 3600)["key"]
    dup = seed(store, f"{base}-2", REORDERED, born=t0 - 3000)
    words = seed(store, "curiosity.that-green-glow-on-his-desk", OTHER_WORDS, born=t0 - 2000)
    merged = seed(store, "curiosity.about-green-glow-which-light", "About Green Light: "
                  "which light", born=t0 - 1000, merged_into=base)
    different = seed(store, "curiosity.does-the-charger-blink",
                     "Does the charger's light blink while the mouse charges, or stay "
                     "steady?", born=t0 - 1000)
    other = seed(store, "curiosity.does-he-take-his-tea-black", UNRELATED, born=t0 - 1000)
    tier_b = TierB(lambda req: {"answered": numbers_of(req, SIBLING)[:1]})
    app = judge(store, tier_b, t0)
    before = slow(store)
    #: BRIEF 715 (6): the question was put to him, and he heard it.
    turn(store, "assistant", SIBLING, run_id="r-0", source=None)

    await exchange(app, store, ANSWER, "The mouse charger, then.", "r-1")

    for key in (base, dup, words, merged):
        assert row(store, key)["status"] == curiosity.RESOLVED, key
        assert row(store, key)["answer"] == ANSWER
    assert row(store, dup)["resolved_why"] == f"the same question as {base}"
    for key in (different, other):
        assert curiosity.is_open(row(store, key)), key
    assert len(told_facts(store)) == 1
    assert slow(store) - before == pytest.approx(curiosity.RESOLVE_MOOD[0], abs=EXACT)
    (ledger,) = answered_rows(store)
    assert {c["key"] for c in ledger["closed"]} == {base, dup, words, merged}
