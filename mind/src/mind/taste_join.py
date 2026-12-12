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
BRIEF 970's named pair (`named_pair_targets`, applied by name from
`tools/catch_up_947a_joins.py --join`) is the one exception to the second
half: it may join a row others point at, which they then follow (one pointer
written; `taste.survivor` follows the pointers to the end).
"""

from __future__ import annotations

import re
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

def join_targets(targets: Mapping[str, Any], key: str, into: str, *,
                 carry: bool = False) -> dict[str, Any]:
    """`targets` with row `key` pointing at row `into` (`JOINED_INTO`), every
    other field and row as it was. Pure: the input is not changed. Refused
    for a missing row, a self-join, a row already joined, a joined target, or
    a row that others are joined into (no chain) -- unless `carry` (BRIEF
    970's named pair): then the rows joined into `key` keep their pointers
    and follow it (`taste.survivor` reads the pointers to the end), and
    un-joining `key` restores all of them exactly."""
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
    if not carry and any(isinstance(r, Mapping) and r.get(JOINED_INTO) == key
                         for r in rows.values()):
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
    if taste.depth_on(state):
        #: BRIEF 947b (design 3.1 item 6): after the depth apply the
        #: survivor's numbers are a replay of its occasions, so a join and an
        #: un-join replay both rows (an un-join restores both exactly).
        from . import taste_depth

        taste.replay_all(state, taste_depth.read(store))
        taste.refresh_lines(state)
    taste.save(store, state)
    return state


def join(store: StoreLike, key: str, into: str, *, now: float, why: str = "",
         carry: bool = False) -> None:
    """The join on the store: the pointer (one guarded write of `mind.taste`),
    then one `taste.joined` ledger row. The gated lines are not rebuilt:
    no reader reads the pointer yet."""
    from . import taste

    _save_targets(store, lambda t: join_targets(t, key, into, carry=carry))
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


# ------------------------------------------------------- the twin collapse
#
# DECISION 414 (Ryan): 947a lands with the judged join above AND the code-only
# twin collapse; nothing is joined live. THE TWIN COLLAPSE (`collapse_plan`):
# held taste rows whose labels are EQUAL once folded (`fold`: lower case,
# every run of characters that are not a letter or a digit one space) are one
# thing written twice -- the miner's `concept::x` and its plain `x` twin from
# the nightly promotion, "that's" / "that s", "Bing Bong, in" / "bing bong
# in". No model call, no embedding. Only rows of the SAME SIGN collapse; a
# fold of mixed signs is left apart and listed (`mixed`).
#
# THE SURVIVOR (`survivor_order`), deterministic: the row with the MOST
# OCCASIONS (`occasions`: its distinct evidence turns, the row's `evidence`
# and a concept row's receipts' `moment_id`), then the EARLIEST FIRST
# occasion (the smallest such turn id; a row with none last), then the key
# in sort order. Every other row of the group points at it, one pointer each
# (no chain). A group holding a row that others already point at keeps that
# row as its survivor; two such rows in one group are held apart.
#
# THE JUDGED JOINS sit on top (`join_plan`): the collapsed NODES (a twin
# group, or a lone held row) are paired by the tie and the sign in code, the
# judge's `same` edges form groups (connected components, less any pair
# struck by name), and every row of a group points at the group's survivor
# row (by the same order), so a judged group over twins is still one level.

#: The `why` the collapse writes on each of its `taste.joined` rows.
WHY_TWIN = "twin collapse: the labels are one once case and punctuation are folded"
WHY_CHARS = 300

_NOT_WORD = re.compile(r"[\W_]+", re.UNICODE)


def _ledger(store: StoreLike, event: str, key: str, into: str, *, now: float,
            why: str = "") -> None:
    from . import taste

    append_ledger(store, taste.LEDGER_SOURCE, {
        "event": event, "key": key, "into": into, "why": truncate(why, WHY_CHARS),
        "ts": now}, writer=taste.WRITER)


def fold(label: Any) -> str:
    """A label folded: lower case, every run of characters that are not a
    letter or a digit one space, trimmed. Pure."""
    return " ".join(_NOT_WORD.sub(" ", str(label or "").lower()).split())


def label_of(key: str, row: Mapping[str, Any]) -> str:
    from .taste import CONCEPT_PREFIX

    return str(row.get("label") or str(key).removeprefix(CONCEPT_PREFIX))


def _refs(row: Mapping[str, Any]) -> set[int]:
    out: set[int] = set()
    for ref in (*(row.get("evidence") or ()),
                *(r.get("moment_id") for r in row.get("receipts") or ()
                  if isinstance(r, Mapping))):
        try:
            out.add(int(ref))
        except (TypeError, ValueError):
            continue
    return out


def occasions(row: Mapping[str, Any]) -> int:
    """A row's occasions as stored today: its distinct evidence turns."""
    return len(_refs(row))


def first_ref(row: Mapping[str, Any]) -> int | None:
    refs = _refs(row)
    return min(refs) if refs else None


def sign_of(row: Mapping[str, Any]) -> int:
    """The row's sign as `taste_origin.held` reads it (a zero charge is +)."""
    try:
        return 1 if float(row.get("charge") or 0.0) >= 0 else -1
    except (TypeError, ValueError):
        return 1


def survivor_order(key: str, row: Mapping[str, Any]) -> tuple[int, int, int, str]:
    """The survivor's sort key: most occasions, then the earliest first
    occasion (a row with none last), then the key. Smallest sorts first."""
    first = first_ref(row)
    return (-occasions(row), 0 if first is not None else 1, first or 0, str(key))


def member(key: str, row: Mapping[str, Any]) -> dict[str, Any]:
    """A row as the plans name it."""
    return {"key": str(key), "label": label_of(key, row), "sign": sign_of(row),
            "occasions": occasions(row), "n": int(row.get("n") or 0)}


def _held(targets: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    from . import taste

    return {str(k): r for k, r in targets.items()
            if isinstance(r, Mapping) and not taste.retired(r) and not r.get(JOINED_INTO)}


def _inbound(targets: Mapping[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in targets.values():
        if isinstance(r, Mapping) and r.get(JOINED_INTO):
            out[str(r[JOINED_INTO])] = out.get(str(r[JOINED_INTO]), 0) + 1
    return out


def collapse_plan(targets: Mapping[str, Any]) -> dict[str, Any]:
    """THE TWIN COLLAPSE's plan, from `mind.taste`'s targets. Pure.

    Held rows only: not retired, not already joined. `groups`: each fold with
    more than one row of one sign, `{fold, survivor, joined}`, in fold order.
    `mixed`: the folds whose rows differ in sign, left apart. `held_apart`: a
    fold with two rows that others already point at. `joins`: the pointers."""
    held = _held(targets)
    inbound = _inbound(targets)
    by_fold: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    for key, row in held.items():
        folded = fold(label_of(key, row))
        if folded:
            by_fold.setdefault(folded, []).append((key, row))
    groups: list[dict[str, Any]] = []
    mixed: list[dict[str, Any]] = []
    held_apart: list[dict[str, Any]] = []
    for folded in sorted(by_fold):
        members = by_fold[folded]
        if len(members) < 2:
            continue
        listed = [member(k, r) for k, r in sorted(members, key=lambda m: m[0])]
        if len({m["sign"] for m in listed}) > 1:
            mixed.append({"fold": folded, "rows": listed})
            continue
        anchors = [(k, r) for k, r in members if inbound.get(k)]
        if len(anchors) > 1:
            held_apart.append({"fold": folded, "rows": listed,
                               "why": "two rows already have rows joined into them"})
            continue
        ordered = sorted(members, key=lambda m: survivor_order(*m))
        keep = anchors[0] if anchors else ordered[0]
        groups.append({"fold": folded, "survivor": member(*keep),
                       "joined": [member(k, r) for k, r in ordered if k != keep[0]]})
    return {"groups": groups, "mixed": mixed, "held_apart": held_apart,
            "totals": {"held_rows": len(held), "folds": len(by_fold),
                       "groups": len(groups),
                       "joins": sum(len(g["joined"]) for g in groups),
                       "mixed_groups": len(mixed), "held_apart": len(held_apart)}}


def nodes(targets: Mapping[str, Any], twins: Mapping[str, Any] | None = None
          ) -> list[dict[str, Any]]:
    """The collapsed nodes the judged pairs are over: each twin group (its
    survivor's key, label and sign; `rows` every key in it) and every other
    held row alone. `occasions` is the rows' total. Pure."""
    held = _held(targets)
    twins = collapse_plan(targets) if twins is None else twins
    out: list[dict[str, Any]] = []
    taken: set[str] = set()
    for group in twins.get("groups") or ():
        keys = [group["survivor"]["key"], *(m["key"] for m in group["joined"])]
        taken.update(keys)
        out.append({**group["survivor"], "rows": keys,
                    "occasions": sum(occasions(held[k]) for k in keys if k in held),
                    "ref": _first_of(held, keys)})
    for key in sorted(held):
        if key not in taken:
            out.append({**member(key, held[key]), "rows": [key],
                        "ref": _first_of(held, [key])})
    return out


def _first_of(held: Mapping[str, Mapping[str, Any]], keys: Sequence[str]) -> int | None:
    """The earliest evidence turn of `keys`' rows (the evidence's `ref`)."""
    refs = [r for r in (first_ref(held[k]) for k in keys if k in held) if r is not None]
    return min(refs) if refs else None


def components(keys: Sequence[str], edges: Sequence[tuple[str, str]]) -> list[list[str]]:
    """The connected components of `edges` over `keys`, each sorted, in the
    order of their first key. Pure."""
    parent = {k: k for k in keys}

    def root(k: str) -> str:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for a, b in edges:
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups: dict[str, list[str]] = {}
    for k in keys:
        groups.setdefault(root(k), []).append(k)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: g[0])


def strike_key(a: str, b: str) -> frozenset[str]:
    """A pair struck by name, either order, by folded label."""
    return frozenset({fold(a), fold(b)})


def read_strikes(text: str) -> list[tuple[str, str]]:
    """'A / B' per line; blank lines and '#' lines ignored. Pure. A line with
    no ' / ' is refused (a strike that names no pair is a typo)."""
    out: list[tuple[str, str]] = []
    for n, line in enumerate(str(text or "").splitlines(), 1):
        text_line = line.strip()
        if not text_line or text_line.startswith("#"):
            continue
        if " / " not in text_line:
            raise JoinRefused(f"strike line {n} names no pair 'A / B': {text_line!r}")
        a, b = (s.strip() for s in text_line.split(" / ", 1))
        out.append((a, b))
    return out


def join_plan(targets: Mapping[str, Any], edges: Sequence[Mapping[str, Any]] = (),
              strikes: Sequence[tuple[str, str]] = ()) -> dict[str, Any]:
    """THE WHOLE PLAN, pure: the twin collapse, then the judged `same` edges
    (`{a_key, b_key, a_label, b_label, reason}` over node keys) less the
    struck pairs, their connected components, and every group's pointers:
    each row of a group (twins included) to the group's survivor row by
    `survivor_order`. A struck pair that is no edge, or an edge whose key is
    no node, is refused. `joins` counts every pointer; `twin_joins` those of
    the twin collapse alone."""
    twins = collapse_plan(targets)
    ns = nodes(targets, twins)
    by_key = {n["key"]: n for n in ns}
    held = _held(targets)
    inbound = _inbound(targets)
    struck_set = {strike_key(a, b) for a, b in strikes}
    known = {strike_key(e["a_label"], e["b_label"]) for e in edges}
    unknown = sorted(" / ".join(sorted(s)) for s in struck_set - known)
    if unknown:
        raise JoinRefused(f"struck pairs that are no judged edge: {unknown}")
    kept, struck = [], []
    for e in edges:
        if e["a_key"] not in by_key or e["b_key"] not in by_key:
            raise JoinRefused(f"an edge names no node now: {e['a_key']} / {e['b_key']}")
        (struck if strike_key(e["a_label"], e["b_label"]) in struck_set else kept).append(e)
    comps = components(sorted(by_key), [(e["a_key"], e["b_key"]) for e in kept])
    groups: list[dict[str, Any]] = []
    held_apart = list(twins["held_apart"])
    for comp in comps:
        rows = [k for n in comp for k in by_key[n]["rows"]]
        if len(rows) < 2:
            continue
        anchors = [k for k in rows if inbound.get(k)]
        if len(anchors) > 1:
            held_apart.append({"nodes": comp, "why": "two rows already have rows joined "
                               "into them"})
            continue
        keep = anchors[0] if anchors else min(rows, key=lambda k: survivor_order(k, held[k]))
        node_of = {k: n for n in comp for k in by_key[n]["rows"]}
        edges_in = [e for e in kept if e["a_key"] in comp]
        joined = []
        for k in sorted((k for k in rows if k != keep),
                        key=lambda k: survivor_order(k, held[k])):
            if node_of[k] == node_of[keep]:
                why = WHY_TWIN
            else:
                touching = [e for e in edges_in if node_of[k] in (e["a_key"], e["b_key"])]
                why = "judged the same thing: " + str((touching or edges_in)[0].get("reason")
                                                       or "")
            joined.append({**member(k, held[k]), "why": why})
        groups.append({"judged": len(comp) > 1, "survivor": member(keep, held[keep]),
                       "members": [{k2: by_key[n][k2] for k2 in
                                    ("key", "label", "sign", "occasions")}
                                   | {"rows": len(by_key[n]["rows"])} for n in comp],
                       "edges": [{"a": e["a_label"], "b": e["b_label"], "a_key": e["a_key"],
                                  "b_key": e["b_key"], "reason": e.get("reason") or ""}
                                 for e in edges_in],
                       "joined": joined})
    joins = sum(len(g["joined"]) for g in groups)
    return {"twins": twins["groups"], "mixed": twins["mixed"], "held_apart": held_apart,
            "groups": [g for g in groups if g["judged"]], "all": groups,
            "struck": [{"a": e["a_label"], "b": e["b_label"]} for e in struck],
            "totals": {"held_rows": twins["totals"]["held_rows"], "nodes": len(ns),
                       "twin_joins": twins["totals"]["joins"],
                       "judged_groups": sum(1 for g in groups if g["judged"]),
                       "judged_edges": len(kept), "struck": len(struck),
                       "joins": joins, "judged_joins": joins - twins["totals"]["joins"],
                       "mixed_groups": len(twins["mixed"]), "held_apart": len(held_apart)}}


def plan_targets(targets: Mapping[str, Any], plan: Mapping[str, Any]) -> dict[str, Any]:
    """`targets` with every pointer of a `join_plan` set. Pure."""
    rows = dict(targets)
    for group in plan.get("all") or ():
        for m in group["joined"]:
            rows = join_targets(rows, m["key"], group["survivor"]["key"])
    return rows


def apply_plan(store: StoreLike, *, edges: Sequence[Mapping[str, Any]] = (),
               strikes: Sequence[tuple[str, str]] = (), expect: int,
               now: float) -> dict[str, Any]:
    """THE JOINS APPLIED: the plan computed again on the row as written (in
    the guarded run) and REFUSED unless its pointer count is `expect`; then
    every pointer in ONE guarded write, then one `taste.joined` row per
    pointer with its why (the twin collapse, or the judge's reason)."""
    seen: dict[str, Any] = {}

    def change(targets: Mapping[str, Any]) -> dict[str, Any]:
        plan = join_plan(targets, edges, strikes)
        if plan["totals"]["joins"] != expect:
            raise JoinRefused(f"the plan joins {plan['totals']['joins']} rows; "
                              f"the expected count is {expect}")
        seen["plan"] = plan
        return plan_targets(targets, plan)

    _save_targets(store, change)
    plan = seen["plan"]
    for group in plan["all"]:
        for m in group["joined"]:
            _ledger(store, EV_JOINED, m["key"], group["survivor"]["key"], now=now,
                    why=m["why"])
    return plan


def collapse(store: StoreLike, *, expect: int, now: float) -> dict[str, Any]:
    """The twin collapse alone, applied (`apply_plan` with no judged edge)."""
    return apply_plan(store, expect=expect, now=now)


def pointers(targets: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Every `(joined key, into)` pair held. Pure."""
    return sorted((str(k), str(r[JOINED_INTO])) for k, r in targets.items()
                  if isinstance(r, Mapping) and r.get(JOINED_INTO))


def held_by_label(targets: Mapping[str, Any], label: str) -> str:
    """BRIEF 970's named pair: the ONE held row (not retired, not joined)
    whose label folds to `label`'s fold. Refused for none or several. Pure."""
    want = fold(label)
    got = sorted(k for k, r in _held(targets).items() if fold(label_of(k, r)) == want)
    if len(got) != 1:
        raise JoinRefused(f"{len(got)} held rows are labelled {label!r}: {got}")
    return got[0]


def named_pair_targets(targets: Mapping[str, Any], label: str, into_label: str
                       ) -> tuple[str, str, dict[str, Any]]:
    """BRIEF 970: the named pair's ONE pointer, `(key, into, targets after)`:
    the held row labelled `label` joined into the held row labelled
    `into_label`, carrying the rows already joined into it. Pure."""
    key, into = held_by_label(targets, label), held_by_label(targets, into_label)
    return key, into, join_targets(targets, key, into, carry=True)


__all__ = [
    "CANNOT_TELL", "CITE_RULE", "DIFFERENT", "EV_JOINED", "EV_UNJOINED", "INDENT",
    "JOINED_INTO", "JoinRefused", "SAME", "SCHEMA", "SYSTEM", "TASTE_TIE_COSINE",
    "TIE_TOP_K", "VERDICTS", "WHY_TWIN", "apply_plan", "check", "collapse",
    "collapse_plan", "components", "first_ref", "fold", "join", "join_plan",
    "held_by_label", "join_targets", "joins", "label_of", "member", "messages",
    "named_pair_targets", "neighbours", "nodes",
    "occasions", "offer", "pair_rows", "plan_targets", "pointers", "read_strikes",
    "sign_check", "sign_of", "strike_key", "survivor_order", "tie", "unjoin",
    "unjoin_targets",
]
