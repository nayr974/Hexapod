"""248: the census tool reads what every task repeats, and prints nothing else.

**EVERY FIXTURE ROW IS WRITTEN BY THE WRITER** -- `Store.append(...)`, the
same call the brain makes -- so the column set, the `ts` format and the
schema's own CHECK constraints are the writer's and not this file's. A
fixture that hand-builds a row can pass against a shape the brain never
writes, which is the fault the convention in `tests/test_quiet_gate.py:1905`
exists to prevent and the one 281 avoided by calling `people.new_record`.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import census  # noqa: E402
import quiet_gate as qg  # noqa: E402
import window_cost as wc  # noqa: E402
from brain.store.store import Store  # noqa: E402


#: ---- THE WINDOW IS DERIVED FROM THE CLOCK THE FIXTURE WRITES IN.
#:
#: **THESE WERE LITERALS AND `make test-clock` WALKED PAST THEM** (found by gx10-1's
#: gates282, 2026-10-25: four CALENDAR FINDINGS identical at +30, +180 and +400 days,
#: `tests/test_census.py:181 ValueError: substring not found`). `Store.append` stamps
#: `ts` from the clock the suite runs under, so a shifted run seeded rows in 2027 and
#: asked for them inside a window spelled 2026-10-01..2026-11-01. Nothing matched, the
#: subcommands printed no buckets, and `out.index("$.event")` raised -- a calendar
#: fault reading as a parse error.
#:
#: 248's receipt was LIGHT and LIGHT does not run test-clock, so this file shipped a
#: clock seam no gate on this box had ever walked. That is the rule's own words:
#: test-clock runs only in FULL, so a `tests/` fix to a clock seam is proven by
#: `make test-clock` in the worktree and the LIGHT receipt is protocol only.
#:
#: THE CURE IS THAT NO STAMP HERE IS WRITTEN DOWN. The fixture stamps `now` in the
#: subject's own domain, and the window is read back FROM THE SEEDED ROWS, so the two
#: cannot disagree whatever the plugin does to the clock.
def _now():
    """The clock the store writes in -- shifted with the suite, never a literal."""
    return dt.datetime.now(dt.UTC)


def _window_for(store: pathlib.Path) -> tuple[str, str]:
    """Bounds that bracket the rows this store actually holds.

    Derived from the SEEDED ROW rather than from `now`, because the row is what the
    query has to find: a window computed independently could drift past it on a slow
    run or a boundary second. A store with no rows at all gets a window around now,
    which is the only honest answer when there is nothing to bracket.
    """
    import sqlite3
    stamps = []
    try:
        with sqlite3.connect(f"file:{store}?mode=ro", uri=True) as conn:
            for table in ("turns", "ledger"):
                try:
                    lo, hi = conn.execute(
                        f"select min(ts), max(ts) from {table}").fetchone()
                except sqlite3.Error:
                    continue
                stamps += [s for s in (lo, hi) if s]
    except sqlite3.Error:
        #: A STORE THAT IS NOT THERE IS A CALLER, NOT A FAULT: the refusal arm points
        #: this at a missing path on purpose, and must still be handed a window so the
        #: tool refuses for its OWN reason rather than for a usage error here.
        pass
    if not stamps:
        here = _now()
        return ((here - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S"),
                (here + dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S"))
    #: A DAY EITHER SIDE of the real extremes: wide enough that no boundary second can
    #: drop a row (the trailing-`Z` trap this tool's own `bounds()` exists for), narrow
    #: enough that the window is still about these rows.
    lo = dt.datetime.fromisoformat(min(stamps).rstrip("Z")) - dt.timedelta(days=1)
    hi = dt.datetime.fromisoformat(max(stamps).rstrip("Z")) + dt.timedelta(days=1)
    return lo.strftime("%Y-%m-%dT%H:%M:%S"), hi.strftime("%Y-%m-%dT%H:%M:%S")


def run(store: pathlib.Path, sub: str, *extra: str) -> str:
    """The tool as a SUBPROCESS, through its own argv.

    Driven through the entry point because that is how it is used and
    because a tool that passes when imported and dies at its own argv is the
    `check_live.py` fault (`tests/test_record_check.py`'s own reason).
    """
    start, end = _window_for(store)
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "census.py"), "--store", str(store),
         "--start", start, "--end", end, sub, *extra],
        capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


@pytest.fixture
def empty(tmp_path):
    path = tmp_path / "empty-store.sqlite3"
    with Store.open(path):
        pass
    return path


@pytest.fixture
def seeded(tmp_path):
    """One turn per DECLARED source, plus NULL; a gate row; a presence pair."""
    path = tmp_path / "seeded-store.sqlite3"
    stamp = _now().isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with Store.open(path) as store:
        for seq, source in enumerate(qg.TURN_SOURCES, start=1):
            store.append("turns", {"session_id": "census-fixture", "role": "user",
                                   "turn_seq": seq, "source": source},
                         writer="test-census")
        #: THE NULL SOURCE IS A DECLARED STATE, not an omission: the CHECK
        #: admits it (`source IS NULL OR ...`) and 442 historical rows hold
        #: it. Seven values, EIGHT states.
        store.append("turns", {"session_id": "census-fixture", "role": "user",
                               "turn_seq": 99, "source": None},
                     writer="test-census")
        store.append("ledger", {"source": "gateway", "json": {
            "kind": "gate", "gate": "admit", "admit": True,
            "reason": "fixture", "modes": {"enforce": True}, "ts": stamp}},
            writer="test-census")
        store.append("ledger", {"source": "perception", "json": {
            "event": "person.enter", "rung": 2, "who": "id:Fixture"}},
            writer="test-census")
        store.append("ledger", {"source": "perception", "json": {
            "event": "person.leave", "rung": 2, "who": "id:Fixture"}},
            writer="test-census")
        #: A row with NO `$.event` at all, so the NULL bucket has a member and
        #: `json_type` has an absent case to tell from a JSON null.
        store.append("ledger", {"source": "perception", "json": {"note": "no event key"}},
                     writer="test-census")
    return path


# ------------------------------------------------- the classifier is CALLED


def test_EVERY_SOURCE_THE_SCHEMA_DECLARES_IS_CLASSIFIED_BY_THE_GATE():
    """**THE BRIEF'S "three the ruled classification does not name" DOES NOT
    REPRODUCE** (248 step 0, 2026-10-25). Task 163 named `presence`,
    `iv_proposal` and `iv_proposal_deliver` in `ROBOT_SOURCES` on
    2026-10-14, eight days before the brief was written; the schema CHECK
    and `TURN_SOURCES` agree exactly at seven values today.

    So the arm asserts the property that still has teeth: EVERY declared
    source lands in a bucket. A migration that appends one makes this red,
    which is `quiet_gate`'s own designed failure and the reason its slices
    are slices.
    """
    for source in qg.TURN_SOURCES:
        assert qg.source_bucket(source) != qg.UNCLASSIFIED_BUCKET, source
    assert qg.source_bucket(None) == qg.UNLABELLED_BUCKET


def test_HIS_CHANNELS_ARE_SPELLED_THREE_TIMES_AND_THIS_PINS_THEM_EQUAL():
    """**A NAME THREE COMPONENTS SPELL IS SPELLED THREE WAYS.**
    `("voice", "web")` is spelled independently at
    `brain/src/brain/row_keys.py` (`HIS_TURN_SOURCES`), at
    `tools/quiet_gate.py` (`RYAN_SOURCES`, a slice) and at
    `tools/window_cost.py` (`HIS_SOURCES`, a bare literal) -- while
    `quiet_gate`'s own comment says "there is no second copy anywhere".

    248 does not repair it: two of the three are outside this brief's named
    files. It pins them, so the next divergence is loud rather than silent,
    and results 248 records the duplication for whoever owns the repair.
    """
    from brain.row_keys import HIS_TURN_SOURCES

    assert tuple(qg.RYAN_SOURCES) == tuple(wc.HIS_SOURCES) == tuple(HIS_TURN_SOURCES)


def test_THE_WINDOW_COST_SUBCOMMAND_DELEGATES_AND_DOES_NOT_RESPELL():
    """193 step 7 is landed as `tools/window_cost.py`; the brief asked for it
    "as landed", so the subcommand CALLS it. Re-typing its SQL here would be
    the fault 248 exists to end, committed by 248 itself. Pinned at the
    source: this file's text must not contain a second copy of the query.
    """
    text = (REPO / "tools" / "census.py").read_text()
    assert "wc.read(" in text
    #: window_cost's own SQL selects from `runs` for its ERROR count; census
    #: must hold no such query of its own.
    assert "from runs" not in text.lower()


# ------------------------------------------------------- each read, non-zero


@pytest.mark.parametrize("sub", ["turns", "gates", "presence", "nightly", "events"])
def test_EVERY_SUBCOMMAND_IS_ZERO_ON_AN_EMPTY_STORE(empty, sub):
    """Zero rows and NO crash. An empty store is the state every box starts
    in, and a census that raises on one cannot be the tool a brief points a
    reader at."""
    out = run(empty, sub)
    assert "(no rows)" in out, out


def test_TURNS_COUNTS_EVERY_DECLARED_SOURCE_AND_NAMES_THE_NULL(seeded):
    out = run(seeded, "turns")
    for source in qg.TURN_SOURCES:
        assert source in out, (source, out)
    assert "NULL" in out
    #: The BUCKET is on the row beside the source, from the classifier.
    assert qg.source_bucket("voice") in out
    assert qg.source_bucket("overheard") in out
    assert qg.source_bucket("social") in out
    assert "UNCLASSIFIED" not in out, out
    assert "denominator" in out and "control" in out


def test_GATES_PRINTS_ITS_KEY_LIST_BEFORE_ITS_COUNTS(seeded):
    out = run(seeded, "gates")
    keys = out.index("keys present")
    assert keys < out.index("gate "), out
    assert "modes" in out and "json_type($.modes)" in out


def test_PRESENCE_COUNTS_BOTH_EVENTS_WITH_THE_RUNGS_TYPE(seeded):
    out = run(seeded, "presence")
    assert "person.enter" in out and "person.leave" in out
    assert "json_type($.rung)" in out


def test_EVENTS_PRINTS_THE_NULL_BUCKET_FIRST(seeded):
    """An absent `$.event` and a JSON null are two rows, not one, and the
    bucket that is easiest to forget prints where it cannot be missed."""
    out = run(seeded, "events", "--source", "perception")
    body = out[out.index("$.event"):]
    assert "(NULL or absent)" in body
    assert body.index("(NULL or absent)") < body.index("person.enter"), body


def test_EVERY_FIGURE_CARRIES_ITS_QUERY(seeded):
    """A count with no query is a number a reader must trust. Every
    subcommand prints the SQL it ran."""
    for sub in ("turns", "gates", "presence", "nightly", "events"):
        out = run(seeded, sub)
        assert "query:" in out, (sub, out)
        assert "denominator" in out, (sub, out)


# --------------------------------------------- it prints no text-bearing value


def test_NO_SUBCOMMAND_PRINTS_A_TEXT_BEARING_VALUE(tmp_path):
    """**THE MUTANT TEST.** A store is seeded with a transcript, a
    `turn_cut.partial`, a `tts_trace` clause list and a `curiosity.` state
    key, each carrying a sentinel that appears nowhere else. If any
    subcommand ever selects a `json` column whole, or a `text` column, or a
    `state` key rather than its prefix, the sentinel reaches stdout and this
    arm reds.

    There is no redaction helper in the tree to lean on (looked for,
    2026-10-25: none exists), so the discipline is selection BY NAME at
    every call site -- and a discipline with no test is a preference.
    """
    sentinel = "SENTINELWORDZZZ"
    path = tmp_path / "textful-store.sqlite3"
    with Store.open(path) as store:
        store.append("turns", {"session_id": "census-fixture", "role": "user",
                               "turn_seq": 1, "source": "voice",
                               "text": f"he said {sentinel}"},
                     writer="test-census")
        store.append("ledger", {"source": "gateway", "json": {
            "kind": "gate", "gate": "admit", "admit": True, "reason": "fixture",
            "turn_cut": {"partial": f"{sentinel} partial"}}},
            writer="test-census")
        store.append("ledger", {"source": "gateway", "json": {
            "kind": "tts_trace", "clauses": [f"{sentinel} clause"]}},
            writer="test-census")
        store.set("state", f"curiosity.{sentinel.lower()}",
                  {"json": {"note": sentinel}}, writer="test-census")
    for sub in ("turns", "gates", "presence", "nightly", "events"):
        out = run(path, sub)
        assert sentinel not in out, (sub, out)
        assert sentinel.lower() not in out, (sub, out)


def test_THE_TEXT_BEARING_LIST_IS_THE_ONE_CLAUDE_MD_NAMES():
    """The list has one home so a reader of either can find the other."""
    assert census.TEXT_BEARING == ("turn_cut.partial", "tts_trace.$.clauses")
    assert census.STATE_CONTENT_PREFIX == "curiosity."


def test_THE_BOUNDS_STRIP_A_TRAILING_Z_because_dot_sorts_below_Z():
    """`ts` is ISO with a `T` and no zone suffix, so a bound written `...Z`
    drops every row in its own boundary second: `.` sorts below `Z`. The
    same rule `window_cost.py` states; this is the second place it has to
    hold, which is why it is a named function rather than two rstrips.
    """
    assert census.bounds("2026-10-01T00:00:00Z", "2026-11-01T00:00:00Z") == (
        "2026-10-01T00:00:00", "2026-11-01T00:00:00")
    assert "2026-10-25T10:00:00.123" < "2026-10-25T10:00:00Z"


def test_THE_STORE_IS_READ_ONLY_AND_A_MISSING_ONE_IS_NOT_CREATED(tmp_path):
    """`?mode=ro` by URI: a census that creates the file it is looking for is
    the whole fault on a box whose rule is that the file must not exist.
    gx10-2 has no `hexapod.db` and must never have one.
    """
    missing = tmp_path / "not-here.sqlite3"
    start, end = _window_for(missing)
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "census.py"), "--store", str(missing),
         "--start", start, "--end", end, "turns"],
        capture_output=True, text=True, cwd=REPO)
    assert out.returncode != 0
    assert "no store at" in (out.stdout + out.stderr)
    assert not missing.exists(), "the census created the store it was pointed at"


# ------------------------------------------- 308: the control bound is a bound


def _straddle(store: pathlib.Path) -> tuple[str, str, str]:
    """Re-stamp the seeded rows to straddle a 7-day control boundary.

    **THE ROWS ARE THE WRITER'S AND ONLY `ts` IS MOVED, DELIBERATELY.** The
    convention in this file is that every fixture row is written by
    `Store.append`, so the column set and the CHECK constraints are the
    brain's; but `ts` is the one column the writer takes from the clock, and
    `ts` is this arm's whole subject. A 14-day spread cannot be produced by
    calling the writer sixty times in one test run, so the rows are the
    writer's and the stamps are moved afterwards, one UPDATE per row.

    **THE DAY COMES FROM A SEEDED ROW AND THE TIME OF DAY IS FIXED AT
    21:41:03.** A literal date here would be a fuse; a clock-derived time of
    day would be one too, in the other direction -- the widening this arm has
    to see is EXACTLY the time of day of the control bound, so a run that
    happened to start at midnight would reproduce nothing and go green over
    the defect. 21:41:03 is the anchor of the one run in the record
    (`bench/248/turns.txt`).
    """
    import sqlite3
    conn = sqlite3.connect(store)
    day = conn.execute("select substr(max(ts), 1, 10) from turns").fetchone()[0]
    end = dt.datetime.fromisoformat(f"{day}T21:41:03")
    ids = [r[0] for r in conn.execute("select id from turns order by id")]
    #: ONE EVERY SIX HOURS, so the density either side of the boundary is equal
    #: and any difference between the control and the window is the BOUND.
    at = end - dt.timedelta(hours=6 * (len(ids) - 1))
    for row_id in ids:
        conn.execute("update turns set ts = ? where id = ?",
                     (at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), row_id))
        at += dt.timedelta(hours=6)
    conn.commit()
    conn.close()
    lo = end - dt.timedelta(days=7)
    return (lo - dt.timedelta(days=7)).isoformat(), lo.isoformat(), end.isoformat()


@pytest.fixture
def straddling(tmp_path):
    path = tmp_path / "straddle-store.sqlite3"
    with Store.open(path) as store:
        for seq in range(1, 61):
            store.append("turns", {"session_id": "census-308", "role": "user",
                                   "turn_seq": seq, "source": "voice"},
                         writer="test-census")
    return path, _straddle(path)


def test_THE_CONTROL_IS_THE_EQUAL_INTERVAL_AND_THE_PRE_FIX_BOUND_IS_NOT(straddling):
    """**308's DEFECT, REPRODUCED IN MINIATURE AND THEN FIXED.**

    `datetime(?, ? || ' days')` returns a SPACE-separated stamp and `' '`
    (0x20) sorts below `'T'` (0x54), so against this column's ISO `T` stamps
    the control bound admitted every row from the START of that day: on the
    one run in the record the "preceding equal interval" spanned 7 d 21 h
    41 m 03 s and printed 942 where the equal 7 days held 812, +16.0%.

    The rows here are at an equal density either side of the boundary, so the
    control MUST equal the window -- and the pre-fix bound, run below on the
    same rows, must not. A fix whose test never drives the broken branch pins
    nothing.
    """
    import sqlite3
    store, (_before, lo, hi) = straddling
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "census.py"), "--store", str(store),
         "--start", lo, "--end", hi, "turns"],
        capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stdout + out.stderr
    control = int(out.stdout.split("preceding equal interval:")[1].split()[0])

    conn = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    rows = lambda a, b: conn.execute(  # noqa: E731
        "select count(*) from turns where role='user' and ts >= ? and ts < ?",
        (a, b)).fetchone()[0]
    span = conn.execute("select julianday(?) - julianday(?)", (hi, lo)).fetchone()[0]
    fixed = wc.control_bound(conn, lo, span)
    stale = conn.execute("select datetime(?, ? || ' days')",
                         (lo, f"-{span}")).fetchone()[0]

    assert control == rows(lo, hi), (control, rows(lo, hi))
    assert control == rows(fixed, lo)
    #: SEEN TO FAIL ON THE PRE-FIX BOUND, on these very rows.
    assert rows(stale, lo) > control, (stale, rows(stale, lo), control)
    assert " " in stale and "T" not in stale[10:11]


def test_THE_CONTROL_PRINTS_ITS_TWO_BOUNDS_AS_ISO_BESIDE_ITS_COUNT(straddling):
    """308 step 2. The count alone read as seven days for a month because
    nothing in the output said which interval produced it."""
    store, (_before, lo, hi) = straddling
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "census.py"), "--store", str(store),
         "--start", lo, "--end", hi, "turns"],
        capture_output=True, text=True, cwd=REPO).stdout
    line = [ln for ln in out.splitlines() if "control interval" in ln]
    assert len(line) == 1, out
    assert f", {lo})" in line[0], line
    assert "T" in line[0].split("[")[1].split(",")[0], line
    assert "span 7.000000 d" in line[0], line


def test_THE_CHECK_PROVES_THE_BOUND_WITH_NO_STORE_AT_ALL():
    """`--check` is runnable on gx10-2, which has no `hexapod.db` and must
    never have one: until 308 the defect could only have been found on the
    box with the store, and was."""
    got = subprocess.run(
        [sys.executable, str(REPO / "tools" / "census.py"), "--check"],
        capture_output=True, text=True, cwd=REPO)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "OK: the control equals the window" in got.stdout
    assert "control (pre-fix)" in got.stdout
    assert "the pre-fix control overstates by 4 rows, 14.3%" in got.stdout


def test_A_SPACE_SEPARATED_BOUND_IS_REFUSED_NOT_RETURNED(monkeypatch):
    """**THE SEPARATOR REGRESSION ARM.** Naming a fault family does not
    inoculate; only an assertion at the site does. Edit the spelling back to
    `datetime()` and the tool refuses here instead of quietly widening every
    control drawn through it."""
    import sqlite3
    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr(wc, "CONTROL_BOUND_SQL", "datetime(?, ? || ' days')")
    with pytest.raises(SystemExit) as caught:
        wc.control_bound(conn, "2026-10-22T21:41:03", 7.0)
    assert "not an ISO T stamp" in str(caught.value)
    assert "2026-10-15 21:41:03" in str(caught.value)


def test_NEITHER_TOOL_BUILDS_A_BOUND_WITH_A_BARE_datetime():
    """The walk, pinned. `datetime(` as a SQL date function appears in neither
    tool: `census.py` holds no bound of its own at all (it calls
    `window_cost.control_bound`, so the spelling has ONE owner both import),
    and `window_cost.py`'s only occurrences are the refusal's own message and
    the arm that drives the broken spelling on purpose."""
    import ast

    #: **BY AST, NOT BY TEXT.** Both files DISCUSS the broken spelling at
    #: length and `window_cost.py` executes it once on purpose, in the arm
    #: that has to see it fail; a text grep would red on the prose and teach
    #: the next reader to delete the explanation. This reads the SQL.
    def sql_literals(node):
        return [n.value for n in ast.walk(node)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and "select" in n.value.lower()]

    census_text = (REPO / "tools" / "census.py").read_text()
    tree = ast.parse(census_text)
    inside = [f for f in tree.body
              if isinstance(f, ast.FunctionDef) and f.name == "check"]
    assert len(inside) == 1, "census.check() is the one place the old bound runs"
    reading = [sql for f in tree.body if f not in inside for sql in sql_literals(f)]
    for sql in reading:
        assert "datetime(" not in sql, sql
    #: AND EXACTLY ONE INSIDE `check()`, which is the arm that drives the
    #: broken spelling so its overstatement can be printed beside the fixed
    #: count. A pin that forbade it everywhere would delete the proof.
    stale = [s for s in sql_literals(inside[0]) if "datetime(" in s]
    assert stale == ["select datetime(?, ? || ' days')"], stale
    assert "wc.control_bound(" in census_text
    assert census.wc.CONTROL_BOUND_SQL.startswith("strftime('%Y-%m-%dT")
    #: AND NOT A TRAILING `Z`: this column's stamps carry a fraction, so a `Z`
    #: bound drops its own boundary second -- the trap `bounds()` exists for.
    assert "Z'" not in census.wc.CONTROL_BOUND_SQL
    assert not ("2026-10-15T21:41:03.123Z" >= "2026-10-15T21:41:03Z")


def test_WINDOW_COST_COUNTS_A_SPECULATIVE_START_APART_FROM_TIER_ERRORS(tmp_path):
    """683: a non-adopted speculation's cancelled row carries an error. Through
    census's own argv, a window with one real tier-a error and one speculative
    cancelled row reads 1 error and 1 speculative start (pre-fix: 2 errors)."""
    import json
    path = tmp_path / "speculative-store.sqlite3"
    with Store.open(path) as store:
        store.append("ledger", {"source": wc.GATEWAY_SOURCE, "json": json.dumps(
            {"tier": "a", "method": "chat", "error": "TierUnavailable"})},
            writer=wc.GATEWAY_SOURCE)
        store.append("ledger", {"source": wc.GATEWAY_SOURCE, "json": json.dumps(
            {"tier": "a", "method": "chat", "error": "CancelledError",
             "speculative": True,
             "speculation": {"spec_id": "s-1", "outcome": "not_adopted",
                             "cause": "superseded"}})},
            writer=wc.GATEWAY_SOURCE)
    out = run(path, "window-cost")
    assert "1 model_gateway error(s) by tier (a 1)" in out, out
    assert "window: 1 speculative start(s) not adopted (not errors)" in out, out
