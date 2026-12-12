"""BRIEF 533: a recalled line says whether it was spoken, thought, cut off or
only overheard.

`personality.md` section 7.1 (the transcript reads as a conversation) and
section 8 (the firewalls). Attribution only: nothing about when or how the
robot speaks up changes (decision 191), and no row is rewritten.

STEP 0 (gx10-1, read-only, 2026-11-17; his last 200 turns, `source IN
('voice','web')` on session `reachy`, 2026-11-14T01:06Z on; every one ran
recall and had a block). The `recall` ledger row keeps counts only, so each
block was rebuilt with the live tree's `recall()` over `Store.open_read_only`
(the turn's own vector for the vector leg, hits newer than the turn
dropped): 1,383 hits. His turns 1,057, under `speaker_1`/`speaker_2`/
`speaker_3` (775) or `user` (282), never his name; robot replies 238, all
`assistant` -- spoken 163, unrecorded 34, cancelled 29, cut 11, silent 1;
overheard 19, under `speaker_1`/`speaker_2`; the memory family's own rows 68
(`mark_moment` 41, `note_curiosity` 21, `remember_fact` 6), all
`ledger/memory`; perception 1; robot-path rows (`social` and the rest) 0.

THE WIRING UNDER TEST: `context.history.row_label` is the one labelling;
`SessionHistory._entry` and `context.recall._hydrate_turns` both call it
(recall after `HistorySource.labelled`, the history's own name and track
resolution), recall adds `said_aloud` from `turns.speech_outcome`, and
`_label_ledger` marks the memory family's rows as the robot's own note.
`tools/memory._recall_turns` renders the same `_line`.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm but the ones marked
PIN was SEEN TO FAIL on the pre-533 tree (7eb48782).
"""

from __future__ import annotations

import pytest
from brain.context import recall as recall_mod
from brain.context.history import DEFAULT_ROBOT_LABEL, HistorySource, SessionHistory
from brain.store import Store
from brain.turn import binder as binder_mod

SESSION = "reachy"
#: The history's default robot name (`DEFAULT_ROBOT_LABEL`), which the
#: recall arms render with no `robot_label`; the tool arms pass the live one.
#: BRIEF 971: the robot's name, lower case (`runa`).
ROBOT = DEFAULT_ROBOT_LABEL
LIVE_ROBOT = "Reachy"
EPOCH = "e533"
WRITER = "tests.533"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-533.db") as handle:
        yield handle


_SEQ = iter(range(1, 10_000))


def _row(store, *, role: str, text: str, source: str | None = None,
         speaker: str | None = None, run: str | None = None,
         outcome: str | None = None) -> int:
    seq = next(_SEQ)
    value = {"session_id": SESSION, "role": role, "text": text, "turn_seq": seq,
             "run_id": run}
    if source is not None:
        value["source"] = source
    if speaker is not None:
        value.update(speaker=speaker, speaker_epoch=EPOCH)
    if outcome is not None:
        value["speech_outcome"] = outcome
    return store.append("turns", value, writer=WRITER)


def _bind(store, row_id: int, name: str = "Ryan") -> None:
    (row,) = store.query("turns", where={"id": row_id})
    key = binder_mod.binding_key(row["speaker"], row["speaker_epoch"], row["turn_seq"])
    store.set("speaker_bindings", key, {"name": name, "seq_floor": row["turn_seq"]},
              writer=WRITER)


def _his(store, text: str) -> int:
    row_id = _row(store, role="user", text=text, source="voice", speaker="speaker_1",
                  run=f"r{next(_SEQ)}")
    _bind(store, row_id)
    return row_id


def _lines(store, query: str) -> list[str]:
    result = recall_mod.recall(store, query, embed=None, session_id=SESSION)
    return [ln for ln in result.block.splitlines() if ln.startswith("- ")]


def _one(store, word: str) -> str:
    (line,) = [ln for ln in _lines(store, f"what about the {word} again then") if word in ln]
    return line


# ------------------------------------------------------- one arm per kind


def test_his_turn_is_recalled_under_his_name_not_the_diarizer_tag(store):
    """RED pre-533: `speaker_1 · ...`."""
    _his(store, "the zeppelin tickets are on the fridge")
    line = _one(store, "zeppelin")
    assert " · Ryan · the zeppelin tickets" in line, line
    assert "speaker_1" not in line, line


@pytest.mark.parametrize(("outcome", "said"), [
    ("spoken", "said aloud"),
    ("cut", "cut off before its end"),
    ("cancelled", "never said aloud"),
    ("silent", "never said aloud"),
    (None, "not recorded whether it was said aloud"),
])
def test_a_reply_says_what_became_of_its_audio(store, outcome, said):
    """RED pre-533: every one of these was `assistant · ...`, the same shape."""
    _row(store, role="assistant", text="the marmalade jar is in the pantry",
         run="r-reply", outcome=outcome)
    line = _one(store, "marmalade")
    assert f" · {ROBOT} ({said}) · the marmalade jar" in line, line


def test_a_robot_path_row_shows_the_historys_marker_not_our_directive(store):
    """A `social` row's text is our own instruction to the model. RED pre-533:
    `user · (nothing was said to you ...` -- our directive, under `user`."""
    _row(store, role="user", source="social", run="r-social",
         text="(nothing was said to you; you are choosing to speak first) quokka")
    (line,) = _lines(store, "what about the quokka again then")
    assert f" · {ROBOT} · [spoke first, unprompted]" in line, line
    assert "nothing was said" not in line, line


def test_a_presence_note_is_the_robots_own_note(store):
    """RED pre-533: `user · Ryan just arrived ...`."""
    _row(store, role="user", source="presence", run="r-presence",
         text="Ryan just arrived with a wombat")
    line = _one(store, "wombat")
    assert f" · {ROBOT} (own note, not speech) · Ryan just arrived" in line, line


def test_an_overheard_line_is_heard_in_the_room_never_under_his_name(store):
    """His voice, overheard and bound to him. RED pre-533: `speaker_1 · ...`."""
    row_id = _row(store, role="user", source="overheard", speaker="speaker_1",
                  text="the platypus documentary was good")
    _bind(store, row_id)
    line = _one(store, "platypus")
    assert " · heard in the room · the platypus" in line, line
    assert "Ryan" not in line and "speaker_1" not in line, line


def test_an_overheard_line_during_a_track_is_the_music(store):
    """509's track record, read back through `HistorySource.labelled`."""
    row_id = _row(store, role="user", source="overheard", speaker="speaker_2",
                  text="lights will guide you home narwhal")
    (row,) = store.query("turns", where={"id": row_id})
    store.append("ledger", {"source": "gateway", "json": {
        "event": "overheard.during_track", "session_id": SESSION,
        "turn_seq": row["turn_seq"], "title": "Fix You", "artist": "Coldplay"}},
        writer=WRITER)
    line = _one(store, "narwhal")
    assert ' · the music ("Fix You") · lights will guide' in line, line


def test_a_memory_note_is_marked_as_the_robots_own(store):
    """RED pre-533: `ledger/memory · note_curiosity · ...`, nothing saying whose."""
    store.append("ledger", {"source": "memory", "json": {
        "event": "note_curiosity", "text": "why the axolotl keeps its gills"}},
        writer=WRITER)
    line = _one(store, "axolotl")
    assert line.startswith(f"- {ROBOT} (own note, not speech) · note_curiosity"), line


# ------------------------------------------- one labelling, two renderers


def _history(store) -> list[str]:
    history = SessionHistory(SESSION, block=10_000, robot_label=ROBOT)
    HistorySource(store).refresh(history)
    return [e.line for e in history.entries]


def test_history_and_recall_give_the_same_label_for_the_same_row(store):
    """The history's line and the recalled line open with ONE label, made by
    one function. RED pre-533: recall said `speaker_1`/`assistant`/
    `speaker_1` where the history said `Ryan`/`Reachy`/`heard in the room`."""
    from brain.context.history import row_label

    his = _his(store, "the yak shaving question for dinner")
    over = _row(store, role="user", source="overheard", speaker="speaker_1",
                text="the yodel from the radio")
    _bind(store, over)
    reply = _row(store, role="assistant", text="the yeti answer is no",
                 run=store.query("turns", where={"id": his})[0]["run_id"],
                 outcome="spoken")
    history = _history(store)
    labelled = {int(r["id"]): r for r in HistorySource(store).labelled(
        store.query("turns", where={"id": [his, over, reply]}))}
    for row_id, word in ((his, "yak"), (over, "yodel"), (reply, "yeti")):
        label = row_label(labelled[row_id], robot_label=ROBOT).label
        (hline,) = [ln for ln in history if word in ln]
        assert f"{label}: " in hline, (label, hline)
        assert f" · {label}" in _one(store, word), (label, word)


def test_pin_the_history_lines_bytes_are_unchanged(store):
    """PIN (green before and after): the history's cached region is not moved
    by 533 -- the same bytes for each kind as before it."""
    his = _his(store, "is the kettle on yet")
    over = _row(store, role="user", source="overheard", speaker="speaker_1",
                text="the radio is loud")
    _bind(store, over)
    run = store.query("turns", where={"id": his})[0]["run_id"]
    _row(store, role="assistant", text="It is.", run=run, outcome="cut")
    _row(store, role="user", source="social", run="r-s", text="(speak first) hello")
    _row(store, role="assistant", text="Hello there.", run="r-s", outcome="spoken")
    body = [ln.split(" ", 1)[1] if ln[:2].isdigit() else ln for ln in _history(store)
            if not ln.startswith("[")]
    assert body == ["Ryan: is the kettle on yet", "heard in the room: the radio is loud",
                    f"{ROBOT}: It is.", f"{ROBOT}: [spoke first, unprompted]",
                    f"{ROBOT}: Hello there."], body


def test_pin_the_recall_blocks_cached_prefix_is_not_moved(store):
    """PIN: the block's fixed head, which every recall block opens with."""
    _his(store, "the zeppelin tickets are on the fridge")
    block = recall_mod.recall(store, "what about the zeppelin tickets", embed=None,
                              session_id=SESSION).block
    assert block.startswith(f"{recall_mod.BLOCK_HEADER}\n{recall_mod.BLOCK_GUARD}\n- ")
    assert block.endswith(recall_mod.BLOCK_FOOTER)


# --------------------------------------------- the memory tool's own route


def test_the_memory_tools_conversation_search_gets_the_same_line(store):
    """RED pre-533: `_recall_turns` took no robot name and rendered
    `speaker_1` / `assistant`."""
    from brain.tools import memory

    his = _his(store, "the quince tree needs pruning")
    run = store.query("turns", where={"id": his})[0]["run_id"]
    _row(store, role="assistant", text="the quince can wait a week", run=run,
         outcome="cut")
    counts = {"conversation": 0}
    lines = memory._recall_turns(store, "memory", "quince", SESSION, counts,
                                 robot_label=LIVE_ROBOT)
    assert any(" · Ryan · the quince tree" in ln for ln in lines), lines
    assert any(f" · {LIVE_ROBOT} (cut off before its end) · the quince can" in ln
               for ln in lines), lines


def test_recall_names_the_robot_as_the_history_does():
    """RED pre-533: `recall()` took no robot name."""
    import inspect

    assert "robot_label" in inspect.signature(recall_mod.recall).parameters


def test_the_tool_config_takes_the_apps_history_robot_label():
    """RED pre-533: `ToolsConfig` had no `robot_label`."""
    from types import SimpleNamespace

    from brain.tools.config import ToolsConfig

    resolved = ToolsConfig.resolve(SimpleNamespace(history_robot_label=LIVE_ROBOT), env={})
    assert resolved.robot_label == LIVE_ROBOT
    assert ToolsConfig.from_env({"BRAIN_HISTORY_ROBOT_LABEL": "Reachy"}).robot_label == LIVE_ROBOT
