"""BRIEF 930: whether a liking is its own. The evidence, the schema, the check
in code, and the cull's retirement.

Decision 391 (Ryan: "yes, let's cull that list - I'd rather them not be
recorded"): the robot's likes are its own, not mirrored (personality.md 5.3,
tastes). Before the verdict miner writes a liking or a disliking (`taste.
finish`: a target or concept row in `mind.taste` and an opinion row in
`mind.opinions`), ONE structured Tier A judgement decides its ORIGIN from
evidence it must cite BY ROW:

  * OWN    -- it leaned that way before he said so, or came to it by its own
              reading or thinking;
  * SHARED -- he holds it too, and it has grounds of its own;
  * CAUGHT -- said in agreement with him, with nothing of its own behind it.

The evidence is gathered here (`gather`), every row with a token: his turns
before the verdict in that talk and his known facts about the target (HIS
kinds); the robot's own earlier record on it -- its earlier taste row and
opinion, its own earlier lines about it, its findings, the positions it
holds, the soul's sentences (OWN kinds). The model answers to `SCHEMA` (every
field bounded, 927's way); `check` holds in code that every cited row exists
and is of the kind claimed, that `own`/`shared` cite a row of its own, and
that `shared` cites one of his. A judgement that fails is REFUSED (never
written, and declined with the reason). Overlap with him is never a mark
against a taste, and differing is never a mark for one: the instructions say
so and the check never counts his rows against it.

`mind/` asks no model (`dependencies = []`): the call is the brain's
(`brain.mind_loop.taste_verdict.OriginJudge`); this module is pure except for
its reads and the cull's one guarded write (`retire`).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    iso,
    read_state,
    row_writer,
    slug,
    truncate,
)

log = logging.getLogger("mind.taste_origin")

ORIGINS: tuple[str, ...] = ("own", "shared", "caught")

KIND_HIS_TURN = "his_turn"
KIND_HIS_FACT = "his_fact"
KIND_TASTE = "taste"
KIND_OPINION = "opinion"
KIND_OWN_LINE = "own_line"
KIND_FINDING = "finding"
KIND_POSITION = "position"
KIND_SOUL = "soul"
#: BRIEF 945 RIDER (decision 396): the line judged itself, shown as a row of
#: its own, so a reaction to what was said or done TO the robot (a name he
#: gives it, a plan for its body) can be its own ground whoever raised it.
KIND_OWN_REPLY = "own_reply"
HIS_KINDS = frozenset({KIND_HIS_TURN, KIND_HIS_FACT})
OWN_KINDS = frozenset({KIND_TASTE, KIND_OPINION, KIND_OWN_LINE, KIND_FINDING,
                       KIND_POSITION, KIND_SOUL, KIND_OWN_REPLY})
KINDS: tuple[str, ...] = (KIND_HIS_TURN, KIND_HIS_FACT, KIND_TASTE, KIND_OPINION,
                          KIND_OWN_LINE, KIND_FINDING, KIND_POSITION, KIND_SOUL,
                          KIND_OWN_REPLY)

#: Each kind's most rows shown, and a row's text cut: a bounded prompt.
EACH_MAX = 6
TEXT_CHARS = 200
#: His turns before the verdict "in that talk": the newest of his before it.
HIS_TURNS_MAX = 6
#: How far back its own lines are searched for the target's words.
OWN_LINES_SCAN = 400

#: The reply's bounds (927: maxLength / maxItems on every field, the cap from
#: them by `position.cap_of`).
CITES_MAX = 8
TOKEN_CHARS = 6
WHY_CHARS = 300

#: BRIEF 945 (amendment): WHAT THE TARGET IS, one question with three
#: answers, judged by reading (no word list): a thing in the world (a work, a
#: food, an activity, a person, a way of being addressed), a state or
#: situation of the robot ITSELF (written as a feeling about its
#: circumstances, `mind.circumstance`, never a taste), or UNCLEAR (read alone
#: it does not say what is liked, or is neither). Replaces 930b's
#: `names_a_thing` at the write.
TARGET_FIELD = "target_is"
TARGET_THING = "thing"
TARGET_STATE = "state"
TARGET_UNCLEAR = "unclear"
TARGETS: tuple[str, ...] = (TARGET_THING, TARGET_STATE, TARGET_UNCLEAR)
#: BRIEF 945 (amendment): an unclear target the cited evidence plainly names
#: ("that drink" where the turn names the drink): its standing name, written
#: as a thing under it. Optional; bounded.
NAMED_FIELD = "target_named"
NAMED_CHARS = 80
#: BRIEF 945 (rider): does a cited row of its OWN show the leaning. Ordered
#: before the class, so the judge answers it before it chooses; own or shared
#: with "no" is refused in code (asked again once, then undecided).
GROUND_FIELD = "own_ground_found"
YES_NO: tuple[str, ...] = ("yes", "no")
#: BRIEF 946 (2): the reaction the cited rows of its OWN show. At write the
#: shown sign wins; mixed or none is declined (`NO_SIGN_REASON`).
SIGN_FIELD = "shown_sign"
SIGN_LIKING = "liking"
SIGN_DISLIKING = "disliking"
SIGNS: tuple[str, ...] = (SIGN_LIKING, SIGN_DISLIKING, "mixed", "none")
NO_SIGN_REASON = "no_sign"
#: The declined row's reason for an unclear target with no name.
UNCLEAR_REASON = "unclear_target"

#: 930/930b's schema: the cull tool's 930b mode (`TOOL_SCHEMA`) is built on it.
_SCHEMA_930: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "origin": {"type": "string", "enum": list(ORIGINS)},
        "cites": {
            "type": "array", "maxItems": CITES_MAX,
            "items": {
                "type": "object",
                "properties": {
                    "row": {"type": "string", "maxLength": TOKEN_CHARS},
                    "kind": {"type": "string", "enum": list(KINDS)},
                },
                "required": ["row", "kind"],
                "additionalProperties": False,
            },
        },
        "why": {"type": "string", "maxLength": WHY_CHARS},
    },
    "required": ["origin", "cites", "why"],
    "additionalProperties": False,
}
#: BRIEF 945: the write path's schema. The target's kind first, then
#: `own_ground_found` BEFORE the class (the rider), then 930's fields, then
#: the optional name. Every field bounded; the cap is `position.cap_of` of it.
SCHEMA: Mapping[str, Any] = {
    **_SCHEMA_930,
    "properties": {
        TARGET_FIELD: {"type": "string", "enum": list(TARGETS)},
        GROUND_FIELD: {"type": "string", "enum": list(YES_NO)},
        SIGN_FIELD: {"type": "string", "enum": list(SIGNS)},
        **_SCHEMA_930["properties"],
        NAMED_FIELD: {"type": "string", "maxLength": NAMED_CHARS},
    },
    "required": [TARGET_FIELD, GROUND_FIELD, SIGN_FIELD, *_SCHEMA_930["required"]],
}
#: BRIEF 930b: the engine writes its reply INDENTED by 2 (the 930 dry run's
#: 30 cuts: "Unterminated string starting at: line ~33-37 column 10", the
#: `why` opening after ~400 characters of indented cites), so the cap is
#: reckoned on the reply as it is written (`position.cap_of`, whose default
#: `REPLY_INDENT` this is).
INDENT = 2

#: BRIEF 930b, the cull TOOL only (never the write path's `SCHEMA`): does the
#: target, read alone with no conversation, say what is liked or disliked.
NAMES_FIELD = "names_a_thing"
NAMES: tuple[str, ...] = ("yes", "no")
TOOL_SCHEMA: Mapping[str, Any] = {
    **_SCHEMA_930,
    "properties": {**_SCHEMA_930["properties"],
                   NAMES_FIELD: {"type": "string", "enum": list(NAMES)}},
    "required": [*_SCHEMA_930["required"], NAMES_FIELD],
}

SYSTEM = (
    "You decide where one of the robot's likings or dislikings comes from, "
    "from the numbered evidence rows only. Answer OWN when the robot leaned "
    "that way before he said so, or came to it by its own reading or "
    "thinking; SHARED when he holds it too and it has grounds of its own; "
    "CAUGHT when it was said in agreement with him with nothing of its own "
    "behind it. Overlap with him is never a mark against a taste, and "
    "differing from him is never a mark for one: what decides is whether the "
    "robot's own record has grounds for it. A liking or disliking of something "
    "said or done TO the robot (a name or label he gives it, how he addresses "
    "it, a joke at its expense, a plan for its body) is the robot's OWN "
    "reaction, whoever raised the subject. CAUGHT is taking on his preference "
    "about some third thing (a work, a food, a place, a person) with no ground "
    "of its own beyond agreeing. Cite every row you rely on by its "
    "token and its kind exactly as shown; cite only rows that are shown. OWN "
    "and SHARED must cite a row of the robot's own (taste, "
    "opinion, own_line, own_reply, finding, position, soul); SHARED also cites "
    "one of his (his_turn, his_fact). Give the why plainly."
)
#: BRIEF 930b: the tool's one more question, in the same call.
NAMES_ASK = (
    " Also answer names_a_thing: read the target ALONE, with no conversation "
    "around it. Does it say what is liked or disliked? yes when it names a "
    "thing, a kind of thing or an idea; no when it only points at something "
    "the talk supplied (such as 'that', 'that one', 'you', 'last Tuesday', "
    "'the best option')."
)
#: BRIEF 945: the write path's questions on the target and on its own
#: ground, in the same call (the 930b tool mode asks `NAMES_ASK` instead).
TARGET_ASK = (
    " First answer target_is, reading the target ALONE with no conversation "
    "around it: thing when it names a thing in the world (a work, a food, an "
    "activity, a place, a person, an idea, a way of being addressed); state "
    "when it names a state or situation of the robot ITSELF (how it is left, "
    "kept, treated or placed: being in the dark, being left alone, being in a "
    "loop, being handed old words); unclear when, read alone, it does not say "
    "what is liked or disliked, or is neither. When it is unclear and the "
    "evidence rows plainly name what it refers to, give that standing name in "
    "target_named; otherwise leave target_named out. Then answer "
    "own_ground_found: yes only when a row of the robot's OWN that you cite "
    "shows it leaning this way; no otherwise. OWN and SHARED need "
    "own_ground_found yes. Then answer shown_sign: the reaction the robot's own "
    "rows you cite show toward the target, read across all of them: liking, "
    "disliking, mixed, or none (a joke, a turn of phrase, losing the thread)."
)
#: BRIEF 945 (rider): the ground rule, restated when own or shared came with
#: `own_ground_found` "no".
GROUND_RULE = (
    "Your last answer was refused: {reason}. The rule: own_ground_found is yes "
    "only when a cited row of the robot's own shows the leaning, and OWN or "
    "SHARED need own_ground_found yes; with no such row the answer is CAUGHT. "
    "Answer again."
)
#: BRIEF 930b: the cite rule, restated when a judgement's cite was refused.
CITE_RULE = (
    "Your last answer was refused: {reason}. The rule: cite ONLY rows shown "
    "above, each by its token (E1, E2, ...) and its kind exactly as written "
    "in its brackets. Answer again."
)


def _words(text: str) -> set[str]:
    from .taste import EMPTY_WORDS, MATCH_WORD_MIN

    return {w for w in slug(text).split()
            if len(w) >= MATCH_WORD_MIN and w not in EMPTY_WORDS}


def _about(text: str, words: set[str]) -> bool:
    return bool(words) and bool(_words(text) & words)


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


#: BRIEF 946 (1) / the bar's note: THE EXCHANGE, read whole from the store by
#: id (never a journal's cut text): the evidence turn and the turns before it
#: back to where the target was raised, at most `EXCHANGE_TURNS`, stopping at
#: a gap over `EXCHANGE_GAP_S`, the inner life's own prompts left out, and his
#: nearest earlier line when the target first appears in the evidence turn.
#: Bounded by turns, never by cutting a line.
EXCHANGE_TURNS = 16
EXCHANGE_GAP_S = 20 * 60.0
EXCHANGE_SCAN = 48
#: The linked turns' bound (the taste row's and the opinion's own evidence).
LINKED_MAX = 8
INNER_LIFE_PREFIX = "[inner life"


def _stamp(value: Any) -> float | None:
    import datetime as _dt

    try:
        return _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def exchange_turns(store: StoreLike, *, session_id: str, ref: Any,
                   target: str) -> list[dict[str, Any]]:
    """The exchange the target was said in, oldest first, each turn WHOLE
    (`{id, role, text}`). Empty with no `ref`. Reads only."""
    before = _int(ref)
    if before is None:
        return []
    got = list(store.query("turns", where={"session_id": session_id, "id": {"<=": before}},
                           order="id desc", limit=EXCHANGE_SCAN) or ())
    if not got or _int(got[0].get("id")) != before:
        return []
    window: list[Mapping[str, Any]] = []
    later: float | None = None
    for t in got:
        at = _stamp(t.get("ts"))
        if later is not None and at is not None and later - at > EXCHANGE_GAP_S:
            break
        later = at if at is not None else later
        if str(t.get("text") or "").lstrip().startswith(INNER_LIFE_PREFIX):
            continue
        window.append(t)
        if len(window) >= EXCHANGE_TURNS:
            break
    window.reverse()
    words = _words(target)
    raised = next((n for n, t in enumerate(window) if _about(str(t.get("text") or ""), words)),
                  len(window) - 1)
    if raised == len(window) - 1:
        #: raised in the evidence turn itself: his nearest earlier line too.
        his = [n for n, t in enumerate(window[:-1]) if t.get("role") == "user"]
        raised = his[-1] if his else raised
    return [{"id": t.get("id"), "role": str(t.get("role") or ""),
             "text": " ".join(str(t.get("text") or "").split())} for t in window[raised:]]


#: BRIEF 947a (item 1): how far back an exchange's start is looked for.
EXCHANGE_START_SCAN = 400


def exchange_start(store: StoreLike, *, session_id: str, ref: Any) -> int | None:
    """BRIEF 947a (item 1): the id of the FIRST turn of the exchange `ref` was
    said in: back from `ref` over the session's turns to the first gap over
    `EXCHANGE_GAP_S` (the same rule as `exchange_turns`), the inner life's
    own prompts passed over, at most `EXCHANGE_START_SCAN` turns back. None
    with no `ref` or no such turn. Reads only."""
    before = _int(ref)
    if before is None:
        return None
    first: int | None = None
    later: float | None = None
    upto, seen = before, 0
    while seen < EXCHANGE_START_SCAN:
        got = list(store.query("turns", where={"session_id": session_id,
                                               "id": {"<=": upto}},
                               order="id desc", limit=EXCHANGE_SCAN) or ())
        if not got:
            break
        for t in got:
            at = _stamp(t.get("ts"))
            if later is not None and at is not None and later - at > EXCHANGE_GAP_S:
                return first
            later = at if at is not None else later
            if not str(t.get("text") or "").lstrip().startswith(INNER_LIFE_PREFIX):
                first = _int(t.get("id"))
            seen += 1
        upto = (_int(got[-1].get("id")) or 0) - 1
        if len(got) < EXCHANGE_SCAN or upto < 0:
            break
    return first


def gather(store: StoreLike, *, target: str, session_id: str, ref: Any = None,
           own_row: bool = True) -> list[dict[str, Any]]:
    """The evidence rows for `target`, each `{token, kind, ref, text}`. Reads
    only; every leg fail-soft (an unread leg is no row, never a wrong one).

    `ref` is the verdict's turn id: his turns and its own lines are the ones
    BEFORE it. `own_row` False (the cull): the taste row and the opinion on
    this target are what is being judged, so they are not its own grounds."""
    words = _words(target)
    key = slug(target)
    before = _int(ref)
    rows: list[dict[str, Any]] = []
    shown: set[str] = set()

    def add(kind: str, row_ref: Any, text: Any, *, whole: bool = False) -> None:
        """`whole` (946: an exchange line): never cut, and not counted
        against the kind's `EACH_MAX` (the exchange is bounded by turns)."""
        text = " ".join(str(text or "").split())
        if not text or str(row_ref) in shown:
            return
        if whole or sum(1 for r in rows if r["kind"] == kind and not r.get("whole")) \
                < EACH_MAX:
            shown.add(str(row_ref))
            rows.append({"token": f"E{len(rows) + 1}", "kind": kind, "ref": str(row_ref),
                         "text": text if whole else truncate(text, TEXT_CHARS),
                         **({"whole": True} if whole else {})})

    def exchange() -> None:
        for t in exchange_turns(store, session_id=session_id, ref=ref, target=target):
            mine = t["role"] == "assistant"
            kind = (KIND_OWN_REPLY if _int(t["id"]) == before else KIND_OWN_LINE) \
                if mine else KIND_HIS_TURN
            add(kind, f"turn:{t['id']}", t["text"], whole=True)

    def leg(name: str, fn: Any) -> None:
        try:
            fn()
        except Exception:  # noqa: BLE001 - an unread leg is no evidence
            log.warning("taste_origin: the %s could not be read", name, exc_info=True)

    def his_turns() -> None:
        #: 946: the exchange, when there was one, is his turns in that talk
        #: (bounded by its gap); this older leg is for a verdict with none.
        if before is None or any(r.get("whole") for r in rows):
            return
        got = store.query("turns", where={"session_id": session_id, "role": "user",
                                          "id": {"<": before}},
                          order="id desc", limit=HIS_TURNS_MAX)
        for t in reversed(list(got or ())):
            if not str(t.get("text") or "").lstrip().startswith(INNER_LIFE_PREFIX):
                add(KIND_HIS_TURN, f"turn:{t.get('id')}", t.get("text"))

    def his_facts() -> None:
        people = (read_state(store, "mind.people") or {}).get("people") or {}
        for name, record in people.items() if isinstance(people, Mapping) else ():
            for n, fact in enumerate((record or {}).get("facts") or ()):
                text = fact.get("text") or fact.get("fact") if isinstance(fact, Mapping) \
                    else fact
                if _about(str(text or ""), words):
                    add(KIND_HIS_FACT, f"people:{name}:fact:{n}", text)

    def taste_rows() -> None:
        from . import taste

        targets = taste.load(store).get("targets") or {}
        for k in (key, taste.CONCEPT_PREFIX + key):
            row = targets.get(k)
            if isinstance(row, Mapping) and not taste.retired(row):
                add(KIND_TASTE, f"taste:{k}",
                    f"{row.get('label') or k}: charge {float(row.get('charge') or 0):+.2f}, "
                    f"{row.get('n') or len(row.get('nights') or ())} time(s), "
                    f"{row.get('gloss') or ''}")

    def opinion_rows() -> None:
        opinions = (read_state(store, "mind.opinions") or {}).get("opinions") or {}
        row = opinions.get(key) if isinstance(opinions, Mapping) else None
        if isinstance(row, Mapping) and not row.get("retired"):
            add(KIND_OPINION, f"opinion:{key}",
                f"{row.get('target')}: stance {float(row.get('stance') or 0):+.2f}, "
                f"{row.get('summary') or ''}")

    def own_lines() -> None:
        """PLANNING'S RULING (945/946): its own earlier record on the target
        BY THE STORE'S LINK, not a word match over recent lines: the turns the
        taste row (`evidence`, `receipts`) and the opinion (`evidence`) were
        written from, read whole by id, newest `LINKED_MAX`."""
        from . import taste

        ids: set[int] = set()
        targets = taste.load(store).get("targets") or {}
        for k in (key, taste.CONCEPT_PREFIX + key):
            row = targets.get(k)
            if isinstance(row, Mapping):
                ids |= {i for i in (_int(r) for r in row.get("evidence") or ()) if i}
                ids |= {i for i in (_int(r.get("moment_id")) for r in row.get("receipts")
                                    or () if isinstance(r, Mapping)) if i}
        opinions = (read_state(store, "mind.opinions") or {}).get("opinions") or {}
        op = opinions.get(key) if isinstance(opinions, Mapping) else None
        if isinstance(op, Mapping):
            ids |= {i for i in (_int(r) for r in op.get("evidence") or ()) if i}
        for i in sorted(ids, reverse=True)[:LINKED_MAX]:
            for t in store.query("turns", where={"id": i}, limit=1) or ():
                mine = t.get("role") == "assistant"
                add(KIND_OWN_LINE if mine else KIND_HIS_TURN, f"turn:{i}", t.get("text"),
                    whole=True)

    def own_reply() -> None:
        #: BRIEF 945 RIDER: the line judged (`ref`), when it is its own.
        if before is None:
            return
        got = store.query("turns", where={"session_id": session_id, "role": "assistant",
                                          "id": before}, limit=1)
        for t in got or ():
            add(KIND_OWN_REPLY, f"turn:{t.get('id')}", t.get("text"))

    def findings() -> None:
        from . import residents

        for k, row in residents.read_resolved_curiosities(store):
            text = f"{row.get('question') or row.get('text') or ''} -- " \
                   f"{row.get('answer') or row.get('resolution') or ''}"
            if _about(text, words):
                add(KIND_FINDING, f"curiosity:{k}", text)

    def positions() -> None:
        from . import position

        for page in position.talk_positions(store):
            held = page.get(position.FIELD) or {}
            text = f"{page.get('title') or ''}: {held.get('call') or ''}"
            if _about(text, words):
                add(KIND_POSITION, f"page:{page.get('id')}", text)

    def soul() -> None:
        text = str((read_state(store, "mind.soul") or {}).get("text") or "")
        for n, sentence in enumerate(text.replace("\n", " ").split(". ")):
            if _about(sentence, words):
                add(KIND_SOUL, f"soul:{n}", sentence)

    leg("the exchange", exchange)
    leg("his turns", his_turns)
    leg("his facts", his_facts)
    if own_row:
        leg("taste row", taste_rows)
        leg("opinion", opinion_rows)
    leg("own lines", own_lines)
    leg("own reply", own_reply)
    leg("findings", findings)
    leg("positions", positions)
    leg("soul", soul)
    return rows


def messages(*, target: str, polarity: int, line: str,
             evidence: Sequence[Mapping[str, Any]], names: bool = False,
             refused: str = "", ground: bool = False) -> list[dict[str, str]]:
    """The judgement's messages. Pure. BRIEF 930b: `names` (the tool's
    `TOOL_SCHEMA`) asks `names_a_thing` too; `refused` (the retry) restates
    the cite rule with what was refused. BRIEF 945: the write path's call
    asks `target_is`, `own_ground_found` and `target_named` (`TARGET_ASK`);
    `ground` True restates the ground rule instead of the cite rule."""
    leaning = "likes" if polarity > 0 else "dislikes"
    shown = "\n".join(f"[{r['token']}] ({r['kind']}) {r['text']}" for r in evidence) \
        or "(no rows)"
    rule = GROUND_RULE if ground else CITE_RULE
    again = f"\n\n{rule.format(reason=refused)}" if refused else ""
    return [{"role": "system", "content": SYSTEM + (NAMES_ASK if names else TARGET_ASK)},
            {"role": "user", "content": (
                f"The robot {leaning}: {target}\n"
                f"What it said: {truncate(line, TEXT_CHARS)}\n"
                f"Evidence rows:\n{shown}{again}")}]


def check(reply: Any, evidence: Sequence[Mapping[str, Any]], *,
          whole: bool = True) -> dict[str, Any]:
    """The judgement held in code. `{origin, grounds, why, refused}`:
    `refused` is "" when it stands, else the reason it does not (then
    nothing is written). Pure.

    BRIEF 930b: `cite_fault` is True when the refusal is a cite's (a row not
    shown, or the wrong kind): the one refusal asked again once. A reply
    with `names_a_thing` (the tool's) carries it through, yes/no or None.

    BRIEF 945 (`whole`, the write path's `SCHEMA`; False for 930b's
    `TOOL_SCHEMA`): `target_is` must be one of the three (else refused);
    `target_named` is carried, cut to its bound, "" when absent; and own or
    shared without `own_ground_found` "yes" is refused with `ground_fault`
    True (THE RIDER: asked again once, then undecided)."""
    out: dict[str, Any] = {"origin": None, "grounds": [], "why": "", "refused": "",
                           "cite_fault": False, "ground_fault": False}
    if not isinstance(reply, Mapping):
        out["refused"] = "the reply was not an object"
        return out
    if NAMES_FIELD in reply:
        named = str(reply.get(NAMES_FIELD) or "").strip().lower()
        out[NAMES_FIELD] = named if named in NAMES else None
    if whole:
        target_is = str(reply.get(TARGET_FIELD) or "").strip().lower()
        ground = str(reply.get(GROUND_FIELD) or "").strip().lower()
        out[TARGET_FIELD] = target_is if target_is in TARGETS else None
        out[GROUND_FIELD] = ground if ground in YES_NO else None
        sign = str(reply.get(SIGN_FIELD) or "").strip().lower()
        out[SIGN_FIELD] = sign if sign in SIGNS else None
        out[NAMED_FIELD] = truncate(" ".join(str(reply.get(NAMED_FIELD) or "").split()),
                                    NAMED_CHARS)
    origin = str(reply.get("origin") or "").strip().lower()
    out["origin"] = origin or None
    out["why"] = truncate(str(reply.get("why") or ""), WHY_CHARS)
    if origin not in ORIGINS:
        out["refused"] = f"no origin of the three ({origin!r})"
        return out
    if whole and out[TARGET_FIELD] is None:
        out["refused"] = f"no target kind of the three ({reply.get(TARGET_FIELD)!r})"
        return out
    cites = reply.get("cites")
    if not isinstance(cites, list) or len(cites) > CITES_MAX:
        out["refused"] = "the cites are not a list inside their bound"
        return out
    by_token = {str(r["token"]): r for r in evidence}
    grounds: list[dict[str, Any]] = []
    for cite in cites:
        token = str((cite or {}).get("row") or "").strip() if isinstance(cite, Mapping) else ""
        kind = str((cite or {}).get("kind") or "").strip() if isinstance(cite, Mapping) else ""
        row = by_token.get(token)
        if row is None:
            out["refused"] = f"it cites row {token!r}, which does not exist"
            out["cite_fault"] = True
            return out
        if row["kind"] != kind:
            out["refused"] = f"it cites row {token} as {kind!r}; it is {row['kind']!r}"
            out["cite_fault"] = True
            return out
        grounds.append({"row": token, "kind": kind, "ref": row["ref"],
                        "text": truncate(str(row["text"]), 120)})
    out["grounds"] = grounds
    kinds = {g["kind"] for g in grounds}
    if whole and origin in ("own", "shared") and out[GROUND_FIELD] != "yes":
        #: THE RIDER: the verdict cannot contradict its own answer that no
        #: row of its own shows the leaning. No pattern over the why.
        out["refused"] = f"{origin} with own_ground_found {out[GROUND_FIELD] or 'missing'}"
        out["ground_fault"] = True
    elif origin in ("own", "shared") and not kinds & OWN_KINDS:
        out["refused"] = f"{origin} with no row of its own cited"
    elif origin == "shared" and not kinds & HIS_KINDS:
        out["refused"] = "shared with no row of his cited"
    return out


def target_kind(result: Mapping[str, Any] | None) -> str:
    """BRIEF 945: what a checked judgement says the target is. A result with
    no `target_is` (930's, or an engine test's) is a thing, as before. Pure."""
    got = (result or {}).get(TARGET_FIELD)
    return str(got) if got in TARGETS else TARGET_THING


def stands(result: Mapping[str, Any] | None) -> bool:
    """Written: a judgement that was not refused and is own or shared."""
    return bool(result) and not result.get("refused") \
        and result.get("origin") in ("own", "shared")


# ---------------------------------------------------------------- the cull


def held_all(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 945 RIDER: `held` plus the rows the cull retired as CAUGHT (the
    re-judge's subjects; a row moved to `mind.circumstance` is not one)."""
    return held(store, caught_too=True)


def _caught_mark(row: Mapping[str, Any]) -> bool:
    mark = row.get("retired")
    return isinstance(mark, Mapping) and mark.get("origin") == "caught" \
        and not mark.get("moved_to")


def held(store: StoreLike, *, caught_too: bool = False) -> list[dict[str, Any]]:
    """BRIEF 930 (b): the tastes held now, each one judgement's subject:
    every `mind.taste` target not retired, and every active `mind.opinions`
    row not retired. `{what, key, target, polarity, line, ref, gated}`.
    `caught_too` (945 RIDER's re-judge): the cull's caught ones as well."""
    from . import taste

    out: list[dict[str, Any]] = []
    for key, row in (taste.load(store).get("targets") or {}).items():
        if not isinstance(row, Mapping) or (
                taste.retired(row) and not (caught_too and _caught_mark(row))):
            continue
        charge = float(row.get("charge") or 0.0)
        refs = [*(row.get("evidence") or ()),
                *(r.get("moment_id") for r in row.get("receipts") or ()
                  if isinstance(r, Mapping))]
        refs = [r for r in refs if _int(r) is not None]
        out.append({"what": "taste", "key": str(key),
                    "target": str(row.get("label") or key).removeprefix(taste.CONCEPT_PREFIX),
                    "polarity": 1 if charge >= 0 else -1,
                    "line": str(row.get("gloss") or ""),
                    "ref": min(refs, key=lambda r: int(r)) if refs else None,
                    "gated": taste.gated(row),
                    #: BRIEF 947b: occasions, L, K, R, F.
                    "depth": {k: v for k, v in taste.depth_view(row).items()
                              if k in ("sign", "L", "K", "R", "F", "occasion_count")}})
    opinions = (read_state(store, "mind.opinions") or {}).get("opinions") or {}
    for key, row in opinions.items() if isinstance(opinions, Mapping) else ():
        caught = caught_too and isinstance(row, Mapping) and _caught_mark(row)
        if not isinstance(row, Mapping) or (row.get("retired") and not caught) \
                or (str(row.get("status") or "active") != "active" and not caught):
            continue
        refs = [r for r in row.get("evidence") or () if _int(r) is not None]
        out.append({"what": "opinion", "key": str(key),
                    "target": str(row.get("target") or key),
                    "polarity": 1 if float(row.get("stance") or 0) >= 0 else -1,
                    "line": str(row.get("summary") or ""),
                    "ref": min(refs, key=lambda r: int(r)) if refs else None,
                    "gated": float(row.get("stance") or 0.0)})
    return out


def subject_evidence(store: StoreLike, item: Mapping[str, Any], *,
                     session_id: str) -> list[dict[str, Any]]:
    """The cull's evidence for one held taste: as at the write, with its own
    row and opinion left out (they are what is judged)."""
    return gather(store, target=str(item["target"]), session_id=session_id,
                  ref=item.get("ref"), own_row=False)


@row_writer
def retire(store: StoreLike, judged: Iterable[Mapping[str, Any]], *,
           now: float) -> dict[str, int]:
    """BRIEF 930 (b), the apply: each CAUGHT one retired BY ROW (`retired`
    on the taste row, `status: retired` on the opinion), its history kept,
    nothing deleted; then the gated lines rebuilt. Idempotent: a row already
    retired is not touched again. `judged` items are `held` items with
    `result` (a `check`). Counts `{taste, opinion, skipped}`."""
    from . import becoming
    from . import taste as taste_engine

    state = taste_engine.load(store)
    opinions = becoming.opinions_load(store)
    targets = state.get("targets") or {}
    rows = opinions.get("opinions") or {}
    counts = {"taste": 0, "opinion": 0, "skipped": 0}
    for item in judged:
        result = item.get("result") or {}
        if result.get("refused") or result.get("origin") != "caught":
            continue
        mark = {"at": iso(now), "origin": "caught",
                "why": str(result.get("why") or ""),
                "grounds": [dict(g) for g in result.get("grounds") or ()]}
        held_rows = targets if item["what"] == "taste" else rows
        row = held_rows.get(item["key"])
        if not isinstance(row, Mapping) or row.get(taste_engine.RETIRED):
            counts["skipped"] += 1
            continue
        new = {**dict(row), taste_engine.RETIRED: mark}
        if item["what"] == "opinion":
            new["status"] = "retired"
        held_rows[item["key"]] = new
        counts[item["what"]] += 1
        append_ledger(store, taste_engine.LEDGER_SOURCE, {
            "event": taste_engine.RETIRED_EVENT, "what": item["what"], "key": item["key"],
            "target": item["target"], "why": mark["why"], "grounds": mark["grounds"],
            "ts": now}, writer=taste_engine.WRITER)
    if counts["taste"]:
        state["targets"] = targets
        state["updated_at"] = now
        taste_engine.refresh_lines(state)  # the gated lists, rebuilt
        taste_engine.save(store, state)
    if counts["opinion"]:
        opinions["opinions"] = rows
        becoming.opinions_save(store, opinions)
    return counts


# ------------------------------------------- DECISION 401: a sign corrected

#: DECISION 401 (Ryan, on the 945 full pass's table): a sign corrected BY
#: NAME. No route wrote a taste's sign or an opinion's stance outside the
#: miner, so this is the minimal reversible one: the old value kept on the
#: row (`SIGN_WAS`), one `taste.sign_corrected` ledger row per row.
SIGN_WAS = "sign_was"
SIGN_CORRECTED_EVENT = "sign_corrected"
#: Only so a zero charge or stance carries the corrected sign; below every gate.
SIGN_FLOOR = 0.01


def row_sign(what: str, row: Mapping[str, Any]) -> int:
    """A taste row's or an opinion's sign, as `held` reads it. Pure."""
    value = row.get("charge") if what == "taste" else row.get("stance")
    try:
        return 1 if float(value or 0.0) >= 0 else -1
    except (TypeError, ValueError):
        return 1


def _signed(value: Any, sign: int) -> float:
    try:
        size = abs(float(value or 0.0))
    except (TypeError, ValueError):
        size = 0.0
    return sign * (size or SIGN_FLOOR)


@row_writer
def correct_sign(store: StoreLike, wanted: Iterable[Mapping[str, Any]], *,
                 now: float) -> list[dict[str, Any]]:
    """DECISION 401: each `{what, key, sign}` row given its sign BY ROW: a
    taste row's `charge` (and a concept row's receipts, so its next receipt's
    mean keeps it), an opinion's `stance`, the magnitude kept; the old values
    on the row under `SIGN_WAS`; nothing else touched (a retired or moved mark
    stays); the gated lines rebuilt. Idempotent: a row already of its sign is
    not touched. Returns the corrections made (`sign_rows` writes their
    ledger rows, outside this guarded run)."""
    from . import becoming
    from . import taste as taste_engine

    state = taste_engine.load(store)
    opinions = becoming.opinions_load(store)
    targets = dict(state.get("targets") or {})
    rows = dict(opinions.get("opinions") or {})
    done: list[dict[str, Any]] = []
    for want in wanted:
        what, key, sign = want["what"], str(want["key"]), 1 if int(want["sign"]) > 0 else -1
        held_rows = targets if what == "taste" else rows
        row = held_rows.get(key)
        if not isinstance(row, Mapping) or row_sign(what, row) == sign:
            continue
        new = dict(row)
        if what == "taste":
            was: dict[str, Any] = {"charge": row.get("charge")}
            new["charge"] = _signed(row.get("charge"), sign)
            if row.get("receipts"):
                was["receipts_felt"] = [r.get("felt") for r in row["receipts"]
                                        if isinstance(r, Mapping)]
                new["receipts"] = [{**r, "felt": _signed(r.get("felt"), sign)}
                                   if isinstance(r, Mapping) else r for r in row["receipts"]]
        else:
            was = {"stance": row.get("stance")}
            new["stance"] = _signed(row.get("stance"), sign)
        new[SIGN_WAS] = {**was, "at": iso(now), "by": "decision 401"}
        held_rows[key] = new
        done.append({"what": what, "key": key, "sign": sign, "was": was,
                     "target": str(row.get("label") or row.get("target") or key)})
    if any(d["what"] == "taste" for d in done):
        state["targets"] = targets
        state["updated_at"] = now
        taste_engine.refresh_lines(state)
        taste_engine.save(store, state)
    if any(d["what"] == "opinion" for d in done):
        opinions["opinions"] = rows
        becoming.opinions_save(store, opinions)
    return done


def sign_rows(store: StoreLike, done: Sequence[Mapping[str, Any]], *, now: float) -> None:
    """One `taste.sign_corrected` ledger row per correction (a side effect,
    outside `correct_sign`'s guarded run)."""
    from . import taste as taste_engine

    for d in done:
        append_ledger(store, taste_engine.LEDGER_SOURCE, {
            "event": SIGN_CORRECTED_EVENT, "what": d["what"], "key": d["key"],
            "target": d["target"], "sign": d["sign"], "was": dict(d["was"]),
            "ts": now}, writer=taste_engine.WRITER)


__all__ = [
    "CITES_MAX", "CITE_RULE", "GROUND_FIELD", "GROUND_RULE", "HIS_KINDS", "INDENT",
    "KINDS", "NAMED_CHARS", "NAMED_FIELD", "NAMES", "NAMES_ASK", "NAMES_FIELD",
    "ORIGINS", "OWN_KINDS", "SCHEMA", "SYSTEM", "TARGETS", "TARGET_ASK",
    "TARGET_FIELD", "TARGET_STATE", "TARGET_THING", "TARGET_UNCLEAR", "TOOL_SCHEMA",
    "UNCLEAR_REASON", "WHY_CHARS", "YES_NO", "SIGN_FIELD", "SIGNS", "NO_SIGN_REASON",
    "KIND_OWN_REPLY", "SIGN_CORRECTED_EVENT", "SIGN_WAS", "check", "correct_sign",
    "gather", "held", "messages", "retire", "row_sign", "sign_rows", "stands",
    "subject_evidence", "target_kind",
]
