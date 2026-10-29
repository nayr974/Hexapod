"""Task 218 step 3: the mind's ONE seam onto perception's `state.room_now`.

THE DEFECT. `mind/common.py`'s `state_key` prepends `STATE_PREFIX = "mind."`,
so `read_state(store, "room_now")` asked for `state.mind.room_now` -- a row
nothing writes. Perception writes the BARE row (`perception/room.py:984`,
writer `perception.room`, key `row_keys.ROOM_STATE_KEY`). The repair is one
function in `mind/common.py`, `read_room(store)`, which takes NO key argument,
so there is nowhere left to spell the row's name a second time.

WHAT EACH ARM FAILS ON -- stated here because a test whose failure mode is
unknown pins nothing:

  * `test_the_constant_is_one_string_in_all_three_packages` fails if any of the
    three `ROOM_STATE_KEY` copies drifts. `mind` declares `dependencies = []`,
    so the constant MUST be repeated rather than imported; this is the detector
    that repetition needs.
  * `test_the_seam_asks_for_the_bare_key_and_never_the_prefixed_one` fails if
    anyone gives the seam a prefix-first fallback. It records every key the seam
    asks the store for, so it pins the bare-only DECISION, not just the result.
  * `test_the_seam_takes_no_key_argument` fails if a `name` parameter is ever
    added back -- the signature is what makes the defect unrepresentable.
  * `test_only_one_room_read_is_left_in_mind` fails if a sixth spelling appears
    anywhere in `mind/src`. It is a closed AST census with a denominator, not a
    grep for a shape.
  * `test_all_five_faculties_see_perceptions_room` fails if any faculty stops
    reading the row. Its control,
    `test_every_faculty_reads_absent_on_a_store_with_no_room_row`, is what makes
    it mean anything: without the control a faculty that cannot fail would pass.
  * `test_rhythm_was_the_blind_reader_and_now_sees_the_room` fails if
    `rhythm.tick` goes back to `read_state`. THIS IS THE ARM THAT WAS RED before
    the fix, and `rhythm` was the ONLY one of the five that was: see the module
    docstring note below.
  * `test_a_blind_rhythm_can_emit_no_deviation_of_any_kind` fails if
    `compare` stops short-circuiting on `present is None`. It is the arm that
    says what the defect COST.
  * `test_the_seam_fails_open_on_a_store_that_raises` fails if the seam ever
    lets a store error out of a tick.

WHAT DID NOT REPRODUCE. Step 0's table says `predict`, `rhythm` and `vitals`
read `None` on every tick. Measured on `f0e01cd9`, only `rhythm` did:
`predict.py:258-262` carried its own inline bare-key fallback behind the dead
`read_state`, and `vitals.room_row` read the BARE key FIRST and used
`read_state` only as its last resort. So the change removes a dead read from
four readers and restores the room to ONE. `tests/.../test_mind_room_seam.py`
pins all five anyway, because a reader that is correct by a private fallback is
one edit away from being wrong again.
"""

from __future__ import annotations

import ast
import pathlib

import numpy as np
import pytest
from brain.store import Store
from perception.persons import MINT_WINDOW_S
from perception.room import RoomStage

from mind import common, mood, predict, rhythm, soma

# The fixture comes from PERCEPTION'S OWN WRITER. `Rig` drives the real
# `RoomStage` over stub faces and no model; `rig.room.last_payload` is whatever
# `RoomStage.payload` returned. A hand-written dict here would assert our idea
# of the row instead of the row, which this project has been bitten by twice.
from tests.rules.test_perception_room import Rig, moving_face

#: Two synthetic embeddings, so the fixture holds a NAMED person and an
#: anonymous one at once and every cell of the A/B table below discriminates.
#: `unknowns` is 0 on a named-only fixture, which would make that cell read the
#: same with and without the row for a reason that is not blindness.
EMB_NAMED = np.asarray([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
EMB_ANON = np.asarray([0.0, 1.0, 0.0, 0.0], dtype=np.float32)

#: Not a resident's name. The room row carries coordinates about a real home;
#: nothing here prints a bearing, bbox, landmark, yaw or pose.
LABEL = "Ada"

MIND_SRC = pathlib.Path(__file__).resolve().parents[2] / "mind" / "src"


# --------------------------------------------------------------- the fixture


@pytest.fixture()
def room(monkeypatch):
    """`(payload, now)` from a real `RoomStage.payload`, with a spy proving it.

    The spy is the point: if this fixture is ever replaced by a literal dict,
    `calls` stays 0 and every test using it fails. That is the
    fixture-from-the-writer rule made into an assertion instead of a comment.
    """
    calls: list[int] = []
    real = RoomStage.payload

    def spy(self, *a, **kw):
        calls.append(1)
        return real(self, *a, **kw)

    monkeypatch.setattr(RoomStage, "payload", spy)

    rig = Rig()
    rig.run(
        MINT_WINDOW_S + 1.0,
        lambda n: [
            moving_face(emb=EMB_NAMED, label=LABEL, cos=0.9, tick_n=n),
            moving_face(x=200.0, emb=EMB_ANON, tick_n=n),
        ],
    )
    payload = rig.room.last_payload
    assert calls, "the fixture did not come from RoomStage.payload"
    assert isinstance(payload, dict) and payload.get("ts")
    #: The row must actually describe an occupied room, or "sees the room" below
    #: would be satisfied by an empty one.
    assert payload["camera_ok"] is True
    assert payload["people"] == 1 and payload["names"] == [LABEL]
    assert payload["unknowns"] == 1
    return payload, rig.wall[0]


@pytest.fixture()
def seeded(tmp_path, room):
    """A real `Store` holding perception's row under perception's own key."""
    payload, _now = room
    with Store.open(tmp_path / "hexapod.db") as store:
        store.set("state", common.ROOM_STATE_KEY, {"json": payload},
                  writer="perception.room")
        yield store


@pytest.fixture()
def empty(tmp_path):
    """The control: a store with no room row at all. ABSENT, not zero."""
    with Store.open(tmp_path / "control.db") as store:
        yield store


def _readings(store, now: float) -> dict[str, object]:
    """Every faculty's observable, through its own public entry point."""
    from brain.mind_loop import brief

    mi = mood.read_inputs(store, now, charge=lambda _k: 0.0)
    si, _intent, _dark = soma.read_inputs(store, now)
    return {
        "brief.room_is_none": brief.read_inputs(store, now).room is None,
        "mood.present": mi.present,
        "mood.unknowns": mi.unknowns,
        "predict.gate_open": predict.gate(store, now).open,
        "predict.observed_present": predict._observed(store, now).present,
        "rhythm.observed_present": rhythm.tick(store, now)["observed"]["present"],
        "soma.sight_status": si.readings["sight"].status,
        "soma.room_sense_reason": si.readings["room-sense"].reason,
    }


# ------------------------------------------------- the key is spelled once


def test_the_constant_is_one_string_in_all_three_packages():
    """`mind` cannot import `perception` or `brain` (`dependencies = []`), so the
    constant is repeated in three places. This is the detector that makes a
    repeated constant safe: a drift fails here instead of going quiet."""
    import brain.row_keys as brain_keys
    import perception.row_keys as perception_keys

    assert common.ROOM_STATE_KEY == "room_now"
    assert common.ROOM_STATE_KEY == perception_keys.ROOM_STATE_KEY
    assert common.ROOM_STATE_KEY == brain_keys.ROOM_STATE_KEY


def test_the_seam_asks_for_the_bare_key_and_never_the_prefixed_one(room):
    """BARE-ONLY IS A DECISION. Nothing writes `state.mind.room_now`, and a
    prefix-first read would be a dead round trip on every tick of five
    faculties -- plus, because `read_state` fails open, a future mind-owned row
    would silently REPLACE perception's for all of them with no error. This arm
    records the keys asked for, so it fails the moment a fallback is added."""
    payload, _now = room
    asked: list[str] = []

    class Recording:
        def get(self, table, key):
            asked.append(f"{table}.{key}")
            return {"json": payload} if key == common.ROOM_STATE_KEY else None

    assert common.read_room(Recording()) == payload
    assert asked == ["state.room_now"], asked
    assert "state.mind.room_now" not in asked


def test_the_seam_takes_no_key_argument():
    """`read_state(store, name)` can be called with the wrong name, and that
    call IS this defect. A signature with nowhere to put a name cannot be."""
    import inspect

    params = list(inspect.signature(common.read_room).parameters)
    assert params == ["store"], params


def test_only_one_room_read_is_left_in_mind():
    """A CLOSED CENSUS WITH A DENOMINATOR, not a grep for a shape.

    Every `*.get("state", <key>)` in `mind/src` is enumerated by AST, and every
    `read_state(..., <literal>)` whose literal mentions a room. The room may be
    read in exactly one place, `common.read_room`, and only through the
    constant -- so a sixth spelling anywhere in the package fails this.
    """
    room_reads: list[str] = []
    prefixed: list[str] = []
    state_gets = 0

    for path in sorted(MIND_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text())
        #: TASK 306: each hit is reported as `file:FUNCTION:key`, never
        #: `file:LINE:key`. This assertion used to pin `common.py:517`, and six
        #: lines added to an unrelated docstring in `common.py` moved the call
        #: to :523 and redded a census that had found exactly what it expected
        #: -- the fault CLAUDE.md names: "A CITATION INTO A FILE UNDER
        #: CONCURRENT EDIT is by SYMBOL, no line number ... a symbol does not
        #: go stale". The census stays closed: file, enclosing function and the
        #: key's spelling still have to match exactly, so a sixth spelling
        #: anywhere in the package, or the read moving to another function,
        #: still fails it. Only the line number is gone.
        scope: dict[int, str] = {}
        for holder in ast.walk(tree):
            if isinstance(holder, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for inner in ast.walk(holder):
                    scope.setdefault(id(inner), holder.name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            where = scope.get(id(node), "<module>")
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "state"
            ):
                state_gets += 1
                key = ast.unparse(node.args[1])
                if "room" in key.lower() or "ROOM" in key:
                    room_reads.append(f"{path.name}:{where}:{key}")
            if (
                isinstance(func, ast.Name)
                and func.id == "read_state"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and "room" in str(node.args[1].value).lower()
            ):
                prefixed.append(f"{path.name}:{where}:{node.args[1].value}")

    assert state_gets >= 4, f"the census found too few state reads to be real: {state_gets}"
    assert room_reads == ["common.py:read_room:ROOM_STATE_KEY"], room_reads
    assert prefixed == [], prefixed


# ----------------------------------------------- all five see the room, A/B


def test_all_five_faculties_see_perceptions_room(seeded, room):
    """One fixture, five faculties, each through its own public entry point."""
    _payload, now = room
    r = _readings(seeded, now)

    # 1. brief -- `present_roster` turns the row into the NOW line.
    assert r["brief.room_is_none"] is False
    # 2. mood -- the roster is what rules 42-48 and 28-29 run on.
    assert r["mood.present"] == (LABEL,)
    assert r["mood.unknowns"] == 1
    # 3. predict -- the gate is "no predictions of an empty room".
    assert r["predict.gate_open"] is True
    assert r["predict.observed_present"] is True
    # 4. rhythm -- the comparator's `present`, which was None on every tick.
    assert r["rhythm.observed_present"] is True
    # 5. vitals through soma -- sight and room-sense both read the row. The
    #    room-sense STATUS is `unknown` either way here (this store has no
    #    `perception` ledger rows), so the discriminating observable is its
    #    REASON: it has stopped saying "no room row".
    assert r["soma.sight_status"] == "ok"
    assert r["soma.room_sense_reason"] == "no perception rows"


def test_every_faculty_reads_absent_on_a_store_with_no_room_row(empty, room):
    """THE CONTROL. Without it, a faculty that cannot fail would pass above.
    A blind control means ABSENT, and that is what each of these is."""
    _payload, now = room
    r = _readings(empty, now)

    assert r["brief.room_is_none"] is True
    assert r["mood.present"] is None
    assert r["mood.unknowns"] == 0
    assert r["predict.gate_open"] is False
    assert r["predict.observed_present"] is None
    assert r["rhythm.observed_present"] is None
    assert r["soma.sight_status"] == "unknown"
    assert r["soma.room_sense_reason"] == "no room row"


def test_the_two_stores_differ_in_every_cell(seeded, empty, room):
    """Every observable above MOVES between the seeded store and the control.
    A cell that read the same on both would be a cell measuring nothing, which
    is how `mood.unknowns` read on a named-only fixture."""
    _payload, now = room
    a, b = _readings(seeded, now), _readings(empty, now)
    same = [k for k in a if a[k] == b[k]]
    assert same == [], f"these cells do not discriminate: {same}"


# ------------------------------------------ rhythm, the one that was blind


def test_rhythm_was_the_blind_reader_and_now_sees_the_room(seeded, room):
    """THE RED ARM. `brain/mind_loop/loop.py:577-581`'s `tick_rhythm` calls
    `rhythm.tick(store, now, tz=...)` with NO `inputs`, so the live path is this
    default. Before the fix it was `read_state(store, "room_now")` -- None every
    tick -- and `observed.present` was None on every row `rhythm` ever wrote."""
    _payload, now = room
    row = rhythm.tick(seeded, now)  # no `inputs`: the live call's shape
    assert row["observed"]["present"] is True
    saved = common.read_state(seeded, rhythm.NOW_STATE)
    assert saved is not None and saved["observed"]["present"] is True


def test_a_blind_rhythm_can_emit_no_deviation_of_any_kind(room):
    """WHAT THE DEFECT COST. `rhythm.compare` (`rhythm.py:477-481`): "`present
    is None` yields nothing at all". With a confident baseline that expects an
    empty hour, a seen room is a `presence_unexpected`; a None present is
    nothing, so all four deviation kinds were unreachable from the live path."""
    expected = {"n": 99, "presence_p": 0.0, "music_n": 99, "music_p": 0.0}
    blind = rhythm.observe(None, 0.0, identities_present=1)
    seeing = rhythm.observe(
        {"camera_ok": True, "ts": 0.0}, 0.0, identities_present=1
    )
    assert blind.present is None
    assert rhythm.compare(expected, blind) == []
    kinds = [d.kind for d in rhythm.compare(expected, seeing)]
    assert "presence_unexpected" in kinds


# ------------------------------------------------------------- failing open


def test_the_seam_fails_open_on_a_store_that_raises():
    """The mind's rule, stated on `read_state`: a read must never kill a tick."""

    class Angry:
        def get(self, table, key):
            raise RuntimeError("store is down")

    assert common.read_room(Angry()) is None


@pytest.mark.parametrize(
    "row",
    [None, {}, {"json": None}, {"json": []}, {"json": "not a dict"}],
    ids=["no-row", "empty-row", "null-json", "list-json", "str-json"],
)
def test_the_seam_returns_none_for_anything_that_is_not_a_payload(row):
    class Odd:
        def get(self, table, key):
            return row

    assert common.read_room(Odd()) is None
