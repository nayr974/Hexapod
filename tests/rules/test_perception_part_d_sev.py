"""Task 106 Part D: the per-describe row, the bounded series, the
reconciliation, the runtime pause, and what `sev_dropped`'s zero means.

WHAT EACH TEST IS FOR, AND THE FINDING IT GUARDS. Results 106 measured a
21.7 h epoch (perception up 2026-09-24T08:24:30Z, no restart) and the five
numbers below are the ones this part exists to make readable:

  5,463 describes, **3,925 of them (71.8 %) `filtered_non_event`**, and a
  filtered describe wrote NO ROW -- so the gateway ledger under-reports SEV's
  Tier A calls **4.14x** and this engine's total Tier A call count **7.50x**.
  Everything downstream of that is a floor: A.2's +1,230 ms cost of a turn
  landing inside a describe is measured against a control that means "no
  *event* describe within +-10 s", and three quarters of the engine's
  describe time sits inside that control.

  `FILTER_NON_EVENT` is returned from TWO conditions and labelled once, so
  the 71.8 % cannot say whether the fix is the PROMPT (a reply that never
  carried an EVENT line) or the TRIGGER (a model that looked and said
  nothing changed).

  `SevCounters.call_ms` was a plain `list[float]`, appended once per describe
  and never read or trimmed -- the only unbounded series in a dataclass whose
  every other series is a bounded `deque`.

  `described == events + filtered + filtered_non_event`, which is not what
  those three names say to a reader.

  `PERCEPTION_SEV` exists and is a START-TIME switch, so quieting SEV for a
  bench costs a perception restart -- which resets every SEV counter, the
  instrument the bench window is measured with.

EVERY ASSERTION HERE WAS DRIVEN MUST-FAIL FIRST (CLAUDE.md: "a check is seen
to fail before it is trusted"), and the receipts are in
`docs/results/106-sev-describe-cost-and-visibility.md` Part D. The
must-fail-by-construction ones are in the file as tests of their own, named
`*_seen_to_fail`: they restore the pre-fix behaviour in a local copy and
assert the assertion would have passed over it, which is the only kind of
receipt that survives into the next reader's hands.

NO OVERLAY, AND THIS PARAGRAPH IS HERE BECAUSE THE CLAIM WAS ONCE FALSE.
Every test in this file runs under plain `make test`, with no `cv2` on the
path at all. `cv2` is the deployed unit's `uv run --with` overlay and is
deliberately absent from this workspace's venv (CLAUDE.md forbids
`uv sync --all-extras` on a box serving the brain), so a test that reaches it
is a test that only `make test-overlay` runs -- and for the `*_seen_to_fail`
receipts below, a skipped test is a receipt nobody takes.

Two functions on the live paths need the overlay and both are replaced at the
module, with the real objects they return: `build_clip` in `_describe` (the
worker's mux) and `score_sequence` in `_gate` (the tick's gate, which calls
`motion_and_shift`, which does `import cv2` for `phaseCorrelate`). Everything
between them is the production path.

The first version of this file said "nothing here calls `cv2`" and two tests
did -- they reached `score_sequence` through `SevStage.__call__` and passed
only because the runner that drove them had opencv on `PYTHONPATH` out of the
uv cache. They were green in a worktree and red in the live tree, and the
sentence claiming otherwise was in this docstring the whole time. The repair
made them stronger rather than weaker: `_gate` yields its own call log, so a
paused arm now asserts the gate function is **never called**, which is what
"checked before the gate" actually means, instead of inferring it from a
counter that did not move.
"""

from __future__ import annotations

import contextlib
import json
import pathlib
import shutil

import perception.sev as sev_module
import pytest
from perception.row_keys import (
    SEV_CALL,
    SEV_DROPPED,
    SEV_EVENT,
    SEV_NON_EVENT_NO_LINE,
    SEV_NON_EVENT_SAID_NONE,
    SEV_PAUSED,
    SEV_RESUMED,
)
from perception.sev import (
    CALL_MS_MAX,
    DROP_ABORTED,
    DROP_CALL_FAILED,
    DROP_HELD,
    DROP_REASONS,
    DROPPED_ROW_REASONS,
    FILTER_CAMERA,
    FILTER_NON_EVENT,
    NON_EVENT_NO_LINE,
    NON_EVENT_REASONS,
    NON_EVENT_SAID_NONE,
    PAUSE_ABSENT,
    PAUSE_EXPIRED,
    PAUSE_MAX_S,
    PAUSE_PATH_ENV,
    PAUSE_PAUSED,
    PAUSE_SCHEMA,
    PAUSE_UNPARSEABLE,
    PAUSE_VERSION,
    RESULT_CLASSES,
    RESULT_EVENT,
    Clip,
    MotionScore,
    PauseReader,
    SevCounters,
    SevStage,
    default_pause_path,
    filter_event,
    set_pause,
)

# The three replies the whole part turns on. The EVENT line is what
# `filter_event` reads; the DOING line is only here so the reply is the shape
# the model really answers in.
REPLY_EVENT = "DOING: sitting at a desk\nEVENT: stands up\nSIGNIFICANCE: 0.9"
REPLY_SAID_NONE = "DOING: sitting at a desk\nEVENT: NONE\nSIGNIFICANCE: 0.1"
REPLY_NO_LINE = "DOING: sitting at a desk\nSIGNIFICANCE: 0.1"
#: The `prose` rung: `parse_reply` leaves `event=None` on it BY CONSTRUCTION,
#: which is why `form` reads `lines` on 6,240 of 6,240 `sev_event` rows
#: all-time and a reply that drifted out of the shape is invisible today.
REPLY_PROSE = "A man is sitting at a desk, typing."


class _Store:
    def __init__(self) -> None:
        self.appended: list[dict] = []

    def append(self, row, writer=None):  # noqa: ANN001, ARG002
        self.appended.append(row)

    def rows(self, event: str) -> list[dict]:
        return [r for r in self.appended if r.get("event") == event]


class _Client:
    """The engine, scripted, returning THREE values. `calls` is the
    assertion for the pause: a paused stage must never reach it."""

    def __init__(self, text: str = REPLY_EVENT, finish_reason: str = "stop",
                 tuple_len: int = 3) -> None:
        self.text = text
        self.finish_reason = finish_reason
        self.tuple_len = tuple_len
        self.calls: list[list[dict]] = []

    def complete(self, messages, *, on_sent=None):  # noqa: ANN001
        self.calls.append(messages)
        if on_sent is not None:
            on_sent()
        usage = {"prompt_tokens": 2296, "completion_tokens": 30}
        if self.tuple_len == 2:
            return self.text, usage
        return self.text, usage, self.finish_reason

    def describe(self):
        return {"url": "http://127.0.0.1:18300", "model": "test"}


class _Faces:
    def __init__(self) -> None:
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


@pytest.fixture(autouse=True)
def _keyframes_never_default(monkeypatch, tmp_path):
    """THE TRIPWIRE: no test in this file may reach `default_keyframe_dir()`.

    `_stage` passing `keyframe_dir` fixes the twenty-five call sites that exist
    today; this fixture is what stops the defect returning through the
    twenty-sixth. It replaces `sev.default_keyframe_dir` -- the ONE function
    that both `SevStage.__init__` (`sev.py:2370`) and `write_keyframe`
    (`sev.py:2109`) fall back to -- with a tripwire that records every call and
    returns a path under `tmp_path`, and it fails the test at its own teardown
    if the tripwire was ever reached.

    WHY THIS SHAPE AND NOT THE OTHER ONE. The alternative guard reads the real
    `default_keyframe_dir()` and asserts that nothing this file created is in
    it. That is weaker in two ways and unsafe in a third:

      * it can only recognise litter it can NAME, and a test's keyframe is
        byte-for-byte the shape the robot writes -- the twelve files of
        2026-09-26 10:50:55 were told from real keyframes only by their SIZE
        (1 byte against ~291 KB), which a test emitting a real JPEG would not
        give away;
      * it fires only for a test that EMITS, because only `write_keyframe`
        creates the directory, so a stage merely POINTED at the live path
        passes it -- and being pointed there is the whole defect;
      * and to be SEEN TO FAIL it must be run against a factory that writes
        into the live directory, so the receipt costs exactly the damage the
        fix exists to prevent.

    The tripwire has none of those. It fires on the CALL, so a stage is caught
    before it writes; it is order-independent, because every test checks it at
    its own teardown rather than one test the shuffler may collect first (the
    `test_playback_gates.py` lesson: a file-wide guard that runs once is a
    guard with an order); and its must-fail receipt is taken with nothing
    written outside `tmp_path`, because the default is redirected BEFORE the
    pre-fix factory is exercised against it.

    It never reads, writes, lists or removes anything under the live path. The
    one thing it does with the real value is compare it as a string to the
    sentinel, which is also the assertion that the two are not the same path by
    accident.
    """
    sentinel = str(tmp_path / "DEFAULT-KEYFRAME-DIR-WAS-REACHED")
    assert sentinel != sev_module.default_keyframe_dir(), (
        "the sentinel is the real default directory; the guard would be blind")
    reached: list[str] = []

    def _tripwire() -> str:
        reached.append(sentinel)
        return sentinel

    monkeypatch.setattr(sev_module, "default_keyframe_dir", _tripwire)
    yield reached
    assert not pathlib.Path(sentinel).exists(), (
        f"a keyframe was written to the DEFAULT directory. Unpatched that is "
        f"{sev_module.__name__}.default_keyframe_dir(), the live perception "
        f"unit's own sev-keyframes directory. Build the stage through "
        f"_stage(tmp_path, ...).")
    assert not reached, (
        f"this test reached default_keyframe_dir() {len(reached)} time(s), so "
        f"it would have pointed a stage at the live perception unit's "
        f"sev-keyframes directory. Build the stage through "
        f"_stage(tmp_path, ...), which passes keyframe_dir.")


def _stage(tmp_path, *, client=None, store=None, **kw) -> SevStage:
    """A stage with no worker thread, no speech probe, no pause file AND NO
    KEYFRAME DIRECTORY BUT ITS OWN.

    The fourth isolation is the one this factory used to leave out. It named
    three and `keyframe_dir` was not among them, so every emitting test here
    wrote its keyframe to `sev.default_keyframe_dir()` -- and task 111 D.7
    moved that to `$XDG_RUNTIME_DIR/hexapod-perception/sev-keyframes`, the
    LIVE perception unit's own directory. On 2026-09-26 10:50:55 a `make test`
    run left twelve 1-byte `sev_<hex>.jpg` files there, 13 ms apart, beside the
    robot's real ~291 KB ones: litter indistinguishable from robot output to
    anything listing that directory, written while perception was serving.

    `tmp_path` is therefore not decoration; it is the isolation. It is taken
    positionally and first, exactly as `tests/rules/test_perception_sev.py`'s
    own `_stage` takes it, so the two files have one pattern and not two, and
    so a caller cannot forget it -- omitting it is a TypeError at the call,
    not a file in the robot's runtime directory. The guard in
    `_keyframes_never_default` below catches what a signature cannot: a stage
    built here by some other route that still falls back to the default.
    """
    kw.setdefault("pause_enabled", False)
    return SevStage(_Faces(), client=client or _Client(), store=store or _Store(),
                    pose=None, start=False, yield_to_speech=False,
                    onset_enabled=False, keyframe_dir=str(tmp_path / "kf"), **kw)


def _clip() -> Clip:
    return Clip(frames=[(100.0, b"a"), (101.0, b"b")], onset=100.0, end=104.5,
                width=960, height=540, mp4=b"x" * 64, mux_ms=12.0)


def _job() -> dict:
    return {"jpegs": [(100.0, b"a"), (101.0, b"b")],
            "clip_score": MotionScore(motion=7.1, pairs=7, shift_px=1.0),
            "gate": MotionScore(motion=9.4, pairs=2, shift_px=1.0),
            "trigger": "motion", "fire_at": 102.0, "at": "2026-09-25T06:00:00Z"}


def _describe(stage: SevStage) -> None:
    """Drive one describe through the worker's own path, past the clip
    builder (which needs `cv2`) by handing `_do` a job whose guards pass and
    monkeypatching nothing: `build_clip` is the only overlay call and it is
    replaced with a real `Clip` at the instance, so every line after it --
    the onset read, the POST, `described`, the filters, both rows -- is the
    production path.
    """
    import perception.sev as sev

    real = sev.build_clip
    sev.build_clip = lambda jpegs: _clip()  # noqa: ARG005
    try:
        stage._do(_job())
    finally:
        sev.build_clip = real


# =====================================================================
# D.1 -- the split of FILTER_NON_EVENT, which is what the row is for
# =====================================================================


def test_the_two_non_event_conditions_are_told_apart():
    """THE FIELD THE PART EXISTS FOR. One label held two findings.

    `sev.py`'s `if not event or not event.strip()` and `_NON_EVENT.match`
    both return `FILTER_NON_EVENT`, and over the measured epoch that one
    label held 3,925 describes -- 71.8 % of every call SEV made. They point
    at opposite fixes: no EVENT line is the PROMPT (or the 256-token
    ceiling), "none" is the TRIGGER.
    """
    assert filter_event(None, None) == (None, FILTER_NON_EVENT, NON_EVENT_NO_LINE)
    assert filter_event("", None) == (None, FILTER_NON_EVENT, NON_EVENT_NO_LINE)
    assert filter_event("   ", None) == (None, FILTER_NON_EVENT, NON_EVENT_NO_LINE)
    assert filter_event("NONE", None) == (None, FILTER_NON_EVENT, NON_EVENT_SAID_NONE)
    assert filter_event("no real change", None)[2] == NON_EVENT_SAID_NONE
    assert filter_event("nothing of note", None)[2] == NON_EVENT_SAID_NONE
    # AND THE CONTROL, which is the half that makes the split a split: `why`
    # is None for every outcome that is NOT a non-event, so a reader cannot
    # mistake it for a second name for `dropped_by`.
    assert filter_event("the camera pans left", None) == (None, FILTER_CAMERA, None)
    assert filter_event("the robot turns its head", None)[2] is None
    assert filter_event("hands the robot a mug", None) == (
        "hands the robot a mug", None, None)


def test_the_split_is_seen_to_fail_against_the_pre_fix_labelling():
    """SEEN TO FAIL. Before this part both conditions returned the same two
    values, so the assertion above is only worth having if it goes red over
    that. This is the pre-fix `filter_event`, and the test asserts the two
    replies are indistinguishable under it -- which is the fault.
    """
    def pre_fix(event, doing):  # noqa: ANN001, ARG001
        if not event or not event.strip():
            return None, FILTER_NON_EVENT
        if event.strip().upper().startswith("NONE"):
            return None, FILTER_NON_EVENT
        return event, None

    assert pre_fix("", None) == pre_fix("NONE", None), (
        "the pre-fix labelling told them apart, so the fix is not the fix")
    assert filter_event("", None) != filter_event("NONE", None)


def test_every_describe_writes_a_row_and_a_filtered_one_says_which_condition(tmp_path):
    """THE 4.14x, CLOSED. Four describes, one event and three different
    non-events; four `sev_call` rows and one `sev_event` row."""
    store = _Store()
    client = _Client()
    stage = _stage(tmp_path, client=client, store=store)
    for text in (REPLY_EVENT, REPLY_SAID_NONE, REPLY_NO_LINE, REPLY_PROSE):
        client.text = text
        _describe(stage)
    stage._drain_rows()

    calls = store.rows(SEV_CALL)
    assert len(calls) == 4, "a describe that is filtered must still leave a row"
    assert len(store.rows(SEV_EVENT)) == 1
    assert stage.counters.described == 4

    assert [r["result_class"] for r in calls] == [
        RESULT_EVENT, FILTER_NON_EVENT, FILTER_NON_EVENT, FILTER_NON_EVENT]
    assert [r["non_event_reason"] for r in calls] == [
        None, NON_EVENT_SAID_NONE, NON_EVENT_NO_LINE, NON_EVENT_NO_LINE]
    # `form` is what separates the two `no_event_line` rows, and it is the
    # field results 106 B.1 wanted: the prose rung leaves `event=None` by
    # construction, so a reply that drifted out of the asked-for shape and a
    # reply that simply lacked the line are one bucket without it.
    assert [r["form"] for r in calls] == ["lines", "lines", "lines", "prose"]
    assert all(r["result_class"] in RESULT_CLASSES for r in calls)


def test_the_call_row_and_the_event_row_share_an_id(tmp_path):
    """ONE INSTRUMENT, NOT TWO. `sev_call` is every describe, `sev_event` is
    the subset that survived, and the join is `id` -- results 106 B.2's own
    mitigation for the only real objection to the row."""
    store = _Store()
    stage = _stage(tmp_path, store=store)
    _describe(stage)
    stage._drain_rows()
    call = store.rows(SEV_CALL)[0]
    event = store.rows(SEV_EVENT)[0]
    assert call["id"] == event["id"]
    assert call["result_class"] == RESULT_EVENT
    assert call["emitted"] is event["emitted"]


def test_the_row_carries_the_gate_motion_which_was_written_nowhere(tmp_path):
    """L6's blocker, closed. The gate compares `score_sequence` over three
    grays against `MOTION_THRESH`; `sev_event.motion` is the CLIP score over
    ~8 grays spanning 4.0 s, a mean over seven pairs. 58 % of the day's real
    events read below the gate's own threshold in that second column, so a
    lever tuned on it would delete 754 events. Both are on the row and they
    are different numbers."""
    store = _Store()
    stage = _stage(tmp_path, store=store)
    _describe(stage)
    stage._drain_rows()
    call = store.rows(SEV_CALL)[0]
    assert call["gate_motion"] == 9.4
    assert call["motion"] == 7.1
    assert call["gate_motion"] != call["motion"], (
        "the gate score and the clip score are different quantities on "
        "different windows and must never be used for each other")


def test_a_failed_call_leaves_no_call_row_because_it_is_not_a_describe(tmp_path):
    """THE BOUNDARY. `described` counts a describe after a reply came back;
    a call the engine dropped is a `sev_dropped` row and NOT a `sev_call`
    row, so `count(sev_call) == described` holds in both directions."""
    class _Dead:
        calls: list = []

        def complete(self, messages, *, on_sent=None):  # noqa: ANN001, ARG002
            raise OSError("the engine is unwell")

        def describe(self):
            return {}

    store = _Store()
    stage = _stage(tmp_path, client=_Dead(), store=store)
    _describe(stage)
    stage._drain_rows()
    assert store.rows(SEV_CALL) == []
    assert stage.counters.described == 0
    assert stage.counters.calls_failed == 1
    dropped = store.rows(SEV_DROPPED)
    assert len(dropped) == 1 and dropped[0]["reason"] == DROP_CALL_FAILED


# =====================================================================
# D.1 -- privacy: chars, never the scene text
# =====================================================================


def test_the_call_row_carries_lengths_and_never_the_sentence(tmp_path):
    """THE ABSOLUTE ONE. `docs/contracts/store.md` rule 2 never prunes
    `ledger`; `brain/context/recall.py`'s `LEDGER_SOURCES` makes a
    `perception` row recall's corpus and `ledger_fts` indexes the whole
    `json`. Prose here would become the model's retrieved memory five
    thousand times a day. `gist_call` stores `chars` and never the sentence
    by design and this row is modelled on it.

    The assertion is over the row's SERIALISED FORM, because a key-by-key
    check passes a row that nests the text one level down.
    """
    store = _Store()
    client = _Client(text=REPLY_EVENT)
    stage = _stage(tmp_path, client=client, store=store)
    _describe(stage)
    stage._drain_rows()
    blob = json.dumps(store.rows(SEV_CALL)[0])
    for fragment in ("stands up", "sitting at a desk", "DOING", "EVENT:",
                     "SIGNIFICANCE"):
        assert fragment not in blob, f"{fragment!r} is on the call row"
    row = store.rows(SEV_CALL)[0]
    assert row["raw_chars"] == len(REPLY_EVENT)
    assert row["event_chars"] == len("stands up")


def test_the_privacy_check_is_seen_to_fail_on_a_row_that_carries_the_text(tmp_path):
    """SEEN TO FAIL. The check above is only worth having if it fires on a
    row with the sentence in it -- including one that hides the sentence
    inside a nested block, which is the shape a key-by-key check misses."""
    store = _Store()
    stage = _stage(tmp_path, store=store)
    _describe(stage)
    stage._drain_rows()
    row = dict(store.rows(SEV_CALL)[0])
    row["reply"] = {"event": "stands up"}
    assert "stands up" in json.dumps(row)


# =====================================================================
# D.2 -- call_ms bounded
# =====================================================================


def test_call_ms_is_a_bounded_deque_and_not_a_list():
    """THE ONLY UNBOUNDED SERIES IN THE DATACLASS. ~5,500 floats after 21.7 h
    of uptime, in a process that runs for days, beside an
    `onset_to_read_ms` whose own docstring says "Bounded, like every other
    in-memory series here"."""
    c = SevCounters()
    assert c.call_ms.maxlen == CALL_MS_MAX
    for i in range(CALL_MS_MAX + 500):
        c.call_ms.append(float(i))
    assert len(c.call_ms) == CALL_MS_MAX
    # and it keeps the NEWEST, which is what a health median is about
    assert c.call_ms[-1] == float(CALL_MS_MAX + 499)


def test_the_bound_is_seen_to_fail_against_a_plain_list():
    """SEEN TO FAIL: the pre-fix field grows without limit."""
    series: list[float] = []
    for i in range(CALL_MS_MAX + 500):
        series.append(float(i))
    assert len(series) == CALL_MS_MAX + 500
    assert len(series) != CALL_MS_MAX


def test_the_series_that_costs_the_memory_now_answers_something(tmp_path):
    """A bounded series nobody reads is still a series nobody reads. The
    median, the max and the depth ride `describe()`."""
    stage = _stage(tmp_path)
    for _ in range(3):
        _describe(stage)
    counters = stage.describe()["counters"]
    assert counters["call_ms_held"] == 3
    assert counters["call_ms_p50"] > 0.0
    assert counters["call_ms_max"] >= counters["call_ms_p50"]


# =====================================================================
# D.3 -- the reconciliation
# =====================================================================


def test_described_reconciles_against_the_row_and_against_the_counters(tmp_path):
    """`filtered` counts only the non-`non_event` filters, so
    `described == events + filtered + filtered_non_event` -- which is not
    what those three names say. `filtered_all` is the identity as a number,
    and `describe_n` is the identity on the row itself."""
    store = _Store()
    client = _Client()
    stage = _stage(tmp_path, client=client, store=store)
    script = [REPLY_EVENT, REPLY_SAID_NONE, REPLY_NO_LINE,
              "DOING: x\nEVENT: the camera pans left\nSIGNIFICANCE: 0.4",
              REPLY_EVENT]
    for text in script:
        client.text = text
        _describe(stage)
    stage._drain_rows()
    c = stage.counters
    counters = stage.describe()["counters"]

    assert c.described == len(script)
    assert c.events == 2
    assert c.filtered == 1, "the camera filter, and NOT the two non-events"
    assert counters[f"filtered_{FILTER_NON_EVENT}"] == 2
    # the identity the old names defeat
    assert c.described == c.events + c.filtered + counters[f"filtered_{FILTER_NON_EVENT}"]
    # and the one a reader can hold without knowing that
    assert c.filtered_all == c.filtered + counters[f"filtered_{FILTER_NON_EVENT}"]
    assert c.described == c.events + c.filtered_all

    # ON THE ROW. `describe_n` is 1..N with no gaps, so the row set can be
    # checked for completeness without the counters at all.
    rows = store.rows(SEV_CALL)
    ns = [r["describe_n"] for r in rows]
    assert ns == list(range(1, len(script) + 1))
    assert len(rows) == max(ns) - min(ns) + 1 == c.described


def test_the_non_event_split_sums_to_the_bucket_it_split(tmp_path):
    """A SPLIT AND NOT A SECOND OPINION. If a third condition is ever added
    to `filter_event` without a name, this fails instead of the new case
    silently rejoining the bucket."""
    client = _Client()
    stage = _stage(tmp_path, client=client)
    for text in (REPLY_SAID_NONE, REPLY_NO_LINE, REPLY_PROSE, REPLY_EVENT):
        client.text = text
        _describe(stage)
    counters = stage.describe()["counters"]
    split = sum(counters[f"non_event_{r}"] for r in NON_EVENT_REASONS)
    assert split == counters[f"filtered_{FILTER_NON_EVENT}"] == 3
    assert counters[f"non_event_{NON_EVENT_SAID_NONE}"] == 1
    assert counters[f"non_event_{NON_EVENT_NO_LINE}"] == 2


# =====================================================================
# D.1 -- finish_reason, and the tolerant unpack
# =====================================================================


def test_finish_reason_rides_the_row(tmp_path):
    """`length` at `MAX_TOKENS` 256 is a leading candidate for
    `no_event_line`: the reply is DOING, then EVENT, then SIGNIFICANCE, so a
    truncation loses the EVENT line. Without the engine's own word the two
    are one bucket."""
    store = _Store()
    client = _Client(text=REPLY_NO_LINE, finish_reason="length")
    stage = _stage(tmp_path, client=client, store=store)
    _describe(stage)
    stage._drain_rows()
    row = store.rows(SEV_CALL)[0]
    assert row["finish_reason"] == "length"
    assert row["non_event_reason"] == NON_EVENT_NO_LINE


def test_a_two_value_client_still_works_with_finish_reason_defaulted(tmp_path):
    """THE SHARED-TYPE RULE'S OTHER HALF, DRIVEN. `complete()` returns three
    values now; `bench/54/gx10-1/C/mutants54.py` wraps it twice and a client
    double in a bench script is not in any grep of `perception/`. The unpack
    defaults the new field rather than raising `ValueError` into the
    describe path -- and a branch nobody has watched take is a branch that
    measures nothing, so it is driven here."""
    store = _Store()
    stage = _stage(tmp_path, client=_Client(tuple_len=2), store=store)
    _describe(stage)
    stage._drain_rows()
    row = store.rows(SEV_CALL)[0]
    assert row["finish_reason"] is None
    assert row["result_class"] == RESULT_EVENT, (
        "a two-value client must still produce a describe, not a failure")


# =====================================================================
# D.4 -- the runtime pause
# =====================================================================


def test_the_pause_reader_defaults_to_running_in_every_failure(tmp_path):
    """EVERY UNKNOWN IS RUNNING. `OnsetReader`'s fail direction, mirrored:
    there every unknown resolves to NOT BUSY so an unreadable channel never
    stops the robot seeing, and here every unknown resolves to RUNNING for
    exactly the same end."""
    path = tmp_path / "sev-pause"
    now = [1_000.0]
    reader = PauseReader(str(path), now=lambda: now[0])

    assert reader.read().reason == PAUSE_ABSENT
    assert reader.read().paused is False

    path.write_text("{not json")
    assert reader.read().reason == PAUSE_UNPARSEABLE
    assert reader.read().paused is False

    path.write_text(json.dumps({"v": 99, "paused": True}))
    assert reader.read().reason == PAUSE_SCHEMA

    # A PAUSE WITH NO STAMP IS NOT A PAUSE, because no ceiling can be
    # derived from it and an uncapped pause is the one failure this reader
    # exists to make impossible.
    path.write_text(json.dumps({"v": PAUSE_VERSION, "paused": True}))
    assert reader.read().reason == PAUSE_SCHEMA
    assert reader.read().paused is False

    assert reader.read_errors >= 3, "a broken channel is counted, not silent"


def test_a_pause_is_bounded_and_expires_on_its_own(tmp_path):
    """A BENCH THAT CRASHES WITH THE FILE WRITTEN MUST NOT BLIND THE ROBOT.
    `until_wall` bounds it, and a file with no `until_wall` expires
    `PAUSE_MAX_S` after it was written."""
    path = tmp_path / "sev-pause"
    now = [1_000.0]
    reader = PauseReader(str(path), now=lambda: now[0])

    set_pause(True, path=str(path), why="bench-106", for_s=600.0,
              now=lambda: now[0])
    state = reader.read()
    assert state.paused is True and state.reason == PAUSE_PAUSED
    assert state.why == "bench-106"
    assert state.remaining_s == pytest.approx(600.0)

    now[0] += 599.0
    assert reader.read().paused is True
    now[0] += 2.0
    expired = reader.read()
    assert expired.paused is False and expired.reason == PAUSE_EXPIRED
    assert reader.expired == 1

    # no `until_wall` at all -> PAUSE_MAX_S after the stamp, not for ever
    path.write_text(json.dumps({"v": PAUSE_VERSION, "paused": True,
                                "written_wall": now[0]}))
    assert reader.read().paused is True
    now[0] += PAUSE_MAX_S + 1.0
    assert reader.read().paused is False

    set_pause(False, path=str(path))
    assert not path.exists()
    assert reader.read().reason == PAUSE_ABSENT


def test_the_expiry_is_seen_to_fail_against_an_unbounded_pause(tmp_path):
    """SEEN TO FAIL. Without the ceiling the same file is still a pause a day
    later, which is the robot blind on a crashed bench's behalf."""
    path = tmp_path / "sev-pause"
    now = [1_000.0]
    unbounded = PauseReader(str(path), now=lambda: now[0], max_s=10 ** 9)
    bounded = PauseReader(str(path), now=lambda: now[0])
    path.write_text(json.dumps({"v": PAUSE_VERSION, "paused": True,
                                "written_wall": now[0]}))
    now[0] += 86_400.0
    assert unbounded.read().paused is True, "the pre-fix reader is still paused"
    assert bounded.read().paused is False


class _Slot:
    """What `SevStage.__call__` reads off a frame slot."""

    def __init__(self, payload: bytes = b"jpegbytes") -> None:
        self.frame = type("F", (), {"payload": payload})()
        self.fresh = True


def _tick(stage: SevStage, clock: list[float], at: float, gray) -> None:
    """One tick with a pre-made gray, so no `cv2` is needed.

    THE CLOCK IS THE STAGE'S OWN, set through the list the stage was built
    against rather than by replacing `_wall` on the instance: `_started_at`
    is taken in `__init__` and a test that swaps the clock afterwards leaves
    the silence floor 1.79e9 seconds in the past, which is a check that can
    never fire (CLAUDE.md's "a branch guarded by a comparison that can never
    be true is a check that measures nothing").
    """
    clock[0] = at
    stage._gray = lambda slot: gray  # noqa: ARG005
    stage(_Slot())


@contextlib.contextmanager
def _gate(motion: float):
    """THE ONE OVERLAY CALL ON THE TICK PATH, REPLACED -- AND COUNTED.

    `SevStage.__call__` scores the gate with `score_sequence`, which calls
    `motion_and_shift`, which does `import cv2` unconditionally for
    `phaseCorrelate`. `cv2` is the deployed unit's `uv run --with` overlay and
    is deliberately NOT in this workspace's venv (CLAUDE.md forbids
    `uv sync --all-extras` on a box serving the brain), so a test that reaches
    it is a test that only runs under `make test-overlay` -- which for a
    seen-to-fail receipt means a receipt nobody takes.

    So it is replaced at the module, exactly as `_describe` replaces
    `build_clip`, and every other line of the tick stays the production path.

    THE REPLACEMENT IS ITSELF THE ASSERTION, and this is stronger than the
    version that needed the overlay. The context manager yields the call log,
    so a paused arm asserts the gate function was **never called at all** --
    which is precisely what "checked in `SevStage.__call__` BEFORE the gate"
    means -- instead of inferring it from a counter that did not move. A
    pause that ran the gate and discarded the result would pass the old test
    and fails this one.
    """
    import perception.sev as sev

    calls: list[int] = []

    def fake(grays, *, pose_px=None, min_conf=0.0):  # noqa: ANN001, ARG001
        calls.append(len(grays))
        return MotionScore(motion=motion, pairs=max(0, len(grays) - 1),
                           shift_px=1.0, shift_conf=0.9)

    real = sev.score_sequence
    sev.score_sequence = fake
    try:
        yield calls
    finally:
        sev.score_sequence = real


def _fires(stage: SevStage) -> int:
    """Every fire, motion or low-motion. The pause suppresses BOTH paths and
    a test that watched only `fires_motion` would pass over a stage that
    went on low-firing."""
    return stage.counters.fires_motion + stage.counters.fires_lowmotion


def _grays():
    import numpy as np
    quiet = np.zeros((90, 160), dtype=np.uint8)
    loud = np.full((90, 160), 255, dtype=np.uint8)
    return quiet, loud


def test_a_paused_stage_never_fires_and_never_reaches_the_engine(tmp_path):
    """THE WHOLE POINT. A bench can quiet the engine without the perception
    restart that resets every SEV counter."""
    quiet, loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    store = _Store()
    client = _Client()
    stage = _stage(tmp_path, client=client, store=store, pause_enabled=True,
                   wall=lambda: clock[0],
                   pause=PauseReader(str(path), now=lambda: clock[0]))

    with _gate(motion=99.0) as scored:
        # RUNNING: the gate is reached and it fires.
        for i in range(12):
            _tick(stage, clock, 1_000.0 + i, loud if i % 2 else quiet)
        before = _fires(stage)
        assert before >= 1, (
            "the control arm never fired, so the arm below proves nothing")
        assert scored, "the gate was never scored in the control arm"
        ticks_before = stage.counters.ticks
        grays_before = stage.counters.grays
        gate_calls_before = len(scored)

        set_pause(True, path=str(path), why="bench", for_s=600.0,
                  now=lambda: clock[0])
        for i in range(20):
            _tick(stage, clock, 1_100.0 + i, loud if i % 2 else quiet)

        # THE ASSERTION THE PART IS ABOUT: the pause is checked BEFORE the
        # gate, so the gate is not merely unsatisfied -- it is never asked.
        assert len(scored) == gate_calls_before, (
            "a paused tick scored the gate; the check must sit before it")
        assert stage.counters.paused_ticks == 20
        assert _fires(stage) == before, "a paused stage fired the gate"
        assert stage._armed is None
        assert client.calls == [], "a paused stage reached the engine"

        # AND THE COUNTERS SURVIVED, which is exactly what the restart
        # destroys -- the whole reason this is not `PERCEPTION_SEV`.
        assert stage.counters.ticks == ticks_before + 20
        assert stage.counters.grays == grays_before + 20, (
            "the buffer must keep filling, so the first clip after a resume "
            "has its pre-roll")

        set_pause(False, path=str(path))
        for i in range(12):
            _tick(stage, clock, 2_000.0 + i, loud if i % 2 else quiet)
        assert _fires(stage) > before, "the resume did not resume"
        assert len(scored) > gate_calls_before, "the gate is asked again"


def test_the_pause_is_seen_to_fail_when_the_check_is_removed(tmp_path):
    """SEEN TO FAIL. The arm above is only a measurement if the stage fires
    without the pause -- same grays, same clock, pause reader disabled."""
    quiet, loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    set_pause(True, path=str(path), why="bench", for_s=600.0,
              now=lambda: clock[0])
    unpaused = _stage(tmp_path, pause_enabled=False, wall=lambda: clock[0])
    with _gate(motion=99.0) as scored:
        for i in range(20):
            _tick(unpaused, clock, 1_100.0 + i, loud if i % 2 else quiet)
    assert _fires(unpaused) >= 1, (
        "without the check the very same ticks fire, which is the fault the "
        "pause fixes")
    # NOT 20: the post-roll and the 6.0 s cooldown swallow most of these
    # ticks before the gate, which is the whole reason the paused arm asserts
    # ZERO rather than "fewer". Measured here as 5 of 20 and asserted as
    # "more than none", because the number is the cooldown's, not the pause's.
    assert len(scored) >= 1, (
        "without the check the gate IS reached, which is what the paused arm "
        "asserts never happens")
    assert unpaused.counters.paused_ticks == 0


def test_the_pause_writes_one_row_per_edge_and_never_per_tick(tmp_path):
    """`described` flat across a window is indistinguishable from a dead
    detector -- `sev-detector.md` 15.9's silent death. The pair of rows is
    what says a window was quiet ON PURPOSE."""
    quiet, loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, pause_enabled=True, wall=lambda: clock[0],
                   pause=PauseReader(str(path), now=lambda: clock[0]))

    set_pause(True, path=str(path), why="bench-106", for_s=600.0,
              now=lambda: clock[0])
    for i in range(30):
        _tick(stage, clock, 1_000.0 + i, loud if i % 2 else quiet)
    stage._drain_rows()
    assert len(store.rows(SEV_PAUSED)) == 1, "one row per EDGE, not per tick"
    assert store.rows(SEV_RESUMED) == []
    paused_row = store.rows(SEV_PAUSED)[0]
    assert paused_row["pause"]["why"] == "bench-106"
    assert paused_row["pause"]["remaining_s"] is not None

    set_pause(False, path=str(path))
    _tick(stage, clock, 1_100.0, quiet)
    stage._drain_rows()
    resumed = store.rows(SEV_RESUMED)
    assert len(resumed) == 1
    assert resumed[0]["paused_s"] == pytest.approx(100.0, abs=0.001)
    assert resumed[0]["paused_ticks"] == 30
    assert stage.counters.pauses == 1


def _paused_row(tmp_path, *, why=None, for_s=None, raw=None):
    """One pause edge, one row. `raw` writes the file by hand instead of
    through `set_pause`, which is how the missing-key and wrong-type arms
    below reach `_verdict` with a body no caller can produce."""
    quiet, loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, pause_enabled=True, wall=lambda: clock[0],
                   pause=PauseReader(str(path), now=lambda: clock[0]))
    if raw is None:
        kw = {} if why is None else {"why": why}
        set_pause(True, path=str(path), for_s=for_s, now=lambda: clock[0], **kw)
    else:
        path.write_text(json.dumps(raw))
    for i in range(4):
        _tick(stage, clock, 1_000.0 + i, loud if i % 2 else quiet)
    stage._drain_rows()
    rows = store.rows(SEV_PAUSED)
    assert len(rows) == 1, "the arm did not produce the one edge row"
    return rows[0], stage


def test_the_pause_row_carries_the_callers_why_and_for_s(tmp_path):
    """TASK 106 D.4, FOUND BY DRIVING THE LIVE DETECTOR AT 08:23:10.810Z.

    `set_pause(True, why="106 D publish drive", for_s=120)` wrote a row whose
    `why` was this module's own rationale for the channel and whose `for_s`
    was absent, so **a bench that pauses with a reason could not label its
    own window**, which is most of what a `why` is for. The caller's string
    was one level down at `pause.why` and the 120 was nowhere: it had been
    folded into `until_wall` at the write and never named, and
    `until_wall - written_wall` reads `PAUSE_MAX_S` both for "no deadline
    given" and for "1800 given", so a reader could not tell a BOUNDED pause
    from one merely capped by the channel.

    The second field tonight to look like it carried intent and not (after
    `intent_call.gate`), so this is the test and not the fix.
    """
    from perception.sev import PAUSE_CHANNEL_WHY

    row, _ = _paused_row(tmp_path, why="106 D publish drive", for_s=120.0)

    # THE TOP LEVEL, which is where a reader of the row names them.
    assert row["why"] == "106 D publish drive"
    assert row["for_s"] == pytest.approx(120.0)
    # AND THE RATIONALE IS STILL THERE, under its own key, unmistakably the
    # module's and never standing in for the caller.
    assert row["channel_why"] == PAUSE_CHANNEL_WHY
    assert row["channel_why"] != row["why"]
    # The nested record agrees, and carries the deadline the ask landed on.
    assert row["pause"]["why"] == "106 D publish drive"
    assert row["pause"]["for_s"] == pytest.approx(120.0)
    assert row["pause"]["until_wall"] - row["pause"]["written_wall"] == \
        pytest.approx(120.0)


def test_a_caller_that_names_nothing_leaves_why_none_and_not_the_rationale(tmp_path):
    """THE FALLBACK THAT IS NOT TAKEN, and it is a choice worth a test.

    The generic text could have filled an empty `why`. It does not: a
    constant standing in for a caller's intent is the very shape this fixes,
    a reader cannot tell a stand-in from a statement, and `None` is an
    answer -- "nobody said". `for_s` is `None` for the same reason, and the
    pair `for_s is None` with a live `until_wall` is exactly how a reader
    tells an unbounded pause (capped at `PAUSE_MAX_S` by the channel) from a
    bounded one.
    """
    row, _ = _paused_row(tmp_path)
    assert row["why"] is None
    assert row["for_s"] is None
    assert row["pause"]["why"] is None
    assert row["pause"]["for_s"] is None
    assert row["pause"]["until_wall"] - row["pause"]["written_wall"] == \
        pytest.approx(PAUSE_MAX_S)


@pytest.mark.parametrize("body", [
    # MISSING, which is every pause file written before this landed -- and
    # the case CLAUDE.md names: "a guard against a mismatch is driven once
    # with the field MISSING as well as once with it wrong".
    {"v": PAUSE_VERSION, "paused": True, "why": "old file", "pid": 1,
     "written_wall": 1_000.0, "until_wall": 1_600.0},
    # WRONG TYPE. A string is not a duration, and it must not become one.
    {"v": PAUSE_VERSION, "paused": True, "why": "old file", "pid": 1,
     "written_wall": 1_000.0, "until_wall": 1_600.0, "for_s": "600"},
    {"v": PAUSE_VERSION, "paused": True, "why": "old file", "pid": 1,
     "written_wall": 1_000.0, "until_wall": 1_600.0, "for_s": None},
])
def test_a_file_without_a_usable_for_s_still_pauses_and_reads_none(tmp_path, body):
    """`for_s` IS OPTIONAL ON THE READ SIDE ON PURPOSE, so `PAUSE_VERSION`
    did not move for it: a file the running perception wrote before this
    lands must keep pausing across the publish, not fail the schema check
    and silently resume the robot's eyes mid-bench.
    """
    row, stage = _paused_row(tmp_path, raw=body)
    assert stage.paused() is True, "the added key changed the fail direction"
    assert row["why"] == "old file"
    assert row["for_s"] is None
    assert row["pause"]["reason"] == PAUSE_PAUSED


def test_a_pause_does_not_make_the_detector_look_dead(tmp_path):
    """TASK 47'S LESSON, ON A THIRD FLOOR. `_check_silence` faults on a
    describe rate of zero for three trigger intervals, and a deliberate
    low-fire skip already resets that clock because it is proof the tick ran
    and the stage chose not to call. A pause is the same proof; without the
    floor a ten-minute bench pause writes a `sev_silent` row every 60 s about
    a detector doing exactly what it was told, which is how an instrument
    stops being read."""
    quiet, _loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, pause_enabled=True, silent_after_s=75.0,
                   wall=lambda: clock[0],
                   pause=PauseReader(str(path), now=lambda: clock[0]))
    set_pause(True, path=str(path), for_s=10_000.0, now=lambda: clock[0])
    for i in range(0, 600, 10):
        _tick(stage, clock, 1_000.0 + i, quiet)
    stage._drain_rows()
    assert stage.counters.paused_ticks == 60
    assert store.rows("sev_silent") == [], (
        "the silence fault fired on a deliberately paused detector")
    # AND THE GRACE ON RESUME: the clock runs from the last paused tick, so a
    # ten-minute pause does not fault the instant it is lifted.
    set_pause(False, path=str(path))
    _tick(stage, clock, 1_600.0, quiet)
    stage._drain_rows()
    assert store.rows("sev_silent") == []


def test_the_silence_floor_is_seen_to_fail_without_the_pause_stamp(tmp_path):
    """SEEN TO FAIL: the identical run with the third floor removed writes
    the rows the test above asserts are absent."""
    quiet, _loud = _grays()
    path = tmp_path / "sev-pause"
    clock = [1_000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, pause_enabled=True, silent_after_s=75.0,
                   wall=lambda: clock[0],
                   pause=PauseReader(str(path), now=lambda: clock[0]))
    set_pause(True, path=str(path), for_s=10_000.0, now=lambda: clock[0])
    # THE PRE-FIX SHAPE: the pause stamp never advances, and `_check_silence`
    # is asked anyway -- which is what the tick did before this part, since
    # it called `_check_silence` unconditionally.
    for i in range(0, 600, 10):
        _tick(stage, clock, 1_000.0 + i, quiet)
        stage._last_pause_tick_at = None
        stage._check_silence(clock[0])
    stage._drain_rows()
    assert store.rows("sev_silent"), (
        "without the floor the fault must fire, or the floor guards nothing")


def test_the_pause_state_is_on_health_beside_the_switch_it_replaces(tmp_path):
    """"SEV can be quieted without a restart" is a readable fact and not a
    claim in a docstring -- `TierAClient.describe`'s `abortable` rule."""
    stage = _stage(tmp_path, pause_enabled=False)
    block = stage.describe()["pause"]
    assert block["enabled"] is False
    assert "PERCEPTION_SEV" in block["start_time_switch"]
    assert "counter" in block["restart_costs"]
    assert "set_pause" in block["set"]
    live = _stage(tmp_path, pause_enabled=True).describe()["pause"]
    assert live["path"].endswith("sev-pause")
    assert live["default"].startswith("ON")


def test_the_health_surface_carries_the_callers_why_and_for_s(tmp_path):
    """TASK 106 D.4's OTHER SINK, WHICH HAD NO TEST AT ALL.

    The fix put the caller's two values on `describe()` as well as on the
    row -- "who paused my eyes and how long did they ask for" is the first
    question of anyone who finds the robot quiet, and `remaining_s` alone
    answers neither. Nothing asserted it, so the row was guarded and the
    health surface was a docstring's promise.

    THE ARM IS THE LIVE 17:47:18.808Z SHAPE: `for_s=1800` is
    indistinguishable from "no deadline given" in every other field on this
    surface -- `until_wall - written_wall` and `remaining_s` read the same
    for both -- so the second stage below differs from the first ONLY in
    `for_s`, which is the whole reason the field has to be recorded at the
    write.
    """
    from perception.sev import PAUSE_CHANNEL_WHY

    _, bounded = _paused_row(tmp_path / "bounded", why="bench-109b",
                             for_s=PAUSE_MAX_S)
    block = bounded.describe()["pause"]
    assert block["paused_now"] is True
    assert block["why"] == "bench-109b"
    assert block["for_s"] == pytest.approx(PAUSE_MAX_S)
    assert block["why"] != PAUSE_CHANNEL_WHY, "the channel's rationale again"

    _, capped = _paused_row(tmp_path / "capped", why="bench-109b")
    other = capped.describe()["pause"]
    assert other["why"] == "bench-109b"
    assert other["for_s"] is None
    # EVERY OTHER FIELD AGREES, which is the point: only `for_s` says whether
    # the writer bounded its own window or merely took the channel's ceiling.
    assert other["remaining_s"] == pytest.approx(block["remaining_s"])
    assert other["reason"] == block["reason"]


def test_a_stand_in_pause_reader_never_answers_under_the_callers_why_key(tmp_path):
    """`why` ON THIS SURFACE IS THE PAUSER'S, ON BOTH BRANCHES OR NEITHER.

    `pause_describe`'s fallback (a reader with no `describe()`, the shape a
    test double takes) explained ITSELF under `why`, copied from
    `onset_describe`, where nothing else claims that key. Here D.4 had just
    given `why` to the caller, so `/health` could answer "what was this
    window for?" with "a reader with no describe()" -- the shadowing fault
    again, one surface over.
    """
    class _NoDescribe:
        enabled = True

    stage = _stage(tmp_path, pause=_NoDescribe())
    block = stage.describe()["pause"]
    assert "why" not in block, "the stage's own word under the pauser's key"
    assert "no describe()" in block["no_describe"]
    assert block["enabled"] is True


def test_the_default_path_is_NOT_in_the_brains_runtime_directory(monkeypatch):
    """TASK 111 D.7. This test was `test_the_default_path_is_beside_the_onset
    _channel` and asserted `/run/user/1000/hexapod/sev-pause` -- the defect.

    "Beside the onset channel" was true and was the problem: that directory is
    the BRAIN's `RuntimeDirectory` (`deploy/brain.service:234`) and
    `RuntimeDirectoryPreserve` defaults to `no`, so systemd deleted it, and the
    pause file in it, on every brain stop. The brain's own `speech-onset.json`
    belongs there and is untouched; perception's state does not.
    """
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    assert default_pause_path().endswith("/.local/state/hexapod/sev-pause")
    assert "/run/user/1000/hexapod/" not in default_pause_path()
    #: And the runtime directory is no longer consulted at all, so the path
    #: cannot be moved back under another unit's lifecycle by an env var.
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert default_pause_path().endswith("/.local/state/hexapod/sev-pause")


def test_a_pause_survives_the_brains_runtime_directory_being_removed(
    monkeypatch, tmp_path,
):
    """**THE SEQUENCE THAT LOST EVERY PAUSE.** A brain stop, and SEV resumed.

    `RuntimeDirectoryPreserve=no` means systemd removes
    `$XDG_RUNTIME_DIR/hexapod` when the brain unit stops. The pause file lived
    there, so it went with it -- and `PauseReader` treats an ABSENT file as
    RUNNING, which is the correct fail-open for a file that may never have been
    written, so SEV resumed silently and left no row saying it had. A bench that
    paused SEV and then restarted the brain was measuring an unpaused SEV with
    no way to tell.

    Driven as a sequence rather than as a path assertion, because the path
    assertion above is satisfiable by a wrong path that merely differs.
    """
    home = tmp_path / "home"
    run = tmp_path / "run"
    brain_dir = run / "hexapod"
    brain_dir.mkdir(parents=True)
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.delenv(PAUSE_PATH_ENV, raising=False)

    written = set_pause(True, why="the bench window", for_s=600)
    assert PauseReader().read().paused is True, "paused to begin with"

    #: THE BRAIN STOPS. This is exactly what systemd does to that directory.
    shutil.rmtree(brain_dir)

    state = PauseReader().read()
    assert state.paused is True, (
        f"the pause did not survive the brain's directory being removed; it "
        f"was written to {written}"
    )
    assert state.why == "the bench window"
    assert str(brain_dir) not in written, (
        "and it was never in that directory in the first place"
    )


def test_set_pause_writes_atomically_and_leaves_no_temp(tmp_path):
    """`os.replace`, `write_keyframe`'s reason: the reader takes no lock, so
    a torn read must be impossible rather than merely unlikely."""
    path = tmp_path / "nested" / "sev-pause"
    set_pause(True, path=str(path), why="w", for_s=5.0)
    assert path.exists()
    assert not (path.parent / "sev-pause.tmp").exists()
    obj = json.loads(path.read_text())
    assert obj["v"] == PAUSE_VERSION and obj["paused"] is True
    assert obj["until_wall"] - obj["written_wall"] == pytest.approx(5.0)
    set_pause(False, path=str(path))
    set_pause(False, path=str(path))  # idempotent


# =====================================================================
# D.5 -- what `sev_dropped`'s zero means
# =====================================================================


def test_call_failed_is_a_named_drop_reason_with_a_counter(tmp_path):
    """IT WAS A BARE STRING, and it is 2,264 of the 2,269 `sev_dropped` rows
    this box has ever written. `describe()["counters"]` iterates
    `DROP_REASONS`, so the DOMINANT drop reason had no counter at all while
    the four that have fired five times between them did."""
    assert DROP_CALL_FAILED in DROP_REASONS
    counters = _stage(tmp_path).describe()["counters"]
    assert f"dropped_{DROP_CALL_FAILED}" in counters
    for reason in DROP_REASONS:
        assert f"dropped_{reason}" in counters


def test_the_counter_named_sev_dropped_counts_sev_dropped_rows(tmp_path):
    """THE ZERO, MADE LEGIBLE. `clips_dropped` counts six things and only
    five write a `sev_dropped` row: `speech_held` writes `sev_held` and
    `speech_abort` writes `sev_aborted`. A reader differencing
    `clips_dropped` over a window and counting `sev_dropped` rows in the same
    window got two numbers with no field to explain the gap.

    The live epoch is exactly that case: `clips_dropped` 13 and
    `dropped_speech_abort` 13, with every other drop counter at 0 and no
    `sev_dropped` row since 2026-09-24T04:34:51Z. **The writer is not
    broken.**
    """
    assert DROP_HELD not in DROPPED_ROW_REASONS
    assert DROP_ABORTED not in DROPPED_ROW_REASONS
    assert DROP_CALL_FAILED in DROPPED_ROW_REASONS

    store = _Store()
    stage = _stage(tmp_path, store=store)
    stage.counters.by_drop[DROP_ABORTED] = 13
    stage.counters.clips_dropped = 13
    counters = stage.describe()["counters"]
    assert counters["clips_dropped"] == 13
    assert counters[SEV_DROPPED] == 0, (
        "the counter named after the row must count the rows")
    assert len(store.rows(SEV_DROPPED)) == counters[SEV_DROPPED]

    # and it moves when a row IS written
    class _Dead:
        def complete(self, messages, *, on_sent=None):  # noqa: ANN001, ARG002
            raise OSError("the engine is unwell")

        def describe(self):
            return {}

    stage2 = _stage(tmp_path, client=_Dead(), store=(s2 := _Store()))
    _describe(stage2)
    stage2._drain_rows()
    assert stage2.describe()["counters"][SEV_DROPPED] == len(s2.rows(SEV_DROPPED)) == 1


def test_the_legibility_is_seen_to_fail_against_clips_dropped(tmp_path):
    """SEEN TO FAIL: `clips_dropped` is the number a reader reached for, and
    on the live epoch it disagrees with the ledger by exactly the aborts."""
    stage = _stage(tmp_path)
    stage.counters.by_drop[DROP_ABORTED] = 13
    stage.counters.clips_dropped = 13
    counters = stage.describe()["counters"]
    assert counters["clips_dropped"] != counters[SEV_DROPPED]
    assert counters["clips_dropped"] - counters[SEV_DROPPED] == 13


# =====================================================================
# D.6 -- the keyframe directory: this file writes into no directory but
#        its own `tmp_path`, and the receipt that the guard can fail
# =====================================================================


def test_the_factory_points_every_stage_at_its_own_tmp_path(tmp_path):
    """The fix, read off the surface a reader would look at.

    Taken from `describe()` and not from the attribute alone, because
    `describe()["keyframes"]["dir"]` is what `/health` publishes and therefore
    what anyone auditing where the keyframes go will read.
    """
    stage = _stage(tmp_path)
    where = pathlib.Path(stage.describe()["keyframes"]["dir"])
    assert where == tmp_path / "kf"
    assert tmp_path in where.parents


def _keyframe_age_note(tmp_path, written) -> str:
    """The failure message for the arm below, NAMING THE AGE (280 step 7).

    This test is one of the five declared clock-shift ARTEFACTS, and the
    property that earns the exemption is a FILE AGE: `write_keyframe` writes the
    keyframe and then prunes the directory by mtime against `time.time()`
    (`keep_s = KEYFRAME_KEEP_S`), so under a shifted clock the production code
    deletes the file it just created and the test finds an empty directory. The
    old message said only "got []", which is the EFFECT -- an exemption whose
    evidence is in nobody's output is an allowlist entry nobody can re-derive.

    The probe file is written HERE and not in the arm, so a green run writes
    nothing: an assert's message expression is evaluated only when it fails.
    `age_s` is the spelling the other four artefacts print, kept identical on
    purpose: one evidence pattern, not five.
    """
    import time

    probe = tmp_path / "age-probe"
    probe.write_bytes(b"x")
    return (f"expected one keyframe under tmp_path, got {written}; a file "
            f"written now reads age_s {time.time() - probe.stat().st_mtime:.0f} "
            f"to the clock write_keyframe prunes by (KEYFRAME_KEEP_S="
            f"{sev_module.KEYFRAME_KEEP_S})")


def test_an_emitting_describe_writes_its_keyframe_under_tmp_path(tmp_path):
    """The end-to-end half: one real describe, and the file lands HERE.

    The twelve files of 2026-09-26 came off exactly this path -- `_do` -> emit
    -> `write_keyframe` -- so the test that proves the fix is the one that
    drives it and then looks for the file. A signature check alone would not:
    `keyframe_dir` could be accepted and ignored.
    """
    store = _Store()
    stage = _stage(tmp_path, store=store)
    _describe(stage)
    stage._drain_rows()
    assert store.rows(SEV_EVENT), "no event row: the describe did not emit"
    written = sorted((tmp_path / "kf").glob("*.jpg"))
    assert len(written) == 1, _keyframe_age_note(tmp_path, written)


def test_the_tripwire_is_seen_to_fail_against_the_old_factory(
        tmp_path, _keyframes_never_default):
    """THE RECEIPT, in the file's own `*_seen_to_fail` idiom.

    `_stage`'s body as it stood before this change, restored verbatim: three
    isolations named in its docstring (`start=False`, `yield_to_speech=False`,
    `pause_enabled=False`) and no `keyframe_dir`. Built that way the stage
    takes the fallback, so the tripwire fires -- which is the guard's own
    failure condition, asserted here as a pass.

    The damage is not part of the receipt. The fixture has already redirected
    the default, so the pre-fix factory exercised here resolves to a path under
    `tmp_path` and the live directory is never named, opened or written. The
    external half -- the whole file run with `_stage` reverted and every
    emitting test red at teardown -- is in the results file.

    The last line disarms the tripwire this test deliberately tripped, so the
    fixture's teardown stays meaningful for this test too: leaving it armed
    would fail this test for the very reason it exists to demonstrate.
    """
    pre_fix = SevStage(_Faces(), client=_Client(), store=_Store(), pose=None,
                       start=False, yield_to_speech=False, onset_enabled=False,
                       pause_enabled=False)
    sentinel = str(tmp_path / "DEFAULT-KEYFRAME-DIR-WAS-REACHED")
    assert _keyframes_never_default == [sentinel], (
        "the pre-fix factory did not reach default_keyframe_dir(), so the "
        "guard above is asserting nothing")
    assert pre_fix.keyframe_dir == sentinel, (
        "the stage did not take the fallback it was built to take")
    del _keyframes_never_default[:]


# =====================================================================
# the ledger surface
# =====================================================================


def test_every_sev_row_kind_is_named_on_the_stages_own_surface(tmp_path):
    """A row kind nobody can find is a row kind nobody reads."""
    events = _stage(tmp_path).describe()["ledger"]["events"]
    for name in (SEV_EVENT, SEV_CALL, SEV_DROPPED, SEV_PAUSED, SEV_RESUMED):
        assert name in events


def test_the_two_non_event_reasons_are_one_spelling_and_not_two():
    """THE WIRE VALUE, ACROSS THE SEAM `perception/row_keys.py:1328` SAYS IS
    NOT THERE -- and the comment above those two names is why this exists.

    `"no_event_line"` and `"model_none"` are written into the `sev_call` row's
    `non_event_reason` and into the `non_event_<reason>` counter keys, and they
    live as THREE independent string literals: `perception/sev.py` (the
    writer), `perception/row_keys.py` (the declared surface) and
    `brain/row_keys.py` (the gateway's mirror). `tests/rules/test_row_keys.py`
    holds the LAST TWO equal automatically, through `MIRRORED`. Nothing held
    the writer's pair to either, so `perception/row_keys.py:1328` -- "named
    once so a reader and a writer spell them alike -- `pcm_sec` against
    `pcm_seconds` (task 34) is what the rule is made of" -- was false of the
    very pair it sits above. This closes that one link; `MIRRORED` closes the
    other, and the brain half is deliberately NOT folded in here.

    THE COMMENT STILL OVERSTATES, AND IS LEFT ALONE ON PURPOSE. "Named once"
    is not what this makes true: the names still exist twice, in two modules,
    and are now only HELD EQUAL. Re-wording it is planning's call, not a test
    file's.

    SEEN TO FAIL, with the mutant that found the hole: change the wire value
    at `perception/sev.py:1506` alone, `"model_none"` -> `"none_said"`. Before
    this assertion existed that left the whole file 41/41 green,
    `tools/row_keys_lint.py` reporting 21 registered files clean and
    `tests/rules/test_row_keys.py` green -- the lint is blind to it BY DESIGN,
    because it compares against the constants, which is the right thing for it
    to do and the reason it cannot see one move. This line is the only thing
    in the tree that goes red on that edit.
    """
    assert (NON_EVENT_NO_LINE, NON_EVENT_SAID_NONE) == (
        SEV_NON_EVENT_NO_LINE, SEV_NON_EVENT_SAID_NONE), (
        "perception/sev.py and perception/row_keys.py disagree on a wire "
        "value that goes into sev_call.non_event_reason")


# DROPPED ON 2026-10-03, AND THE ONE PROPERTY THAT IS NOW UNHELD, NAMED.
# `test_the_results_file_records_part_d` read
# `docs/results/106-sev-describe-cost-and-visibility.md` and asserted that a
# heading and five tokens appeared somewhere in its prose. What it held was
# that a DOCUMENT MENTIONS SOME STRINGS -- not that any code behaves. The rule
# it cited (CLAUDE.md, "the results file is the record") is a rule about where
# this session writes its results down; asserting it in pytest put a prose
# page on a gated code path, so a dated correction to that page -- which
# results pages take routinely -- turns the gate red on a commit whose code
# never changed. Two reads of exactly this shape cost the other box three full
# receipts on 2026-10-03, about 1 h 35 m of box time, all on unchanged code.
#
# NOTHING ABOUT THE CODE IS LOST WITH IT. Every constant in that loop --
# SEV_CALL, NON_EVENT_NO_LINE, NON_EVENT_SAID_NONE, PAUSE_MAX_S -- is a
# module-level import at the top of this file, so a rename or a deletion fails
# COLLECTION of the whole file, which is stricter than a substring surviving
# in prose. Each is also driven, not merely spelled: SEV_CALL off the store's
# own rows and on `describe()`'s surface in the test just above;
# NON_EVENT_NO_LINE and NON_EVENT_SAID_NONE as `filter_event`'s return value,
# as the `non_event_<reason>` counter key and as the row's
# `non_event_reason`; PAUSE_MAX_S as the no-deadline cap in the pause tests.
#
# UNHELD, AND STATED RATHER THAN FAKED, (1): that the results file exists,
# carries the heading `# Task 106 Part D (WRITE half)`, and records this
# part's must-fail receipts. No test here holds that any more, and none
# should -- it is a process obligation on the session, carried by the brief
# and the handoff. A substitute document would be the same fault under
# another name.
#
# (2) WAS UNHELD AND IS NOW HELD, and it is here because the DROP is what
# found it. Taking the prose read away meant asking what it had been catching
# by accident, and the answer was the WIRE VALUES: "no_event_line" and
# "model_none" exist as THREE independent copies -- `perception/sev.py`,
# `perception/row_keys.py`, and `brain/row_keys.py`'s mirror -- with
# `tests/rules/test_row_keys.py`'s MIRRORED holding only the last two equal.
# The deleted read would have gone red on a change to the writer's copy, but
# only as a side effect of a page not having been rewritten alongside it,
# which is not a guard. The guard is
# `test_the_two_non_event_reasons_are_one_spelling_and_not_two` above, driven
# with that same mutant; its docstring carries the evidence.
