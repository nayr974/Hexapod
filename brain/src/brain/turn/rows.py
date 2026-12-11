"""TASK 48 PART B: the four instruments Part A had to work around.

Pure builders for four `ledger` rows (`source='gateway'`, the same table and
the same source as `run_aborted`, `speech_dropped` and `turn_null_run`), so
the round trip in `tests/rules/test_row_keys.py` can assert
`set(row) == *_WRITES` against the real writer and a reader whose key has no
writer is a test failure rather than a null.

WHAT EACH ONE CLOSES, AND WHAT IT WAS BEFORE (results 48 Part A / A.2):

  `speech_cancelled`   **`audio.cancelled` was a wire frame only**
                       (`gateway_voice/session.py`, `_cancel_tts`): sent only
                       if audio had already started, recorded nowhere. The
                       barge census in Part A had to be assembled from
                       `run_aborted` (n=12) plus `speech_dropped` (n=25)
                       instead, and a barge on an empty floor, a suppressed
                       barge and a `speech_dropped` with a falsy `run_id`
                       still wrote nothing at all.

  `turn_merged`        **a merge had no row** -- there were no merges. Its
                       nearest ancestor, a coalesce, left `" / "` inside the
                       turn text as its ONLY trace, which is why Part A could
                       say "coalescing fired four times in sixteen hours"
                       only by grepping 145 finals for that separator.

  `turn_coalesced`     the same, for the path that still exists.

  `turn_admitted`      **a user turn row's `ts` is its ADMISSION time, not its
                       commit time** -- 31 of 147 user rows sit >150 ms from
                       any final -- so Part A could not order the sequences
                       under study from turn rows and had to build the pair
                       population on `reason=final` `turn_marks` instead.
                       And **`n_present` is recorded nowhere after 01:57Z**
                       (16 rows in the whole store), which makes the merge
                       veto's second witness unauditable. Both ride this row,
                       keyed by the `turns` row id so the join is on an id and
                       not on a timestamp guess.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..row_keys import SYSTEM_SHA_CHARS, TURN_KEY_RUN_ID, system_sha

#: The event names. One constant each, mirrored in `brain/row_keys.py`.
SPEECH_CANCELLED_EVENT = "speech_cancelled"
TURN_MERGED_EVENT = "turn_merged"
TURN_COALESCED_EVENT = "turn_coalesced"
TURN_ADMITTED_EVENT = "turn_admitted"
QUEUED_DROPPED_EVENT = "queued_run_dropped"
#: RESULTS 111 NEXT-SLICE 26. A turn refused admission, and why.
TURN_DROPPED_EVENT = "turn_dropped"


def _words(text: str) -> int:
    return len(text.split())


def build_speech_cancelled_row(
    *,
    session_id: str,
    run_id: str | None,
    socket_id: str,
    reason: str,
    driven: bool,
    was_speaking: bool,
    notified: bool,
    queue_depth: int = 0,
    unspoken_chars: int = 0,
    stamps: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One `audio.cancelled` -- or one cancel that sent none.

    `notified` is the difference between the frame and the row, and it is the
    reason the row exists: the FRAME goes out only when `was_speaking`, so
    every cancel of a reply whose audio had not started was invisible. This
    row is written on every cancel and says which kind it was.

    TASK 93 PART C: `stamps` is the gateway's barge pair -- `barge_decided_ts`,
    `barge_sent_ts` and the measured `barge_decide_to_sent_ms`. It is on THIS
    row as well as on `speech_dropped` because results 83 section 7.6 found
    that of Ryan's two interruptions on 2026-09-24 only one wrote a
    `speech_dropped` row at all: the second reached a floor the brain had
    already closed and left a `speech_cancelled reason='barge_in'` and nothing
    else. Absent, not null, on every cancel that was not this gateway's barge.
    """
    row = {
        "event": SPEECH_CANCELLED_EVENT,
        "session_id": session_id,
        "run_id": run_id,
        "socket_id": socket_id,
        "reason": reason,
        "driven": bool(driven),
        "was_speaking": bool(was_speaking),
        "notified": bool(notified),
        "queue_depth": int(queue_depth),
        "unspoken_chars": int(unspoken_chars),
    }
    if stamps:
        row.update(dict(stamps))
    return row


def build_turn_merged_row(
    *,
    session_id: str,
    run_id: str | None,
    supersedes_run_id: str,
    fragment_seq: int,
    inflight_age_s: float,
    window_s: float,
    max_chars: int,
    joined_text: str,
    fragment_text: str,
    audible: bool,
    speaker: str | None,
    speaker_epoch: str | None,
    bound_name: str | None,
    n_present: int,
    veto: str | None = None,
) -> dict[str, Any]:
    """One continuation folded into the turn already in flight.

    `fragment_seq` counts from 1 for the first fragment MERGED IN (the
    original turn is fragment 0), so the run of eight would write seven of
    these rows. `inflight_age_s` against `window_s` is the whole of the
    staleness decision and both are on the row because `window_s` is
    UNSOURCED (`turn_route.MERGE_WINDOW_S`) and will be retuned.

    `veto` is None on every row this builder writes -- a vetoed merge is not a
    merge -- and is carried so a refusal can be recorded with the identical
    shape by a caller that wants to record one.
    """
    return {
        "event": TURN_MERGED_EVENT,
        "session_id": session_id,
        "run_id": run_id,
        "supersedes_run_id": supersedes_run_id,
        "fragment_seq": int(fragment_seq),
        "inflight_age_s": round(float(inflight_age_s), 3),
        "window_s": float(window_s),
        "max_chars": int(max_chars),
        "joined_chars": len(joined_text),
        "joined_words": _words(joined_text),
        "fragment_chars": len(fragment_text),
        "audible": bool(audible),
        "speaker": speaker,
        "speaker_epoch": speaker_epoch,
        "bound_name": bound_name,
        "n_present": int(n_present),
        "veto": veto,
    }


def build_turn_coalesced_row(
    *,
    session_id: str,
    queued_run_id: str | None,
    active_run_id: str | None,
    queued_age_s: float,
    joined_text: str,
    incoming_text: str,
    capped: bool,
    speaker: str | None,
    speaker_epoch: str | None,
) -> dict[str, Any]:
    """The `" / "` join, with a row under it at last.

    `capped` says the join hit `QUEUE_COALESCE_MAX_CHARS` and the HEAD of the
    text was dropped -- the one thing the `" / "` in the turn text could never
    tell anybody, because what it dropped is not in the text it left behind.
    """
    return {
        "event": TURN_COALESCED_EVENT,
        "session_id": session_id,
        "queued_run_id": queued_run_id,
        "active_run_id": active_run_id,
        "queued_age_s": round(float(queued_age_s), 3),
        "joined_chars": len(joined_text),
        "joined_words": _words(joined_text),
        "incoming_chars": len(incoming_text),
        "capped": bool(capped),
        "speaker": speaker,
        "speaker_epoch": speaker_epoch,
    }


def build_queued_dropped_row(
    *,
    session_id: str,
    dropped_run_id: str,
    barge_run_id: str | None,
    reason: str,
    queued_age_s: float,
    text: str,
    trigger: str | None = None,
    via: str | None = None,
    client_msg_id: str | None = None,
) -> dict[str, Any]:
    """A queued reply to an EARLIER turn, killed by the newest utterance.

    Results 48 Part A section 4: **6 of the 12 barge aborts were followed 1 ms
    later by a `runs` PENDING row for the promoted queued turn**, and the
    reply that started then answered material the person had already talked
    past -- 12,320 ms of it once. `_finalize` defaults `promote=True` and
    `body/server.py`'s `chat.abort` passed no override, so a barge did not
    merely fail to cancel the queued turn, it STARTED it.

    `barge_run_id` is the run the person interrupted, which the dropped run's
    own `run_aborted` row cannot carry -- that row is about the dropped run.
    Without it a queue-drop and an age-cap drop are the same row with a
    different reason string, and the pair above is not reconstructable.
    """
    return {
        "event": QUEUED_DROPPED_EVENT,
        "session_id": session_id,
        "dropped_run_id": dropped_run_id,
        "barge_run_id": barge_run_id,
        "reason": reason,
        "queued_age_s": round(float(queued_age_s), 3),
        "text_chars": len(text),
        "text_words": _words(text),
        "trigger": trigger,
        "via": via,
        "client_msg_id": client_msg_id,
    }


#: The reason a turn was dropped: either the gate's own name or this, which is
#: the one reason that is not a gate. Spelled once because a reader counting
#: empty drops selects on it.
DROPPED_EMPTY_REASON = "empty"


def build_turn_dropped_row(
    *,
    session_id: str,
    reason: str,
    phase_idle: bool,
    text: str,
    trigger: str | None = None,
    via: str | None = None,
    client_msg_id: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """A turn that was refused admission. **A DROP THAT LEAVES NO ROW CANNOT BE
    COUNTED**, and until 2026-09-25 none of them did.

    Both paths that drop a turn emitted only the null-run ack, which goes to the
    one client and is written nowhere, so "how often is a turn dropped, and
    why" had no query at all. The gate drops have been silent since they were
    written; the empty-final drop was silent from the moment it existed.

    `reason` is the gate's own name, or `empty` (`DROPPED_EMPTY_REASON`) for the
    one reason that is not a gate. `phase_idle` separates the two empty-final
    paths, which is the distinction that made next-slice 26 invisible: the
    in-flight path refused an empty final from the start, and the idle path
    started a run for one, and nothing recorded either.

    **336: `run_id` IS THE TURN'S KEY AND NOT A RUN THAT HAPPENED.** The id is
    minted by `RunEngine.submit` before the gate chain runs, so the two other
    rows this turn causes -- the shadow `social.decision` row and the
    `social.addressing` transition -- carry the same value and the three join
    by key. A dropped turn never starts its run, so the id is in NO `runs`
    row: that is the honest reading ("this turn had no run of its own") and it
    is distinguishable from null, which here would mean the writer was handed
    nothing. Results 334 finding 3 had to join these rows by timestamp, and a
    two-second window was wrong on 93% of the asks.

    TEXT IS A LENGTH, NEVER THE TEXT. A dropped turn is still Ryan speaking, so
    this row carries `text_chars` and `text_words` like every other row on this
    source, and the words themselves stay in the store's own `turns` table --
    where, for a dropped turn, there is no row at all.
    """
    return {
        "event": TURN_DROPPED_EVENT,
        "session_id": session_id,
        "reason": reason,
        "phase_idle": bool(phase_idle),
        "text_chars": len(text),
        "text_words": _words(text),
        "trigger": trigger,
        "via": via,
        "client_msg_id": client_msg_id,
        TURN_KEY_RUN_ID: run_id,
    }


def build_turn_admitted_row(
    *,
    session_id: str,
    run_id: str,
    turn_id: int,
    turn_seq: int,
    admitted_ts: float,
    commit_ts: float | None,
    commit_source: str,
    n_present: int,
    n_present_fresh: bool,
    room_age_s: float | None,
    trigger: str | None,
    via: str | None,
    speaker: str | None,
    speaker_epoch: str | None,
    merged_fragments: int = 0,
) -> dict[str, Any]:
    """The user turn row's missing two halves, on an id-joinable row.

    `commit_ts` is the gateway's own commit mark in wall-clock seconds and
    `commit_source` says where it came from -- `gateway` (this process saw the
    endpointer commit), `body` (the submitter sent one) or `none`. **`none` is
    the deployed path today**: the microphone is `drive=0`, the turn reaches
    the brain as the Pi's `chat.send` over `/robot`, and that frame carries no
    commit time. A null here therefore means "the submitter did not supply
    one", which is a fact about the submitter and is on the row as one --
    rather than the 31-of-147 silent skew Part A had to route around.

    `n_present` is `gates.n_present_from`'s answer AS THE GATE READ IT, with
    `n_present_fresh` saying whether it came from a fresh snapshot or from the
    blind fallback of 1 -- the same integer, not the same fact. It is the
    merge veto's second witness and it is unauditable without this field.
    """
    skew = None if commit_ts is None else round((admitted_ts - commit_ts) * 1000.0, 1)
    return {
        "event": TURN_ADMITTED_EVENT,
        "session_id": session_id,
        "run_id": run_id,
        "turn_id": int(turn_id),
        "turn_seq": int(turn_seq),
        "admitted_ts": round(float(admitted_ts), 3),
        "commit_ts": None if commit_ts is None else round(float(commit_ts), 3),
        "commit_source": commit_source,
        "commit_to_admit_ms": skew,
        "n_present": int(n_present),
        "n_present_fresh": bool(n_present_fresh),
        "room_age_s": None if room_age_s is None else round(float(room_age_s), 3),
        "trigger": trigger,
        "via": via,
        "speaker": speaker,
        "speaker_epoch": speaker_epoch,
        "merged_fragments": int(merged_fragments),
    }


__all__ = [
    "FINISH_ABORTED_FIRST_CLAUSE",
    "QUEUED_DROPPED_EVENT",
    "REQUEST1_FINISH_REASON",
    "SPEECH_CANCELLED_EVENT",
    "TOOL_DELTAS_DROPPED",
    "TOOL_DELTAS_SEEN",
    "TURN_ADMITTED_EVENT",
    "TURN_COALESCED_EVENT",
    "TURN_DROPPED_EVENT",
    "TURN_MERGED_EVENT",
    "TURN_REQUEST_EVENT",
    "COMMIT_TO_SUBMIT_EVENT",
    "COMMIT_TO_SUBMIT_SPAN_LEGS",
    "TURN_REQUEST_WRITES",
    "body_sha",
    "DROPPED_EMPTY_REASON",
    "build_queued_dropped_row",
    "build_speech_cancelled_row",
    "build_turn_admitted_row",
    "build_turn_coalesced_row",
    "build_turn_merged_row",
    "build_turn_request_row",
    "TURN_REQUEST_ROOM_BLOCK",
    "TURN_REQUEST_BID_CAUSE",
    "TURN_REQUEST_WORD_BIAS",
    "TURN_REQUEST_CHOICE_PRESENT",
    "TURN_REQUEST_FRAME_DROPPED",
    "TURN_REQUEST_ITEM_PRESENT",
    "TURN_REQUEST_NOTICED",
    "TURN_REQUEST_SIGHTINGS",
    "PROMPT_TEXT_EVENT",
    "REPLAY_SESSIONS",
    "TURN_REQUEST_TAIL",
    "TURN_REQUEST_TOOLS_SHA",
    "build_prompt_text_row",
    "message_key",
    "replay_request",
    "secret_shaped",
    "tail_record",
    "tools_digest",
    "digest",
]


# =====================================================================
# TASK 73 PART A: the two fields the refutation named, and the request
# record that makes the next reconstruction a replay.
# =====================================================================
#
# A.1. The ledger could not tell a turn where the model NEVER ASKED for a
# tool from a turn where the loop was STOPPED FROM ASKING: `iterations 0,
# calls 0` is the same row for both, and on the `first_clause_hold` path
# request 1 is aborted at the clause boundary, so its usage block never
# arrives and its finish reason is lost. Five of Ryan's lookup questions on
# 2026-09-23 08:07-08:16Z answered with a promise and no call, and the rows
# (`tools_offered 9, iterations 0, calls 0, ms 0`) cannot say which of the
# two shapes each one was.
#
# A.2. `docs/results/73` Part B established that THE REQUEST BODIES WERE
# NEVER RECORDED: zero ledger rows match `"messages"`, `"tools":`,
# `"system"` or `"prompt":` (positive controls on the same reader, 3,616 and
# 19,623). So Part C had to RECONSTRUCT the failing request instead of
# replaying it, and the reconstruction has a permanent fidelity floor --
# `turns.py:34`'s per-turn `system_context` directive is "model-visible,
# never persisted". `build_turn_request_row` is that floor removed.
#
# THE PRIVACY RULE, WHICH IS THE SAME ONE THE TTS TIMING LINES AND THE CLIP
# LEDGER FOLLOW (CLAUDE.md, the secrets bullet). Where the text is RYAN'S --
# his turns, the conversation, recall content -- the row carries a LENGTH
# and a HASH and never the text. Where it is OURS -- the tool names, the
# per-turn directive when its author says it is ours -- the text may be
# recorded. The system message is his by this rule even though most of its
# bytes are ours, because the history region and the recall block are inside
# it; it is hashed with `row_keys.system_sha`, the same one recipe the
# gateway's own row uses, so the two are comparable.
#
# BRIEF 724 AMENDS THIS (decision 107 ended the privacy rule): the request's
# text now rides `tail` and the `prompt_text` row, so a past request replays
# exactly; every OTHER field keeps the length-and-hash shape described here.

#: A.1 FIELD 1, ON THE `tool_loop` ROW. How many `ToolCallDelta`s reached
#: `engine._consume` in this turn AT ALL, and how many of those were thrown
#: away because `run.tool_specs` was falsy at the moment they landed (the
#: tool loop's final tools-free request, or a Tier A invention on a turn
#: that offered nothing -- `_consume`'s `else` branch).
#:
#: **THE DROPPED COUNT IS THE WHOLE POINT AND IT IS THE ONE A NAIVE
#: IMPLEMENTATION GETS WRONG.** A counter incremented inside
#: `if run.tool_specs:` reads 0 for a delta that arrived and was discarded,
#: which is exactly the state it exists to distinguish from "no delta ever
#: came". `seen` is incremented at the TOP of the branch, before the test.
#:
#: `seen == 0` with `tools_offered > 0` is "the model never asked". `seen >
#: calls` is "it asked and something here did not carry the ask".
TOOL_DELTAS_SEEN = "tool_deltas_seen"
TOOL_DELTAS_DROPPED = "tool_deltas_dropped"

#: A.1 FIELD 2, ON THE `tool_loop` ROW. The FIRST request of the turn, as
#: the wire ended it: `stop`, `length`, `tool_calls`, whatever else the
#: engine says -- or `aborted:<reason>` when this engine closed the stream
#: itself, which on the hold path it does at the first clause boundary.
#:
#: `None` means no finish reason was in hand: a provider that sent none, a
#: gateway double that does not resolve `ledger_extra`, or a turn that never
#: issued a request. `None` is NOT `stop`; a reader must be able to tell
#: "the model stopped" from "nobody recorded why it stopped", which is the
#: precise ambiguity this field was added to end.
REQUEST1_FINISH_REASON = "request1_finish_reason"

#: The abort's own reason, spelled once. `first_clause_hold` closes request
#: 1's HTTP stream on the delta that completes the first clause
#: (`engine._one_request`, `stop_at_first_clause`), and a closed stream is a
#: disconnected client -- there is no `finish_reason` chunk to read, because
#: the engine never sent one. The turn engine is the only witness and this
#: is what it saw.
FINISH_ABORTED_FIRST_CLAUSE = "aborted:first_clause"

#: A.2. One row per request the turn engine sends, `source='gateway'`, on
#: the same `run_id` as the turn's other rows.
TURN_REQUEST_EVENT = "turn_request"

#: BRIEF 667: one row per run at its first request, `source='gateway'`: the
#: commit (the run's start, its PENDING row) to the request leaving, `ms`.
#: The console's `commit_to_submit` series reads it.
COMMIT_TO_SUBMIT_EVENT = "commit_to_submit"

#: BRIEF 896: the `commit_to_submit` legs that PARTITION the row's
#: `admitted_ms` (the turn's admission -- its `turn_admitted` row -- to its
#: first `turn_request` row's append), in the order the run passes through
#: them. One monotonic stopwatch, each leg ends where the next begins, so
#: their sum is the span (each is rounded to 0.1 ms). The 667 legs beside them
#: (`recall_ms`, `invited_ms`, `embed_ms`, `build_ms`) keep their meanings and
#: overlap these: invited and embed run on threads beside recall's wait.
#:   admit_ms          the admission's own rows and reads before recall starts
#:                     (the `turn_admitted` row, the name fixup, the speaker
#:                     label, the frames, the early lookups' starts)
#:   recall_wait_ms    the turn's wait on recall (`_prepare_recall`)
#:   late_wait_ms      the wait on the lookup that started early (645's kept
#:                     result and its subject embed) after recall
#:   invited_wait_ms   the wait on the invited reads after recall
#:   presence_wake_ms  the dwell wake's answering half
#:   history_gate_ms   the fold at the hard edge the turn waits behind
#:   setup_ms          the stream's own setup (tool specs, the recovery
#:                     wrapper) up to the live reads
#:   ahead_ms          the live reads taken ahead on a worker thread
#:                     (`assembler.take_ahead`; a lock an off-loop reseal
#:                     holds is waited for here)
#:   assemble_ms       the prompt's build and the request's shape
#:   request_row_ms    the speculation's claim and the `turn_request` row,
#:                     built and handed to the store's writer
#:   writer_queue_ms   that row's wait in the store writer's queue (BRIEF
#:                     798b: the row is written off the loop, behind every
#:                     write queued before it; the request has left by then)
#:   request_write_ms  the row's own write (its `prompt_text` rows, then it)
COMMIT_TO_SUBMIT_SPAN_LEGS = (
    "admit_ms", "recall_wait_ms", "late_wait_ms", "invited_wait_ms",
    "presence_wake_ms", "history_gate_ms", "setup_ms", "ahead_ms",
    "assemble_ms", "request_row_ms", "writer_queue_ms", "request_write_ms",
)

#: TASK 104 ITEM 4, THE GROUNDING FIELD. One object, four numbers, no text:
#: the `## Room model (live)` block that went into THIS request and the
#: `Scene (vlm, ...)` line inside it, each as a character count and a hash.
#:
#: WHY IT IS ONE FIELD WITH THE SCENE SPLIT OUT, which is a correction to the
#: shape the brief asked for. `render_room` is NEVER empty -- every one of its
#: paths returns at least `## Room model (live)` plus a sentence, including
#: the four blind ones -- so `chars` on the whole block is non-zero on
#: essentially every turn and on its own separates nothing. The line that IS
#: often absent is the Scene line: `blocks._gist_line` withholds it on four
#: distinct conditions (no gist fold, empty text, an unreadable `ts`, a gist
#: past `GIST_MAX_AGE_S` 180 s, against the block's own 360 s freshness
#: window), and that line is the whole of what a scene claim could be
#: grounded IN. So the block's presence and the scene's presence are two
#: different questions and the field answers both.
#:
#: `scene_chars 0` with `chars > 0` is "the robot was shown the room and NOT
#: told what the camera saw". Joined on `run_id` to "and it did not look" --
#: no `tool_calls` row with `name = 'camera'` for that run, or `tool_loop.calls
#: = 0` for the coarser question -- that is the CONFAB predicate, answerable
#: after the fact for the first time.
#:
#: NOT `tools`. That key is on THIS row and holds the names the registry
#: OFFERED, not the ones the model asked for; a reader who mistook it for the
#: second would be counting turns where the camera was withheld. (Written
#: wrong once in this comment on 2026-09-25 and corrected before the commit --
#: the key-that-does-not-exist fault, in prose.)
TURN_REQUEST_ROOM_BLOCK = "room_block"

#: BRIEF 463 (5): the subconscious's "Just noticed:" line THIS request
#: carried, as the fitted tail kept it: `{"text", "strength", "ledger_id"}`
#: (the thought's own `ledger` row, `source='route'`), or None when the tail
#: carried none. Text, because the line is the robot's own thought.
TURN_REQUEST_NOTICED = "noticed"

#: BRIEF 556: the bid's cause line THIS request carried
#: (`assembly.BID_CAUSE_SLOT`, `last_bid.line`): `{"at", "state", "text"}` --
#: the kept act's `ts`, its `last_bid` state and the line -- or None when the
#: tail carried none. Text, because the line is the robot's own reason.
TURN_REQUEST_BID_CAUSE = "bid_cause"

#: BRIEF 720 (3): the camera lines THIS request carried and what his
#: corrections closed: `{"happening_ids": [ledger ids of the scene events
#: that rode], "closed": {"ids", "stems", "by"} or None}`, or None when no
#: room block rode. Ids and words, so a correction can be read back and the
#: closure audited (`social.sight_close`).
TURN_REQUEST_SIGHTINGS = "sightings"

#: BRIEF 724 (2): A PAST TURN IS REPLAYED EXACTLY. Before it, the row kept role,
#: length and sha per message and the engine's log keeps no text, so no past
#: request could be rebuilt byte for byte (717's bench sent a prompt the robot
#: never sent and nobody could tell). Now:
#:
#:   * the SEALED PREFIX -- the system message, ~80-120 KB, the same bytes
#:     until the history re-seals -- is stored ONCE by its sha (the sha the
#:     row's `messages[0]` already carries) on a `prompt_text` row, the first
#:     time a request carries it; the tool definitions likewise, by
#:     `tools_sha`;
#:   * each request's TAIL -- every message after the system message -- rides
#:     its own row under `tail`, as `{"keep": n, "messages": [...]}`: the first
#:     `n` are the previous request's of the same run (a continuation or a
#:     tool round only appends), so a request pays for what is new.
#:
#: `replay_request` puts them back together; `body_sha` is the check.
#: NEVER A SECRET: decision 107 lets a row carry his words and the robot's,
#: and nothing in the prompt is meant to carry a key, but a tool result or a
#: file could; text that looks like one (`secret_shaped`) is WITHHELD, the row
#: says so, and that request is rebuilt rather than replayed.
PROMPT_TEXT_EVENT = "prompt_text"
#: THE SESSIONS WHOSE TEXT IS KEPT (planning, 724's amend): the live session
#: only, about 17 MB a day. Every other session's requests (`reachy-iv`, the
#: inner life's tool loops, ~11 MB a day of tail alone) keep their shas, and a
#: bench replaying one says `rebuilt`. Nothing deletes these rows.
REPLAY_SESSIONS = frozenset({"reachy"})
TURN_REQUEST_TAIL = "tail"
TURN_REQUEST_TOOLS_SHA = "tools_sha"
#: What a withheld text's field says.
SECRET_WITHHELD = "secret-shaped"

#: Key-shaped strings, by the issuers' own prefixes and the PEM header. A
#: match withholds the text; it is a guard, not a scanner of anything stored.
_SECRET_PATTERNS = tuple(re.compile(p) for p in (
    r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}",
    r"\bhf_[A-Za-z0-9]{30,}",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    r"\bgithub_pat_[A-Za-z0-9_]{40,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"\bAIza[0-9A-Za-z_-]{35}\b",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{24,}",
    r"(?i)\b(?:api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?[A-Za-z0-9._~+/-]{20,}",
))
#: BRIEF 722: the console's word-list entries THIS request carried
#: (`[{"text", "strength"}]`), or None. The ids and strings themselves are in
#: `sampling` (`logit_bias`, `bad_words`), as sent.
TURN_REQUEST_WORD_BIAS = "word_bias"
#: BRIEF 962 (b): whether the directive's closing instruction (a social
#: frame's choice, `l4.frame_closing`) ended the directive this request
#: carried: True or False, None when the directive asked for none.
TURN_REQUEST_CHOICE_PRESENT = "choice_present"
#: BRIEF 962b: whether the item's point (`l4.frame_point`) rode in the
#: directive (None: it carried no item), and the names of the frame's units
#: the tail's cut dropped (`[]` when none).
TURN_REQUEST_ITEM_PRESENT = "item_present"
TURN_REQUEST_FRAME_DROPPED = "frame_dropped"

#: Every key `build_turn_request_row` writes. A reader names one of these or
#: it names nothing -- `pcm_sec`/`pcm_seconds` and
#: `present_duration_s`/`present_s` were both a reader and a writer each
#: spelling their own string.
TURN_REQUEST_WRITES = frozenset({
    "event", "run_id", "session_id", "request_index", "tier", "body_sha",
    "system_sha", "directive", "directive_chars", "directive_sha",
    "tools", "tool_count", "thinking", "thinking_budget", "max_tokens",
    "temperature", "continue_final_message", "stop", "priority",
    "messages", "history_row_ids", "history_run_ids", "fold",
    # TASK 94 A.1.
    "sampling",
    # TASK 104 ITEM 4, added 2026-09-25. A contract change: every row written
    # from that restart carries this key and no row before it does, so a
    # window spanning it branches on KEY PRESENCE, never on a zero `chars`
    # (which is a real state -- a warm, or a block the tail budget trimmed).
    TURN_REQUEST_ROOM_BLOCK,
    # BRIEF 463 (5), added 2026-11-12: a window spanning it branches on key
    # presence; None is "no line", a real state.
    TURN_REQUEST_NOTICED,
    # BRIEF 556, added 2026-11-18: key presence, None is "no line".
    TURN_REQUEST_BID_CAUSE,
    # BRIEF 720: key presence; None is "no room block rode".
    TURN_REQUEST_SIGHTINGS,
    # BRIEF 724, added 2026-12-01: key presence; a row before it has neither,
    # and its request can only be rebuilt, never replayed.
    TURN_REQUEST_TAIL, TURN_REQUEST_TOOLS_SHA,
    # BRIEF 722, added 2026-12-01: key presence, None is "no list".
    TURN_REQUEST_WORD_BIAS,
    # BRIEF 962, added 2026-12-11: key presence; None is "no choice asked".
    TURN_REQUEST_CHOICE_PRESENT,
    # BRIEF 962b, added 2026-12-11: key presence.
    TURN_REQUEST_ITEM_PRESENT, TURN_REQUEST_FRAME_DROPPED,
})


def digest(text: object) -> str | None:
    """`SYSTEM_SHA_CHARS` hex of the SHA-256 of `text`. `None` for `None`.

    The same width as `row_keys.SYSTEM_SHA` for the same reason: 64 bits is
    past collision at the handful of distinct strings this brain renders in
    a day, and sixteen characters is a thing a person compares by eye.

    `None` in is `None` out, and that is not the hash of the empty string: a
    request that carried no directive did not render one, and a reader must
    be able to tell that from one that rendered nothing.
    """
    if text is None:
        return None
    if not isinstance(text, str):
        text = json.dumps(text, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:SYSTEM_SHA_CHARS]


def _message_digest(message: Any) -> dict[str, Any]:
    """One message as role, length and hash. **Never its text.**

    This is the privacy rule at the only place it can be enforced: the
    engine cannot know which message is Ryan's and which is ours, so every
    message is treated as his. `chars` is the rendered length -- the
    `json.dumps` length for the content-parts (image) shape, so an image
    turn is a number rather than an exception.
    """
    role = (message.get("role") if isinstance(message, Mapping)
            else getattr(message, "role", None))
    content = (message.get("content") if isinstance(message, Mapping)
               else getattr(message, "content", None))
    if content is None:
        rendered = ""
    elif isinstance(content, str):
        rendered = content
    else:
        rendered = json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)
    return {"role": role, "chars": len(rendered), "sha": digest(rendered)}


def body_sha(
    *,
    tier: str,
    messages: Any,
    tools: Any,
    max_tokens: int | None,
    temperature: float | None,
    stop: Any,
    priority: int,
    thinking: bool,
    thinking_budget: int | None,
    continue_final_message: bool,
    #: TASK 94 A.1. The sampling fields the request SET, `{}` or `None` when
    #: it set none -- which is every request this brain has ever sent, so the
    #: payload below and every digest already on the ledger are unchanged.
    #: They are folded in only when present for exactly that reason: a sha
    #: that moved for every row would end the comparability it exists for.
    sampling: Mapping[str, Any] | None = None,
) -> str:
    """The fingerprint of the WHOLE request body, not just its system half.

    `gateway._body` is a pure function of `(TierConfig, TurnRequest,
    stream)`, so these fields plus the tier are the body: a rebuild that
    hashes to this value IS the request, and one that does not is a
    reconstruction that has not been checked. That check is the difference
    between Part C replaying the failing request and Part C guessing at it.

    `model` and `stream` are left out deliberately -- they come from the
    tier config and the call site, not from the turn -- and `tier` is on the
    row so the config can be named.
    """
    payload = {
        "tier": tier,
        "messages": list(messages or ()),
        "tools": list(tools or ()),
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stop": list(stop or ()),
        "priority": priority,
        "thinking": bool(thinking),
        "thinking_budget": thinking_budget,
        "continue_final_message": bool(continue_final_message),
    }
    # `_body` writes each of these only when it is not None, so the digest
    # hashes exactly what went on the wire and nothing that did not.
    payload.update({k: v for k, v in (sampling or {}).items() if v is not None})
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:SYSTEM_SHA_CHARS]


def build_turn_request_row(
    *,
    run_id: str,
    session_id: str,
    request_index: int,
    tier: str,
    messages: Any,
    tools: Any,
    max_tokens: int | None,
    temperature: float | None,
    stop: Any,
    priority: int,
    thinking: bool,
    thinking_budget: int | None,
    continue_final_message: bool,
    directive: str | None,
    directive_is_ours: bool,
    #: TASK 94 A.1. `TurnSampling.as_request_kwargs()` -- the sampling fields
    #: this request SET, which is `{}` on every request this brain sends today
    #: (the `BRAIN_TURN_*` knobs are unset). Defaulted so the twenty-odd
    #: callers in the tests that predate it are unchanged.
    sampling: Mapping[str, Any] | None = None,
    history_row_ids: Sequence[int] = (),
    history_run_ids: Sequence[str | None] = (),
    fold: Mapping[str, Any] | None = None,
    #: TASK 104 ITEM 4. The room-and-scene block's length and hash as the
    #: FITTED tail carried it into this request, and the same for the Scene
    #: line inside it. Defaulted so every caller that predates the field is
    #: unchanged, and so a request assembled with no `live` source (the prefix
    #: warm, a test) reads a plain "no block was rendered".
    room_chars: int = 0,
    room_sha: str | None = None,
    scene_chars: int = 0,
    scene_sha: str | None = None,
    #: BRIEF 463 (5): the line the fitted tail carried, or None.
    noticed: Mapping[str, Any] | None = None,
    #: BRIEF 556: the bid's cause line the fitted tail carried, or None.
    bid_cause: Mapping[str, Any] | None = None,
    #: BRIEF 720 (3): the camera lines the fitted tail carried, or None.
    sightings: Mapping[str, Any] | None = None,
    #: BRIEF 724 (2): `tail_record`'s record for this request (the engine
    #: holds the run's previous keys), or None: not kept (a session outside
    #: `REPLAY_SESSIONS`, or a caller that predates 724).
    tail: Mapping[str, Any] | None = None,
    #: BRIEF 722: the word-list entries the request carried, or None.
    word_bias: Sequence[Mapping[str, Any]] | None = None,
    #: BRIEF 962 (b): `AssembledContext.choice_present`, or None.
    choice_present: bool | None = None,
    #: BRIEF 962b: `AssembledContext.item_present` and `.frame_dropped`.
    item_present: bool | None = None,
    frame_dropped: Sequence[str] = (),
) -> dict[str, Any]:
    """Enough to rebuild this request's body exactly, and nothing else.

    WHAT A REBUILD NEEDS, AND WHY EACH ONE IS HERE:

      `body_sha`      the check. A reconstruction either hashes to this or
                      it is not the request.
      `system_sha`    `row_keys.system_sha(messages, tools)`, the SAME
                      recipe the gateway's own row uses, so a turn's row and
                      its call's row are comparable without a second hash.
      `directive`     the per-turn `system_context`. `turns.py:34` calls it
                      "model-visible, never persisted" and that sentence is
                      the fidelity floor this field removes -- **when it is
                      ours**. See `directive_is_ours`.
      `tools`         the NAMES, in the order they were offered. Ours, so
                      verbatim. The full definitions are the registry's and
                      are rebuilt from it; the names plus `tool_count` are
                      what says which registry state this request saw.
      the flags       `thinking`, `thinking_budget`, `max_tokens`,
                      `temperature`, `sampling`, `stop`, `priority`,
                      `continue_final_message` -- every other field
                      `gateway._body` reads. `sampling` is task 94's
                      `top_p`/`top_k`/`min_p`/`presence_penalty`/`seed`, empty
                      on every request sent so far, and it is on this row for
                      the same reason `temperature` is: `_body` reads it, so a
                      rebuild that did not have it would not be the request.
      `messages`      role, length and hash per message, in order. His text,
                      so never the text. It is what lets a rebuild be
                      checked message by message rather than only in total.
      `room_block`    TASK 104 ITEM 4. The room-and-scene block the model was
                      shown, as presence and identity only: `chars`/`sha` for
                      the whole block and `scene_chars`/`scene_sha` for the
                      `Scene (vlm, ...)` line inside it. **Never the text.**
                      The scene is what the camera saw of his room and the
                      roster is who was in it; a hash tells two turns' blocks
                      apart without either being readable here. Read off the
                      FITTED slot, so a block the tail budget trimmed reads as
                      trimmed. `sha` is `None` when nothing was rendered,
                      which `digest` keeps distinct from the hash of `""`.
      the history     `history_row_ids` are `turns.id`, the ids the folded
                      history region replayed, and `fold` is the region's
                      state at the moment this request went out. Together
                      they say WHICH turns the model was looking at, which
                      is the question Part B's conditional counts ask.

    `directive_is_ours` IS A JUDGEMENT THE ENGINE CANNOT MAKE AND SO IS
    PASSED IN. `system_context` is set from five places today and they are
    not all ours: `mind_loop/deliver.py:643` builds the inner voice's
    grounding block, which renders `- Ryan: <his turn>` lines straight out
    of the `turns` table, and `body/server.py:517` takes one off the wire.
    So the default is FALSE -- length and hash only -- which is the brief's
    own tie-break ("if you are unsure whether a field is his or ours, treat
    it as his"). A submitter that knows its directive is machine-composed
    says so and gets the text.
    """
    return {
        "event": TURN_REQUEST_EVENT,
        "run_id": run_id,
        "session_id": session_id,
        "request_index": int(request_index),
        "tier": str(tier),
        "body_sha": body_sha(
            tier=tier, messages=messages, tools=tools, max_tokens=max_tokens,
            temperature=temperature, stop=stop, priority=priority,
            thinking=thinking, thinking_budget=thinking_budget,
            continue_final_message=continue_final_message,
            sampling=sampling,
        ),
        "system_sha": system_sha(messages, tools),
        "directive": directive if (directive_is_ours and directive) else None,
        "directive_chars": 0 if not directive else len(directive),
        "directive_sha": digest(directive),
        "tools": [_spec_name(spec) for spec in (tools or ())],
        "tool_count": len(list(tools or ())),
        "thinking": bool(thinking),
        "thinking_budget": thinking_budget,
        "max_tokens": max_tokens,
        "temperature": temperature,
        #: TASK 94 A.1. The rest of the sampler as the request set it, `{}`
        #: when it set none. `temperature` keeps its own column above for the
        #: readers that already name it.
        "sampling": {k: v for k, v in (sampling or {}).items() if v is not None},
        "continue_final_message": bool(continue_final_message),
        "stop": list(stop or ()),
        "priority": int(priority),
        "messages": [_message_digest(m) for m in (messages or ())],
        "history_row_ids": [int(i) for i in history_row_ids],
        "history_run_ids": list(history_run_ids),
        "fold": dict(fold or {}),
        TURN_REQUEST_ROOM_BLOCK: {
            "chars": int(room_chars),
            "sha": room_sha,
            "scene_chars": int(scene_chars),
            "scene_sha": scene_sha,
        },
        TURN_REQUEST_NOTICED: None if not noticed else {
            "text": str(noticed.get("text") or ""),
            "strength": noticed.get("strength"),
            "ledger_id": noticed.get("ledger_id"),
        },
        TURN_REQUEST_BID_CAUSE: None if not bid_cause else {
            "at": bid_cause.get("at"),
            "state": bid_cause.get("state"),
            "text": str(bid_cause.get("text") or ""),
        },
        TURN_REQUEST_SIGHTINGS: None if not sightings else {
            "happening_ids": [int(i) for i in (sightings.get("happening_ids") or ())],
            "closed": (None if not sightings.get("closed") else {
                "ids": [int(i) for i in (sightings["closed"].get("ids") or ())],
                "stems": [str(w) for w in (sightings["closed"].get("stems") or ())],
                "by": [int(i) for i in (sightings["closed"].get("by") or ())],
            }),
        },
        #: BRIEF 724 (2): the request's tail text, and its tools by sha (the
        #: definitions are on their own `prompt_text` row, once).
        TURN_REQUEST_TAIL: dict(tail) if tail is not None else None,
        TURN_REQUEST_TOOLS_SHA: tools_digest(tools),
        TURN_REQUEST_WORD_BIAS: None if not word_bias else [
            {"text": str(e.get("text") or ""), "strength": e.get("strength")}
            for e in word_bias],
        TURN_REQUEST_CHOICE_PRESENT: None if choice_present is None else bool(choice_present),
        TURN_REQUEST_ITEM_PRESENT: None if item_present is None else bool(item_present),
        TURN_REQUEST_FRAME_DROPPED: [str(n) for n in frame_dropped or ()],
    }


def _spec_name(spec: Any) -> str | None:
    """The function name out of an OpenAI tool definition."""
    if not isinstance(spec, Mapping):
        return None
    function = spec.get("function")
    if isinstance(function, Mapping):
        return function.get("name")
    return spec.get("name")


# =====================================================================
# BRIEF 724 (2): the prefix once by its sha, the tail per request.
# =====================================================================


def secret_shaped(text: object) -> bool:
    """Does `text` (or any string inside it) look like a credential?"""
    if text is None:
        return False
    if not isinstance(text, str):
        text = json.dumps(text, sort_keys=True, ensure_ascii=False, default=str)
    return any(p.search(text) for p in _SECRET_PATTERNS)


def message_key(message: Any) -> str:
    """One whole message's identity (content, calls, ids), for `keep`."""
    blob = json.dumps(message, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:SYSTEM_SHA_CHARS]


def tools_digest(tools: Any) -> str | None:
    """The tool definitions' sha, None when the request offered none."""
    listed = list(tools or ())
    return digest(listed) if listed else None


def tail_record(messages: Any, previous: Sequence[str] = ()
                ) -> tuple[dict[str, Any], list[str]]:
    """A request's tail (every message after the system message) as the row
    keeps it, and its message keys for the next request of the run. `keep` is
    how many leading messages are the previous request's; only the rest is
    written. A secret-shaped tail is withheld (`messages` None)."""
    listed = list(messages or ())
    tail = listed[1:] if listed and _role(listed[0]) == "system" else listed
    keys = [message_key(m) for m in tail]
    keep = 0
    for mine, theirs in zip(keys, previous, strict=False):
        if mine != theirs:
            break
        keep += 1
    new = [dict(m) if isinstance(m, Mapping) else m for m in tail[keep:]]
    if secret_shaped(new):
        return {"keep": keep, "messages": None, "withheld": SECRET_WITHHELD}, keys
    return {"keep": keep, "messages": new}, keys


def _role(message: Any) -> Any:
    return message.get("role") if isinstance(message, Mapping) else getattr(
        message, "role", None)


def build_prompt_text_row(*, kind: str, sha: str, text: Any) -> dict[str, Any]:
    """The one `prompt_text` row for a sealed prefix (`kind` "system", `text`
    the message's content) or a tool list (`kind` "tools", `text` the list),
    by its sha. Withheld, not written, when it looks like a secret."""
    row: dict[str, Any] = {"event": PROMPT_TEXT_EVENT, "kind": str(kind), "sha": str(sha)}
    if secret_shaped(text):
        row.update(text=None, withheld=SECRET_WITHHELD)
    else:
        row["text"] = text
    row["chars"] = len(text if isinstance(text, str) else
                       json.dumps(text, sort_keys=True, ensure_ascii=False, default=str))
    return row


def replay_request(row: Mapping[str, Any], stored: Mapping[str, Any],
                   chain: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any] | None:
    """A past request put back together from 724's rows: the system message
    by `messages[0].sha` and the tools by `tools_sha` out of `stored` (sha ->
    its `prompt_text` row's `text`), and the tail through `chain` (the run's
    earlier `turn_request` rows, oldest first) then `row`. None when any
    piece is missing or withheld -- that request is rebuilt, not replayed.
    `body_sha` over the result is the check."""
    digests = list(row.get("messages") or ())
    if not digests or TURN_REQUEST_TAIL not in row:
        return None
    tail: list[Any] = []
    for step in [*chain, row]:
        rec = step.get(TURN_REQUEST_TAIL)
        if not isinstance(rec, Mapping) or rec.get("messages") is None:
            return None
        tail = tail[:int(rec.get("keep") or 0)] + list(rec["messages"])
    messages: list[Any] = []
    if digests[0].get("role") == "system":
        system = stored.get(str(digests[0].get("sha")))
        if not isinstance(system, str):
            return None
        messages.append({"role": "system", "content": system})
    messages.extend(tail)
    tools: Any = []
    if row.get(TURN_REQUEST_TOOLS_SHA):
        tools = stored.get(str(row[TURN_REQUEST_TOOLS_SHA]))
        if not isinstance(tools, list):
            return None
    return {"messages": messages, "tools": tools}
