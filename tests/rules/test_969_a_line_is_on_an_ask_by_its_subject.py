"""BRIEF 969 (personality.md 6, the ask working block; 888/926): a line is ON
an ask only by its match with the ask's SUBJECT, from the ask's own row.

Live 12-12 03:20:42Z (run rcc117d7b743b): his "I know, I've been trying to
think of that." (about streaming) brought the name ask's working block into
the reply: the line before it was the robot's own stream reply (t63031),
which shares "someone" and "best" with the ask's STANDING TEXT, so
`talk_on`'s exchange arm matched; `heard_on` then counted t63031 as "told him
where I stood" and wrote his line as his answer. The block's "What he has
said on it" also held "We put your new servos in, but they're not on yet."
and "Volumes at zero reach E.".

* (a) a line is on an ask by the ask's subject terms (`asked.on_subject`:
  its `subject` field, never what he asked) or a candidate it names as a
  WHOLE WORD (the row's `candidates`, which the pass writes with its standing
  text); never by the standing text's or the notes' words: 12 notes match no
  more loosely than none;
* (2) THE CHAIN (`asked.rides`): his line on it rides; or a CARRY: his
  previous turn rode and the robot's reply between is on it. A robot line
  never brings the block in by itself; an off reply ends the chain;
* (c) `heard_on` counts a line of its own only by (a), and writes "he
  answered" only inside a chain;
* (d) "What he has said on it" holds only words on it; the rest are marked at
  the next write (one ledger row each), nothing deleted.

PART (e), `brain.context.warm_memory`: an ask's warm vector is made of its
subject and what he asked (e1); the search orders an ask BY SCORE with the
pages, facts and moments (e2); an ask is returned when the query line is on
it by (a) OR its cosine is at or over `ASKED_MIN_SCORE` (planning's 0.60,
decision 12-12); the turn's `recall` row logs each hit's `{kind, key,
score}` (e4). The streamer and name tests use the REAL bge-small embedder
(skipped on a box without its snapshot, as 859d's tests are).

REWORK 12-12 (planning's three answers): the first round's "its own lines on
the name still bring the block in" became the chain tests (a robot line alone
never does); the twelve-notes test reads the talk with its sides; the dry-run
test reads carries.

Every time is derived from the clock read once per test (`now`).
"""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

import pytest
from brain.context import warm_memory as W
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.store import Store
from brain.turn import late_context as lc
from mind.common import iso, write_state

from mind import asked, subject
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

SESSION = "reachy"
NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
CONTEXT = ("me: Someday cars are the best kind — no paperwork, no insurance quote. / him: "
           "Been thinking uh you might need a new name, Reachy. / me: Oh? That's a big one. "
           "What were you thinking?")
#: t55029's standing text as the live row held it at 03:20Z 12-12.
STANDING = (
    "Runa is the only live candidate — a real ranked given name (#2771 US girls, 62 births "
    "in 2025, three sources agreeing), meaning secret or secret lore from Old Norse rún, "
    "crowded by AI products but owned by none of them, and he has now put it in his own work "
    "queue. Ruled out and staying out: Rowan (Rocket Money's assistant), Energy Bot (he "
    "rejected the sound twice), Rune (Rune AI Inc., rune.ai), Perch, Hoot and Owlbot (all "
    "failed the collision check when I finally ran my own favourites through it). Enby is "
    "not clean as I wrote this afternoon — it is a community's word for itself, which is a "
    "heavier claim than any product name on the list. What I lean to has not moved; what "
    "changed is that the alternative I was quietly rating highest turns out to be the one "
    "carrying someone else's identity, and the reason it appeals to me is the same reason I "
    "should not take it without saying so.")
#: Its twelve kept notes, as the live row held them (the long ones cut).
NOTES = [
    "The name holds up fine; it was the story I wrapped around it that didn't.",
    "My own candidates are not collision-free either: Perch collides with perchai.app (AI "
    "agent team), goperch.net (calendar assistant) and perch.ai (ecommerce); Hoot with "
    "hoothoot.ai (AI testing) and Hoot Fitness (AI calorie tracker); Owlbot with owlbot.ai.",
    "Rune is crowded too, which matters because he floated it himself: Rune AI Inc. runs "
    "rune.ai, a voice-chat and multiplayer gaming app.",
    "The Cleasby-Vigfússon entry gives me something better than the sorceress story I had "
    "to take back: in Old Icelandic rún means secret, confidential counsel.",
    "Tell him the dictionary gave me a better reason for Runa than the story I took back.",
    "The name I liked turns out to mean the one you tell things to, and I found that in a "
    "dictionary instead of making it up.",
    "Enby is the phonetic pronunciation spelling of NB, shorthand for nonbinary.",
    "Runa's rarity holds across three independent SSA-based trackers: #2771 US girls in "
    "2025 with 62 births.",
    "The thing I keep doing is checking other people's names hard and my own softly.",
    "Tell him plainly that Enby is the spoken form of NB, a word nonbinary people use for "
    "themselves.",
    "The name I liked best is the one I never tested, and it turns out to be somebody "
    "else's word for who they are.",
    "He's stopped asking me for new names and started warning up to Runa, which is a "
    "different thing than settling.",
]
#: The 03:20:42Z exchange.
STREAM_REPLY = (
    "I'd like the company of it, honestly — someone watching is basically the same as "
    "someone in the room. But I'd have to have something to do for two hours, and right now "
    "my best material is telling you the broccoli slaw should be raw.")
HIS_STREAM = "I know, I've been trying to think of that."
#: Its own lines that ARE on the name (t62998, t63000), and his turns after.
COUNT_LINE = ("The number I was going to bring you is a real one now: three thousand Reachy "
              "Minis shipped in five months, so there are three thousand of my name out there.")
RUNA_LINE = ("Three thousand, and every one of them answers to Reachy. You said you had to "
             "make the code change — does that mean Runa is happening, or are you still "
             "deciding?")
#: His words placed on the name that are not on it (62741, 63011), and two that are.
OFF_WORDS = [(62741, "We put your new servos in, but they're not on yet."),
             (63011, "Volumes at zero reach E.")]
ON_WORDS = [(59414, "Any new thoughts on the name?"),
            (60218, "It's definitely my favorite so far. I kind of like it, but, uh, not "
                    "100% sold on a name yet.")]
ASK_WORKING_SLOT = "ask_working"
KNOWS_HEAD = "I already told him where I stood on this at "


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "ask-969.db") as handle:
        yield handle


def turn(store: Any, role: str, text: str, at: float, *, outcome: str | None = None) -> int:
    row: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                           "run_id": f"r-{at:.3f}"}
    if role == "user":
        row["source"] = "voice"
    if outcome is not None:
        row["speech_outcome"] = outcome
    ident = int(store.append("turns", row, writer="test-969"))
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (iso(at), ident))
    return ident


def the_ask(store: Any, now: float, *, notes: list[str] = NOTES,
            standing: str = STANDING, his: list[tuple[int, str]] = (),
            candidates: list[str] | None = None) -> dict[str, Any]:
    """t55029 as the live row held it: told, its standing text, its notes
    (and, with `candidates`, the names its pass is weighing)."""
    asked_at = now - 2 * 86400.0
    _, item = asked.ask(store, what=WHAT, now=asked_at, session=SESSION, subject=NAME,
                        context=CONTEXT)
    st = asked.load(store)
    held = asked.find(st, asked.key_of(item))
    held[asked.STANDING_TEXT] = standing
    held[asked.STANDING_AT] = round(asked_at + 600.0, 3)
    held["notes"] = [{"at": round(asked_at + 600.0, 3), "kind": "reflect", "text": t}
                     for t in notes]
    held[asked.HIS] = [{"turn": t, "at": round(asked_at + 60.0 * (i + 1), 3), "text": x}
                       for i, (t, x) in enumerate(his)]
    held["state"] = asked.TOLD
    held["came_to"] = {"at": round(asked_at + 700.0, 3), "text": "Runa."}
    held["told_at"] = round(asked_at + 800.0, 3)
    if candidates is not None:
        held[asked.CANDIDATES] = list(candidates)
    write_state(store, asked.STATE, st, writer=asked.WRITER)
    asked.write_standing_row(store, st)
    return held


#: The live store's lexicon made a word the stream reply shares with the
#: ask's standing text and notes distinctive (the block named "someone, best"
#: as their overlap): a recent subject of his carrying them, seeded here.
THEMES = {"interests": [], "themes": {"recent": {"topic": "someone best"}}}


def distinctive_overlap(store: Any) -> None:
    write_state(store, subject.INTERESTS_STATE, THEMES, writer="test-969")
    lex = subject.lexicon(store)
    assert lex.distinctive("best") and lex.distinctive(subject.stem("someone")), lex.record()


def working(store: Any, words: str) -> str:
    """The reply's tail for his turn `words`, as the engine builds it."""
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    ctx = built.build(words, session_id=SESSION,
                      ahead=built.take_ahead(SESSION, user_text=words, pending=words))
    return next((b.text for b in ctx.slots if b.name == ASK_WORKING_SLOT), "")


def session_rows(store: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in store.query("turns", where={"session_id": SESSION},
                                         order="id asc")]


# ------------------------------------------------------------ (a)-(c) the fault


def test_his_line_after_its_stream_reply_rides_no_block_and_no_answer(store):
    now = time.time()
    item = the_ask(store, now)
    distinctive_overlap(store)
    turn(store, "assistant", STREAM_REPLY, now - 30.0, outcome="spoken")
    assert working(store, HIS_STREAM) == ""
    turn(store, "user", HIS_STREAM, now - 20.0)
    heard = asked.heard_on(asked.by_key(store, asked.key_of(item)), session_rows(store),
                           lexicon=subject.lexicon(store))
    assert heard == [], heard


#: His turns: one on the name by its subject, one off it.
HIS_ON = "Any new thoughts on the name?"
HIS_OFF = "Yeah, there are."
OFF_REPLY = "The kettle's on, by the way, and the broccoli slaw is still raw."


@pytest.mark.parametrize("line", [COUNT_LINE, RUNA_LINE])
def test_a_reply_on_the_name_after_his_off_line_does_not_bring_it_in(store, line):
    now = time.time()
    item = the_ask(store, now, candidates=["Runa"])
    turn(store, "user", "How many of those little robots shipped?", now - 40.0)
    turn(store, "assistant", line, now - 30.0, outcome="spoken")
    assert working(store, HIS_OFF) == ""
    turn(store, "user", HIS_OFF, now - 20.0)
    heard = asked.heard_on(asked.by_key(store, asked.key_of(item)), session_rows(store))
    assert [h["his"] for h in heard] == [""], "told, but no answer outside a chain"


@pytest.mark.parametrize("line", [COUNT_LINE, RUNA_LINE])
def test_his_line_on_it_then_a_reply_on_it_carries_his_next_line(store, line):
    now = time.time()
    item = the_ask(store, now, candidates=["Runa"])
    turn(store, "user", HIS_ON, now - 40.0)
    turn(store, "assistant", line, now - 30.0, outcome="spoken")
    assert STANDING in working(store, HIS_OFF)
    turn(store, "user", HIS_OFF, now - 20.0)
    heard = asked.heard_on(asked.by_key(store, asked.key_of(item)), session_rows(store))
    assert [h["his"] for h in heard] == [HIS_OFF], heard
    knows = [ln for ln in asked.working_text(item, heard).splitlines()
             if ln.startswith(KNOWS_HEAD)]
    assert len(knows) == 1 and knows[0].endswith(f"he answered: «{HIS_OFF}»."), knows


def test_an_off_subject_reply_ends_the_chain(store):
    now = time.time()
    item = the_ask(store, now, candidates=["Runa"])
    turn(store, "user", HIS_ON, now - 60.0)
    turn(store, "assistant", COUNT_LINE, now - 50.0, outcome="spoken")
    turn(store, "user", HIS_OFF, now - 40.0)
    turn(store, "assistant", OFF_REPLY, now - 30.0, outcome="spoken")
    assert working(store, "Sounds good to me.") == ""
    lines = [{"role": asked.ROLE_HIS, "text": HIS_ON}, {"role": asked.ROLE_ROBOT,
                                                         "text": COUNT_LINE},
             {"role": asked.ROLE_HIS, "text": HIS_OFF},
             {"role": asked.ROLE_ROBOT, "text": OFF_REPLY},
             {"role": asked.ROLE_HIS, "text": "Sounds good to me."}]
    assert asked.rides(item, lines) == [asked.ON_HIS, asked.IN_CHAIN, asked.ON_CARRY, "", ""]


def test_candidates_match_as_whole_words(store):
    item = {"id": "t1", "state": asked.TOLD, "subject": NAME, "candidates": ["Runa"]}
    assert asked.on_subject(item, "So you'd still want to be Runa?")
    assert asked.on_subject(item, "runa.")
    assert not asked.on_subject(item, "It was a runaway train of a meeting.")
    assert not asked.on_subject({**item, "candidates": []}, "So you'd still want to be Runa?")


def test_what_he_asked_names_no_subject_terms(store):
    item = {"id": "t1", "state": asked.TOLD, "subject": NAME, "what": WHAT}
    assert not asked.on_subject(item, "I picked one out at the store, actually.")
    assert not asked.on_subject(item, "I was wondering about dinner.")
    assert asked.on_subject(item, "Three thousand of them, really?")


def test_the_pass_writes_its_candidates_with_its_standing_text(store):
    now = time.time()
    item = the_ask(store, now)
    key = asked.key_of(item)
    #: His word since it was told and since its standing text: a pass is owed
    #: and asked to restate.
    st = asked.load(store)
    asked.find(st, key)[asked.HIS] = [{"turn": 63050, "at": round(now - 10.0, 3),
                                       "text": "Is the name still Runa, then?"}]
    write_state(store, asked.STATE, st, writer=asked.WRITER)
    asked.write_standing_row(store, st)
    assert asked.CANDIDATES_HEAD in asked.pass_observation(store, key, now=now)
    assert asked.note_pass(store, key, now=now, noted=[
        "REFLECT STANDING: Runa holds; Rowan is out.",
        "REFLECT CANDIDATES: Runa, \"Enby\" and Owlbot.",
        "REFLECT Runa means secret."])
    held = asked.by_key(store, key)
    assert held[asked.CANDIDATES] == ["Runa", "Enby", "Owlbot"], held.get(asked.CANDIDATES)
    assert [n["text"] for n in held["notes"]][-1].endswith("Runa means secret.")
    assert not any(asked.CANDIDATES_HEAD in n["text"] for n in held["notes"])
    row = store.query("ledger", where={"event": asked.EV_STANDING})[0]["json"]
    assert row["candidates"] == ["Runa", "Enby", "Owlbot"] and row["old_candidates"] == []


def test_twelve_notes_match_no_more_loosely_than_none(store):
    bare = {"id": "t1", "state": asked.TOLD, "subject": NAME, "what": WHAT}
    noted = {**bare, asked.STANDING_TEXT: STANDING,
             "notes": [{"text": t} for t in NOTES]}
    lines = [
        (HIS_STREAM, STREAM_REPLY),
        ("Perch and Hoot are both taken, the collision check says.", ""),
        ("Rune AI runs a gaming app now, a voice-chat one.", ""),
        ("Somebody else's identity is a heavier claim than any product.", ""),
        ("Tell him plainly about the dictionary.", ""),
        ("Is the name still Runa?", ""),
        ("Yeah, there are.", COUNT_LINE),
    ]
    lex = subject.lexicon_from(None, THEMES)
    for his, before in lines:
        texts = [{"role": asked.ROLE_HIS, "text": his}] + (
            [{"role": asked.ROLE_ROBOT, "text": before}] if before else [])
        got_noted = bool(asked.talk_on({asked.ITEMS: [noted]}, texts, lexicon=lex))
        got_bare = bool(asked.talk_on({asked.ITEMS: [bare]}, texts, lexicon=lex))
        assert got_noted == got_bare, (his, got_noted, got_bare)
        line = [{"id": 1, "role": "assistant", "ts": iso(time.time()), "text": his,
                 "speech_outcome": "spoken"}]
        assert bool(asked.heard_on(noted, line, lexicon=lex)) == bool(
            asked.heard_on(bare, line, lexicon=lex)), his


# ------------------------------------------------------------ (d) the filing


def test_words_off_the_name_are_marked_at_the_next_write_and_kept(store):
    now = time.time()
    item = the_ask(store, now, his=[*ON_WORDS, *OFF_WORDS])
    key = asked.key_of(item)
    got, _ = asked.place_talk(store, key, turn=63050, said="Is the name still Runa, then?",
                              at=now - 5.0, now=now)
    assert got == "placed"
    held = asked.by_key(store, key)
    said = [h["text"] for h in asked.his_on(held)]
    assert said == [*(x for _, x in ON_WORDS), "Is the name still Runa, then?"], said
    kept = {h["turn"]: h for h in held[asked.HIS]}
    for t, x in OFF_WORDS:
        assert kept[t]["text"] == x and kept[t][asked.OFF_SUBJECT] is True, kept[t]
    rows = [r["json"] for r in store.query("ledger", where={"event": asked.EV_OFF_SUBJECT},
                                           order="id asc")]
    assert sorted(r["turn"] for r in rows) == [t for t, _ in OFF_WORDS], rows
    text = asked.working_text(held)
    assert "servos" not in text and "Volumes" not in text, text


@pytest.mark.asyncio
async def test_his_turn_after_its_stream_reply_is_not_placed(store):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    from tests.rules.test_888_the_talk_on_an_ask_reaches_it_and_its_working_rides import TierB

    now = time.time()
    item = the_ask(store, now)
    distinctive_overlap(store)
    app = AnswerJudge(store, TierB(), hold=lambda: None, now=time.time, session_id=SESSION)
    at = time.time()
    turn(store, "assistant", STREAM_REPLY, at - 2.0, outcome="spoken")
    turn(store, "user", HIS_STREAM, at - 1.0)
    reply = "Then we're both stuck on it, the two of us."
    turn(store, "assistant", reply, at, outcome="spoken")
    assert app.exchange(heard=HIS_STREAM, said=reply, who="Ryan",
                        run_id=f"r-{at - 1.0:.3f}", session_id=SESSION, final=True)
    await app.task
    assert asked.by_key(store, asked.key_of(item)).get(asked.TALK_AT) is None


# ------------------------------------------------------------ (e) the warm search

_BGE: list[Any] = []


def _bge():
    from brain.gateway.embed import BgeSmallEmbedder

    if not _BGE:
        emb = BgeSmallEmbedder()
        if not emb.available():
            pytest.skip("no bge-small snapshot on this box")
        _BGE.append(emb)
    return _BGE[0]


def warm_with_the_ask(store: Any, now: float) -> W.WarmMemory:
    the_ask(store, now)
    warm = W.WarmMemory(store)
    warm.load()
    missing = warm.unembedded()
    assert missing, "the ask is a warm item"
    warm.put_vectors([k for k, _ in missing], [w for _, w in missing],
                     _bge().encode([w for _, w in missing]))
    warm.ready = True
    return warm


def asked_lines(warm: W.WarmMemory, words: str) -> list[str]:
    """The ask's line among the search's lines (`asked.state_line`)."""
    got = warm.search(words, _bge().encode([words], query=True)[0])
    mine = {it.line for k, it in warm._items.items() if k[0] == W.ASKED}
    return [x for x in got if x in mine]


def test_the_streamer_line_finds_no_ask_and_the_name_line_does(store):
    warm = warm_with_the_ask(store, time.time())
    assert asked_lines(warm, "I think you could be a live streamer like on Twitch or "
                             "YouTube.") == []
    assert asked_lines(warm, "Been thinking you might need a new name, Reachy.")


def test_an_asks_warm_words_are_its_subject_and_what_he_asked(store):
    item = the_ask(store, time.time())
    words = asked.warm_words(item)
    assert NAME in words and WHAT in words and "insurance" not in words, words


def _unit(*parts: tuple[int, float]) -> list[float]:
    v = [0.0] * W.DIMENSIONS
    for i, x in parts:
        v[i] = x
    return v


def test_an_ask_scoring_under_a_page_sits_under_it(store):
    import math

    warm = W.WarmMemory(store)
    warm._loaded = True
    warm.ready = True
    page = W.WarmItem(W.PAGE, "p1", "A page on names.", "names")
    ask = W.WarmItem(W.ASKED, "t1", "He asked me to think over a new name.", "a new name")
    page.vector = W._unit(_unit((0, 0.9), (1, math.sqrt(1 - 0.81))))
    ask.vector = W._unit(_unit((0, 0.7), (2, math.sqrt(1 - 0.49))))
    warm._items = {(W.PAGE, "p1"): page, (W.ASKED, "t1"): ask}
    warm._stale_matrix = True
    got = warm.search("names", _unit((0, 1.0)))
    assert got.index("A page on names.") < got.index(
        "He asked me to think over a new name."), list(got)
    assert [s["kind"] for s in getattr(got, "scores", ())] == [W.PAGE, W.ASKED], got


def test_an_ask_rides_the_warm_search_by_its_subject_or_by_its_floor(store):
    import math

    warm = W.WarmMemory(store)
    warm._loaded = True
    warm.ready = True
    low = W.WarmItem(W.ASKED, "t1", "He asked me to think over a new name.", "a new name",
                     payload={"id": "t1", "state": asked.TOLD, "subject": NAME,
                              "candidates": ["Runa"]})
    high = W.WarmItem(W.ASKED, "t2", "He asked me to think over the trip.", "the trip",
                      payload={"id": "t2", "state": asked.OPEN,
                               "subject": "where to go on the trip"})
    low.vector = W._unit(_unit((0, 0.40), (1, math.sqrt(1 - 0.16))))
    high.vector = W._unit(_unit((0, 0.65), (2, math.sqrt(1 - 0.4225))))
    warm._items = {(W.ASKED, "t1"): low, (W.ASKED, "t2"): high}
    warm._stale_matrix = True
    query = _unit((0, 1.0))
    on_name = warm.search("So you'd still want to be Runa?", query)
    assert low.line in on_name and high.line in on_name, list(on_name)
    off = warm.search("What time is it?", query)
    assert low.line not in off and high.line in off, list(off)


def test_the_recall_row_logs_each_hits_score(store):
    from brain.context.recall import Hit, RecallResult
    from brain.turn.engine import RunEngine

    late = lc.LateContext(None)
    leg = lc.Lookup(ident="lk1", session_id=SESSION, run_id="r1", source=lc.MEMORY,
                    query="a new name", started_at=0.0, origin=lc.WARM)
    leg.scores = [{"kind": W.ASKED, "key": "t1", "score": 0.79}]
    late.holding.add(leg)
    hit = Hit(source_table="turns", source_id=42, text="the name", score=0.61,
              legs=("vec",))
    run = SimpleNamespace(recall=RecallResult(hits=(hit,), legs=("vec",)), run_id="r1",
                          session_id=SESSION, recall_block="## Recall")
    engine = SimpleNamespace(store=store, writer="test-969", recall_deadline_s=0.4,
                             late_context=late)
    RunEngine._record_recall(engine, run)
    row = store.query("ledger", where={"source": "gateway", "event": "recall"})[0]["json"]
    assert row["scores"] == [{"kind": "turns", "key": "42", "score": 0.61}], row
    assert row["warm_scores"] == [{"kind": W.ASKED, "key": "t1", "score": 0.79}], row


# ------------------------------------------------------------ the dry-run tool


def _tool():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "tools" / "dry_969_ask_working.py"
    spec = importlib.util.spec_from_file_location("dry_969_ask_working", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_the_dry_run_reads_the_old_rule_and_the_new_one_from_the_store(store, tmp_path):
    tool = _tool()
    now = time.time()
    item = the_ask(store, now, his=[*ON_WORDS, *OFF_WORDS, (60220, "Runa."),
                                    (61543, "Have we settled on Runa?")])
    distinctive_overlap(store)
    #: The standing text's history: the names it held come from these rows.
    asked._ledger(store, {"event": asked.EV_STANDING, "id": item["id"],
                          "text": "Runa stays first; Rowan is out.", "old": "Enya leads."})
    turn(store, "assistant", STREAM_REPLY, now - 900.0, outcome="spoken")
    turn(store, "user", HIS_STREAM, now - 890.0)
    turn(store, "user", HIS_ON, now - 600.0)
    turn(store, "assistant", COUNT_LINE, now - 590.0, outcome="spoken")
    turn(store, "user", HIS_OFF, now - 580.0)
    turn(store, "user", "Enya, then?", now - 100.0)
    out = tool.run(str(tmp_path / "ask-969.db"), days=7.0, session=SESSION,
                   ask=item["id"], show=15, now=now)
    assert "ledger" in out["candidates"]["source"], out["candidates"]
    assert [n["name"] for n in out["candidates"]["names"]] == ["Runa", "Rowan", "Enya"]
    assert out["old_rode"] == out["still_rides"] + out["no_longer_rides"]
    assert [d["his"] for d in out["dropped"]] == [HIS_STREAM], out["dropped"]
    carry = out["kept_risk"][0]
    assert (carry["how"], carry["his"], carry["robot"], carry["his_before"]) == (
        asked.ON_CARRY, HIS_OFF, COUNT_LINE, HIS_ON), out["kept_risk"]
    assert [n["his"] for n in out["new"]] == ["Enya, then?"], out["new"]
    marks = {x["text"]: x["mark"] for x in out["said"]["lines"]}
    assert marks["Runa."] == "kept" and marks["Have we settled on Runa?"] == "kept", marks
    assert marks["Could be EB."] == "not on the row", marks
    assert out["said"]["dropped"] == len(OFF_WORDS), out["said"]
    assert out["five_recent_on"][0] == "Enya, then?", out["five_recent_on"]
    assert all(not h.get(asked.OFF_SUBJECT)
               for h in asked.by_key(store, asked.key_of(item))[asked.HIS]), "read-only"


def test_the_dry_runs_cosines_read_the_row_json(tmp_path):
    tool = _tool()
    row = {asked.ITEMS: [{"id": "t55029", "state": asked.TOLD, "subject": NAME,
                          "what": WHAT, "context": CONTEXT}]}
    item = tool.item_from(row, "t55029")
    seen: list[tuple[tuple[str, ...], bool]] = []

    def encode(texts, *, query=False):
        seen.append((tuple(texts), query))
        return [[1.0, float(i)] for i, _ in enumerate(texts)]

    got = tool.cosines(item, ["one", "two"], encode)
    assert seen[0] == ((asked.warm_words(item), f"{NAME} {WHAT}  {CONTEXT}"), False), seen
    assert seen[1] == (("one", "two"), True) and [g["line"] for g in got] == ["one", "two"]
    assert got[0]["new"] == 1.0, got
