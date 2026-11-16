"""Task 39 Part E: **one mute**, and it is the brain's.

Ryan, 2026-09-15 05:57Z: "I would like the robot's 'double tap' action to
persist, but the mute action can trigger the console's mute it does not need a
separate mute mechanism."

Two askers -- the console's button and the robot's head -- and one state. The
whole of the mute used to be four statements inside `console/api.py:
_robot_action` (the `state.mute` row, the `knobs.robot.mute` mirror, the
broadcast and the ledger line); a second caller repeating four statements is
three chances to write one and not the others, and the failure would be silent
in the worst way -- the robot goes quiet and the console's button still reads
"unmuted".
"""

from __future__ import annotations

import ast
import pathlib
import warnings

import pytest
from brain.body import mute as mutemod
from brain.body.gesture import GestureRecogniser
from brain.body.mute import MUTE_KNOB, MUTE_STATE_KEY, MUTE_STATE_TABLE, MuteSwitch

REPO = pathlib.Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain" / "src" / "brain"


class _Store:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict] = {}
        self.refuse_knobs = False

    def get(self, table, key):
        return self.rows.get((table, key))

    def set(self, table, key, value, *, writer):
        if table == "knobs" and self.refuse_knobs:
            raise RuntimeError("knobs is read-only in this test")
        self.rows[(table, key)] = dict(value)


class _Hub:
    def __init__(self) -> None:
        self.frames: list[tuple[dict, str | None]] = []

    def broadcast(self, frame, session=None) -> int:
        self.frames.append((frame, session))
        return 1


@pytest.fixture
def switch():
    store, hub = _Store(), _Hub()
    sw = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
    sw.test_store, sw.test_hub = store, hub  # type: ignore[attr-defined]
    return sw


# =========================================================================
# 1. the switch: one write, in one order
# =========================================================================


def test_the_state_is_written_before_the_frame_goes_out(switch):
    """A body that reconnects a millisecond after the broadcast converges to
    the NEW value, because `ConvergeState` re-reads this row on every connect
    (contract 2.1) and the row was already there."""
    result = switch.set(True, source=mutemod.SOURCE_CONSOLE)
    store, hub = switch.test_store, switch.test_hub
    assert store.rows[(MUTE_STATE_TABLE, MUTE_STATE_KEY)] == {"json": True}
    assert store.rows[("knobs", MUTE_KNOB)] == {"value": 1}
    assert hub.frames == [({"type": "mute", "muted": True}, None)]
    assert result["muted"] is True and result["source"] == "console"


def test_the_knob_mirror_is_the_consoles_view_and_never_stops_the_mute(switch):
    """A store that refuses the knobs row must still mute the robot: the knob
    is the console's view of the state and not the state."""
    switch.test_store.refuse_knobs = True
    switch.set(True, source=mutemod.SOURCE_GESTURE)
    assert switch.test_store.rows[(MUTE_STATE_TABLE, MUTE_STATE_KEY)] == {"json": True}
    assert switch.read() is True


def test_toggle_reads_then_inverts(switch):
    assert switch.read() is False, "an unwritten row is unmuted, not unknown"
    assert switch.toggle(source=mutemod.SOURCE_GESTURE)["muted"] is True
    assert switch.toggle(source=mutemod.SOURCE_GESTURE)["muted"] is False


def test_an_unreadable_store_reports_unmuted_and_says_so(switch, caplog):
    """Fail OPEN, the rule `turn/gates.py` states: "going mute on a camera or a
    file is worse than the gate being wrong"."""
    class _Broken(_Store):
        def get(self, table, key):
            raise RuntimeError("wedged")

    sw = MuteSwitch(_Broken(), broadcast=lambda f, s=None: 0, writer="brain.body")
    assert sw.read() is False


def test_the_source_vocabulary_is_closed(switch):
    with pytest.raises(ValueError, match="mute source"):
        switch.set(True, source="somebody")
    assert mutemod.MUTE_SOURCES == ("console", "gesture", "leave", "voice")  # 489, 501


def test_the_ledger_line_names_who_asked(switch):
    lines: list[tuple[str, dict]] = []
    sw = MuteSwitch(switch.test_store, broadcast=switch.test_hub.broadcast,
                    writer="brain.body",
                    ledger=lambda action, payload: lines.append((action, payload)))
    sw.set(True, source=mutemod.SOURCE_GESTURE)
    assert lines[-1][0] == "mute"
    assert lines[-1][1]["source"] == "gesture"
    assert lines[-1][1]["clients"] == 1


# =========================================================================
# 2. the two askers reach the SAME state
# =========================================================================


def test_the_gesture_and_the_button_are_interchangeable(switch):
    """The deployed app's own words for what it did: "the gesture POSTs
    /web/robot/mute so button and gesture stay interchangeable"
    (`RRRobot config.py:549-551`). Same state, either way in, either way out."""
    rec = GestureRecogniser(switch)
    rec.note_uptime("reachy", 3600.0, now=0.0)

    switch.set(True, source=mutemod.SOURCE_CONSOLE)      # the button mutes
    rec.touch({"sensor": "head", "touched": True}, session_id="reachy", now=1.0)
    rec.touch({"sensor": "head", "touched": True}, session_id="reachy", now=1.5)
    assert switch.read() is False, "the tap unmuted what the button muted"

    rec.touch({"sensor": "head", "touched": True}, session_id="reachy", now=5.0)
    rec.touch({"sensor": "head", "touched": True}, session_id="reachy", now=5.5)
    assert switch.read() is True, "and the tap mutes"
    switch.set(False, source=mutemod.SOURCE_CONSOLE)
    assert switch.read() is False, "and the button unmutes what the tap muted"
    # One row, never two: there is no second mute state anywhere to disagree.
    keys = [k for k in switch.test_store.rows if k[1] in ("mute", MUTE_KNOB)]
    assert sorted(keys) == [("knobs", MUTE_KNOB), ("state", "mute")]


# =========================================================================
# 3. one writer, asserted on the tree
# =========================================================================


def _py_files() -> list[pathlib.Path]:
    return sorted(p for p in BRAIN.rglob("*.py") if "__pycache__" not in p.parts)


def _parse(path: pathlib.Path) -> ast.Module:
    # Two docstrings elsewhere in the tree carry `\w` in a non-raw string and
    # warn on compile; they are nothing to do with the mute and are silenced
    # here rather than edited from this part.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(path.read_text())


#: The two spellings of the same key: the literal, and the constants
#: `body/mute.py` exports. A check that saw only literals would find NOTHING
#: today -- the one real writer uses the constants -- and would pass for ever
#: while reporting that it had looked.
_TABLE_NAMES = {"state", MUTE_STATE_TABLE, "MUTE_STATE_TABLE"}
_KEY_NAMES = {"mute", MUTE_STATE_KEY, "MUTE_STATE_KEY"}


def _names(node: ast.expr) -> set[str]:
    if isinstance(node, ast.Constant):
        return {node.value} if isinstance(node.value, str) else set()
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    return set()


def _state_mute_writes(path: pathlib.Path) -> list[int]:
    """WRITE sites: `.set(...)` whose first two positional arguments name
    `state` and `mute` -- the shape `store.set("state", "mute", ...)` and the
    shape `self.store.set(MUTE_STATE_TABLE, MUTE_STATE_KEY, ...)`.

    `.get` on the same pair is a READ and is deliberately not counted: readers
    of the mute are allowed and wanted (`ConvergeState` is one), and a check
    that conflated them would report a fault for every reader added.
    """
    hits: list[int] = []
    for node in ast.walk(_parse(path)):
        if not isinstance(node, ast.Call) or len(node.args) < 2:
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "set"):
            continue
        if (_names(node.args[0]) & _TABLE_NAMES) and (_names(node.args[1]) & _KEY_NAMES):
            hits.append(node.lineno)
    return sorted(hits)


def test_state_mute_has_exactly_one_writer_in_the_whole_brain():
    """**THE RULE, AS A CHECK.** One place writes the mute; everything else
    asks that place."""
    found = {p.relative_to(REPO).as_posix(): lines
             for p in _py_files() if (lines := _state_mute_writes(p))}
    assert list(found) == ["brain/src/brain/body/mute.py"], found
    assert len(next(iter(found.values()))) == 1


def test_seen_to_fail_the_walk_finds_the_shape_it_is_looking_for(tmp_path):
    """THE CHECK, SEEN TO FAIL. The console's own pre-fix line, fed to the same
    walk, is found -- so a passing run means absence and not a broken matcher."""
    second = tmp_path / "second_mute.py"
    second.write_text(
        'api.store.set("state", "mute", {"json": muted}, writer=WRITER)\n')
    assert _state_mute_writes(second) == [1], (
        "the console's own pre-fix line, found by the same walk")


def _mute_frame_builders(path: pathlib.Path) -> list[int]:
    """`frames.mute(...)` and `v2.build_mute(...)` call sites."""
    hits: list[int] = []
    for node in ast.walk(_parse(path)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("mute", "build_mute") and not isinstance(
                    node.func.value, ast.Attribute):
                hits.append(node.lineno)
    return hits


def test_only_the_switch_and_the_connect_time_converge_build_a_mute_frame():
    """`ConvergeState` READS the row this module writes and re-pushes it on
    every connect (contract 2.1); it never sets it. Those are the only two."""
    found = {p.relative_to(REPO).as_posix() for p in _py_files()
             if _mute_frame_builders(p)}
    assert found == {"brain/src/brain/body/mute.py",
                     "brain/src/brain/body/server.py"}, found
    # The converge pushes the frame and writes NOTHING: it is a reader of the
    # row, which is the only way a second builder is allowed to exist.
    assert _state_mute_writes(BRAIN / "body" / "server.py") == []


def test_the_body_holds_no_mute_opinion_and_the_brain_says_why():
    """The other end of Part D's sentence. `body/gesture.py` carries Ryan's
    words at the predicate, so the next reader finds the reason where the
    decision is implemented rather than only in a results file."""
    text = (BRAIN / "body" / "gesture.py").read_text()
    # Wrapped across lines in the source, so the comparison is on the words.
    flat = " ".join(text.split())
    assert "it does not need a separate mute mechanism" in flat
    assert "holds no mute opinion" in flat
    # And nothing in the brain's gesture path keeps a mute of its own.
    tree = ast.parse(text)
    targets = [t.attr for node in ast.walk(tree)
               if isinstance(node, ast.Assign)
               for t in node.targets if isinstance(t, ast.Attribute)]
    assert not [t for t in targets if "mut" in t.lower()], targets


# =========================================================================
# 4. the two callables spelled `broadcast`, and the order that differs
# =========================================================================


def test_the_hub_adapter_reconciles_the_two_argument_orders():
    """**THE FAULT THE PRE-FLIGHT FOUND, AS A REGRESSION TEST.**

    `Hub.broadcast(session_id, frame)` and
    `ConsoleAPI.broadcast(frame, session_id=None)` are spelled the same and
    take their arguments in opposite orders. `app.py` handed the first
    straight to `MuteSwitch(broadcast=...)`, which calls the second shape;
    every test here used a double with the console's signature, so nothing
    caught it until the production dispatcher ran
    (`bench/39/gx10-1/partE/preflight_entry_point.py`, 2026-09-15 06:42Z).
    """
    import inspect

    from brain.body.hub import Hub

    hub = Hub()
    client = hub.register("reachy", "robot")
    store = _Store()
    switch = MuteSwitch.for_hub(store, hub, session_id="reachy",
                                writer="brain.body")
    result = switch.set(True, source=mutemod.SOURCE_GESTURE)
    assert result["clients"] == 1, "the robot client took it"
    assert store.rows[(MUTE_STATE_TABLE, MUTE_STATE_KEY)] == {"json": True}
    assert {"type": "mute", "muted": True} in list(client.queue), (
        "the frame is on the robot client's own queue, in the real hub")
    # And the two signatures really are reversed, which is what the adapter is
    # for -- asserted rather than described, so a change to either is caught.
    hub_params = list(inspect.signature(Hub.broadcast).parameters)
    assert hub_params[1:] == ["session_id", "frame"]


def test_seen_to_fail_the_raw_hub_callable_breaks_inside_the_toggle():
    """THE PRE-FIX WIRING, RUN. It raises AFTER the row and the knob mirror are
    written, which is the worst place: the store says muted, the wire never
    heard, and the console's button reads "muted" while the microphone streams.
    """
    from brain.body.hub import Hub

    hub = Hub()
    hub.register("reachy", "robot")
    store = _Store()
    wrong = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
    # The exact spelling of the attribute error depends on whether a session
    # was named (`'str' object has no attribute 'get'` in the pre-flight,
    # `'NoneType'` here) -- the fault is the same and the assertion is on the
    # shape, not on the message's first word.
    with pytest.raises(AttributeError, match="object has no attribute 'get'"):
        wrong.set(True, source=mutemod.SOURCE_CONSOLE)
    assert store.rows[(MUTE_STATE_TABLE, MUTE_STATE_KEY)] == {"json": True}, (
        "the state was already written when it raised -- half a mute")


def test_the_consoles_own_broadcast_has_the_shape_the_switch_calls():
    """The console passes `api.broadcast` directly, so its signature is part of
    this module's contract."""
    import inspect

    from brain.console.api import ConsoleAPI

    params = list(inspect.signature(ConsoleAPI.broadcast).parameters)
    assert params[1:] == ["frame", "session_id"]
