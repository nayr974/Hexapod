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
HIS_KINDS = frozenset({KIND_HIS_TURN, KIND_HIS_FACT})
OWN_KINDS = frozenset({KIND_TASTE, KIND_OPINION, KIND_OWN_LINE, KIND_FINDING,
                       KIND_POSITION, KIND_SOUL})
KINDS: tuple[str, ...] = (KIND_HIS_TURN, KIND_HIS_FACT, KIND_TASTE, KIND_OPINION,
                          KIND_OWN_LINE, KIND_FINDING, KIND_POSITION, KIND_SOUL)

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
SCHEMA: Mapping[str, Any] = {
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
    **SCHEMA,
    "properties": {**SCHEMA["properties"],
                   NAMES_FIELD: {"type": "string", "enum": list(NAMES)}},
    "required": [*SCHEMA["required"], NAMES_FIELD],
}

SYSTEM = (
    "You decide where one of the robot's likings or dislikings comes from, "
    "from the numbered evidence rows only. Answer OWN when the robot leaned "
    "that way before he said so, or came to it by its own reading or "
    "thinking; SHARED when he holds it too and it has grounds of its own; "
    "CAUGHT when it was said in agreement with him with nothing of its own "
    "behind it. Overlap with him is never a mark against a taste, and "
    "differing from him is never a mark for one: what decides is whether the "
    "robot's own record has grounds for it. Cite every row you rely on by its "
    "token and its kind exactly as shown; cite only rows that are shown. OWN "
    "and SHARED must cite a row of the robot's own (taste, "
    "opinion, own_line, finding, position, soul); SHARED also cites one of "
    "his (his_turn, his_fact). Give the why plainly."
)
#: BRIEF 930b: the tool's one more question, in the same call.
NAMES_ASK = (
    " Also answer names_a_thing: read the target ALONE, with no conversation "
    "around it. Does it say what is liked or disliked? yes when it names a "
    "thing, a kind of thing or an idea; no when it only points at something "
    "the talk supplied (such as 'that', 'that one', 'you', 'last Tuesday', "
    "'the best option')."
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

    def add(kind: str, row_ref: Any, text: Any) -> None:
        text = " ".join(str(text or "").split())
        if text and sum(1 for r in rows if r["kind"] == kind) < EACH_MAX:
            rows.append({"token": f"E{len(rows) + 1}", "kind": kind,
                         "ref": str(row_ref), "text": truncate(text, TEXT_CHARS)})

    def leg(name: str, fn: Any) -> None:
        try:
            fn()
        except Exception:  # noqa: BLE001 - an unread leg is no evidence
            log.warning("taste_origin: the %s could not be read", name, exc_info=True)

    def his_turns() -> None:
        if before is None:
            return
        got = store.query("turns", where={"session_id": session_id, "role": "user",
                                          "id": {"<": before}},
                          order="id desc", limit=HIS_TURNS_MAX)
        for t in reversed(list(got or ())):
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
        if before is None or not words:
            return
        got = store.query("turns", where={"session_id": session_id, "role": "assistant",
                                          "id": {"<": before}},
                          order="id desc", limit=OWN_LINES_SCAN)
        for t in got or ():
            if _about(str(t.get("text") or ""), words):
                add(KIND_OWN_LINE, f"turn:{t.get('id')}", t.get("text"))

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

    leg("his turns", his_turns)
    leg("his facts", his_facts)
    if own_row:
        leg("taste row", taste_rows)
        leg("opinion", opinion_rows)
    leg("own lines", own_lines)
    leg("findings", findings)
    leg("positions", positions)
    leg("soul", soul)
    return rows


def messages(*, target: str, polarity: int, line: str,
             evidence: Sequence[Mapping[str, Any]], names: bool = False,
             refused: str = "") -> list[dict[str, str]]:
    """The judgement's messages. Pure. BRIEF 930b: `names` (the tool's
    `TOOL_SCHEMA`) asks `names_a_thing` too; `refused` (the retry) restates
    the cite rule with what was refused."""
    leaning = "likes" if polarity > 0 else "dislikes"
    shown = "\n".join(f"[{r['token']}] ({r['kind']}) {r['text']}" for r in evidence) \
        or "(no rows)"
    again = f"\n\n{CITE_RULE.format(reason=refused)}" if refused else ""
    return [{"role": "system", "content": SYSTEM + (NAMES_ASK if names else "")},
            {"role": "user", "content": (
                f"The robot {leaning}: {target}\n"
                f"What it said: {truncate(line, TEXT_CHARS)}\n"
                f"Evidence rows:\n{shown}{again}")}]


def check(reply: Any, evidence: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The judgement held in code. `{origin, grounds, why, refused}`:
    `refused` is "" when it stands, else the reason it does not (then
    nothing is written). Pure.

    BRIEF 930b: `cite_fault` is True when the refusal is a cite's (a row not
    shown, or the wrong kind): the one refusal asked again once. A reply
    with `names_a_thing` (the tool's) carries it through, yes/no or None."""
    out: dict[str, Any] = {"origin": None, "grounds": [], "why": "", "refused": "",
                           "cite_fault": False}
    if not isinstance(reply, Mapping):
        out["refused"] = "the reply was not an object"
        return out
    if NAMES_FIELD in reply:
        named = str(reply.get(NAMES_FIELD) or "").strip().lower()
        out[NAMES_FIELD] = named if named in NAMES else None
    origin = str(reply.get("origin") or "").strip().lower()
    out["origin"] = origin or None
    out["why"] = truncate(str(reply.get("why") or ""), WHY_CHARS)
    if origin not in ORIGINS:
        out["refused"] = f"no origin of the three ({origin!r})"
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
    if origin in ("own", "shared") and not kinds & OWN_KINDS:
        out["refused"] = f"{origin} with no row of its own cited"
    elif origin == "shared" and not kinds & HIS_KINDS:
        out["refused"] = "shared with no row of his cited"
    return out


def stands(result: Mapping[str, Any] | None) -> bool:
    """Written: a judgement that was not refused and is own or shared."""
    return bool(result) and not result.get("refused") \
        and result.get("origin") in ("own", "shared")


# ---------------------------------------------------------------- the cull


def held(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 930 (b): the tastes held now, each one judgement's subject:
    every `mind.taste` target not retired, and every active `mind.opinions`
    row not retired. `{what, key, target, polarity, line, ref, gated}`."""
    from . import taste

    out: list[dict[str, Any]] = []
    for key, row in (taste.load(store).get("targets") or {}).items():
        if not isinstance(row, Mapping) or taste.retired(row):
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
                    "gated": taste.gated(row)})
    opinions = (read_state(store, "mind.opinions") or {}).get("opinions") or {}
    for key, row in opinions.items() if isinstance(opinions, Mapping) else ():
        if not isinstance(row, Mapping) or row.get("retired") \
                or str(row.get("status") or "active") != "active":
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


__all__ = [
    "CITES_MAX", "CITE_RULE", "HIS_KINDS", "INDENT", "KINDS", "NAMES", "NAMES_ASK",
    "NAMES_FIELD", "ORIGINS", "OWN_KINDS", "SCHEMA", "SYSTEM", "TOOL_SCHEMA",
    "WHY_CHARS", "check", "gather", "held", "messages", "retire", "stands",
    "subject_evidence",
]
