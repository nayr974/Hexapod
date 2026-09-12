"""The gap `b01908b` recorded in its own commit message, closed. Task 35.

`b01908b` built two lists (`brain/tools/reserved_names.py`) and gave them
different behaviour. The placeholders -- `anon` and its kind -- are refused
always, by nothing the person can say. The robot's own names and this house's
mishearings of them -- `Reachy`, `Richie`, `Reggie`, `Vg`, `Vee gee`, `Rich` --
are refused on the FIRST statement with a reason the robot says out loud, and
**taken when the same person says the same name again**. So a real Rich is
registered on his second sentence, and a misheard "Reggie" never is, because
nobody insists on a mishearing.

**And it only worked where the model made the call itself.** The same commit
wrote the gap down rather than swallowing it:

    THE INSISTENCE PATH IS ONLY REACHABLE WHEN THE MODEL CALLS THE TOOL
    ITSELF. Route 2's extraction drops the robot's own names in
    enrolment_wake.extract BEFORE any call, so a real Rich whose name arrives
    through the side extraction is dropped SILENTLY -- no refusal, no reason
    string, nothing to insist against. Since route 2 is now the primary path,
    the guarantee holds where it is least needed.

This file is that guarantee on the primary path. Every test here drives
`RunEngine._answer_presence_wake` -- the extraction path, the one the robot
actually runs -- and not the tool's executor, which
`tests/rules/test_tools_enrolment.py` already owns and which is unchanged.

**Nothing here touches Tier A**: the gateway is a stub that returns the payload
the test hands it, exactly as `test_enrolment_wake_fixes.py` does, so this file
can be run while Ryan is using the robot.
"""

from __future__ import annotations

import json
import pathlib
import time
from typing import Any

import pytest
import pytest_asyncio
from brain.mind_loop import presence
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry, ToolsConfig, reserved_names
from brain.tools import enrolment as enrolment_tool
from brain.turn import RunEngine, Turn, enrolment_wake
from brain.turn import binder as binder_mod
from brain.turn.turns import Run, RunState

asyncio = pytest.mark.asyncio

#: The pid the live wake carried (`[LOOK:450ed9]`), and a second person for the
#: rule that two people may not insist on each other's behalf.
PID = "450ed9"
OTHER_PID = "9f1c22"
SESSION = "bench-insistence"


def face(pid: str, *, attentive: bool = True, label: str | None = None) -> dict:
    return {"track_id": "t" + pid, "status": "unknown_stable", "label": label,
            "pid": pid, "attentive": attentive, "bbox": [1, 2, 3, 4],
            "landmarks": []}


def write_feed(path: pathlib.Path, faces: list, *, ts: float | None = None) -> None:
    path.write_text(json.dumps({"ts": time.time() if ts is None else ts,
                                "camera": "new", "frame": {"w": 1920, "h": 1080},
                                "faces": faces}))


class StubGateway:
    """Returns the queued `complete_json` payloads in order. `complete_stream`
    is never reached: these tests drive the route 2 method, not a whole turn."""

    def __init__(self, payloads: list[Any] | None = None) -> None:
        self.payloads = list(payloads or [])
        self.requests: list[Any] = []

    async def complete_json(self, request: Any) -> Any:
        self.requests.append(request)
        if not self.payloads:
            raise AssertionError("the stub gateway was asked for an unqueued payload")
        payload = self.payloads.pop(0)
        if isinstance(payload, Exception):
            raise payload
        return payload


@pytest_asyncio.fixture
async def bench(tmp_path):
    """A real store, a real `faces.json`, the real registry, the real engine.

    The tool is the REAL `enrol_face`, which is the whole point: the refusal,
    its memory and its ledger rows are the tool's and this file asserts that
    route 2 reuses them rather than owning a second copy.
    """
    store = Store.open(tmp_path / "t.sqlite")
    feed = tmp_path / "faces.json"
    write_feed(feed, [face(PID)])
    config = ToolsConfig(enrolment_faces_path=str(feed))
    registry = ToolRegistry()
    registry.register_family("enrolment", enrolment_tool.build(config))
    gateway = StubGateway()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        tools=registry,
        face_binder=binder_mod.FaceSpeakerBinder(feed),
    )
    try:
        yield engine, store, feed, gateway, registry
    finally:
        store.close()


def make_run(*, text: str, run_id: str = "r-one") -> Run:
    turn = Turn(text=text, session_id=SESSION, speaker=None, via="voice")
    return Run(run_id=run_id, session_id=SESSION, turn=turn, generation=0,
               started_at=time.time(), state=RunState.PENDING)


async def say(engine, store, gateway, feed, *, heard: str | None, run_id: str,
              pid: str = PID, refused: bool = False) -> Run:
    """One turn: the wake is pending, somebody is in view, the extraction
    returns `heard`. Returns the run, so the caller can read the system line
    the main turn was given."""
    write_feed(feed, [face(pid)])
    presence.mark_pending(store, session_id=SESSION, pid=pid, now=time.time())
    gateway.payloads = [{"name": heard, "refused": refused}]
    run = make_run(text=f"I'm {heard}.", run_id=run_id)
    await engine._answer_presence_wake(run, None)
    return run


def provisional_of(store) -> dict:
    return enrolment_tool.read_provisional(store, now=time.time())


def refusals_of(store) -> dict:
    return enrolment_tool.read_refusals(store, now=time.time())


def wake_outcomes(store) -> list[str]:
    """Route 2's own ledger rows, oldest first."""
    rows = store.query("ledger", order="id desc", limit=100)
    out = [str(row["json"].get("outcome")) for row in rows
           if isinstance(row.get("json"), dict)
           and row["json"].get("event") == "enrolment_wake"]
    return list(reversed(out))


def tool_rows(store) -> list[dict]:
    """`enrol_face`'s OWN ledger rows, oldest first -- the ones `b01908b`
    wrote, which this route must reuse rather than reinvent."""
    rows = store.query("ledger", order="id desc", limit=100)
    out = [row["json"] for row in rows
           if isinstance(row.get("json"), dict)
           and str(row["json"].get("event", "")).startswith("enrol_face.")]
    return list(reversed(out))


def tool_calls(store) -> list[dict]:
    return store.query("tool_calls", order="id desc", limit=50)


def line_of(run: Run) -> str:
    return run.turn.system_context or ""


# ======================================================================
# the robot's own names: refused ONCE, out loud, on the extraction path
# ======================================================================


@asyncio
@pytest.mark.parametrize("heard", ["Reggie", "Rich", "Richie", "Vg"])
async def test_a_robot_name_through_the_extraction_is_refused_out_loud(bench, heard):
    """**THE GAP ITSELF.** Before this, "Reggie" came back from the extraction,
    `is_robot_name` dropped it, and the turn went on as if the model had
    returned null: the person was refused and never told. Now the call is made,
    the tool refuses it once, and the main turn is given a line that says why
    and asks for one restatement.

    `Rich` is in the parametrisation deliberately: it was never in
    `enrolment_wake.ROBOT_NAMES` at all, so it always reached the tool and was
    always refused -- silently, because nothing carried the refusal back to the
    reply. Both halves of the gap, one assertion.
    """
    engine, store, feed, gateway, _registry = bench

    run = await say(engine, store, gateway, feed, heard=heard, run_id="r-one")

    assert provisional_of(store) == {}, "a refused name is not a provisional"
    assert "registered this face as" not in line_of(run), "nothing was registered"
    assert "NOT registered this face" in line_of(run)
    assert heard in line_of(run), "the word is named back at the person"
    assert "sounds like one of my own names" in line_of(run)
    assert "tell you again" in line_of(run), "exactly one restatement, invited"
    assert presence.read_pending(store, session_id=SESSION, now=time.time()), \
        "the wake stays pending: the question has not been answered yet"


@asyncio
async def test_the_refusal_is_remembered_in_the_tools_own_row(bench):
    """**ONE MEMORY, NOT TWO.** The fact "I refused this name for this person
    and told them to say it again" lives in `state.enrolment.refused`, written
    by `enrol_face` and read back here through the tool's own
    `read_refusals` -- route 2 never writes it and never reads a copy of it."""
    engine, store, feed, gateway, _registry = bench
    now = time.time()

    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")

    refused = refusals_of(store)
    assert set(refused) == {PID}, "keyed by pid first"
    entry = refused[PID][reserved_names.squeeze("Reggie")]
    assert entry["name"] == "Reggie"
    assert entry["session_id"] == SESSION
    assert entry["rule"] == "robot-name"
    # The tool's TTL, not a second one invented on this side: insisting is
    # something you do a sentence later, not an hour later.
    assert entry["expires_at"] == pytest.approx(
        now + enrolment_tool.PROVISIONAL_TTL_S, abs=5.0)
    assert enrolment_tool.PROVISIONAL_TTL_S == 600


@asyncio
async def test_saying_it_again_enrols_provisionally_on_insistence(bench):
    """**THE SECOND SENTENCE.** A real Reggie says his name twice and is
    written down, through the extraction, with the ledger saying it was
    accepted on insistence -- exactly as the tool path does it, because it IS
    the tool path doing it."""
    engine, store, feed, gateway, _registry = bench

    first = await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    second = await say(engine, store, gateway, feed, heard="Reggie", run_id="r-two")

    assert provisional_of(store)[PID]["name"] == "Reggie"
    assert provisional_of(store)[PID]["insisted"] is True
    assert "registered this face as `Reggie`" in line_of(second)
    assert line_of(first) != line_of(second), "the two lines are two lines"
    # The refusal has done its work and is spent, so a LATER mishearing in this
    # conversation is refused on its own merits rather than waved through.
    assert refusals_of(store) == {}
    # And the wake moved on a stage rather than clearing: the robot has said a
    # name back and is waiting to be agreed with.
    assert presence.read_pending(store, session_id=SESSION,
                                 now=time.time())["stage"] == presence.STAGE_CONFIRM


@asyncio
async def test_the_two_ledger_rows_stay_distinguishable(bench):
    """A reader must be able to tell the refusal from the acceptance without
    inferring either from timing. Both rows are `enrol_face`'s own."""
    engine, store, feed, gateway, _registry = bench

    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-two")

    rows = tool_rows(store)
    assert [row["event"] for row in rows] == ["enrol_face.refused",
                                              "enrol_face.provisional"]
    assert rows[0]["rule"] == "robot-name" and rows[0]["insistable"] is True
    assert rows[0].get("insisted") is None, "the first row is not an acceptance"
    assert rows[1]["insisted"] is True and rows[1]["accepted_on"] == "insistence"
    # Route 2's own rows say the same thing from its side, one per turn.
    assert wake_outcomes(store) == ["robot-name", "enrolled"]


@asyncio
async def test_another_person_cannot_insist_on_your_behalf(bench):
    """Same session, same name, **different pid**: not insistence. Two people
    in a room must not be able to spend each other's refusals."""
    engine, store, feed, gateway, _registry = bench

    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    run = await say(engine, store, gateway, feed, heard="Reggie", run_id="r-two",
                    pid=OTHER_PID)

    assert provisional_of(store) == {}, "nobody was enrolled"
    assert "tell you again" in line_of(run), "the second person is refused once too"
    assert set(refusals_of(store)) == {PID, OTHER_PID}, "one refusal each"


@asyncio
async def test_a_different_name_is_not_insistence(bench):
    """"Reggie" then "Richie" is two mishearings, not a man insisting. The
    memory is keyed on the squeezed NAME as well as the pid."""
    engine, store, feed, gateway, _registry = bench

    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    run = await say(engine, store, gateway, feed, heard="Richie", run_id="r-two")

    assert provisional_of(store) == {}
    assert "Richie" in line_of(run) and "tell you again" in line_of(run)
    assert set(refusals_of(store)[PID]) == {"reggie", "richie"}
    assert wake_outcomes(store) == ["robot-name", "robot-name"]


@asyncio
async def test_the_same_word_said_differently_is_still_insistence(bench):
    """`squeeze` is the identity, so "Vee gee" and "veegee" are one name said
    twice. The same rule that makes "Rich" then "rich" count."""
    engine, store, feed, gateway, _registry = bench

    await say(engine, store, gateway, feed, heard="Vee gee", run_id="r-one")
    await say(engine, store, gateway, feed, heard="veegee", run_id="r-two")

    assert provisional_of(store)[PID]["name"] == "veegee"
    assert provisional_of(store)[PID]["insisted"] is True


# ======================================================================
# the model cannot insist on the person's behalf
# ======================================================================


async def model_calls_enrol_face(registry, store, *, name: str, run_id: str) -> dict:
    """`enrol_face` as the MODEL reaches it: the same executor, the same
    context the tool loop builds, on the run the refusal happened on."""
    result = await registry.execute(
        "enrol_face", json.dumps({"name": name}),
        ToolContext(store=store, session_id=SESSION, run_id=run_id),
    )
    return result.result if isinstance(result.result, dict) else {}


@asyncio
async def test_the_model_cannot_insist_for_the_person_on_the_refusal_turn(bench):
    """**THE HOLE THIS ROUTE WOULD OTHERWISE OPEN.** Route 2 refuses the name
    and hands the turn a line saying "do not call it yourself". A model that
    ignores that line -- and tonight has three separate instances of the model
    not doing as it was told -- would be the second statement, and a provisional
    would be written from ONE human sentence. The run-id check in `_propose`
    is what makes that impossible rather than merely discouraged."""
    engine, store, feed, gateway, registry = bench

    run = await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    assert "tell you again" in line_of(run)

    disobeyed = await model_calls_enrol_face(store=store, registry=registry,
                                             name="Reggie", run_id="r-one")

    assert disobeyed["ok"] is False and disobeyed["status"] == "refused"
    assert disobeyed["same_run"] is True
    assert provisional_of(store) == {}, "one human sentence, no provisional"
    assert refusals_of(store)[PID]["reggie"]["run_id"] == "r-one", \
        "the first refusal stands; the repeat did not refresh it"


@asyncio
async def test_the_model_may_take_it_on_a_later_turn(bench):
    """The rule is a later TURN, not a different caller: the model's own call
    on the next run is the person's second sentence reaching the tool by the
    other door, and it is taken, on insistence."""
    engine, store, feed, gateway, registry = bench

    await say(engine, store, gateway, feed, heard="Reggie", run_id="r-one")
    later = await model_calls_enrol_face(store=store, registry=registry,
                                         name="Reggie", run_id="r-two")

    assert later["ok"] is True and later["status"] == "provisional"
    assert later["insisted"] is True
    assert provisional_of(store)[PID]["name"] == "Reggie"
    assert tool_rows(store)[-1]["accepted_on"] == "insistence"


# ======================================================================
# the placeholders: dropped always, and told to nobody
# ======================================================================


@asyncio
@pytest.mark.parametrize("heard,rule", [
    ("anon", "placeholder"),
    ("unknown", "placeholder"),
    ("stranger", "placeholder"),
    ("anon450ed9", "anon-prefix"),
    ("R", "single-letter"),
])
async def test_a_placeholder_through_the_extraction_is_dropped_in_silence(
        bench, heard, rule):
    """**NO LINE, EVER, AND THAT IS THE POINT.** No restatement of `anon` will
    ever be taken, so a line inviting one would be a lie. It is dropped in
    `extract`, before a call is made, and the main turn is told nothing at
    all."""
    engine, store, feed, gateway, _registry = bench

    run = await say(engine, store, gateway, feed, heard=heard, run_id="r-one")

    assert run.turn.system_context is None, "the main turn gained nothing"
    assert provisional_of(store) == {}
    assert refusals_of(store) == {}, "nothing to insist against, nothing remembered"
    assert tool_calls(store) == [], "no call was made at all"
    assert wake_outcomes(store) == [f"refused-{rule}"]


@asyncio
async def test_a_placeholder_said_twice_is_still_refused(bench):
    """The whole difference between the two lists, on the primary path: saying
    `anon` again is the same mistake twice, and is not insistence."""
    engine, store, feed, gateway, _registry = bench

    await say(engine, store, gateway, feed, heard="anon", run_id="r-one")
    run = await say(engine, store, gateway, feed, heard="anon", run_id="r-two")

    assert provisional_of(store) == {}
    assert run.turn.system_context is None
    assert wake_outcomes(store) == ["refused-placeholder", "refused-placeholder"]


def test_the_two_spoken_reasons_have_not_collapsed():
    """The placeholder's reason must not invite a restatement; route 2's must
    invite exactly one. They are two strings and they stay two."""
    insistable = enrolment_wake.REFUSED_SYSTEM_LINE.format(name="Reggie")
    final = reserved_names.REASON_FINAL.format(name="anon", because="it is a word")
    assert "tell you again" in insistable
    assert "second time" in insistable
    assert "tell you again" not in final and "second time" not in final
    assert "will not be taken, however many times it is said" in final
    # And the two do not share a sentence: the clause that makes the final
    # reason final ("it will not be taken") must not appear in a line whose
    # whole purpose is to say it WILL be taken the second time.
    assert "will not be taken" not in insistable
    assert "it will be taken" in insistable.replace("\n", " ")


# ======================================================================
# what must NOT have changed
# ======================================================================


def test_name_re_still_answers_first():
    """`b01908b`'s second recorded gap, still true: "rich." fails the SHAPE
    gate before any list is consulted, exactly as "Ryan." does, and a label
    that fails `NAME_RE` greets nobody. The two normalisations differ --
    `squeeze` would call "rich." the same word as "Rich" -- and the shape gate
    is the one that runs first."""
    assert enrolment_wake.clean_name("rich.") is None
    assert enrolment_wake.clean_name("Ryan.") is None
    assert reserved_names.squeeze("rich.") == reserved_names.squeeze("Rich")


def test_the_extraction_drops_the_always_refused_and_passes_the_insistable():
    """The one behavioural line of this task, as a unit: `final_refusal_for`
    is the filter, so the insistable names travel on to the tool."""
    for word in ("anon", "unknown", "guest", "anon450ed9", "R"):
        assert reserved_names.final_refusal_for(word) is not None, word
    for word in ("Reachy", "Richie", "Reggie", "Vg", "Vee gee", "Rich"):
        assert reserved_names.final_refusal_for(word) is None, word
        assert reserved_names.refusal_for(word).insistable is True


def test_the_wake_module_still_knows_the_robots_own_names():
    """`ROBOT_NAMES` and `is_robot_name` are no longer the gate in `extract`,
    and are kept: they are the vocabulary `SYSTEM` teaches the extraction and
    the set `reserved_names.ROBOT_NAMES` is pinned as a superset of."""
    assert enrolment_wake.is_robot_name("Vee-Gee") is True
    assert enrolment_wake.is_robot_name("Ryan") is False
    mine = {reserved_names.squeeze(entry.word) for entry in reserved_names.ROBOT_NAMES}
    assert enrolment_wake.ROBOT_NAMES <= mine


@asyncio
async def test_an_ordinary_name_is_untouched_by_any_of_this(bench):
    """The path that matters most, unchanged: "Ryan" is refused by nothing,
    remembered by nothing, and enrolled on the first sentence."""
    engine, store, feed, gateway, _registry = bench

    run = await say(engine, store, gateway, feed, heard="Ryan", run_id="r-one")

    assert provisional_of(store)[PID]["name"] == "Ryan"
    assert provisional_of(store)[PID]["insisted"] is False
    assert refusals_of(store) == {}
    assert "registered this face as `Ryan`" in line_of(run)
    assert wake_outcomes(store) == ["enrolled"]
