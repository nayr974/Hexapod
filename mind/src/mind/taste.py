"""Taste: one store of likes and dislikes, resolved through a confidence gate.

`docs/rules/mind-affect.md` section 4 (rules 107-125). `REWRITE-PLAN.md` 6.4
keeps "taste as one store with confidence-gated resolve"; the extraction's
discrepancy 7 trims it: six sources are declared but only four have a live
writer, so `SRC_CONF` ships with four keys and `tick`/`seed` are gone.

The gate is the point of the module. Rule 112: a positive charge needs
confidence 0.35 to be felt, a negative needs 0.55 -- "negatives need more
confidence to suppress -- Decision 3" (2026-06-22) -- and rule 113's resolve
takes the strongest *gated* charge, so "a high-charge but low-conf furniture
row can't SHADOW a real interest of the same name".

State: one `state` row, `mind.taste` (the `taste.json` shape, including the two
precomputed self-block lines), and `mind.taste_verdicts` (the miner's cursor).
The verdict miner's shadow log is `ledger`, `source = "taste"` -- one of the
three values migration 0007 adds.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    clamp,
    half_life_scale,
    iso,
    read_state,
    row_writer,
    same_words,
    save_guarded,
    slug,
    truncate,
    write_state,
)

log = logging.getLogger("mind.taste")

WRITER = "mind.taste"
STATE = "mind.taste"
CURSOR_STATE = "mind.taste_verdicts"
LEDGER_SOURCE = "taste"
STATE_VERSION = 1

#: Rule 107, `taste.py:34`, spec line 99. Four keys, not six: `tick` and `seed`
#: have no live writer (discrepancy 7, and "Not found": a writer for taste
#: sources `seed` and `tick`).
SRC_CONF = {"verdict": 0.6, "opinion": 0.7, "episode": 0.3, "distill": 0.4}
#: Rule 108: all four earned sources ratchet. The set-once floors went with
#: `tick` and `seed`. "furniture can never ratchet past tau_pos no matter how
#: many times it's seen (M1)".
EARNED = frozenset(SRC_CONF)
#: Rule 109, `taste.py:37`: "a voiced verdict / opinion moves the feeling
#: decisively; a tick barely nudges it". The unknown-source step is kept
#: because it is what an unrecognised source gets.
CHARGE_STEP = {"verdict": 0.5, "opinion": 0.5, "episode": 0.34, "distill": 0.5}
CHARGE_STEP_UNKNOWN = 0.04
#: Rule 110, `taste.py:38`: "use-it-or-lose-it + EMA", and the eight-slot
#: receipt buffer ("a resurfaced id mustn't fill the 8-slot receipt buffer").
CHARGE_HL_D = 21.0
EVIDENCE_MAX = 8
#: BRIEF 947a (design 3.1 item 5): A ROW DOES NOT DRIFT. The first wording is
#: the label; a later wording of the same key is kept in `said_as`, display
#: only and never matched on, the newest `SAID_AS_MAX` distinct ones.
SAID_AS = "said_as"
SAID_AS_MAX = 6
#: BRIEF 947a (design 3.1 item 1): ONE ANSWER PER THING PER EXCHANGE. A
#: row's occasions are told apart by the exchange (its first turn id,
#: `taste_origin.exchange_start`), never by the line: a second line about the
#: same thing in the same exchange is not a new occasion. The row keeps the
#: exchanges it was written in, the newest `EXCHANGES_MAX`, to tell a line of
#: an exchange already counted (a scan that ended mid-exchange).
EXCHANGES = "exchanges"
EXCHANGES_MAX = 12
#: Rule 112, `taste.py:41-42`.
TAU_POS, TAU_NEG = 0.35, 0.55
#: Rule 114, `taste.py:148-173`: a word of at least four characters matches
#: whole. "NB no exact-key early-return".
MATCH_WORD_MIN = 4
#: Rule 116, `taste.py:60-61`: "2->0.30 (<tau_pos), 3->0.45 (>=tau_pos, first
#: to clear, D3)".
K_CONCEPT = 0.15
CONCEPT_RECEIPTS_MAX = 12
CONCEPT_PREFIX = "concept::"
#: Rule 117, `taste.py:62`: "data before effect".
CONCEPT_RECOG_FLOOR = 0.25
CONCEPT_CANDIDATES_K = 3
#: Rule 118, `taste.py:63-66`: "the self stops asserting a feeling it no longer
#: lives" (commit `a3811e1` 2026-06-22).
CONCEPT_HL_D = 21.0
CONCEPT_PRUNE_FLOOR = 0.05
CONCEPT_PRUNE_DAYS = 60.0
#: Rule 120, `taste.py:43, 73-77`: the self-block lines and their budgets.
#: "TRUNCATE before guarding ... so a 0-budget neg slice can't ship a dangling
#: 'uneasy in: '".
LINE_MIN_ABS_CHARGE = 0.1
TASTE_BLOCK_MAX = 5
CONCEPT_BLOCK_MAX = 4
#: Rule 122, `taste_verdicts.py:44-52`: the miner's batch and its floor.
VERDICT_BATCH = 50
VERDICT_MIN_CHARS = 4
#: Rule 123: the constrained target resolver's candidate list.
VERDICT_CANDIDATES = 40
#: Rule 124, `taste_verdicts.py:42`: the magnitude a voiced verdict carries.
VERDICT_MAG = 0.7
#: TASK 306: the two halves of "voiced", as `voiced_where` spends them. Named
#: rather than written into the dict so a test can pin the predicate EQUAL and
#: so the floor is one quantity with one owner instead of a literal `0`.
VOICED_OUTCOME = "spoken"
VOICED_MIN_SPOKEN_MS = 0
#: Task 300 step 4: the spoken line "cut at 120 chars" as the opinion's
#: summary. 120 is the gloss budget rule 116 already uses, and the opinion's
#: summary is read as a sentence by the same self-block renderers.
OPINION_SUMMARY_CHARS = 120

#: Rule 122: the tags stripped before a spoken line is classified.
_TAG_RE = re.compile(r"\[(?:EMOTION|LOOK)[^\]]*\]", re.IGNORECASE)
_CONTROL_RE = re.compile(r"\bSTAY_SILENT\b|\bSAY:")


# --------------------------------------- TASK 339: a target that names nothing

#: TASK 339, on Ryan's report of his OWN Self lines -- "Kinds of moments
#: you've come to feel - drawn to: coffee, that, it", "'that' and 'it' seem
#: like things that shouldn't have made it there". 314 unconstrained the
#: verdict target to the classifier's short noun phrase in the robot's own
#: words and left nothing between that phrase and a taste row, so a line like
#: "I love that" minted the PRONOUN: `concept::that` and `concept::it` reached
#: the store and the Self block rendered them as kinds of moment.
#:
#: THE SET IS SMALL, NAMED AND CLOSED, AND IT IS NOT A PART-OF-SPEECH LIBRARY.
#: `mind/pyproject.toml` declares `dependencies = []`, so a tagger would be a
#: new dependency in the one package that has none -- and its verdict on a
#: phrase like "the quiet after he leaves" is not something this tree could
#: pin in a test. A word joins this set when an ARM requires it: `thing` is
#: here because `the thing` is one of 339's five refusals.
EMPTY_WORDS = frozenset({
    #: the articles
    "a", "an", "the",
    #: the pronouns and demonstratives the classifier echoes back
    "it", "that", "this", "these", "those", "they", "them",
    #: the empty quantifiers and the empty nouns
    "one", "ones", "something", "anything", "everything", "nothing",
    "thing", "things",
    #: the empty deictics and interrogatives
    "here", "there", "what", "which",
})
#: The shadow row's `answer` for a verdict refused by that test. ITS OWN WORD:
#: `""` ("the classifier names nothing"), `neither` ("the robot voiced no
#: verdict") and this one ("it voiced one about a word that names nothing")
#: are three different nothings, and a reader counting declines on `answer`
#: must not have to tell them apart by anything else. It is the MINER's word
#: and not a sixth option of the question, so the engine can never answer it;
#: the line's own polarity and `sincere` stay on the row, so what the engine
#: did answer is still readable there.
DECLINED_PRONOUN = "declined_pronoun"


def has_content_word(text: object) -> bool:
    """Does this phrase name anything at all? TASK 339.

    True when the `slug` has at least one word outside `EMPTY_WORDS`: "that
    smell" names the smell and "the quiet after he leaves" names the quiet,
    while "that", "it", "this one" and "the thing" name nothing.

    **ONE IMPLEMENTATION, TWO CALLERS.** `accept_verdict` refuses the mint and
    `concept_line` refuses the render, so a row minted before 339 stops being
    asserted at the next tick WITHOUT BEING DELETED, and the two halves can
    never disagree about what counts as a subject. It also subsumes 314's
    "slugs to nothing" check: a phrase of punctuation alone has no words at
    all, so it has no content word either.
    """
    return any(word not in EMPTY_WORDS for word in slug(text).split())


# ------------------------------------------------------------------- rows


def empty_state() -> dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "updated_at": None,
        "line": "",
        "concept_line": "",
        "targets": {},
    }


def _row_conf(row: Mapping[str, Any]) -> float:
    return as_float(row.get("conf"))


def _row_charge(row: Mapping[str, Any]) -> float:
    return as_float(row.get("charge"))


#: BRIEF 930: the mark on a taste row (and an opinion) the cull retired: a
#: liking caught from him with nothing of its own behind it. The row stays,
#: with its history; every reader reads it through `gated`, which is 0 for it.
RETIRED = "retired"
#: BRIEF 930: the ledger event of a verdict the origin judgement did not let
#: be written (`taste` source: `taste.declined`), and of a cull's retirement.
DECLINED_EVENT = "declined"
RETIRED_EVENT = "retired"
#: BRIEF 930: the origins a written taste carries (`taste_origin`).
ORIGIN_OWN = "own"
ORIGIN_SHARED = "shared"
ORIGIN_CAUGHT = "caught"
WRITTEN_ORIGINS = frozenset({ORIGIN_OWN, ORIGIN_SHARED})


def retired(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 930: the row was retired by the cull (its origin was caught)."""
    return isinstance(row, Mapping) and bool(row.get(RETIRED))


#: BRIEF 947b (design 3.2 Part B): THE DEPTH. A row's `DEPTH` is its sign and
#: parts (`taste_depth`: K, R, F, as of their own times); its `OCCASIONS` the
#: occasions written under its key (each `{at, sign, exchange, turns, words,
#: origin, primed, from}`, `at` the exchange's own time). The whole row's
#: `DEPTH_ON` mark is set by the migration's apply
#: (`tools/catch_up_947b_depth.py`) and by nothing else.
#:
#: THE BUILD LANDS INERT: every reader reads the OLD fields (charge, conf, the
#: `concept::` split, the TAU gates) until the apply. Before it, the live
#: miner keeps each row's `OCCASIONS` (and writes one `taste.occasion` row per
#: occasion) but writes no `DEPTH`, so no row has one and `gated` is today's.
#: The apply replays every row's occasions into its `DEPTH` and sets
#: `DEPTH_ON`; from then a row with a `DEPTH` is read by it alone (`gated` is
#: `felt`, `pull` is `pull`) and the keyspace is one (`reader_rows`).
DEPTH = "depth"
OCCASIONS = "occasions"
DEPTH_ON = "depth_on"
OCCASION_EVENT = "occasion"
#: The occasions a row keeps (the depth is a running sum; the ledger keeps
#: every `taste.occasion` row). Today's max is 7 exchanges on one taste.
OCCASIONS_MAX = 200
#: BRIEF 947b: THE THRESHOLDS ON THE NEW SCALE (one occasion is a·s = 0.18,
#: not 0.7). Set from the replay of the last seven days (the hand-back gives
#: both counts per reader): the line's floor on L, rule 52's floor on |felt|
#: (`mood.OBJECT_MIN_CHARGE` 0.30 before), rule 51's (`MUSIC_MIN_CHARGE`).
#: THE REPLAY (12-12, the live rows streamed read-only to gx10-2, the week
#: to 05:21Z; today's rows against the apply's): the self block's names 8 / 8;
#: relief's and the slot's 5 / 5; rule 52's fires 92 / 86 (tick every 900 s
#: over the object sightings; the live week's rows show 317 under the rows
#: as they then were); `_taste_match`'s pool 242 / 210; explore's
#: 239 / 210; `interest_work`'s 288 / 210 (239 of today's 288 are not retired:
#: 3.2 now honours `retired`); `care_lines`' 328 / 289; `offer_tastes`' 3 / 3;
#: the KINDS 3 / 3.
LINE_MIN_L = 0.05
OBJECT_MIN_FELT = 0.03
#: Rule 51 was not replayed (0 fires in the week); today's 0.12 of a 0.7
#: want, on the new scale.
MUSIC_MIN_FELT = 0.03
#: Rule 52's hold on the new scale: its last reaction holds the class with
#: the class's own want times this (`mood.OBJECT_W` 1.0 over a one-verdict
#: want of 0.7 before): every taste held as long as a verdict's was, half an
#: hour, a deep one too (a flat weight under the new wants would hold none).
OBJECT_HOLD_PER_WANT = 1.0 / VERDICT_MAG
#: "Has stood" (`stood`: selfhood's offer, the appraiser's KINDS): K over this
#: (about five spaced returns; at K > 0 the offer's pool went from 3 to 29).
STOOD_K = 0.27
#: The line in depth mode: the deepest by L, at least one of each sign when
#: both exist; F under `STALE_F` is marked. ONE line where there were two
#: (five tastes and four kinds of moment): as many names as both carried.
DEPTH_LINE_MAX = 8
STALE_F = 0.1
STALE_MARK = "it has been a while"
#: The row's `joined_into` (947a's pointer; `taste_join.JOINED_INTO`).
JOINED = "joined_into"


def depth_view(row: Mapping[str, Any] | None, now: float | None = None) -> dict[str, Any]:
    """BRIEF 947b (design 3.4): what the console and `taste_origin.held` show
    of a taste: sign, L, K, R, F (faded to `now`), felt, pull, its occasions
    (date, wording, primed, sign; strength is the one fixed s), `said_as`,
    `joined_into`. Empty numbers (None) for a row with no depth yet."""
    from . import taste_depth

    row = row if isinstance(row, Mapping) else {}
    at = _now(now)
    depth = row.get(DEPTH) if has_depth(row) else None
    k, r, f = taste_depth.parts(depth, at) if depth else (None, None, None)
    occ = [{"date": iso(as_float(o.get("at")))[:10] if o.get("at") is not None else None,
            "sign": o.get("sign"), "words": o.get("words"), "primed": bool(o.get("primed")),
            "exchange": o.get("exchange"), "from": o.get("from")}
           for o in row.get(OCCASIONS) or () if isinstance(o, Mapping)]
    return {"sign": depth.get("sign") if depth else None,
            "L": None if depth is None else round(taste_depth.level(depth, at), 4),
            "K": None if k is None else round(k, 4), "R": None if r is None else round(r, 4),
            "F": None if f is None else round(f, 4),
            "felt": round(felt(row, at), 4), "pull": round(pull(row, at), 4),
            #: the survivor's count is its replay's (its joined rows' too)
            "occasion_count": int(depth.get("n") or 0) if depth else len(occ),
            "occasions": occ,
            "said_as": list(row.get(SAID_AS) or ()), "joined_into": row.get(JOINED)}


def floors(state: Mapping[str, Any] | None, *, old_object: float, old_music: float
           ) -> tuple[float, float, float | None]:
    """BRIEF 947b: mood rule 52's floor on what `resolve` returns, rule 51's,
    and rule 52's hold per unit of want (484 (10)'s pressure; None: today's
    flat `OBJECT_W`): the new scale's after the apply, the caller's own
    before."""
    if depth_on(state):
        return OBJECT_MIN_FELT, MUSIC_MIN_FELT, OBJECT_HOLD_PER_WANT
    return old_object, old_music, None


def depth_on(state: Mapping[str, Any] | None) -> bool:
    """BRIEF 947b: the apply has run on this row (the one keyspace, the new
    scale's thresholds)."""
    return isinstance(state, Mapping) and bool(state.get(DEPTH_ON))


def has_depth(row: Mapping[str, Any] | None) -> bool:
    return isinstance(row, Mapping) and isinstance(row.get(DEPTH), Mapping)


def _now(now: float | None) -> float:
    return time.time() if now is None else float(now)


def felt(row: Mapping[str, Any] | None, now: float | None = None) -> float:
    """BRIEF 947b: `sign · L`, how it feels about the thing in front of it; 0
    for a retired or a joined row. A row with no depth: `gated` (today's)."""
    if not isinstance(row, Mapping):
        return 0.0
    if not has_depth(row):
        return gated(row)
    if retired(row) or row.get(JOINED):
        return 0.0
    from . import taste_depth

    return taste_depth.felt(row[DEPTH], _now(now))


def pull(row: Mapping[str, Any] | None, now: float | None = None) -> float:
    """BRIEF 947b: `sign · L · (w + (1 − w)·F)`, how much it draws attention
    unprompted. A row with no depth: `gated` (today's)."""
    if not isinstance(row, Mapping):
        return 0.0
    if not has_depth(row):
        return gated(row)
    if retired(row) or row.get(JOINED):
        return 0.0
    from . import taste_depth

    return taste_depth.pull(row[DEPTH], _now(now))


def stood(row: Mapping[str, Any] | None) -> bool:
    """"Has stood": a depth row with something KEPT (K > 0, design 3.2's
    table); a row with no depth, today's gate (its nights cleared it)."""
    if not isinstance(row, Mapping) or retired(row):
        return False
    if has_depth(row):
        return not row.get(JOINED) and float(row[DEPTH].get("K") or 0.0) > STOOD_K
    return gated(row) != 0.0


def reader_rows(state: Mapping[str, Any] | None, old: str) -> list[tuple[str, dict[str, Any]]]:
    """The rows a reader looks over. Before the apply, today's split on the
    key: `old` "things" (no `concept::` prefix), "concepts" (only it) or
    "all". After it, ONE KEYSPACE: every row, a joined one left out (its
    occasions are its survivor's)."""
    targets = (state or {}).get("targets") if isinstance(state, Mapping) else None
    out: list[tuple[str, dict[str, Any]]] = []
    for raw, row in (targets or {}).items():
        if not isinstance(row, Mapping):
            continue
        key = str(raw)
        if depth_on(state):
            if row.get(JOINED):
                continue
        elif old != "all" and (old == "concepts") != key.startswith(CONCEPT_PREFIX):
            continue
        out.append((key, dict(row)))
    return out


def gated(row: Mapping[str, Any], now: float | None = None) -> float:
    """Rule 112's `_gated`: the charge a consumer is allowed to feel.

    BRIEF 930: 0 for a retired row, so no reader feels it (the gate's gain
    through `resolve`, the relief prompt's and the project slot's
    `taste_line`, music's `_taste_match`). BRIEF 947b: a row with a depth
    is read by it (`felt`); before the apply no row has one."""
    if retired(row):
        return 0.0
    if has_depth(row):
        return felt(row, now)
    charge, conf = _row_charge(row), _row_conf(row)
    if charge >= 0 and conf >= TAU_POS:
        return charge
    if charge < 0 and conf >= TAU_NEG:
        return charge
    return 0.0


def note(
    state: dict[str, Any],
    key: str,
    kind: str,
    imp: float,
    source: str,
    *,
    now: float,
    turn_id: str | int | None = None,
    keywords: Iterable[str] = (),
    label: str | None = None,
) -> dict[str, Any]:
    """Rule 110, `taste.py:95-130`: decay, then step the EMA toward the impression.

    Charge decays toward zero over `CHARGE_HL_D` since `last` **before** the
    step -- use-it-or-lose-it -- so a feeling that has not been reinforced in
    three weeks is half of what it was when the next signal arrives. `conf`
    ratchets for the earned sources (rule 108) and `src` keeps the
    highest-confidence class that has ever written the row.
    """
    key = slug(key)
    if not key:
        return state
    targets = dict(state.get("targets") or {})
    row = dict(targets.get(key) or {})
    last = as_float(row.get("last"), now)
    charge = _row_charge(row) * half_life_scale(CHARGE_HL_D * 86400.0, max(0.0, now - last))

    step = CHARGE_STEP.get(source, CHARGE_STEP_UNKNOWN)
    row["charge"] = clamp(charge + step * (clamp(imp, -1.0, 1.0) - charge), -1.0, 1.0)

    rate = SRC_CONF.get(source, 0.0)
    conf = _row_conf(row)
    if source in EARNED:
        conf = min(1.0, conf + rate * (1.0 - conf))
    row["conf"] = conf

    row["n"] = as_int(row.get("n")) + 1
    row["last"] = now
    row["kind"] = kind or row.get("kind") or "topic"
    _keep_label(row, label, key)
    words = {slug(word) for word in (*(row.get("keywords") or ()), *keywords)}
    row["keywords"] = sorted(w for w in words if w)

    best = row.get("src")
    if best is None or SRC_CONF.get(source, 0.0) >= SRC_CONF.get(str(best), 0.0):
        row["src"] = source
    if source == "opinion" and turn_id is not None:
        row["opinion_ref"] = turn_id
    if source in {"verdict", "opinion"} and turn_id is not None:
        evidence = [t for t in (row.get("evidence") or []) if t != turn_id]
        evidence.append(turn_id)
        row["evidence"] = evidence[-EVIDENCE_MAX:]

    targets[key] = row
    state["targets"] = targets
    state["updated_at"] = now
    refresh_lines(state)  # rule 120: "both precomputed on every save"
    return state


def _keep_label(row: dict[str, Any], label: str | None, fallback: str) -> None:
    """BRIEF 947a (item 5): the row's FIRST wording stays its label; a later,
    different wording goes to `said_as` (distinct, the newest `SAID_AS_MAX`),
    for display only. A row with no label yet takes this one."""
    said = " ".join(str(label or "").split())
    held = str(row.get("label") or "")
    if not held:
        row["label"] = label or fallback
        return
    if said and said != " ".join(held.split()):
        kept = [w for w in (row.get(SAID_AS) or ()) if w != said]
        row[SAID_AS] = [*kept, said][-SAID_AS_MAX:]


def matches(key: str, row_key: str, row: Mapping[str, Any], *, keywords: bool = True) -> bool:
    """Rule 114, `taste.py:148-173`: containment either way, or a whole long word.

    Candidates are the row's key plus its normalised keywords. There is
    deliberately no exact-key early return, so a keyword can match where the
    key does not. BRIEF 947b: after the apply `keywords` is False (the row
    shape drops them): the key and the label only.
    """
    target = slug(key)
    if not target:
        return False
    words = (row.get("keywords") or ()) if keywords else (str(row.get("label") or ""),)
    own = str(row_key) if keywords else str(row_key).removeprefix(CONCEPT_PREFIX)
    candidates = [slug(own), *(slug(word) for word in words)]
    for candidate in candidates:
        if not candidate:
            continue
        if candidate in target or target in candidate:
            return True
        for word in candidate.split():
            if len(word) >= MATCH_WORD_MIN and re.search(rf"\b{re.escape(word)}\b", target):
                return True
        for word in target.split():
            if len(word) >= MATCH_WORD_MIN and re.search(rf"\b{re.escape(word)}\b", candidate):
                return True
    return False


def resolve_state(
    state: Mapping[str, Any], key: str, *, exclude_kinds: Sequence[str] = ()
) -> float:
    """Rule 113: the strongest-magnitude gated charge over all matches.

    Concepts are never matched here -- they are their own channel (rule 119) --
    and any failure is 0.0, so a caller never has to guard the call.
    """
    try:
        best = 0.0
        one = depth_on(state)
        for row_key, row in reader_rows(state, "things"):
            if row.get("kind") in exclude_kinds:
                continue
            if not matches(key, str(row_key), row, keywords=not one):
                continue
            charge = felt(row)
            if abs(charge) > abs(best):
                best = charge
        return best
    except Exception:  # noqa: BLE001 - "0.0 on any error"
        return 0.0


def lookup(state: Mapping[str, Any], key: str) -> tuple[str, dict[str, Any]] | None:
    """Rule 115: gated matches preferred, else all; the largest |charge| wins."""
    one = depth_on(state)
    found: list[tuple[str, dict[str, Any]]] = [
        (k, r) for k, r in reader_rows(state, "things")
        if matches(key, k, r, keywords=not one)
    ]
    if not found:
        return None
    found = [(k, r) for k, r in found if not retired(r)]  # BRIEF 930
    gated_rows = [(k, r) for k, r in found if gated(r) != 0.0]
    pool = gated_rows or found
    if not pool:
        return None
    if one:
        return max(pool, key=lambda item: abs(felt(item[1])))
    return max(pool, key=lambda item: abs(_row_charge(item[1])))


# ---------------------------------------------------------------- concepts


def note_concept(
    state: dict[str, Any],
    concept_id: str,
    *,
    now_date: str,
    felt: float,
    moment_id: str | int | None,
    label: str = "",
    concept_class: str = "situation",
    gloss: str = "",
    cues: Sequence[str] = (),
) -> dict[str, Any]:
    """Rule 116, `taste.py:215-251`: a concept is confidence in *nights*, not hits.

    `conf = min(1, K_CONCEPT * distinct nights)` is why "2->0.30 (<tau_pos),
    3->0.45 (>=tau_pos, first to clear, D3)": a kind of moment has to recur on
    three separate nights before the self will assert it. Charge is the mean
    felt of the last twelve receipts, and receipts dedupe by moment id.
    """
    key = CONCEPT_PREFIX + slug(concept_id)
    targets = dict(state.get("targets") or {})
    row = dict(targets.get(key) or {})
    receipts = [r for r in (row.get("receipts") or []) if r.get("moment_id") != moment_id]
    receipts.append(
        {"date": now_date, "felt": clamp(as_float(felt), -1.0, 1.0), "moment_id": moment_id}
    )
    receipts = receipts[-CONCEPT_RECEIPTS_MAX:]
    nights = sorted({*(row.get("nights") or []), now_date})
    _keep_label(row, label, slug(concept_id))
    row.update(
        kind="concept",
        **{"class": concept_class or row.get("class") or "situation"},
        gloss=truncate(gloss or row.get("gloss") or "", 120),
        cues=sorted({*(row.get("cues") or ()), *cues}),
        receipts=receipts,
        nights=nights,
        conf=min(1.0, K_CONCEPT * len(nights)),
        charge=sum(as_float(r.get("felt")) for r in receipts) / len(receipts),
        src="distill",
        last_receipt=now_date,
        last_decay=row.get("last_decay") or now_date,
    )
    targets[key] = row
    state["targets"] = targets
    refresh_lines(state)
    return state


def resolve_concept(state: Mapping[str, Any], concept_id: str) -> float:
    """Rule 119: the gated charge of exactly that concept row."""
    targets = state.get("targets") or {}
    row = targets.get(CONCEPT_PREFIX + slug(concept_id))
    if depth_on(state) and not isinstance(row, Mapping):
        row = targets.get(slug(concept_id))  # BRIEF 947b: one keyspace
    if isinstance(row, Mapping) and depth_on(state) and row.get(JOINED):
        row = targets.get(survivor(targets, str(row[JOINED])))
    return felt(row) if isinstance(row, Mapping) else 0.0


def concept_candidates(state: Mapping[str, Any], k: int = CONCEPT_CANDIDATES_K) -> list[str]:
    """Rule 117: the concepts the appraiser may name, top k by confidence.

    TASK 339 adds `has_content_word` HERE TOO, as the predicate's third
    caller, and the reason is a reading and not a symmetry: over the live
    state at 339's publish this function returned `['that', 'being talked to',
    'the whole thing']`, so the briefing's KINDS block was offering the
    appraiser the pronoun as the first kind of moment the robot feels
    (`brain/mind_loop/brief.py:_kinds_block`). 339's brief names the Self
    block's renderer; a fix that left this one would be the hole where the
    behaviour used to sit, and it is the same rule about the same rows -- a
    word that names nothing is no use to the appraiser either.
    """
    if depth_on(state):
        #: BRIEF 947b: `felt`, and "has stood" is K > 0; the deepest first.
        held = [(key, row) for key, row in reader_rows(state, "concepts")
                if stood(row) and has_content_word(_label(key, row))]
        held.sort(key=lambda item: (-abs(felt(item[1])), item[0]))
        return [_label(key, row) for key, row in held[:k]]
    rows = [
        (str(key), row)
        for key, row in (state.get("targets") or {}).items()
        if str(key).startswith(CONCEPT_PREFIX) and _row_conf(row) >= CONCEPT_RECOG_FLOOR
        and has_content_word(str(row.get("label") or key.removeprefix(CONCEPT_PREFIX)))
    ]
    rows.sort(key=lambda item: -_row_conf(item[1]))
    return [key.removeprefix(CONCEPT_PREFIX) for key, _ in rows[:k]]


def top_standing(state: Mapping[str, Any]) -> str | None:
    """Rule 119: the strongest positive gated `class: standing` label.

    "a negative standing disposition never directs a 'go do' wake".
    """
    best: tuple[float, str] | None = None
    for key, row in (state.get("targets") or {}).items():
        if not str(key).startswith(CONCEPT_PREFIX) or row.get("class") != "standing":
            continue
        charge = gated(row)
        if charge > 0 and (best is None or charge > best[0]):
            best = (charge, str(row.get("label") or key.removeprefix(CONCEPT_PREFIX)))
    return None if best is None else best[1]


def gated_themes(state: Mapping[str, Any]) -> list[str]:
    """Rule 119: the gated `class: theme` rows."""
    return [
        str(row.get("label") or str(key).removeprefix(CONCEPT_PREFIX))
        for key, row in (state.get("targets") or {}).items()
        if str(key).startswith(CONCEPT_PREFIX) and row.get("class") == "theme" and gated(row) != 0.0
    ]


def decay_and_prune_concepts(
    state: dict[str, Any], today: str, *, day_index: Callable[[str], float],
    cfg: Mapping[str, float] | None = None, now: float | None = None,
) -> dict[str, Any]:
    """Rule 118: nightly concept decay, then the prune. Confidence is untouched.

    `day_index` turns a `YYYY-MM-DD` into days, so the caller owns the calendar
    and this stays a pure function. Task 15 calls it from the becoming digest;
    it is here because rule 118 is a taste rule.
    """
    if depth_on(state):
        return nightly_depth(state, now=now, cfg=cfg)  # BRIEF 947b
    targets = dict(state.get("targets") or {})
    for key in list(targets):
        if not key.startswith(CONCEPT_PREFIX):
            continue
        row = dict(targets[key])
        if retired(row):
            continue  # BRIEF 930: a retired row keeps its history, unpruned
        last_decay = str(row.get("last_decay") or today)
        elapsed = max(0.0, day_index(today) - day_index(last_decay))
        row["charge"] = as_float(row.get("charge")) * half_life_scale(CONCEPT_HL_D, elapsed)
        row["last_decay"] = today
        since_receipt = max(
            0.0, day_index(today) - day_index(str(row.get("last_receipt") or today))
        )
        if (
            abs(as_float(row["charge"])) < CONCEPT_PRUNE_FLOOR
            and since_receipt >= CONCEPT_PRUNE_DAYS
        ):
            targets.pop(key)
            continue
        targets[key] = row
    state["targets"] = targets
    refresh_lines(state)
    return state


#: BRIEF 947b: the mark on a row the nightly retired because its L stayed
#: under `taste_depth.RETIRE_L` for `RETIRE_DAYS` (nothing deleted; its next
#: occasion takes the mark off and builds on what the row holds).
FADED = "faded"
LOW_SINCE = "low_since"


def nightly_depth(state: dict[str, Any], *, now: float | None,
                  cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    """BRIEF 947b: the nightly pass after the apply, in place of rule 118's
    decay and prune. The read settings (H, w) restamped on each depth, a row
    whose L has stayed under `RETIRE_L` for `RETIRE_DAYS` retired BY ROW
    (`FADED` in its mark; nothing deleted), and the lines re-rendered with R
    faded to `now`."""
    from . import taste_depth

    at = _now(now)
    targets = dict(state.get("targets") or {})
    for key, held in list(targets.items()):
        if not has_depth(held) or retired(held) or held.get(JOINED):
            continue
        row = dict(held)
        row[DEPTH] = taste_depth.restamp(row[DEPTH], cfg) if cfg else row[DEPTH]
        if taste_depth.level(row[DEPTH], at) >= taste_depth.RETIRE_L:
            row.pop(LOW_SINCE, None)
        else:
            since = as_float(row.get(LOW_SINCE), at)
            row[LOW_SINCE] = since
            if at - since >= taste_depth.RETIRE_DAYS * taste_depth.DAY:
                row[RETIRED] = {"at": iso(at), "origin": row.get("origin"), FADED: True,
                                "why": "faded: L stayed under RETIRE_L for RETIRE_DAYS",
                                "retire_l": taste_depth.RETIRE_L,
                                "retire_days": taste_depth.RETIRE_DAYS}
        targets[key] = row
    state["targets"] = targets
    refresh_lines(state, now=at)
    return state


# ------------------------------------------------------------------- lines


def refresh_lines(state: dict[str, Any], *, now: float | None = None) -> dict[str, Any]:
    """Rule 120: both self-block lines, recomputed on every save."""
    state["line"] = taste_line(state, now=now)
    state["concept_line"] = concept_line(state)
    return state


def line_picks(state: Mapping[str, Any], *, now: float | None = None,
               limit: int = DEPTH_LINE_MAX, by: str = "felt"
               ) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 947b: the line's tastes after the apply: the deepest by L
    whatever the sign (L at least `LINE_MIN_L`), at least one of each sign
    when both exist; `by` "pull" ranks them by what draws it unprompted (the
    relief prompt's and the project slot's line). Pure."""
    at = _now(now)
    rows = [(k, r) for k, r in reader_rows(state, "things")
            if has_depth(r) and not retired(r) and has_content_word(_label(k, r))
            and abs(felt(r, at)) >= LINE_MIN_L]
    rank = felt if by == "felt" else pull
    rows.sort(key=lambda item: (-abs(rank(item[1], at)), item[0]))
    picked = rows[:limit]
    for sign in (1, -1):
        if rows and not any(felt(r, at) * sign > 0 for _k, r in picked):
            other = next(((k, r) for k, r in rows if felt(r, at) * sign > 0), None)
            if other is not None and picked:
                picked = [*picked[:limit - 1], other] if len(picked) >= limit \
                    else [*picked, other]
    return picked


def depth_line(state: Mapping[str, Any], *, now: float | None = None, by: str = "felt",
               limit: int = DEPTH_LINE_MAX) -> str:
    """BRIEF 947b: the one taste line after the apply (`line_picks`), likes
    and dislikes each in depth order; a taste not fresh (F under `STALE_F`)
    is marked "it has been a while"."""
    from . import taste_depth

    at = _now(now)
    picks = line_picks(state, now=at, by=by, limit=limit)

    def word(k: str, r: Mapping[str, Any]) -> str:
        stale = taste_depth.freshness(r.get(DEPTH), at) < STALE_F
        return _label(k, r) + (f" ({STALE_MARK})" if stale else "")

    likes = [word(k, r) for k, r in picks if felt(r, at) > 0]
    dislikes = [word(k, r) for k, r in picks if felt(r, at) < 0]
    parts = []
    if likes:
        parts.append("you're drawn to " + ", ".join(likes))
    if dislikes:
        parts.append("you're cool on " + ", ".join(dislikes))
    return "Taste: " + " · ".join(parts) if parts else ""


def taste_line(state: Mapping[str, Any], *, now: float | None = None) -> str:
    """Rule 120: likes first up to `TASTE_BLOCK_MAX`, dislikes fill the rest.
    BRIEF 947b: after the apply, `depth_line`."""
    if depth_on(state):
        return depth_line(state, now=now)
    return _old_line(state)


def liked_line(state: Mapping[str, Any], *, now: float | None = None) -> str:
    """BRIEF 947b: the line the relief prompt ("What you like") and the
    project slot take: ranked by `pull` after the apply; today's line before."""
    if depth_on(state):
        return depth_line(state, now=now, by="pull", limit=TASTE_BLOCK_MAX)
    return _old_line(state)


def _old_line(state: Mapping[str, Any]) -> str:
    rows = [
        (str(key), row)
        for key, row in (state.get("targets") or {}).items()
        if not str(key).startswith(CONCEPT_PREFIX) and abs(gated(row)) >= LINE_MIN_ABS_CHARGE
    ]
    rows.sort(key=lambda item: -abs(gated(item[1])))
    likes = [_label(k, r) for k, r in rows if gated(r) > 0][:TASTE_BLOCK_MAX]
    budget = TASTE_BLOCK_MAX - len(likes)
    dislikes = [_label(k, r) for k, r in rows if gated(r) < 0][:budget] if budget > 0 else []
    parts = []
    if likes:
        parts.append("you're drawn to " + ", ".join(likes))
    if dislikes:
        parts.append("you're cool on " + ", ".join(dislikes))
    return "Taste: " + " · ".join(parts) if parts else ""


def concept_line(state: Mapping[str, Any]) -> str:
    """Rule 120: the concept line, truncated before it is guarded. BRIEF
    947b: after the apply there is one keyspace and one line (`depth_line`):
    this is empty."""
    if depth_on(state):
        return ""
    rows = [
        (str(key), row)
        for key, row in (state.get("targets") or {}).items()
        if str(key).startswith(CONCEPT_PREFIX) and gated(row) != 0.0
        #: TASK 339: and it has to NAME something. The rows minted before 339
        #: are still in the store and still gated -- nothing is deleted, and
        #: the nightly prune leaves them to rule 118's decay -- so the self
        #: stops asserting them HERE, at the next tick's save, by the same
        #: predicate `accept_verdict` refuses new ones with.
        and has_content_word(_label(str(key), row))
    ]
    rows.sort(key=lambda item: -abs(gated(item[1])))
    drawn = [_label(k, r) for k, r in rows if gated(r) > 0][:CONCEPT_BLOCK_MAX]
    budget = CONCEPT_BLOCK_MAX - len(drawn)
    uneasy = [_label(k, r) for k, r in rows if gated(r) < 0][:budget] if budget > 0 else []
    parts = []
    if drawn:
        parts.append("drawn to: " + ", ".join(drawn))
    if uneasy:
        parts.append("uneasy in: " + ", ".join(uneasy))
    if not parts:
        return ""
    return "Kinds of moments you've come to feel — " + "; ".join(parts)


def _label(key: str, row: Mapping[str, Any]) -> str:
    return str(row.get("label") or key.removeprefix(CONCEPT_PREFIX))


# ---------------------------------------------------------- verdict miner


@dataclass(frozen=True)
class Verdict:
    """Rule 124's classify output: a target and a polarity.

    TASK 314: the target is NO LONGER CONSTRAINED to the candidate list. It is
    the classifier's short noun phrase in the robot's own words -- a thing in
    the room, a situation, the robot's own condition or an idea -- because
    results 306 part 8 measured that the robot's verdicts are almost never
    about an object in the room's list (the constrained resolver hit 3 of 20).
    `accept_verdict` takes any non-empty phrase that `slug`s to something and
    `tick` routes it: a thing in the room to `note`, anything else to
    `note_concept`.
    """

    target: str | None
    polarity: int
    sincere: bool
    kind: str = "topic"
    #: TASK 300: the classifier's OWN WORD for what it answered, carried onto
    #: the shadow row unchanged. `target=None, polarity=0, sincere=True` is
    #: produced by two completely different answers -- "there was no verdict
    #: in this line" and "I cannot tell" -- and without this field a reader
    #: counting declines cannot separate them, which is the fault this box
    #: keeps paying for: a classifier that cannot answer is a THIRD STATE and
    #: must not collapse into the negative class. Empty for a classifier that
    #: does not name its answer (every pre-300 caller, and the dry run).
    answer: str = ""


def spoken_text(turn: Mapping[str, Any]) -> str | None:
    """Rule 122: what the miner reads, from the columns `turns` actually HAS.

    The `text` column with `_TAG_RE` and `_CONTROL_RE` stripped, or None when
    fewer than `VERDICT_MIN_CHARS` characters remain. Byte-equal to the voiced
    line on 20 of 20 of the robot's own spoken turns (results 300 section 12.5,
    driving this parser over `{"text": <the column>}`).

    TASK 306: THIS FUNCTION DOES NOT DECIDE WHETHER THE LINE WAS VOICED, AND IT
    NEVER COULD. It used to prefer `meta["spoken"]` whenever that key was
    present and skip a `meta["was_silent"]` turn, which is the code rule 122's
    "reads VOICED speech ONLY" was resting on. But `turns` has fifteen columns
    and none of them is `meta`: a queried row never carries the key, and the
    store client refuses the name outright (`where={"meta": ...}` raises
    `ColumnError`) -- both established on this box by
    `bench/306/schema_probe.py`, not taken from a brief. So over a store query
    the two branches were unreachable and rule 122 was enforced by nothing.
    Voicing is now the SCAN's predicate (`voiced_where`), which reads what the
    voice gateway WROTE about the audio instead of inferring it from the text;
    the `was_silent` case is `speech_outcome='silent'`, excluded there.
    """
    cleaned = _CONTROL_RE.sub(" ", _TAG_RE.sub(" ", str(turn.get("text") or ""))).strip()
    if len(cleaned) < VERDICT_MIN_CHARS:
        return None
    return cleaned


def voiced_where(cursor: int, session_id: str) -> dict[str, Any]:
    """Rule 122's population, in the store client's own `where` grammar. TASK 306.

    `role='assistant' AND session_id=<the live session> AND
    speech_outcome='spoken' AND spoken_ms > 0 AND id > cursor`. A scalar is
    `=` and a one-entry dict is an operator from the client's `_OPS`, which is
    why `{">": 0}` needs no new grammar -- `{">": cursor}` was already here.

    **THE CONJUNCTION IS THE PREDICATE, not either half.** Measured on the live
    store (results 300 section 12.1): the two halves disagree on 382 rows --
    one turn `spoken` at `spoken_ms` exactly 0, and 381 that produced audio but
    whose outcome was `cut` or `cancelled`. Both are dropped, because a verdict
    the robot did not finish voicing is not a voiced verdict (5.3).

    `speech_outcome` NULL -- "every turn that never reached the gateway"
    (migration 0009), 2,067 of them all-time -- is a THIRD state and not the
    same as `cut`: the schema can tell "was not voiced" from "cannot be told
    whether it was voiced". Both are excluded here, and that is a choice, not
    an identity: mining a turn whose voicing is unknown would be asserting it.

    `session_id` is this robot's live conversation. Bench sessions go by this
    filter and NEVER by name -- the predicate without it caught `bench19-speak`
    (62 rows) and `t21b8` (1) -- so a bench session invented tomorrow is
    excluded for the same reason as those two. The value is not a literal in
    `mind/`: the brain owns its session id and `tick` takes it (see `tick`).
    """
    return {
        "role": "assistant",
        "session_id": session_id,
        "speech_outcome": VOICED_OUTCOME,
        "spoken_ms": {">": VOICED_MIN_SPOKEN_MS},
        "id": {">": cursor},
    }


def verdict_candidates(
    objects: Sequence[str], state: Mapping[str, Any], limit: int = VERDICT_CANDIDATES
) -> list[str]:
    """Rule 123: the room's objects plus every non-person taste label, deduped."""
    out: list[str] = []
    seen: set[str] = set()
    for label in objects:
        key = slug(label)
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    for key, row in (state.get("targets") or {}).items():
        if str(key).startswith(CONCEPT_PREFIX) or row.get("kind") == "person":
            continue
        norm = slug(key)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out[:limit]


def accept_verdict(verdict: Verdict, *, primed: Sequence[str]) -> bool:
    """Rule 124: every reason a classified verdict is dropped. TASK 314.

    Null target, a target with no CONTENT WORD (TASK 339, which subsumes "a
    target that `slug`s to nothing"), zero polarity, insincere, a target the
    self already said out loud this tick (S2's self-prime guard, "no echo
    loop"), or the `person` kind, which the miner "NEVER mints".

    **THE CANDIDATE SET IS NO LONGER ONE OF THEM, AND THAT IS 314'S WHOLE
    POINT.** Rule 123's containment check lived here as the second half of a
    constrained resolve; results 306 part 8 measured the cost -- the lines
    that voice a verdict and the lines that mention a candidate are almost
    disjoint sets, so the check dropped seven of nine verdicts the robot
    plainly voiced. The ROOM-OBJECT CASE IS UNCHANGED: a target that is a
    thing in the room is accepted exactly as before and `tick` still writes it
    through `note`. What is new is that everything else is accepted too, and
    goes to the concept store instead of being thrown away.

    `candidates` is gone from the signature rather than kept and ignored: a
    parameter nothing reads is the next reader's false premise.
    """
    if not verdict.target or verdict.polarity not in (1, -1) or not verdict.sincere:
        return False
    target = slug(verdict.target)
    #: TASK 339: A TARGET WITH NO CONTENT WORD IS NOT A SUBJECT. A phrase of
    #: punctuation alone (314's case, which slugs to "") and a phrase of
    #: function words alone ("that", "it", "this one", "the thing") are the
    #: same refusal, and one predicate answers both. It is checked here rather
    #: than at the classifier so no second producer can reintroduce it, and
    #: `tick` writes the refusal onto the shadow row as `DECLINED_PRONOUN`
    #: rather than letting it read as a verdict that was never voiced.
    if not has_content_word(target):
        return False
    if verdict.kind == "person":
        return False
    return target not in {slug(p) for p in primed}


# ------------------------------------------------------------------- store


def load(store: StoreLike) -> dict[str, Any]:
    return read_state(store, STATE) or empty_state()


def save(store: StoreLike, state: Mapping[str, Any]) -> None:
    """BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`).
    BRIEF 943 (d): stamped, and the standing row written from the row as it
    landed. Every write of `mind.taste` is this one (the verdicts, the
    concepts' decay, the promoted opinions' notes, 930's retire)."""
    whole = {**state, WRITTEN_AT: time.time()}
    if depth_on(whole):
        #: BRIEF 947b: after the apply EVERY row has a depth, so no row is
        #: ever read by its old charge (a row the old writers made since --
        #: the miner's own `note` -- starts at nothing until an occasion).
        from . import taste_depth

        whole["targets"] = {k: (r if has_depth(r) or not isinstance(r, Mapping)
                                else {**dict(r), DEPTH: taste_depth.blank()})
                            for k, r in (whole.get("targets") or {}).items()}
    if save_guarded(store, STATE, whole, writer=WRITER):
        write_standing(store, whole)


# ------------------------------------------------------- the standing row

#: BRIEF 943 (d) (decision 393, as 941 split the pages): THE TURN READS THE
#: TASTES BY THEIR STANDING ROW, NEVER WHOLE. The whole row keeps every target
#: it ever held (930's retired ones with their marks) and each target's
#: history (evidence, receipts, sources, gloss), and stays the record, read
#: off the turn (`load`: the verdict miner, the cull and its retire, the
#: concepts' decay, the console). The turn-side readers (the self block's
#: Taste and concept lines, relief's `What you like`, music's `_taste_match`,
#: the gate's taste gain) read `mind.standing.taste`: the two precomputed
#: lines and the targets not retired, each with only `STANDING_FIELDS`. The
#: row's one writer (`save`) writes it after the whole row lands.
STANDING_STATE = "mind.standing.taste"
#: The whole row's own stamp, put on by every landing write, so a standing
#: row from an EARLIER landing never overwrites a later one's.
WRITTEN_AT = "written_at"
#: A target's fields the turn-side readers use (`gated`, `_label`).
STANDING_FIELDS: tuple[str, ...] = ("label", "charge", "conf",
                                     #: BRIEF 947b: `felt`/`pull` and one keyspace.
                                     DEPTH, JOINED)


def standing_row(state: Mapping[str, Any]) -> dict[str, Any]:
    """The standing row of a whole taste row: the lines and the targets not
    retired, cut to `STANDING_FIELDS`. Pure."""
    targets = state.get("targets") if isinstance(state.get("targets"), Mapping) else {}
    return {"line": str(state.get("line") or ""),
            "concept_line": str(state.get("concept_line") or ""),
            "targets": {str(k): {f: row[f] for f in STANDING_FIELDS if f in row}
                        for k, row in targets.items()
                        if isinstance(row, Mapping) and not retired(row)},
            DEPTH_ON: state.get(DEPTH_ON),
            "row_ts": state.get(WRITTEN_AT)}


def _later(held: object, mine: object) -> bool:
    try:
        return float(held) > float(mine)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def write_standing(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """Write the standing row from the whole row as it landed; one from a
    LATER landing is kept. Never raises."""
    row = standing_row(state)
    held = read_state(store, STANDING_STATE)
    if isinstance(held, Mapping) and _later(held.get("row_ts"), row.get("row_ts")):
        return False
    return write_state(store, STANDING_STATE, row, writer=WRITER)


def load_standing(store: StoreLike) -> dict[str, Any]:
    """THE TURN-SIDE READ: the standing row in `load`'s shape (`line`,
    `concept_line`, `targets`). A store whose standing row was never written
    (before 943 (d)'s catch-up) is read whole once and cut to the standing
    face, so the turn never sees a retired taste either way. Never raises."""
    row = read_state(store, STANDING_STATE)
    if not isinstance(row, Mapping):
        whole = read_state(store, STATE)
        row = standing_row(whole) if isinstance(whole, Mapping) else {}
    targets = row.get("targets") if isinstance(row.get("targets"), Mapping) else {}
    return {"line": str(row.get("line") or ""),
            "concept_line": str(row.get("concept_line") or ""),
            "targets": {str(k): dict(v) for k, v in targets.items() if isinstance(v, Mapping)},
            DEPTH_ON: row.get(DEPTH_ON)}


def resolve(store: StoreLike, key: str, *, exclude_kinds: Sequence[str] = ()) -> float:
    """The reader mood and the route call: rule 53's `interest_charge`.

    Rule 53's port note is "carry as one function; drop the kinds argument" --
    the *kinds* the old signature took were ignored (`reachy_common.py:418-426`);
    `exclude_kinds` here is rule 113's own argument, which is not the same thing.
    """
    return resolve_state(load(store), key, exclude_kinds=exclude_kinds)


@row_writer
def note_store(
    store: StoreLike, key: str, kind: str, imp: float, source: str, *, now: float, **kwargs: Any
) -> dict[str, Any]:
    """`taste.note` against the store row: load, note, save."""
    state = load(store)
    note(state, key, kind, imp, source, now=now, **kwargs)
    save(store, state)
    return state


def read_cursor(store: StoreLike) -> int:
    row = read_state(store, CURSOR_STATE) or {}
    return as_int(row.get("cursor"))


def write_cursor(store: StoreLike, cursor: int, now: float) -> None:
    write_state(store, CURSOR_STATE, {"cursor": cursor, "updated_at": now}, writer=WRITER)


def tick(
    store: StoreLike,
    now: float,
    *,
    session_id: str,
    classify: Callable[[str, Sequence[str]], Verdict] | None = None,
    objects: Sequence[str] = (),
    primed: Sequence[str] = (),
    limit: int = VERDICT_BATCH,
    judge: Callable[[Mapping[str, Any], str, Verdict], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """The verdict miner's scan. Cadence: every 15 min, 06:00-23:00 (`jobs.yaml:53`).

    Rule 125 is the loop's discipline: "a failed classify stops the scan
    without advancing the cursor" -- "classify failed (LAN down) -- DON'T
    advance past it" -- and a dry run (no classifier) never advances it either,
    which is why this is safe to call before task 14 Part C wires the model.

    TASK 306: `session_id` is REQUIRED and keyword-only, with no default. The
    brain knows its own session and `mind/` must not spell it: a default of
    `"reachy"` here would be a second owner of that value and would silently
    restore the wide scan for any caller that forgot it, which is the defect
    this argument exists to close. `MindLoop._taste_tick` passes
    `self.config.session_id` -- `MindConfig.session_id`, read from
    `BRAIN_SESSION_ID` by `MindConfig.from_env` -- so the miner scans whatever
    session the live brain is writing, and a box with a different session id
    needs no change here.
    """
    plan = begin(store, session_id=session_id, objects=objects, limit=limit,
                 query=classify is not None)
    if classify is None or plan["rows"] is None:
        return plan["summary"]  # dry run: the model call is Part C's
    for row, text in lines(plan):
        try:
            verdict = classify(text, plan["candidates"])
        except Exception:  # noqa: BLE001 - rule 125: stop, do not advance
            failed(plan)
            break
        #: BRIEF 930: a verdict that would be written is judged for its
        #: origin first (`taste_origin`); no answer is rule 125's stop.
        origin = None
        if judge is not None and accept_verdict(verdict, primed=primed):
            try:
                origin = judge(row, text, verdict)
            except Exception:  # noqa: BLE001 - rule 125: stop, do not advance
                failed(plan)
                break
        judged(plan, row, text, verdict, primed=primed, now=now, origin=origin)
    return finish(store, plan, now)


#: BRIEF 580: `tick` in its three phases, so a caller that holds a lock for
#: the store can hold it for `begin` and `finish` ONLY and ask the model in
#: between without it (`MindLoop.tick_taste`: before 580 the mind lock was held
#: across every verdict call of the scan, and the quarter's other jobs queued
#: on it to their caps). `tick` is the three run back to back, unchanged.


def begin(
    store: StoreLike,
    *,
    session_id: str,
    objects: Sequence[str] = (),
    limit: int = VERDICT_BATCH,
    query: bool = True,
) -> dict[str, Any]:
    """The scan's reads: the taste store, the cursor, the voiced lines past it.

    `plan["rows"]` is None when the lines were not read (a dry run, or a read
    that failed, which is logged); `finish` is then not called."""
    state = load(store)
    cursor = read_cursor(store)
    summary = {"scanned": 0, "minted": 0, "dropped": 0, "cursor": cursor,
               "classified": False, "opinions": 0,
               #: TASK 314: of `minted`, how many went to the concept store
               #: rather than to a room object's row. Its own number because
               #: "the miner minted four" and "the miner minted four, all four
               #: concepts" are different readings of the same tick.
               "concepts": 0}
    plan: dict[str, Any] = {"state": state, "cursor": cursor, "summary": summary,
                            "rows": None, "candidates": [], "room": set(), "judged": [],
                            #: BRIEF 947a (item 1): the exchanges are read in it.
                            "session_id": session_id}
    if not query:
        return plan

    #: TASK 300, step 4: the opinions writer is imported in
    #: `_verdicts_onto_opinions` and not at module scope because `becoming`
    #: imports this module (`nightly_opinions` reads the taste store to
    #: promote), so a top-level import would be a cycle.

    try:
        plan["rows"] = store.query(
            "turns", where=voiced_where(cursor, session_id), order="id asc", limit=limit
        )
    except Exception:  # noqa: BLE001
        log.warning("taste: turns could not be read", exc_info=True)
        return plan

    plan["candidates"] = verdict_candidates(objects, state)
    #: TASK 314's routing set: the ROOM, slugged once per tick.
    plan["room"] = {slug(label) for label in objects if slug(label)}
    return plan


def lines(plan: dict[str, Any]) -> Any:
    """The lines to ask about, in id order. A row with no spoken text is
    passed over here (the cursor moves past it) and never yielded."""
    for row in plan["rows"] or ():
        text = spoken_text(row)
        if text is None:
            plan["cursor"] = as_int(row.get("id"), plan["cursor"])
            plan["summary"]["scanned"] += 1
            continue
        yield row, text


def failed(plan: dict[str, Any]) -> None:
    """Rule 125: a classify that failed stops the scan; the cursor stays."""
    log.warning("taste: classify failed; the cursor stays at %s", plan["cursor"])


def judged(plan: dict[str, Any], row: Mapping[str, Any], text: str, verdict: Verdict,
           *, primed: Sequence[str] = (), now: float,
           origin: Mapping[str, Any] | None = None) -> None:
    """One line's verdict onto the plan; the cursor moves past the line.

    BRIEF 930: `origin` is the origin judgement's checked result
    (`taste_origin.check`) for a verdict that mints. Only `own` and `shared`
    are written; `caught` and a refused judgement are declined (one
    `taste.declined` row each, in `finish`). None: no judgement was asked (the
    engine's own tests); the production miner always asks one."""
    summary = plan["summary"]
    turn_id = row.get("id")
    summary["classified"] = True
    summary["scanned"] += 1
    minted = accept_verdict(verdict, primed=primed)
    #: TASK 339: WHICH nothing this row is. The test is on the target
    #: alone, so it is the reason whenever the target names nothing --
    #: `verdict.target` is None for every answer that does not mint, which
    #: is why the emptiness of the phrase is asked FIRST and separately
    #: from the other refusals.
    declined_pronoun = bool(verdict.target) and not has_content_word(verdict.target)
    declined = None
    felt = None
    if minted and origin is not None:
        from . import taste_origin

        kind = taste_origin.target_kind(origin)
        named = str(origin.get(taste_origin.NAMED_FIELD) or "").strip()
        if origin.get("refused") or origin.get("origin") not in WRITTEN_ORIGINS:
            declined, minted = dict(origin), False
        elif kind == taste_origin.TARGET_UNCLEAR and not has_content_word(named):
            #: BRIEF 945 (amendment): an unclear target is written as neither
            #: kind: one `taste.declined` row, reason `unclear_target`.
            declined = {**dict(origin), "reason": taste_origin.UNCLEAR_REASON}
            minted = False
            summary["unclear"] = summary.get("unclear", 0) + 1
        elif kind == taste_origin.TARGET_UNCLEAR:
            #: ... unless the evidence named it: written as a thing under the
            #: standing name the judge gave.
            from dataclasses import replace

            verdict = replace(verdict, target=named)
            summary["named"] = summary.get("named", 0) + 1
        elif kind == taste_origin.TARGET_STATE:
            #: BRIEF 945 (a): a state of its own is a feeling about its
            #: circumstances (`mind.circumstance`), never a taste or opinion.
            felt = {"words": str(verdict.target), "sign": 1 if verdict.polarity > 0 else -1,
                    "origin": origin.get("origin"), "why": origin.get("why"),
                    "grounds": [dict(g) for g in origin.get("grounds") or ()],
                    "ref": turn_id, "spoken": truncate(text, 160)}
            minted = False
            summary["felt"] = summary.get("felt", 0) + 1
    in_room = minted and slug(str(verdict.target)) in plan["room"]
    plan["judged"].append({"turn_id": turn_id, "text": text, "verdict": verdict,
                           "minted": minted, "in_room": in_room,
                           "date": _turn_date(row, now), "ts": row.get("ts"),
                           "declined_pronoun": declined_pronoun,
                           "origin": dict(origin) if origin is not None else None,
                           "declined": declined, "felt": felt})
    if minted:
        summary["minted"] += 1
        summary["concepts"] += 0 if in_room else 1
    else:
        summary["dropped"] += 1
    if declined is not None:
        summary["declined"] = summary.get("declined", 0) + 1
    plan["cursor"] = as_int(turn_id, plan["cursor"])


def finish(store: StoreLike, plan: dict[str, Any], now: float) -> dict[str, Any]:
    """The scan's writes: the taste row, the opinions, the shadow rows, the
    cursor. Nothing here asks the model."""
    summary = plan["summary"]
    judged_rows = plan["judged"]
    cursor = plan["cursor"]
    #: BRIEF 947a (item 1): each minted line's exchange, and whether its
    #: thing already had an answer in that exchange (this scan, or the row).
    occasions(store, plan)
    summary["same_occasion"] = sum(1 for j in judged_rows if j.get("repeat"))
    #: Saved even at zero, so each row's `updated_at` says the miner ran.
    _verdicts_onto_taste(store, judged_rows, now=now)
    #: BRIEF 947b: ONE `taste.occasion` ROW PER OCCASION (the taste, its
    #: sign, the exchange and its own time, the turns, the wording, origin,
    #: primed), outside the guarded run.
    for j in judged_rows:
        if j.get("occasion"):
            append_ledger(store, LEDGER_SOURCE, {"event": OCCASION_EVENT, **j["occasion"],
                                                 "ts": now}, writer=WRITER)
    summary["occasions"] = sum(1 for j in judged_rows if j.get("occasion"))
    #: TASK 300, step 4: "a minted verdict is also an opinion", saved through
    #: `becoming`'s own writer -- `mind.becoming` owns `state.mind.opinions`.
    minted_opinions = _verdicts_onto_opinions(store, judged_rows)
    #: BRIEF 945 (a): the states of its own, onto their own row (and one
    #: `taste.felt` ledger row each, outside the guarded run).
    felt = [j["felt"] for j in judged_rows if j.get("felt")]
    if felt:
        from . import circumstance

        circumstance.note(store, felt, now=now)
        circumstance.felt_rows(store, felt, now=now)
    for j in judged_rows:
        verdict = j["verdict"]
        if j.get("declined") is not None:
            #: BRIEF 930: ONE `taste.declined` row, with the why, so a liking
            #: that was not written is traceable.
            got = j["declined"]
            append_ledger(store, LEDGER_SOURCE, {
                "event": DECLINED_EVENT, "id": j["turn_id"], "target": verdict.target,
                "polarity": verdict.polarity, "spoken": truncate(j["text"], 160),
                "origin": got.get("origin"), "refused": got.get("refused") or None,
                #: BRIEF 945: `unclear_target` for an unclear target; None else.
                "reason": got.get("reason") or None,
                "why": got.get("why"), "grounds": list(got.get("grounds") or ()),
                "ts": now}, writer=WRITER)
        append_ledger(
            store,
            LEDGER_SOURCE,
            {
                "event": "verdict_shadow",
                "id": j["turn_id"],
                "spoken": truncate(j["text"], 160),
                "target": verdict.target,
                "polarity": verdict.polarity,
                "sincere": verdict.sincere,
                #: TASK 300: the classifier's own word. `polarity=0` is not
                #: one state: `neither`, `not_sincere` and `unclear` all land
                #: there and only this field tells them apart. "" for a
                #: classifier that names nothing. TASK 339 adds a FOURTH
                #: nothing -- a verdict the engine did make, about a phrase
                #: that names no subject -- as `DECLINED_PRONOUN`, so
                #: "declined: pronoun" and "no verdict" never read alike; the
                #: phrase itself stays in `target` beside it.
                "answer": DECLINED_PRONOUN if j["declined_pronoun"] else verdict.answer,
                "minted": j["minted"],
                #: TASK 314: `targets` or `concepts`, so a reader counting
                #: mints can tell which half of 5.3 moved; False for a row
                #: that minted nothing.
                "concept": j["minted"] and not j["in_room"],
                #: BRIEF 947a (item 1): the exchange, and whether this line's
                #: thing was already answered in it (then nothing is written).
                "exchange": j.get("exchange"),
                "same_occasion": bool(j.get("repeat")),
                "ts": now,
            },
            writer=WRITER,
        )
    write_cursor(store, cursor, now)
    summary["cursor"] = cursor
    summary["opinions"] = minted_opinions
    return summary


def _taste_key(j: Mapping[str, Any]) -> str:
    """The taste row a minted line writes: a room object's plain key, else
    its concept key."""
    target = slug(str(j["verdict"].target))
    return target if j["in_room"] else CONCEPT_PREFIX + target


def occasions(store: StoreLike, plan: dict[str, Any]) -> None:
    """BRIEF 947a (item 1): ONE ANSWER PER THING PER EXCHANGE. Each minted
    line gets `exchange` (the first turn id of its exchange,
    `taste_origin.exchange_start`; the line's own id when that cannot be
    read) and `repeat` True when its row already holds an answer from that
    exchange: an earlier line of this scan, or the row's `exchanges`. A repeat
    writes no taste and no opinion; its shadow row says so. Reads only."""
    from . import taste_origin

    targets = (plan.get("state") or {}).get("targets") or {}
    seen: set[tuple[str, int]] = set()
    for j in plan["judged"]:
        if not j["minted"]:
            continue
        turn_id = as_int(j.get("turn_id"))
        try:
            start = taste_origin.exchange_start(
                store, session_id=str(plan.get("session_id") or ""), ref=turn_id)
        except Exception:  # noqa: BLE001 - an unread exchange is the line alone
            log.warning("taste: the exchange could not be read", exc_info=True)
            start = None
        j["exchange"] = start if start is not None else turn_id
        #: BRIEF 947b: the occasion's time is the EXCHANGE'S OWN (its first
        #: turn's stamp), never the miner's clock: a backlog is not a binge.
        j["at"] = exchange_time(store, j["exchange"], fallback=j.get("ts"))
        key = _taste_key(j)
        held = {as_int(x) for x in ((targets.get(key) or {}).get(EXCHANGES) or ())}
        occasion = (key, j["exchange"])
        j["repeat"] = occasion in seen or j["exchange"] in held
        seen.add(occasion)


def exchange_time(store: StoreLike, exchange: Any, *, fallback: Any = None) -> float | None:
    """BRIEF 947b: the stamp (epoch s) of the exchange's first turn; else the
    line's own (`fallback`, a `turns.ts`), else None. Reads only."""
    from .taste_origin import _stamp

    try:
        got = list(store.query("turns", where={"id": as_int(exchange)}, limit=1) or ())
    except Exception:  # noqa: BLE001 - an unread turn is the line's own time
        got = []
    at = _stamp(got[0].get("ts")) if got else None
    return at if at is not None else _stamp(fallback)


def home_key(targets: Mapping[str, Any], key: str) -> str:
    """BRIEF 947b, ONE KEYSPACE: where an occasion of `key` is written after
    the apply. The row of that key, else its other-prefix twin when only that
    is held, else `key` (a new row). The depth it moves is the home's
    survivor's (`survivor`)."""
    if key in targets:
        return key
    bare = key.removeprefix(CONCEPT_PREFIX)
    other = bare if key.startswith(CONCEPT_PREFIX) else CONCEPT_PREFIX + bare
    return other if isinstance(targets.get(other), Mapping) else key


def survivor(targets: Mapping[str, Any], key: str) -> str:
    """The row whose depth `key`'s occasions move: its pointer's, followed to
    the row that points nowhere (BRIEF 970: a named join may join a row that
    others are joined into, and they follow it; a cycle stops where it
    closes)."""
    at, seen = key, {key}
    while True:
        row = targets.get(at)
        into = row.get(JOINED) if isinstance(row, Mapping) else None
        if not into or str(into) in seen or not isinstance(targets.get(str(into)), Mapping):
            return at
        at = str(into)
        seen.add(at)


#: BRIEF 970: AN OCCASION THAT IS NOT A NEW ONE IS KEPT AND MARKED, nothing
#: deleted, and moves no depth (`counted`): `SAME_EXCHANGE_OF` (the key of
#: the row that already holds this exchange for the same taste: one occasion
#: per thing per exchange, across a join), `REPEAT_OF` (the earlier occasion,
#: `{key, exchange, turn}`, whose robot line this line repeats by 968's rule,
#: `mind.common.same_words`: a repeated line is not a return). `LINE` is the
#: occasion's robot line, as the miner read it.
SAME_EXCHANGE_OF = "same_exchange_of"
REPEAT_OF = "repeat_of"
LINE = "line"


def counted(o: Mapping[str, Any]) -> bool:
    """Is occasion `o` a new occasion (not marked by 970)?"""
    return not (o.get(SAME_EXCHANGE_OF) or o.get(REPEAT_OF))


def mark_of(earlier: Sequence[tuple[str, Mapping[str, Any]]], key: str,
            occ: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 970: the mark `occ` (an occasion of row `key`) takes against the
    COUNTED occasions of the same taste said before it (`earlier`, `(key,
    occasion)` pairs of the survivor's whole group, oldest first): its
    exchange already held, else its robot line the same words as an earlier
    one's (every occasion's line is the robot's own, so the speaker is the
    same). `{}` for a new occasion. Pure."""
    ex = occ.get("exchange")
    for k, o in earlier:
        if ex is not None and o.get("exchange") == ex:
            return {SAME_EXCHANGE_OF: k}
    line = occ.get(LINE)
    if line:
        for k, o in earlier:
            if same_words(line, o.get(LINE)):
                turns = list(o.get("turns") or ())
                return {REPEAT_OF: {"key": k, "exchange": o.get("exchange"),
                                    "turn": turns[0] if turns else None}}
    return {}


def group_occasions(targets: Mapping[str, Any], home: str
                    ) -> list[tuple[str, Mapping[str, Any]]]:
    """Every counted occasion of the rows whose survivor is `home`, `(key,
    occasion)`, oldest first. Pure."""
    out = [(str(k), o) for k, r in targets.items()
           if isinstance(r, Mapping) and survivor(targets, str(k)) == home
           for o in r.get(OCCASIONS) or () if isinstance(o, Mapping) and counted(o)]
    return sorted(out, key=lambda p: as_float(p[1].get("at")))


def occasion_of(j: Mapping[str, Any], key: str) -> dict[str, Any]:
    """One occasion as a row keeps it and `taste.occasion` logs it."""
    verdict = j["verdict"]
    origin = j.get("origin") if isinstance(j.get("origin"), Mapping) else {}
    return {"key": key, "at": j.get("at"), "sign": 1 if verdict.polarity > 0 else -1,
            "exchange": j.get("exchange"), "turns": [j.get("turn_id")],
            "words": str(verdict.target or ""), "origin": origin.get("origin"),
            "primed": bool(j.get("primed")), "from": "live",
            LINE: str(j.get("text") or "")}


def keep_occasion(row: dict[str, Any], occ: Mapping[str, Any]) -> bool:
    """`occ` onto the row's `OCCASIONS`, once per exchange (the newest
    `OCCASIONS_MAX`); False when its exchange is already there."""
    held = list(row.get(OCCASIONS) or ())
    if occ.get("exchange") is not None and any(
            o.get("exchange") == occ.get("exchange") for o in held if isinstance(o, Mapping)):
        return False
    row[OCCASIONS] = [*held, dict(occ)][-OCCASIONS_MAX:]
    return True


def _record_occasion(state: dict[str, Any], j: dict[str, Any], key: str, *, now: float,
                     cfg: Mapping[str, float] | None) -> None:
    """BRIEF 947b: the minted line's occasion on the row it was written under;
    after the apply, its survivor's depth moved by it (one fixed `s`)."""
    from . import taste_depth

    targets = state.setdefault("targets", {})
    row = dict(targets.get(key) or {"label": str(j["verdict"].target), "kind": "topic"})
    occ = occasion_of(j, key)
    if occ["at"] is None:
        occ["at"] = now
    #: BRIEF 970: against the taste's whole group (its survivor's), before
    #: it is kept: another row's hold of this exchange, or a repeated line.
    earlier = [p for p in group_occasions(targets, survivor(targets, key))
               if as_float(p[1].get("at")) <= as_float(occ["at"])]
    occ.update(mark_of(earlier, key, occ))
    if not keep_occasion(row, occ):
        return
    if retired(row) and row[RETIRED].get(FADED):
        row.pop(RETIRED)  # a faded row comes back with what it holds
    targets[key] = row
    j["occasion"] = occ
    if not depth_on(state) or not counted(occ):
        return  # INERT before the apply (or 970's mark): kept, no depth
    home = survivor(targets, key)
    held = dict(targets[home])
    held[DEPTH] = taste_depth.occur(held.get(DEPTH), occ["sign"], float(occ["at"]), cfg)
    held.pop(LOW_SINCE, None)
    targets[home] = held


def replay_all(state: dict[str, Any], cfg: Mapping[str, float] | None = None
               ) -> dict[str, Any]:
    """BRIEF 947b: every row's depth as the REPLAY of its occasions: a
    survivor's are its own and those of every row joined into it (947a's
    pointer), one per exchange; a joined row holds none of its own (it reads
    as nothing). Join, un-join and the apply all come here. Pure on `state`."""
    from . import taste_depth

    targets = {k: dict(r) for k, r in (state.get("targets") or {}).items()
               if isinstance(r, Mapping)}
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for key, row in targets.items():
        home = survivor(targets, key)
        groups.setdefault(home, []).extend(
            o for o in row.get(OCCASIONS) or () if isinstance(o, Mapping))
    for key, row in targets.items():
        if row.get(JOINED) and survivor(targets, key) != key:
            row[DEPTH] = taste_depth.blank()
            continue
        seen: set[Any] = set()
        occ: list[tuple[float, int]] = []
        for o in sorted(groups.get(key) or (), key=lambda o: as_float(o.get("at"))):
            mark = o.get("exchange") if o.get("exchange") is not None else id(o)
            if mark in seen or o.get("at") is None or not counted(o):
                continue
            seen.add(mark)
            occ.append((as_float(o.get("at")), 1 if as_int(o.get("sign")) > 0 else -1))
        row[DEPTH] = taste_depth.replay(occ, cfg)
    state["targets"] = {**dict(state.get("targets") or {}), **targets}
    return state


def _note_exchange(row: dict[str, Any], exchange: Any) -> None:
    if exchange is None:
        return
    kept = [x for x in (row.get(EXCHANGES) or ()) if x != exchange]
    row[EXCHANGES] = [*kept, exchange][-EXCHANGES_MAX:]


@row_writer
def _verdicts_onto_taste(store: StoreLike, judged: Sequence[Mapping[str, Any]], *,
                         now: float) -> None:
    """`tick`'s minted verdicts on the taste row (BRIEF 552: one guarded run).
    BRIEF 947a (item 1): a line whose thing was already answered in its
    exchange (`repeat`, or the row's `exchanges` as read here) writes
    nothing."""
    state = load(store)
    cfg = None
    if depth_on(state):
        from . import taste_depth

        cfg = taste_depth.read(store)
    for j in judged:
        if not j["minted"] or j.get("repeat"):
            continue
        exchange = j.get("exchange")
        if exchange is not None and exchange in (
                ((state.get("targets") or {}).get(_taste_key(j)) or {}).get(EXCHANGES) or ()):
            continue
        if depth_on(state):
            #: BRIEF 947b, ONE KEYSPACE: an occasion of a thing whose row is
            #: held under the other prefix goes there, and nothing else is
            #: written (no second row for one thing).
            want = _taste_key(j)
            home = home_key(state.get("targets") or {}, want)
            if home != want:
                if j.get("origin") is not None:
                    _unretire(state, home, now=now)
                _record_occasion(state, j, home, now=now, cfg=cfg)
                continue
        verdict = j["verdict"]
        #: **TASK 314: WHICH STORE TAKES IT IS THE ROOM'S QUESTION, AND THE
        #: DISCRIMINATOR IS `objects` AND NOT `candidates`.** The candidate
        #: list is the room PLUS the taste store's own labels (rule 123), so a
        #: label left over from a night the pen was on the desk would send a
        #: target to `note` while the pen is nowhere in frame.
        origin = j.get("origin")
        key = slug(str(verdict.target)) if j["in_room"] \
            else CONCEPT_PREFIX + slug(str(verdict.target))
        if origin is not None:
            _unretire(state, key, now=now)
        if j["in_room"]:
            note(state, str(verdict.target), verdict.kind or "topic",
                 verdict.polarity * VERDICT_MAG, "verdict", now=now,
                 turn_id=j["turn_id"], label=str(verdict.target))
        else:
            #: The concept store ALREADY EXISTS for this (rule 116): its
            #: confidence counts NIGHTS and not hits, its key is prefixed, and
            #: `moment_id` is the turn, which is what dedupes a re-scan.
            note_concept(state, str(verdict.target), now_date=j["date"],
                         felt=verdict.polarity * VERDICT_MAG, moment_id=j["turn_id"],
                         label=str(verdict.target),
                         gloss=truncate(j["text"], OPINION_SUMMARY_CHARS))
        if origin is not None and key in (state.get("targets") or {}):
            #: BRIEF 930: the origin and its grounds, on the row it wrote.
            state["targets"][key] = {**state["targets"][key],
                                     **origin_fields(origin, j["turn_id"])}
        if key in (state.get("targets") or {}):
            row = dict(state["targets"][key])
            _note_exchange(row, exchange)
            state["targets"][key] = row
        #: BRIEF 947b: the occasion, kept on the row (and, after the apply,
        #: moving its survivor's depth).
        _record_occasion(state, j, key, now=now, cfg=cfg)
    refresh_lines(state)
    save(store, state)


def origin_fields(origin: Mapping[str, Any], ref: Any) -> dict[str, Any]:
    """BRIEF 930: what a written taste (and its opinion) carries of its
    origin judgement: the class, the grounds cited by row, the why."""
    return {"origin": origin.get("origin"),
            "grounds": [dict(g) for g in origin.get("grounds") or ()][:EVIDENCE_MAX],
            "origin_why": str(origin.get("why") or ""), "origin_ref": ref}


def _unretire(state: dict[str, Any], key: str, *, now: float) -> None:
    """BRIEF 930: a retired row takes a new verdict only with grounds of its
    own (the caller judged it own or shared): it starts afresh, the caught
    charge does not come back, and the retirement stays in its history."""
    targets = state.get("targets") or {}
    row = targets.get(key)
    if not retired(row):
        return
    history = [*(row.get("history") or ()), {**dict(row[RETIRED]), "until": now}]
    targets[key] = {"label": row.get("label"), "kind": row.get("kind"),
                    "history": history[-EVIDENCE_MAX:]}


@row_writer
def _verdicts_onto_opinions(store: StoreLike, judged: Sequence[Mapping[str, Any]]) -> int:
    """`tick`'s minted verdicts as opinions (BRIEF 552: one guarded run). The
    SAME turn id goes on the taste row's evidence and on the opinion's `ref`,
    so a reader who has one can walk to the other."""
    from . import becoming as becoming_engine

    opinions = becoming_engine.opinions_load(store)
    minted = 0
    for j in judged:
        if not j["minted"] or j.get("repeat"):
            #: BRIEF 947a (item 1): one answer per thing per exchange.
            continue
        verdict = j["verdict"]
        origin = j.get("origin")
        history = _unretire_opinion(opinions, slug(str(verdict.target)), date=j["date"]) \
            if origin is not None else []
        row = becoming_engine.opinion_add(
            opinions, str(verdict.target), kind="opinion", subject="reachy",
            stance=verdict.polarity * VERDICT_MAG,
            summary=truncate(j["text"], OPINION_SUMMARY_CHARS), source="verdict",
            date=j["date"], ref=j["turn_id"])
        if origin is not None:
            row.update(origin_fields(origin, j["turn_id"]))
        if history:
            row["history"] = history[-EVIDENCE_MAX:]
        minted += 1
    becoming_engine.opinions_save(store, opinions)
    return minted


def _unretire_opinion(opinions: dict[str, Any], key: str, *, date: str) -> list[Any]:
    """BRIEF 930: `_unretire` for the opinion row: popped so `opinion_add`
    makes it afresh; returns its history (the retirement kept), or []."""
    rows = opinions.get("opinions") or {}
    row = rows.get(key)
    if not retired(row):
        return []
    rows.pop(key)
    return [*(row.get("history") or ()), {**dict(row[RETIRED]), "until": date}]


def _turn_date(row: Mapping[str, Any], now: float) -> str:
    """The TURN's date, never today's. `turns.ts` is an ISO string column.

    A date literal or a `date.today()` here would be the fuse CLAUDE.md names:
    the opinion is pinned to the moment that earned it, and a miner catching
    up on yesterday's turns must date them yesterday. `iso(now)` is the
    fallback only when the row carries no usable stamp.
    """
    stamp = str(row.get("ts") or "")[:10]
    if len(stamp) == 10 and stamp[4] == "-" and stamp[7] == "-":
        return stamp
    return iso(now)[:10]


# Rule 118's concept decay and prune is NOT here, and taste has no nightly half.
# It runs as the `concepts` faculty (`becoming.nightly_concepts`, ORDER 58),
# which calls `taste.decay_and_prune_concepts` with the target date -- the rule
# is "nightly ... from the becoming digest", and becoming is what holds the
# digest. The task 15 stub that stood here was removed in task 20 Part B.1.
