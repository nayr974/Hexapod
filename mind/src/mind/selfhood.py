"""BRIEF 686: the soul is a living document.

His words (2026-11-28): "It's meant to be a living document, where the robot
can update it's personality as it becomes aware of things"; "take some thought
as to how best allow it to reflect the robot as it changes and grows". And the
line he added to the file himself on 2026-11-05: "Do not use this for facts or
memories, those live in a different place. This is for introspection about who
you are."

**THE SOUL IS A VIEW OVER A LEDGER OF WHAT IT HAS NOTICED ABOUT ITSELF**,
changed a sentence at a time, each sentence standing on lived rows. Not the
old robot's weekly rewrite from a summary, which drifts (each rewrite restyles
everything), feeds on itself (the soul shapes what it does, which is summarised
back into the soul) and can assert a trait nothing supports.

The parts, by the brief's numbers:

(1) `mind.self.<id>`: one `state` row per SELF-OBSERVATION -- one short
    first-person sentence, its section, its origin, the lived rows it rests
    on, a strength and its history. A sentence that names a fact or a thing is
    refused here, against the fact and entity stores (`names_a_thing`).
(2) `offer`: where one comes from -- the inner voice's `SELF` line, loom when
    its pattern is about the robot, a concept taste that has stood (5.3), and
    what HE says about it ("you're stubborn"), kept as his view
    (`ORIGIN_HIS`), never the robot's own noticing, counting as one piece of
    evidence for an observation it supports. A near-duplicate strengthens the
    one that stands.
(3) `add_evidence` / `strength`: only lived rows count (a reply said aloud, a
    tool it called in a conversation, a mood, social, soma, taste, ritual or
    intent row, a lived beat or a moment it marked outside the inner life),
    each on a DISTINCT DAY; a thought, a reverie, the soul and the
    observation's own wording never do. Strength halves on `HALF_LIFE_S` when
    nothing confirms it. A contradiction is held beside and the stronger
    stands. Pressure, not counts (decisions 83, 187).
(4) `nightly`: when the standing set differs from the text, one Tier A call
    per change writes the ONE new sentence and code puts it in its section
    (brief 806: a `drop` calls no model); `check_edit` proves every untouched
    sentence byte-identical, the new sentence on its observation, no named
    thing, the style and the section's budget. A failed reply is asked once more, told
    why, then discarded. The brain applies and re-seals at its 04:00 rebuild
    (`apply_approved`), never in his day.
(5) `seed`: every sentence of the present text is an observation of origin
    `seed` at `SEED_STRENGTH`, so the inherited self stays as long as living
    bears it out.
(6) his hand: the title, the floor and everything outside the four sections
    are outside its reach (`outside_reach_unchanged`); a sentence he writes on
    the console is his (`note_hand_edit`) and never changed or dropped;
    `frozen` stops every write to the soul; every version is a row
    (`mind.soul.v.<n>`) and any can be restored.
(7) a sentence that enters or leaves mints ONE low-value agenda item of origin
    `self` (`agenda_line`), raised through the one decider or not at all.
(8) the console reads `describe`.

**THE STOP** (the brief's DONE): the first `HOLD_FIRST` changes it proposes are
HELD for his reading, shown before and after with what each stands on, and
applied only once he approves each on the console (`decide`). After three
approvals it runs by itself.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    HIS_NAME,
    HIS_SOURCES,
    REFLECTIVE_SOURCES,
    StoreLike,
    append_ledger,
    as_float,
    epoch,
    iso,
    local_date,
    read_state,
    write_state,
)
from .cooling import STOP, containment

#: `residents.INNER_LIFE_OWN_SOURCES` (443), spelled from its owner's parts
#: because `residents` is heavier than this module needs.
INNER_LIFE_OWN_SOURCES = REFLECTIVE_SOURCES | frozenset({"rest"})

log = logging.getLogger("mind.selfhood")

WRITER = "mind.selfhood"
#: Migration 0005's `becoming`: what the mind made of itself. No new ledger
#: source, so no migration.
LEDGER_SOURCE = "becoming"

#: `state` keys. One row per observation, one for the soul, one per version.
OBS_PREFIX = "mind.self."
SOUL_STATE = "mind.soul"
VERSION_PREFIX = "mind.soul.v."

#: The soul file's own markers (659's text, the live file).
AUTHORED = ("<!-- soul:authored:start -->", "<!-- soul:authored:end -->")
FLOOR = ("<!-- soul:safety-floor:start -->", "<!-- soul:safety-floor:end -->")
#: The four sections, the brief's: who I have become, voice, what I care
#: about, what I have learned about myself. Key, then the heading's words.
SECTIONS: tuple[tuple[str, str], ...] = (
    ("become", "Who I've Become"),
    ("voice", "Voice"),
    ("care", "What I Care About"),
    ("learned", "What I've Learned About Myself"),
)
SECTION_KEYS = tuple(k for k, _ in SECTIONS)
TITLES = dict(SECTIONS)

ORIGIN_SEED = "seed"
ORIGIN_INNER = "inner_life"
ORIGIN_LOOM = "loom"
ORIGIN_TASTE = "taste"
#: His view: what he says about it, MARKED AS HIS. Never stands by itself.
ORIGIN_HIS = "his_view"
ORIGINS = (ORIGIN_SEED, ORIGIN_INNER, ORIGIN_LOOM, ORIGIN_TASTE, ORIGIN_HIS)

#: Whose a sentence of the soul is.
OWNER_SEED = "seed"
OWNER_SELF = "self"
OWNER_RYAN = "ryan"

#: (3) THE STRENGTH. A long half-life: who it was fades and who it is stays.
#: Ninety days takes a seed from `SEED_STRENGTH` under `STAND` in about a
#: month of nothing confirming it.
HALF_LIFE_S = 90 * 86400.0
#: Each new DAY of lived rows closes this share of the distance to 1. Rows on
#: a day already counted add nothing: what it does every day for a week is a
#: stronger thing than what it did forty times one evening.
DAY_GAIN = 0.2
#: What stands. With `DAY_GAIN` 0.2 a new observation stands on its third
#: day of lived rows (0.488) and not its second (0.36), and falls again in
#: about four weeks of nothing.
STAND = 0.4
#: (5) a seed: middling.
SEED_STRENGTH = 0.5
#: A near-duplicate (same polarity) and a contradiction (opposite polarity):
#: the share of the smaller sentence's words in the other.
NEAR = 0.6
#: (4) a new sentence rests on its observation when this share of its words
#: are the observation's.
RESTS_ON = 0.5

#: THE STOP: the first three changes are held for his reading.
HOLD_FIRST = 3

#: (4) the edit's call. Tier A, at night, in the pool (`register_faculties`).
MODEL_TIMEOUT_S = 120.0
MAX_TOKENS = 600
FACULTY_TIMEOUT_S = 1800.0
EVENT_OFFERED = "self.offered"
EVENT_REFUSED = "self.refused"
EVENT_PROPOSED = "soul.proposed"
EVENT_DISCARDED = "soul.discarded"
EVENT_APPLIED = "soul.applied"
EVENT_DECIDED = "soul.decided"
EVENT_HAND = "soul.hand_edit"

#: A proposal's states.
PENDING = "pending"
APPROVED = "approved"
DECLINED = "declined"
APPLIED = "applied"
STALE = "stale"

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[a-z0-9']+")
_FIRST_PERSON = re.compile(r"^(i|i'm|i've|i'd|i'll|my|me)\b", re.I)
_DASHES = ("—", "–", " - ", "--")
_SAYINGS = ("rather than", "instead of", "i'd rather")
#: The words that turn a sentence round. `any more`/`no longer` count as one.
_NEG = frozenset({"not", "no", "never", "don't", "doesn't", "didn't", "can't", "cannot",
                  "won't", "isn't", "aren't", "wasn't", "haven't", "hasn't", "longer",
                  "anymore", "any", "more", "nor"})
_THIRD = re.compile(r"\b(he|his|him|she|her|they|them|their)\b", re.I)


# ------------------------------------------------------------------ words


def sha(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sentence_id(sentence: str) -> str:
    return sha(sentence.strip())[:12]


def split_sentences(body: str) -> list[str]:
    """A section's sentences, each with its own bytes. Pure."""
    return [s for s in (p.strip() for p in _SENT_SPLIT.split(str(body or "").strip())) if s]


def words(text: str) -> set[str]:
    """The content words, negations out (`cooling.tokens` plus `_NEG`)."""
    return {w for w in _WORD.findall(str(text or "").lower())
            if len(w) >= 3 and w not in STOP and w not in _NEG}


def negated(text: str) -> bool:
    raw = _WORD.findall(str(text or "").lower())
    return any(w in _NEG - {"any", "more", "longer"} or w.endswith("n't") for w in raw) \
        or "any more" in str(text).lower() or "no longer" in str(text).lower()


def overlap(a: str, b: str) -> float:
    return containment(words(a), words(b))


def near_duplicate(a: str, b: str) -> bool:
    return overlap(a, b) >= NEAR and negated(a) == negated(b)


def contradicts(a: str, b: str) -> bool:
    return overlap(a, b) >= NEAR and negated(a) != negated(b)


def first_person(text: str) -> bool:
    return bool(_FIRST_PERSON.match(str(text or "").strip()))


def about_self(text: str) -> bool:
    """(2) loom's pattern is ABOUT THE ROBOT: first person, and it does not
    turn on someone else (no he, his, she, they). Pure."""
    t = str(text or "").strip()
    return first_person(t) and not _THIRD.search(t)


def style_fault(sentence: str) -> str:
    """The file's own style: plain first person, no dash, no saying. "" when
    it fits."""
    low = sentence.lower()
    if any(d in sentence for d in _DASHES):
        return "it carries a dash"
    if any(s in low for s in _SAYINGS):
        return "it is a saying"
    if not first_person(sentence):
        return "it is not in the first person"
    return ""


def section_for(sentence: str) -> str:
    """Which section an observation belongs in, by its words. Pure."""
    low = f" {sentence.lower()} "
    if any(f" {w}" in low for w in ("talk", "say", "said", "speak", "word", "voice",
                                    "pun", "tease", "joke", "ask", "tell", "reply")):
        return "voice"
    if any(f" {w}" in low for w in ("care", "like", "love", "want", "enjoy", "drawn",
                                    "matter", "miss", "uneasy", "save")):
        return "care"
    if any(f" {w}" in low for w in ("learn", "know", "can", "find", "found", "notice",
                                    "realis", "realiz", "keep track")):
        return "learned"
    return "become"


# ---------------------------------------------------------------- the text


def section_spans(text: str) -> dict[str, tuple[int, int]]:
    """Each section's BODY as `(start, end)` offsets in `text`, inside the
    authored markers. A section whose heading is missing is absent. Pure."""
    a0, a1 = text.find(AUTHORED[0]), text.find(AUTHORED[1])
    if a0 < 0 or a1 < a0:
        return {}
    out: dict[str, tuple[int, int]] = {}
    for key, title in SECTIONS:
        head = f"### {title}\n"
        h = text.find(head, a0, a1)
        if h < 0:
            continue
        start = h + len(head)
        ends = [i for i in (text.find("\n\n### ", start, a1), text.find("\n" + AUTHORED[1], start))
                if i >= 0]
        end = min(ends) if ends else a1
        out[key] = (start, end)
    return out


def sections(text: str) -> dict[str, str]:
    return {k: text[s:e] for k, (s, e) in section_spans(text).items()}


def with_section(text: str, key: str, body: str) -> str:
    """`text` with one section's body replaced; every other byte as it was."""
    s, e = section_spans(text)[key]
    return text[:s] + body + text[e:]


def outside_reach(text: str) -> str:
    """Everything the robot may not touch: the title, his lines under it, the
    floor, the headings -- the text with the four bodies cut out."""
    spans = sorted(section_spans(text).values())
    out, last = [], 0
    for s, e in spans:
        out.append(text[last:s])
        last = e
    out.append(text[last:])
    return "\x00".join(out)


def floor_of(text: str) -> str | None:
    i, j = text.find(FLOOR[0]), text.find(FLOOR[1])
    return None if i < 0 or j < i else text[i:j + len(FLOOR[1])]


def outside_reach_unchanged(before: str, after: str) -> bool:
    """(6) True only when the title, his lines and the floor are byte for byte
    as they were. A text without its markers is never edited."""
    if floor_of(before) is None or len(section_spans(before)) != len(SECTIONS):
        return False
    return outside_reach(before) == outside_reach(after) and floor_of(before) == floor_of(after)


# ---------------------------------------------------------- facts and things


def _labels(store: StoreLike) -> list[tuple[str, str]]:
    try:
        rows = store.query("entities", where={"kind": ["person", "object", "place"]})
    except Exception:  # noqa: BLE001 - a read must never kill a pass
        log.warning("selfhood: entities could not be read", exc_info=True)
        return []
    return [(str(r.get("kind") or ""), str(r.get("label") or "").strip()) for r in rows
            if str(r.get("label") or "").strip()]


def _facts(store: StoreLike) -> list[str]:
    try:
        rows = store.query("state", where={"key": {"like": "fact.%"}})
    except Exception:  # noqa: BLE001
        log.warning("selfhood: facts could not be read", exc_info=True)
        return []
    out = []
    for r in rows:
        payload = r.get("json")
        if isinstance(payload, Mapping) and payload.get("fact"):
            out.append(str(payload.get("fact")))
    return out


def names_a_thing(store: StoreLike, sentence: str) -> str:
    """(1) HIS RULE IN CODE: "" when the sentence names no fact and no thing,
    else why. Checked against the entity store (a person other than him, an
    object, a place, by its label) and the fact store (a sentence that carries
    most of a fact's words states the fact)."""
    low = f" {str(sentence).lower()} "
    for kind, label in _labels(store):
        name = label.removeprefix("id:").strip()
        if len(name) < 3 or name.lower() == HIS_NAME.lower():
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(name.lower())}(?![a-z0-9])", low):
            return f"it names a {kind or 'thing'} ({name})"
    mine = words(sentence)
    for fact in _facts(store):
        theirs = words(fact)
        if len(theirs & mine) >= 2 and containment(theirs, mine) >= NEAR:
            return "it states a fact"
    return ""


# ---------------------------------------------------------------- evidence

#: (3) THE LEDGER SOURCES THAT ARE WHAT IT DID OR FELT. Not `route` (the
#: inner life's own pass rows), not the reflective faculties, not `becoming`
#: (this module's own rows among them), not `memory` except a lived beat or a
#: moment marked outside the inner life.
LIVED_LEDGER_SOURCES = frozenset({"mood", "social", "soma", "taste", "rituals", "intent"})
#: BRIEF 789: the inner life's own hidden session (`deliver.PROPOSER_SESSION`,
#: held equal by test: `mind` does not import `brain`). A turn or a tool call
#: of a run on it is a thought, never lived evidence; most of its rows carry
#: no `source` at all (live 12-04: 654 of 672 passes), so `source` alone
#: let a pass's own tool calls count as acts.
THINKING_SESSION = "reachy-iv"
#: BRIEF 789: the most rows one written range (`turns 47980-47985`) names. A
#: longer span is its two ends, so a typo cannot cite a thousand rows.
RANGE_MAX = 12
#: BRIEF 789: THE SHAPES THE WRITERS ACTUALLY HAND OVER. Live 12-04: the
#: inner life writes `turn 47985` (his turn, the robot's reply in its run),
#: `turns 48040-48046` (plural, a range: the old `turn|t` alternation matched
#: neither and the line rested on nothing), loom hands its beat ids (`t51309`,
#: `m8212127`, `l9`), and the canonical `turns:12` / `ledger:88` shape this
#: module writes (`table:id`) parsed to nothing (`turns` is not `turn`).
_REF = re.compile(
    r"\b(turns|turn|tool_calls|tools|tool|ledgers|ledger|t|m|l)\s*[#:]?\s*(\d+)\b"
    r"((?:\s*(?:[-\u2013\u2014]|,|&|\band\b|\bto\b)\s*\d+\b)*)", re.I)
_TAIL = re.compile(r"\s*([-\u2013\u2014]|,|&|and|to)\s*(\d+)", re.I)
_TABLE = {"turn": "turns", "turns": "turns", "t": "turns", "tool": "tool_calls",
          "tools": "tool_calls", "tool_calls": "tool_calls", "ledger": "ledger",
          "ledgers": "ledger", "m": "ledger", "l": "ledger"}
#: Kinds whose number may be followed by a LIST (`turns 3, 5 and 9`); a
#: singular kind takes only a range, so `t44928, 3 times` is one ref.
_PLURAL = frozenset({"turns", "tools", "tool_calls", "ledgers"})


def _span(start: int, end_text: str) -> list[int]:
    """`48040-48046` or the short form `48040-46`, at most `RANGE_MAX` rows
    (a longer span is its two ends)."""
    end = int(end_text)
    if end < start and len(end_text) < len(str(start)):
        end = int(str(start)[: len(str(start)) - len(end_text)] + end_text)
    if end < start:
        return [start, end]
    if end - start + 1 > RANGE_MAX:
        return [start, end]
    return list(range(start, end + 1))


def parse_refs(text: str) -> list[str]:
    """`turn 12, tool 4, ledger 88`, `turns 40-46`, `turns 3, 5 and 9`, a
    loom beat id (`t12`, `m88`, `l9`) or a `table:id` ref, as `table:id`
    refs. Pure."""
    out: list[str] = []
    for m in _REF.finditer(str(text or "")):
        kind = m.group(1).lower()
        table = _TABLE[kind]
        nums = [int(m.group(2))]
        last = nums[0]
        for sep, num in _TAIL.findall(m.group(3) or ""):
            if sep in "-\u2013\u2014" or sep.lower() == "to":
                nums.extend(_span(last, num)[1:])
            elif kind in _PLURAL:
                nums.append(int(num))
            else:
                break
            last = nums[-1]
        for n in nums:
            ref = f"{table}:{n}"
            if ref not in out:
                out.append(ref)
    return out


def _one(store: StoreLike, table: str, rid: int) -> dict[str, Any] | None:
    try:
        rows = store.query(table, where={"id": rid}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    return dict(rows[0]) if rows else None


def _thinking(row: Mapping[str, Any]) -> bool:
    return (str(row.get("source") or "") == "inner_life"
            or str(row.get("session_id") or "") == THINKING_SESSION)


def _thinking_run(store: StoreLike, run_id: Any) -> bool:
    if not run_id:
        return False
    try:
        rows = store.query("turns", where={"run_id": str(run_id)}, limit=1)
    except Exception:  # noqa: BLE001
        return False
    return bool(rows) and _thinking(rows[0])


def _reply(store: StoreLike, row: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 789: the robot's own reply to his turn `row`: the assistant row
    of its run (`residents.reply_to`'s join). None without one."""
    run = str(row.get("run_id") or "")
    if not run:
        return None
    try:
        rows = store.query("turns", where={"run_id": run, "role": "assistant"},
                           order="id", limit=1)
    except Exception:  # noqa: BLE001
        return None
    return dict(rows[0]) if rows else None


def resolve(store: StoreLike, ref: str, *, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """One ref as LIVED EVIDENCE, or None. A reply said aloud; a tool called
    outside a thinking pass; a lived ledger row. Never a thought.

    BRIEF 789: A REF TO HIS TURN IS THE REPLY THE ROBOT SAID TO IT. The inner
    life cites `turn 47985` (his "Tell me all the things you're curious
    about" -> "I listed them") and loom cites the beat `t51309` it was shown
    with the reply beside it; what the robot did there is its reply, in his
    turn's run. The evidence is that reply row, by its own id and day, so
    citing both the turn and the reply counts once."""
    table, _, num = str(ref).partition(":")
    try:
        rid = int(num)
    except ValueError:
        return None
    row = _one(store, table, rid) if table in ("turns", "tool_calls", "ledger") else None
    if row is None:
        return None
    kind = ""
    if table == "turns":
        if row.get("role") == "user":
            row = _reply(store, row)
            if row is None:
                return None
            ref = f"turns:{row.get('id')}"
        if (row.get("role") == "assistant" and row.get("speech_outcome") == "spoken"
                and not _thinking(row)):
            kind = "spoken"
    elif table == "tool_calls":
        if not _thinking_run(store, row.get("run_id")):
            kind = "act"
    else:
        source = str(row.get("source") or "")
        payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        if source in LIVED_LEDGER_SOURCES:
            kind = source
        elif source == "memory" and payload.get("event") == "lived_beat":
            kind = "lived"
        elif (source == "memory" and payload.get("event") == "mark_moment"
              and str(payload.get("source") or "") not in INNER_LIFE_OWN_SOURCES):
            kind = "moment"
    if not kind:
        return None
    ts = epoch(row.get("ts"))
    if ts is None:
        return None
    return {"ref": ref, "kind": kind, "day": local_date(ts, tz), "ts": round(ts, 3)}


# --------------------------------------------------------------- strength


def strength(obs: Mapping[str, Any], now: float) -> float:
    """(3) Its strength now: halved per `HALF_LIFE_S` since last moved."""
    s = as_float(obs.get("strength"))
    dt = max(0.0, now - as_float(obs.get("strength_at"), now))
    return s * 0.5 ** (dt / HALF_LIFE_S)


def _days(obs: Mapping[str, Any]) -> set[str]:
    return {str(e.get("day")) for e in obs.get("evidence") or () if e.get("day")}


def add_evidence(obs: dict[str, Any], items: Iterable[Mapping[str, Any]], *, now: float) -> int:
    """Each NEW DAY closes `DAY_GAIN` of the distance to 1. Returns the new
    days counted. A ref already held adds nothing."""
    s = strength(obs, now)
    held = {str(e.get("ref")) for e in obs.get("evidence") or ()}
    days = _days(obs)
    evidence = list(obs.get("evidence") or ())
    new_days = 0
    for item in sorted(items, key=lambda i: str(i.get("day"))):
        if str(item.get("ref")) in held:
            continue
        held.add(str(item.get("ref")))
        evidence.append(dict(item))
        if item.get("day") and item["day"] not in days:
            days.add(item["day"])
            s = s + DAY_GAIN * (1.0 - s)
            new_days += 1
    obs["evidence"] = evidence
    obs["strength"] = round(s, 6)
    obs["strength_at"] = round(now, 3)
    return new_days


def _history(obs: dict[str, Any], event: str, now: float, **extra: Any) -> None:
    obs.setdefault("history", []).append(
        {"at": iso(now), "event": event, "strength": round(strength(obs, now), 4), **extra})


# ----------------------------------------------------------- the ledger rows


def observations(store: StoreLike) -> dict[str, dict[str, Any]]:
    try:
        rows = store.query("state", where={"key": {"like": f"{OBS_PREFIX}%"}}, order="key")
    except Exception:  # noqa: BLE001
        log.warning("selfhood: observations could not be read", exc_info=True)
        return {}
    return {str(r["key"]).removeprefix(OBS_PREFIX): dict(r["json"]) for r in rows
            if isinstance(r.get("json"), Mapping)}


def _save_obs(store: StoreLike, obs: Mapping[str, Any]) -> bool:
    return write_state(store, OBS_PREFIX + str(obs["id"]), obs, writer=WRITER)


def _ledger(store: StoreLike, event: str, payload: Mapping[str, Any]) -> None:
    append_ledger(store, LEDGER_SOURCE, {"event": event, "family": "self", **payload},
                  writer=WRITER)


#: BRIEF 789 (2): the raw ref text kept on a `self.offered` row, at most this.
RAW_REFS_MAX = 300


def _refs_record(raw: str | None, refs: Sequence[str],
                 got: Mapping[str, Mapping[str, Any] | None]) -> dict[str, Any]:
    """BRIEF 789 (2): what an offer was handed and what became of each ref.
    A raw text that parsed to no ref at all is one unresolved ref (`""`)."""
    text = " ".join(str(raw if raw is not None else ", ".join(refs)).split())[:RAW_REFS_MAX]
    resolved = [r for r, e in got.items() if e is not None]
    unresolved = [r for r, e in got.items() if e is None]
    if text and not got:
        unresolved = [""]
    return {"refs_raw": text, "refs": list(got), "resolved": resolved,
            "unresolved": unresolved}


def ref_counts(store: StoreLike) -> dict[str, int]:
    """BRIEF 789 (2): over every `self.offered` row, the refs OFFERED, those
    that RESOLVED to a lived row and those that did NOT; `unrecorded` is the
    offers written before 789, which kept no refs. Never raises."""
    out = {"offers": 0, "offered": 0, "resolved": 0, "unresolved": 0, "unrecorded": 0}
    try:
        rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": EVENT_OFFERED})
    except Exception:  # noqa: BLE001
        log.warning("selfhood: the offered rows could not be read", exc_info=True)
        return out
    for row in rows:
        body = row.get("json")
        if not isinstance(body, Mapping) or body.get("event") != EVENT_OFFERED:
            continue
        out["offers"] += 1
        if "resolved" not in body:
            out["unrecorded"] += 1
            continue
        good, bad = len(body.get("resolved") or ()), len(body.get("unresolved") or ())
        out["resolved"] += good
        out["unresolved"] += bad
        out["offered"] += good + bad
    return out


def offer(store: StoreLike, sentence: str, *, origin: str, now: float,
          rests_on: str | None, rests_ref: str = "",
          refs: Sequence[str] = (), section: str | None = None,
          tz: str = DEFAULT_TZ, raw: str | None = None) -> dict[str, Any]:
    """(2) One noticing, from any of the four doors. Returns what became of it.

    BRIEF 957: `rests_on` (with `rests_ref`) is REQUIRED, the closed field of
    what it rests on (`own_word.RESTS`), judged before anything is kept (his
    own view is his word and is not judged).

    BRIEF 789 (2): `raw` is the ref text the writer was given (a SELF line's
    rows after the bar, loom's beat ids, a taste's receipts), kept on the
    `self.offered` row with the refs that resolved and those that did not
    (`_refs_record`), so a ref nothing can resolve is seen as such.

    Refused when it is not one first-person sentence or names a fact or a
    thing. A near-duplicate of an observation already held strengthens THAT
    one with these rows; otherwise a new row. A contradiction is linked both
    ways and held beside. Never raises.
    """
    text = " ".join(str(sentence or "").split())
    parts = split_sentences(text)
    text = parts[0] if parts else ""
    his = origin == ORIGIN_HIS
    if not text:
        return {"outcome": "refused", "why": "empty"}
    if not his and not first_person(text):
        _ledger(store, EVENT_REFUSED, {"origin": origin, "why": "not first person"})
        return {"outcome": "refused", "why": "not first person"}
    rested: dict[str, str] = {}
    if not his:
        why = names_a_thing(store, text)
        if why:
            _ledger(store, EVENT_REFUSED, {"origin": origin, "why": why})
            return {"outcome": "refused", "why": why}
        #: BRIEF 957: WHAT THE NOTICING RESTS ON, a closed field judged by
        #: code (`own_word.gate`): its own words alone, no field, or a ref
        #: that does not hold are refused; a guess is kept MARKED and never
        #: stands (`standing`). The refs above stay its evidence (789's
        #: days); the field is whether it may be kept at all.
        from . import own_word

        verdict = own_word.gate(store, site=f"selfhood.{origin}", text=text,
                                rests_on=rests_on, ref=rests_ref, now=now)
        if verdict["outcome"] == own_word.REFUSED:
            _ledger(store, EVENT_REFUSED, {"origin": origin, "why": verdict["why"]})
            return {"outcome": "refused", "why": verdict["why"]}
        rested = own_word.row_fields(verdict)
    got = {r: resolve(store, r, tz=tz) for r in dict.fromkeys(str(r) for r in refs)}
    items = [e for e in got.values() if e is not None]
    record = _refs_record(raw, refs, got)
    if his:
        #: HIS VIEW is his word, one piece of evidence and never the robot's
        #: own: the turn is held as the row's ground, of its own kind.
        items = [{"ref": r, "kind": "his_word", "day": local_date(now, tz), "ts": round(now, 3)}
                 for r in refs]
        record = _refs_record(raw, refs, {r: {"ref": r} for r in refs})
    every = observations(store)
    same = None
    guess = _guess(rested)
    for oid, obs in every.items():
        #: BRIEF 957: a guess joins only a guess; it never strengthens a
        #: noticing kept on what happened.
        if bool(obs.get("his_view")) == his and _guess(obs) == guess \
                and near_duplicate(text, str(obs.get("sentence"))):
            same = oid
            break
    if same is not None:
        obs = every[same]
        added = add_evidence(obs, items, now=now)
        _history(obs, "noticed again", now, origin=origin, text=text, days=added)
        _save_obs(store, obs)
        _ledger(store, EVENT_OFFERED, {"origin": origin, "obs": same, "joined": True,
                                       "days": added, **record})
        return {"outcome": "strengthened", "obs": same, "days": added}
    oid = f"{origin[:4]}-{int(now * 1000):x}-{sentence_id(text)[:6]}"
    obs = {"id": oid, "sentence": text, "section": section or section_for(text),
           "origin": origin, "his_view": his, "evidence": [], "strength": 0.0,
           "strength_at": round(now, 3), "created": iso(now), "contradicts": [],
           "history": [], **rested}
    added = add_evidence(obs, items, now=now)
    for other_id, other in every.items():
        if other.get("his_view") or his:
            continue
        if contradicts(text, str(other.get("sentence"))):
            obs["contradicts"].append(other_id)
            other.setdefault("contradicts", [])
            if oid not in other["contradicts"]:
                other["contradicts"].append(oid)
                _save_obs(store, other)
    #: HIS VIEW COUNTS AS ONE PIECE OF EVIDENCE for a noticing it supports.
    for other_id, other in every.items():
        if not other.get("his_view") or his:
            continue
        if words(str(other.get("sentence"))) & words(text) - {HIS_NAME.lower(), "says"}:
            add_evidence(obs, [{"ref": f"his:{other_id}", "kind": "his_view",
                                "day": str((other.get("evidence") or [{}])[0].get("day") or
                                           local_date(now, tz)), "ts": round(now, 3)}], now=now)
    _history(obs, "noticed", now, origin=origin, days=added)
    _save_obs(store, obs)
    _ledger(store, EVENT_OFFERED, {"origin": origin, "obs": oid, "joined": False,
                                   "days": added, **record})
    return {"outcome": "new", "obs": oid, "days": added}


def _guess(obs: Mapping[str, Any]) -> bool:
    """BRIEF 957: is this noticing (or its field) kept as a guess? Pure."""
    from .own_word import is_guess

    return is_guess(obs)


def standing(every: Mapping[str, Mapping[str, Any]], now: float) -> dict[str, float]:
    """(3) What stands: at `STAND` or over, not his view, and of a
    contradicting pair the stronger only. BRIEF 957: a guess never stands:
    it is character, not a record, and never reaches the soul."""
    out = {oid: strength(o, now) for oid, o in every.items()
           if not o.get("his_view") and not _guess(o) and strength(o, now) >= STAND}
    for oid in list(out):
        for other in every[oid].get("contradicts") or ():
            if other in out and oid in out and out[other] > out[oid]:
                del out[oid]
                break
    return out


# ------------------------------------------------------------------- seeds


def seed_observations(text: str, *, now: float) -> list[dict[str, Any]]:
    """(5) Every sentence of the present text, as an observation of origin
    `seed` at `SEED_STRENGTH`. Pure: the DONE's list is this."""
    out = []
    for key, body in sections(text).items():
        for sentence in split_sentences(body):
            out.append({"id": f"seed-{key}-{sentence_id(sentence)[:8]}", "sentence": sentence,
                        "section": key, "origin": ORIGIN_SEED, "his_view": False,
                        "evidence": [], "strength": SEED_STRENGTH,
                        "strength_at": round(now, 3), "created": iso(now),
                        "contradicts": [],
                        "history": [{"at": iso(now), "event": "seeded",
                                     "strength": SEED_STRENGTH}]})
    return out


def _version(store: StoreLike, soul: dict[str, Any], text: str, *, by: str, now: float,
             change: Mapping[str, Any] | None = None) -> int:
    n = int(soul.get("version") or 0) + 1
    write_state(store, f"{VERSION_PREFIX}{n}", {
        "n": n, "text": text, "sha": sha(text), "at": iso(now), "by": by,
        "owners": dict(soul.get("owners") or {}), "change": dict(change or {})},
        writer=WRITER)
    soul["version"] = n
    return n


def seed(store: StoreLike, text: str, *, now: float) -> dict[str, Any]:
    """(5) At boot, once: the soul's text, its owners and its budget, and every
    sentence as a seed. A text without the four sections is not seeded (the
    robot would have nothing it may edit). Already seeded: a text that moved
    on disk since is HIS hand (`note_hand_edit`)."""
    soul = read_state(store, SOUL_STATE)
    if soul:
        if soul.get("sha") != sha(text):
            return note_hand_edit(store, text, now=now, by="file")
        return {"seeded": False, "why": "already seeded"}
    if len(section_spans(text)) != len(SECTIONS) or floor_of(text) is None:
        return {"seeded": False, "why": "the text has not the four sections and the floor"}
    from .becoming import approx_tokens

    seeds = seed_observations(text, now=now)
    for obs in seeds:
        _save_obs(store, obs)
    soul = {"text": text, "sha": sha(text), "seeded_at": iso(now),
            "owners": {sentence_id(o["sentence"]): {"owner": OWNER_SEED, "obs": o["id"]}
                       for o in seeds},
            #: (4) THE BUDGET THE PREFIX ALREADY GIVES IT: each section's
            #: tokens as seeded. The soul does not grow past what it spends
            #: today; when a section is full the weakest sentence gives way.
            "budget": {k: approx_tokens(b) for k, b in sections(text).items()},
            "frozen": False, "proposals": [], "ryan_approved": 0, "next_proposal": 1,
            #: His views are read from the landing on, not mined back through
            #: every turn he ever said: what he says of it NOW is his view.
            "his_cursor": _last_turn_id(store)}
    _version(store, soul, text, by="seed", now=now)
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    return {"seeded": True, "observations": len(seeds)}


def _last_turn_id(store: StoreLike) -> int | None:
    try:
        rows = store.query("turns", order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        return None
    return int(rows[0]["id"]) if rows else None


def note_hand_edit(store: StoreLike, text: str, *, now: float, by: str = "ryan",
                   owners: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """(6) HIS HAND: the console's PUT (or a file that moved under the brain,
    or a restore). Every section sentence that is new is HIS, marked so;
    open proposals built on the old text go stale. Never refused: it is his
    file, frozen or not."""
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"noted": False, "why": "not seeded"}
    soul = dict(soul)
    old_owners = dict(soul.get("owners") or {})
    if owners is not None:
        new_owners = dict(owners)
    else:
        new_owners = {}
        for _key, body in sections(text).items():
            for sentence in split_sentences(body):
                sid = sentence_id(sentence)
                new_owners[sid] = old_owners.get(sid) or {"owner": OWNER_RYAN, "obs": None}
    soul["owners"] = new_owners
    soul["text"], soul["sha"] = text, sha(text)
    stale = 0
    for p in soul.get("proposals") or ():
        if p.get("status") in (PENDING, APPROVED):
            p["status"], p["why"] = STALE, "the text was edited by hand"
            stale += 1
    soul["proposals"] = [p for p in soul.get("proposals") or () if p.get("status") != STALE]
    _version(store, soul, text, by=by, now=now)
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    _ledger(store, EVENT_HAND, {"by": by, "sha8": soul["sha"][:8], "stale": stale})
    return {"noted": True, "stale": stale, "version": soul["version"]}


def set_room(store: StoreLike, tokens: int) -> bool:
    """(4) THE BUDGET THE PREFIX ALREADY GIVES IT, as the brain measured it at
    its last seal: the padding the identity files are sealed with, which the
    soul may grow into without costing the prefix a block. Never frozen out:
    it is a reading, not a write to the soul."""
    soul = read_state(store, SOUL_STATE)
    if not soul or int(soul.get("room") or 0) == max(0, int(tokens)):
        return False
    return write_state(store, SOUL_STATE, dict(soul, room=max(0, int(tokens))), writer=WRITER)


def section_budget(soul: Mapping[str, Any], key: str) -> int:
    """A section's share: its tokens as seeded, and its seeded share of the
    seal's padding (`set_room`). When it is full the weakest gives way."""
    seeded = {k: int(v or 0) for k, v in (soul.get("budget") or {}).items()}
    total = sum(seeded.values()) or 1
    return seeded.get(key, 0) + int(int(soul.get("room") or 0) * seeded.get(key, 0) / total)


# ----------------------------------------------------------------- changes


def soul_sentences(soul: Mapping[str, Any]) -> list[dict[str, Any]]:
    owners = soul.get("owners") or {}
    out = []
    for key, body in sections(str(soul.get("text") or "")).items():
        for sentence in split_sentences(body):
            o = owners.get(sentence_id(sentence)) or {"owner": OWNER_RYAN, "obs": None}
            out.append({"section": key, "sentence": sentence, "owner": o.get("owner"),
                        "obs": o.get("obs")})
    return out


def _declined_since(obs: Mapping[str, Any]) -> bool:
    """A change he declined is not offered again until new rows come in."""
    for h in reversed(obs.get("history") or ()):
        if h.get("event") == "declined":
            return True
        if h.get("event") in ("noticed", "noticed again") and h.get("days"):
            return False
    return False


def changes(soul: Mapping[str, Any], every: Mapping[str, Mapping[str, Any]],
            now: float) -> list[dict[str, Any]]:
    """(3)/(4) What the text owes the standing set, strongest first. Pure.

    A replace where a contradicting observation that has ITSELF STOOD beats
    the one a sentence stands on; a drop where the robot's OWN sentence's
    observation no longer stands; an add for a standing observation not in
    the text (with the weakest sentence of its section giving way when the
    section is full). His sentences are never touched: an observation
    against one is held beside it.

    PLANNING'S RULING ON 686: FADING ALONE NEVER REMOVES A SEED. A seed's
    strength may fall, and the console shows it, but the sentence stays; a
    seed leaves only by a standing contradiction's replace. A change that
    removes or replaces a seeded sentence carries `seed` (`touches_seed`),
    and is held for his approval for good (`propose`)."""
    from .becoming import approx_tokens

    stand = standing(every, now)
    present = soul_sentences(soul)
    in_text = {p["obs"] for p in present if p["obs"]}
    his = [p for p in present if p["owner"] == OWNER_RYAN]
    out: list[dict[str, Any]] = []
    used: set[str] = set()
    for p in present:
        if p["owner"] == OWNER_RYAN or not p["obs"] or p["obs"] not in every:
            continue
        obs = every[p["obs"]]
        if p["obs"] in stand:
            continue
        rival = [o for o in obs.get("contradicts") or () if o in stand and o not in in_text]
        rival = [o for o in rival if not _declined_since(every[o])]
        if rival:
            best = max(rival, key=lambda o: stand[o])
            used.add(best)
            out.append({"kind": "replace", "section": p["section"], "old": p["sentence"],
                        "old_obs": p["obs"], "obs": best, "sentence": every[best]["sentence"],
                        "weight": stand[best], "seed": p["owner"] == OWNER_SEED})
        elif p["owner"] != OWNER_SEED and not _declined_since(obs):
            out.append({"kind": "drop", "section": p["section"], "old": p["sentence"],
                        "old_obs": p["obs"], "obs": p["obs"], "sentence": "",
                        "weight": 1.0 - strength(obs, now)})
    bodies = sections(str(soul.get("text") or ""))
    for oid, s in sorted(stand.items(), key=lambda kv: -kv[1]):
        if oid in in_text or oid in used or _declined_since(every[oid]):
            continue
        obs = every[oid]
        if any(contradicts(obs["sentence"], h["sentence"]) for h in his):
            continue  # held beside his sentence, shown to him; never in place of it
        if any(p["obs"] and oid in (every.get(p["obs"], {}).get("contradicts") or ())
               for p in present):
            continue  # a contradiction of a sentence in the text is a replace or nothing
        key = obs.get("section") if obs.get("section") in bodies else section_for(obs["sentence"])
        change = {"kind": "add", "section": key, "old": "", "old_obs": None, "obs": oid,
                  "sentence": obs["sentence"], "weight": s}
        need = approx_tokens(bodies.get(key, "")) + approx_tokens(obs["sentence"])
        if need > max(section_budget(soul, key), approx_tokens(bodies.get(key, ""))):
            weak = [p for p in present if p["section"] == key and p["owner"] != OWNER_RYAN
                    and p["obs"] in every]
            weak.sort(key=lambda p: strength(every[p["obs"]], now))
            if not weak or strength(every[weak[0]["obs"]], now) >= s:
                continue
            change["gives_way"] = weak[0]["sentence"]
            change["gives_way_obs"] = weak[0]["obs"]
            change["seed"] = weak[0]["owner"] == OWNER_SEED
        out.append(change)
    order = {"replace": 0, "drop": 1, "add": 2}
    out.sort(key=lambda c: (order[c["kind"]], -c["weight"]))
    return out


# --------------------------------------------------------------- the edit

#: BRIEF 806: THE MODEL WRITES ONE SENTENCE AND CODE MAKES THE CHANGE. The
#: first live night (2026-12-05) asked for the whole section back and proved by
#: comparison that the rest was left alone; all three `add`s were discarded
#: twice, the model having changed or dropped a neighbour each time. Now an
#: `add` goes at the section's end (the sentence that gives way taken out in
#: code), a `replace` in the old sentence's place, and a `drop` calls no model:
#: every untouched sentence is the file's own bytes, wrapping and markup kept.
SYSTEM = (
    "You keep the robot's own account of who it is, written in its own words. "
    "You are shown one section of it and one change to make. Write ONLY the one "
    "new sentence the change asks for; do not return the section. Write it the way "
    "the rest is written: short, plain, in the first person, with no dashes and no "
    "sayings. Never name a fact about anyone, a thing or a memory. Return bare JSON."
)
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"sentence": {"type": "string"}},
    "required": ["sentence"],
}


def sentence_spans(body: str) -> list[tuple[int, int]]:
    """Each sentence's `(start, end)` in `body`, on its own bytes: the spans
    `split_sentences` reads. Pure."""
    text = str(body or "")
    out, pos = [], 0
    for m in [*_SENT_SPLIT.finditer(text), None]:
        stop = m.start() if m else len(text)
        seg = text[pos:stop]
        lead = len(seg) - len(seg.lstrip())
        if seg.strip():
            out.append((pos + lead, pos + lead + len(seg.strip())))
        if m:
            pos = m.end()
    return out


def _find(body: str, sentence: str) -> tuple[int, int, int] | None:
    spans = sentence_spans(body)
    for i, (s, e) in enumerate(spans):
        if body[s:e] == sentence:
            return i, s, e
    return None


def without_sentence(body: str, sentence: str) -> str | None:
    """`body` with one sentence and the space that joined it taken out; every
    other byte as it was. None when the sentence is not there."""
    hit = _find(body, sentence)
    if hit is None:
        return None
    i, s, e = hit
    spans = sentence_spans(body)
    if i + 1 < len(spans):
        return body[:s] + body[spans[i + 1][0]:]
    if i > 0:
        return body[:spans[i - 1][1]] + body[e:]
    return body[:s] + body[e:]


def made_change(body: str, change: Mapping[str, Any], sentence: str) -> str | None:
    """(4) The change, made by code on the section's own bytes. None when a
    sentence it names is not in the section."""
    kind = change.get("kind")
    if kind == "drop":
        return without_sentence(body, str(change.get("old") or ""))
    if kind == "replace":
        hit = _find(body, str(change.get("old") or ""))
        return None if hit is None else body[:hit[1]] + sentence + body[hit[2]:]
    if change.get("gives_way"):
        body = without_sentence(body, str(change["gives_way"]))
        if body is None:
            return None
    spans = sentence_spans(body)
    if not spans:
        return body + sentence
    end = spans[-1][1]
    return body[:end] + " " + sentence + body[end:]


def one_sentence(answer: Any, body: str) -> tuple[str, str]:
    """`(sentence, why)`: the model's answer as the one sentence it was asked
    for, or why it is not one."""
    text = " ".join(str(answer or "").split()).strip('"')
    if not text:
        return "", "it wrote no sentence"
    if text[-1] not in ".!?":
        text += "."
    parts = split_sentences(text)
    theirs = set(split_sentences(" ".join(str(body or "").split())))
    if len(parts) > 1 and sum(1 for s in parts if s in theirs) > 1:
        return "", "it returned the whole section, not one sentence"
    if len(parts) != 1:
        return "", f"it wrote {len(parts)} sentences and the change is one"
    return text, ""


def edit_messages(body: str, change: Mapping[str, Any], *, why: str = "") -> list[dict]:
    title = TITLES.get(str(change.get("section")), str(change.get("section")))
    if change.get("kind") == "replace":
        ask = (f'Write one sentence to take the place of this one: "{change["old"]}". '
               f'It says this, in your own words: "{change["sentence"]}"')
    else:
        ask = f'Write one sentence to add that says this, in your own words: "{change["sentence"]}"'
    user = (f"Section: {title}\nThe text now:\n{body}\n\nThe change: {ask}\n\n"
            'Return {"sentence": "..."} with that one sentence only.')
    if why:
        user += f"\n\nYour last answer was refused: {why}. Try once more."
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def check_edit(store: StoreLike, before: str, after: str, change: Mapping[str, Any],
               budget: int) -> str:
    """(4) "" when the reply may stand, else why. Every untouched sentence
    byte-identical and in order; exactly the new sentence the change asks
    for, resting on its observation; no named thing; the file's style; the
    section's budget."""
    from .becoming import approx_tokens

    old = split_sentences(before)
    new = split_sentences(after)
    removed = {s for s in (change.get("old"), change.get("gives_way")) if s}
    kept = [s for s in old if s not in removed]
    if [s for s in new if s in old] != kept:
        return "a sentence it was not asked to change was changed, moved or dropped"
    fresh = [s for s in new if s not in old]
    if change.get("kind") == "drop":
        if fresh:
            return "a drop wrote a new sentence"
    else:
        if len(fresh) != 1:
            return f"it wrote {len(fresh)} new sentences and the change is one"
        sentence = fresh[0]
        if overlap(sentence, str(change.get("sentence"))) < RESTS_ON:
            return "the new sentence does not say what the observation says"
        fault = style_fault(sentence)
        if fault:
            return f"the new sentence does not fit the file: {fault}"
        named = names_a_thing(store, sentence)
        if named:
            return f"the new sentence {named}"
    over = approx_tokens(after) > max(int(budget), approx_tokens(before))
    if over and change.get("kind") != "drop":
        return "the section is over its share of the soul's budget"
    return ""


def edit(store: StoreLike, ctx: Any, text: str, change: Mapping[str, Any],
         budget: int) -> tuple[str | None, list[str]]:
    """(4) One call for the one new sentence, and once more told why; code
    makes the change (`made_change`) and `check_edit` proves it. A `drop`
    calls no model. `(new full text, reasons)`; the text is None when both
    replies failed (the old text stands)."""
    from .becoming import call_json

    key = change["section"]
    before = sections(text)[key]

    def built(sentence: str) -> tuple[str | None, str]:
        after = made_change(before, change, sentence)
        if after is None:
            return None, "the sentence to change is not in the section"
        fault = check_edit(store, before, after, change, budget)
        if fault:
            return None, fault
        out = with_section(text, key, after)
        if not outside_reach_unchanged(text, out):
            return None, "it reached outside its section"
        return out, ""

    if change.get("kind") == "drop":
        out, fault = built("")
        return out, [fault] if fault else []
    reasons: list[str] = []
    for _attempt in (1, 2):
        payload, why = call_json(
            ctx, edit_messages(before, change, why=reasons[-1] if reasons else ""), SCHEMA,
            schema_name="soul_sentence", deadline_s=MODEL_TIMEOUT_S, max_tokens=MAX_TOKENS,
            consumer="soul.edit", about=f"{change['kind']} {key}", wait_held=True)
        if payload is None:
            reasons.append(why or "no answer")
            if why == "held" or (why or "").startswith("no gateway"):
                break
            continue
        sentence, fault = one_sentence(payload.get("sentence"), before)
        if not fault:
            out, fault = built(sentence)
            if out is not None:
                return out, reasons
        reasons.append(fault)
    return None, reasons


# ------------------------------------------------------------------ night


def _hold(soul: Mapping[str, Any]) -> bool:
    return int(soul.get("ryan_approved") or 0) < HOLD_FIRST


def stands_on(store: StoreLike, obs: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """What a sentence stands on, for his reading: the lived rows, each with
    its kind, its day and a few of its words."""
    out = []
    for e in (obs or {}).get("evidence") or ():
        table, _, num = str(e.get("ref")).partition(":")
        words_of = ""
        if table in ("turns", "ledger", "tool_calls") and num.isdigit():
            row = _one(store, table, int(num)) or {}
            payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
            words_of = str(row.get("text") or row.get("name") or payload.get("moment")
                           or payload.get("text") or payload.get("event") or "")[:160]
        out.append({**dict(e), "words": words_of})
    return out


def mine_his_views(store: StoreLike, soul: dict[str, Any], *, now: float,
                   tz: str = DEFAULT_TZ) -> int:
    """(2) "you're stubborn": his turns since the cursor, read for what he says
    the robot IS. Kept as his view. Returns how many."""
    cursor = soul.get("his_cursor")
    where: dict[str, Any] = {"role": "user", "source": list(HIS_SOURCES)}
    if cursor is not None:
        where["id"] = {">": int(cursor)}
    try:
        rows = store.query("turns", where=where, order="id", limit=2000)
    except Exception:  # noqa: BLE001
        return 0
    n = 0
    for row in rows:
        soul["his_cursor"] = int(row.get("id") or 0)
        if row.get("superseded_by"):
            continue
        for word in his_view_words(str(row.get("text") or "")):
            offer(store, f"{HIS_NAME} says I'm {word}.", origin=ORIGIN_HIS, now=now,
                  rests_on="he_said", rests_ref=f"turns:{row.get('id')}",
                  refs=[f"turns:{row.get('id')}"], tz=tz)
            n += 1
    return n


_YOU_ARE = re.compile(
    r"\byou(?:'re| are)\s+(?:(?:so|such|really|very|a bit|kind of|pretty|too|quite|"
    r"always|being|a|an)\s+)*([a-z]{4,20})\b(?=\s*(?:[.!?,]|$))", re.I)
#: Words after "you're" that say nothing about what it is like.
_NOT_A_VIEW = frozenset({"welcome", "right", "wrong", "here", "there", "back", "done",
                         "sure", "okay", "going", "doing", "getting", "trying", "talking",
                         "listening", "saying", "thinking", "awake", "asleep", "muted",
                         "online", "offline", "ready", "fine", "kidding", "joking"})


def his_view_words(text: str) -> list[str]:
    """What he says it is, from one turn of his. Pure."""
    return [m.lower() for m in _YOU_ARE.findall(text) if m.lower() not in _NOT_A_VIEW]


def receipt_refs(row: Mapping[str, Any]) -> list[str]:
    """BRIEF 789: a concept taste's receipts as refs. A receipt's `moment_id`
    is the TURN of the voiced verdict (`taste._verdicts_onto_taste`:
    `moment_id=j["turn_id"]`, the robot's spoken reply), never a ledger row:
    as `ledger:<id>` it named some other writer's row (live: 2954 is a
    `model_gateway` row, 12090 a `scheduler` one) and nothing resolved."""
    return [f"turns:{r.get('moment_id')}" for r in row.get("receipts") or ()
            if isinstance(r, Mapping) and str(r.get("moment_id") or "").isdigit()]


def offer_tastes(store: StoreLike, *, now: float) -> int:
    """(2) A concept taste that has stood (5.3: asserted, so recurred on
    several nights) offered as something it cares about, its receipts (its
    voiced verdicts) as the rows. A label that names a thing is refused by
    `offer` like any other."""
    from . import taste

    state = read_state(store, taste.STATE) or {}
    n = 0
    for key, row in (state.get("targets") or {}).items():
        if not str(key).startswith(taste.CONCEPT_PREFIX) or not isinstance(row, Mapping):
            continue
        charge = taste.gated(row)
        label = str(row.get("label") or key.removeprefix(taste.CONCEPT_PREFIX))
        if charge == 0.0 or not taste.has_content_word(label):
            continue
        sentence = f"I'm drawn to {label}." if charge > 0 else f"I'm uneasy in {label}."
        refs = receipt_refs(row)
        #: BRIEF 957: the field from the receipts it holds (`ground_of`): its
        #: voiced verdicts are its own replies, so a taste resting on them
        #: alone is kept as a guess and never stands.
        from .own_word import ground_of

        on, ref = ground_of(store, refs)
        got = offer(store, sentence, origin=ORIGIN_TASTE, now=now, refs=refs, section="care",
                    raw=" ".join(refs), rests_on=on, rests_ref=ref)
        n += got.get("outcome") in ("new", "strengthened")
    return n


def propose(store: StoreLike, ctx: Any, *, now: float) -> dict[str, Any]:
    """(4) The night's edit.

    UNDER THE FIRST-THREE HOLD: held proposals block the next, and at most
    `HOLD_FIRST` less his approvals are proposed, each held, chained.

    AFTER IT (planning's ruling): additions and changes to its own sentences
    are approved by itself and chained; a change that removes or replaces a
    SEEDED sentence is held for his approval FOR GOOD, built on the text of
    record and not chained, and its section waits for his reading (nothing
    else is proposed there while it is pending, so his reading never goes
    stale under him)."""
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"ok": True, "skipped": "not seeded"}
    soul = dict(soul)
    if soul.get("frozen"):
        return {"ok": True, "skipped": "frozen"}
    open_ = [p for p in soul.get("proposals") or () if p.get("status") in (PENDING, APPROVED)]
    first_three = _hold(soul)
    if first_three and any(p.get("status") == PENDING for p in open_):
        return {"ok": True, "skipped": "held for his reading", "held": len(open_)}
    if any(p.get("status") == APPROVED for p in open_):
        return {"ok": True, "skipped": "approved and waiting for the re-seal"}
    every = observations(store)
    todo = changes(soul, every, now)
    #: After the hold: what already waits for him is not proposed twice, and
    #: its section waits with it.
    waiting = {p.get("section") for p in open_ if p.get("status") == PENDING}
    asked = {o for p in open_ for o in (p.get("obs"), p.get("old_obs")) if o}
    todo = [c for c in todo if c["section"] not in waiting and c["obs"] not in asked
            and (c.get("old_obs") or "") not in asked]
    if not todo:
        return {"ok": True, "changes": 0}
    if first_three:
        todo = todo[:max(0, HOLD_FIRST - int(soul.get("ryan_approved") or 0))]
    text = str(soul["text"])
    base_open = list(soul.get("proposals") or ())
    proposals, discarded = [], 0
    for change in todo:
        if change["section"] in waiting:
            continue  # a seeded sentence's change is waiting for him here
        held = first_three or bool(change.get("seed"))
        new_text, reasons = edit(store, ctx, text, change, section_budget(soul, change["section"]))
        if new_text is None:
            discarded += 1
            _ledger(store, EVENT_DISCARDED, {"kind": change["kind"], "section": change["section"],
                                             "obs": change["obs"], "why": reasons})
            last = reasons[-1] if reasons else ""
            if last == "held" or last.startswith("no gateway"):
                break  # the engine is not ours tonight: the rest waits for the next
            continue
        n = int(soul.get("next_proposal") or 1)
        soul["next_proposal"] = n + 1
        before_body = sections(text)[change["section"]]
        after_body = sections(new_text)[change["section"]]
        fresh = [s for s in split_sentences(after_body) if s not in split_sentences(before_body)]
        proposal = {
            "n": n, "kind": change["kind"], "section": change["section"],
            "obs": change["obs"], "old_obs": change.get("old_obs"),
            "old": change.get("old") or "", "gives_way": change.get("gives_way") or "",
            "gives_way_obs": change.get("gives_way_obs"),
            "new": fresh[0] if fresh else "",
            "before": before_body, "after": after_body,
            "base_sha": sha(text), "after_text": new_text, "after_sha": sha(new_text),
            "stands_on": stands_on(store, every.get(change["obs"])),
            "strength": round(strength(every.get(change["obs"], {}), now), 4),
            "held": held, "status": PENDING if held else APPROVED,
            "held_why": ("the first three" if first_three else
                         "a seeded sentence" if held else ""),
            "decided_by": None if held else "self", "proposed_at": iso(now),
            "retries": len(reasons),
        }
        proposals.append(proposal)
        if first_three or not held:
            text = new_text  # chained: the next change is built on this one
        else:
            waiting.add(change["section"])
        #: Saved as it is made: a kill at the faculty's cap loses only the
        #: call in flight.
        soul["proposals"] = list(base_open) + proposals
        write_state(store, SOUL_STATE, soul, writer=WRITER)
        _ledger(store, EVENT_PROPOSED, {"n": n, "kind": change["kind"],
                                        "section": change["section"], "held": held,
                                        "obs": change["obs"]})
    soul["proposals"] = list(base_open) + proposals
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    return {"ok": True, "changes": len(todo), "proposed": len(proposals),
            "discarded": discarded, "held": first_three,
            "held_for_good": sum(1 for p in proposals if p["held_why"] == "a seeded sentence")}


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The faculty: his views and the tastes offered, then the night's edit.
    `frozen` stops it before anything is read."""
    from .becoming import ref_epoch

    now = ref_epoch(target_date, tz=tz)
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"ok": True, "skipped": "not seeded"}
    if soul.get("frozen"):
        return {"ok": True, "skipped": "frozen"}
    soul = dict(soul)
    views = mine_his_views(store, soul, now=now, tz=tz)
    #: The cursor is written before the edit reads the soul back.
    current = dict(read_state(store, SOUL_STATE) or soul)
    current["his_cursor"] = soul.get("his_cursor")
    write_state(store, SOUL_STATE, current, writer=WRITER)
    tastes = offer_tastes(store, now=now)
    out = propose(store, digest, now=now)
    return {**out, "his_views": views, "tastes": tastes}


# ------------------------------------------------------------- his reading


def decide(store: StoreLike, n: int, *, approve: bool, now: float,
           by: str = "ryan") -> dict[str, Any]:
    """THE STOP: his approval (or not) of a held proposal, in order. Only the
    first pending one may be decided; a decline makes the ones built on it
    (later, in its section) stale (they are proposed again against the real text) and holds that
    observation's change back until new rows come in."""
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"ok": False, "status": 404, "why": "not seeded"}
    soul = dict(soul)
    props = [dict(p) for p in soul.get("proposals") or ()]
    pending = [p for p in props if p.get("status") == PENDING]
    if not pending or int(pending[0].get("n") or 0) != int(n):
        return {"ok": False, "status": 409,
                "why": "only the first held proposal can be decided",
                "first": pending[0].get("n") if pending else None}
    target = pending[0]
    target["decided_by"], target["decided_at"] = by, iso(now)
    if approve:
        target["status"] = APPROVED
        soul["ryan_approved"] = int(soul.get("ryan_approved") or 0) + 1
    else:
        target["status"] = DECLINED
        obs = observations(store).get(str(target.get("obs")))
        if obs is not None:
            _history(obs, "declined", now, n=target["n"])
            _save_obs(store, obs)
        for p in props:
            if (p.get("status") == PENDING and int(p.get("n") or 0) > int(n)
                    and p.get("section") == target.get("section")):
                p["status"], p["why"] = STALE, "built on a declined proposal"
    for i, p in enumerate(props):
        if p.get("n") == target["n"]:
            props[i] = target
    soul["proposals"] = [p for p in props if p.get("status") in (PENDING, APPROVED)]
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    _ledger(store, EVENT_DECIDED, {"n": target["n"], "approved": approve, "by": by})
    return {"ok": True, "n": target["n"], "status": target["status"],
            "ryan_approved": soul.get("ryan_approved"), "hold": _hold(soul)}


def set_frozen(store: StoreLike, frozen: bool, *, now: float) -> dict[str, Any]:
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"ok": False, "why": "not seeded"}
    soul = dict(soul, frozen=bool(frozen))
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    _ledger(store, "soul.frozen", {"frozen": bool(frozen), "at": iso(now)})
    return {"ok": True, "frozen": bool(frozen)}


# ------------------------------------------------------------ the re-seal

ENTERED = "I think something about me has changed: "
LEFT = "I don't think this is true of me any more: "


def agenda_line(kind: str, sentence: str) -> str:
    """(7) What it may say of a sentence that entered or left."""
    return (ENTERED if kind == "entered" else LEFT) + sentence


def _mint(store: StoreLike, oid: str, line: str, *, now: float) -> None:
    """(7) ONE low-value item of origin `self`, through the one decider."""
    from . import agenda, cooling

    obs = observations(store).get(oid)
    if obs is None:
        return
    obs["said"] = line
    _save_obs(store, obs)
    try:
        #: The literal, so the origin census reads it (`agenda.SELF_ORIGIN`).
        item = agenda.Item(subject=line, origin="self",
                           best_moment=agenda.MOMENT_ATTENTIVE, why=agenda.SELF_ORIGIN,
                           store_key=OBS_PREFIX + oid, topic_key=cooling.topic_key(line))
        state = agenda.load(store, now=now)
        agenda.add(state, item, now=now)
        agenda.save(store, state)
    except Exception:  # noqa: BLE001 - a want lost is not a soul lost
        log.warning("selfhood: the self item could not be put on the agenda", exc_info=True)


def note(store: StoreLike, key: str) -> str:
    """The line an item of origin `self` is asked by (`residents.note_for_key`)."""
    obs = read_state(store, str(key))
    return str((obs or {}).get("said") or "")


def apply_approved(store: StoreLike, write: Callable[[str], Any], *, now: float
                   ) -> dict[str, Any]:
    """The brain's 04:00 re-seal: each approved proposal, in order, written by
    `write` (the console module's one writer, which keeps the copy before).
    Re-checked here: the base is the text of record, the title, his lines
    and the floor are unchanged, every sentence of his is still there.
    `frozen` writes nothing."""
    soul = read_state(store, SOUL_STATE)
    if not soul:
        return {"applied": 0, "why": "not seeded"}
    soul = dict(soul)
    if soul.get("frozen"):
        return {"applied": 0, "why": "frozen"}
    applied, stale = 0, 0
    props = [dict(p) for p in soul.get("proposals") or ()]
    for p in props:
        if p.get("status") != APPROVED:
            continue  # waiting for him; the ones after it stand on their own section
        text = str(soul.get("text") or "")
        key = str(p.get("section"))
        #: THE BASE IS THE SECTION: the change applies only to the section
        #: it was made on, as it was, so one waiting for him does not hold up
        #: another, and one whose section moved goes stale.
        same = sections(text).get(key) == p.get("before")
        after = with_section(text, key, str(p.get("after") or "")) if same else text
        his = [s["sentence"] for s in soul_sentences(soul) if s["owner"] == OWNER_RYAN]
        mine = {s for b in sections(after).values() for s in split_sentences(b)}
        if (not same or not outside_reach_unchanged(text, after)
                or any(s not in mine for s in his)):
            p["status"], p["why"] = STALE, "the text of record moved, or the edit reached his"
            stale += 1
            continue
        write(after)
        owners = dict(soul.get("owners") or {})
        for gone in (p.get("old"), p.get("gives_way")):
            if gone:
                owners.pop(sentence_id(gone), None)
        if p.get("new"):
            owners[sentence_id(p["new"])] = {"owner": OWNER_SELF, "obs": p.get("obs")}
        soul["owners"], soul["text"], soul["sha"] = owners, after, sha(after)
        p["status"], p["applied_at"] = APPLIED, iso(now)
        _version(store, soul, after, by="self", now=now, change={
            k: p.get(k) for k in ("n", "kind", "section", "old", "new", "gives_way", "obs",
                                  "old_obs", "before", "after", "stands_on", "decided_by")})
        every = observations(store)
        for oid, event in ((p.get("obs"), "entered" if p.get("new") else "left"),
                           (p.get("old_obs"), "replaced" if p.get("kind") == "replace" else None),
                           (p.get("gives_way_obs"), "gave way")):
            if oid and event and oid in every:
                _history(every[oid], event, now, n=p.get("n"))
                _save_obs(store, every[oid])
        if p.get("new"):
            _mint(store, str(p.get("obs")), agenda_line("entered", p["new"]), now=now)
        for gone, oid in ((p.get("old"), p.get("old_obs")),
                          (p.get("gives_way"), p.get("gives_way_obs"))):
            if gone and oid:
                _mint(store, str(oid), agenda_line("left", gone), now=now)
        _ledger(store, EVENT_APPLIED, {"n": p.get("n"), "kind": p.get("kind"),
                                       "section": p.get("section"), "version": soul["version"],
                                       "sha8": soul["sha"][:8]})
        applied += 1
    soul["proposals"] = [p for p in props if p.get("status") in (PENDING, APPROVED)]
    write_state(store, SOUL_STATE, soul, writer=WRITER)
    return {"applied": applied, "stale": stale, "sha": soul["sha"]}


def versions(store: StoreLike) -> list[dict[str, Any]]:
    try:
        rows = store.query("state", where={"key": {"like": f"{VERSION_PREFIX}%"}})
    except Exception:  # noqa: BLE001
        return []
    out = [dict(r["json"]) for r in rows if isinstance(r.get("json"), Mapping)]
    return sorted(out, key=lambda v: int(v.get("n") or 0))


def restore(store: StoreLike, n: int, write: Callable[[str], Any], *, now: float
            ) -> dict[str, Any]:
    """(6) Any version back, by his hand: written like his PUT, with the
    owners that version had."""
    for v in versions(store):
        if int(v.get("n") or 0) == int(n):
            write(str(v.get("text") or ""))
            return note_hand_edit(store, str(v.get("text") or ""), now=now,
                                  by=f"restore {n}", owners=v.get("owners") or {})
    return {"noted": False, "why": f"no version {n}"}


# ------------------------------------------------------------- the console


def describe(store: StoreLike, *, now: float) -> dict[str, Any]:
    """(8) Three depths: the soul as it reads; each sentence with whose it is
    and its strength; beneath each the observations and the lived rows, with
    the versions and their dates and the proposals held for him."""
    soul = read_state(store, SOUL_STATE) or {}
    every = observations(store)
    stand = standing(every, now)
    present = []
    for p in soul_sentences(soul) if soul else []:
        obs = every.get(p["obs"]) if p["obs"] else None
        beside = [o for o in (obs or {}).get("contradicts") or () if o in every]
        if p["owner"] == OWNER_RYAN:
            beside = [oid for oid, o in every.items() if not o.get("his_view")
                      and contradicts(o["sentence"], p["sentence"])]
        present.append({**p, "strength": round(strength(obs, now), 4) if obs else None,
                        "stands": bool(obs and p["obs"] in stand),
                        "observation": obs and {k: obs.get(k) for k in (
                            "id", "sentence", "origin", "created", "history")},
                        "stands_on": stands_on(store, obs),
                        "beside": [{"id": o, "sentence": every[o]["sentence"],
                                    "strength": round(strength(every[o], now), 4)}
                                   for o in beside]})
    from .own_word import marked

    #: BRIEF 957: a noticing kept as a guess reads as one.
    obs_out = sorted(({"id": oid, "sentence": marked(o.get("sentence")) if _guess(o)
                       else o.get("sentence"), "section": o.get("section"),
                       "guess": _guess(o),
                       "origin": o.get("origin"), "his_view": bool(o.get("his_view")),
                       "strength": round(strength(o, now), 4), "stands": oid in stand,
                       "days": sorted(_days(o)), "evidence": len(o.get("evidence") or ())}
                      for oid, o in every.items()), key=lambda o: -o["strength"])
    return {
        "seeded": bool(soul), "text": soul.get("text", ""), "sha": soul.get("sha", ""),
        "frozen": bool(soul.get("frozen")), "hold": _hold(soul) if soul else True,
        "hold_first": HOLD_FIRST, "ryan_approved": int(soul.get("ryan_approved") or 0),
        "stand": STAND, "half_life_d": HALF_LIFE_S / 86400.0,
        "refs": ref_counts(store),
        "sentences": present, "observations": obs_out,
        "proposals": [{k: v for k, v in p.items() if k != "after_text"}
                      for p in soul.get("proposals") or ()],
        "versions": [{k: v.get(k) for k in ("n", "at", "by", "sha", "change")}
                     for v in versions(store)],
    }


def register_faculties() -> None:
    """Nightly, Tier A, after the weekly reflect: the soul reads what the
    night wrote."""
    from .nightly import Faculty, register

    #: THE WINDOW'S OWN CEILING (s1's 1800 s): a night may hold several
    #: changes of up to two calls each, and each proposal is saved as it is
    #: made, so a kill loses only the call in flight.
    register(Faculty(name="soul", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=(), tier="a", priority=2, order=125))


__all__ = [
    "HOLD_FIRST", "SEED_STRENGTH", "STAND", "apply_approved", "changes", "check_edit",
    "decide", "describe", "edit", "names_a_thing", "nightly", "note_hand_edit", "offer",
    "parse_refs", "receipt_refs", "ref_counts", "resolve",
    "propose", "restore", "seed", "seed_observations", "set_frozen", "standing", "strength",
]
