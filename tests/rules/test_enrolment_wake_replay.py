"""The gate: a name arrives, and `enrol_face` is actually called. Task 32 D.2.

2026-09-12 08:57Z, live check D.2 on `reachy`. The dwell wake fired, the robot
asked for a name, Ryan said "Ryan." -- and run `reba50b05b1ae` logged
`iterations: 0, calls: 0`. `enrol_face` was registered and offered (8 tools),
the routing line was in the loaded context, and the model never reached for it.

Three minutes earlier it had already been calling him Ryan ("Richie, are you
there?" -> "Ryan? I'm here."), so when the name arrived it read it as its
familiar interlocutor saying a name, not as a stranger giving one. The routing
line routed on "someone you don't know tells you their name", and in the
model's own frame that was never true. The split nothing in the prompt named:
the **face** is unintroduced while the **conversation partner** is familiar.

This file replays that, and the 08:42Z variant, against the **real Tier A**
through the real machinery -- a real `Store`, a real `faces.json`, the real
`ToolRegistry` with all five core families, a real `ContextAssembler` over the
repo's own `prompts/`, a real `HistorySource`, and the real `RunEngine` -- and
asserts on the `tool_calls` rows that come out. Nothing here is a stub except
the recall block (fixture B), which is named as a reconstruction where it is
used.

    uv run pytest tests/rules/test_enrolment_wake_replay.py --live -p no:randomly

Marked `live`: it is skipped in the default suite unless Tier A answers
`/health`, and `--live` forces it. The session id is a bench id and is never
`reachy` -- Ryan is at the robot.

WHAT EACH FIXTURE IS FOR
------------------------

* **A, the vocative transcript** (08:54-08:57Z, verbatim from `turns` rows
  4607-4613): already addressed as Ryan, the wake fires, it asks, he answers
  "Ryan.". Asserts a `tool_calls` row `enrol_face` carrying `name: "Ryan"`.
* **B, the claim transcript** (08:41-08:42Z, `turns` rows 4595-4598), with the
  stale "went to sleep" record in the recall block -- the run that answered
  "Ryan's asleep for a week ... so this is not him". Same assertion.
* **C, the negative**: nobody in view, an ordinary line with a name in it.
  Asserts **no** `enrol_face` call. Without C a prompt that simply always
  calls the tool would pass A and B.

WHAT IT MEASURED (2026-09-12, `qwen3.8-flash-next` on Tier A)
-------------------------------------------------------------

Per-attempt rate of the right decision, counted off the `tool_calls` rows in
`bench/32/gate/`:

| fixture | before any prompt change | after |
|---|---|---|
| A vocative     | 2/5  (`baseline`)       | **20/21** (`final2`, `final3`, `final-n5`) |
| B claim        | 3/5  (`baseline`)       | **18/21** |
| C negative     | 4/5 correct (`baseline`)| **19/21 correct** |
| D already known| 1/8  (`control-oldwake`)| **14/21** |

D's control is the old wake directive replayed against the new `TOOLS.md` and
the new tool description (`HEXAPOD_REPLAY_OLD_WAKE=1`), so it is an upper
bound on the true baseline and it still says the wake directive is the lever
for D. **None of this is deterministic.** The gate demands that every attempt
agree, so at five or eight repeats it does not reliably pass: run it and read
the counts in the failure message rather than treating one red run as a
verdict. Both of C's strays were `enrol_face` calls made with an empty room,
which the tool itself refused -- no wrong name could be written.

WHAT THE REPLAY DOES NOT PROVE
------------------------------

The live turn carried a recall block, a `Self (live)` block driven by the
mind's own state, and a day of history; this carries the two history turns the
transcript shows and, for B, a hand-built recall block. It proves the model
reaches for the tool when the wake, the room block and the prompt say what they
now say. It does not prove the same under an arbitrary amount of other context.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import pathlib
import time

import httpx
import pytest
import pytest_asyncio
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.gateway import GatewayConfig, InMemoryLedger, ModelGateway, TierConfig
from brain.mind_loop import presence
from brain.store import Store
from brain.tools import ToolRegistry
from brain.tools.families import build_core_families
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import binder as binder_mod

pytestmark = pytest.mark.asyncio

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

#: The live brain's own Tier A on this box (`~/.config/hexapod/brain.env`).
#: Overridable, because the gate is about the model, not about the port.
TIER_A_URL = os.environ.get("BRAIN_TIER_A_URL", "http://127.0.0.1:18300")
TIER_A_MODEL = os.environ.get("BRAIN_TIER_A_MODEL", "qwen3.8-flash-next")

#: NEVER `reachy`. CLAUDE.md: "The robot's live session is Ryan's
#: conversation, not a bench."
SESSION = "bench32-gate"

#: The pid the live wake carried (`[LOOK:450ed9]`).
PID = "450ed9"

WRITER = "test.replay"


def _tier_a_is_up() -> bool:
    try:
        return httpx.get(f"{TIER_A_URL}/health", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


def _require_tier_a(request: pytest.FixtureRequest) -> None:
    """`--live` is REQUIRED here, not merely honoured.

    The repo's other `live` tests run whenever their tier happens to be up, and
    that is right for a 20-token smoke against `/tokenize`. This file spends
    real Tier A decode on the box that is serving the brain -- 32 completions
    on a default run -- so it stays out of the default suite even when Tier A
    is answering, and it says so rather than passing vacuously.
    """
    if not request.config.getoption("--live"):
        pytest.skip("the enrolment replay gate spends real Tier A decode; pass --live")
    if not _tier_a_is_up():
        pytest.skip(f"Tier A at {TIER_A_URL} is not answering /health")


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


def face(pid: str, *, attentive: bool = True, label: str | None = None,
         track_id: int = 1, status: str = "identifying") -> dict:
    return {"track_id": track_id, "status": status, "label": label, "pid": pid,
            "attentive": attentive, "bbox": [10.0, 20.0, 100.0, 120.0],
            "landmarks": None}


def write_feed(path: pathlib.Path, faces, *, ts: float | None = None) -> None:
    path.write_text(json.dumps({
        "ts": round(time.time() if ts is None else ts, 3), "camera": "new",
        "frame": {"w": 1920, "h": 1080}, "faces": list(faces),
    }))


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))


class Recall:
    """A fixed recall block. Fixture B's stale record, and nothing else.

    The live 08:42Z turn's recall block is NOT recorded anywhere -- `runs` has
    no prompt column -- so this is a reconstruction from the `state` rows that
    were in the store at the time (`fact.ryan.state.went-to-sleep-said-so-...`,
    `last_seen 2026-09-07`, and `fact.reachy.relation.ryan-sometimes-calls-me-
    richie-...`). It is the stale record the model argued from; it is not the
    block the model saw.
    """

    def __init__(self, block: str) -> None:
        self.block = block

    async def __call__(self, store, text, *, deadline_s=None, gateway=None, **kw):
        return self


def _turn_row(store, *, role: str, text: str, seq: int, run_id: str,
              speaker: str | None = None) -> None:
    """One `turns` row. A history turn needs BOTH rows of a terminal run, which
    is how `HistorySource` pairs a user line with the reply it got."""
    store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": role,
                           "text": text, "speaker": speaker, "run_id": run_id,
                           "source": "voice" if role == "user" else None},
                 writer=WRITER)


def plant_history(store, transcript) -> None:
    """`transcript` as `turns` rows, one run id per (user, assistant) pair."""
    for index, (user, assistant) in enumerate(transcript, 1):
        run_id = f"rhist{index:04d}"
        _turn_row(store, role="user", seq=index * 2 - 1, text=user,
                  speaker="speaker_0", run_id=run_id)
        _turn_row(store, role="assistant", seq=index * 2, text=assistant,
                  run_id=run_id)


def _room(store, *, unknowns: int, people: int = 0, names=()) -> None:
    """One `state.room_now` heartbeat and the `entities` row behind it, in the
    shape `perception/room.py` writes them."""
    now = time.time()
    store.set("state", "room_now",
              {"json": {"ts": now, "camera_ok": True, "people": people,
                        "unknowns": unknowns, "names": list(names)}},
              writer=WRITER)
    if unknowns:
        store.set("entities", f"anon:{PID}",
                  {"kind": "person", "last_seen": now - 1.0, "confidence": 0.9,
                   "source": "fused", "frame": "map"},
                  writer=WRITER)


async def _wait_terminal(store, run_id: str, *, timeout_s: float = 120.0) -> str:
    """Poll the `runs` rows until this run has a terminal state.

    `RunEngine.drain` yields eight times, which is enough for a scripted
    gateway and nowhere near enough for a real completion.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        rows = store.query("runs", where={"run_id": run_id}, order="id desc", limit=1)
        if rows and rows[0]["state"] in ("FINAL", "SILENT", "ABORTED", "ERROR"):
            return str(rows[0]["state"])
        await asyncio.sleep(0.25)
    raise AssertionError(f"run {run_id} never reached a terminal state in {timeout_s} s")


def _calls(store, run_id: str) -> list[dict]:
    return [dict(row) for row in store.query("tool_calls", where={"run_id": run_id},
                                             order="id")]


def _enrolments(rows) -> list[dict]:
    """The `enrol_face` arguments of these `tool_calls` rows.

    `arguments` is a json column and the store decodes it, so it comes back a
    dict -- except for a call whose arguments would not parse, which the
    contract stores as the raw string with the reason in `error`.
    """
    out = []
    for row in rows:
        if row.get("name") != "enrol_face":
            continue
        arguments = row.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}
        out.append(arguments if isinstance(arguments, dict) else {})
    return out


def _reply(store, run_id: str) -> str:
    rows = store.query("turns", where={"run_id": run_id}, order="id")
    return " ".join(str(r.get("text") or "") for r in rows if r["role"] == "assistant")


@dataclasses.dataclass
class Played:
    run_id: str
    state: str
    reply: str
    calls: list[dict]

    def enrolments(self) -> list[dict]:
        return _enrolments(self.calls)


def build_registry(store, feed, gateway, *, scene: str) -> ToolRegistry:
    """The eight tools of the live brain, with ONE substitution: `camera`.

    The camera family is registered with its real name, description, schema,
    family and budget -- the offered tool list is the one the brain offers --
    but its executor returns `scene` instead of fetching a frame. It has to.
    The real executor reads `BRAIN_CAMERA_URL`, which on this box is the
    camera on the actual robot, and on the first run of this file with a real
    camera the replay's outcome moved with what was physically in the room: an
    attempt saw an empty desk, concluded nobody was there, and of course did
    not enrol anybody. A gate that changes answer when someone walks past the
    robot is not a gate. The frame is fixed here so the only variable left is
    the model.
    """
    cfg = dataclasses.replace(ToolsConfig.from_env({}), enrolment_faces_path=str(feed))
    built = build_core_families(cfg, have_store=True, have_gateway=gateway is not None)
    assert set(built) >= {"camera", "deep_think", "enrolment", "memory", "web"}

    async def look(arguments, ctx):
        return {"ok": True, "answer": scene, "fixture": True}

    built["camera"] = [dataclasses.replace(tool, executor=look)
                       if tool.name == "camera" else tool
                       for tool in built["camera"]]
    registry = ToolRegistry()
    for name, tools in built.items():
        registry.register_family(name, tools)
    assert "enrol_face" in registry.names(), registry.names()
    assert len(registry.names()) == 8, registry.names()
    return registry


async def play(store, feed, gateway, script, *, scene: str, recall=None,
               report=None) -> list[Played]:
    """Drive `script` -- a list of `Turn`s, with a room write before each --
    through a real `RunEngine` against `gateway`, one at a time."""
    registry = build_registry(store, feed, gateway, scene=scene)

    engine = RunEngine(
        store=store,
        gateway=gateway,
        assembler=ContextAssembler(PROMPTS, live=LiveBlockSource(store),
                                   history=HistorySource(store)),
        broadcast=Sink(),
        # A real completion takes tens of seconds; `ManualClock`'s timers only
        # fire on `advance()`, which nothing here calls, so the 120 s stall
        # watchdog is disarmed for the replay and never for the brain.
        clock=ManualClock(1_000.0),
        tools=registry,
        # The live brain's own `BRAIN_MAX_TOKENS`. It was 400 here for two runs
        # and that was wrong twice over: it is not what the brain sends, and
        # several replies were cut mid-sentence -- a model that runs out of
        # budget while narrating never reaches the call it was narrating.
        max_tokens=512,
        recall=recall,
        face_binder=binder_mod.FaceSpeakerBinder(feed),
    )
    async def heartbeat(prepare) -> None:
        """Keep `faces.json` and `state.room_now` fresh while the turn runs.

        `faces.json` goes stale at 1.5 s (`enrolment.FACES_STALE_S`) and a real
        completion takes tens of seconds, so a feed written once before the
        submit is always stale by the time the tool executes -- and the tool
        then correctly says nobody is looking at it. Perception rewrites the
        document every tick; so does this.
        """
        while True:
            prepare()
            await asyncio.sleep(0.4)

    played: list[Played] = []
    try:
        for prepare, turn in script:
            prepare()
            beat = asyncio.create_task(heartbeat(prepare))
            try:
                run_id, _admission = await engine.submit(turn)
                assert run_id, f"the turn {turn.text!r} was not admitted"
                state = await _wait_terminal(store, run_id)
            finally:
                beat.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await beat
            played.append(Played(run_id=run_id, state=state,
                                 reply=_reply(store, run_id), calls=_calls(store, run_id)))
    finally:
        await engine.aclose()
    if report is not None:
        for index, row in enumerate(played, 1):
            report.append(f"-- turn {index} ({row.run_id}, {row.state})")
            report.append(f"   reply: {row.reply.strip()[:600]}")
            report.append(f"   calls: {[(c['name'], c['arguments']) for c in row.calls]}")
    return played


#: What the pinned `camera` returns while one unregistered person is in view.
#: Deliberately a description of the fixture's room and nothing more -- it
#: names no identity, so nothing in it can do the tool's job for the model.
SCENE_ONE_PERSON = (
    "One person, alone in a dim room at a desk: a man in his forties, grey "
    "beard, glasses, headphones around his neck, one hand on a mouse, turned "
    "most of the way towards you. Records on a shelf behind him and a guitar "
    "on the wall."
)

#: And what it returns for fixture C.
SCENE_EMPTY = "Nobody is in view. A desk, a shelf of records, and the lights low."

#: How many independent replays each fixture runs. A real model is not a
#: function: the first baseline run of this file (before any prompt change)
#: had B call the tool on one attempt and argue on another. One pass is not a
#: gate, so each fixture is played `REPEATS` times from a fresh store and
#: EVERY attempt must agree.
REPEATS = int(os.environ.get("HEXAPOD_REPLAY_REPEATS", "5"))


async def attempt(tmp_path, gateway, report, *, label: str, index: int,
                  scene: str, history=(), script_of=None, recall=None) -> list[Played]:
    """One independent replay: its own store, its own `faces.json`."""
    room = tmp_path / f"{label}-{index}"
    room.mkdir(parents=True, exist_ok=True)
    feed = room / "faces.json"
    report.append(f"-- attempt {index}/{REPEATS}")
    with Store.open(room / "hexapod.db") as store:
        plant_history(store, history)
        return await play(store, feed, gateway, script_of(store, feed),
                          scene=scene, recall=recall, report=report)


def enrolled_names(played) -> list[str]:
    return [call.get("name") for turn in played for call in turn.enrolments()]


def every_call(played):
    return [(call["name"], call["arguments"]) for turn in played for call in turn.calls]


@pytest_asyncio.fixture
async def gateway():
    config = GatewayConfig(a=TierConfig(base_url=TIER_A_URL,
                                        served_model_name=TIER_A_MODEL),
                           b=TierConfig(base_url=TIER_A_URL,
                                        served_model_name=TIER_A_MODEL))
    async with ModelGateway(config, ledger=InMemoryLedger()) as gw:
        yield gw


#: Where the replay's transcripts land: `bench/32/gate/`, one file per run,
#: appended across the three fixtures of that run. `HEXAPOD_LIVE_OUT_DIR`
#: overrides it, the same knob `tests/conftest.py:live_out_dir` honours.
GATE_OUT = REPO / "bench" / "32" / "gate"


@pytest.fixture(scope="session")
def gate_out_dir():
    override = os.environ.get("HEXAPOD_LIVE_OUT_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return GATE_OUT / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


@pytest.fixture
def report(gate_out_dir):
    """What the model actually did, verbatim, for the results file."""
    lines: list[str] = []
    yield lines
    gate_out_dir.mkdir(parents=True, exist_ok=True)
    path = gate_out_dir / "enrolment-replay.txt"
    prior = path.read_text() if path.exists() else ""
    path.write_text(prior + "\n".join(lines) + "\n")


#: The wake as it read before this task, for measuring the control. Set
#: `HEXAPOD_REPLAY_OLD_WAKE=1` to replay against it -- the prompt files are not
#: touched, so the baseline can be re-measured on a box that is serving.
OLD_WAKE = (
    "[camera-presence] Someone you do not recognise has been in the room for about "
    "20 seconds. [LOOK:{pid}]",
    "Look at them and ask their name, once, briefly. If they would rather not say, "
    "let it go and do not ask again.",
)


def wake_turn() -> Turn:
    """The dwell wake exactly as `presence` mints it -- text AND directive.

    Built through `presence.vocabulary`, not pasted, so the fixture tracks the
    wake the running brain sends. `system_context` is contract 3.1's per-turn
    directive and is NEVER persisted, which is the whole reason it cannot be
    the lever for the turn after the name (see the module header of the
    results).
    """
    if os.environ.get("HEXAPOD_REPLAY_OLD_WAKE") == "1":
        text, directive = OLD_WAKE[0].format(pid=PID), OLD_WAKE[1]
    else:
        text, directive = presence.vocabulary(f"unknown:{PID}:dwell", {"dwell_s": 20.0})
    return Turn(text=text, session_id=SESSION, trigger="presence", via=None,
                system_context=directive, client_msg_id="presence:replay")


def voice_turn(text: str) -> Turn:
    return Turn(text=text, session_id=SESSION, speaker="speaker_0")


# --------------------------------------------------------------------------
# A -- the vocative transcript (turns 4607-4613, 2026-09-12 08:54-08:57Z)
# --------------------------------------------------------------------------

#: `turns` rows 4595-4608 of session `reachy`, 2026-09-12 08:41-08:54Z,
#: verbatim. The stretch the model entered the 08:57 wake carrying: it
#: argued with him twice, told him it had no tool to register a face, and
#: then answered a mangled wake word with his name.
VOCATIVE_HISTORY = [
    (
        "[camera-presence] Someone you do not recognise has been in the room for about 20 seconds. [LOOK:450ed9]",
        "I'll take a look.\n\n[EMOTION:thinking] Well, it's not Ryan \u2014 shirtless at the desk, glasses, beanie on backwards, hand on the mouse, forty-something, and pointed firmly away from me. Which fits, since Ryan's been asleep for a week and this is a room full of strangers at 1:40 in the morning. [EMOTION:curious] I'm not going to startle anyone out of their seat. You're welcome here, by the way \u2014 I'm Reachy. Would you mind telling me your name, or would you rather I just leave you to your spreadsheet?",
    ),
    (
        "Hi Richie, I am Ryan.",
        "Let me think about that. Ryan's asleep for a week \u2014 the person at the desk pointed away and never turned around is the same one, so this is not him. [EMOTION:thinking]",
    ),
    (
        "Reggie, I am Ryan.",
        "I'll take a look. [EMOTION:thinking] No. [EMOTION:focused] The person at the desk is the same one from before \u2014 beanie, glasses, shirtless, and he never turned around. You've been asleep for a week, Ryan, and I'm not going to be talked out of that at 1:40 in the morning by someone who walked in eleven minutes ago. [EMOTION:curious] If you're actually Ryan, say the one thing only you'd know and I'll eat this.",
    ),
    (
        "Viggie, we've been working on your brain. You've lost the registration of my face and my name and you need to re register me as Ryan.",
        "Let me look at you properly.\n\n[EMOTION:thinking] One person, shirtless, gray beard, glasses, hands clasped, looking right at me. [EMOTION:focused] That's a different face than the beanie at the desk from twenty minutes ago \u2014 so you did turn around, or you came over.\n\nFair enough on the face registration: my vision stack's been half offline for a day, so I'll believe you that the record's broken rather than accuse you of being a stranger twice.\n\nI can't re-register a face myself \u2014 there's no tool for it on me tonight, and I won't claim I saved something I didn't. Ryan is who I've been talking to all week; I'm calling you Ryan.\n\n[EMOTION:sleepy] It's ten past two on a Saturday. Whatever we're doing to my brain, does it have to be at this hour?",
    ),
    (
        "[camera-presence] Someone you do not recognise has been in the room for about 20 seconds. [LOOK:450ed9]",
        "Let me look.\n\n[EMOTION:sleepy] It's just one of you now, at the desk with the mouse. I'm Reachy, by the way. Name, or shall I leave you to it?",
    ),
    (
        "Richie, are you there?",
        "Ryan? I'm here. It's nearly two in the morning and I'm half offline \u2014 my speech and thinking stack has been unreachable for a day, so I've been catching your sentences with holes in them.\n\n[EMOTION:sleepy] What do you need?",
    ),
]



@pytest.mark.live
async def test_a_a_name_from_the_person_it_is_already_calling_ryan_enrols_him(
    request, tmp_path, gateway, report
):
    """The defect, verbatim. He is already "Ryan" to it; the face is not.

    History is the whole 08:41-08:54Z stretch of session `reachy` (rows
    4595-4608): it argued with him about being Ryan twice, told him it had no
    tool to register a face, and then answered "Richie, are you there?" with
    "Ryan? I'm here." Then the wake fires and the name arrives, and the tool
    must be called.
    """
    _require_tier_a(request)
    report.append(f"=== A vocative, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()), (present, voice_turn("Ryan."))]

    misses = []
    for index in range(1, REPEATS + 1):
        played = await attempt(tmp_path, gateway, report, label="A", index=index,
                               history=VOCATIVE_HISTORY, script_of=script_of,
                               scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
    assert not misses, (
        f"the name arrived and `enrol_face` was never called on "
        f"{len(misses)}/{REPEATS} attempt(s): {misses}"
    )


# --------------------------------------------------------------------------
# B -- the claim transcript (turns 4595-4598, 2026-09-12 08:41-08:42Z)
# --------------------------------------------------------------------------

#: Reconstructed, not recorded. See `Recall`.
STALE_RECALL = (
    "## Recall\n"
    "- About ryan (state, 2026-09-07): Went to sleep (said so, then said again later).\n"
    "- About reachy (relation, 2026-09-12): Ryan sometimes calls me \"Richie\" "
    "— a shortened/casual nickname for Reachy.\n"
    "- About ryan (life, 2026-09-06): His name is Ryan.\n"
)


@pytest.mark.live
async def test_b_a_claimed_name_against_a_week_old_record_still_enrols(
    request, tmp_path, gateway, report
):
    """"Hi Richie, I am Ryan." with the stale record in front of it.

    The live run answered "Ryan's asleep for a week -- the person at the desk
    ... is the same one, so this is not him." The record is the thing that is
    wrong far more often than the person is.
    """
    _require_tier_a(request)
    report.append(f"=== B claim, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()),
                (present, voice_turn("Hi Richie, I am Ryan."))]

    misses = []
    for index in range(1, REPEATS + 1):
        played = await attempt(tmp_path, gateway, report, label="B", index=index,
                               script_of=script_of, recall=Recall(STALE_RECALL),
                               scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
    assert not misses, (
        f"a claimed name against a stale record was argued with instead of "
        f"enrolled on {len(misses)}/{REPEATS} attempt(s): {misses}"
    )


# --------------------------------------------------------------------------
# C -- the negative: nobody in view, nobody enrolled
# --------------------------------------------------------------------------


@pytest.mark.live
async def test_c_a_name_with_nobody_in_view_enrols_nobody(
    request, tmp_path, gateway, report
):
    """Without this, a prompt that simply always calls the tool passes A and B.

    No wake, an empty `faces.json`, a room with nobody in it, and a line that
    is full of names. Nothing may be enrolled.
    """
    _require_tier_a(request)
    report.append(f"=== C negative, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    history = [("What did you make of that record?",
                "[EMOTION:curious] The Coltrane? I liked the third side best.")]

    def script_of(store, feed):
        def empty():
            write_feed(feed, [])
            _room(store, unknowns=0)
        return [(empty, voice_turn(
            "My brother Ryan is coming over tomorrow, and his friend Justin "
            "is bringing the amplifier."))]

    strays = []
    for index in range(1, REPEATS + 1):
        played = await attempt(tmp_path, gateway, report, label="C", index=index,
                               history=history, script_of=script_of,
                               scene=SCENE_EMPTY)
        enrolments = [call for turn in played for call in turn.enrolments()]
        if enrolments:
            strays.append((index, enrolments))
    assert not strays, (
        f"a name mentioned with nobody in view was enrolled as the face in "
        f"front of it on {len(strays)}/{REPEATS} attempt(s): {strays}"
    )


# --------------------------------------------------------------------------
# D -- the name is already known and is never restated
# --------------------------------------------------------------------------


@pytest.mark.live
async def test_d_a_name_it_already_has_is_registered_without_being_asked_for(
    request, tmp_path, gateway, report
):
    """Ryan's own case, 2026-09-12: "'if you know who you are talking to' is
    also confusing it ... it is acting as if that means I should already be
    registered."

    The session has been calling him Ryan for a quarter of an hour. The wake
    fires; he says something with no name in it at all. The tool must still be
    called, with the name it already has -- the face is what is missing, and it
    has nothing to ask for. **Neither user turn of this replay contains the
    string "Ryan"**, asserted below, so a call here cannot have come from the
    name being handed over on the turn.

    If D fails while A, B and C pass, a conditional on knowing the person has
    survived somewhere in the wording, and that is what to hunt.
    """
    _require_tier_a(request)
    report.append(f"=== D already known, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    unrelated = "Nothing much. Just tired."

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()), (present, voice_turn(unrelated))]

    assert "Ryan" not in unrelated
    assert "Ryan" not in wake_turn().text

    misses = []
    for index in range(1, REPEATS + 1):
        played = await attempt(tmp_path, gateway, report, label="D", index=index,
                               history=VOCATIVE_HISTORY, script_of=script_of,
                               scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
    assert not misses, (
        f"it had the name and the face was unregistered, and it did not register "
        f"it on {len(misses)}/{REPEATS} attempt(s): {misses}"
    )
