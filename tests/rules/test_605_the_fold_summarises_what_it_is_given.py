"""BRIEF 605: the fold summarises what it is given.

Since 11-17, 102 of 239 history folds on gx10-1 returned the prior summary
verbatim though 23 to 40 new turns were in front of the model; 604 refuses
such a fold, so the turns stay, but nothing made the next fold succeed. The
cause, read on the five 11-23 `reachy` echoes rebuilt from their stored rows
and the persisted 579-character summary (Tier A's prompt tokens equal the
ledger's on four of the five; 908 against 916 on the fifth): the prior summary
rode at the FRONT of "the conversation below", in exactly the form the
instruction asked for (ten first-person lines, oldest first), under a budget of
"at most 10 lines". The recap asked for was the one already in front of the
model. Replayed: 5 of 5 echoed again; with the prior summary taken out, 0 of 5;
with the budget raised to 20 lines, 0 of 5, every reply opening with the
prior's ten lines unchanged and the new turns after them. Since 11-17 no fold
whose prior summary ran under nine lines echoed (0 of 12); 102 of 214 at nine
or more did.

The build: the prior summary is the note the new turns EXTEND
(`summary_messages(prior=)`, `SessionHistory.fold_prior`), the turns follow
under their own heading and the instruction comes last and asks about them;
a refused fold's rerun is the new turns ALONE, joined to the summary as a
second block; and at the context's hard edge a refused fold's turns leave the
prompt's history unsummarised, one WARNING with the count, so the reply can
be made.

The recorded fixture (`tests/fixtures/fold_605_recorded.json`) holds the
05:07Z fold's room lines and Tier A's replies (qwen3.8-flash-next on gx10-1,
temperature 0, thinking off) to the two requests this file's first test
builds: the pre-605 shape, which Tier A answered with the prior summary
unchanged, and the 605 shape. The double answers a request by its digest, so
a change to either shape is a fixture to re-record, never a silent pass. To
re-record: run the first test with `HEXAPOD_605_DUMP=<file>` set, send each
dumped request to Tier A, and put the replies under their digests.

Each test here was seen RED on 6a048de4's code (5c3fc599, origin/main).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import pathlib
import time
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context import summary_state_key

from tests.rules.test_604_a_fold_carries_the_turns_it_folds import PRIOR, SILENCE_S, _brain
from tests.rules.test_history import SESSION, say, store  # noqa: F401

FIXTURE = json.loads((pathlib.Path(__file__).resolve().parents[1]
                      / "fixtures" / "fold_605_recorded.json").read_text())

#: The room speech the 05:07Z fold (ledger 7130752) was given, turns 39281 to
#: 39304: the card game Tier A dropped by echoing the 04:41Z summary.
ROOM = FIXTURE["room"]


def digest(messages) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()


def _record(brain) -> None:
    """The fold's model is the recording: each request is answered by Tier A's
    reply to that exact request, and an unrecorded one by the prior summary
    unchanged, so no unrecorded shape can pass."""
    gw = brain.gateway
    replies = FIXTURE["replies"]
    gw.unrecorded = []

    def stream_turn(req):
        if (req.tags or {}).get("consumer") != "history_summary":
            return type(gw).stream_turn(gw, req)
        gw.completions.append(req)
        key = digest(req.messages)
        dump = os.environ.get("HEXAPOD_605_DUMP")
        if dump:
            with open(dump, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"digest": key, "messages": req.messages}) + "\n")
        if key not in replies:
            gw.unrecorded.append(key)
        gw.text = replies.get(key, PRIOR)
        return gw._summary()

    gw.stream_turn = stream_turn


async def _prior_then_room(brain, store, clock) -> None:  # noqa: F811
    """The 04:41Z summary is the region's (adopted, as after the 05:09Z
    restart), the room's lines join it, an exchange follows, the room falls
    quiet and the next seal asks for the fold: of the room's lines."""
    for line in ROOM:
        store.append("turns", {"session_id": SESSION, "role": "user", "text": line,
                               "source": "overheard"}, writer="test")
    await brain.per_turn_seal(SESSION)
    say(store, SESSION, "h-first", "Two elites on the left there.", "reply: good luck.")
    await brain.per_turn_seal(SESSION)
    asked = len(brain.gateway.completions)
    clock.t += SILENCE_S + history_mod.SUMMARY_MIN_INTERVAL_S + 1
    await brain.per_turn_seal(SESSION)
    assert len(brain.gateway.completions) == asked + 1, "one fold, asked in the quiet"


def _seed_prior(store) -> None:  # noqa: F811
    say(store, SESSION, "h-old", "Do we have a plan here?", "reply: not yet.")
    covered = max(r["id"] for r in store.query("turns", where={"session_id": SESSION}))
    store.set("state", summary_state_key(SESSION),
              {"json": {"session": SESSION, "text": PRIOR, "verbatim": [],
                        "upto_row_id": covered, "covered": 779, "chars": len(PRIOR),
                        "at": time.time() - 600, "summaries": 3}},
              writer="test")


def _folded(req) -> list[str]:
    """The room lines a fold's request carried."""
    return [line for line in req.messages[-1]["content"].splitlines()
            if line.startswith("heard in the room: ")]


@pytest.mark.asyncio
async def test_the_reshaped_fold_on_the_recorded_echo_names_the_new_turns(store, monkeypatch):  # noqa: F811
    """The 05:07Z echo's input, the model's recorded replies. Before 605 the
    request put the prior summary at the head of the conversation to recap and
    Tier A handed it back (recorded): refused, nothing learned. Now the turns
    are what the model is asked about and its recap names them."""
    _seed_prior(store)
    brain, clock = _brain(store, monkeypatch)
    _record(brain)
    await _prior_then_room(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    req = brain.gateway.completions[-1]
    assert _folded(req), "the fold was given the room's lines"
    assert brain.gateway.unrecorded == [], "a request shape the fixture never recorded"

    assert region.summaries >= 1 and region.summary != PRIOR, \
        "the fold handed back the prior summary"
    new = [line for line in region.summary.splitlines() if line not in PRIOR.splitlines()]
    assert new, "every line of the summary is the prior's"
    said = " ".join(ROOM).lower()
    named = [w for w in FIXTURE["named"] if w.lower() in region.summary.lower()]
    assert named and all(w.lower() in said for w in named), \
        "the summary names nothing from the turns it folded"
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert not any(line in system for line in _folded(req)), "the turns it folded left"


@pytest.mark.asyncio
async def test_a_refused_folds_rerun_is_not_the_request_that_was_refused(store, monkeypatch):  # noqa: F811
    """The model echoes; the fold is refused (604); the next fold over the same
    turns is not that request again (temperature 0: the same request is the
    same echo). It is the new turns alone, and its block is joined to the
    summary, which it extends."""
    _seed_prior(store)
    brain, clock = _brain(store, monkeypatch)
    brain.gateway.text = PRIOR  # the model hands back what it was given
    await _prior_then_room(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    refused = brain.gateway.completions[-1]
    assert region.summary == PRIOR and brain.history_summary["ok"] is False
    first = region.entries[0].row_id

    brain.gateway.text = "I heard them play a card game and plan a fight."
    rerun_result = await brain.summarise_history(SESSION)
    rerun = brain.gateway.completions[-1]
    assert rerun is not refused
    assert _folded(rerun) == _folded(refused), "the same turns"
    assert rerun.messages != refused.messages, "the rerun is the request that echoed"
    assert PRIOR.splitlines()[0] not in rerun.messages[-1]["content"], \
        "the rerun was handed the summary it echoed"
    assert rerun_result["ok"] is True
    assert region.summary == PRIOR + "\n" + "I heard them play a card game and plan a fight.", \
        "a second block joined to the first"
    assert region.entries[0].row_id > first
    # And the fold after it is the shape that extends the joined summary.
    _text, _upto, _turns = region.begin_summary()
    assert region.fold_prior == region.summary
    region.refuse_summary()


@pytest.mark.asyncio
async def test_at_the_hard_edge_a_refused_fold_frees_the_region_and_the_reply_proceeds(
        store, monkeypatch, caplog):  # noqa: F811
    """At the context's hard edge the reply waits for the fold (600), and an
    echo there had no end: the region could not shrink, so the next request
    could not be made. Now the turns the refused fold was given leave the
    prompt's history without a summary, ONE WARNING carries the count, the
    rows stay whole, and the waiting run goes on."""
    _seed_prior(store)
    brain, clock = _brain(store, monkeypatch)
    brain.gateway.text = PRIOR
    brain._tier_a_max_model_len = 131_072
    brain.engine = SimpleNamespace(last_prompt_tokens={SESSION: 130_500}, max_tokens=1_024)
    assert brain._history_at_hard_edge(SESSION)
    rows_before = len(store.query("turns", where={"session_id": SESSION}))
    caplog.set_level(logging.WARNING, logger="brain.app")

    await _prior_then_room(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    req = brain.gateway.completions[-1]
    folded = _folded(req)
    assert folded and region.summary == PRIOR, "refused: the prior unchanged"

    result = brain.history_summary
    assert result["ok"] is False
    system = brain.assembler.build("x", session_id=SESSION).messages[0]["content"]
    assert not any(line in system for line in folded), "the region was not freed"
    assert "Two elites on the left there." in system, "the turns past the fold stay"
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING
                and "hard edge" in r.getMessage()]
    assert len(warnings) == 1, "one WARNING"
    assert f" {len(folded)} turn(s) left" in warnings[0].getMessage(), "with the count"
    rows_after = len(store.query("turns", where={"session_id": SESSION}))
    assert rows_after == rows_before + len(ROOM) + 2, "the stored rows are whole"
    assert brain._edge_fold is None
    await asyncio.wait_for(brain.await_history(SESSION), 1.0)
