"""BRIEF 947a, THE JOIN (first part): two held taste rows that are the same
thing, found by a tie in code, judged on their evidence, joined by a pointer.

docs/research/taste-depth-design-2026-12-11.md 3.1 Part A, items 3, 4, 6, 7;
personality.md 5.3. Depth cannot build while a second occasion of one thing is
written as a new row ("being called robot" / "getting called robotic"), so a
repair pass will put such rows together. This module is that pass's pure
parts and its one guarded write; NOTHING CALLS IT LIVE YET (the nightly pass
and the miner's `C1..C6` are later parts, after the replay's bar).

PLANNING'S RULING ON THE FORM (12-11, as 964 did for pages): A CODE TIE
FIRST, THE JUDGE ONLY REFUSES. A pair is offered to the judge only when, in
code and before any call (`offer`):

  * each label is inside the other's `TIE_TOP_K` nearest by the recall
    embedder's vector of the label (`neighbours`, over the held labels), and
    their cosine is at or over `TASTE_TIE_COSINE` (`tie`);
  * their signs agree (`sign_check`; item 7: a disagreement stands apart
    unless the full pass's `shown_sign` settles it).

Nothing the judge says widens what reaches it.

THE JUDGEMENT (items 4 and 7): one structured Tier A call (the brain's,
`brain.mind_loop.taste_verdict.judge_join`) shown BOTH rows' evidence
exchanges (`taste_origin.gather` for each, tokens `A1..` and `B1..`), not
the labels alone. Same thing, not same family: "being called robot" and
"getting called robotic" are one thing, "being called robot" and "clanker"
are two; no family or alias table. The answer is closed (`SCHEMA`: same /
different / cannot_tell), with the rows it rests on and its reason; `check`
holds in code that every cited row was shown and that a `same` cites a row of
EACH side. Only a `same` that stands joins (`joins`).

JOINING IS A POINTER (item 6): the joined row gets `JOINED_INTO` (the key it
is joined into) and nothing else changes: each occasion keeps the key and the
wording it was written under. Un-joining removes the pointer and so restores
both rows exactly. No chain: a row is not joined into a joined row, nor is a
row that others point at joined elsewhere. Readers do not yet read the
pointer (Part B moves every reader and replays the survivor's occasions).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .common import StoreLike, append_ledger, row_writer, truncate

#: PLANNING'S DECISION (12-11, 947a's join form): the label cosine a pair
#: must reach, both ways inside the top six, before the judge is asked.
TASTE_TIE_COSINE = 0.80
#: Item 2's six nearest: each must be inside the other's.
TIE_TOP_K = 6

JOINED_INTO = "joined_into"
EV_JOINED = "joined"
EV_UNJOINED = "unjoined"

SAME = "same"
DIFFERENT = "different"
CANNOT_TELL = "cannot_tell"
VERDICTS: tuple[str, ...] = (SAME, DIFFERENT, CANNOT_TELL)
SIDES: tuple[str, ...] = ("A", "B")

#: The reply's bounds (927: every field bounded; the cap is `position.cap_of`).
CITES_MAX = 8
TOKEN_CHARS = 4
REASON_CHARS = 300
#: The engine writes its reply indented by 2 (930b); the cap is reckoned so.
INDENT = 2

#: The rows it rests on, then the reason, then the verdict: the reading before
#: the answer.
SCHEMA: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "cites": {"type": "array", "maxItems": CITES_MAX,
                  "items": {"type": "string", "maxLength": TOKEN_CHARS}},
        "reason": {"type": "string", "maxLength": REASON_CHARS},
        "verdict": {"type": "string", "enum": list(VERDICTS)},
    },
    "required": ["cites", "reason", "verdict"],
    "additionalProperties": False,
}

SYSTEM = (
    "You decide whether two of the robot's held likings or dislikings are the "
    "SAME THING, from the numbered evidence rows of each: the exchanges each was "
    "written from. Same means one thing named two ways (being called robot and "
    "getting called robotic are one thing). Two things of one family are "
    "DIFFERENT (being called robot and being called clanker are two; jazz and "
    "bebop are two). Answer same, different, or cannot_tell when the rows do not "
    "show which. Decide from what each row shows the robot reacting to, not from "
    "the labels alone. Cite the rows you rely on by their tokens exactly as shown "
    "(A1, B1, ...); a same cites a row of A and a row of B. Give the "
    "reason plainly."
)
CITE_RULE = (
    "Your last answer was refused: {reason}. The rule: cite ONLY rows shown "
    "above, by their tokens (A1, B2, ...), and a same cites a row of A and a row "
    "of B. Answer again."
)

REFUSED_UNTIED_COSINE = "no tie: the labels' cosine is under TASTE_TIE_COSINE"
REFUSED_UNTIED_TOP = "no tie: not inside each other's six nearest"
REFUSED_NO_VECTOR = "no tie: a label has no vector"
REFUSED_SIGN = "the signs differ and the full pass's shown_sign does not settle it"
TEXT_CHARS = 400


class JoinRefused(ValueError):
    """A join or un-join that would break the pointer's rules."""


# ------------------------------------------------------------------ the tie

def _cos(u: Sequence[float] | None, v: Sequence[float] | None) -> float | None:
    from .page_same import cosine

    return cosine(u, v)


def neighbours(labels: Sequence[str], vectors: Sequence[Sequence[float] | None], *,
               k: int = TIE_TOP_K) -> dict[str, list[str]]:
    """Each distinct label's `k` nearest OTHER labels by cosine, nearest first.
    A label's own twin (a `concept::` row and its plain row share it) is the
    same label and takes no place. Pure."""
    by_label: dict[str, Sequence[float] | None] = {}
    for label, vec in zip(labels, vectors, strict=True):
        by_label.setdefault(str(label), vec)
    out: dict[str, list[str]] = {}
    for label, vec in by_label.items():
        scored = [(c, other) for other, ov in by_label.items() if other != label
                  for c in (_cos(vec, ov),) if c is not None]
        scored.sort(key=lambda s: (-s[0], s[1]))
        out[label] = [other for _, other in scored[:k]]
    return out


def tie(a_label: str, b_label: str, vectors: Mapping[str, Sequence[float] | None],
        near: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    """THE TIE, in code: `{cosine, a_in_b_top, b_in_a_top, tied, why}`. Tied
    when each is inside the other's six nearest and the cosine is at or over
    `TASTE_TIE_COSINE`; `why` says what was missing. Pure."""
    cos = _cos(vectors.get(a_label), vectors.get(b_label))
    a_in_b = a_label in (near.get(b_label) or ())
    b_in_a = b_label in (near.get(a_label) or ())
    why = ""
    if cos is None:
        why = REFUSED_NO_VECTOR
    elif cos < TASTE_TIE_COSINE:
        why = REFUSED_UNTIED_COSINE
    elif not (a_in_b and b_in_a):
        why = REFUSED_UNTIED_TOP
    return {"cosine": cos, "a_in_b_top": a_in_b, "b_in_a_top": b_in_a,
            "tied": not why, "why": why}


def _shown(value: Any) -> int | None:
    from .taste_origin import SIGN_DISLIKING, SIGN_LIKING

    return {SIGN_LIKING: 1, SIGN_DISLIKING: -1}.get(str(value or ""))


def sign_check(a_sign: int, b_sign: int, *, a_shown: Any = None,
               b_shown: Any = None) -> dict[str, Any]:
    """Item 7: SAME SIGN, in code. Each row's sign is the full pass's
    `shown_sign` when that is liking or disliking, else its stored sign; the
    pair stands apart unless the two agree. `settled_by` is "shown_sign" when
    stored signs that differed were made one by it. Pure."""
    a = _shown(a_shown) or (1 if a_sign > 0 else -1)
    b = _shown(b_shown) or (1 if b_sign > 0 else -1)
    stored_same = (a_sign > 0) == (b_sign > 0)
    same = a == b
    return {"a": a, "b": b, "stored_same": stored_same, "same": same,
            "settled_by": "stored" if same and stored_same else
            "shown_sign" if same else None}


def offer(tied: Mapping[str, Any], signs: Mapping[str, Any]) -> tuple[bool, str]:
    """Whether the judge is asked at all: the tie and the sign, both in code."""
    if not tied.get("tied"):
        return False, str(tied.get("why") or REFUSED_UNTIED_COSINE)
    if not signs.get("same"):
        return False, REFUSED_SIGN
    return True, ""


# ------------------------------------------------------------ the judgement

def pair_rows(a_rows: Sequence[Mapping[str, Any]],
              b_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Both rows' evidence (each `taste_origin.gather`'s), tokened by side:
    `A1..` then `B1..`. Pure."""
    out: list[dict[str, Any]] = []
    for side, rows in zip(SIDES, (a_rows, b_rows), strict=True):
        for n, r in enumerate(rows, 1):
            out.append({"token": f"{side}{n}", "side": side, "kind": str(r.get("kind")),
                        "ref": str(r.get("ref")), "text": str(r.get("text") or "")})
    return out


def messages(a: Mapping[str, Any], b: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
             *, refused: str = "") -> list[dict[str, str]]:
    """The judgement's messages: both tastes by label and sign, and every
    evidence row of each. Pure."""
    def head(side: str, item: Mapping[str, Any]) -> str:
        leaning = "likes" if int(item.get("polarity") or 1) > 0 else "dislikes"
        return f"{side}: the robot {leaning}: {item.get('target')}"

    def shown(side: str) -> str:
        got = [f"[{r['token']}] ({r['kind']}) {truncate(r['text'], TEXT_CHARS)}"
               for r in rows if r["side"] == side]
        return "\n".join(got) or "(no rows)"

    again = f"\n\n{CITE_RULE.format(reason=refused)}" if refused else ""
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                f"{head('A', a)}\nEvidence rows of A:\n{shown('A')}\n\n"
                f"{head('B', b)}\nEvidence rows of B:\n{shown('B')}{again}")}]


def check(reply: Any, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The judgement held in code: `{verdict, reason, grounds, refused,
    cite_fault}`. Refused when the verdict is not one of the three, a cite
    names a row not shown (`cite_fault`: asked again once), or a `same`
    does not cite a row of each side. Pure."""
    out: dict[str, Any] = {"verdict": None, "reason": "", "grounds": [], "refused": "",
                           "cite_fault": False}
    if not isinstance(reply, Mapping):
        out["refused"] = "the reply was not an object"
        return out
    verdict = str(reply.get("verdict") or "").strip().lower()
    out["verdict"] = verdict or None
    out["reason"] = truncate(" ".join(str(reply.get("reason") or "").split()), REASON_CHARS)
    if verdict not in VERDICTS:
        out["refused"] = f"no verdict of the three ({verdict!r})"
        return out
    cites = reply.get("cites")
    if not isinstance(cites, list) or len(cites) > CITES_MAX:
        out["refused"] = "the cites are not a list inside their bound"
        return out
    by_token = {str(r["token"]): r for r in rows}
    for cite in cites:
        row = by_token.get(str(cite or "").strip())
        if row is None:
            out["refused"] = f"it cites row {cite!r}, which was not shown"
            out["cite_fault"] = True
            return out
        out["grounds"].append({"row": row["token"], "side": row["side"], "ref": row["ref"],
                               "text": truncate(row["text"], 120)})
    if verdict == SAME and {g["side"] for g in out["grounds"]} != set(SIDES):
        out["refused"] = "a same that does not cite a row of each"
        out["cite_fault"] = True
    elif not out["reason"]:
        out["refused"] = "no reason given"
    return out


def joins(result: Mapping[str, Any] | None) -> bool:
    """Only a `same` that stands joins; every other answer refuses."""
    return bool(result) and not result.get("refused") and result.get("verdict") == SAME


# --------------------------------------------------------- a join: a pointer

def join_targets(targets: Mapping[str, Any], key: str, into: str) -> dict[str, Any]:
    """`targets` with row `key` pointing at row `into` (`JOINED_INTO`), every
    other field and row as it was. Pure: the input is not changed. Refused
    for a missing row, a self-join, a row already joined, a joined target, or
    a row that others are joined into (no chain)."""
    rows = dict(targets)
    for k in (key, into):
        if not isinstance(rows.get(k), Mapping):
            raise JoinRefused(f"no row {k!r}")
    if key == into:
        raise JoinRefused("a row is not joined into itself")
    if rows[key].get(JOINED_INTO):
        raise JoinRefused(f"{key!r} is already joined")
    if rows[into].get(JOINED_INTO):
        raise JoinRefused(f"{into!r} is itself joined (no chain)")
    if any(isinstance(r, Mapping) and r.get(JOINED_INTO) == key for r in rows.values()):
        raise JoinRefused(f"rows are joined into {key!r} (no chain)")
    rows[key] = {**dict(rows[key]), JOINED_INTO: into}
    return rows


def unjoin_targets(targets: Mapping[str, Any], key: str) -> dict[str, Any]:
    """`targets` with the pointer on `key` removed, and nothing else: the
    row as it was before its join. Pure. Refused when it is not joined."""
    rows = dict(targets)
    row = rows.get(key)
    if not isinstance(row, Mapping) or not row.get(JOINED_INTO):
        raise JoinRefused(f"{key!r} is not joined")
    rows[key] = {k: v for k, v in row.items() if k != JOINED_INTO}
    return rows


@row_writer
def _save_targets(store: StoreLike, change: Any) -> dict[str, Any]:
    from . import taste

    state = taste.load(store)
    state["targets"] = change(state.get("targets") or {})
    taste.save(store, state)
    return state


def join(store: StoreLike, key: str, into: str, *, now: float, why: str = "") -> None:
    """The join on the store: the pointer (one guarded write of `mind.taste`),
    then one `taste.joined` ledger row. The gated lines are not rebuilt:
    no reader reads the pointer yet."""
    from . import taste

    _save_targets(store, lambda t: join_targets(t, key, into))
    append_ledger(store, taste.LEDGER_SOURCE, {
        "event": EV_JOINED, "key": key, "into": into, "why": truncate(why, REASON_CHARS),
        "ts": now}, writer=taste.WRITER)


def unjoin(store: StoreLike, key: str, *, now: float | None = None) -> None:
    """The un-join on the store: the pointer removed (both rows exactly as
    before the join), then one `taste.unjoined` ledger row."""
    import time

    from . import taste

    into = str(((taste.load(store).get("targets") or {}).get(key) or {}).get(JOINED_INTO)
               or "")
    _save_targets(store, lambda t: unjoin_targets(t, key))
    append_ledger(store, taste.LEDGER_SOURCE, {
        "event": EV_UNJOINED, "key": key, "into": into,
        "ts": time.time() if now is None else now}, writer=taste.WRITER)


__all__ = [
    "CANNOT_TELL", "CITE_RULE", "DIFFERENT", "EV_JOINED", "EV_UNJOINED", "INDENT",
    "JOINED_INTO", "JoinRefused", "SAME", "SCHEMA", "SYSTEM", "TASTE_TIE_COSINE",
    "TIE_TOP_K", "VERDICTS", "check", "join", "join_targets", "joins", "messages",
    "neighbours", "offer", "pair_rows", "sign_check", "tie", "unjoin", "unjoin_targets",
]
