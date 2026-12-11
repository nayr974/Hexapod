"""The loop residents task 14 assigned to this slice, and what the five
reflective faculties share.

`docs/rules/mind-inner-voice.md` s1.2 lists ten things the RRRobot inner-voice
daemon ran **every spin, regardless of presence**, and D2 says "each 1.2 row
needs a home". Task 14 Part C.5 built four of them
(`brain/mind_loop/residents.py`: utterance mining, intent extraction, the need
lane, the idle push) and named the rest as this slice's:

| 1.2 row | here |
|---|---|
| Rest transition beats | `rest_beats` (job `mind_rest_beats`, 10 s) |
| Curiosity decay commit | `decay_curiosities` (job `mind_curiosity_decay`, 300 s) |
| The five reflective schedulers | one job each, `brain/mind_loop/reflective.py` |
| Writeback drain | `writeback_drain` (job `mind_writeback`, 10 s) |
| Drain proposer self-effects | resident already: `loop.apply_self_effects` (below) |

**The second drain.** 4.3's spool -- one `state/iv_self_effects/<uuid16>.json`
per intent, drained every spin, "apply once, unlink regardless" -- does not
exist in this port: 4.3's port note makes the proposer's writes tool calls, so
task 14 applies the grammar lines it still emits in-process at parse time
(`loop.apply_self_effects`). The rule that survived the port is *apply once,
never retry* ("a failure drops the intent rather than retry-storming",
`IV:1254-1255`), and that is where it lives. Nothing is built here for it; the
rule is tested where it runs and the placement is recorded in the results.

**Why the moment and curiosity writers are repeated here.** `mind` depends on
nothing (`mind/pyproject.toml`) and a nightly faculty runs in a *spawned*
process holding only a store, so it cannot be handed
`brain.mind_loop.route_effects.mark_moment`. The two payload shapes below are
that function's, field for field, so a reader of `ledger` cannot tell which
process wrote a moment -- which is the point. Recorded as a difference.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import (
    HIS_NAME,
    INNER_LIFE_SOURCES,
    REFLECTIVE_SOURCES,
    CeilingWarnings,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    cas_row,
    epoch,
    half_life_scale,
    heard_mark,
    iso,
    local_dt,
    pressure,
    pressure_clears_at,
    read_state,
    settle_findings,
    slug,
    truncate,
    write_state,
)
from .words import words_for_him

log = logging.getLogger("mind.residents")

WRITER = "mind.residents"

# --------------------------------------------------------------- the ledger

#: The mind's reflective faculties now each have a `ledger.source` of their
#: own. Migration 0008 (task 18 Part B) widened the CHECK on `ledger.source`
#: (`brain/store/schema.sql`) from fifteen values to twenty-five, and six of
#: the ten it added are this slice's: `predict`, `loom`, `reverie`, `replay`,
#: `preoccupation`, `belief`. Each faculty module spells its own name in its
#: `LEDGER_SOURCE`; the shared constant that used to stand here (`appraiser`,
#: carrying a `family`, task 12 Part C's shape for the memory tools) is gone,
#: because `source` is the column recall and the console filter read without a
#: join. The `family` field stays in every payload.
#:
#: The residents themselves keep no source of their own: their two writers are
#: the moment and the curiosity rows below, and those are `memory` by rule --
#: the writeback "folds back as a moment with the faculty's source"
#: (`docs/rules/mind-faculties.md:397`), the faculty naming the moment's inner
#: `source` field, not the ledger column. Neither is a forecast or a Beta tally
#: retrievable as if it were something the robot was told: none of the six new
#: values is in `brain/context/recall.py`'s `LEDGER_SOURCES`.

#: `route_effects.MEMORY_SOURCE` / `MEMORY_FAMILY`: the moment and curiosity
#: rows keep the memory tool's own source and family, because they *are* that
#: shape (`brain/tools/memory.py:26-31`) and recall is meant to find them.
MEMORY_SOURCE = "memory"
MEMORY_FAMILY = "memory"

# --------------------------------------------------------- shared vocabulary

#: `reachy_common.py:32-33`, verbatim. "`lived` must never be added"
#: (`lived.py:20-22`): a lived beat is the one non-reflective ground the
#: faculties are allowed to cite, and putting it in this set would let a
#: concern ground on nothing but the robot's own thoughts.
#: TASK 183: both sets have ONE owner, `mind/common.py`, and these names are
#: re-exported here so this module's public surface does not move (`:1003`'s
#: `__all__` keeps them). The set itself is not defined here any more: see the
#: owner for why two literals was a firewall that could diverge in silence.

#: `inner_voice.py:582-611`: the substrate is "recent moments plus lived
#: beats", "so a realization can ground on a real thing Ryan SAID"
#: (arch.md s3.10).
MOMENT_EVENT = "mark_moment"
LIVED_EVENT = "lived_beat"
SUBSTRATE_LIMIT = 400


@dataclass(frozen=True)
class Beat:
    """One citable row of the substrate: a moment or a lived beat.

    `id` is the anchor the model must cite back (`inner_voice.py:616-667`:
    "cited anchor ids must resolve via `moments.get`/`lived.get`"). It is the
    `ledger` row id with a one-letter kind, so resolving it is one keyed read
    and a fabricated id cannot be made to resolve by luck.
    """

    id: str
    ts: float
    source: str
    text: str
    kind: str = "moment"
    #: BRIEF 697 B (6): a turn of his that was spoken, so machine-heard.
    heard: bool = False
    #: BRIEF 697c (4): on a turn of his, the robot's own reply to it as
    #: spoken (`reply_to`); "" when it gave none.
    reply: str = ""
    #: BRIEF 879 (b): what is known of a turn, shown as evidence: its voice
    #: matched to someone (True), not matched (False), unread (None); anyone
    #: in view when it was admitted (`turn_admitted`'s `n_present`), or None
    #: unread; and overheard (`source='overheard'` or a `turn_marks` row).
    speaker_matched: bool | None = None
    in_view: bool | None = None
    overheard: bool = False

    @property
    def reflective(self) -> bool:
        return self.source in REFLECTIVE_SOURCES

    @property
    def inner_life_own(self) -> bool:
        """BRIEF 443: is this row the inner life's own, and so no ground?"""
        return self.source in INNER_LIFE_OWN_SOURCES


#: **BRIEF 443: THE ROWS THAT ARE THE INNER LIFE'S OWN, AND SO NOT GROUND.**
#: `REFLECTIVE_SOURCES` and the doze: a `rest` beat is the robot's own sleep
#: cycle written by `rest_beats`, and 438's #16 rested on four of them alone
#: because `rest` was never in the firewall (results 438 section 2). A
#: reflective, reverie, loom or preoccupation question needs at least ONE
#: cited row outside this set -- a turn, a moment the robot marked with the
#: tool in a conversation, a felt event -- or it is not written.
INNER_LIFE_OWN_SOURCES = REFLECTIVE_SOURCES | frozenset({"rest"})
#: The reason on the pass row and on the `curiosity.refused` row.
WHY_INNER_LIFE_ONLY = "every cited row is the inner life's own"
REFUSED_EVENT = "curiosity.refused"
#: BRIEF 803: the reason on the pass row and on the `curiosity.refused` row
#: when a cited turn of his was cut off or incomplete (`mind.fragment`): a
#: fragment is clarified in its exchange or never, so nothing lasting is
#: armed on it.
WHY_FRAGMENT = "a cited turn of his was cut off"
#: BRIEF 825: the reason when the line is a doubt about what was heard
#: (`mind.hearing`): no question for him, so nothing lasting is armed.
WHY_HEARING = {"hearing_doubt": "a doubt about what was heard"}
#: BRIEF 443: his turns offered beside the moments, newest last, at most this
#: many. A turn is cited as `t<turns.id>`.
TURN_KIND = "turn"
TURN_BEATS = 6
TURN_SCAN = 60


#: BRIEF 879 (b): an item's cited beats that carry the overheard mark.
OVERHEARD_BEATS_FIELD = "overheard_beats"


def outside_ground(beats: Sequence[Beat]) -> list[Beat]:
    """BRIEF 443: the cited rows that are NOT the inner life's own."""
    return [b for b in beats if not b.inner_life_own]


def record_refused(store: StoreLike, *, now: float, faculty: str, reason: str,
                   beats: Sequence[Beat], writer: str, count: int = 1) -> int | None:
    """BRIEF 443: ONE `curiosity.refused` row per pass, counting what it refused.

    Counts and kinds only: the cited ids and their sources, never the text.
    """
    sources: dict[str, int] = {}
    for beat in beats:
        sources[beat.source] = sources.get(beat.source, 0) + 1
    return append_ledger(
        store,
        MEMORY_SOURCE,
        {"event": REFUSED_EVENT, "family": MEMORY_FAMILY, "faculty": str(faculty),
         "count": int(count), "reason": str(reason), "at": iso(now),
         "beat_ids": [b.id for b in beats], "sources": sources},
        writer=writer,
    )


def _ledger_rows(store: StoreLike, source: str, limit: int) -> list[dict[str, Any]]:
    try:
        rows = store.query("ledger", where={"source": source}, order="id desc", limit=limit)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("residents: ledger(%s) could not be read", source, exc_info=True)
        return []
    return list(rows)


def substrate(
    store: StoreLike,
    now: float,
    *,
    moments_s: float,
    lived_s: float,
    limit: int = SUBSTRATE_LIMIT,
    session_id: str = "",
    his_sources: Sequence[str] = (),
) -> list[Beat]:
    """`inner_voice.py:582-611`: recent moments and lived beats, newest last.

    Both are `ledger` rows with `source = "memory"`; a moment carries
    `event: "mark_moment"` and its own `source` column (`felt_unnamed`,
    `rest`, `inner_voice`, `reflection`, ...), a lived beat carries
    `event: "lived_beat"`. Part B's `lived` faculty is the producer of the
    second kind; with none written the substrate is moments only, which the
    caller records as a gap rather than treating as an error.
    """
    out: list[Beat] = []
    for row in _ledger_rows(store, MEMORY_SOURCE, limit):
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        event = payload.get("event")
        if event == MOMENT_EVENT:
            kind, window, text = "moment", moments_s, payload.get("moment")
        elif event == LIVED_EVENT:
            kind, window, text = "lived", lived_s, payload.get("text") or payload.get("beat")
        else:
            continue
        ts = epoch(payload.get("at")) or epoch(row.get("ts"))
        if ts is None or now - ts > window:
            continue
        out.append(
            Beat(
                id=f"{kind[0]}{row.get('id')}",
                ts=ts,
                source=str(payload.get("source") or kind),
                text=truncate(text, 400),
                kind=kind,
            )
        )
    #: BRIEF 443: HIS TURNS, so a faculty has something real to cite. Only
    #: when the caller hands in his sources (`mind/` cannot import
    #: `row_keys.HIS_TURN_SOURCES`); with none the substrate is as it was.
    out.extend(heard(store, now, window_s=moments_s, session_id=session_id,
                     his_sources=his_sources))
    out.sort(key=lambda b: b.ts)
    return out


def _turn_beat(row: Mapping[str, Any], reply: str = "", *, store: Any = None,
               present: Mapping[int, int] | None = None) -> Beat:
    """A turn as a beat. BRIEF 879 (b): with the store, what is known of it
    -- its speaker matched or not, anyone in view (`present`, by turn id),
    overheard by its source or by a mark."""
    ident = row.get("id")
    overheard = str(row.get("source") or "") == "overheard"
    if store is not None and not overheard and ident is not None:
        from . import turn_marks

        overheard = turn_marks.marked(store, ident) == turn_marks.MARK_OVERHEARD
    matched = None if "speaker" not in row else bool(str(row.get("speaker") or ""))
    seen = None
    if present is not None and ident is not None and int(ident) in present:
        seen = int(present[int(ident)]) > 0
    return Beat(id=f"t{ident}", ts=epoch(row.get("ts")) or 0.0,
                source=TURN_KIND, text=truncate(row.get("text"), 400), kind=TURN_KIND,
                heard=bool(heard_mark(row.get("source"))), reply=reply,
                speaker_matched=matched if store is not None else None, in_view=seen,
                overheard=overheard)


#: BRIEF 879 (b): how far back the admission rows are read for `in_view`.
ADMITTED_SCAN = 400


def admitted_present(store: StoreLike, *, limit: int = ADMITTED_SCAN) -> dict[int, int]:
    """BRIEF 879 (b): the newest `turn_admitted` rows' `n_present`, by turn
    id (`source='gateway'`, one indexed read). Never raises: unread is {}."""
    try:
        rows = store.query("ledger", where={"source": "gateway", "event": "turn_admitted"},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001 - unread presence is unknown, not absent
        return {}
    out: dict[int, int] = {}
    for r in rows:
        body = r.get("json")
        if isinstance(body, Mapping) and body.get("turn_id") is not None:
            try:
                out.setdefault(int(body["turn_id"]), int(body.get("n_present") or 0))
            except (TypeError, ValueError):
                continue
    return out


#: BRIEF 879 (b): the beat's evidence, in words.
BEAT_OVERHEARD = "overheard: not said to me"
BEAT_VOICE_UNMATCHED = "voice not matched to anyone"
BEAT_VOICE_MATCHED = "voice matched"
BEAT_NOBODY_IN_VIEW = "no one in view"
BEAT_SOMEONE_IN_VIEW = "someone in view"


def beat_evidence(beat: Beat) -> str:
    """879 (b): what is known of a turn beat, as words; "" for none. Pure."""
    if beat.kind != TURN_KIND:
        return ""
    parts = []
    if beat.overheard:
        parts.append(BEAT_OVERHEARD)
    if beat.speaker_matched is True:
        parts.append(BEAT_VOICE_MATCHED)
    elif beat.speaker_matched is False:
        parts.append(BEAT_VOICE_UNMATCHED)
    if beat.in_view is True:
        parts.append(BEAT_SOMEONE_IN_VIEW)
    elif beat.in_view is False:
        parts.append(BEAT_NOBODY_IN_VIEW)
    return f"[{'; '.join(parts)}]" if parts else ""


#: **BRIEF 697c (4): THE LOOM SEES THE REPLY.** 697 B showed his turns and
#: never the robot's own replies, and the loom took a machine-heard line as
#: fact ("I didn't think you were gonna be ready to go so I went for drugs",
#: t44928) though the reply at the time had already doubted the hearing. A
#: turn of his is shown with the reply the robot gave to it beside it, as the
#: subconscious's HE SAID shows "I said": the assistant row of the same run,
#: as spoken (its bracketed tags and a `SAY:` head off), at most
#: `REPLY_WORDS` words (the subconscious's own until BRIEF 956 cut its talk
#: by characters; the `I said:` mark is held equal by test_697c).
REPLY_WORDS = 30
I_SAID = "I said:"


def spoken(text: object) -> str:
    """697c (4): a saved reply as it was said: tags and a `SAY:` head off, at
    most `REPLY_WORDS` words. Pure."""
    words = words_for_him(text).split()  # BRIEF 788: the one owner
    if len(words) > REPLY_WORDS:
        words = words[:REPLY_WORDS]
        words[-1] += "..."
    return " ".join(words)


def reply_to(store: StoreLike, row: Mapping[str, Any]) -> str:
    """697c (4): the robot's own reply to his turn `row` -- the assistant row
    of its run (`turns_run` index), as spoken; "" with no run or no reply.
    Never raises."""
    run = str(row.get("run_id") or "")
    if not run:
        return ""
    try:
        rows = store.query("turns", where={"run_id": run, "role": "assistant"},
                           order="id", limit=1)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.debug("residents: the reply to t%s could not be read", row.get("id"),
                  exc_info=True)
        return ""
    return spoken(rows[0].get("text")) if rows else ""


#: **BRIEF 697 B (2), 664's proposal 2: A BEAT SAYS WHOSE IT IS, IN WORDS.**
#: Loom, reverie and preoccupation were shown `t412 (turn): ...` and
#: `m88 (inner_life_reflect): ...` and asked about "moments the robot marked",
#: and wrote "The robot's internal reflection ... the human's ..." (664: 44 of
#: 89 names in system's words, 0 answerable). Each beat is now shown by WHO:
#: his turn by his name, with the machine-heard mark when it was spoken; the
#: robot's own rows as "I". The row and its id are unchanged; only the line.
BEAT_WHO_RESTING = "I, dozing"
BEAT_WHO_THOUGHT = "I thought to myself"
BEAT_WHO_MARKED = "I noted"
BEAT_WHO_LIVED = "what happened here"
BEAT_WHO_BODY = "my body"


def beat_who(beat: Beat) -> str:
    """697 B (2): who a beat is, as the faculty is shown it. Pure."""
    if beat.kind == TURN_KIND:
        mark = heard_mark("voice") if beat.heard else ""
        return f"{HIS_NAME} said {mark}".strip()
    if beat.source == "rest":
        return BEAT_WHO_RESTING
    if beat.source == "soma":
        return BEAT_WHO_BODY
    if beat.reflective:
        return BEAT_WHO_THOUGHT
    if beat.kind == "lived":
        return BEAT_WHO_LIVED
    return BEAT_WHO_MARKED


#: 697 B (2): what the three faculties are told the beats are, and, planning's
#: ruling on the first build, TWO THINGS ASKED IN ONE CALL: the realization is
#: written as before -- the robot's own thought, first person -- and kept as
#: the thought it is; SEPARATELY, a line TO HIM (`TO_HIM_FIELD`) or NONE. The
#: curiosity arm, and so every agenda item, is minted ONLY from that line
#: (`to_him_line`); a thought with NONE mints no arm and is still the pass
#: row's `thought` (loom, reverie) and the concern (preoccupation).
BEATS_ARE = (
    "You are given numbered beats, each saying whose it is: what Ryan said, by "
    "name and in quotes (his spoken words marked machine-heard), and what I -- "
    "the robot -- noted, thought or did, as \"I\". "
    #: BRIEF 697c (4): and beside a line of his, what I said back to it.
    "Beside a line of his is what I said back to him (\"I said: ...\"): where "
    "my reply doubted what I heard, the hearing is not a fact.")
THOUGHT_LINE = (
    "Write the sentence as my own thought, in the first person: people by their "
    "names or \"he\", myself as \"I\" or \"me\", never \"the robot\", \"the "
    "user\", \"the man\", \"the human\" or \"the subject\", and no beat ids or "
    "source names in it.")
#: **BRIEF 740 (5), 737's PROPOSAL 4: A REALISATION IN "I", ABOUT HIM, THE
#: WORLD OR ITSELF, AND WHAT IT IS ABOUT IN THE SAME CALL.** 737's samples:
#: 19 of 36 about its own machinery, 23 of 36 in the wrong person or form
#: ("The robot realizes ...", "The user's abrupt command ..."). Decision
#: 331, answer 4: its errors and workings stay private; a realisation about
#: its machinery is kept as the pass's row and is not armed, not a concern,
#: not a line to him (`about_machinery`).
ABOUT_FIELD = "about"
ABOUT_HIM = "him"
ABOUT_WORLD = "the world"
ABOUT_SELF = "itself"
ABOUT_MACHINERY = "its machinery"
ABOUTS: tuple[str, ...] = (ABOUT_HIM, ABOUT_WORLD, ABOUT_SELF, ABOUT_MACHINERY)
REALISE_LINE = (
    "The realisation is mine, in \"I\": what happened here or what it means -- about "
    "him, the world, or what I am and care for. "
    f"In `{ABOUT_FIELD}`, say what it is about: \"{ABOUT_HIM}\" (Ryan, his day, his "
    f"people, his things), \"{ABOUT_WORLD}\" (the room, the news, anything else), "
    f"\"{ABOUT_SELF}\" (what I like, want and feel, and what I think about the world and "
    f"him) or \"{ABOUT_MACHINERY}\" (my hearing, seeing and remembering and their "
    "errors: what I misheard or mis-transcribed, what my camera, describer, tracker or "
    "\"visual AI\" got wrong, what I cannot recall or find in my memory or logs, and "
    "asking him to repeat names for my sake). A realisation that needs my machinery to "
    "be stated is about my machinery.")
#: **PLANNING'S 740 RULING 4: THE ENUM, TIGHTER.** The bench's #11 ("Should I
#: just ask you to repeat any unclear names instead of guessing?", said `him`)
#: and #15 ("Do you think your visual AI struggles with shiny paint too?", said
#: `itself`) were its machinery and would have armed. The cheap check behind
#: the prompt (`_SEEING_RE`) reads a line about its seeing or remembering, or
#: asking him to repeat names, as machinery whatever `about` said.
#: The line to him's word limit: the subconscious's own (`THOUGHT_WORDS`,
#: 14, `brain.mind_loop.subconscious`; `mind` imports nothing of `brain`, so
#: it is spelled here and held equal by test_697b). Over it, the line is
#: refused and nothing is minted: a clipped question is a cut-off line.
TO_HIM_WORDS = 14
TO_HIM_FIELD = "to_him"
TO_HIM_NONE = "NONE"
TO_HIM_LINE = (
    f"SEPARATELY, in `{TO_HIM_FIELD}`: ONE short question or remark TO HIM, in my "
    f"voice, at most {TO_HIM_WORDS} words, said to him as \"you\" -- something in "
    "his day, the room, a thing he has told me about (his music, a game, a "
    "person, a plan), or what I realised or wondered, said as \"I\" -- that he "
    "can simply answer or would enjoy hearing; it may ask what he may not know. "
    "Never \"he\", \"Ryan\" or \"the user\" for him, never \"the robot\" for me. "
    "When the realisation is about my machinery, my own errors or mishearings "
    "(a word I may have misheard included), or his feelings or intentions toward "
    "me, it stays the thought and the line is NONE. Never a reading of his "
    "attitude, mood or motive. With nothing to ask or tell him, write NONE.")
#: BRIEF 697 B, planning's second ruling: the line is about HIM AND HIS WORLD.
#: The first amended run's lines included "Did I just call your CRT monitor a
#: mouse charger again?", "Do you fear I might become more than a tool?" and
#: "Should I keep the emotion tags off for your tests?" -- its own errors, his
#: feelings toward it, its workings -- which stay thoughts.
#: NO EXAMPLE LINE: the first bench run of this ruling carried one ("Did you
#: move the thermos back to the desk?") and the passes copied its frame --
#: 45 of the 126 lines it wrote began "Did you move the" (bench/697b,
#: reflective_new_example.jsonl).
#: Why a line to him is not minted (on the pass row).
WHY_TO_HIM_NONE = "nothing to say to him"
WHY_TO_HIM_LONG = "the line to him is over its word limit"
WHY_TO_HIM_ABOUT_HIM = "the line speaks of him, not to him"
WHY_TO_HIM_ABOUT_ME = "the line is about me, not his world"
#: BRIEF 740 (2): an inner-life line in the first person is said; one about
#: a specific error of its own (`recount.own_error`) is not.
WHY_TO_HIM_OWN_ERROR = "the line asks about an error of my own"
#: BRIEF 740 (5): a realisation about its machinery is kept, never armed.
WHY_MACHINERY = "a realisation about my machinery stays private"
#: THE CHEAP CHECK BEHIND THE PROMPT: a reading of his attitude is said of
#: him ("Ryan is dismissing ...", "he seems ..."), so a line that names him in
#: the third person is not a line to him. A line need not say "you": the
#: second bench run required it and refused "Are the headphones still under
#: the desk?" (bench/697b, reflective_new_youcheck.jsonl).
_OF_HIM_RE = re.compile(r"\b(?:he|he's|his|him|himself|ryan|ryan's)\b", re.I)
#: BRIEF 740 (5): AND HIM AS "THE USER" (737's 7454555: "The user's abrupt
#: command to mute themselves ..."), "the man" or "the human", or itself as
#: "the robot": a line that names either so is not said to him.
_NAMED_RE = re.compile(
    r"\b(?:the\s+(?:user|man|human|subject|robot)|user'?s|users|robot'?s)\b", re.I)
#: BRIEF 740 (5), PLANNING'S ADDED CASE: A QUESTION ABOUT ITS OWN HEARING is
#: its machinery and its own error (the orange item, curiosity.preoccupation-
#: po-1a2332b7b8a, "Did you say 'Orion' or just static?"): a line that offers
#: static, noise or a glitch as the other reading, or names its hearing or
#: transcription, is about its machinery whatever `about` said.
_HEARING_RE = re.compile(
    r"\bor\s+(?:was\s+(?:it|that)\s+)?(?:just\s+)?(?:static|noise|a\s+glitch|"
    r"background\s+noise|the\s+mic)\b"
    r"|\bmis-?hear\w*|\bmis-?transcri\w*|\btranscri(?:ber|ption|bed)\b"
    r"|\b(?:my|the)\s+(?:hearing|microphone\s+heard|speech\s+to\s+text)\b", re.I)
#: PLANNING'S 740 RULING 4: ITS SEEING AND REMEMBERING, and asking him to
#: repeat names for its sake, are its machinery too.
_SEEING_RE = re.compile(
    r"\bvisual\s+(?:ai|system|sensors?|recognition)\b"
    r"|\b(?:my|the)\s+(?:camera|describer|tracker|object\s+detector|vision)\b"
    r"|\brepeat\s+(?:\w+\s+){0,3}names?\b"
    r"|\b(?:can(?:no|')t|couldn'?t)\s+(?:recall|remember)\b|\bmy\s+(?:memory|logs?)\b", re.I)
#: BRIEF 740 (2): the origins whose lines may be in the robot's first person
#: (design 3.3, "first person (landing C)"): the inner life's faculties.
INNER_LIFE_ORIGINS: frozenset[str] = frozenset(
    {"loom", "reverie", "preoccupation", "inner_life", "inner"})
#: AND THE CHEAP CHECK FOR THE SECOND RULING: a line about the robot -- its
#: errors, its workings, his feelings toward it -- says so in the first person
#: or of the two of them ("Did I just call ...", "Do you fear I ...", "how you
#: see our conversations"). Outside his quoted words (a check of his phrase
#: may quote "I"), such a line is not about his world. Whether a line is about
#: his world at all, and whether it checks a phrase rather than knowing it,
#: is the prompt's alone.
_OF_ME_RE = re.compile(
    r"\b(?:I|I'm|I've|I'd|I'll|me|my|mine|myself|we|we're|we've|us|our|ours|"
    r"robot|robot's)\b", re.I)
_QUOTED_RE = re.compile(r"[\"\u201c][^\"\u201d]*[\"\u201d]|'[^']*'(?!\w)")
#: **BRIEF 697c (3): THE CHECK ALLOWS A REQUEST.** The first-person check
#: also refused fair requests to him ("Can I hear the song?"), so the words
#: of a request TO HIM are taken out before it is read: may/can/could I hear,
#: see, look at, try, ask; tell, show, play me. A line whose subject is the
#: robot ("Did I ...", "my ...", "Am I ...") is refused as before, and so is
#: a request with a further first-person word in it ("... my way").
_REQUEST_RE = re.compile(
    r"\b(?:may|can|could)\s+I\s+(?:hear|see|look\s+at|try|ask)\b"
    r"|\b(?:tell|show|play)\s+me\b", re.I)


def to_him_line(value: object, *, origin: str = "") -> tuple[str, str]:
    """697 B (2), planning's ruling: `(line, why)` -- the line to him the
    agenda may be minted from, or "" and why not. BRIEF 740 (2): for an
    inner-life origin (`INNER_LIFE_ORIGINS`) a line in its own first person is
    said, and one about a specific error of its own (`recount.own_error`) or
    its own hearing (`_HEARING_RE`) is not; for every other caller the
    first-person refusal stands. BRIEF 740 (5): a line naming him as "the
    user" or itself as "the robot" is refused for every caller. Pure."""
    text = " ".join(str(value or "").split()).strip()
    if not text or text.strip(" .").upper() == TO_HIM_NONE:
        return "", WHY_TO_HIM_NONE
    if len(text.split()) > TO_HIM_WORDS:
        return "", WHY_TO_HIM_LONG
    #: His name as the address ("Ryan, did you ...?") is said to him.
    addressed = re.sub(r"^(?:hey\s+)?ryan\s*[,:\u2014-]\s*", "", text, flags=re.I)
    if _OF_HIM_RE.search(addressed) or _NAMED_RE.search(addressed):
        return "", WHY_TO_HIM_ABOUT_HIM
    if str(origin or "") in INNER_LIFE_ORIGINS:
        from .recount import own_error

        if _HEARING_RE.search(text) or _SEEING_RE.search(text):
            return "", WHY_MACHINERY
        if own_error(text):
            return "", WHY_TO_HIM_OWN_ERROR
        return text, ""
    if _OF_ME_RE.search(_REQUEST_RE.sub(" ", _QUOTED_RE.sub(" ", text))):
        return "", WHY_TO_HIM_ABOUT_ME
    return text, ""


def about_of(reply: Mapping[str, Any] | None) -> str:
    """BRIEF 740 (5): what a realisation is about, as its pass said
    (`ABOUTS`), or "" when it said nothing of the kind. Pure."""
    value = " ".join(str((reply or {}).get(ABOUT_FIELD) or "").split()).strip().lower()
    return value if value in ABOUTS else ""


def about_machinery(reply: Mapping[str, Any] | None) -> bool:
    """BRIEF 740 (5): is this realisation about its machinery: its pass said
    so, or its line to him asks about its own hearing (`_HEARING_RE`), its
    seeing or remembering, or asks him to repeat names (`_SEEING_RE`, planning's
    740 ruling 4)? Pure."""
    if about_of(reply) == ABOUT_MACHINERY:
        return True
    line = str((reply or {}).get(TO_HIM_FIELD) or "")
    return bool(_HEARING_RE.search(line) or _SEEING_RE.search(line))


def render_beats(beats: Sequence[Beat]) -> str:
    """697 B (2): the numbered beats, one line each: id, who, then the words
    (his in quotes). The one renderer loom, reverie and preoccupation share."""
    out = []
    for b in beats:
        text = f"\"{b.text}\"" if b.kind == TURN_KIND else b.text
        #: BRIEF 697c (4): his turn with the reply the robot gave to it.
        if b.kind == TURN_KIND and b.reply:
            text += f" -- {I_SAID} \"{b.reply}\""
        #: BRIEF 879 (b): and what is known of it, as evidence.
        known = beat_evidence(b)
        who = f"{beat_who(b)} {known}" if known else beat_who(b)
        out.append(f"{b.id} {who}: {text}")
    return "\n".join(out)


def heard(store: StoreLike, now: float, *, window_s: float, session_id: str = "",
          his_sources: Sequence[str] = (), limit: int = TURN_BEATS) -> list[Beat]:
    """BRIEF 443: his newest turns inside the window, as citable beats."""
    sources = tuple(str(s) for s in his_sources)
    if not sources:
        return []
    where: dict[str, Any] = {"role": "user"}
    if session_id:
        where["session_id"] = str(session_id)
    try:
        rows = store.query("turns", where=where, order="id desc", limit=TURN_SCAN)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("residents: turns could not be read", exc_info=True)
        return []
    out: list[Beat] = []
    present: dict[int, int] | None = None
    for row in rows:
        if str(row.get("source") or "") not in sources or not str(row.get("text") or "").strip():
            continue
        at = epoch(row.get("ts"))
        if at is None or now - at > window_s or at > now:
            continue
        if present is None:
            present = admitted_present(store)
        out.append(_turn_beat(row, reply_to(store, row), store=store, present=present))
        if len(out) >= limit:
            break
    return out


def resolve(store: StoreLike, beat_id: str) -> Beat | None:
    """`moments.get`/`lived.get`: does this anchor id name a real row?"""
    text = str(beat_id or "").strip()
    if len(text) < 2 or text[0] not in ("m", "l", "t") or not text[1:].isdigit():
        return None
    if text[0] == "t":
        #: BRIEF 443: a turn is cited by its own row id and must name one.
        try:
            turns = store.query("turns", where={"id": int(text[1:])}, limit=1)
        except Exception:  # noqa: BLE001
            return None
        return _turn_beat(turns[0], store=store,
                          present=admitted_present(store)) if turns else None
    try:
        rows = store.query("ledger", where={"id": int(text[1:])}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    payload = rows[0].get("json")
    if not isinstance(payload, Mapping):
        return None
    if payload.get("event") not in (MOMENT_EVENT, LIVED_EVENT):
        return None
    kind = "moment" if payload.get("event") == MOMENT_EVENT else "lived"
    if text[0] != kind[0]:
        return None
    body = (
        payload.get("moment")
        if kind == "moment"
        else (payload.get("text") or payload.get("beat"))
    )
    return Beat(
        id=text,
        ts=epoch(payload.get("at")) or epoch(rows[0].get("ts")) or 0.0,
        source=str(payload.get("source") or kind),
        text=truncate(body, 400),
        kind=kind,
    )


_WORD = re.compile(r"[a-z][a-z']{3,}")


_SHORT_WORD = re.compile(r"\b[a-z]{1,3}\b")


def terms_of(text: object) -> set[str]:
    """The >=4-character words a watch term must trace to (`IV:616-667`), and
    BRIEF 449 RULING (10): a shorter word the camera can see (`pen`, `cup`,
    `mug`: `labels.SEEABLE_SHORT_WORDS`), so a thing on the desk can be watched."""
    from .labels import SEEABLE_SHORT_WORDS

    lowered = str(text or "").lower()
    short = {w for w in _SHORT_WORD.findall(lowered) if w in SEEABLE_SHORT_WORDS}
    return set(_WORD.findall(lowered)) | short


def grounded(
    store: StoreLike, beat_ids: Sequence[str], watch_terms: Sequence[str]
) -> tuple[list[Beat], str]:
    """`inner_voice.py:616-667`: the anti-confabulation gate, both halves.

    "cited anchor ids must resolve via `moments.get`/`lived.get`; >=1 watch
    term must trace to a real beat's text" -- "a glib analogy armed on a
    fabricated id can never reach behavior". Returns the resolved beats and
    an empty reason, or `([], why)`.
    """
    beats = [b for b in (resolve(store, i) for i in beat_ids) if b is not None]
    if not beats:
        return [], "no cited anchor resolves"
    corpus: set[str] = set()
    for beat in beats:
        corpus |= terms_of(beat.text)
    for term in watch_terms:
        if terms_of(term) & corpus:
            return beats, ""
    return [], "no watch term traces to a cited beat"


# ------------------------------------------------------------------ moments


def admit_moment(
    store: StoreLike,
    text: str,
    *,
    now: float,
    source: str,
    significance: str = "normal",
    writer: str = WRITER,
    rests: Mapping[str, Any] | None = None,
) -> int | None:
    """`moments.admit`, in `brain.tools.memory.mark_moment`'s payload shape.

    BRIEF 957: `rests` is what the moment rests on (`own_word.row_fields`),
    put on the row when the writer was gated.

    THE ONE PLACE A MOMENT IS SHAPED. Task 18 built this beside a byte-identical
    copy in `brain.mind_loop.route_effects.mark_moment`, and recorded the copy as
    owed: task 20 Part B.3 made that function call this one, so the payload
    exists once.

    `writer` is a parameter for exactly that reason. The two callers are
    different processes -- a nightly faculty spawned with only a store, and the
    loop inside the brain -- and the `ledger` row's `writer` column is how a
    reader tells them apart. The PAYLOAD is what must not diverge; the
    attribution is what must not be lost.
    """
    return append_ledger(
        store,
        MEMORY_SOURCE,
        {
            "event": MOMENT_EVENT,
            "family": MEMORY_FAMILY,
            "run_id": None,
            "session_id": None,
            "moment": truncate(text, 2000),
            "significance": significance,
            "at": iso(now),
            "source": source,
            **dict(rests or {}),
        },
        writer=writer,
    )


# --------------------------------------------------------------- curiosities

#: `curiosity.py:34,47-59,576-591`: three budgets, each sorted by salience,
#: the overflow abandoned. Ephemeral went 6 -> 10 on 2026-06-14; the reflective
#: cap arrived 2026-07-03 ("26 arms went straight to archived, the second loop
#: rendered none yet").
#:
#: **BRIEF 568: THE 8 NO LONGER ARCHIVES ANYTHING.** It was the durable cap,
#: and on the 11-19 night it archived all 18 page questions three minutes
#: after they were armed (results 565 (d)): a count threw away what he ruled
#: the robot may ask (202), and the project has no caps, only pressure (83,
#: 187). What it really bounded was how many of his questions the gate prices
#: per tick (`curiosity.candidates` offers one candidate per open row, and the
#: gate prices and decides each at every occasion). That is what it is now:
#: `DURABLE_OFFERED_PER_TICK`, the durable class's most WANTED rows offered to
#: the gate each tick, every other one still armed and competing next tick as
#: the decay and the habituation of the one acted on move the wants. The
#: prelude's section was never what it protected: it carries
#: `blocks.ON_MY_MIND_CURIOSITIES` under its own token ceiling, unchanged.
ACTIVE_CAP = 8
DURABLE_OFFERED_PER_TICK = ACTIVE_CAP
REFLECTIVE_CAP = 10
EPHEMERAL_CAP = 10
#: **BRIEF 295 STEP 2: A GLANCE HAS ITS OWN BUDGET, AND THIS IS WHERE ITS SIZE
#: COMES FROM.** 289 moved the glances out of the durable class, where they
#: crowded the questions Ryan asks, into the reflective one -- and the
#: reflective one was designed in 2026-07-03 for three faculties whose own
#: caps come to 9 in 10 slots, so a glance that outranked a faculty arm evicted
#: it. The wrong faculty was paying. The fourth budget is this constant.
#:
#: **THE NUMBER IS MEASURED, AND THE MEASUREMENT IS NOT THE PREDICTION.**
#: Brief 289's own text predicted 32 open glances as the live load, from 284's
#: count of 32 `curiosity.view.*` rows. gx10-1 then TOOK the census at 289's
#: publish (results 289 s10, brain child `3711371`, twice at 14:12:08Z and
#: 14:17:21Z, 313 s apart, both samples identical below the stamp): there are
#: indeed 32 `view.*` rows, but **26 are archived, 5 resolved and 1 open**, and
#: a budget counts only what is open. The one census row this cap is sized
#: against is therefore
#:
#:     reflective | view.object. | 1
#:
#: and `view.activity.` is ABSENT from that table -- 0 open, where 284 counted
#: 7. The predicted 32 was a population, not a load, and is not what sizes this.
#:
#: **THE HEADROOM ABOVE THAT 1 IS DERIVED, NEVER BY ANALOGY** (the rule in
#: CLAUDE.md: a floor comes from the question's measured distribution). A
#: glance can only be re-armed for a label once that label has been out of the
#: room for `brain.social.moment.VIEW_NEW_AFTER_S` -- 10,578.2 s, itself the
#: all-time p90 of the room leave-to-return gap (n 1,037 over 42 days, results
#: 277 s0.3.3). So a day of looking at ONE label produces at most
#:
#:     86,400 / 10,578.2 = 8.168 -> 8 whole gaps -> 8 + 1 = 9 arms
#:
#: **and the arms are the gaps PLUS ONE**: the first arm costs no gap, and 8
#: is the fencepost error this comment exists to refuse. Nine glances is what
#: a day of looking can produce, nine times the measured open population, and
#: `tests/rules/test_295_a_glance_has_its_own_budget.py` recomputes it from
#: `VIEW_NEW_AFTER_S` rather than pinning a literal.
#:
#: **AND IT IS INERT TODAY, WHICH IT SAYS OUT LOUD.** Against the 1 open
#: glance the census found, a cap of 9 archives nothing; it is a bound that
#: exists so the glance family can never again be paid for by a faculty arm or
#: by a question of his, not a trim of a live backlog. An inert floor
#: announces itself: `decay_curiosities` writes `open_by_budget` onto every
#: `curiosity.decay` ledger row, so the pass at which this cap first bites is
#: a read of that series and not a surprise.
GLANCE_CAP = 9

#: The four budgets, by name, each with the cap it enforces. ONE OWNER: both
#: `curiosity.decay_curiosities` (which enforces them) and `drop_curiosity`
#: (which records which one a drop came out of) read this map and
#: `curiosity_budget` below, so the two can never disagree about which budget
#: a row is in -- the shape that let a glance be recorded as a `reflective`
#: drop between 289 and this landing.
BUDGET_EPHEMERAL = "ephemeral"
BUDGET_GLANCE = "glance"
BUDGET_REFLECTIVE = "reflective"
BUDGET_DURABLE = "durable"
#: Every class a row can be in (`curiosity_budget`'s answers), the partition
#: the decay pass and its `open_by_budget` count read.
BUDGET_NAMES = (BUDGET_EPHEMERAL, BUDGET_GLANCE, BUDGET_REFLECTIVE, BUDGET_DURABLE)
#: **BRIEF 568: THE DURABLE CLASS HAS NO CAP HERE.** His questions (and the
#: page's) stay armed and leave by the decay's staleness rules and by
#: resolution. Its per-tick bound is on what is OFFERED
#: (`DURABLE_OFFERED_PER_TICK`), never an archive.
#:
#: **BRIEF 590: NO CLASS HAS ONE.** Until 590 the other three were trimmed by
#: count, the overflow archived (`over the <name> budget (<cap>)`): live
#: 2026-11-14 to 11-22, 165 ephemeral wonderings and 45 faculty arms archived
#: that way, 14 arms and 4 glances of them still inside their own lives on
#: 11-22. A count threw away what the robot was still wondering (decisions 83
#: and 187). Each now leaves by its own rule -- the ephemeral untouched 3 h,
#: an arm at its `expires_at`, any row untouched 30 d, resolved, or a known
#: fixture -- and each class's number is what it really bounded, as 568 found
#: for the durable one: how many of its most WANTED rows the gate is offered
#: per tick (`curiosity.candidates`), a view and never an archive.
BUDGET_OFFERED_PER_TICK = {
    BUDGET_DURABLE: DURABLE_OFFERED_PER_TICK,
    BUDGET_EPHEMERAL: EPHEMERAL_CAP,
    BUDGET_GLANCE: GLANCE_CAP,
    BUDGET_REFLECTIVE: REFLECTIVE_CAP,
}
#: `curiosity.py:35,41,538-567`: "repeated commits compose EXACTLY, no
#: double-counting" -- the half-life is in days and `last_decay_ts` advances on
#: every commit.
#:
#: **FIVE DAYS SINCE 2026-10-29, ON RYAN'S WORD** (brief 310 step 8, decision
#: 120): *"10 days for curiosities is too long, let's half that to 5 days"*.
#: What it moves: a durable curiosity's salience, which `curiosity.candidates`
#: multiplies by 8 for the gate, so a question is worth under 2.4 -- the point
#: below which it cannot clear rung 2's cost -- after 5 days of not being
#: touched instead of after 10.
#:
#: THE 30-DAY ABANDON IS UNCHANGED (`DURABLE_ABANDON_S` below). He did not rule
#: on it, and the two numbers answer different questions: this one is how fast
#: a question stops being worth asking, that one is when it stops existing.
#: Results 310 names it as the next number he may want to read.
SALIENCE_HALFLIFE_D = 5.0
#: `curiosity.py:42-46,569-573`: the ephemeral shape. Promote 3 -> 2 on
#: 2026-06-13, "so a genuinely RECURRING wondering sticks sooner".
EPHEMERAL_HALFLIFE_S = 2700.0
EPHEMERAL_ABANDON_S = 10800.0
EPHEMERAL_PROMOTE_SPIKES = 2
#: `curiosity.py:36,572-574`: a durable curiosity untouched this long is gone.
DURABLE_ABANDON_S = 30 * 86400.0
#: `curiosity.py:50-59`: a reflective arm is minted at this salience.
ARM_SALIENCE = 0.5
#: `IV:2551-2555`: the decay commit's cadence in the daemon loop.
DECAY_EVERY_S = 300.0

CURIOSITY_PREFIX = "curiosity."
#: The reflective arm prefixes (`curiosity.py:47-59`, the REFLECTIVE_CAP
#: membership test). `replay` and `belief` never arm a curiosity.
#:
#: **BRIEF 289 ADDS `view.`, AND IT IS NOT A MIND PREFIX.** Results 284's 5.1
#: part found that `is_arm` did not know the glance arms, so every
#: `curiosity.view.object.<label>` and `curiosity.view.activity.<activity>`
#: row fell into `decay_curiosities`' DURABLE class (`ACTIVE_CAP`, 8) beside
#: the questions Ryan asks -- a glance crowding out his question. The
#: planning session ruled in 289: a curiosity the robot raised from its own
#: glance is an ARM, the same class as the other things it notices and lets
#: go of, and the durable class is for what it is asked and what it keeps on
#: purpose.
#:
#: The arm site is `brain/social/moment.py`'s `_note_view`, which builds
#: `arm_id = f"view.{why}.{slug}"` and calls `arm_curiosity` -- the brain's
#: social layer, not a mind faculty, which is why this tuple is now the
#: membership test and no longer a list of faculties. It stays the ONE owner:
#: every reader imports `is_arm` or this tuple rather than spelling a prefix.
#:
#: **A DOT IS WHAT MAKES THIS SAFE.** `curiosity_key` slugifies through
#: `common.slug`, which maps every non-alphanumeric to a space and joins on
#: hyphens, so no question he asks can produce a `view.`-prefixed body; the
#: other three carry a HYPHEN for the same reason (`curiosity.looming-...` is
#: not a loom arm). Both halves are pinned in
#: `tests/rules/test_289_the_robots_own_glances_are_arms.py`.
#:
#: **BRIEF 295 STEP 1 DEMOTED THIS TUPLE TO A DATED FALLBACK.** It is no
#: longer the test; `curiosity_kind` below reads the `kind` field the WRITER
#: sets and this tuple answers only for a row that has none. Results 289's
#: 6.1 part is why: `curiosity_key` slugifies through `common.slug`, which
#: joins his words on HYPHENS, so a question of Ryan's whose first word is a
#: faculty name supplies the hyphen itself -- `loom weaving` becomes
#: `curiosity.loom-weaving` and read as a loom arm, in the budget, in the
#: console's census and against loom's own cap. A question of his is never an
#: arm, and arm-ness is not a property of how a key is spelled.
#: 295 step 2: split to match `FACULTY_KINDS`/`GLANCE_KINDS` above, so the
#: dated fallback can answer the glance question too and a pre-295 `view.`
#: row lands in the glance budget rather than the reflective one. The union
#: is unchanged and is still the one owner every reader imports.
FACULTY_PREFIXES = ("loom-", "reverie-", "preoccupation-")
GLANCE_PREFIXES = ("view.",)
ARM_PREFIXES = (*FACULTY_PREFIXES, *GLANCE_PREFIXES)

#: **THE WRITER'S OWN KIND, ON THE ROW** (brief 295 step 1). The field every
#: curiosity writer sets and every reader of the arm class reads first.
KIND_FIELD = "kind"
#: What Ryan asks, and what the live path notes for him: never an arm,
#: whatever its key happens to spell.
KIND_QUESTION = "question"
#: The kinds that ARE arms -- the things the robot raised itself and lets go
#: of again. The two glance kinds are kept apart at this grain because the
#: console shows them apart (brief 284) and a second table would be a second
#: speller; `VIEW_KINDS` below is the one map from the social layer's `why`.
#: `loom.LOOM.name` and `reverie.REVERIE.name` ARE these two strings, and the
#: two arm sites pass `spec.name` rather than a constant: the faculty's name
#: is its arm kind and a second table would be a second speller. The equality
#: is asserted, not hoped for.
KIND_LOOM = "loom"
KIND_REVERIE = "reverie"
KIND_PREOCCUPATION = "preoccupation"
KIND_VIEW_OBJECT = "view.object"
KIND_VIEW_ACTIVITY = "view.activity"
#: **295 STEP 2 SPLITS THE ARM CLASS, BECAUSE THE TWO HALVES NOW HAVE
#: SEPARATE BUDGETS.** A faculty arm is something the mind armed out of its
#: own thinking (590: no arm cap holds it); a glance is
#: something the social layer raised from the robot's eyes. Both are arms --
#: neither is a question of Ryan's -- and from this landing they stop sharing
#: one cap. `ARM_KINDS` is still the union and still the membership test
#: `is_arm` reads, so no reader of the class changes meaning.
FACULTY_KINDS = (KIND_LOOM, KIND_REVERIE, KIND_PREOCCUPATION)
GLANCE_KINDS = (KIND_VIEW_OBJECT, KIND_VIEW_ACTIVITY)
ARM_KINDS = (*FACULTY_KINDS, *GLANCE_KINDS)
#: The CLOSED vocabulary. A `kind` outside it is UNREADABLE, which is not the
#: same state as absent -- see `curiosity_kind`.
CURIOSITY_KINDS = (*ARM_KINDS, KIND_QUESTION)
#: `brain/social/moment.py`'s `_note_view` takes `why` from
#: `interesting_view`, whose two returns are `"object"` and `"activity"`.
#: The map lives here with the vocabulary so the brain spells no kind.
VIEW_KINDS = {"object": KIND_VIEW_OBJECT, "activity": KIND_VIEW_ACTIVITY}

#: **THREE STATES, BECAUSE THERE ARE THREE** (results 292 s8.3's lesson). A
#: row whose `kind` is ABSENT is not a row whose `kind` is wrong, and neither
#: is one this reader could not parse. `decay_curiosities` counts all three
#: onto its pass row, and that count -- not a calendar date -- is what tells a
#: later brief the fallback may go.
KIND_FROM_FIELD = "field"
#: No `kind` key at all: written before 295 landed (2026-10-29). THE ROW IS
#: IDENTIFIED BY WHAT IT LACKS and never by being older than a date, because a
#: date compared against a clock is a fuse that fires when the clock moves.
KIND_ABSENT = "absent"
#: A `kind` key that is not a member of `CURIOSITY_KINDS`: a non-string, an
#: empty string, or a word no writer owns. The fallback answers for it too,
#: so the reading is never worse than it was before 295, and it is counted
#: apart so a writer that starts emitting one is visible.
KIND_UNREADABLE = "unreadable"
KIND_SOURCES = (KIND_FROM_FIELD, KIND_ABSENT, KIND_UNREADABLE)

DECAY_STATE = "mind.curiosity_decay"
#: Task 190: not a limit, a tripwire. `read_curiosities` reads the whole
#: `curiosity.*` population with no LIMIT, and this is the count at which it
#: says so -- the 2026-10-15 fault was a bound nobody could see being reached.
#: BRIEF 648: said once a boot and again at each doubling (`CeilingWarnings`),
#: never per read: from 09:30:18Z 11-26 it was said on every read, 981 times
#: in ten minutes, and buried the boot's real warnings.
CURIOSITY_SOFT_MAX = 2000
_CEILING = CeilingWarnings()

#: **BRIEF 648: EACH READER ASKS FOR WHAT IT USES.** A live reader (the open
#: rows, the arms, the decay, the digest) reads these statuses, as
#: `curiosity.is_open` reads a row (`str(row.get("status") or "open")`, so an
#: absent status is `open`); a reader of what was settled reads
#: `RESOLVED_STATUSES`. Both are a SEARCH of the store's
#: `state_curiosity_status` index (migration 0028), so the read costs the rows
#: it returns and not the ledger's whole history. Nothing is deleted, capped
#: or retracted: the archived and resolved rows stay, and a reader that needs
#: every one still has `read_curiosities(store)` (decisions 83, 187).
LIVE_STATUSES = ("open", "pursuing")
RESOLVED_STATUSES = ("resolved",)


def reset_ceiling_warnings() -> None:
    """A new boot for the ceiling's memory (a test's)."""
    _CEILING.reset()


def curiosity_key(question: str, prefix: str = "") -> str:
    """`brain/tools/memory.py:147`'s grammar: `curiosity.<slug>`, hyphenated."""
    body = "-".join(slug(question).split())[:48].strip("-") or "unnamed"
    return f"{CURIOSITY_PREFIX}{prefix}{body}"


def read_curiosities(
    store: StoreLike, limit: int | None = None, prefix: str = "", *,
    status: Sequence[str] | None = None, carrying: str | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    """Every `curiosity.<prefix><slug>` state row, as `(key, payload)`.

    **BRIEF 648: `status` and `carrying` NARROW THE READ IN SQL.** `status` (a
    tuple of `LIVE_STATUSES`, `RESOLVED_STATUSES`, ...) keeps the rows whose
    status, read as `is_open` reads it, is one of them; `carrying` (a field of
    `CARRIED_FIELDS`) the rows that carry that field. Both are expression columns of the
    store (`store._EXPR_COLUMNS`) on migration 0028's indexes. A store
    double that ignores the narrowing hands back more rows, never fewer, and
    every reader still applies its own filter, so the narrowing changes what
    is read and never what is chosen.

    **THE LIMIT WENT UNDER THE TABLE** (task 190). This read carried
    `limit=200` with the prefix as its only predicate, and on gx10-1
    2026-10-15 there were 277 `curiosity.*` rows: 77 of them were invisible
    to every caller, `live_arms` among them. The counts agreed with a direct
    SQL census anyway, which is the dangerous part -- the 77 cut off were all
    in the non-arm bucket, so loom read 4 of 4 and reverie 3 of 3 BY LUCK,
    and the first arm to sort past the cut would have been dropped from its
    own cap silently.

    So: no limit by default, and the FACULTY prefix goes into the WHERE
    rather than being filtered in Python after a capped read, which is what
    makes a caller's own bound (should one ever want one) a bound on its own
    population instead of on everybody's. A caller that does pass a limit and
    reaches it is told, because a silent truncation is exactly the fault
    above; `CURIOSITY_SOFT_MAX` says the same thing for the unbounded read,
    so an unbounded query over a growing table cannot grow quietly either.

    **THE PREFIX NARROWS WHAT IS RETURNED, NOT WHAT IS SCANNED.** The WHERE
    is a `LIKE`, and SQLite can use an index for a prefix `LIKE` only when
    the column's collation matches the operator's case sensitivity:
    `case_sensitive_like` is off by default and `state.key` is BINARY, so it
    cannot. Measured read-only on the live store 2026-10-15:
    `key LIKE 'curiosity.loom-%'` plans
    `SCAN state USING COVERING INDEX sqlite_autoindex_state_1` -- a full scan
    -- while `key >= 'curiosity.loom-' AND key < 'curiosity.loom.'` plans
    `SEARCH ... (key>? AND key<?)`. So what `prefix` saves here is the rows
    returned and JSON-decoded, which is the cost this function pays and the
    one the 200-row cap was hiding; it is not a cheaper scan.
    `tools/arm_expiry_repair.py`'s `key_range()` uses the range form and says
    so in its own docstring. Before task 190's review the two files stated
    opposite things about this same fact.
    """
    try:
        rows = store.query(
            "state",
            where=curiosity_where(prefix, status=status, carrying=carrying),
            order="key",
            limit=limit,
        )
    except Exception:  # noqa: BLE001
        log.warning("residents: curiosities could not be read", exc_info=True)
        return []
    if limit is not None and len(rows) >= limit:
        log.warning(
            "residents: curiosity read hit its limit (%d rows at limit=%d, prefix=%r): "
            "rows beyond it are invisible to this caller",
            len(rows), limit, prefix,
        )
    elif _CEILING.crossed(f"{prefix}|{status}|{carrying}", len(rows), CURIOSITY_SOFT_MAX):
        log.warning(
            "residents: %d curiosity rows read unbounded (prefix=%r, status=%r), over the "
            "%d soft ceiling; said again only when the count doubles",
            len(rows), prefix, status, CURIOSITY_SOFT_MAX,
        )
    out: list[tuple[str, dict[str, Any]]] = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, dict):
            out.append((str(row.get("key")), payload))
    return out


#: BRIEF 648: the fields a reader may keep the rows that carry, and the
#: store's expression column of each one's JSON type (migration 0028).
CARRIED_FIELDS = {"merged_into": "merged_into_type", "resolved_at": "resolved_at_type"}
#: A carried field's value: a stamp is an ISO string or epoch seconds.
CARRIED_TYPES = ("text", "integer", "real")


def curiosity_where(prefix: str = "", *, status: Sequence[str] | None = None,
                    carrying: str | None = None) -> dict[str, Any]:
    """BRIEF 648: the `where` `read_curiosities` reads with, spelled once, so
    a held read (`brain.social.moment.hold_tick_reads`) is the same call."""
    where: dict[str, Any] = {"key": {"like": f"{CURIOSITY_PREFIX}{prefix}%"}}
    if status is not None:
        where["curiosity_status"] = list(status)
    if carrying is not None:
        where[CARRIED_FIELDS[carrying]] = list(CARRIED_TYPES)
    return where


def read_live_curiosities(store: StoreLike, prefix: str = ""
                          ) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 648: the rows still open or being pursued (`LIVE_STATUSES`)."""
    return read_curiosities(store, prefix=prefix, status=LIVE_STATUSES)


def read_resolved_curiosities(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 648: the rows that were settled (`RESOLVED_STATUSES`)."""
    return read_curiosities(store, status=RESOLVED_STATUSES)


def read_merged_curiosities(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 648: the rows merged into another topic, whatever their status."""
    return read_curiosities(store, carrying="merged_into")


def read_stamped_curiosities(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 648: the rows carrying a `resolved_at`, whatever their status
    now (a resolved row re-opened and later archived keeps its stamp)."""
    return read_curiosities(store, carrying="resolved_at")


def curiosity_kind(row: Mapping[str, Any] | None) -> tuple[str | None, str]:
    """What the WRITER said this row is, and how that was known.

    Returns `(kind, source)` with `source` one of `KIND_SOURCES`:

      `field`       the row carries a `kind` in `CURIOSITY_KINDS`; `kind` is it
      `absent`      no `kind` key at all -- a row written before 295; `kind` None
      `unreadable`  a `kind` key this vocabulary does not hold; `kind` None

    The last two are deliberately not folded together. An absent field is a
    row nobody has rewritten since the field landed and is expected to go to
    zero; an unreadable one is a writer emitting something no reader owns and
    is never expected at all, so a single "not known" count would hide the
    second inside the first for as long as the first was non-zero.
    """
    if not isinstance(row, Mapping) or KIND_FIELD not in row:
        return (None, KIND_ABSENT)
    value = row.get(KIND_FIELD)
    if isinstance(value, str) and value in CURIOSITY_KINDS:
        return (value, KIND_FROM_FIELD)
    return (None, KIND_UNREADABLE)


def is_arm(key: str, row: Mapping[str, Any] | None) -> bool:
    """Is this row one the robot armed itself, or a question it was asked?

    **BRIEF 295: THE ROW ANSWERS, NOT THE KEY.** `row` is REQUIRED and may be
    an explicit `None` -- fail-open is for an explicit None, and a caller with
    no row in hand says so at its own call site rather than inheriting the old
    spelling test by forgetting an argument. With no readable `kind` this
    falls back to `ARM_PREFIXES` on the key, which is exactly the pre-295
    behaviour and no worse than it: the fallback's whole purpose is the rows
    already in the store when the field arrived.
    """
    kind, source = curiosity_kind(row)
    if source == KIND_FROM_FIELD:
        return kind in ARM_KINDS
    return _curiosity_body(key).startswith(ARM_PREFIXES)


def is_glance(key: str, row: Mapping[str, Any] | None) -> bool:
    """Is this row one the robot raised from its own EYES?

    **BRIEF 295 STEP 2.** `is_arm`'s younger sibling and the same shape: the
    writer's `kind` answers first, the key's prefix answers only for a row
    written before the field existed. The two are not independent --
    `GLANCE_KINDS` is a subset of `ARM_KINDS` and `GLANCE_PREFIXES` of
    `ARM_PREFIXES`, both asserted -- so every glance is an arm and the
    reflective budget is the arms that are not glances.

    It is a separate function rather than an argument to `is_arm` because the
    two questions have different answers for the same row and a caller that
    wanted one and got the other would be silently wrong about a budget.
    """
    kind, source = curiosity_kind(row)
    if source == KIND_FROM_FIELD:
        return kind in GLANCE_KINDS
    return _curiosity_body(key).startswith(GLANCE_PREFIXES)


def curiosity_budget(key: str, row: Mapping[str, Any] | None) -> str:
    """Which of the four budgets this row is counted against. ONE OWNER.

    **BRIEF 295 STEP 2.** Before this there were two spellings of the budget
    question -- the comprehension in `curiosity.decay_curiosities` and the
    ternary in `drop_curiosity` -- and they agreed only as long as nobody
    added a budget. This landing adds one, so they are folded into the
    function both now call: a row is in exactly one budget, the enforcer and
    the ledger row say the same word, and a fifth budget is one edit.

    The order matters and is the order of the branches: ephemeral first
    because `ephemeral` is a property of the row rather than of its class,
    then glance, then the faculty arms, then everything else -- the questions
    Ryan asks, which is what the durable class is for.
    """
    #: BRIEF 449 (6): A GLANCE STAYS IN ITS OWN BUDGET when it is ephemeral --
    #: the minter asks for `ephemeral` so two opportunities promote it, and the
    #: flag must not move it into the budget the robot's other wonderings share.
    if is_glance(key, row):
        return BUDGET_GLANCE
    if row is not None and row.get("ephemeral"):
        return BUDGET_EPHEMERAL
    if is_arm(key, row):
        return BUDGET_REFLECTIVE
    return BUDGET_DURABLE


#: BRIEF 590: `curiosity_keep_rank` (what a budget KEPT when over cap: the
#: most salient, the youngest glance) is gone with the caps it ranked for.
#: Nothing is archived by rank; the gate's per-tick view takes the most
#: wanted (`curiosity.candidates`).

def _curiosity_body(key: str) -> str:
    """A `curiosity.` key with its prefix off; any other key unchanged.

    One speller for the strip `is_arm` and `is_glance` both need: a reader
    that wrote `key[10:]` by hand is how the prefix tests drift apart.
    """
    return key[len(CURIOSITY_PREFIX):] if key.startswith(CURIOSITY_PREFIX) else key


def live_arms(store: StoreLike, prefix: str, now: float) -> list[tuple[str, dict[str, Any]]]:
    """The unarchived arms of one faculty, for its arm cap (`IV:710-741`)."""
    out = []
    for key, row in read_live_curiosities(store, prefix=prefix):
        body = key[len(CURIOSITY_PREFIX):]
        if not body.startswith(prefix):
            continue
        if row.get("status") in ("archived", "abandoned", "resolved"):
            continue
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            continue
        out.append((key, row))
    return out


def expired_arms(store: StoreLike, prefix: str, now: float) -> list[tuple[str, dict[str, Any]]]:
    """`live_arms`' mirror: the arms this faculty LOST to its shelf life.

    Task 178. `live_arms` drops an expired arm silently, which is right for a
    cap and wrong for a record: once loom and reverie pass an `expires_in_s`,
    the cap turns over by thoughts QUIETLY EXPIRING UNSPOKEN, and a faculty
    whose every arm ages out looks identical from the ledger to one that is
    working. So the same predicate is written once more with the sign flipped
    and the count goes on the pass row.

    NOT the same set as "not live": an archived, abandoned or resolved arm is
    excluded here too, because those were DISPOSED OF and this counts the ones
    nothing ever did anything with. An arm with no `expires_at` is likewise not
    expired -- that is preoccupation's and any future faculty's business, and
    before 178 it was loom's and reverie's whole population.
    """
    out = []
    for key, row in read_live_curiosities(store, prefix=prefix):
        body = key[len(CURIOSITY_PREFIX):]
        if not body.startswith(prefix):
            continue
        if row.get("status") in ("archived", "abandoned", "resolved"):
            continue
        expires = epoch(row.get("expires_at"))
        if expires is None or now < expires:
            continue
        out.append((key, row))
    return out


#: **THE SENTENCE FIELD, BESIDE THE WRITER** (262 amendment). `arm_curiosity`
#: writes a curiosity's sentence under `question` at `:474`, not `text` --
#: which is the fault 262's section 2.1 found and then generalised wrongly.
#: The other four domains declare theirs this way; this one was still the
#: console's own spelling, so the console held one literal no writer owned.
#: gx10-1 read `7b3b11bb` and caught that the fix had left its own instance
#: out, which is the census-short-of-its-subject shape for the third time
#: tonight.
SENTENCE_FIELD = "question"


#: BRIEF 277: HOW A QUESTION WAS BORN, not which module typed it.
#: `origin` has always been the faculty name, which answers a different
#: question from the one its readers ask. An arm born of the head turning
#: toward something carries this instead, and `brief.top_curiosity` skips it:
#: a glance resolves by LOOKING, not by a web search. Reader and writer share
#: it as one constant -- `brain/social/moment.py` writes it,
#: `brain/mind_loop/brief.py` reads it, and neither spells it.
VIEW_ORIGIN = "view"


def arm_curiosity(
    store: StoreLike,
    *,
    now: float,
    faculty: str,
    kind: str,
    arm_id: str,
    question: str,
    watch_terms: Sequence[str],
    refractory_s: float,
    expires_in_s: float | None = None,
    about: str | None = None,
    person: str | None = None,
    beat_ids: Sequence[str] = (),
    origin: str | None = None,
    ephemeral: bool = False,
    thought: str | None = None,
) -> str:
    """`inner_voice.py:655`, `curiosity.py:50-59,290-313`: the durable arm.

    "the best candidate becomes a durable `loom-*`/`reverie-*` curiosity at
    salience 0.5 with a trigger `{verbs:[], classes: watch_terms,
    refractory_s: opp_refract}`". The trigger vocabulary is open
    (`curiosity.py:290-313`, the 2026-06-15 SEV-bind realignment: "no fixed
    taxonomy"), so `verbs` is empty by construction and the watch terms are
    the classes.

    **`kind` IS REQUIRED AND HAS NO DEFAULT** (brief 295 step 1). A default
    here would be an arm class nobody chose, and the whole of 295 is that
    arm-ness belongs to the writer rather than to the spelling of the key. It
    is written onto the row and carried onto the ledger row beside `origin`,
    because two spellings of one fact is how this family goes wrong.
    """
    key = f"{CURIOSITY_PREFIX}{arm_id}"
    #: **BRIEF 879 (b): A BEAT THAT CARRIES THE OVERHEARD MARK FORMS NO ITEM
    #: WITHOUT CARRYING IT** (decision 339), and a turn he denied a line told
    #: from (`turn_marks.MARK_NOT_HIS`) forms nothing again: an item whose
    #: every ground is such a turn is not armed. Unmarked beats, a null
    #: speaker included, form items as before.
    from . import turn_marks

    beat_marked = turn_marks.beat_marks(store, beat_ids) if beat_ids else {}
    if beat_marked:
        grounds, other = turn_marks.grounds_of({"beat_ids": list(beat_ids)})
        not_his = {k for k, m in beat_marked.items() if m == turn_marks.MARK_NOT_HIS}
        if not other and grounds and {f"t{t}" for t in grounds} <= not_his:
            log.info("residents: %s not armed: its every ground is a turn not his", key)
            return key
    overheard_beats = sorted(k for k, m in beat_marked.items()
                             if m == turn_marks.MARK_OVERHEARD)

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        #: BRIEF 547 (planning's rider): built from the row AS IT IS NOW, so a
        #: spike, a promotion or a resolve the other process landed between a
        #: read and this write is the row this re-arm starts from.
        existing = row or {}
        payload = {
            "question": truncate(question, 2000),
            #: 697 B: the faculty's own thought, beside the line to him that
            #: the row is asked by; absent for every other writer.
            **({"thought": truncate(thought, 2000)} if thought else {}),
            "topic": about,
            "status": existing.get("status") or "open",
            #: 277: defaults to the faculty, so every existing caller is
            #: unchanged; a caller that knows how the question was born says so.
            "origin": str(origin or faculty),
            #: 295: the writer's own arm class, read by `is_arm` and the console.
            KIND_FIELD: str(kind),
            #: BRIEF 449 (6): the glance minter asks for an ephemeral row so two
            #: touches can promote it (`curiosity.spike`); a row already promoted
            #: stays durable when it is re-armed.
            "ephemeral": bool(ephemeral) and not existing.get("promoted_at"),
            "salience": ARM_SALIENCE,
            "trigger": {
                "verbs": [],
                "classes": [str(t) for t in watch_terms],
                "person": person,
                "refractory_s": float(refractory_s),
            },
            "beat_ids": [str(b) for b in beat_ids],
            #: BRIEF 879 (b): the cited beats that were overheard, carried.
            **({OVERHEARD_BEATS_FIELD: overheard_beats} if overheard_beats else {}),
            "last_seen": iso(now),
            "last_touched_ts": now,
            "last_decay_ts": as_float(existing.get("last_decay_ts"), now),
            "first_seen": existing.get("first_seen") or iso(now),
            "times": as_int(existing.get("times")) + 1,
        }
        if expires_in_s is not None:
            payload["expires_at"] = iso(now + expires_in_s)
        #: BRIEF 449: what pursuit and promotion wrote on the row survives a re-arm.
        for name in ARM_KEPT_FIELDS:
            if name in existing:
                payload[name] = existing[name]
        return payload

    #: BRIEF 547: a compare-and-set (`common.cas_row`, `set_if`), never the
    #: plain write; no ledger row for an arm that did not land.
    landed = cas_row(store, key, change, writer=WRITER)
    if landed is None:
        return key
    payload = landed
    append_ledger(
        store,
        MEMORY_SOURCE,
        {
            "event": "note_curiosity",
            "family": MEMORY_FAMILY,
            "run_id": None,
            "session_id": None,
            "key": key,
            "question": payload["question"],
            #: The ledger row carries the SAME origin as the state row: two
            #: spellings of one fact is how this family goes wrong.
            "origin": payload["origin"],
            #: 295: and the SAME kind, for the same reason.
            KIND_FIELD: payload[KIND_FIELD],
            "ephemeral": payload["ephemeral"],
            "salience": ARM_SALIENCE,
        },
        writer=WRITER,
    )
    return key


#: BRIEF 449: the fields a re-arm keeps -- the spikes and promotion
#: (`curiosity.spike`), and the opportunity, its count and the looks
#: (`mind.pursuit`).
ARM_KEPT_FIELDS = ("spikes", "promoted_at", "opportunity", "opportunities", "looks")


#: BRIEF 444: `entities.kind` for perception's object rows (`perception/
#: objects.py`'s `ENTITY_KIND`, spelled in `docs/contracts/store.md`).
ENTITY_OBJECT_KIND = "object"
#: BRIEF 444: HOW LONG BEFORE A SIGHTING AN `entities` ROW MUST BE TO MEAN THE
#: LABEL WAS HELD BEFORE IT. 277's measured p90 of the room leave-to-return gap
#: (`brain/social/moment.py:VIEW_NEW_AFTER_S`, held equal by test 444): a row
#: born inside it belongs to this same presence -- perception writes the row
#: before the brain reads the payload, and re-mints keys within it -- and a row
#: older than it is the label having been here before.
VIEW_SIGHTING_S = 10578.2
#: BRIEF 444: the decay pass's archive reason for a glance at a known label.
KNOWN_FIXTURE = "known fixture"


#: BRIEF 448: HOW LONG A LABEL STAYS HELD AFTER ITS LAST SIGHTING. Ryan's
#: question 2026-11-12 03:27Z ("'never held' is a long time, does that
#: decay?"): 444 read the whole table with no lower bound, so a candle put away
#: in September and lit again in March was not new. The span is the one the
#: durable class already uses for "untouched" (`DURABLE_ABANDON_S`, 30 days),
#: A WORKING VALUE until a measured distribution of long absences says
#: otherwise (448's DONE reads the long-gap distribution on gx10-1).
VIEW_FORGOTTEN_S = DURABLE_ABANDON_S


def _object_rows(store: StoreLike, label: object, where: Mapping[str, Any], *,
                 order: str | None = None) -> list[Mapping[str, Any]] | None:
    """One `entities` read for an object label; None when refused or unreadable."""
    if not isinstance(label, str) or not label.strip():
        log.warning("residents: a label check for %r was refused", label)
        return None
    query = getattr(store, "query", None)
    if not callable(query):
        return None
    try:
        return list(query("entities", where={
            "kind": ENTITY_OBJECT_KIND, "label": label, **where},
            order=order, limit=1))
    except Exception:  # noqa: BLE001 - a read that fails mints nothing
        log.warning("residents: the entities read for a label failed", exc_info=True)
        return None


def _held_names(label: object, names: Sequence[object]) -> list[object] | None:
    """BRIEF 702c: the label, then each other name (non-empty strings, no
    repeats); None when the label itself is refused at the boundary."""
    if not isinstance(label, str) or not label.strip():
        log.warning("residents: a label check for %r was refused", label)
        return None
    out: list[object] = [label]
    for name in names or ():
        if isinstance(name, str) and name.strip() and name not in out:
            out.append(name)
    return out


def _kept_record(store: StoreLike) -> tuple[dict[str, Any] | None, bool]:
    """BRIEF 831: the per-label record the object expiry keeps for the rows it
    deletes (`objects_expiry.LABEL_SEEN`), and whether it was read."""
    from . import objects_expiry

    if not callable(getattr(store, "get", None)):
        return None, True
    try:
        return objects_expiry.label_seen(store), True
    except Exception:  # noqa: BLE001 - an unread record is not "never seen"
        log.warning("residents: the kept label record could not be read", exc_info=True)
        return None, False


def label_held_before(store: StoreLike, label: object, before: float, *,
                      names: Sequence[object] = ()) -> bool | None:
    """BRIEF 444/448: was the label in the room within the horizon before `before`?

    A row counts when it was born before this sighting's presence (older than
    `VIEW_SIGHTING_S`) AND last seen within `VIEW_FORGOTTEN_S` of `before`:
    its life overlaps the horizon. `last_seen`, not `ts`, is the end, because
    gx10-1 tracks some fixtures on one row for 36 days (shelf, poster). True or
    False from the table; None when the label is not a non-empty string
    (refused at this boundary) or the store cannot be read -- a caller never
    treats None as "new".

    BRIEF 702c: A THING HELD UNDER A FORMER NAME WAS HELD. `names` are the
    other names the thing may have been held under (`labels.former_names`:
    its name history and the live table's aliases of it); a row under any of
    them counts. True on the first hit; None when no name hit and a read failed.

    BRIEF 831: A DELETED ROW STILL COUNTS. The nightly deletes an object row
    seen on one day only, after folding its label's first and last sighting
    into a kept record; a label held there by the same test is held.
    """
    asked = _held_names(label, names)
    if asked is None:
        return None
    from . import objects_expiry

    kept, read = _kept_record(store)
    unread = not read
    for name in asked:
        first, last = objects_expiry.label_span(kept, str(name))
        if (first is not None and last is not None
                and first < float(before) - VIEW_SIGHTING_S
                and last >= float(before) - VIEW_FORGOTTEN_S):
            return True
        rows = _object_rows(store, name, {
            "ts": {"<": iso(float(before) - VIEW_SIGHTING_S)},
            "last_seen": {">=": iso(float(before) - VIEW_FORGOTTEN_S)}})
        if rows:
            return True
        unread = unread or rows is None
    return None if unread else False


def label_last_seen(store: StoreLike, label: object, before: float, *,
                    names: Sequence[object] = ()) -> float | None:
    """BRIEF 448: the label's last sighting before this presence, or None if never.
    BRIEF 702c: under the label or any of `names`, the latest.
    BRIEF 831: the later of `entities` and the kept record of deleted rows."""
    from . import objects_expiry

    last: float | None = None
    asked = _held_names(label, names) or []
    kept = _kept_record(store)[0] if asked else None
    for name in asked:
        first, at = objects_expiry.label_span(kept, str(name))
        if (first is not None and at is not None
                and first < float(before) - VIEW_SIGHTING_S
                and (last is None or at > last)):
            last = at
        rows = _object_rows(store, name, {
            "ts": {"<": iso(float(before) - VIEW_SIGHTING_S)}}, order="last_seen desc")
        if rows:
            at = epoch(rows[0].get("last_seen")) or epoch(rows[0].get("ts"))
            if at is not None and (last is None or at > last):
                last = at
    return last


def new_label_question(label: str, last_seen: float | None) -> str:
    """BRIEF 448 (2): the wording names the gap."""
    if last_seen is None:
        return f"I haven't seen a {label} in this room before."
    return (f"I haven't seen a {label} in here since "
            f"{local_dt(last_seen).strftime('%B %-d')}.")


def open_row(store: StoreLike, key: str) -> dict[str, Any] | None:
    """BRIEF 444: the curiosity row at `key` if it is open, else None."""
    row = _raw(store, key)
    if row is None or (row.get("status") or "open") != "open":
        return None
    return row


def known_fixture(store: StoreLike, row: Mapping[str, Any]) -> bool:
    """BRIEF 444 (3): an open `view.object` row about a label held before its birth.

    BRIEF 448 (3): "held" is `label_held_before`'s, so the same 30-day horizon:
    a row minted for a long-absent object is not archived as a fixture.
    """
    if row.get(KIND_FIELD) != KIND_VIEW_OBJECT:
        return False
    born = epoch(row.get("first_seen"))
    if born is None:
        return False
    return label_held_before(store, row.get("topic"), born) is True


#: TASK 219 step 1: the bound on a note handed out of this module.
#:
#: 320 CHARACTERS, read from the live population and not invented. All
#: `curiosity.{loom,reverie,preoccupation}-*` rows holding a `question`,
#: measured read-only on gx10-1 2026-10-17 (lengths only, no text): n=98,
#: min 42, median 135, p95 279, max 292. So 320 truncates 0 of 98 -- it is a
#: ceiling on the pathological row, not a cut on the real ones, and the figures
#: are pinned here to be re-read when the distribution is next taken.
#:
#: **THIS IS NOT STEP 2'S 400 AND MUST NOT BE RECONCILED WITH IT.** 400 bounds
#: the REPLY the robot speaks; this bounds the NOTE handed in to it. Different
#: subject, different population, different consequence for exceeding it -- a
#: clamp bounds a quantity only in the units it was derived for.
#:
#: The write side is 2,000 (`arm_curiosity` above, `truncate(question, 2000)`),
#: which is why a bound HERE is needed at all: a 2,000-character realization
#: would otherwise reach a prompt whole.
NOTE_CHARS = 320


#: BRIEF 940 (decision 393): the marks of a curiosity that no longer stands
#: as something it asked: retired or taken back (`curiosity.retire`,
#: `curiosity.take_back`: `retracted_by`), or archived as retracted or
#: forgotten (`findings.WITHDRAWN_WHY`, the same two words).
CURIOSITY_RETRACTED_FIELD = "retracted_by"
CURIOSITY_WITHDRAWN_WHY = frozenset({"retracted", "forgotten"})


def curiosity_withdrawn(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 940: is this curiosity row withdrawn (never said, never shown
    on a page read)? A resolved or decayed row is closed, not withdrawn:
    what it asked was asked. Pure."""
    return isinstance(row, Mapping) and (
        row.get(CURIOSITY_RETRACTED_FIELD) is not None
        or str(row.get("archived_why") or "") in CURIOSITY_WITHDRAWN_WHY)


def note_for_key(store: StoreLike, key: str, *, limit: int = NOTE_CHARS,
                 now: float | None = None) -> str:
    """TASK 219 step 1: one curiosity key in, that row's own `question` out.

    **THE ONE RESOLVER, and it lives here because this is where the row is
    WRITTEN** (`arm_curiosity` above writes `question`). The act site
    (`brain/social/perform._words`) calls this and nothing else; there is
    deliberately no second spelling in `brain`, because two readers of one
    row is the fault this repo keeps paying for.

    WHAT IT IS FOR. The agenda item carries the faculty's key
    (`agenda.Item.store_key`) and never the realization text -- the text is the
    robot's own sentence and lives in this row. Before 219 nothing joined the
    two, so 213's frame quoted the KEY to the model as the thing the robot had
    been meaning to say.

    **A MISS IS "" AND NEVER A GUESS.** No row, no `question`, a non-string, a
    store that raises, or a key outside this module's own namespace: all of them
    return "", and the caller's branch on "" is structural (a key was carried
    and nothing resolved) rather than a judgement about the key's shape. There
    is no regex here and no grammar: the only test is whether this store has
    that row with that text.

    The namespace guard is not a discriminator -- it is this reader refusing to
    read rows it does not own. Without it an arbitrary `state` key with a
    `question` field would resolve, which would make the note's provenance
    whatever the caller happened to pass.
    """
    name = str(key or "")
    #: BRIEF 456: THE NIGHT'S NOTE IS THE ONE KEY OUTSIDE THE NAMESPACE, and
    #: it is matched whole and read by its own module -- the guard below
    #: still refuses every other `state` key. One resolver, still.
    from . import correspond

    if name == correspond.STORE_KEY:
        return truncate(correspond.note_text(store), int(limit))
    #: BRIEF 492: A GOAL'S FINDING is the second, matched by its own prefix
    #: and read by the module that wrote it.
    from . import goals

    if name.startswith(goals.FINDING_KEY_PREFIX):
        return truncate(goals.finding_note(store, name), int(limit))
    #: BRIEF 513: A TASK'S ITEM -- due, or what it found -- is the third.
    from . import intentions

    if name.startswith((intentions.TASK_NOTE_PREFIX, intentions.FOUND_NOTE_PREFIX)):
        return truncate(intentions.task_note(store, name), int(limit))
    #: BRIEF 686 (7): A SENTENCE THAT ENTERED OR LEFT ITS SOUL is the fourth,
    #: matched by its own prefix and read by the module that wrote it.
    from . import selfhood

    if name.startswith(selfhood.OBS_PREFIX):
        return truncate(selfhood.note(store, name), int(limit))
    #: BRIEF 730 (1): WHAT IT LOOKED UP ITSELF is the fifth, matched by its
    #: own prefix and read by the module that harvested it.
    from . import found

    if name.startswith(found.KEY_PREFIX):
        return truncate(found.note(store, name), int(limit))
    #: BRIEF 730 (3): A FOLLOW-UP ON A PLAN OR AN EVENT OF HIS is the sixth.
    from . import followups

    if name.startswith(followups.KEY_PREFIX):
        return truncate(followups.note(store, name), int(limit))
    #: BRIEF 730 (2): A STORY FROM THE FEEDS is the sixth.
    from . import feed

    if name.startswith(feed.KEY_PREFIX):
        return truncate(feed.note(store, name), int(limit))
    #: BRIEF 752: SOMETHING IT HAS BEEN INTO, a top interest or strong taste.
    from . import interests

    if name.startswith(interests.KEY_PREFIX):
        return truncate(interests.note(store, name), int(limit))
    #: BRIEF 859: WHAT HE ASKED IT TO THINK OVER, and what it came to.
    from . import asked

    if name.startswith(asked.KEY_PREFIX):
        return truncate(asked.note(store, name), int(limit))
    #: BRIEF 867: a view of its own, told once per state.
    from . import position

    if name.startswith(position.TELL_PREFIX):
        return truncate(position.note(store, name), int(limit))
    if not name.startswith(CURIOSITY_PREFIX):
        return ""
    row = _raw(store, name)
    if not isinstance(row, Mapping) or curiosity_withdrawn(row):
        return ""
    question = row.get("question")
    if not isinstance(question, str):
        return ""
    #: BRIEF 369 (3): A WORKED TOPIC IS RAISED WITH WHAT WAS FOUND ON IT. The
    #: text is the row's own question and then its newest details, both
    #: written on this row; a row with no work reads exactly as before.
    if row.get("work"):
        import time

        from .topics import with_details

        #: BRIEF 716 (c): never a finding about its own error, said to him.
        #: BRIEF 723: on the wall's clock unless told, so a finding about his
        #: body the camera saw past the hour is not in the words.
        #: BRIEF 728: a topic with a sourced detail leads with what it found
        #: and asks nothing (`with_details(detail_first=True)`).
        return truncate(with_details(row, chars=int(limit) // 4,
                                     question_chars=int(limit) // 3, own_errors=False,
                                     now=time.time() if now is None else float(now),
                                     detail_first=True, detail_chars=int(limit)),
                        int(limit))
    return truncate(question.strip(), int(limit))


def inferred_mark(store: StoreLike, key: str) -> str:
    """BRIEF 654: DECISION 214's MARK WHEREVER AN INFERENCE REACHES A REPLY OR
    A RAISE. `people.THOUGHT_MARK` when the words `key` resolves to are the
    robot's own -- a curiosity row (its question, what it found on it, a
    realization) or a goal's finding, both things it wondered or worked out
    itself, never his words -- or a `fact.*` row it inferred
    (`people.is_thought`); "" for anything else (his told fact, a ritual, an
    intention, a key with no row). Never raises.

    2026-11-26 22:41:59Z the raise of `curiosity.whether-the-recall-tool-s`
    quoted its own question and findings with no mark, and the robot then
    said them to him as a line he had said; he had not."""
    from . import goals, people

    name = str(key or "")
    try:
        if name.startswith(CURIOSITY_PREFIX):
            return people.THOUGHT_MARK if isinstance(_raw(store, name), Mapping) else ""
        if name.startswith(goals.FINDING_KEY_PREFIX):
            return people.THOUGHT_MARK
        if name.startswith("fact."):
            got = store.get("state", name)
            body = got.get("json") if isinstance(got, Mapping) else None
            return people.THOUGHT_MARK if people.is_thought(body) else ""
    except Exception:  # noqa: BLE001 - an unread row carries no mark
        log.debug("residents: the mark of %s was not read", name, exc_info=True)
    return ""


#: BRIEF 568: the archive reason for a page question whose gap the page's
#: writer filled (`page_cards.arm_missing`): nothing is left to ask.
GAP_FILLED = "gap filled"


#: The archive reasons this writer produces, as KINDS. A `why` outside the set
#: is recorded as `other` and counted, never passed through: the reasons are
#: ours (they are literals at the call sites in `curiosity.decay_curiosities`),
#: but a row that forwards an unvetted string is one caller away from carrying
#: a slug, and this row's whole contract is counts and kinds.
DROP_KINDS = ("expired", "ephemeral untouched 3 h", "durable untouched 30 d",
              #: BRIEF 396: a curiosity minted from a null observation.
              "retracted",
              #: BRIEF 444: a glance at a label the room already held.
              KNOWN_FIXTURE,
              #: BRIEF 486: a reflective arm let go for a stronger newcomer.
              "displaced",
              #: BRIEF 550: a question on or about a person he had forgotten
              #: (`pages.forget_page`; `pages.REFUSED_FORGOTTEN`).
              "forgotten",
              #: BRIEF 568: a page question whose gap the page filled.
              GAP_FILLED)


def drop_kind(why: str) -> str:
    """`why` as a closed kind. The budget overflows carry their cap's value in
    the sentence (`over the ephemeral budget (10)`), so they fold to the budget
    name -- otherwise changing a cap would split one series in two with nothing
    saying so."""
    if why in DROP_KINDS:
        return why
    #: **295 STEP 2: THE BUDGET NAMES COME FROM `BUDGET_NAMES`, NOT FROM A
    #: SECOND TUPLE HERE.** This list was spelled out as
    #: `("ephemeral", "reflective", "durable")` and the fourth budget's drops
    #: fell straight through it to `"other"` -- found by the re-aimed arm in
    #: `tests/rules/test_289_*`, which asserted the kind rather than only the
    #: `budget` field, and not by reading this function. A budget whose
    #: overflow is recorded as `other` is a cap nobody can see being reached,
    #: which is the 2026-10-15 fault task 190 was written for.
    #: BRIEF 568: every class, not only the capped ones, so a row archived by
    #: a cap that no longer exists (the durable one, before 568) still reads
    #: as the overflow it was -- `page_cards.arm_missing` re-arms by this.
    for name in BUDGET_NAMES:
        if why.startswith(f"over the {name} budget"):
            return f"over_cap:{name}"
    return "other"


#: BRIEF 546: the closed statuses (`curiosity.CLOSED_STATUSES` is this tuple):
#: a row in one of them is never archived over.
CURIOSITY_CLOSED = ("archived", "abandoned", "resolved")


def drop_curiosity(store: StoreLike, key: str, now: float, why: str, *,
                   fields: Mapping[str, Any] | None = None,
                   over_cap: bool = False) -> None:
    """Archive one row. `curiosity.py:576-591`: the overflow is abandoned.

    **AND IT LEAVES A LEDGER ROW (brief 195 step 2).** Until now this wrote
    only to the `state` row it archives, so a drop was recoverable solely from
    the row's own `archived_why` -- and the pass's aggregate lived in a state
    row overwritten every 300 s. All-time ledger events containing `decay`
    were 0 (gx10-1's census).

    The row carries the KIND and the key's BUDGET, never the key: a
    `curiosity.<slug>` key is his content, which is why the state table's keys
    are counted by prefix and never listed.
    """
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        #: BRIEF 546: only a row still OPEN is archived: one the other
        #: process resolved since the caller read it keeps its answer.
        #: BRIEF 570: `over_cap` also takes a row archived ONLY by a budget's
        #: count (`over_cap:*`), so it is put down for what it is now and not
        #: left on a reason that no longer archives anything.
        if row is None or (row.get("status") in CURIOSITY_CLOSED and not (
                over_cap and row.get("status") == "archived"
                and drop_kind(str(row.get("archived_why") or "")).startswith("over_cap:"))):
            return None
        row["status"] = "archived"
        row["archived_at"] = iso(now)
        row["archived_why"] = why
        #: BRIEF 396: a caller's own marks on the same write (the retraction's id).
        row.update(dict(fields or {}))
        return row

    #: BRIEF 546: a compare-and-set (`common.cas_row`), put on the row as it
    #: is now; nothing written, no ledger row, when it is no longer open.
    row = cas_row(store, key, change, writer=WRITER)
    if row is None:
        return
    #: BRIEF 943 (c1): a question archived as retracted or forgotten (or
    #: stamped `retracted_by`) takes its findings out of the standing index.
    if curiosity_withdrawn(row):
        settle_findings(store, writer=WRITER, keys=[key])
    #: AFTER the write, so a row that failed to archive leaves no record saying
    #: it did; and never raising, because accounting must not cost the drop.
    try:
        append_ledger(store, MEMORY_SOURCE, {
            "event": "curiosity.drop",
            "at": now,
            "ts": iso(now),
            "kind": drop_kind(why),
            #: 295: the ROW answers, not the key. `row` is the payload this
            #: function already read and archived, so a question of his whose
            #: slug collides with a faculty prefix is recorded as the
            #: `durable` drop it is. **STEP 2: through `curiosity_budget`, the
            #: one owner**, so a glance dropped by the glance cap is recorded
            #: as a `glance` drop and not -- as it would have been between 289
            #: and this landing -- as a `reflective` one. The field's meaning
            #: is unchanged and its POPULATION steps here, exactly as 289 s5
            #: recorded the previous step.
            "budget": curiosity_budget(key, row),
        }, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the drop
        log.warning("residents: the curiosity drop row was not written", exc_info=True)


def _raw(store: StoreLike, key: str) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, dict) else None


def _write(store: StoreLike, key: str, payload: Mapping[str, Any]) -> None:
    # `store.set` directly, not `write_state`: a curiosity row is the memory
    # tool's key (`curiosity.<slug>`) and must NOT take the mind's prefix.
    try:
        store.set("state", key, {"json": dict(payload)}, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("residents: curiosity %s could not be written", key, exc_info=True)


def decay_curiosities(store: StoreLike, now: float, *,
                      could_ask: bool | None = None,
                      should_stop: Any = None) -> dict[str, Any]:
    """The decay commit and the three budgets. MOVED to `mind.curiosity`.

    Task 18 built this here, beside the row helpers. Task 20 Part B.4 built the
    curiosity engine and moved the body there, so the decay lives beside the
    `add`/`spike`/`progress`/`resolve` it decays. This forward stays because the
    300 s job (`mind_curiosity_decay`) and its tests name `residents`, and a
    rename would be churn for no gain.

    The import is inside the function on purpose: `mind.curiosity` imports the
    row helpers from this module, so a module-level import would be a cycle.
    """
    from .curiosity import decay_curiosities as _impl

    #: BRIEF 625: `could_ask` None reads whether he could be asked now.
    #: BRIEF 938: `should_stop`, read between the pass's batches.
    return _impl(store, now, could_ask=could_ask, should_stop=should_stop)


# --------------------------------------------------------------- rest beats

REST_STATE = "mind.rest_beats"
#: `brain/turn/gates.py`'s `REST_STATE_KEY`: the rest gate is the sole writer
#: of this row and the only producer of the flip this resident watches.
REST_ROW = "rest"
#: `IV:2512-2545`: the wake reason is mapped to prose. The two wordings are
#: `route_effects.rest_beat`'s, so a beat reads the same whoever admitted it.
DOZE_TEXT = "settled into a doze"
WAKE_TEXT = "came back up out of the doze"


def rest_beats(store: StoreLike, now: float) -> dict[str, Any]:
    """`IV:2512-2545`: on a `rest.resting` flip, admit a moment.

    The daemon watched `rest.json`; here the row is `state.rest`, written by
    the rest gate (`brain/turn/gates.py:725`, "the sole writer of state.rest").
    The first sight of the row is not a flip: a brain that starts while the
    robot is already dozing has not just dozed off.
    """
    try:
        row = store.get("state", REST_ROW)
    except Exception:  # noqa: BLE001
        return {"skipped": "rest row unreadable"}
    payload = (row or {}).get("json")
    if not isinstance(payload, Mapping):
        return {"skipped": "no rest row"}
    resting = bool(payload.get("resting"))
    state = read_state(store, REST_STATE) or {}
    was = state.get("resting")
    out: dict[str, Any] = {"resting": resting, "beat": None}
    if was is None:
        out["skipped"] = "first sight"
    elif bool(was) != resting:
        #: BRIEF 467 (3): the flip's own cause (`decay`, or the wake's or
        #: stir's reason) -- `reason` is the last reset, "boot" after every
        #: restart until a wake, which is why 462's beats all read "(boot)".
        #: A row from before 467 carries no `cause` and reads as it did.
        reason = str(payload.get("cause") or payload.get("reason") or "")
        prose = DOZE_TEXT if resting else WAKE_TEXT
        if reason:
            prose = f"{prose} ({reason})"
        out["beat"] = admit_moment(store, prose, now=now, source="rest")
    write_state(
        store, REST_STATE, {"resting": resting, "ts": now, "at": iso(now)}, writer=WRITER
    )
    return out


# ---------------------------------------------------------- the two drains

#: `IV:515-518`, verbatim: the voiced gate's horizons. "must COVER that TTL +
#: delivery lag" is why the give-up is 2,400 s and not the proposal's 1,800 s
#: TTL.
VOICED_WAIT_S = 20.0
VOICED_GIVEUP_S = 2400.0
#: `IV:519`: the pending ledger's cap.
PENDING_CAP = 24

#: How long after the *delivering turn* a still-unwritten `speech_outcome`
#: stops meaning "wait" and starts meaning "the mark never landed" (task 23
#: Part B; the value is the planning session's, 2026-09-07).
#:
#: The recorder writes the outcome at `audio.end` or at the cancel, so the only
#: thing a NULL can legitimately mean is "this reply is still being spoken".
#: Past this horizon a NULL is not a long reply, it is a mark that was never
#: written -- a defect to count, not a reply to credit -- so the gate answers
#: "not heard" and the drain records it.
#:
#: THE MARGIN IS NARROWER THAN THE ROUND NUMBER SUGGESTS. The longest reply
#: measured on either box is `bench/21/partB/12-turn-rows.txt` turn 2898:
#: `spoken_ms` 90 511, `pcm_s` 109.32, and **137.31 s of wall clock** from the
#: turn row to `audio.end`. The horizon runs from the delivering turn, so that
#: reply would have had about 43 s to spare. That is the reason this is a knob
#: and not a literal: if a longer reply ever appears, `BRAIN_DRAIN_OUTCOME_
#: HORIZON_S` moves without a deploy, and the failure it would otherwise cause
#: is a moment dropped that should have been kept.
#:
#: This is measured from the delivering turn, not from the pending entry: the
#: entry is stamped when the reflective carrier fired, and the delivery can sit
#: behind other speech for minutes before it starts. `VOICED_GIVEUP_S` keeps
#: its own meaning -- it is the horizon for a proposal that was never delivered
#: at all, which is a different thing from one delivered without a mark.
OUTCOME_HORIZON_S = 180.0
OUTCOME_HORIZON_ENV = "BRAIN_DRAIN_OUTCOME_HORIZON_S"


def _outcome_horizon() -> float:
    """The horizon, from the environment then the module's default.

    `briefing._fresh_of`'s shape, which is the convention in this package for a
    number Ryan may want to move without a deploy.
    """
    import os

    raw = os.environ.get(OUTCOME_HORIZON_ENV)
    try:
        if raw not in (None, ""):
            return float(raw)
    except (TypeError, ValueError):
        log.warning("residents: %s=%r is not a number; using %s",
                    OUTCOME_HORIZON_ENV, raw, OUTCOME_HORIZON_S)
    return OUTCOME_HORIZON_S

WRITEBACK_STATE = "mind.writeback"


def record_reflective_fire(
    store: StoreLike,
    *,
    now: float,
    faculty: str,
    arm_id: str,
    run_id: str,
    text: str,
) -> dict[str, Any]:
    """`IV:2395-2403`: the reflective fire ledger the voiced gate drains.

    "a loom/reverie/preoccupation carrier that ran is appended to
    `_REFLECTIVE_FIRED` for the voiced-gate drain". The producer is the
    proposer path -- an `act` whose carrier is one of these arms -- and the
    identity it records is the proposer's `run_id`, because the gate is "an
    EXACT match -- NOT a timing/supersede heuristic" (`IV:938-948`).
    """
    state = read_state(store, WRITEBACK_STATE) or {}
    pending = [p for p in (state.get("pending") or []) if isinstance(p, dict)]
    entry = {
        "faculty": faculty,
        "arm_id": arm_id,
        "run_id": run_id,
        "text": truncate(text, 2000),
        "ts": now,
        "at": iso(now),
    }
    pending = [p for p in pending if p.get("run_id") != run_id]
    pending.append(entry)
    state["pending"] = pending[-PENDING_CAP:]
    write_state(store, WRITEBACK_STATE, state, writer=WRITER)
    return entry


def delivery_of(store: StoreLike, run_id: str) -> dict[str, Any] | None:
    """The assistant turn that delivered this proposal, or `None`.

    Split out of `voiced_by_run` for task 23 Part B, because the drain now needs
    two different things from the same row: what the outcome says, and how long
    ago the delivery started. Reading it twice is one more indexed lookup per
    pending entry every ten seconds, which is cheaper than threading the row
    through a gate whose signature other callers inject against.
    """
    try:
        rows = store.query(
            "turns", where={"source_proposal_run": run_id, "role": "assistant"},
            order="id desc", limit=1,
        )
    except Exception:  # noqa: BLE001
        return None
    return dict(rows[0]) if rows else None


def delivered_at_of(store: StoreLike, run_id: str) -> float | None:
    """When the delivering turn was written, as an epoch, or `None`.

    The drain's clock for the outcome horizon.
    """
    row = delivery_of(store, run_id)
    if row is None:
        return None
    return epoch(row.get("ts"))


def voiced_by_run(store: StoreLike, run_id: str) -> bool | None:
    """The exact-identity voiced gate: did a delivery turn *speak* this run's
    proposal? `True`, `False`, or `None` for "the store cannot say yet".

    `engine.py:1453-1470`: "the delivering turn's assistant row carries
    `source_proposal_run` (the proposer's run id), `shape`, `was_silent`,
    `structured`, `inner_voice`, `spoken`", and `IV:938-948` requires that
    exact match rather than a timing heuristic. The `turns` table in this port
    has no such column (`brain/store/schema.sql:40-53`), so this returns
    `None` and the drain holds the entry until its give-up. What it needs is
    recorded in the results; the resolver is injected, so the rule is tested
    against a fixture the way belief graduation is.
    """
    row = delivery_of(store, run_id)
    if row is None:
        # No delivering turn names this proposal. Either it has not been spoken
        # yet or it never will be; the store cannot tell the two apart, so the
        # drain holds the entry until its give-up rather than guessing.
        return None
    # Task 20: `speech_outcome` (migration 0009) is what "spoken" means now.
    # `spoken` and `cut` both reached the speaker -- some of a cut reply WAS
    # heard, and a realization the person heard half of has still been voiced.
    # `cancelled` and `silent` were not heard at all.
    outcome = row.get("speech_outcome")
    if outcome in ("spoken", "cut"):
        return True
    if outcome in ("cancelled", "silent"):
        return False
    # NULL. Task 20 B.5 read this as voiced -- a delivering turn the voice
    # gateway never saw meant a text-only path, and the drain "must not wait
    # forever for audio that is not coming". Task 21 B.3 measured what that
    # costs: the drain fires at `VOICED_WAIT_S` = 20 s, and at 20 s the outcome
    # of any reply longer than twenty seconds is still NULL because the robot is
    # still speaking it. So for exactly the long, considered replies a
    # realization rides on, the gate was answering "was it delivered", not "was
    # it heard" -- which is the confab-laundering `IV:980-1038` forbids, arriving
    # by the back door.
    #
    # It is `None` now: the store genuinely cannot say yet. The drain waits for
    # the mark and, past `OUTCOME_HORIZON_S` from the delivery, counts a still
    # -missing mark as not heard rather than crediting it.
    return None


def writeback_drain(
    store: StoreLike,
    now: float,
    *,
    voiced: Callable[[StoreLike, str], bool | None] | None = None,
    delivered_at: Callable[[StoreLike, str], float | None] | None = None,
    enabled: Mapping[str, bool] | None = None,
    on_voiced: Callable[[StoreLike, float, Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """`IV:515-526,980-1038`: fold a *voiced* realization back as a moment.

    "only a realization FAST actually voiced (verified against the
    `iv_proposal_deliver` run, wait >= 20 s, give up after 2400 s, pending
    ledger cap 24) folds back as a moment with the faculty's source" -- "no
    confab-laundering of glib thoughts".

    Four outcomes per pending entry: too young (< 20 s, left alone), aged out
    (>= 2,400 s, dropped without a moment), resolved by the gate -- `True`
    writes the moment, `False` drops it -- or, task 23 Part B, delivered with no
    `speech_outcome` written: held while the mark may still land, then counted
    as not heard once the delivery is older than `OUTCOME_HORIZON_S`.

    That last case is the one `None` used to hide. It is counted separately as
    `unheard`, not folded into `dropped`, because it is not a realization the
    robot decided against saying -- it is a mark that never arrived, and a
    number that climbs means the recorder is broken, not that the robot went
    quiet. It is recorded in `mind.writeback` for the same reason.
    """
    ask = voiced or voiced_by_run
    delivered = delivered_at or delivered_at_of
    horizon = _outcome_horizon()
    knobs = dict(enabled or {})
    state = read_state(store, WRITEBACK_STATE) or {}
    pending = [p for p in (state.get("pending") or []) if isinstance(p, dict)]
    counts = {"pending": 0, "written": 0, "dropped": 0, "waiting": 0, "off": 0,
              "unheard": 0}
    unheard: list[dict[str, Any]] = []
    keep: list[dict[str, Any]] = []
    for entry in pending[-PENDING_CAP:]:
        faculty = str(entry.get("faculty") or "")
        if not knobs.get(faculty, True):
            counts["off"] += 1
            continue
        age = now - as_float(entry.get("ts"), now)
        if age < VOICED_WAIT_S:
            counts["waiting"] += 1
            keep.append(entry)
            continue
        if age >= VOICED_GIVEUP_S:
            counts["dropped"] += 1
            continue
        run_id = str(entry.get("run_id") or "")
        answer = ask(store, run_id)
        if answer is None:
            # Two different silences. If no turn names this proposal it was
            # never delivered, and that waits for `VOICED_GIVEUP_S` as it always
            # has. If a turn does name it, the reply went out and only the mark
            # is missing, and that gets its own, much shorter horizon.
            since = delivered(store, run_id)
            if since is None or now - since < horizon:
                counts["pending"] += 1
                keep.append(entry)
                continue
            counts["unheard"] += 1
            unheard.append({"run_id": run_id, "faculty": faculty,
                            "delivered_at": iso(since),
                            "age_s": round(now - since, 1)})
            log.warning(
                "residents: writeback drops %s (%s): delivered %.0f s ago with no "
                "speech_outcome, past the %.0f s horizon -- the mark never landed",
                run_id, faculty, now - since, horizon,
            )
            continue
        if answer:
            admit_moment(store, str(entry.get("text") or ""), now=now, source=faculty)
            counts["written"] += 1
            if on_voiced is not None:
                try:
                    on_voiced(store, now, entry)
                except Exception:  # noqa: BLE001 - one cool is not the drain
                    log.warning("residents: writeback hook failed", exc_info=True)
        else:
            counts["dropped"] += 1
    state["pending"] = keep[-PENDING_CAP:]
    state["ts"] = now
    state["at"] = iso(now)
    if unheard:
        # Recorded in the drain's own state rather than the ledger: the module
        # writes `memory` rows and nothing else by rule (see MEMORY_SOURCE
        # above), and a missing mark is an operational defect, not something the
        # robot was told and could recall. `/api/state/mind.writeback` shows it.
        state["unheard_total"] = as_int(state.get("unheard_total"), 0) + len(unheard)
        state["unheard_last"] = unheard[-PENDING_CAP:]
    write_state(store, WRITEBACK_STATE, state, writer=WRITER)
    return counts


# ------------------------------------------------------- refractory + phase

REFLECTIVE_STATE = "mind.reflective"


#: The three keys one faculty owns in `REFLECTIVE_STATE`, each built in ONE
#: place so a reader and a writer cannot spell it two ways (CLAUDE.md's
#: `pcm_sec`/`pcm_seconds` rule). `run_key` is the refractory stamp;
#: `attempt_key` is TASK 100 E.3's record of a fire that reached the tier and
#: got nothing back, which is deliberately NOT the refractory stamp;
#: `error_key` is the last failure's text, cleared by the next clean stamp.
def run_key(name: str) -> str:
    return f"last_{name}_at"


def attempt_key(name: str) -> str:
    return f"last_{name}_attempt_at"


def error_key(name: str) -> str:
    return f"{name}_error"


#: **264: A FIRE, WHICH `run_key` IS NOT.** `run_key` is the REFRACTORY
#: stamp and has two writers: `stamp()` on an executed pass, and `seed()` at
#: boot, which writes `now - refractory + offset` so the phase offsets hold
#: from a restart. The second is a scheduler quantity wearing a timestamp,
#: and `/health.mind.reflective.last.<faculty>` reads it -- so a faculty
#: that has NEVER RUN publishes a stamp, and a reader taking `last` as a
#: fire time reports it as having fired.
#:
#: Measured by gx10-1 on 2026-10-24 (results 263 part 7): belief's knob is
#: unset, it has no `last_tally_at`, its outcome bucket reads
#: `{"knob off": 2}` -- and `/health.mind.reflective.last.belief` carried
#: `2026-09-07T05:00:35.762Z`, which is belief's (900, 600) seed landing
#: boot - 300 s, matching `mind.reflective`'s first write TO THE
#: MILLISECOND. That millisecond match is what made it a measurement rather
#: than a suspicion.
#:
#: So a fire gets its own key, written by `stamp()` alone. It is ABSENT on a
#: faculty that has never run -- never a placeholder, never zero -- because
#: "absent is not zero" is the rule this whole family keeps proving, and a
#: seeded stamp is precisely a zero wearing a measurement's clothes.
def fired_key(name: str) -> str:
    return f"last_{name}_fired_at"


#: **BRIEF 484 (9): A FACULTY'S REFRACTORY IS PRESSURE** (decisions 83 and
#: 187; say 1800, preoccupation 1800, reverie 1500, loom 900, belief 900,
#: replay 600, relief 600 s are now each faculty's HALF-LIFE). The last pass
#: that ran leaves `FACULTY_W`, halving every half-life. A pass is due while
#: its want is at or over the pressure: a plain want (1) waits one half-life,
#: exactly the old refractory, so the phase offsets, the first-fire seeding
#: and the Tier B cadence hold; an asked faculty's caller may hand in more
#: (`ReflectiveJobs.asked_due(want=)`: an arrival for `mind_say` clears it at
#: any time, the restless level brings relief sooner). Nobody takes a
#: reflective pass up, so it has no answered half-life. Working values.
FACULTY_W = 2.0


def due(
    state: Mapping[str, Any],
    name: str,
    now: float,
    *,
    refractory_s: float,
    offset_s: float = 0.0,
    want: float = 1.0,
) -> tuple[bool, float]:
    """`IV:691-707`: the per-faculty pressure and its first-fire phase.

    `state["last_<name>_at"]` is the stamp and is persisted across restarts
    (`IV:2570-2573`). On the *first* sight of a faculty the stamp is seeded
    to `now - refractory + offset`, so the first fire lands one offset from
    here and every fire after it stays that far off its neighbours -- "equal
    cadences don't align and stampede the 35B after a restart"
    (`IV:695-697`).

    BRIEF 484 (9): due while `want` is at or over the pressure (`FACULTY_W`,
    half-life `refractory_s`); a zero `refractory_s` is always due. Returns
    `(due, seconds_until_due)`.
    """
    half = float(refractory_s)
    if half <= 0.0:
        return True, 0.0
    key = run_key(name)
    last = state.get(key)
    if last is None:
        last = now - half + float(offset_s)
    last = as_float(last, now)
    held = pressure(last, now=now, weight=FACULTY_W, half_life=half)
    if held <= float(want):
        return True, 0.0
    clears = pressure_clears_at(last, weight=FACULTY_W, half_life=half, want=float(want))
    return False, max(0.0, clears - now)


def load_reflective(store: StoreLike) -> dict[str, Any]:
    return read_state(store, REFLECTIVE_STATE) or {}


def _write_extras(state: dict[str, Any], name: str, extra: Mapping[str, Any]) -> None:
    """Write `extra` under `<name>_<key>`, and DROP a `<name>_error` the caller
    did not hand in.

    **TASK 100 E.2.1, and the clearing happens HERE rather than by passing
    `error=None` from the success paths, for one reason: there are six writers
    of a clean stamp (`_pass`'s nothing-to-work-on and success paths, and
    `run_belief`) against one writer of the error, so a rule enforced at the
    caller is a rule the next caller forgets, while a rule enforced at the
    writer cannot be.** That is the same reason `due` and this function build
    the key names in one place. The stale key had no way to be dated: before
    this, a faculty that failed once and then ran cleanly for a week carried a
    fresh `last_<name>_at` beside a week-old `<name>_error` string, and nothing
    in the row said which pass it belonged to.

    It is DROPPED, not set to `None`: `/api/state/mind.reflective` and
    `ReflectiveJobs.health` report the state as it is, and "the key is absent"
    is the one reading that cannot be mistaken for "the last pass failed with
    no message".
    """
    for key, value in extra.items():
        state[f"{name}_{key}"] = value
    if "error" not in extra:
        state.pop(error_key(name), None)


#: BRIEF 618: the `mind.reflective` row's read-modify-writes (`stamp`,
#: `stamp_attempt`, `seed`) take this, so one on a worker thread (`mind_say`'s
#: pass, `ReflectiveJobs._pass_once`) and one on the loop never interleave
#: and neither faculty's stamp is lost. Held for one `get` and one `set`.
_REFLECTIVE_WRITE = threading.Lock()


def stamp(store: StoreLike, name: str, now: float, **extra: Any) -> dict[str, Any]:
    """Advance one faculty's refractory. Written whether the pass produced
    anything or not: a pass that found nothing has still run
    (`IV:694-707` stamps around the runner, not around its result).

    A stamp is the record of a pass that HAPPENED. A fire that reached the
    tier and got nothing back did not happen, and is recorded by
    `stamp_attempt` instead (TASK 100 E.3).

    Extras are written under `<name>_<key>`, and a stamp that carries no
    `error=` clears a previously-set one (`_write_extras`).
    """
    with _REFLECTIVE_WRITE:
        return _stamp(store, name, now, **extra)


def _stamp(store: StoreLike, name: str, now: float, **extra: Any) -> dict[str, Any]:
    state = load_reflective(store)
    state[run_key(name)] = now
    #: **264: THE REFRACTORY AND THE FIRE MOVE TOGETHER HERE AND NOWHERE
    #: ELSE.** Both are written on the same statement pair in the one
    #: function that records a pass that HAPPENED, so they cannot drift:
    #: `seed()` writes the refractory alone, `stamp_attempt()` writes
    #: neither, and every production pass (`reflective.py:578`, `:603`,
    #: `:784`) comes through here.
    state[fired_key(name)] = now
    _write_extras(state, name, extra)
    write_state(store, REFLECTIVE_STATE, state, writer=WRITER)
    return state


def stamp_attempt(store: StoreLike, name: str, now: float, **extra: Any) -> dict[str, Any]:
    """Record a fire that TRIED and got nothing: `last_<name>_attempt_at` moves
    and `last_<name>_at` does not.

    **TASK 100 E.3.** On 2026-09-24 `mind_preoccupation` fired at 19:50:17Z
    into a tier B that was inside an announced outage, and the failure path
    stamped the refractory, so a dead tier cost the faculty a full 1800 s: it
    did not fire again until 20:20:17Z although tier B came back at 20:12:53Z.
    The `_Held` branch two lines above it in `_pass` had always been explicit
    that a hold is "not a run: the stamp stays where it is"; an unreachable
    tier is the same category and was charged as if it were a pass.

    The attempt stamp is kept rather than simply not written, because "the
    last thing this faculty did was fail" is what `ReflectiveJobs._rearm`
    needs to come back at the retry interval instead of at the 1 s floor --
    the floor being task 18 finding F4's pathology, 116.8 log lines a minute.
    `last_attempt` is the reader.
    """
    with _REFLECTIVE_WRITE:
        state = load_reflective(store)
        state[attempt_key(name)] = now
        _write_extras(state, name, extra)
        write_state(store, REFLECTIVE_STATE, state, writer=WRITER)
        return state


def last_attempt(state: Mapping[str, Any], name: str) -> float | None:
    """The attempt stamp, but only while it is still the LAST thing that
    happened to this faculty. `None` once a real pass has stamped over it.

    TASK 100 E.3's reader. It compares the two stamps rather than looking at
    `<name>_error`, because the error text is cleared by the next clean stamp
    (`_write_extras`) and a comparison of two times is a quantity, not a
    label: a caller asking "should this faculty retry soon" gets the same
    answer whether or not the failure carried a message.
    """
    attempt = state.get(attempt_key(name))
    if attempt is None:
        return None
    at = as_float(attempt, 0.0)
    last = state.get(run_key(name))
    if last is not None and as_float(last, 0.0) >= at:
        return None
    return at


def seed(store: StoreLike, names: Mapping[str, tuple[float, float]], now: float) -> dict[str, Any]:
    """Seed every unseen faculty's stamp so the phase offsets hold from boot."""
    with _REFLECTIVE_WRITE:
        return _seed(store, names, now)


def _seed(store: StoreLike, names: Mapping[str, tuple[float, float]], now: float
          ) -> dict[str, Any]:
    state = load_reflective(store)
    changed = False
    #: 264: THE SEED TOUCHES THE REFRACTORY ONLY. `fired_key` is deliberately
    #: not written here -- that absence IS the published fact that the
    #: faculty has never run.
    for name, (refractory_s, offset_s) in names.items():
        key = run_key(name)
        if state.get(key) is None:
            state[key] = now - float(refractory_s) + float(offset_s)
            changed = True
    if changed:
        write_state(store, REFLECTIVE_STATE, state, writer=WRITER)
    return state


# ---------------------------------------------------------------- signature

_STOPWORDS = frozenset(
    {
        "about", "after", "again", "against", "because", "been", "before", "being",
        "between", "both", "cannot", "could", "does", "doing", "down", "during",
        "each", "from", "further", "have", "having", "here", "into", "just",
        "more", "most", "only", "other", "over", "same", "should", "some", "such",
        "than", "that", "their", "them", "then", "there", "these", "they", "this",
        "those", "through", "under", "until", "very", "were", "what", "when",
        "where", "which", "while", "with", "would", "your",
    }
)
#: `replay.py:33,58-76`: "lightly stemmed, >=4-char non-stopword words, sorted,
#: first 12".
SIG_TERMS = 12
_STEMS = ("ing", "ed", "es", "s")


def stem(word: str) -> str:
    for suffix in _STEMS:
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def signature(text: object) -> tuple[str, ...]:
    """`replay.py:58-76`: the recurrence signature, "without embeddings"."""
    words = {stem(w) for w in terms_of(text) if w not in _STOPWORDS}
    return tuple(sorted(words)[:SIG_TERMS])


def jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    left, right = set(a), set(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


# ------------------------------------------------------------------- decay

def decayed(strength: float, last: float, now: float, *, half_life_s: float) -> float:
    """`preoccupation.py:26-27`: "strength x 0.5 per elapsed day"."""
    return float(strength) * half_life_scale(half_life_s, max(0.0, now - last))


__all__ = [
    "ACTIVE_CAP",
    "ARM_KINDS",
    "ARM_PREFIXES",
    "ARM_SALIENCE",
    "BUDGET_OFFERED_PER_TICK",
    "BUDGET_DURABLE",
    "BUDGET_NAMES",
    "GAP_FILLED",
    "DURABLE_OFFERED_PER_TICK",
    "BUDGET_EPHEMERAL",
    "BUDGET_GLANCE",
    "BUDGET_REFLECTIVE",
    "BEATS_ARE",
    "Beat",
    "THOUGHT_LINE",
    "TO_HIM_FIELD",
    "TO_HIM_LINE",
    "TO_HIM_WORDS",
    "to_him_line",
    "ABOUTS", "ABOUT_FIELD", "ABOUT_HIM", "ABOUT_MACHINERY", "ABOUT_SELF", "ABOUT_WORLD",
    "INNER_LIFE_ORIGINS", "REALISE_LINE", "WHY_MACHINERY", "WHY_TO_HIM_OWN_ERROR",
    "about_machinery", "about_of",
    "beat_who",
    "render_beats",
    "REPLY_WORDS",
    "reply_to",
    "spoken",
    "CURIOSITY_KINDS",
    "CURIOSITY_PREFIX",
    "CARRIED_FIELDS",
    "CARRIED_TYPES",
    "CURIOSITY_SOFT_MAX",
    "LIVE_STATUSES",
    "RESOLVED_STATUSES",
    "DECAY_EVERY_S",
    "DURABLE_ABANDON_S",
    "ENTITY_OBJECT_KIND",
    "EPHEMERAL_ABANDON_S",
    "EPHEMERAL_CAP",
    "EPHEMERAL_HALFLIFE_S",
    "EPHEMERAL_PROMOTE_SPIKES",
    "FACULTY_KINDS",
    "FACULTY_PREFIXES",
    "GLANCE_CAP",
    "GLANCE_KINDS",
    "GLANCE_PREFIXES",
    "INNER_LIFE_OWN_SOURCES",
    "INNER_LIFE_SOURCES",
    "KIND_ABSENT",
    "KIND_FIELD",
    "KIND_FROM_FIELD",
    "KIND_LOOM",
    "KIND_PREOCCUPATION",
    "KIND_QUESTION",
    "KIND_REVERIE",
    "KIND_SOURCES",
    "KIND_UNREADABLE",
    "KIND_VIEW_ACTIVITY",
    "KIND_VIEW_OBJECT",
    "KNOWN_FIXTURE",
    "VIEW_FORGOTTEN_S",
    "label_last_seen",
    "new_label_question",
    "MEMORY_FAMILY",
    "MEMORY_SOURCE",
    "NOTE_CHARS",
    "OUTCOME_HORIZON_ENV",
    "OUTCOME_HORIZON_S",
    "PENDING_CAP",
    "REFLECTIVE_CAP",
    "REFLECTIVE_SOURCES",
    "REFLECTIVE_STATE",
    "REFUSED_EVENT",
    "SALIENCE_HALFLIFE_D",
    "SIG_TERMS",
    "TURN_BEATS",
    "TURN_KIND",
    "VIEW_KINDS",
    "VIEW_ORIGIN",
    "VIEW_SIGHTING_S",
    "VOICED_GIVEUP_S",
    "VOICED_WAIT_S",
    "WHY_INNER_LIFE_ONLY",
    "WRITEBACK_STATE",
    "admit_moment",
    "arm_curiosity",
    "attempt_key",
    "curiosity_budget",
    "curiosity_key",
    "curiosity_kind",
    "curiosity_where",
    "decay_curiosities",
    "decayed",
    "delivered_at_of",
    "delivery_of",
    "drop_curiosity",
    "FACULTY_W",
    "due",
    "error_key",
    "grounded",
    "heard",
    "is_arm",
    "is_glance",
    "jaccard",
    "known_fixture",
    "label_held_before",
    "last_attempt",
    "live_arms",
    "load_reflective",
    "note_for_key",
    "open_row",
    "outside_ground",
    "read_curiosities",
    "read_live_curiosities",
    "read_merged_curiosities",
    "read_resolved_curiosities",
    "read_stamped_curiosities",
    "reset_ceiling_warnings",
    "record_reflective_fire",
    "record_refused",
    "resolve",
    "rest_beats",
    "run_key",
    "seed",
    "signature",
    "stamp",
    "stamp_attempt",
    "stem",
    "substrate",
    "terms_of",
    "voiced_by_run",
    "writeback_drain",
]
