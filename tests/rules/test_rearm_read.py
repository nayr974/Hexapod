"""TASK 152 item 3: `tools/rearm_read.py` driven to BOTH exits, over real HTTP.

**WHY A REAL SERVER AND NOT A PATCHED OPENER.** The script is stdlib `urllib`
by design -- it may not import `brain`, or it would measure its own tree rather
than gx10-1's running process -- and the one thing that can fail in a re-arm
window is the request itself. A monkeypatched opener would exercise every clause
and never the fetch, which is the shape task 50's dry run had when a 32x32 PNG
stood in for a video payload and the first real frame killed the engine.

**AND THE EXITS ARE THE SUBJECT, NOT THE PRINTOUT.** A gate's verdict gates: 0
CLEAR, 1 a named clause failed, 2 the read could not be taken at all. The third
is separate from the second on purpose, because "I could not look" and "I looked
and it is wrong" are different answers -- the `LoadState`-before-`ActiveState`
lesson, where a gate read "not active" for a unit whose name did not resolve and
started a 27B beside the live engines.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools" / "rearm_read.py"


def _health(*, enabled=True, passed=(10, 14), policy_dropped=0,
            cap=61.25, clamped=(3, 3), kind="follow", who="id:Ryan"):
    """A `/health` pair, shaped like the writers publish it.

    The nesting is the measured one: `social` is
    `{"enabled": …, **MomentTask.describe()}` (`app.py:5260-5266`), the relay
    hangs at `body.gaze_relay` (`app.py:5356`), its policy snapshot nests the
    POLICY object under `policy.policy`, and the budget counters sit at
    `body.motion_detail.head_speed`. Two documents, because the script takes
    two samples and `passed` climbing is the thing it is reading.
    """
    def one(passed_value, clamped_value):
        social = {"enabled": enabled, "ticks": 5, "scored": 2,
                  "looks_raised": 1, "thoughts_raised": 0,
                  "answerer": {"plainer": 0},
                  "moment": {"views_held": 0, "period_s": 24.0,
                             "policy_who": who, "openness": "engaged"}}
        if not enabled:
            social = {"enabled": False,
                      "reason": "BRAIN_SOCIAL_MOMENT=0 or unavailable"}
        return {
            "status": "ok",
            "social": social,
            "body": {
                "gaze_relay": {
                    "running": True,
                    "counters": {"policy_dropped": policy_dropped,
                                 "dropped": 0, "hold_offers": 4},
                    "policy": {"counts": {"passed": passed_value,
                                          "dropped": policy_dropped},
                               "policy": {"kind": kind, "who": who}},
                    "feed": {"condition": "relaying"},
                    "reaching": {"pair": {"open": {"passed": 2, "dropped": 0}}},
                },
                "motion_detail": {"head_speed": {
                    "cap_deg_per_s": cap,
                    "clamped_moves": clamped_value,
                    "peak_refused_deg_per_s": 0.0,
                    "last_reason": "",
                }},
            },
        }
    return one(passed[0], clamped[0]), one(passed[1], clamped[1])


class _Serve:
    """One `/health` on an ephemeral loopback port, answering a queue of docs.

    Allowlisted in `tests/conftest.py` with its reason, as every loopback bind
    in this tree is. The port is ephemeral (`:0`) because a fixed one is a
    collision with whatever else the box is running, and the address is
    `127.0.0.1` explicitly -- never `0.0.0.0`, which would publish this on
    every interface for the length of a test.
    """

    def __init__(self, docs: list[dict]) -> None:
        self.docs = list(docs)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if not self.path.startswith("/health"):
                    self.send_error(404)
                    return
                doc = outer.docs.pop(0) if len(outer.docs) > 1 else outer.docs[0]
                body = json.dumps(doc).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):  # noqa: ARG002
                return

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)

    def __enter__(self) -> str:
        self.thread.start()
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/health"

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5.0)


@pytest.fixture()
def store_path(tmp_path):
    """A store built by `Store`, with `state.mute` written by its own setter.

    Hand-writing the row would be the invented-shape fault; the script reads
    `state` with sqlite3 and must read what the brain's own writer leaves.
    """
    path = tmp_path / "hexapod.db"
    store = Store.open(path)
    #: **`set` TAKES THE ROW'S COLUMNS, NOT THE PAYLOAD.** My first version
    #: passed `{"muted": False}` and the store refused it -- "state has no
    #: column 'muted'" -- which is the store refusing an invented shape at the
    #: writer rather than storing it for a reader to puzzle over. The payload
    #: lives in the `json` column, as `tests/contract/test_store.py:283` has
    #: it, and `state.mute`'s live value is the bare scalar the 2026-09-26 card
    #: plan misread through `.get("muted")` while the mic had been muted eight
    #: hours.
    store.set("state", "mute", {"json": False}, writer="brain.body")
    return path


def _run(url: str, store_path, *extra) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--health-url", url,
         "--store", str(store_path), "--interval-s", "0.01", *extra],
        capture_output=True, text=True, cwd=REPO)


# ----------------------------------------------------------------- exit 0


def test_A_HEALTHY_REARM_READ_EXITS_ZERO_AND_SAYS_WHY(store_path):
    first, second = _health(passed=(10, 14))
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "REARM READ: CLEAR" in got.stdout
    #: The numbers it decided on are in the output, not only the verdict.
    assert "passed 10 -> 14" in got.stdout, got.stdout


def test_EVERY_KEY_IS_PRINTED_WITH_ITS_TYPE_INCLUDING_A_PUBLISHED_NULL(store_path):
    """The whitelist rule's own form: a key loop that prints scalars only read
    `/health.body.mood_push` as ABSENT while it was a published null."""
    first, second = _health()
    first["body"]["gaze_relay"]["last_error"] = None
    second["body"]["gaze_relay"]["last_error"] = None
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 0, got.stdout
    assert "last_error: NoneType = None" in got.stdout, got.stdout
    assert "counters: dict(3)" in got.stdout, got.stdout


# ----------------------------------------------------------------- exit 1


def test_PASSED_NOT_CLIMBING_IS_THE_2026_10_05_SHAPE_AND_IT_FAILS(store_path):
    """The fault the whole re-arm exists to not repeat: a named Follow whose
    frames are all refused, while `/health` says `policy: follow`."""
    first, second = _health(passed=(22, 22))
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "clause 2" in got.stdout and "NOT CLIMBING" in got.stdout
    assert "2026-10-05" in got.stdout, "the output must name the shape"


def test_AN_UNPUBLISHED_COUNTER_IS_NOT_A_ZERO(store_path):
    """`MISSING` and 0 are different answers and the script says which.

    A `.get()` chain yielding None for an absent key is the fault four
    `/health` readers have paid for; here the relay block is gone entirely,
    which is what `BRAIN_GAZE_RELAY=0` leaves.
    """
    first, second = _health()
    for doc in (first, second):
        doc["body"]["gaze_relay"] = None
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "NOT PUBLISHED" in got.stdout and "not the same as zero" in got.stdout


def test_A_CAP_BELOW_THE_EXPLORE_SLEW_FAILS_CLAUSE_THREE(store_path):
    """Every explore goal would be clamped, so the window would measure the
    budget rather than the policy."""
    first, second = _health(cap=9.0)
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "clause 3" in got.stdout and "BELOW the explore slew" in got.stdout


def test_CLAMPING_WHILE_WE_WATCHED_FAILS_AND_NAMES_THE_JOINT(store_path):
    """And it says head.yaw ONLY, because these counters are not motion health:
    `clamped_ticks`, `clamped_moves` and `cap_deg_per_s` are head.yaw's alone
    (`budget.py:207`) and were quoted as general motion counters three times on
    2026-10-13."""
    first, second = _health(clamped=(3, 5))
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "clamped while we watched" in got.stdout
    assert "head.yaw ONLY" in got.stdout, got.stdout


def test_THE_LAYER_OFF_FAILS_WITH_THE_BLOCKS_OWN_REASON(store_path):
    first, second = _health(enabled=False)
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "clause 1" in got.stdout
    assert "BRAIN_SOCIAL_MOMENT=0" in got.stdout


def test_EXPLORE_WITH_THE_KNOB_ON_FAILS_AND_SAYS_WHERE_TO_LOOK(store_path):
    """Explore is the boot state; still Explore with him in the room means the
    roster is not naming him, which is perception's end and not the relay's."""
    first, second = _health(kind="explore", who=None)
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 1, got.stdout
    assert "clause 4" in got.stdout and "the roster is not naming him" in got.stdout


def test_FOLLOW_NONE_IS_NOTED_AND_NOT_A_FAILURE(store_path):
    """`BRAIN_GAZE_POLICY` off is `Follow(None)`, which passes every frame and
    is the behaviour that TRACKS A FACE. A re-arm read on the knob-off robot
    must not report it as broken."""
    first, second = _health(kind="follow", who=None, passed=(10, 14))
    with _Serve([first, second]) as url:
        got = _run(url, store_path)
    assert got.returncode == 0, got.stdout
    assert "Follow(None) passes every frame" in got.stdout


# ----------------------------------------------------------------- exit 2


def test_A_DEAD_HEALTH_ENDPOINT_EXITS_TWO_NOT_ONE(store_path):
    """"I could not look" is not "I looked and it is wrong".

    A gate that reports a refused connection as a failed clause invites the
    reader to go looking for the clause; exit 2 sends them to the service.
    """
    got = _run("http://127.0.0.1:9/health", store_path)
    assert got.returncode == 2, got.stdout
    assert "CLAUSE 0 FAILED" in got.stdout


def test_A_MISSING_STORE_IS_NAMED_AND_NOT_READ_AS_UNMUTED(tmp_path):
    """A query against a path with no file returns a zero that reads clean."""
    first, second = _health()
    with _Serve([first, second]) as url:
        got = _run(url, tmp_path / "nope.db")
    assert got.returncode == 1, got.stdout
    assert "clause 5" in got.stdout and "store could not be read" in got.stdout
