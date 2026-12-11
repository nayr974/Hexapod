"""BRIEF 465: an inner-life pass thinks, it does not answer.

Decision 178, his report: "the robot frequently answers the inner life like it
is replying to a turn, rather than actually thinking over the prompt"; the
pass at 15:54:40Z, asked to add a DETAIL to a held question, wrote
`[EMOTION:happy] [LOOK:ryan] Hey Ryan.`

1. THE PASS'S TAIL IS ITS OWN: no line written for the speaking self (the
   reach-out hint, `Just now:`, `Seen:`, `Overnight:`, `Just noticed:`, the
   thought-of-its-own block, the recap), and the frame is the LAST block,
   whole, ending on the grammar sentence.
2. THE TEXT SAYS WHAT IT IS: the observation opens with the private tag, and
   AGENTS.md says the tag is never a wake and never answered aloud.
3. A SLIP IS NOT A LESSON: a pass with no grammar line is kept in the store,
   marked `spoke_instead`, writes no effect, and is not rendered into
   `reachy-iv`'s history; rows of that shape already there are skipped.
4. `/health.mind.inner_life.spoke_instead`, the robot-day's count.

Driven through the production builder (`InnerLife.turn` via `mull`), the real
`RunEngine` and the real `ContextAssembler`; no model is called. Every instant
is the box's clock; no date literal.
"""

from __future__ import annotations

import dataclasses
import importlib
import pathlib
import time

import pytest
from brain.context import history as history_mod
from brain.context import self_block as sb
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import NOTICED_PREFIX, THOUGHT_HEADER
from brain.gateway import TextDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import write_state

from brain import row_keys as bk
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
IV = deliver.PROPOSER_SESSION
SPOKE = "[EMOTION:happy] [LOOK:ryan] Hey Ryan."
#: The speaking lines this file plants, each one a line the speaking self is
#: meant to read and the pass is not.
MARKS = {"just_now": "Just now: you said hello to Ryan 4 s ago",
         "last_seen": "Seen: you last saw Ryan this morning.",
         "overnight": "Overnight: 2 things; the note is on my agenda.",
         #: BRIEF 678: what he is owed this morning is the speaking self's.
         "briefing_due": "Morning briefing: today's arrived and he has not had it yet."}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-465.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


class ScriptedGateway:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.replies.pop(0) if self.replies else "")

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                            live=LiveBlockSource(store, count_tokens=stub_tokens),
                            history=history_mod.HistorySource(store))


def mind_with(store, *replies: str) -> tuple[MindLoop, ScriptedGateway]:
    asm = assembler(store)
    asm.align(stub_tokens)
    gw = ScriptedGateway(*replies)
    engine = RunEngine(store=store, gateway=gw, assembler=asm,
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=time.time)
    return loop, gw


def plant_speaking_lines(store, monkeypatch) -> None:
    """Every speaking line the brief names, made to render on a speaking turn."""
    specs = tuple(
        dataclasses.replace(spec, render=(lambda _ctx, t=MARKS[spec.name]: t))
        if spec.name in MARKS else spec
        for spec in sb.LINES)
    monkeypatch.setattr(sb, "LINES", specs)
    #: The goal line with its reach-out hint live (454's suffix).
    write_state(store, sb.GOALS_KEY, {"goal_line": GOAL},
                writer="test")
    monkeypatch.setattr(sb._reach_out, "hint", lambda *a, **k: True)
    #: The subconscious's line ("Just noticed:") and the inner life's own
    #: last thought (330's block), both fresh.
    sc = importlib.import_module("brain.mind_loop.subconscious")

    class _Mind:
        def __init__(self) -> None:
            self.store = store
            self.gateway = None
            self.config = MindConfig(subconscious=True, session_id="bench-465")
            self.camera_config = None

        def now(self) -> float:
            return time.time()

    fac = sc.Subconscious(_Mind(), onset=lambda: (False, 1), speaking=lambda: False,
                          frame=None, room_text=lambda _now: "")
    fac.apply({}, sc.Thought("a mug with a red fox on it", "notice", 5), [],
              now=time.time(), frame=False)
    il.note_thought(store, "the room has gone quiet", trigger="quiet", now=time.time())


GOAL = "Working toward: learn his songs"
#: Each spelled with the planted words, since the prefix names the lines too.
SPEAKING_TEXTS = (*MARKS.values(), GOAL + sb._reach_out.SUFFIX,
                  NOTICED_PREFIX + "a mug with a red fox on it",
                  THOUGHT_HEADER + "\n", "the room has gone quiet")


# ------------------------------------------------ (1) the pass's tail is its own


def test_a_speaking_turn_carries_the_planted_lines(store, monkeypatch):
    """The control: the lines ARE there for the speaking self, so their
    absence below is the pass's own tail and not an empty fixture."""
    plant_speaking_lines(store, monkeypatch)
    asm = assembler(store)
    asm.align(stub_tokens)
    #: BRIEF 500 (3): the goal's line reaches a turn on its subject only, so
    #: the speaking turn is on its songs.
    ctx = asm.build("Good morning, any new songs?", speaker="Ryan", session_id="bench-465")
    tail = ctx.messages[-1]["content"]
    for text in SPEAKING_TEXTS:
        assert text in tail, text


@pytest.mark.asyncio
async def test_an_inner_life_turns_tail_holds_no_speaking_line_and_ends_with_the_frame(
        store, monkeypatch):
    plant_speaking_lines(store, monkeypatch)
    loop, gw = mind_with(store, "THOUGHT the room has settled.")
    await il.InnerLife(loop).mull("act")
    (req,) = gw.requests
    whole = "\n".join(m["content"] for m in req.messages)
    for text in SPEAKING_TEXTS:
        assert text not in whole, f"a speaking line reached the pass: {text}"
    user = req.messages[-1]["content"]
    assert req.messages[-1]["role"] == "user"
    assert "## Now" in user, "the pass keeps the clock"
    #: THE FRAME IS LAST, WHOLE, and its last sentence is the grammar. The
    #: 500-token tail budget used to cut it mid-sentence with the room and the
    #: self block dropped.
    assert il.FRAME.split("\n")[-1] in user, "the frame was cut, or is not in the tail"
    assert user.rstrip().endswith(il.FRAME_CLOSE)
    assert user.index(il.PRIVATE_TAG) < user.index(il.FRAME.split("\n")[0])
    assert il.FRAME.split("\n")[0] not in req.messages[0]["content"], \
        "the frame still sits in the system message, above the tail"


def test_the_inner_self_block_drops_the_speaking_lines_and_the_hint(store, monkeypatch):
    plant_speaking_lines(store, monkeypatch)
    live = LiveBlockSource(store, count_tokens=stub_tokens)
    spoken = live.self_block(time.time())
    inner = live.self_block(time.time(), inner=True)
    assert GOAL + sb._reach_out.SUFFIX in spoken
    assert GOAL in inner
    for text in (*MARKS.values(), sb._reach_out.SUFFIX.strip()):
        assert text not in inner, text
    assert set(MARKS) == set(sb.SPEAKING_LINES)


# ------------------------------------------------ (2) the text says what it is


def test_the_observation_opens_with_the_private_tag(store):
    loop, _gw = mind_with(store)
    turn = il.InnerLife(loop).turn(il.quiet_trigger(0.9))
    assert turn.text.startswith("[inner life; private; nobody is here to answer] ")
    assert turn.text.endswith(il.QUIET_OBSERVATION)
    assert turn.system_context.rstrip().endswith(
        "Write only the lines above; a greeting or a reply is not one of them.")


def test_agents_md_says_the_tag_is_never_a_wake():
    text = (PROMPTS / "AGENTS.md").read_text(encoding="utf-8")
    assert f"`{il.PRIVATE_TAG}`" in text
    para = next(p for p in text.split("\n\n") if il.PRIVATE_TAG in p)
    assert "never a wake" in para and "never answered aloud" in para


# ------------------------------------------------ (3) a slip is not a lesson


def test_the_rule_names_a_grammar_line():
    assert history_mod.spoke_instead(SPOKE)
    assert history_mod.spoke_instead("Hey Ryan.")
    assert not history_mod.spoke_instead("")
    assert not history_mod.spoke_instead("STAY_SILENT")
    assert not history_mod.spoke_instead("Hmm.\nDETAIL curiosity.x | a thing | turn 4")
    assert not history_mod.spoke_instead("THOUGHT: the room is quiet.")
    #: One vocabulary: the parser's kinds and the closing line, held equal.
    assert set(history_mod.INNER_LIFE_GRAMMAR) == {*deliver.INNER_LIFE_KINDS, "THOUGHT"}


def _pass_rows(store) -> list[dict]:
    rows = [r["json"] for r in store.query("ledger", order="id asc")]
    return [r for r in rows if isinstance(r, dict) and r.get("event") == il.LEDGER_EVENT]


@pytest.mark.asyncio
async def test_a_spoken_pass_is_marked_writes_nothing_and_leaves_the_next_pass_history(store):
    loop, gw = mind_with(store, SPOKE, "THOUGHT the room has settled.")
    got = await il.InnerLife(loop).mull("act")
    assert set(got["effects"].values()) <= {0}
    (row,) = _pass_rows(store)
    assert row["spoke_instead"] is True
    assert row["effects"] == {} and "gist" not in row
    #: KEPT IN THE STORE: the turns rows are there as they were written.
    kept = [r["text"] for r in store.query("turns", where={"session_id": IV}, order="id")]
    assert SPOKE in kept
    #: AND ABSENT FROM THE NEXT PASS'S HISTORY, marker and reply both.
    await il.InnerLife(loop).mull("act")
    assert len(gw.requests) == 2
    system = gw.requests[1].messages[0]["content"]
    assert "Hey Ryan" not in system
    assert history_mod.ROBOT_ROW_MARKERS["inner_life"] not in system
    #: (4) the robot-day's count, off the running child.
    assert loop.health()["inner_life"]["spoke_instead"] == 1
    assert "spoke_instead" in bk.HEALTH_MIND_INNER_LIFE_ADDS
    assert "spoke_instead" not in bk.HEALTH_WRITES


@pytest.mark.asyncio
async def test_a_pass_with_one_grammar_line_is_kept(store):
    #: BRIEF 957: the NOTE says what it rests on.
    loop, gw = mind_with(store, "[EMOTION:happy] Hmm.\nNOTE he hums while he works "
                                "[rests: guess]",
                         "THOUGHT the room has settled.")
    got = await il.InnerLife(loop).mull("act")
    assert got["effects"]["NOTE"] == 1
    (row,) = _pass_rows(store)
    assert not row.get("spoke_instead")
    await il.InnerLife(loop).mull("act")
    assert "he hums while he works" in gw.requests[1].messages[0]["content"]
    assert loop.health()["inner_life"]["spoke_instead"] == 0


def test_rows_of_that_shape_already_in_the_window_are_skipped(store):
    for text in (SPOKE, "NOTE he likes the kettle"):
        store.append("turns", {"session_id": IV, "role": "user", "text": "o",
                               "source": "inner_life", "run_id": f"r-{text[:4]}"},
                     writer="test")
        store.append("turns", {"session_id": IV, "role": "assistant", "text": text,
                               "run_id": f"r-{text[:4]}"}, writer="test")
    region = history_mod.SessionHistory(IV, block=1568)
    history_mod.HistorySource(store).refresh(region)
    text = region.lines_text()
    assert "Hey Ryan" not in text
    assert "he likes the kettle" in text
    assert text.count(history_mod.ROBOT_ROW_MARKERS["inner_life"]) == 1
    assert region.spoke_skipped == 1
