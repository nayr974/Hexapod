#!/usr/bin/env python3
"""Task 36 Part J.2: no bare string where a row key has a constant.

    uv run python tools/row_keys_lint.py          # the check `make test` runs
    uv run python tools/row_keys_lint.py --list    # what is registered, and why

CLAUDE.md: "a reader and a writer share the key as one constant, never as two
strings." Five times in one week a reader named a key the writer does not
write and passed silently for days. `perception/row_keys.py` and
`brain/row_keys.py` are the constants; this is what makes anyone use them.

--------------------------------------------------------------------------
WHERE THE LINE IS DRAWN, AND WHAT IT COSTS
--------------------------------------------------------------------------

A blanket ban on string literals is unworkable and a lint that fires on
everything is a lint switched off within a week; a lint that fires on nothing
is this week's fault again. So the scope is cut on three axes, and each cut is
a thing the lint deliberately does NOT catch:

1. BY FILE. Only the files in `REGISTRY` are read, each against only the
   surfaces it is registered for. A new reader of `state.room_now` in an
   unregistered file is not caught -- adding it to the registry is part of
   writing it, and `--list` is the prompt.

   `mind/` is registered for nothing and cannot be: it reads `state.room_now`
   and `turns.speech_outcome`, and by its own contract it imports nothing
   (`mind/pyproject.toml`, `dependencies = []`), so there is no constant for
   its files to use. Its keys are in the `READS` sets and the round-trip test
   covers them; its spellings are not enforced here. Same for `console/
   index.html`, which reads `room_now` in JavaScript.

2. BY KEY. Only keys that are specific to the surface. `GENERIC_KEYS` in both
   modules holds the ones that are not -- `ts`, `key`, `people`, `status`,
   `session_id`, `version` and so on -- because they are also columns on
   `entities`, `turns`, `runs` and `ledger` and are read in the same
   functions. Banning `ts` would fire on about a hundred sites that have
   nothing to do with these rows. They stay declared, so the round-trip test
   still fails when a writer drops one; they are simply not spelled through a
   constant.

3. BY SHAPE. A READ -- `row["k"]`, `row.get("k")`, `.setdefault`, `.pop` --
   is flagged. A dict-literal key (`{"present_s": ...}`) is not: that is a
   writer defining the row, or a view naming its own output, and what pins
   the writer is the round-trip test asserting **equality** between the
   writer's real row and `*_WRITES`. The one exception is an event NAME
   (`"tick_summary"`, `"person.enter"`), which is flagged wherever it appears
   in a registered file, because an event name is the single key both sides
   select on and it is unique in the tree.

THE ESCAPE HATCH is `# row-keys-lint: ignore` on the offending line. It is
counted and printed on every run, so a file that silences the lint says so out
loud instead of quietly.
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import sys
import warnings
from typing import Any, NamedTuple

REPO = pathlib.Path(__file__).resolve().parents[1]

#: The read shapes. A dict-literal key is not one of them -- see (3) above.
READ_METHODS = ("get", "setdefault", "pop")

IGNORE = "row-keys-lint: ignore"

#: Which module a registered file may import its constants from.
PERCEPTION_KEYS = "perception.row_keys"
BRAIN_KEYS = "brain.row_keys"

#: Constant-name prefix per surface, so the message names the right one when
#: two surfaces share a spelling (`camera_ok` is on `room_now` and on
#: `tick_summary`).
PREFIX = {
    "room_now": "ROOM_",
    "room_roster": "ROSTER_",
    "room_objects": "OBJECT_",
    "tick_summary": "TICK_",
    "health": "HEALTH_",
    "turn_marks": "MARKS_",
    "turn_cut": "CUT_",
    "speech_outcome": "SPEECH_",
    "body_pose": "POSE_",
}


class Reg(NamedTuple):
    module: str
    surfaces: tuple[str, ...]
    #: Why this file is here. Printed by `--list`.
    why: str
    #: Flag the event names too. Off for a file that only reads a payload.
    events: bool = True


#: THE REGISTRY. A file is here because it reads or writes one of the declared
#: surfaces across a module boundary, where a misspelling is silent.
REGISTRY: dict[str, Reg] = {
    # -- perception, the writer's side ---------------------------------
    "perception/src/perception/tick.py": Reg(
        PERCEPTION_KEYS, (), "writes six of the ledger event names", events=True),
    "perception/src/perception/room.py": Reg(
        PERCEPTION_KEYS, (), "writes the wake and room-event names", events=True),
    "perception/src/perception/objects.py": Reg(
        PERCEPTION_KEYS, (), "writes the four object event names", events=True),
    "perception/src/perception/faces_instruments.py": Reg(
        PERCEPTION_KEYS, (),
        "task 241 step 3: writes `faces.zero_face` and "
        "`faces.embed_divergence`. Registered in the landing commit, because "
        "this module's docstring says the whole argument for declaring the "
        "rows in both key modules is that the writer uses the constants",
        events=True),
    "perception/src/perception/camera_recovery.py": Reg(
        PERCEPTION_KEYS, (),
        "brief 275 step 2: the WRITER of `camera_recovery`, the ladder's row. "
        "Registered in the landing commit, beside `faces_instruments.py` and "
        "for its stated reason -- and with sharper cause here than anywhere "
        "else in this list: `camera_recovery` and the existing "
        "`camera_recovered` differ by ONE SUFFIX and are different rows from "
        "different subjects (what the box DID, against what the camera did), "
        "so a bare string in this file is the one typo nothing else in the "
        "tree would catch",
        events=True),
    "perception/src/perception/body_pose.py": Reg(
        PERCEPTION_KEYS, ("body_pose",),
        "task 38 Part E.2: the READER of `state.body_pose`, the other end of "
        "`brain/body/telemetry.py`. Registered the day the reader was written, "
        "because the whole argument for declaring that surface before its "
        "reader existed was that the reader would import the constant"),
    "perception/src/perception/replay.py": Reg(
        PERCEPTION_KEYS, ("room_now", "room_roster", "tick_summary"),
        "task 35 B.4 lived here: R2/R4 read `present_duration_s` off the roster "
        "for two tasks and printed a pass over an empty list"),

    # -- the brain, the reader's side ----------------------------------
    "brain/src/brain/console/perception_views.py": Reg(
        BRAIN_KEYS, ("room_now", "room_roster", "room_objects"),
        "the console's room and camera panels; the widest reader of `room_now`"),
    "brain/src/brain/console/world_views.py": Reg(
        BRAIN_KEYS, ("room_now", "room_roster"),
        "brief 649 slice 5: the console's scene, faces and comings-and-goings "
        "views read `room_now`'s gist, doing and roster and nine perception "
        "event names. Registered the day the reader was written"),
    "brain/src/brain/turn/gates.py": Reg(
        BRAIN_KEYS, ("room_now",),
        "the room reading (643: the addressing decision's input) and the floor "
        "gate: a missed key here decides whether the robot answers"),
    "brain/src/brain/context/blocks.py": Reg(
        BRAIN_KEYS, ("room_now", "room_roster"), "the room block in the prompt"),
    "brain/src/brain/context/views.py": Reg(
        BRAIN_KEYS, ("room_now",), "the markdown room view"),
    "brain/src/brain/mind_loop/brief.py": Reg(
        BRAIN_KEYS, ("room_now",), "the mind loop's presence brief"),
    "brain/src/brain/mind_loop/residents.py": Reg(
        BRAIN_KEYS, ("room_now",), "the presence read behind the residents drain"),
    "brain/src/brain/mind_loop/presence.py": Reg(
        BRAIN_KEYS, ("room_now", "room_roster"),
        "task 133 Part B's name-ask rule: the gist fold's count, the identity "
        "census and the roster entry for the wake's pid"),
    "brain/src/brain/turn/why.py": Reg(
        BRAIN_KEYS, ("turn_marks",),
        "`find_turn_marks_id` joins a dropped turn to its `turn_marks` row on "
        "four of that row's keys"),
    "brain/src/brain/console/mind_views.py": Reg(
        BRAIN_KEYS, ("speech_outcome",),
        "the console's turn table reads migration 0009's three columns",
        events=False),

    "brain/src/brain/body/telemetry.py": Reg(
        BRAIN_KEYS, ("body_pose",),
        "task 38 Part B.2: the WRITER of `state.body_pose`, which perception "
        "reads over the store socket in Part E; the three `body.*` ledger "
        "event names are written here and nowhere else"),

    "brain/src/brain/gateway_voice/cut.py": Reg(
        BRAIN_KEYS, ("turn_cut",),
        "task 47: the WRITER of the `turn_cut` ledger row, the gateway's "
        "fourth event on `source='gateway'`. Registered for the surface and "
        "not only the event name, unlike `ingest.py`: `turn_cut`'s payload IS "
        "a declared surface, because the analysis that reads it is the whole "
        "reason the row exists and a reader whose key has no writer is what "
        "task 36 Part J was written about"),

    "brain/src/brain/gateway_voice/ingest.py": Reg(
        BRAIN_KEYS, (),
        "task 39 Part E: the WRITER of the `mic_ingest` ledger row, the "
        "gateway's third event on `source='gateway'`. Registered for the event "
        "name alone -- its payload keys are the counter's own and are not a "
        "declared surface, because nothing outside this module builds one"),

    "brain/src/brain/body/gesture.py": Reg(
        BRAIN_KEYS, (),
        "task 39 Part E: the WRITER of the `body.gesture` ledger row, beside "
        "`body.touch`'s writer in `body/telemetry.py`. A reader joining the "
        "gesture to the edges it was recognised from selects on both names"),

    "brain/src/brain/body/sfx.py": Reg(
        BRAIN_KEYS, (),
        "task 111 D.4: the WRITER of `body.sfx` AND of `body.sfx_suppressed`, "
        "the row the two ack-suppression counters did not have. Registered for "
        "the event names alone, like `gesture.py` and `emotion.py`: its payload "
        "keys are the tap's own and are not a declared surface. Registered the "
        "day the second name arrived, because two names one character apart in "
        "one file is exactly where a literal gets typed"),

    "brain/src/brain/body/emotion.py": Reg(
        BRAIN_KEYS, (),
        "task 40 Part F: the WRITER of the `body.emotion` ledger row, the "
        "per-run count of what a reply expressed. Registered for the event "
        "name alone, like `gesture.py` and `gateway_voice/ingest.py`: its "
        "payload keys are the tap's own counters and are not a declared "
        "surface, because nothing outside this module builds one"),

    "brain/src/brain/body/camera_heal.py": Reg(
        BRAIN_KEYS, (),
        "task 140: the WRITER of `body.camera_heal_decided` AND of "
        "`body.camera_heal_outcome`, beside `sfx.py` and for its stated "
        "reason -- two names that differ only in their last word, in one "
        "file, is exactly where a literal gets typed, and the whole point of "
        "the pair is that a reader can count OUTCOMES against DECISIONS. "
        "Registered for the event names alone: its payload keys are the "
        "watcher's own and are not a declared surface",
    ),

    "brain/src/brain/console/health.py": Reg(
        BRAIN_KEYS, ("health", "tick_summary"),
        "`GET /api/health` lifts twelve of `Brain.health()`'s keys to its own "
        "top level; the brain's own `/health` is its only source. TASK 151 "
        "STEP 4 made it a reader of ONE perception surface as well -- the "
        "`tick_summary` row it lifts `stage_counters.objects.re_mints` off -- "
        "so `tick_summary` is registered here and the event name with it",
        events=True),

    # -- the instruments -----------------------------------------------
    "bench/19/partB/speak_trace.py": Reg(
        BRAIN_KEYS, ("health",),
        "results 36 E.3: `HEALTH_KEYS` has asked `/health` for `engines`, "
        "`tts`, `stt`, `tier_a` and `tier_b` since task 19 and none has ever "
        "existed", events=False),
}


class Finding(NamedTuple):
    path: str
    line: int
    col: int
    literal: str
    kind: str          # "key" | "event"
    surface: str
    constant: str

    def __str__(self) -> str:
        what = ("event name" if self.kind == "event" else f"{self.surface} key")
        return (f"{self.path}:{self.line}:{self.col}: {self.literal!r} is the "
                f"{what}; import {self.constant} "
                f"(task 36 Part J; `# {IGNORE}` to allow)")


def _keys_module(name: str) -> Any:
    if name == PERCEPTION_KEYS:
        import perception.row_keys as mod
    else:
        import brain.row_keys as mod
    return mod


def _constants(mod: Any) -> dict[str, list[str]]:
    """value -> every UPPER_CASE name in the module that spells it."""
    out: dict[str, list[str]] = {}
    for name, value in vars(mod).items():
        if name.isupper() and isinstance(value, str):
            out.setdefault(value, []).append(name)
    return out


def _pick(names: list[str], surface: str) -> str:
    prefix = PREFIX.get(surface, "")
    for name in names:
        if prefix and name.startswith(prefix):
            return name
    return names[0]


def _docstrings(tree: ast.AST) -> set[int]:
    """The id() of every docstring node, so a docstring is never a literal."""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                out.add(id(body[0].value))
    return out


def scan_file(rel: str, reg: Reg) -> tuple[list[Finding], int]:
    """Findings in one registered file, and how many lines silenced the lint."""
    path = REPO / rel
    if not path.exists():
        raise SystemExit(f"row-keys-lint: registered file is missing: {rel}")
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    ignored_lines = {i + 1 for i, line in enumerate(lines) if IGNORE in line}

    mod = _keys_module(reg.module)
    constants = _constants(mod)
    generic = set(mod.GENERIC_KEYS)

    #: key -> surface, for the surfaces this file is registered for.
    wanted: dict[str, str] = {}
    for surface in reg.surfaces:
        spec = mod.SURFACES[surface]
        for key in (spec.writes | spec.reads) - generic:
            wanted.setdefault(key, surface)
    events: set[str] = set(mod.LINTED_EVENTS) if reg.events else set()

    with warnings.catch_warnings():
        # Two registered files carry `\w` inside a plain docstring
        # (`perception_views.py:1457`, `blocks.py:558`) and Python warns on
        # every parse. That is not this lint's business and it must not be
        # this lint's output.
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source, filename=str(path))
    skip = _docstrings(tree)
    found: list[Finding] = []
    silenced = 0

    def record(node: ast.AST, literal: str, kind: str, surface: str) -> None:
        nonlocal silenced
        line = getattr(node, "lineno", 0)
        if line in ignored_lines:
            silenced += 1
            return
        names = constants.get(literal) or []
        constant = (f"{reg.module}.{_pick(names, surface)}" if names
                    else f"{reg.module} (no constant declared)")
        found.append(Finding(rel, line, getattr(node, "col_offset", 0) + 1,
                             literal, kind, surface, constant))

    for node in ast.walk(tree):
        # (3) a READ, and only a read.
        literal_node: ast.Constant | None = None
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)):
            literal_node = node.slice
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr in READ_METHODS and node.args
              and isinstance(node.args[0], ast.Constant)
              and isinstance(node.args[0].value, str)):
            literal_node = node.args[0]
        if literal_node is not None:
            surface = wanted.get(literal_node.value)
            if surface is not None:
                record(literal_node, literal_node.value, "key", surface)
            continue
        # the one exception: an event NAME, anywhere but a docstring.
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in skip and node.value in events):
            record(node, node.value, "event", "ledger")

    return found, silenced


def run() -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    silenced = 0
    for rel, reg in sorted(REGISTRY.items()):
        got, quiet = scan_file(rel, reg)
        findings.extend(got)
        silenced += quiet
    return findings, silenced


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true",
                    help="print the registry and the line it draws, and exit")
    args = ap.parse_args(argv)

    if args.list:
        print("row-keys-lint: registered files")
        for rel, reg in sorted(REGISTRY.items()):
            surfaces = ", ".join(reg.surfaces) or "-"
            print(f"  {rel}\n      surfaces: {surfaces}"
                  f"{'  + event names' if reg.events else ''}"
                  f"\n      why: {reg.why}")
        for name in (PERCEPTION_KEYS, BRAIN_KEYS):
            mod = _keys_module(name)
            print(f"  {name}: {len(mod.LINTED)} linted spellings, "
                  f"{len(mod.GENERIC_KEYS)} declared but not linted "
                  f"({', '.join(sorted(mod.GENERIC_KEYS))})")
        return 0

    findings, silenced = run()
    for finding in findings:
        print(str(finding), file=sys.stderr)
    n = len(REGISTRY)
    if findings:
        print(f"row-keys-lint: {len(findings)} literal(s) in {n} registered "
              f"file(s) where a constant exists", file=sys.stderr)
        return 1
    print(f"row-keys-lint: {n} registered files clean"
          + (f"; {silenced} line(s) carry `# {IGNORE}`" if silenced else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
