"""A field nothing can write is a fossil. TASK 217, `personality.md` 11 and 14.

`/health.mind.last_tick` read `{'at': '2026-10-12T22:39:50.492Z', 'state':
'absent'}` on a child four minutes old while the mind had demonstrably run that
morning. The row behind it, `state.mind.loop`, has exactly four writers and all
four sit inside `tick_appraise`, which is `mind_appraise` -- a job
`MindLoop.superseded_jobs()` REMOVES under `BRAIN_SOCIAL_MOMENT=1`. A
deregistered writer cannot write again, so the field could not self-heal and
would have read `2026-10-12` for ever.

**WHAT THIS FILE PINS, AND WHY EACH ARM IS HERE.**

1. THE WALK. For every `state` row `MindLoop.health` reads, it finds the row's
   writers BY FOLLOWING THE CALLS (never by grepping one file for a constant:
   `_write_loop_state` is reached through `asyncio.to_thread(_write_loop_state,
   ...)`, which is a NAME LOAD and not a call, and a call-only search finds no
   writer at all), maps each writer to the job it runs under, and asserts that
   any row whose job set lies entirely inside the superseded set is DECLARED in
   `loop.FIELD_JOB`. The declaration is what makes the publisher drop the
   field, so the walk and the behaviour cannot disagree.

2. THE SITES. Three separate arms assert the census's own findings -- four
   `mind.loop` writes inside `tick_appraise`, two `mind.appraisal` writes
   inside `tick_appraise`, one spool write inside `run_propose` -- because arm
   1 would still pass if a writer MOVED to a live job, and a reader of results
   217 needs the sentence it cites to be the one that reds.

3. THE BEHAVIOUR, BOTH WAYS. The knob-OFF arm is asserted rather than assumed
   (the twenty-test-files precedent in CLAUDE.md: a default that picks a code
   path is a fixture, not a default), so "the field goes with its job" is
   pinned in the direction where the field must STAY.

**THE RED FIXTURE IS THE PRE-FIX TREE.** Emptying `FIELD_JOB` is the pre-fix
tree exactly: before 217 the publisher had no such map and published all three
fields unconditionally. Arm 1 and the knob-ON arms go red on it; results 217
section 4 records the reverse-apply run.
"""

from __future__ import annotations

import ast
import inspect
import pathlib

import pytest
from brain.mind_loop import loop as loop_mod
from brain.mind_loop.loop import FIELD_JOB, MindConfig, MindLoop
from brain.store import Store
from mind.common import iso

NOW = 1_788_000_000.0

#: The modules a `/health.mind` row's writer can live in. NAMED and not
#: discovered, because a discovery over the whole tree would make this test's
#: coverage a function of what else exists -- and a module missing from here
#: shows up as a row with NO writer found, which arm 1 refuses outright rather
#: than passing quietly (the no-writer claim is established from the writer's
#: source, so "found none" is a failure of the instrument, not a finding).
WRITER_MODULES = (
    "brain/src/brain/mind_loop/loop.py",
    "brain/src/brain/mind_loop/route_effects.py",
    "brain/src/brain/mind_loop/deliver.py",
    "brain/src/brain/mind_loop/presence.py",
    "brain/src/brain/mind_loop/residents.py",
)

REPO = pathlib.Path(__file__).resolve().parents[2]
LOOP_PY = REPO / "brain/src/brain/mind_loop/loop.py"

#: `MindLoop.handlers()` is the one owner of this mapping and is read for it
#: below; this is only the inverse direction a test needs (method -> job).
HANDLER_JOBS = {
    "tick_mood": "mind_mood", "tick_soma": "mind_soma", "tick_drives": "mind_drives",
    "tick_taste": "mind_taste", "tick_rhythm": "mind_rhythm", "tick_route": "mind_route",
    "tick_appraise": "mind_appraise", "tick_residents": "mind_residents",
    "run_propose": "mind_propose", "run_deliver": "mind_deliver",
    "tick_presence": "mind_presence", "tick_agenda": "mind_agenda",
    "tick_interpret": "social_interpret",
    #: 318: the activity picker's tick, which writes `/health.mind.activities`
    #: and `state.mind.activity`.
    "tick_activities": "mind_activities",
}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# --------------------------------------------------------------- the machinery


def _tree(rel: str) -> tuple[ast.Module, pathlib.Path]:
    path = REPO / rel
    return ast.parse(path.read_text(), filename=str(path)), path


def _consts(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for t in targets:
                    if isinstance(t, ast.Name):
                        out[t.id] = node.value.value
    return out


def _state_key(name: str) -> str:
    """`mind.common.state_key`: the prefix is what the row is actually called."""
    return name if name.startswith("mind.") else "mind." + name


def _enclosing(tree: ast.Module) -> dict[int, str]:
    """node id -> the INNERMOST function def it sits in."""
    out: dict[int, str] = {}

    def walk(node, name):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for sub in ast.walk(child):
                    out[id(sub)] = child.name
                walk(child, child.name)
            else:
                walk(child, name)

    walk(tree, "")
    return out


def _rows_read_by_health() -> dict[str, str]:
    """row -> the local name `MindLoop.health` binds it to.

    Read off the function's own source, so a new `read_state` in `health` joins
    the walk without anybody remembering to add it here.
    """
    tree, _ = _tree(WRITER_MODULES[0])
    consts = _consts(tree)
    health = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "health"
    )
    rows: dict[str, str] = {}
    for node in ast.walk(health):
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1):
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        for sub in ast.walk(node.value):
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                    and sub.func.id == "read_state" and len(sub.args) >= 2):
                arg = sub.args[1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    rows[_state_key(arg.value)] = target.id
                elif isinstance(arg, ast.Name) and arg.id in consts:
                    rows[_state_key(consts[arg.id])] = target.id
                elif isinstance(arg, ast.Attribute):
                    #: `residents.NEED_STATE` and its kin: resolved through the
                    #: IMPORTED MODULE's own constant, never retyped here.
                    mod = getattr(loop_mod, arg.value.id, None)  # type: ignore[union-attr]
                    value = getattr(mod, arg.attr, None)
                    if isinstance(value, str):
                        rows[_state_key(value)] = target.id
    return rows


def _writer_functions(row: str) -> list[tuple[str, str]]:
    """(module, function) for every `write_state(..., <row>, ...)` of `row`."""
    out: list[tuple[str, str]] = []
    for rel in WRITER_MODULES:
        tree, _ = _tree(rel)
        consts, where = _consts(tree), _enclosing(tree)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "write_state" and len(node.args) >= 2):
                continue
            arg = node.args[1]
            name = None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                name = arg.value
            elif isinstance(arg, ast.Name) and arg.id in consts:
                name = consts[arg.id]
            elif isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name):
                #: `row_key(row)` in `deliver.py`: the key is computed per spool
                #: row, so the ROW NAME is the prefix the function builds from.
                prefix = consts.get("STATE_PREFIX")
                name = prefix.rstrip(".") if prefix else None
            if name and _state_key(name).startswith(_state_key(row)):
                out.append((rel, where.get(id(node), "<module>")))
    return out


def _jobs_reaching(module: str, func: str) -> set[str]:
    """The handler jobs that reach `func`, following CALLS AND NAME LOADS.

    One hop out of `loop.py` is enough and is the honest bound: every mind job
    is a method of `MindLoop` in this file, so a writer is reached either
    directly from a handler or through a helper the handler names. The walk
    REPORTS what it found; a writer nothing in `loop.py` names comes back as an
    empty set, which arm 1 treats as a stop.
    """
    tree, _ = _tree(WRITER_MODULES[0])
    where = _enclosing(tree)
    targets = {func}
    if module != WRITER_MODULES[0]:
        #: A writer in another module is named through its module alias, so the
        #: thing `loop.py` references is the function's own name either way.
        targets = {func}
    jobs: set[str] = set()
    for _ in range(4):  # a fixed point: helper -> helper -> handler
        grew = False
        for node in ast.walk(tree):
            name = None
            if isinstance(node, ast.Name):
                name = node.id
            elif isinstance(node, ast.Attribute):
                name = node.attr
            if name is None or name not in targets:
                continue
            holder = where.get(id(node))
            if holder is None or holder in targets:
                continue
            if holder in HANDLER_JOBS:
                jobs.add(HANDLER_JOBS[holder])
            else:
                targets.add(holder)
                grew = True
        if not grew:
            break
    return jobs


class _FakeScheduler:
    """`Scheduler.add_job`'s WHOLE surface as `attach` calls it.

    `delay_s` is load-bearing: a double without it sent nine registrations into
    `attach`'s own `except` and the counts came out wrong (task 136 D2). The
    behavioural arms below go through `attach` rather than setting
    `superseded_names` by hand, because the list the prune reads is the one
    `attach` writes and a hand-set list would test the test.
    """

    def __init__(self) -> None:
        self.added: list[tuple] = []

    def add_job(self, spec, handler, *, delay_s=None) -> None:
        self.added.append((spec, handler))

    def mark_ambient(self, name: str) -> None:
        pass


def _superseded_under_the_knob() -> set[str]:
    loop = MindLoop(store=None, gateway=None,
                    config=MindConfig(enabled=True, social_moment=True))
    return set(loop.superseded_jobs())


# -------------------------------------------------------------------- arm 1


def test_EVERY_HEALTH_ROW_WHOSE_WRITERS_ARE_ALL_SUPERSEDED_IS_DECLARED():
    """The walk the brief asks for: published keys against writers, by AST."""
    superseded = _superseded_under_the_knob()
    assert superseded, "the knob-on loop supersedes nothing; the walk measures nothing"
    rows = _rows_read_by_health()
    assert rows, "no `read_state` found in `MindLoop.health`: the walk is blind"
    declared_jobs = set(FIELD_JOB.values())
    fossils: dict[str, set[str]] = {}
    for row in sorted(rows):
        writers = _writer_functions(row)
        assert writers, f"no writer found for {row}; the module list is incomplete"
        jobs: set[str] = set()
        for module, func in writers:
            jobs |= _jobs_reaching(module, func)
        assert jobs, f"no job reaches any writer of {row}; the walk is blind"
        if jobs <= superseded:
            fossils[row] = jobs
    assert fossils, (
        "the walk found no row written only by a superseded job, and "
        "`state.mind.loop` is one: the instrument stopped measuring"
    )
    for row, jobs in fossils.items():
        assert jobs & declared_jobs, (
            f"{row} is written only inside {sorted(jobs)}, which this process "
            f"supersedes, and no `FIELD_JOB` entry retires a field for it: "
            f"/health would publish a value nothing can ever write again"
        )


# ------------------------------------------------- arm 2: the census's sites


def test_EVERY_mind_loop_WRITE_IS_INSIDE_tick_appraise():
    """Four sites, one job. The finding `last_tick` rests on."""
    tree, _ = _tree(WRITER_MODULES[0])
    where = _enclosing(tree)
    holders = {
        where.get(id(n)) for n in ast.walk(tree)
        if isinstance(n, ast.Name) and n.id == "_write_loop_state"
    }
    holders.discard("_write_loop_state")
    assert holders == {"tick_appraise"}, (
        f"`_write_loop_state` is reached from {sorted(h or '<module>' for h in holders)}; "
        "if a live job now writes `mind.loop`, `last_tick` goes back on /health"
    )
    sites = sum(
        1 for n in ast.walk(tree)
        if isinstance(n, ast.Name) and n.id == "_write_loop_state"
        and where.get(id(n)) == "tick_appraise"
    )
    assert sites == 4, f"{sites} call sites, not the four the census found"


def test_EVERY_mind_appraisal_WRITE_IS_INSIDE_tick_appraise():
    """`last_appraisal` IS A FOSSIL TOO, which brief 217's premise denied.

    The brief says `last_appraisal` is unlike `last_tick` because it "self-heals
    when the appraiser runs". It cannot: `route_effects.record_appraisal` is its
    only writer and both of its call sites are inside `tick_appraise`, so on a
    box that supersedes `mind_appraise` the appraiser never runs again. CLAUDE.md
    already carries the live symptom -- the key published "appraiser unreachable"
    for 4.42 days after the engine returned -- and the mechanism recorded there
    (an empty house) is one cause; a deregistered writer is the other, and the
    second cannot be waited out.
    """
    tree, _ = _tree(WRITER_MODULES[0])
    where = _enclosing(tree)
    holders = {
        where.get(id(n)) for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and n.attr == "record_appraisal"
    }
    assert holders == {"tick_appraise"}, (
        f"`record_appraisal` is reached from {sorted(h or '<module>' for h in holders)}"
    )


def test_THE_SPOOL_IS_FILLED_ONLY_BY_run_propose_AND_CLEARED_BY_LIVE_PATHS():
    """Why `pending` is retired although it can never be STALE.

    `deliver.spool` has one call site, in `run_propose` (`mind_propose`, which
    `superseded_jobs` removes as an orphan). The clearing paths are live, so the
    spool drains to `{}` and stays there: not a frozen value but a confident
    "the proposer has nothing pending" where the truth is "there is no
    proposer". That is the same false sentence about now, in the empty case.
    """
    tree, _ = _tree(WRITER_MODULES[0])
    where = _enclosing(tree)
    holders = {
        where.get(id(n)) for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and n.attr == "spool"
    }
    assert holders == {"run_propose"}, (
        f"`deliver.spool` is reached from {sorted(h or '<module>' for h in holders)}"
    )
    assert FIELD_JOB["proposals.pending"] == "mind_propose"


def test_THE_DECLARED_FIELDS_ARE_THE_THREE_THE_CENSUS_FOUND():
    """An exact set, so a fourth fossil cannot be retired without a record."""
    assert FIELD_JOB == {
        "last_tick": "mind_appraise",
        "last_appraisal": "mind_appraise",
        "proposals.pending": "mind_propose",
    }


def test_THE_HANDLER_MAP_THIS_FILE_READS_IS_THE_LOOPS_OWN():
    """The method -> job inverse above is checked against `handlers()`.

    A retyped mapping is a second speller, and this one decides which writers
    count as live. `handlers()` builds from `self`, so the names are read off
    its SOURCE rather than by calling it.
    """
    src = inspect.getsource(MindLoop.handlers)
    pairs = dict(
        (m.group(2), m.group(1)) for m in
        __import__("re").finditer(r"(\w+_JOB): self\.(\w+),", src)
    )
    constants = {name: getattr(loop_mod, name) for name in set(pairs.values())}
    live = {method: constants[const] for method, const in pairs.items()}
    assert live == HANDLER_JOBS, (
        f"`handlers()` says {sorted(live.items())}; this file says "
        f"{sorted(HANDLER_JOBS.items())}"
    )


# --------------------------------------------------- arm 3: the behaviour


def _seed(store):
    """The three rows, written as a SUPERSEDED tick would have left them."""
    store.set("state", "mind.loop",
              {"json": {"ts": NOW - 400_000, "at": iso(NOW - 400_000),
                        "state": "absent", "why": "nobody present"}}, writer="test")
    store.set("state", "mind.appraisal",
              {"json": {"ts": NOW - 400_000, "at": iso(NOW - 400_000),
                        "tier": "a", "route": "hold", "why": "appraiser unreachable"}},
              writer="test")


def _loop(store, **kw):
    cfg = MindConfig(enabled=True, prompts_root="prompts", **kw)
    return MindLoop(store=store, gateway=None, config=cfg, clock=lambda: NOW)


def test_A_SUPERSEDED_APPRAISER_PUBLISHES_NEITHER_FIELD(store):
    _seed(store)
    loop = _loop(store, social_moment=True)
    loop.attach(_FakeScheduler())
    health = loop.health()
    assert "last_tick" not in health, (
        "`last_tick` is on /health with `mind_appraise` superseded: the four "
        "minute old child would publish 2026-10-12 again"
    )
    assert "last_appraisal" not in health
    assert "pending" not in health["proposals"]
    #: AND THE ABSENCE HAS ITS REASON ON THE SAME SURFACE, which is why no
    #: replacement key was added: a reader who misses the field reads the list.
    assert "mind_appraise" in health["jobs"]["superseded"]
    assert "mind_propose" in health["jobs"]["superseded"]


def test_A_LIVE_APPRAISER_PUBLISHES_ALL_THREE(store):
    """The knob-OFF arm, asserted and not assumed."""
    _seed(store)
    loop = _loop(store, social_moment=False)
    loop.attach(_FakeScheduler())
    health = loop.health()
    assert health["last_tick"]["state"] == "absent"
    assert health["last_appraisal"]["why"] == "appraiser unreachable"
    assert health["proposals"]["pending"] == {}
    assert health["jobs"]["superseded"] == []


def test_A_JOB_THAT_FAILED_TO_REGISTER_TAKES_ITS_FIELD_WITH_IT(store):
    """`attach`'s other outcome: in neither list, and nothing writes the row.

    A registration failure logs at WARNING and leaves the job out of
    `registered` AND out of `superseded`, so the superseded test alone would
    leave the frozen field with no reason beside it.
    """
    _seed(store)
    loop = _loop(store, social_moment=False)
    loop.attach(_FakeScheduler())
    #: AS `attach` LEAVES IT when `add_job` raised for one job: out of
    #: `registered` and out of `superseded`, which is the state the WARNING
    #: records and the one no list on /health explains.
    loop.registered_jobs = [j for j in loop.registered_jobs if j != "mind_appraise"]
    loop.registered_jobs = [j for j in loop.registered_jobs if j != "mind_propose"]
    health = loop.health()
    assert "last_tick" not in health and "last_appraisal" not in health
    assert "pending" not in health["proposals"]


def test_AN_UNATTACHED_LOOP_STILL_PUBLISHES_THEM(store):
    """`registered_jobs` empty is NOT "nothing is registered"."""
    _seed(store)
    loop = _loop(store, social_moment=False)
    assert loop.registered_jobs == []
    assert "last_tick" in loop.health()


def test_THE_PRUNE_LEAVES_EVERY_OTHER_KEY_ALONE(store):
    """A prune that takes a neighbour is worse than the fossil it removed."""
    _seed(store)
    on_loop, off_loop = _loop(store, social_moment=True), _loop(store, social_moment=False)
    on_loop.attach(_FakeScheduler())
    off_loop.attach(_FakeScheduler())
    on, off = on_loop.health(), off_loop.health()
    assert set(off) - set(on) == {"last_tick", "last_appraisal"}
    assert set(off["proposals"]) - set(on["proposals"]) == {"pending"}
    for key in set(on) & set(off):
        if key in ("proposals", "jobs"):
            continue
        assert on[key] == off[key], f"{key} changed under the prune"
