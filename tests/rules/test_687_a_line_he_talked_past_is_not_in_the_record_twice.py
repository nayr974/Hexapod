"""Brief 687: a line he talked past is not in the record twice.

Ryan, on a console line ("noticed . notice 6 . Ryan . he repeats the same
phrase twice in a row"): "this looks like it's noticing duplicated text from a
barge-in / merge. If yes, I think interrupted lines that are superseded should
be striken from the record, if there's not a cost to do so".

It was. His row is written at its run's start (`_persist_user_turn`); a second
final 0.9 s later routes MERGE, `_merge_locked` joins the text and the joined
turn runs as a new run that writes a SECOND row -- 45511 "I mean as just a
snack, but" and 45512 "I mean as just a snack, but Pretty good." (turn_merged
ledger 7783934) -- and nothing went back to the first. What is built:

  1. THE MARK. `turns.superseded_by` (migration 0029, 0025's rebuild route):
     the merge records the folded runs on the joined turn (`merged_over`) and
     the replacement's `_persist_user_turn` marks their rows with its own id.
     Marked, never deleted.
  2. ONE SEAM. `row_keys.is_his_words` -- his role, his channels, not
     superseded -- and its deliberate duplicate `mind.common.is_his_words`,
     held equal here. Every listed reader goes through it.
  3. NOTHING SEALED MOVES. The history region leaves the row out at ingest.
  4. THE CONSOLE strikes it, with what replaced it.
  5. THE BACKFILL marks from the `turn_merged` ledger, never by containment.
"""

from __future__ import annotations

import ast
import asyncio
import datetime as _dt
import importlib.util
import pathlib
import shutil
import sqlite3
import sys
import time
from types import SimpleNamespace

import pytest
from brain.context import ContextAssembler, HistorySource
from brain.context import recall as recall_mod
from brain.context.history import LAYOUT_PER_TURN
from brain.context.recall import Hit
from brain.mind_loop import curiosity_answers, subconscious
from brain.store import Store
from brain.turn import ManualClock, Turn

from brain import row_keys as rk
from mind import becoming, common, daynotes, interests, pages, people, subject
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_promise_history_cut import assembler, stub_tokens
from tests.rules.test_turn_route import HeldGateway, make_engine, turns_of

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"
FIRST = "I mean as just a snack, but"
FRAGMENT = "Pretty good."
JOINED = f"{FIRST} {FRAGMENT}"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as st:
        yield st


def his(text: str, i: int = 0) -> Turn:
    return Turn(text=text, session_id=SESSION, speaker="speaker_1",
                speaker_epoch="e1", trigger="voice", via="voice",
                client_msg_id=f"m{i}")


def user_rows(store) -> list[dict]:
    return turns_of(store, "user")


# =====================================================================
# 1. THE MARK, written by the engine
# =====================================================================

@pytest.mark.asyncio
async def test_a_merge_marks_the_first_row_with_its_replacement(store):
    """RED pre-687: two user rows, neither marked (no column at all)."""
    clock = ManualClock(1_000.0)
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)
    await engine.submit(his(FIRST, 0))
    await asyncio.sleep(0)
    clock.advance(0.9)
    await engine.submit(his(FRAGMENT, 1))
    await asyncio.sleep(0)
    gateway.release.set()
    await engine.drain()

    first, joined = user_rows(store)
    assert first["text"] == FIRST and joined["text"] == JOINED
    assert first[rk.TURN_SUPERSEDED_BY] == joined["id"]
    assert joined[rk.TURN_SUPERSEDED_BY] is None
    # Marked, never rewritten: the first row's words are as he said them.
    assert first["run_id"] != joined["run_id"]


@pytest.mark.asyncio
async def test_a_chain_of_three_marks_each_by_the_next(store):
    clock = ManualClock(1_000.0)
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)
    for i, text in enumerate(("one", "two", "three")):
        await engine.submit(his(text, i))
        await asyncio.sleep(0)
        clock.advance(0.9)
    gateway.release.set()
    await engine.drain()
    rows = user_rows(store)
    assert [r["text"] for r in rows] == ["one", "one two", "one two three"]
    assert [r[rk.TURN_SUPERSEDED_BY] for r in rows] == [rows[1]["id"], rows[2]["id"], None]


@pytest.mark.asyncio
async def test_a_genuine_restatement_two_answered_runs_is_not_marked(store):
    """He said it twice, and each was answered: both are his words."""
    clock = ManualClock(1_000.0)
    gateway = HeldGateway()
    gateway.release.set()
    engine, _ = make_engine(store, gateway, clock)
    await engine.submit(his("Doing what?", 0))
    await engine.drain()
    clock.advance(30.0)
    await engine.submit(his("Doing what?", 1))
    await engine.drain()
    rows = user_rows(store)
    assert [r["text"] for r in rows] == ["Doing what?", "Doing what?"]
    assert [r[rk.TURN_SUPERSEDED_BY] for r in rows] == [None, None]
    assert len(turns_of(store, "assistant")) == 2


def test_the_store_mark_is_once_older_only_and_same_session(store):
    a = store.append("turns", {"session_id": SESSION, "role": "user", "text": "a",
                               "source": "voice", "run_id": "rA"}, writer="test")
    other = store.append("turns", {"session_id": "bench", "role": "user", "text": "a",
                                   "source": "voice", "run_id": "rA"}, writer="test")
    b = store.append("turns", {"session_id": SESSION, "role": "user", "text": "a b",
                               "source": "voice", "run_id": "rB"}, writer="test")
    assert store.mark_superseded(["rA"], by=b, session_id=SESSION, writer="test") == [a]
    # Once: a second mark (a later replacement) does not move the first.
    assert store.mark_superseded(["rA"], by=b + 10, session_id=SESSION, writer="test") == []
    # Never by itself or an older row.
    assert store.mark_superseded(["rB"], by=b, session_id=SESSION, writer="test") == []
    marks = {r["id"]: r[rk.TURN_SUPERSEDED_BY] for r in store.query("turns")}
    assert marks == {a: b, other: None, b: None}


def test_the_docstring_describes_the_mark_not_an_in_place_revision():
    from brain.turn.engine import RunEngine

    doc = RunEngine._merge_locked.__doc__ or ""
    assert "revises the one row in place" not in doc
    assert "superseded_by" in doc and "nothing revises the first row in place" in doc


# =====================================================================
# 2. ONE SEAM, and its deliberate duplicate
# =====================================================================

ROWS = [
    {"role": "user", "source": "voice"},
    {"role": "user", "source": "web"},
    {"role": "user", "source": "voice", "superseded_by": 7},
    {"role": "user", "source": "web", "superseded_by": 0},
    {"role": "user", "source": "overheard"},
    {"role": "user", "source": "social"},
    {"role": "user", "source": None},
    {"role": "assistant", "source": "voice"},
    {"role": "user"},
    {},
]


@pytest.mark.parametrize("row", ROWS)
def test_the_duplicate_seam_is_held_equal(row):
    assert rk.is_his_words(row) == common.is_his_words(row)
    assert rk.is_superseded(row) == common.is_superseded(row)


def test_the_duplicate_names_are_held_equal():
    assert common.HIS_SOURCES == rk.HIS_TURN_SOURCES
    assert common.TURN_ROLE_HIS == rk.TURN_ROLE_HIS
    assert common.TURN_SUPERSEDED_BY == rk.TURN_SUPERSEDED_BY
    assert [rk.is_his_words(r) for r in ROWS] == [
        True, True, False, False, False, False, False, False, False, False]


def test_the_five_copies_are_one_definition():
    """RED pre-687: five spellings of the pair -- row_keys, subconscious,
    interests, subject and curiosity_answers' literal. Now the brain's owner
    and mind's held duplicate are the only literals; the rest ARE them."""
    assert subconscious.HIS_SOURCES is rk.HIS_TURN_SOURCES
    assert interests.HIS_SOURCES is common.HIS_SOURCES
    assert subject.HIS_SOURCES is common.HIS_SOURCES
    assert pages.HIS_SOURCES is common.HIS_SOURCES
    for path in ("brain/src/brain/mind_loop/subconscious.py",
                 "brain/src/brain/mind_loop/curiosity_answers.py",
                 "mind/src/mind/interests.py", "mind/src/mind/subject.py"):
        tree = ast.parse((REPO / path).read_text("utf-8"))
        pairs = [n for n in ast.walk(tree) if isinstance(n, (ast.Tuple, ast.List))
                 and [getattr(e, "value", None) for e in n.elts] == ["voice", "web"]]
        assert not pairs, f"{path} spells the pair again at line {pairs[0].lineno}"


# =====================================================================
# 3. EVERY READER LEAVES IT OUT, through the seam
# =====================================================================

@pytest.fixture
def merged(store):
    """45511/45512's shape: his first row (run rA, no reply), the merged row
    (run rB) and its reply, the first marked by the second."""
    a = store.append("turns", {"session_id": SESSION, "role": "user", "text": FIRST,
                               "source": "voice", "run_id": "rA"}, writer="test")
    b = store.append("turns", {"session_id": SESSION, "role": "user", "text": JOINED,
                               "source": "voice", "run_id": "rB"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "Glad it hit the spot.", "run_id": "rB"}, writer="test")
    assert store.mark_superseded(["rA"], by=b, session_id=SESSION, writer="test") == [a]
    return SimpleNamespace(a=a, b=b)


def _row(store, turn_id):
    return store.query("turns", where={"id": turn_id})[0]


def _robot_day(store, turn_id) -> _dt.date:
    """The robot-day of the seeded row, derived from the row."""
    at = common.epoch(_row(store, turn_id)["ts"])
    today = _dt.datetime.fromtimestamp(at).date()
    for d in (today - _dt.timedelta(days=1), today, today + _dt.timedelta(days=1)):
        start, end = daynotes.note_day_bounds(d, common.DEFAULT_TZ)
        if start <= at < end:
            return d
    raise AssertionError("no robot-day holds the row")


def test_subconscious_classify_and_exchange(store, merged):
    now = time.time()
    assert subconscious.classify_turn(_row(store, merged.a), now=now) is None
    assert subconscious.classify_turn(_row(store, merged.b), now=now) is not None
    ids = [s.turn_id for s in subconscious.exchange(store, now, session=SESSION) if not s.mine]
    assert ids == [merged.b]


def test_answer_judge_his_turn_and_sweep(store, merged, monkeypatch):
    assert curiosity_answers.his_turn(store, "rA") is None
    assert curiosity_answers.his_turn(store, "rB") == (merged.b, JOINED)
    #: A live curiosity born before the seeded rows, so the sweep's window
    #: reaches them: its birth is read off the first row, never typed.
    born = common.iso(common.epoch(_row(store, merged.a)["ts"]) - 60)
    monkeypatch.setattr(curiosity_answers.topics, "live",
                        lambda _s, _n: [("curiosity.snacks", {"first_seen": born})])
    judge = curiosity_answers.AnswerJudge(store, None, session_id=SESSION)
    assert [e.turn_id for e in judge.sweep_turns(after=0, upto=None)] == [merged.b]


def test_recall_both_legs_drop_it_at_the_scope(store, merged):
    hits = {("turns", i): Hit(source_table="turns", source_id=i, text="", score=1.0,
                              legs=("fts",)) for i in (merged.a, merged.b)}
    kept = recall_mod._scope_to_session(store, hits, SESSION)
    assert sorted(kept) == [("turns", merged.b)]


def test_becoming_the_days_log(store, merged):
    day = _robot_day(store, merged.a)
    ids = [r["id"] for r in becoming._turns_for(store, day, common.DEFAULT_TZ)]
    assert merged.a not in ids and merged.b in ids
    log = becoming._corpus_log(store, day, common.DEFAULT_TZ)["today"]
    assert log.count(FIRST) == 1


def test_interests_and_pages(store, merged):
    day = _robot_day(store, merged.a)
    assert [r["id"] for r in interests.his_turns(store, day, session_id=SESSION)] == [merged.b]
    texts = pages.day_texts(store, SimpleNamespace(session_id=SESSION), day)
    refs = [t["ref"] for t in texts if t["kind"] == pages.K_TURN]
    assert refs == [f"t{merged.b}"]


def test_subject_session_turns(store, merged):
    ids = [r["id"] for r in subject.session_turns(store, SESSION) if r["role"] == "user"]
    assert ids == [merged.b]
    got = subject.read_turns(store, now=time.time(), session=SESSION)
    assert [r["id"] for r in got if r["role"] == "user"] == [merged.b]


def test_people_stated_relation(store, monkeypatch):
    """A first line naming her, talked past into a row that does not (the
    merge's 800-char cap keeps the tail): the relation is not read off it."""
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "Allison is my sister", "source": "voice",
                           "run_id": "rA"}, writer="test")
    b = store.append("turns", {"session_id": SESSION, "role": "user",
                               "text": "and that was all", "source": "voice",
                               "run_id": "rB"}, writer="test")
    store.mark_superseded(["rA"], by=b, session_id=SESSION, writer="test")
    monkeypatch.setattr(people, "answered_relation", lambda *a, **k: None)
    assert people.stated_relation(store, "Allison", {"display": "Allison"},
                                  session_id=SESSION) is None


# =====================================================================
# 4. THE HISTORY REGION: at ingest, and no sealed byte moves
# =====================================================================

def _say(store, run, user, reply, *, session=SESSION):
    store.append("turns", {"session_id": session, "role": "user", "text": user,
                           "source": "voice", "run_id": run}, writer="test")
    store.append("turns", {"session_id": session, "role": "assistant", "text": reply,
                           "run_id": run}, writer="test")


def _region(store) -> str:
    asm = assembler(store)
    return asm.build("x", session_id=SESSION).messages[0]["content"]


def test_the_region_holds_the_joined_line_only(store, merged):
    """RED pre-687: the region carried FIRST twice, once alone."""
    region = _region(store)
    assert region.count(FIRST) == 1
    assert JOINED in region


def test_a_row_read_before_its_mark_is_dropped_from_pending(store):
    """His row is in the region's `_pending` (its run is in flight) before the
    merge marks it; the merged row's arrival finds the mark."""
    asm = assembler(store)
    a = store.append("turns", {"session_id": SESSION, "role": "user", "text": FIRST,
                               "source": "voice", "run_id": "rA"}, writer="test")
    asm.refresh_history(SESSION)
    region = asm.histories[SESSION]
    assert region.pending_row_ids() == [a]
    b = store.append("turns", {"session_id": SESSION, "role": "user", "text": JOINED,
                               "source": "voice", "run_id": "rB"}, writer="test")
    store.mark_superseded(["rA"], by=b, session_id=SESSION, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "Glad it hit the spot.", "run_id": "rB"}, writer="test")
    asm.refresh_history(SESSION)
    text = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert text.count(FIRST) == 1 and JOINED in text
    assert region.superseded_cut == 1


def _sealed_run(store, merge_at: int | None, prompts: pathlib.Path | None = None):
    """Five exchanges, refreshed and sealed after each, as the promise test
    does; at `merge_at` the exchange is a merge (first row, then joined).
    `prompts` is the soul and prompt set the assembler reads (the tree's own
    when None)."""
    if prompts is None:
        asm = assembler(store, history_max_blocks=12)
    else:
        asm = ContextAssembler(prompts, count_tokens=stub_tokens,
                               history=HistorySource(store),
                               history_layout=LAYOUT_PER_TURN, history_max_blocks=12)
        asm.align(stub_tokens)
    prefixes: list[str] = []
    for n in range(1, 6):
        words = "word " * 40
        if n == merge_at:
            store.append("turns", {"session_id": SESSION, "role": "user",
                                   "text": f"question {n} {words}", "source": "voice",
                                   "run_id": f"r{n}a"}, writer="test")
            asm.refresh_history(SESSION)
            b = store.append("turns", {"session_id": SESSION, "role": "user",
                                       "text": f"question {n} {words}and more",
                                       "source": "voice", "run_id": f"r{n}"},
                             writer="test")
            store.mark_superseded([f"r{n}a"], by=b, session_id=SESSION, writer="test")
            store.append("turns", {"session_id": SESSION, "role": "assistant",
                                   "text": f"answer {n} {words}", "run_id": f"r{n}"},
                         writer="test")
        else:
            _say(store, f"r{n}", f"question {n} {words}", f"answer {n} {words}")
        asm.refresh_history(SESSION)
        if asm.histories[SESSION].needs_reseal:
            asm.seal_history(SESSION, stub_tokens)
        prefixes.append(asm.histories[SESSION]._sealed_text)
    return asm, prefixes


#: The test's OWN soul: the prefix it compares carries this, never the tree's
#: `prompts/SOUL.md`, so an edit to the soul cannot move either side.
FIXTURE_SOUL = "# Soul\n\nA fixture soul, owned by brief 687's test.\n"


def _fixture_prompts(tmp_path: pathlib.Path) -> pathlib.Path:
    """The tree's prompt set copied, with the fixture soul in place. Both
    arms read the same copy, so what they hold in common cannot differ."""
    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    (root / "SOUL.md").write_text(FIXTURE_SOUL, "utf-8")
    return root


def _no_merge_bytes(tmp_path: pathlib.Path, name: str, prompts: pathlib.Path
                    ) -> tuple[str, str]:
    """A no-merge session's last sealed region and its prefix (the region as
    the model is shown it), on a store of its own."""
    with Store.open(tmp_path / f"{name}.db") as st:
        asm, prefixes = _sealed_run(st, None, prompts)
        return prefixes[-1], asm.build("x", session_id=SESSION).messages[0]["content"]


def test_a_session_with_no_merge_seals_the_same_bytes_as_before(tmp_path, monkeypatch):
    """THE COST, DERIVED AND NOT PINNED. The same no-merge session is built
    twice on the test's own prompt set: through the real path (the superseded
    cut live), and with the cut forced to pass everything -- the history's
    `is_superseded`, which is both the ingest cut and the pending re-check,
    answering False, i.e. the region as it was before 687. The sealed region
    and the prefix must be byte-equal."""
    prompts = _fixture_prompts(tmp_path)
    region, prefix = _no_merge_bytes(tmp_path, "cut", prompts)
    from brain.context import history as history_mod

    monkeypatch.setattr(history_mod, "is_superseded", lambda _row: False)
    region_before, prefix_before = _no_merge_bytes(tmp_path, "uncut", prompts)
    assert region and FIXTURE_SOUL.strip().splitlines()[-1] in prefix
    assert region == region_before, "the cut moved a sealed byte of a no-merge session"
    assert prefix == prefix_before, "the cut moved a byte of a no-merge session's prefix"


def test_a_merge_session_never_moves_a_sealed_byte(store):
    asm, prefixes = _sealed_run(store, 3)
    moved = sum(1 for older, newer in zip(prefixes, prefixes[1:], strict=False)
                if not newer.startswith(older))
    assert moved == 0
    region = asm.build("x", session_id=SESSION).messages[0]["content"]
    assert region.count("question 3 ") == 1 and "and more" in region


# =====================================================================
# 5. THE CONSOLE strikes it, with what replaced it
# =====================================================================

def test_the_console_row_carries_the_mark_and_what_replaced_it(store, merged):
    from brain.console import events

    row = events.with_speaker_label(store, _row(store, merged.a))
    assert row[rk.TURN_SUPERSEDED_BY] == merged.b
    assert row[events.REPLACED_BY_TEXT] == JOINED
    plain = events.with_speaker_label(store, _row(store, merged.b))
    assert events.REPLACED_BY_TEXT not in plain


def test_the_live_tap_republishes_the_marked_row(store):
    from brain.console import events

    bus = events.EventBus()
    store.register_view_hook("console", events.store_tap(bus, store), tables=("turns",))
    a = store.append("turns", {"session_id": SESSION, "role": "user", "text": FIRST,
                               "source": "voice", "run_id": "rA"}, writer="test")
    b = store.append("turns", {"session_id": SESSION, "role": "user", "text": JOINED,
                               "source": "voice", "run_id": "rB"}, writer="test")
    store.mark_superseded(["rA"], by=b, session_id=SESSION, writer="test")
    turns = [e.data for e in bus._ring if e.name == "turn"]
    assert [t["id"] for t in turns] == [a, b, a]
    assert turns[-1][rk.TURN_SUPERSEDED_BY] == b
    assert turns[-1][events.REPLACED_BY_TEXT] == JOINED


def test_the_transcript_strikes_it_in_index_html():
    html = (REPO / "console/index.html").read_text("utf-8")
    assert ".msg.superseded .body" in html and "line-through" in html
    code = html[html.index("function transcript(log, opts)"):]
    code = code[:code.index("onDelta(d)")]
    assert "const strike = (node, row) =>" in code
    assert "row.superseded_by == null" in code and "row.replaced_by_text" in code
    # A row already drawn is struck where it stands when the tap re-sends it.
    assert "if (rows.has(row.id)) { strike(drawn.get(row.id), row); return; }" in code
    assert "strike(node, row);" in code
    speech = html[html.index('VIEWS.push({ id: "speech"'):]
    assert "turn.superseded_by != null" in speech[:6000]


def test_the_speech_day_carries_the_mark(store, merged):
    from brain.console import mind_views

    day = _row(store, merged.a)["ts"][:10]
    got = mind_views.speech(store, date=day, session=SESSION)
    entries = {t["id"]: t for s in got["sessions"] for t in s["turns"]}
    assert entries[merged.a]["superseded_by"] == merged.b
    assert entries[merged.b]["superseded_by"] is None


# =====================================================================
# 6. THE BACKFILL: from the ledger, never by containment; idempotent
# =====================================================================

def _tool():
    path = REPO / "tools/mark_superseded_merges.py"
    spec = importlib.util.spec_from_file_location("mark_superseded_merges", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _ledger(store, payload):
    store.append("ledger", {"source": "gateway", "json": payload}, writer="test")


def _seed_backfill(store):
    """One merge whose joined row does NOT contain the first (the cap kept
    the tail) -- the ledger marks it; a genuine restatement (two answered
    runs, the second containing the first) and an exact repeat -- no ledger
    row, never marked."""
    ids = {}
    ids["a"] = store.append("turns", {"session_id": SESSION, "role": "user",
                                      "text": "the long first part", "source": "voice",
                                      "run_id": "rA"}, writer="test")
    _ledger(store, {"event": "turn_admitted", "session_id": SESSION, "run_id": "rA",
                    "turn_id": ids["a"], "merged_fragments": 0})
    _ledger(store, {"event": "turn_merged", "session_id": SESSION, "run_id": None,
                    "supersedes_run_id": "rA", "fragment_seq": 1})
    #: Admitted between the merge and its joined row (a robot path's turn):
    #: not the replacement, because it folded nothing (`merged_fragments` 0).
    ids["p"] = store.append("turns", {"session_id": SESSION, "role": "user",
                                      "text": "a presence wake", "source": "presence",
                                      "run_id": "rP"}, writer="test")
    _ledger(store, {"event": "turn_admitted", "session_id": SESSION, "run_id": "rP",
                    "turn_id": ids["p"], "merged_fragments": 0})
    ids["b"] = store.append("turns", {"session_id": SESSION, "role": "user",
                                      "text": "part and the end", "source": "voice",
                                      "run_id": "rB"}, writer="test")
    _ledger(store, {"event": "turn_admitted", "session_id": SESSION, "run_id": "rB",
                    "turn_id": ids["b"], "merged_fragments": 1})
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "ok",
                           "run_id": "rB"}, writer="test")
    for run, text in (("rC", "Doing what?"), ("rD", "Doing what? Tell me."),
                      ("rE", "Hmm."), ("rF", "Hmm.")):
        ids[run] = store.append("turns", {"session_id": SESSION, "role": "user",
                                          "text": text, "source": "voice",
                                          "run_id": run}, writer="test")
        _ledger(store, {"event": "turn_admitted", "session_id": SESSION, "run_id": run,
                        "turn_id": ids[run], "merged_fragments": 0})
        store.append("turns", {"session_id": SESSION, "role": "assistant",
                               "text": "answered", "run_id": run}, writer="test")
    return ids


def test_the_backfill_uses_the_ledger_not_containment_and_is_idempotent(tmp_path, capsys):
    tool = _tool()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as st:
        ids = _seed_backfill(st)
    count = sqlite3.connect(db).execute("SELECT count(*) FROM turns").fetchone()[0]

    assert tool.main(["--db", str(db), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "planned: 1\n" in out and "planned_his: 1\n" in out
    assert "containment_unmarked: 2\n" in out and "dry run: nothing written" in out
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT count(*) FROM turns WHERE superseded_by IS NOT NULL"
                        ).fetchone()[0] == 0

    assert tool.main(["--db", str(db)]) == 0
    assert "written: 1\n" in capsys.readouterr().out
    marks = dict(conn.execute("SELECT id, superseded_by FROM turns WHERE role='user'"))
    assert marks == {ids["a"]: ids["b"], ids["p"]: None, ids["b"]: None, ids["rC"]: None,
                     ids["rD"]: None, ids["rE"]: None, ids["rF"]: None}

    assert tool.main(["--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "written: 0\n" in out and "already_marked: 1\n" in out
    # Deletes nothing.
    assert conn.execute("SELECT count(*) FROM turns").fetchone()[0] == count


def test_the_backfill_refuses_a_store_without_the_column(tmp_path):
    tool = _tool()
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE turns (id INTEGER PRIMARY KEY, run_id TEXT)")
    conn.commit()
    assert tool.main(["--db", str(db)]) == 2
