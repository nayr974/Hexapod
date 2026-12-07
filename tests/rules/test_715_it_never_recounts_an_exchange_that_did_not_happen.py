"""BRIEF 715: IT NEVER RECOUNTS AN EXCHANGE THAT DID NOT HAPPEN.

The live instance (11-30, the session 'reachy'). An inner-life IDEA at 20:09Z,
"I asked you that one straight and you gave me the name of the thing instead
of an answer, and I think that's the better of the two.", became a curiosity's
question. At 22:23:58Z the subconscious's CONNECT "the C is his to tell me, and
this time I'd rather ask" (the print he called "designed for C") was matched to
that want on the word "ask", and 697c named the item by the want's text. The
remark, handed a recount with no referent, said "I asked you straight whether
the head wobbles bother you or you like them" -- never asked. Challenged, it
named a time and an occasion; at 22:25Z two told facts were filed for
questions never put to him; and the inner voice, searching only its own
session, had already told him "Jon Funk" and "meet yourself a robot" were its
own inventions, though he said both ("It's a John Funk.", turn 43668; "Meet
yourself a robot.", turn 36942).

Each arm below is red on 715bb9e00 and green here. DOUBLES ONLY: a real
`Store` under tmp_path, never the live one; every instant is a seeded row's.
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import pytest
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop import subconscious as sc
from brain.social import l4, log_check
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import epoch

from mind import curiosity, people, recount, residents
from tests.rules import test_458_attention_reaches_the_gate as t458
from tests.rules.live_state import no_live_state_dir  # noqa: F401

LIVE = "reachy"
INNER = "reachy-iv"
#: The instance's texts, verbatim from the live rows.
THOUGHT = "the C is his to tell me, and this time I'd rather ask"
WANT = ("I asked you that one straight and you gave me the name of the thing "
        "instead of an answer, and I think that's the better of the two.")
REMARK = ("I asked you straight whether the head wobbles bother you or you like them, "
          "and you gave me the name of the thing instead of an answer. [EMOTION:thinking] "
          "I think that's the better answer of the two. [EMOTION:happy]")
HIS_WOBBLES = "Your little head wobbles are like earthquakes in the morning to me."
NOTHING_IN_LOG = "There's absolutely nothing in the log about that."
#: The live cosine of the instance's thought and want line (bench/715/bar715.json).
LIVE_COSINE = 0.7192


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def turn(store, role: str, text: str, *, session: str = LIVE, source: str | None = None,
         outcome: str | None = None) -> int:
    row = {"session_id": session, "role": role, "text": text}
    if source:
        row["source"] = source
    if outcome:
        row["speech_outcome"] = outcome
    return int(store.append("turns", row, writer="test"))


def at_of(store, turn_id: int) -> float:
    return float(epoch(store.query("turns", where={"id": turn_id}, limit=1)[0]["ts"]))


# ------------------------------- (1), (2): the connect and the want it meets


def _connect(store, want: str, cosine: float | None):
    _row, at = t458.seed(store, "fixture.inner_life")
    key = curiosity.add(store, want, now=at)["key"]
    before = int(dict(curiosity.open_rows(store))[key].get("spikes") or 0)
    wants = sc.build_wants(store, at)
    (w,) = [w for w in wants if w["ref"] == key and w["id"].startswith("q")]
    fac = t458._faculty(store, at)
    ev = t458._event(store, "the briefing pass: the C is his to tell me")
    out = fac.apply({"wants": wants},
                    sc.Thought(THOUGHT, sc.KIND_CONNECT, 7, "", "", meets=w["id"]),
                    [ev], now=at, frame=False, meet_cosine=cosine)
    spikes = int(dict(curiosity.open_rows(store))[key].get("spikes") or 0) - before
    (item,) = t458.connect_rows(store)
    return item, out["effect"]["attention"], spikes


def test_the_instances_connect_meets_its_named_want_but_is_its_own_thought(store):
    """(ii)+(2) RED on 715bb9e00: the item quoted the want's recount. The pass
    named q42a5 among the wants shown and the floor (0.58) does not call the
    pair absurd (0.7192), so the want is met (spiked) -- but a recount lends
    no name: the connect is voiced on its own thought. MUTATION: `lent_name`
    returns `want_name` -> the recount is the name again."""
    item, attention, spikes = _connect(store, WANT, LIVE_COSINE)
    assert item["event_text"] == THOUGHT
    assert "asked you" not in item["subject"]
    assert attention["met"] is True and spikes == 1


def test_under_the_floor_a_connect_meets_nothing_and_is_its_own_thought(store):
    """(ii): the floor refuses the absurd: no want touched, its own thought.
    MUTATION: drop the floor (`met = wanted`) -> a spike."""
    item, attention, spikes = _connect(store, t458.QUESTION, sc.CONNECT_MEET_FLOOR - 0.13)
    assert item["event_text"] == THOUGHT
    assert attention["met"] is False and spikes == 0


def test_an_unjudged_connect_keeps_the_passs_id(store):
    """(ii): no vector refuses nothing: the pass named the want's id among
    those shown, and that is what makes the meet."""
    item, attention, spikes = _connect(store, t458.QUESTION, None)
    assert attention["met"] is True and spikes == 1
    assert item["event_text"] == t458.QUESTION


def test_an_id_not_among_the_wants_shown_meets_nothing(store):
    """(ii): a connect meets a want only by an id the pass was SHOWN."""
    _row, at = t458.seed(store, "fixture.unshown")
    key = curiosity.add(store, t458.QUESTION, now=at)["key"]
    (w,) = [w for w in sc.build_wants(store, at) if w["ref"] == key and w["id"][0] == "q"]
    t = sc.Thought(THOUGHT, sc.KIND_CONNECT, 7, "", "", meets=w["id"])
    assert sc.validate({"thought": THOUGHT, "kind": "connect", "strength": 7,
                        "touches": "", "feeling": "", "meets": w["id"]},
                       meetable=[]).kind == "nothing"
    out = t458._faculty(store, at).apply({"wants": []}, t, [t458._event(store)], now=at,
                                         frame=False, meet_cosine=0.99)
    assert int(dict(curiosity.open_rows(store))[key].get("spikes") or 0) == 0, out


def test_a_want_that_is_a_line_to_him_still_names_the_connect(store):
    """697c kept: a want that IS a line to him, met by meaning, names it."""
    item, _attention, _spikes = _connect(store, t458.QUESTION, 0.95)
    assert item["event_text"] == t458.QUESTION


def test_lent_name_is_the_line_to_him_rule():
    state = {"wants": [{"id": "q1", "line": f"question: {WANT}", "ref": "k", "name": WANT},
                       {"id": "q2", "line": "question: x", "ref": "k2",
                        "name": "Why does he keep the mug there?"},
                       {"id": "q3", "line": "question: y", "ref": "k3",
                        "name": "Which record is on the player?"}]}
    assert sc.lent_name(state, "q1") == ""  # a recount, in the first person
    assert sc.lent_name(state, "q2") == ""  # of him in the third person
    assert sc.lent_name(state, "q3") == "Which record is on the player?"


def test_the_meaning_floor_is_at_or_under_the_lowest_real_meet():
    """(ii): the floor refuses no labelled real meet, and every labelled pair
    -- the nine real meets and the instance's false one -- was matched by
    the pass's own id, never by words."""
    bench = pathlib.Path(__file__).resolve().parents[2] / "bench" / "715" / "bar715.json"
    got = json.loads(bench.read_text())
    assert sc.CONNECT_MEET_FLOOR == got["floor"] <= got["lowest_real_meet"]
    assert got["floor_refuses_real"] == 0
    assert all(m["by"] == "pass id" for m in got["matched"].values())
    assert got["matched"]["8006302"]["meets"] == "q42a5"


@pytest.mark.asyncio
async def test_the_pass_judges_the_meet_by_meaning():
    """(ii): `_meet_cosine` embeds the want's line beside the thought's vector."""

    class _Gw:
        async def embed(self, texts, **_kw):
            return [[0.0, 1.0] for _ in texts]

    class _Mind:
        gateway = _Gw()

    fac = sc.Subconscious.__new__(sc.Subconscious)
    fac.mind = _Mind()
    state = {"wants": [{"id": "q1", "line": f"question: {WANT}", "ref": "k"}]}
    t = sc.Thought(THOUGHT, sc.KIND_CONNECT, 7, "", "", meets="q1")
    assert await fac._meet_cosine(state, t, [1.0, 0.0]) == pytest.approx(0.0)
    assert await fac._meet_cosine(state, t, [0.0, 1.0]) == pytest.approx(1.0)
    assert await fac._meet_cosine(state, t, None) is None  # unjudged: the id stands
    his = sc.Thought(THOUGHT, sc.KIND_CONNECT, 7, "", "", meets="t41")
    assert await fac._meet_cosine(state, his, [1.0, 0.0]) is None


# ----------------------------------- (3): an IDEA passes the to-him gate


def test_the_instances_idea_is_never_a_curiositys_question(store):
    """(3) RED on 715bb9e00: the IDEA became `curiosity.i-asked-you-that-one-
    straight-...`. It is kept as a reflection; nothing is minted. MUTATION:
    drop the gate -> the curiosity again."""
    _r, effects, _p, _t = deliver.parse_output(f"IDEA {WANT} | quiet_settled\nTHOUGHT done.",
                                               effect_re=deliver.INNER_LIFE_RE)
    at = at_of(store, turn(store, "user", "back at the desk", source="voice"))
    counts = il.apply_effects(store, effects, now=at)
    assert residents.read_curiosities(store) == []
    assert counts[il.IDEA_THOUGHT_COUNT] == 1, counts
    kept = [r["json"] for r in store.query("ledger")
            if isinstance(r.get("json"), dict) and WANT in str(r["json"].get("moment") or "")]
    assert kept, "the idea is kept as the reflection it is"


def test_a_wonder_line_that_recounts_rests_on_a_shown_turn_or_stays_a_thought(store):
    """(a): "You said ..." with no live turn of his under it mints nothing."""
    at = at_of(store, turn(store, "user", "back at the desk", source="voice"))
    _r, effects, _p, _t = deliver.parse_output(
        "WONDER Whether he minds the wobble | You said the wobbles are awful?\nTHOUGHT done.",
        effect_re=deliver.INNER_LIFE_RE)
    il.apply_effects(store, effects, now=at)
    assert residents.read_curiosities(store) == []


def test_a_faculty_line_carries_the_turn_it_rests_on(store):
    """(a): a recount among the shown beats rests on that turn; outside them,
    or on another session's row, it rests on nothing."""
    his = turn(store, "user", HIS_WOBBLES, source="voice")
    iv = turn(store, "user", HIS_WOBBLES, session=INNER, source="inner_life")
    line = "You said my head wobbles are earthquakes?"
    assert recount.gate_line(store, line, shown=[his]) == (line, [his], "")
    assert recount.gate_line(store, line, shown=[iv])[0] == ""
    assert recount.gate_line(store, line, shown=[])[2] == recount.WHY_UNGROUNDED
    assert recount.gate_line(store, "Which record is that?", shown=[]) == (
        "Which record is that?", [], "")


@pytest.mark.parametrize("faculty", ["loom", "preoccupation"])
def test_a_faculty_arm_stamps_the_turn_its_recount_rests_on(store, faculty):
    """(a), (iii) RED on 715bb9e00: a line recounting his words armed with
    nothing to say what it rested on. Now the arm carries `rests_on` (the
    shown turn), and a recount with no shown turn under it arms nothing.
    MUTATION: drop `stamp_rests_on` in preoccupation -> no `rests_on`."""
    from mind import loom, preoccupation
    from tests.rules import test_697b_the_agenda_names_things_it_could_say as t697b

    pass_, _system, ids, at = t697b._prepared(store, faculty)
    thought = "I keep seeing the silver thermos come back to the desk after lunch."
    grounded = "You said the thermos is your lunch?"
    for line, rests in ((grounded, [ids["turn"]]), ("You said the thermos was a gift?", None)):
        reply = {"beat_ids": [ids["turn"], ids["marked"]], "watch_terms": ["thermos"],
                 residents.TO_HIM_FIELD: line}
        if faculty == "preoccupation":
            out = preoccupation.apply(store, at, {**reply, "concern": thought}, pass_)
        else:
            out = loom.apply(store, at, {**reply, "realization": thought}, pass_)
        if rests is None:
            assert not out.get("armed"), out
            continue
        assert out["armed"], out
        assert store.get("state", out["armed"])["json"][recount.RESTS_ON_FIELD] == rests


# -------------------------------------------------- (4): 690's check


def test_the_instances_remark_is_unsupported_and_asked_once_more(store):
    """(4) RED on 715bb9e00: the remark passed every check. It claims the
    robot asked him; no spoken line of its own asked it, so it is
    `unsupported_recount`, a reason asked once more WITHOUT the claim."""
    turn(store, "user", HIS_WOBBLES, source="voice")
    turn(store, "assistant", "Ryan, when I say my head's overheating, do you actually "
         "see it wobble, or is it only something I'm reporting?", outcome="spoken")
    turn(store, "assistant", REMARK, outcome="spoken")  # its own claim is no ground
    assert l4.unsupported_recount(store, REMARK) == l4.UNSPEAKABLE_UNSUPPORTED
    assert l4.UNSPEAKABLE_UNSUPPORTED in l4.RETRY_REASONS
    assert "without claiming" in l4.RETRY_WORDS[l4.UNSPEAKABLE_UNSUPPORTED]
    l4._note_context("r715", {"subject": WANT}, store)
    #: BRIEF 769: the recount's text search is off the path (767's read: it
    #: refused three true exchanges of three); its rule, that an exchange it
    #: recounts must be one that happened, is the verdict's `unfounded`, with
    #: the turns shown as grounds (`test_769_one_verdict_on_an_unprompted_line`).
    assert l4.precheck_run("r715", REMARK) == ""
    assert l4.check_run("r715", REMARK) == ""
    l4._forget_run("r715")


def test_a_recount_he_said_is_supported_by_the_transcripts_variant(store):
    turn(store, "user", "It's a John Funk.", source="voice")
    line = "You asked if I remembered a Jon or John Funk. Do you know him from Wushu?"
    assert l4.unsupported_recount(store, line) == ""
    asked = "Do your head wobbles bother you, or are they one of the things you like?"
    turn(store, "assistant", asked, outcome="spoken")
    assert l4.unsupported_recount(
        store, "I asked you whether the head wobbles bother you or you like them.") == ""


# --------------------------- (i): the search never holds the event loop


@pytest.fixture(scope="module")
def big_store(tmp_path_factory):
    """A live session of 47,000 turns (the live store's size on 11-30), put
    in through the store's own table and its FTS triggers in one batch."""
    import sqlite3

    path = tmp_path_factory.mktemp("big715") / "hexapod.db"
    handle = Store.open(path)
    seed_id = turn(handle, "user", "seed", source="voice")
    ts = handle.query("turns", where={"id": seed_id}, limit=1)[0]["ts"]
    rows = []
    for i in range(47_000):
        if i % 2:
            rows.append((ts, "test", LIVE, "user", f"line {i} about the desk and the "
                         "printer plates and the coffee going cold", "voice", None))
        else:
            rows.append((ts, "test", LIVE, "assistant", f"reply {i} on the music, the "
                         "room and the head wobbles you asked about", None, "spoken"))
    conn = sqlite3.connect(path)
    conn.executemany("INSERT INTO turns (ts, writer, session_id, role, text, source, "
                     "speech_outcome) VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()
    turn(handle, "assistant", REMARK, outcome="spoken")
    return handle


@pytest.mark.asyncio
async def test_the_recount_check_never_holds_the_loop(big_store):
    """(i) RED on eb84d817e: the hold's terminal ran the recount's search on
    the loop (a scan of the session: 322 ms on this store, over the loop
    watch's 200 ms). Now the engine's precheck runs it on a worker thread
    before the flush, the flush only reads the verdict, and the remark is
    still withheld. MUTATION: run the precheck on the loop -> the gap."""
    import threading

    from brain.loop_watch import LOOP_LAG_MS
    from brain.turn import gates

    class _Refuses:
        """BRIEF 769: the precheck's blocking wait is now the line's verdict
        (the recount's search left the path); a stub that refuses it."""

        async def complete_json(self, req):
            return {"ok": False, "faults": [{"kind": "unfounded",
                                             "quote": "I asked you straight",
                                             "refers_to": ""}]}

    l4._note_context("r715big", {"subject": WANT}, big_store,
                     verdict=l4.verdict_context(_Refuses(), note=WANT, who="id:Ryan"))
    threads: list[str] = []

    def precheck(run_id, text):
        threads.append(threading.current_thread().name)
        return l4.precheck_run(run_id, text)

    hold = gates.RemarkHold(speak=lambda _t: True, check=l4.check_run, precheck=precheck)
    hold.run_id = "r715big"
    hold.feed(REMARK)
    loop = asyncio.get_running_loop()
    gaps: list[float] = []
    done = asyncio.Event()

    async def watch() -> None:
        last = loop.time()
        while not done.is_set():
            await asyncio.sleep(0.005)
            now = loop.time()
            gaps.append(now - last)
            last = now

    watcher = asyncio.create_task(watch())
    await asyncio.sleep(0.02)
    verdict = await gates.precheck_hold(hold)
    released, declined = hold.flush()
    done.set()
    await watcher
    l4._forget_run("r715big")
    assert verdict == l4.UNSPEAKABLE_UNFOUNDED
    assert released == "" and not declined and hold.withheld
    assert max(gaps) * 1000.0 < LOOP_LAG_MS, max(gaps)
    #: and the search ran on a worker thread, not the loop's
    assert threads and threads[0] != threading.main_thread().name, threads


@pytest.mark.asyncio
async def test_the_engine_prechecks_before_every_terminal():
    """(i): every path to a run's terminal awaits the hold's precheck first
    (`RunEngine._precheck_terminal`), and the precheck is skipped mid-tool-
    loop. MUTATION: drop one await -> the count differs."""
    import inspect
    import re
    import types

    from brain.turn import engine as engine_mod
    from brain.turn import gates

    src = inspect.getsource(engine_mod)
    terminals = re.findall(r"^ +return self\._terminal_for\(session, run\)$", src, re.M)
    guarded = re.findall(r"^ +await self\._precheck_terminal\(run\)\n +return "
                         r"self\._terminal_for\(session, run\)$", src, re.M)
    assert terminals and len(guarded) == len(terminals)

    seen: list[str] = []
    hold = gates.RemarkHold(speak=lambda _t: True, check=lambda *_a: "",
                            precheck=lambda _r, t: seen.append(t) or "")
    hold.run_id = "r1"
    hold.feed(REMARK)
    fake = types.SimpleNamespace(_holds={"r1": hold})
    mid = types.SimpleNamespace(run_id="r1", pending_tool_calls=[object()], late_fold=None)
    await engine_mod.RunEngine._precheck_terminal(fake, mid)
    assert seen == []
    end = types.SimpleNamespace(run_id="r1", pending_tool_calls=[], late_fold=None)
    await engine_mod.RunEngine._precheck_terminal(fake, end)
    assert seen == [REMARK]


def test_the_search_is_the_fts_index_bounded(big_store):
    """(i): one claim's search reads at most `SEARCH_ROWS` candidates from the
    FTS index, never the session."""
    calls: list[tuple] = []
    real = big_store.read_sql

    def spy(sql, params=()):
        calls.append((sql, params))
        return real(sql, params)

    big_store.read_sql = spy
    try:
        (claim,) = [c for c in recount.claims(REMARK) if c.kind == recount.MINE]
        rows = recount.search(big_store, claim)
    finally:
        del big_store.read_sql
    assert rows == []
    (sql, params), = calls
    assert "turns_fts MATCH" in sql and params[-1] == recount.SEARCH_ROWS


# ------------------------------- (5): challenged, the frame searches the log


def test_challenged_the_frame_says_not_found_and_names_no_occasion(store):
    """(5) RED on 715bb9e00: nothing searched; the reply named "a few
    minutes ago ... back from the clinic"."""
    turn(store, "assistant", "Hey. Back from the clinic. How'd the zero-minute wait go?",
         outcome="spoken")
    turn(store, "assistant", REMARK, outcome="spoken")
    turn(store, "user", "When did you ask that?", source="voice")
    got = log_check.block(store, session_id=LIVE, user_text="When did you ask that?")
    assert got.startswith(log_check.HEAD)
    assert log_check.NOT_FOUND in got
    assert "clinic" not in got and "FOUND," not in got
    for words in ("Show me the line.", NOTHING_IN_LOG):
        assert log_check.challenged(words)
    assert not log_check.challenged("Make sense?")
    assert log_check.block(store, session_id=LIVE, user_text="Make sense?") == ""


def test_challenged_a_found_line_is_shown_with_its_own_time(store):
    his = turn(store, "user", "Meet yourself a robot.", source="voice")
    turn(store, "assistant", "Ryan, I've been chewing on that \"meet yourself a robot\" "
         "phrase you threw at me.", outcome="spoken")
    got = log_check.block(store, session_id=LIVE, user_text="When did I say that?")
    row = store.query("turns", where={"id": his}, limit=1)[0]
    assert f"(turn {his})" in got and str(row["ts"])[:16].replace("T", " ") in got
    assert log_check.NOT_FOUND not in got


def test_the_assembler_puts_the_record_above_his_words(store):
    """(5): the reply's tail carries the section, protected, just above his
    words. MUTATION: drop the slot -> no section in the turn."""
    from brain.context.assembly import LOG_CHECK_SLOT, ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource

    from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

    turn(store, "assistant", REMARK, outcome="spoken")
    turn(store, "user", "When did you ask that?", source="voice")
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    #: (i): the search is in the reads taken ahead, on a worker thread; the
    #: build on the loop only renders it, and with no reads ahead has none.
    bare = built.build("When did you ask that?", session_id=LIVE)
    assert LOG_CHECK_SLOT not in [b.name for b in bare.slots]
    ahead = built.take_ahead(LIVE, user_text="When did you ask that?")
    ctx = built.build("When did you ask that?", session_id=LIVE, ahead=ahead)
    names = [b.name for b in ctx.slots]
    assert LOG_CHECK_SLOT in names, names
    assert names.index(LOG_CHECK_SLOT) < names.index("user")
    (text,) = [b.text for b in ctx.slots if b.name == LOG_CHECK_SLOT]
    assert log_check.NOT_FOUND in text and "clinic" not in text
    plain = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store)
                             ).build("Make sense?", session_id=LIVE)
    assert LOG_CHECK_SLOT not in [b.name for b in plain.slots]


# ------------------------------- (6): "asked X, he said Y", only if asked


def test_no_told_fact_for_a_question_never_asked_aloud(store):
    """(6) RED on 715bb9e00: 22:25:12Z filed "Asked 'Do your head wobbles
    bother you ...', he said: 'There's absolutely nothing in the log ...'"."""
    turn(store, "assistant", REMARK, outcome="spoken")
    turn(store, "user", "Show me the line.", source="voice")
    #: turn 47723, the line his answer followed: it RECOUNTS an asking
    turn(store, "assistant", "You mean the head wobble? I don't have a written line "
         "\u2014 I asked it out loud a few minutes ago, whether they bother you or you "
         "like them.", outcome="spoken")
    his = turn(store, "user", NOTHING_IN_LOG, source="voice")
    row = {"question": "Do your head wobbles bother you, or are they one of the "
                       "things you like about me?"}
    assert people.told_fact(store, row, NOTHING_IN_LOG, curiosity="curiosity.x",
                            source=f"turn:{his}", now=at_of(store, his)) is None


def test_a_told_fact_needs_a_spoken_asking_and_his_reply_to_it(store):
    question = "Do your head wobbles bother you, or are they one of the things you like?"
    turn(store, "assistant", question, outcome="cut")  # he did not hear it
    unheard = turn(store, "user", "I like them.", source="voice")
    assert people.told_fact(store, {"question": question}, "I like them.",
                            curiosity="curiosity.x", source=f"turn:{unheard}",
                            now=at_of(store, unheard)) is None
    turn(store, "assistant", question, outcome="spoken")
    heard = turn(store, "user", "I like them.", source="voice")
    key = people.told_fact(store, {"question": question}, "I like them.",
                           curiosity="curiosity.x", source=f"turn:{heard}",
                           now=at_of(store, heard))
    assert key and key.startswith("fact.")


# ------------------------- (7): the inner voice's search reaches his words


def _registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def _recall(store, session: str, **args) -> dict:
    ctx = ToolContext(store=store, session_id=session, run_id="r715")
    return asyncio.run(_registry().execute("recall_memory", json.dumps(args), ctx)).result


@pytest.mark.parametrize(("said", "query"), [
    ("It's a John Funk.", "Jon Funk"),            # turn 43668, 11-26
    ("Meet yourself a robot.", "meet yourself a robot"),  # turn 36942, 11-21
])
def test_the_inner_voice_finds_what_he_said_by_its_variants(store, said, query):
    """(7) RED on 715bb9e00: the conversation leg read the inner voice's own
    session; neither line was found and it told him both were its own."""
    his = turn(store, "user", said, source="voice")
    got = _recall(store, INNER, query=query)
    text = json.dumps(got)
    assert f"turn {his}" in text and said.rstrip(".") in text, got


def test_another_sessions_row_is_never_his_words(store):
    turn(store, "user", "It's a John Funk.", session="bench-715", source="voice")
    turn(store, "user", "It's a John Funk.", session=INNER, source="inner_life")
    got = _recall(store, INNER, query="Jon Funk")
    assert "Ryan said" not in json.dumps(got)


def test_a_miss_is_not_found_never_not_said():
    note = memory_tool.empty_note(query="Jon Funk", about="", kind="any",
                                  since=None, until=None)
    assert "never that he did not say it" in note
    assert "can't find" in recount.NOT_FOUND_WORDS


# -------------------------------------------------- (8): the retirement


def test_the_retire_script_dry_runs_and_retires_by_the_routes(store):
    import importlib.util

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "recount_retire.py"
    spec = importlib.util.spec_from_file_location("recount_retire", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (fact_a, fact_b) = list(mod.FACTS)
    (cur,) = list(mod.CURIOSITIES)
    for key in (fact_a, fact_b):
        store.set("state", key, {"json": {"who": "x", "fact": "Asked ...", "kind": "state"}},
                  writer="test")
    store.set("state", cur, {"json": {"question": WANT, "status": "open"}}, writer="test")
    plan = mod.plan(store)
    assert [r["would_retire"] for r in plan] == [True, True, True]
    done = mod.apply(store)
    assert all(d["retired"] for d in done)
    assert store.get("state", fact_a)["json"]["status"] == "retracted"
    assert store.get("state", cur)["json"]["retracted_why"].startswith("brief 715")
    assert not any(r["would_retire"] for r in mod.plan(store))  # idempotent
