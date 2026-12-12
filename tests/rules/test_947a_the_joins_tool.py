"""BRIEF 947a (decision 414): THE JOINS TOOL, a full dry run then an apply.

`tools/catch_up_947a_joins.py`: the dry run (read-only) collapses the twins in
code, offers the judge only the node pairs tied in code (top six both ways,
the tie cosine, the same sign), runs the judge under the bench guard one call
at a time, and makes groups of the `same` edges. The apply joins the twins
and the judged groups less the pairs struck by name; a strike splits a group;
a count that is not `--expect` refuses with nothing written. Stubs only: no
engine, no embedder model, no ssh.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
import threading
import time
from pathlib import Path

import pytest
from brain.store import Store

from mind import taste

ROOT = Path(__file__).resolve().parents[2]
NOW = time.time()
SESSION = "reachy"
C = taste.CONCEPT_PREFIX
ROBOT, ROBOTIC, CALLED = "being called robot", "getting called robotic", "called a robot"
HEAD = re.compile(r"^([AB]): the robot (?:likes|dislikes): (.+)$", re.M)


def tool():
    path = ROOT / "tools/catch_up_947a_joins.py"
    spec = importlib.util.spec_from_file_location("catch_up_947a_joins", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


#: (key, label, sign, its line). The first two are twins.
ROWS = [
    (C + ROBOT, ROBOT, -1, "I really don't like being called robot."),
    (ROBOT, ROBOT, -1, "Being called robot again, no."),
    (ROBOTIC, ROBOTIC, -1, "Getting called robotic, I don't like it."),
    (CALLED, CALLED, -1, "Called a robot, again. I do not like that."),
    ("clanker", "clanker", -1, "Clanker is a word I can do without."),
    ("being called a robot friend", "being called a robot friend", 1,
     "I like being called a robot friend."),
]
VEC = {ROBOT: [1.0, 0.0, 0.0], ROBOTIC: [0.95, 0.31, 0.0], CALLED: [0.9, 0.43, 0.0],
       "clanker": [0.0, 0.0, 1.0], "being called a robot friend": [0.97, 0.0, 0.24]}
#: What the stub judge says of each pair (either order); any other: different.
SAME = {frozenset({ROBOT, ROBOTIC}), frozenset({ROBOTIC, CALLED})}


def embed(labels):
    return [VEC[label] for label in labels]


def seed(path: Path) -> None:
    with Store.open(path) as store:
        state = taste.empty_state()
        for key, label, sign, line in ROWS:
            store.append("turns", {"session_id": SESSION, "role": "user",
                                   "text": f"what about {label}?"}, writer="test")
            ref = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                         "text": line}, writer="test")
            state["targets"][key] = {"label": label, "charge": 0.6 * sign, "conf": 0.6,
                                     "n": 1, "evidence": [ref], "gloss": line}
        taste.save(store, state)


class Gateway:
    """Records every request; `same` for the pairs in `SAME`, citing a row of
    each side. `on_call` runs first (a test's onset)."""

    def __init__(self, on_call=None) -> None:
        self.requests: list = []
        self.on_call = on_call

    async def complete_json(self, req):
        self.requests.append(req)
        if self.on_call is not None:
            await self.on_call()
        text = req.messages[-1]["content"]
        labels = {side: label.strip() for side, label in HEAD.findall(text)}
        same = frozenset(labels.values()) in SAME
        return {"cites": [t for t in ("A1", "B1") if f"[{t}]" in text],
                "reason": f"{'one' if same else 'two'} thing(s): {sorted(labels.values())}",
                "verdict": "same" if same else "different"}


class Guard:
    """`benchguard.Guard`'s face: `check`, `wait_stopped`, `close`, `stop`."""

    def __init__(self) -> None:
        self.stopped = None
        self.event = threading.Event()
        self.closed = False

    def stop(self, why: str) -> None:
        self.stopped = why
        self.event.set()

    def check(self) -> None:
        if self.stopped is not None:
            raise SystemExit(self.stopped)

    def wait_stopped(self, timeout: float) -> bool:
        return self.event.wait(timeout)

    def close(self) -> None:
        self.closed = True
        self.event.set()


def dry(db: Path, gw: Gateway, guard: Guard | None = None) -> dict:
    guard = guard or Guard()
    with Store.open_read_only(db) as store:
        return asyncio.run(tool().dry_run(store, gw, embed=embed, guard_factory=lambda: guard,
                                          session_id=SESSION))


def state_of(db: Path) -> str:
    with Store.open(db) as store:
        return json.dumps(taste.load(store)["targets"], sort_keys=True)


def joined_rows(db: Path) -> list[dict]:
    with Store.open(db) as store:
        return [r["json"] for r in store.query("ledger", where={"source": "taste"})
                if r["json"].get("event") == "joined"]


# ---------------------------------------------------------------- dry run

def test_the_dry_run_collapses_twins_judges_only_tied_pairs_and_writes_nothing(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    before = state_of(db)
    gw = Gateway()
    got = dry(db, gw)
    assert state_of(db) == before and joined_rows(db) == []
    #: the twins, by code
    assert [g["fold"] for g in got["twins"]] == [ROBOT]
    #: three node pairs tied with one sign; clanker untied, the friend apart by sign
    asked = sorted(sorted(m for m in HEAD.findall(r.messages[-1]["content"]))
                   for r in gw.requests)
    assert len(gw.requests) == 3, asked
    assert all("clanker" not in r.messages[-1]["content"] for r in gw.requests)
    assert all("robot friend" not in r.messages[-1]["content"] for r in gw.requests)
    assert got["totals"]["sign_apart"] == 3
    assert all(r.tags["session"] != "reachy" and r.tier == "a" for r in gw.requests)
    #: one judged group of three nodes, two edges with reasons, four rows
    (group,) = got["groups"]
    assert sorted(m["label"] for m in group["members"]) == sorted([ROBOT, ROBOTIC, CALLED])
    assert len(group["edges"]) == 2 and all(e["reason"] for e in group["edges"])
    assert got["totals"]["twin_joins"] == 1 and got["totals"]["joins"] == 3
    md = tool().render_md(got)
    assert ROBOTIC in md and "clanker" not in md.split("## Twins")[0]


def test_the_guard_s_stop_cancels_the_call_in_flight_and_nothing_more_is_asked(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    guard = Guard()

    async def onset():
        guard.stop("stopped at his onset")
        await asyncio.Event().wait()        # held until the guard's watch cancels it

    gw = Gateway(on_call=onset)
    with pytest.raises(SystemExit, match="onset"):
        dry(db, gw, guard)
    assert len(gw.requests) == 1 and guard.closed


def test_a_refused_start_asks_nothing(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    gw = Gateway()

    def refused():
        raise SystemExit("REFUSED: his last voice turn is 12 s old")

    with Store.open_read_only(db) as store, pytest.raises(SystemExit, match="REFUSED"):
        asyncio.run(tool().dry_run(store, gw, embed=embed, guard_factory=refused,
                                   session_id=SESSION))
    assert gw.requests == []


# ------------------------------------------------------------------ apply

def _dry_file(tmp_path: Path, db: Path) -> dict:
    return dry(db, Gateway())


def test_the_apply_joins_twins_and_the_judged_group_into_one_survivor(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    plan = _dry_file(tmp_path, db)
    got = tool().apply(str(db), dry=plan, strikes_text="", expect=3, now=NOW,
                       active=lambda: "inactive")
    assert got["pointers_held"] == 3
    with Store.open(db) as store:
        targets = taste.load(store)["targets"]
    into = {k: r.get("joined_into") for k, r in targets.items()}
    assert into[C + ROBOT] is None                  # the survivor: the earliest row
    assert into[ROBOT] == into[ROBOTIC] == into[CALLED] == C + ROBOT
    whys = {r["key"]: r["why"] for r in joined_rows(db)}
    assert whys[ROBOT].startswith("twin collapse")
    assert whys[ROBOTIC].startswith("judged the same thing")


def test_a_strike_splits_a_group_and_joins_only_what_stays_connected(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    plan = _dry_file(tmp_path, db)
    strikes = f"# struck by Ryan\n{CALLED.upper()} / {ROBOTIC}\n"
    got = tool().apply(str(db), dry=plan, strikes_text=strikes, expect=2, now=NOW,
                       active=lambda: "inactive")
    assert got["struck"] == [{"a": ROBOTIC, "b": CALLED}] or \
        got["struck"] == [{"a": CALLED, "b": ROBOTIC}]
    with Store.open(db) as store:
        targets = taste.load(store)["targets"]
    assert targets[ROBOTIC].get("joined_into") == C + ROBOT
    assert "joined_into" not in targets[CALLED]     # split off by the strike


@pytest.mark.parametrize(("strikes", "expect", "active", "word"), [
    ("", 2, "inactive", "joins 3"),
    ("", None, "inactive", "--expect"),
    ("", 3, "active", "brain"),
    ("clanker / rain\n", 3, "inactive", "no judged edge"),
    ("a line with no pair\n", 3, "inactive", "names no pair")])
def test_the_apply_refuses_and_writes_nothing(tmp_path, strikes, expect, active, word):
    db = tmp_path / "s.db"
    seed(db)
    plan = _dry_file(tmp_path, db)
    before = state_of(db)
    with pytest.raises(SystemExit, match=word):
        tool().apply(str(db), dry=plan, strikes_text=strikes, expect=expect, now=NOW,
                     active=lambda: active)
    assert state_of(db) == before and joined_rows(db) == []


def test_an_applied_join_is_undone_exactly(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    before = json.loads(state_of(db))
    tool().apply(str(db), dry=_dry_file(tmp_path, db), strikes_text="", expect=3, now=NOW,
                 active=lambda: "inactive")
    from mind import taste_join

    with Store.open(db) as store:
        for key in (ROBOT, ROBOTIC, CALLED):
            taste_join.unjoin(store, key, now=NOW)
    assert json.loads(state_of(db)) == before
