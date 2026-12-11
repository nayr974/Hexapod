"""BRIEF 959 (personality.md 2.5, 6): the reply knows a typed line from a heard one.

Live, t61700: the reply saw history "Ryan: Thanks, Rena." (t61697, voice: the
transcript, likely a mishearing of "Runa") as what he said, and his TYPED
t61699 "Runa" as a bare last line; "typed", "web", "spoken" and "heard"
appeared nowhere in its context. It answered "Close. Runa."

(a) A turn of his that was typed is marked `(typed)` on its line, in the
    history, the conversation's tail and the last line alike, from
    `turns.source`, fixed when the line is written (no earlier line moves).
(b) ONE standing sentence in the STABLE prefix (the sealed prelude), not per
    turn: `mind.common.TYPED_LINE`.
(c) The subconscious's THE TALK carries the same mark through the same
    renderer (`mind.common.said_head`) and the same sentence in its prompt.
The replay tool (`tools/replay_959_typed.py`): its pure parts, stub gateway.

DOUBLES ONLY: real `Store`s under tmp_path, a word-count token counter, a
scripted gateway. Every instant comes from a row this file seeds. Each test
was seen RED on the pre-959 tree (fceaf9bcc).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import importlib
import json
import pathlib
import re
import shutil
import sys
from typing import Any

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.prelude import prelude_for_store
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from brain.turn.turns import Turn
from mind.common import HIS_NAME, epoch

from mind import common
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "bench-959"
BLOCK = 1600
#: Literals, so an arm fails by assertion and not by import on the old tree.
HEARD, TYPED, AFTER = "Thanks, Rena.", "Runa", "And the kettle?"
TYPED_LINE_OF_HIS = f"{HIS_NAME} (typed): {TYPED}"
SPOKEN_LINE_OF_HIS = f"{HIS_NAME}: {HEARD}"
FIXTURE_SOUL = "# Soul\n\nA fixture soul, owned by brief 959's test.\n"


def _sentence() -> str:
    line = getattr(common, "TYPED_LINE", None)
    assert line, "no standing sentence (mind.common.TYPED_LINE)"
    return str(line)


def stub_tokens(text: str) -> int:
    return len(text.split())


def fixture_prompts(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    (root / "SOUL.md").write_text(FIXTURE_SOUL, "utf-8")
    return root


class ScriptedGateway:
    def __init__(self) -> None:
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield TextDelta(text="Okay.")

    async def aclose(self) -> None:
        pass


async def _talk(tmp_path: pathlib.Path) -> list[list[dict[str, Any]]]:
    """His spoken line, his typed line, then two spoken ones; each request's
    messages."""
    with Store.open(tmp_path / "bench-959.db") as store:
        asm = ContextAssembler(fixture_prompts(tmp_path), count_tokens=stub_tokens,
                               block=BLOCK,
                               prelude=prelude_for_store(store).text,
                               live=LiveBlockSource(store, count_tokens=stub_tokens),
                               history=history_mod.HistorySource(store, tail=True),
                               history_layout=history_mod.LAYOUT_PER_TURN)
        asm.align(stub_tokens)
        gw = ScriptedGateway()
        engine = RunEngine(store=store, gateway=gw, assembler=asm,
                           broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                           merge_window_s=0.0)
        for words, typed in ((HEARD, False), (TYPED, True), (AFTER, False), ("Yes.", False)):
            if typed:
                turn = Turn(text=words, session_id=SESSION, trigger="web", via="web")
            else:
                turn = Turn(text=words, session_id=SESSION, speaker=HIS_NAME, via="voice")
            await engine.submit(turn)
            await engine.settle()
    return [list(req.messages) for req in gw.requests]


def _earlier(messages: list[dict[str, Any]]) -> str:
    return json.dumps(messages[:-1], ensure_ascii=False)


# ---------------------------------------------------------------- (a) marks


@pytest.mark.asyncio
async def test_a_web_turn_renders_marked_and_a_voice_turn_does_not(tmp_path):
    requests = await _talk(tmp_path)
    assert len(requests) == 4
    #: His typed turn's own request: its LAST line carries the mark.
    last = str(requests[1][-1]["content"])
    assert last.rstrip().endswith(TYPED_LINE_OF_HIS), last[-300:]
    #: Every later request carries it on its earlier line, the same bytes.
    for messages in requests[2:]:
        assert TYPED_LINE_OF_HIS in _earlier(messages)
    #: His spoken lines carry no mark, anywhere in the reply's context.
    every = json.dumps(requests, ensure_ascii=False)
    assert SPOKEN_LINE_OF_HIS in every
    assert f"{HIS_NAME}: {AFTER}" in every
    assert "(spoken)" not in every
    #: The mark is on his typed line only (the standing sentence names it).
    marks = every.replace(json.dumps(_sentence(), ensure_ascii=False)[1:-1], "")
    assert marks.count("(typed)") == marks.count(TYPED_LINE_OF_HIS) == 3


def _rows(base: float) -> list[dict[str, Any]]:
    def at(s: float) -> str:
        return dt.datetime.fromtimestamp(base + s, dt.UTC).isoformat()

    return [
        {"id": 1, "run_id": "r1", "role": "user", "source": "voice", "text": HEARD,
         "speaker": "speaker_1", history_mod.SPEAKER_LABEL_KEY: HIS_NAME, "ts": at(0)},
        {"id": 2, "run_id": "r1", "role": "assistant", "text": "Thanks.", "ts": at(2)},
        {"id": 3, "run_id": "r2", "role": "user", "source": "web", "text": TYPED, "ts": at(20)},
        {"id": 4, "run_id": "r2", "role": "assistant", "text": "Runa it is.", "ts": at(22)},
        {"id": 5, "run_id": "r3", "role": "user", "source": "voice", "text": AFTER,
         "speaker": "speaker_1", history_mod.SPEAKER_LABEL_KEY: HIS_NAME, "ts": at(60)},
        {"id": 6, "run_id": "r3", "role": "assistant", "text": "On.", "ts": at(62)},
    ]


def _base(tmp_path: pathlib.Path) -> float:
    """The instant of a row this file seeds: the clock the rows derive from."""
    with Store.open(tmp_path / "clock.db") as store:
        tid = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": "seed"}, writer="test")
        (row,) = store.query("turns", where={"id": tid})
    return float(epoch(row["ts"]))


def test_an_old_turns_line_is_byte_identical_after_a_new_turn_arrives(tmp_path):
    rows = _rows(_base(tmp_path))
    region = history_mod.SessionHistory(SESSION, block=BLOCK)
    region.append_rows(rows[:4])
    before = region.lines_text()
    assert TYPED_LINE_OF_HIS in before, before
    region.append_rows(rows[4:])
    after = region.lines_text()
    assert after.startswith(before)
    assert f"{HIS_NAME}: {AFTER}" in after[len(before):]
    #: And the tail renders the same line the region does.
    tail = [line.content for line in history_mod.tail_lines(rows)]
    assert TYPED_LINE_OF_HIS in tail and SPOKEN_LINE_OF_HIS in tail


# --------------------------------------------------- (b) the standing sentence


def test_the_sentence_says_what_the_brief_asks_with_no_word_list():
    line = _sentence()
    assert "(typed)" in line
    for word in ("spoken", "transcript", "misheard", "exactly what he wrote", "correction"):
        assert word in line, word
    #: No word list, no named situation, no count.
    assert '"' not in line and not re.search(r"\d", line)
    assert "Runa" not in line and "Rena" not in line


@pytest.mark.asyncio
async def test_the_sentence_is_in_the_stable_prefix_once_and_never_per_turn(tmp_path):
    line = _sentence()
    with Store.open(tmp_path / "prelude.db") as store:
        text = prelude_for_store(store).text
    assert text.count(line) == 1
    requests = await _talk(tmp_path)
    for messages in requests:
        assert line in str(messages[0]["content"])
        assert line not in json.dumps(messages[1:], ensure_ascii=False)
    #: The stable part does not move between his turns: the same system bytes
    #: ahead of the history region.
    heads = {str(m[0]["content"]).split(history_mod.HISTORY_HEADER)[0] for m in requests}
    assert len(heads) == 1


# --------------------------------------------- (c) the subconscious agrees


def test_the_subconscious_and_the_reply_render_his_typed_line_alike(tmp_path):
    sc = importlib.import_module("brain.mind_loop.subconscious")
    with Store.open(tmp_path / "sc.db") as store:
        heard = store.append("turns", {"session_id": SESSION, "role": "user",
                                       "source": "voice", "text": HEARD},
                             writer="test")
        typed = store.append("turns", {"session_id": SESSION, "role": "user",
                                       "source": "web", "text": TYPED}, writer="test")
        rows = store.query("turns", where={"session_id": SESSION}, order="id")
        (row,) = store.query("turns", where={"id": typed})
        talk = sc.exchange(store, float(epoch(row["ts"])), session=SESSION)
    by_id = {s.turn_id: s.line for s in talk}
    head = common.said_head(HIS_NAME, common.HOW_TYPED)
    assert head == f"{HIS_NAME} (typed)"
    assert by_id[typed].endswith(f"{head}: {TYPED}")
    assert by_id[heard].endswith(f"{common.said_head(HIS_NAME, common.HOW_SPOKEN)}: {HEARD}")
    reply_lines = [line.content for line in history_mod.tail_lines(rows)]
    assert f"{head}: {TYPED}" in reply_lines
    #: The same sentence rides the subconscious's own prompt.
    assert _sentence() in sc.load_prompt(str(REPO / "prompts"))


# ------------------------------------------------------- the replay tool


def _tool():
    sys.path.insert(0, str(REPO / "tools"))
    try:
        return importlib.import_module("replay_959_typed")
    except ImportError:
        pytest.fail("no tools/replay_959_typed.py")


def test_the_tool_selects_typed_turns_within_sixty_seconds_after_a_spoken_one():
    R = _tool()
    base = 2_000_000.0

    def row(i, source, s):
        return {"id": i, "role": "user", "source": source, "session_id": "reachy",
                "text": f"t{i}",
                "ts": dt.datetime.fromtimestamp(base + s, dt.UTC).isoformat()}

    rows = [row(1, "voice", 0), row(2, "web", 30), row(3, "web", 200),
            row(4, "voice", 300), row(5, "web", 361), row(6, "voice", 400),
            row(7, "web", 459), row(8, "web", -50)]
    assert R.select_turns(rows, since=base - 10) == [(2, 1), (7, 6)]
    assert R.select_turns(rows, since=base + 100) == [(7, 6)]


def test_the_tool_old_arm_is_the_pre_959_rendering_and_the_new_arm_marks(tmp_path):
    R = _tool()
    rows = _rows(_base(tmp_path))[:3]
    prefix = "## AGENTS.md\nbe kind\n\n" + _sentence()
    assert _sentence() not in R.old_prefix(prefix)
    old = R.arm_messages(prefix, rows, new=False)
    new = R.arm_messages(prefix, rows, new=True)
    old_text, new_text = json.dumps(old), json.dumps(new)
    assert "(typed)" not in old_text and _sentence() not in old_text
    assert TYPED_LINE_OF_HIS in str(new[-1]["content"])
    assert _sentence() in str(new[0]["content"])
    assert str(old[-1]["content"]).rstrip().endswith(TYPED)
    assert "(typed)" not in str(old[-1]["content"])
    #: The voice turn before it is in both, unmarked.
    assert SPOKEN_LINE_OF_HIS in old_text and SPOKEN_LINE_OF_HIS in new_text


class StubGateway:
    def __init__(self) -> None:
        self.requests: list = []

    async def complete(self, req):
        self.requests.append(req)

        class Done:
            text = f"reply {len(self.requests)}"

        return Done()


def test_the_tool_asks_twice_on_a_bench_session_and_stores_nothing(tmp_path):
    R = _tool()
    db = tmp_path / "live.db"
    with Store.open(db) as store:
        for r in ({"role": "user", "source": "voice", "text": HEARD},
                  {"role": "assistant", "text": "Thanks."},
                  {"role": "user", "source": "web", "text": TYPED}):
            store.append("turns", {"session_id": "reachy", "run_id": None, **r},
                         writer="test")
        before = store.query("turns", order="id")
        ledger = len(store.query("ledger"))
    typed_id = before[-1]["id"]
    gw = StubGateway()
    with Store.open_read_only(db) as ro:
        out = asyncio.run(R.replay(ro, gw, [typed_id], prefix="## AGENTS.md\nx",
                                   prelude=_sentence()))
    assert len(gw.requests) == 2
    for req in gw.requests:
        assert req.tags.get("session_id") == R.SESSION != "reachy"
        assert req.tier == "a"
    (rec,) = out
    assert rec["turn"]["id"] == typed_id and rec["turn"]["text"] == TYPED
    assert rec["voice_before"]["text"] == HEARD
    assert rec["old"]["reply"] == "reply 1" and rec["new"]["reply"] == "reply 2"
    assert TYPED_LINE_OF_HIS in rec["new"]["last_line"]
    assert "(typed)" not in rec["old"]["last_line"]
    with Store.open_read_only(db) as ro:
        assert ro.query("turns", order="id") == before
        assert len(ro.query("ledger")) == ledger
