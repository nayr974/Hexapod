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

from typing import Any

#: The four event names. One constant each, mirrored in `brain/row_keys.py`.
SPEECH_CANCELLED_EVENT = "speech_cancelled"
TURN_MERGED_EVENT = "turn_merged"
TURN_COALESCED_EVENT = "turn_coalesced"
TURN_ADMITTED_EVENT = "turn_admitted"
QUEUED_DROPPED_EVENT = "queued_run_dropped"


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
) -> dict[str, Any]:
    """One `audio.cancelled` -- or one cancel that sent none.

    `notified` is the difference between the frame and the row, and it is the
    reason the row exists: the FRAME goes out only when `was_speaking`, so
    every cancel of a reply whose audio had not started was invisible. This
    row is written on every cancel and says which kind it was.
    """
    return {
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
    "QUEUED_DROPPED_EVENT",
    "SPEECH_CANCELLED_EVENT",
    "TURN_ADMITTED_EVENT",
    "TURN_COALESCED_EVENT",
    "TURN_MERGED_EVENT",
    "build_queued_dropped_row",
    "build_speech_cancelled_row",
    "build_turn_admitted_row",
    "build_turn_coalesced_row",
    "build_turn_merged_row",
]
