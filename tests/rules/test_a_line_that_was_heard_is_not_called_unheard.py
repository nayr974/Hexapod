"""A line that was heard is not called unheard.

Turns 46268, 47117, 47287 and 47306 (the robot's session, unprompted lines
from social turns) have `speech_outcome` `spoken` with 6.7 to 12.1 s played,
and he answered each in words; `l4.words` settled every one `error` -- twice
`no_outcome`, twice `no_audio` -- so under 690 (2) each was unheard: not
charged, its want kept, to be raised again. `bench/heard/shapes.jsonl` is the
four turns' rows as gx10-1 holds them (`bench/heard/shapes_query.py.txt`).

The cause, per turn, on those rows:

* 46268, 47117 (`no_outcome`): 693's expected end is the first audio plus the
  audio counted so far, and the gateway counts a clause's audio at its END.
  Through clause 0 that is the first audio plus nothing, so the follow gave up
  `AUDIO_END_MARGIN_S` after the first PCM while clause 0 was still going out
  (clause 0 ran 3.68 s and 3.08 s past its first chunk; the l4 rows landed
  3.04 s and 3.04 s after it).
* 47287, 47306 (`no_audio`): the driven reply's terminal writes `silent`
  before its first PCM (task 75) and 693 gave that `NO_AUDIO_GRACE_S` (2 s,
  from the 0.41-0.59 s of task 75). The voice's first chunk came 3.25 s and
  3.98 s after the FINAL; the l4 rows landed 2.28 s and 2.20 s after it, with
  clause 0 already requested.

Neither timer knew the gateway was still producing this run's audio. The
gateway now says so (`SpeechOutcomeRecorder.note_producing`, per clause), and
the follow sets no deadline while it is, nor before the last audio it
produced: where the speech outcome becomes `spoken`, the line is spoken and
charged. A line nobody heard stays unheard: `silent` with no audio, a reply
`cancelled` before its audio, a line `cut` by his barge, and audio whose end
never comes.

Each replay runs the rows' own offsets from the FINAL, scaled by `SCALE`,
with l4's timers scaled alike. Days are the rows'; temp-file stores only.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import pathlib
import time
from typing import Any

import pytest
from brain.mind_loop import speech_outcome
from brain.social import l4
from brain.social import rows as social_rows
from brain.store import Store

from tests.rules.test_690_a_remark_it_decided_to_make_is_heard import _Engine
from tests.rules.test_693_an_addition_is_heard_and_a_barged_remark_is_not_called_spoken import _Obs

SESSION = "reachy"
REPO = pathlib.Path(__file__).resolve().parents[2]
SHAPES = REPO / "bench" / "heard" / "shapes.jsonl"
#: The rows' seconds, played at a tenth; l4's timers are scaled alike.
SCALE = 0.1
RUN = "r690-1"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-heard.db") as handle:
        yield handle


def epoch(ts: str) -> float:
    return _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def shapes() -> dict[int, dict[str, Any]]:
    out = {}
    for line in SHAPES.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            out[int(row["turn"]["id"])] = row
    return out


def events_of(shape: dict[str, Any], *, end: str = "spoken") -> list[tuple[float, str, Any]]:
    """The gateway's calls to the recorder, at the rows' offsets from the
    FINAL (the assistant turn's `ts`), in the order the gateway makes them.

    `end`: "spoken" plays the rows as they were; "no_pcm" has the voice give
    nothing for any clause (no `audio.start`, no end); "cancelled" drops the
    reply on his barge with clause 0 requested and no audio yet; "cut" has
    his barge end the audio half-way through clause 0; "lost" plays every
    clause and loses the `audio.end`."""
    final = epoch(shape["turn"]["ts"])
    trace = shape["trace"]
    t0 = epoch(trace["t0_ts"]) - final
    out: list[tuple[float, str, Any]] = []
    for mark in shape["marks"]:
        at = epoch(mark["ts"]) - final
        if mark["outcome"] == "silent":
            out.append((at, "silent", mark))
        elif mark["outcome"] == "spoken" and end == "spoken":
            out.append((at, "audio.end", mark))
    sent_ms = 0
    for n, clause in enumerate(trace["clauses"]):
        out.append((t0 + clause["t_request_ms"] / 1000.0, "producing", True))
        if end == "cancelled":
            #: the clause task is cancelled with it: its `finally` runs.
            out.append((t0 + clause["t_request_ms"] / 1000.0 + 0.5, "cancelled", None))
            out.append((t0 + clause["t_request_ms"] / 1000.0 + 0.5, "producing", False))
            break
        if end != "no_pcm" and n == 0:
            out.append((t0 + clause["t_first_chunk_ms"] / 1000.0, "audio.start", None))
        if end == "cut":
            half = (clause["t_first_chunk_ms"] + clause["t_end_ms"]) / 2000.0
            out.append((t0 + half, "barge", int(clause["audio_seconds"] * 500)))
            out.append((t0 + half, "producing", False))
            break
        out.append((t0 + clause["t_end_ms"] / 1000.0, "producing", False))
        if end != "no_pcm":
            sent_ms += int(round(clause["audio_seconds"] * 1000))
            out.append((t0 + clause["t_end_ms"] / 1000.0, "clause_end", sent_ms))
    return sorted(out, key=lambda e: e[0])


async def replay(rec: Any, store: Any, events: list[tuple[float, str, Any]]) -> None:
    """Play the gateway's side, from the moment the FINAL's turn row exists."""
    while not store.query("turns", where={"run_id": RUN, "role": "assistant"}):
        await asyncio.sleep(0.002)
    origin = time.monotonic()
    obs = _Obs(RUN)
    producing = getattr(rec, "note_producing", None)
    for at, kind, arg in events:
        wait = origin + at * SCALE - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        if kind == "silent":
            rec.note_run_end(obs, "final", run_id=RUN)
        elif kind == "producing":
            #: The pre-fix gateway says nothing here.
            if producing is not None:
                producing(obs, arg, run_id=RUN)
        elif kind == "audio.start":
            rec.note_audio(obs, True, "audio.start", run_id=RUN)
        elif kind == "clause_end":
            rec.note_chunk(obs, run_id=RUN)
            #: the audio's length is on the replay's clock too.
            rec.note_audio_ms(obs, int(arg * SCALE), run_id=RUN)
        elif kind == "audio.end":
            rec.note_audio(obs, False, "audio.end", run_id=RUN, spoken_ms=arg["spoken_ms"])
        elif kind == "cancelled":
            rec.note_cancelled(obs, run_id=RUN, why="barge_in")
        elif kind == "barge":
            rec.note_audio(obs, False, "barge_in", run_id=RUN, spoken_ms=arg)


def follow(monkeypatch, store: Any, shape: dict[str, Any], *,
           end: str = "spoken") -> tuple[dict[str, Any], float]:
    rec = speech_outcome.SpeechOutcomeRecorder(store)
    monkeypatch.setattr(speech_outcome, "RECORDER", rec)
    for name in ("NO_AUDIO_GRACE_S", "AUDIO_END_MARGIN_S", "AUDIO_FOLLOW_S"):
        monkeypatch.setattr(l4, name, getattr(l4, name) * SCALE)
    monkeypatch.setattr(l4, "AUDIO_POLL_S", 0.005)
    row = shape["l4"]

    async def run():
        engine = _Engine(store, [("FINAL", "Ryan, a line of its own, said unprompted.")])
        driver = asyncio.ensure_future(replay(rec, store, events_of(shape, end=end)))
        started = time.monotonic()
        got = await l4.words(engine, store, enabled=True, rest_factor=1.0, asleep=False,
                             hold=None, tts_ok=lambda: True, session_id=SESSION,
                             who=row["who"], why="act", subject="a line of its own",
                             origin=row["origin"], item_why="it wondered",
                             now=epoch(row["ts"]))
        took = time.monotonic() - started
        #: the gateway's side runs to its last row, whenever l4 settled.
        await driver
        return got, took

    return asyncio.run(run())


def l4_row(store: Any) -> dict[str, Any]:
    return [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == social_rows.L4][-1]


def test_the_four_rows_are_the_shapes_named():
    """The fixture is the store's rows: four unprompted lines, each `spoken`
    with its seconds played, each settled `error` by l4, each answered by
    his voice."""
    got = shapes()
    assert sorted(got) == [46268, 47117, 47287, 47306]
    reasons = {tid: s["l4"]["reason"] for tid, s in got.items()}
    assert reasons == {46268: "no_outcome", 47117: "no_outcome",
                       47287: "no_audio", 47306: "no_audio"}, reasons
    for tid, s in got.items():
        assert s["turn"]["speech_outcome"] == "spoken", tid
        assert s["l4"]["outcome"] == "error" and s["l4"]["charged"] is False, tid
        assert [m["outcome"] for m in s["marks"]] == ["silent", "spoken"], tid
        assert s["answer"]["source"] == "voice", tid
        assert 6.7 <= s["turn"]["spoken_ms"] / 1000.0 <= 12.2, tid
        #: l4 settled before the audio's end was written.
        assert epoch(s["l4"]["ts"]) < epoch(s["marks"][-1]["ts"]), tid


@pytest.mark.parametrize("turn_id", [46268, 47117, 47287, 47306])
def test_a_line_whose_speech_outcome_is_SPOKEN_is_spoken_and_CHARGED(
        store, monkeypatch, turn_id):
    """Red before the fix: `error`, `no_outcome` (46268, 47117) or
    `no_audio` (47287, 47306), as on gx10-1."""
    shape = shapes()[turn_id]
    out, _took = follow(monkeypatch, store, shape)
    turn = store.query("turns", where={"run_id": RUN, "role": "assistant"})[0]
    assert turn["speech_outcome"] == "spoken"
    row = l4_row(store)
    assert (out["outcome"], row["outcome"], row["reason"]) == ("spoken", "spoken", ""), row
    assert row["charged"] is True, row
    assert row["heard_ms"] == shape["turn"]["spoken_ms"], row
    #: charged: the next call is weighed by it.
    assert l4.pressure_of(store, social_rows.L4_WORDS,
                          now=epoch(shape["l4"]["ts"]) + 1.0) > 0.0


@pytest.mark.parametrize("end,outcome,reason", [
    ("no_pcm", "error", "no_audio"),
    #: a drop after the terminal's `silent` is not re-marked (ruling 2):
    #: the turn stays `silent`, so the line is `no_audio`.
    ("cancelled", "error", "no_audio"),
    ("cut", "barged", "barged"),
    ("lost", "error", "no_outcome"),
])
@pytest.mark.parametrize("turn_id", [46268, 47306])
def test_a_line_NOBODY_HEARD_stays_unheard(store, monkeypatch, turn_id, end, outcome,
                                           reason):
    """The guard: silent with no audio, cancelled before its audio, cut by
    his barge, or an audio end that never comes -- not charged, settled by
    the timers once the gateway has stopped producing, never by the outer
    bound."""
    shape = shapes()[turn_id]
    out, took = follow(monkeypatch, store, shape, end=end)
    row = l4_row(store)
    assert (out["outcome"], row["outcome"], row["reason"]) == (outcome, outcome, reason), row
    assert row["charged"] is False, row
    assert l4.pressure_of(store, social_rows.L4_WORDS,
                          now=epoch(shape["l4"]["ts"]) + 1.0) == 0.0
    assert took < l4.AUDIO_FOLLOW_S, took


def test_the_GATEWAY_says_a_clause_is_being_produced_from_request_to_finally():
    """The wiring: `VoiceSession._speak` notes production at the clause's
    start and its end in the `finally` every clause end passes through
    (spoken, barged, failed), so a stuck `producing` cannot outlive it."""
    import ast
    import inspect
    import textwrap

    from brain.gateway_voice.session import VoiceSession

    tree = ast.parse(textwrap.dedent(inspect.getsource(VoiceSession._speak)))
    calls: list[tuple[bool, bool]] = []  # (in a finally, the flag)

    def visit(node: ast.AST, in_finally: bool) -> None:
        if isinstance(node, ast.Try):
            for child in [*node.body, *node.handlers, *node.orelse]:
                visit(child, in_finally)
            for child in node.finalbody:
                visit(child, True)
            return
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "note_producing"):
            flag = node.args[1]
            calls.append((in_finally, isinstance(flag, ast.Constant) and flag.value))
        for child in ast.iter_child_nodes(node):
            visit(child, in_finally)

    visit(tree, False)
    assert (False, True) in calls, calls
    assert (True, False) in calls, calls
