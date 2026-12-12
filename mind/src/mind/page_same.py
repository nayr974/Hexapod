"""Topic pages: two pages that are one (BRIEF 735, personality.md 7.2).

Ryan, 12-02: "There is a "John" page - which is the same person. Hopefully
this process or another nightly process will also end up merging these" and
"it shouldn't be on my word though, I want the system to do this
automatically based on evidence".

THREE STEPS, each where the night already does its kind of work:

1. CANDIDATES, in the `pages` leg (no model call, `candidates`): two live
   pages of one kind whose names are near in text, or one contained in the
   other word by word ("John" in "Jon Funk": john and jon are near), or
   whose cards cite one same row. Not his own page; not a pair the record
   already settled (`due_why`). A pair 560 held apart (the card writer
   ruled a row of one is the other's) is settled as different.
2. ONE JUDGEMENT A PAIR, in the `page_cards` leg (ORDER 62, Tier A, its
   `ask`, its hold and its deferral: a call no model answered leaves the
   pair due, and the night is offered again). No count bounds them: a pair
   tied by a row goes first, then by how alike the names are, while the
   pass's turn and the window last; the rest stay due, in that order. The
   call is shown THE EVIDENCE -- both cards,
   the rows filed on each, and every row that TIES the two (filed on both, or
   naming both by distinct names, like the question "Who is the Jon/John
   Funk ...") -- and answers same, different or cannot tell, citing the rows
   it rests on. In code (`read_verdict`): a cite is a token it was shown; a
   "same" citing no row that ties the two rests on nothing beyond the names
   and is refused (kept as cannot tell); a "different" citing nothing is
   refused the same way; a pair once ruled two is made one only on a cited
   tie row newer than the ruling (`newer`). Every verdict is a
   `page.judged` row.
3. WHAT A VERDICT DOES (`apply_verdict`):
   * same: the two pages become one (`merge`). The page with more told and
     found rows keeps its key; the other's entry is retired into it
     (`interests.retire_into`, 498's merge), so its name and its id resolve
     to the keeper (`pages.resolve_entry`), and it is one of the keeper's
     `names`. Its rows are re-filed on the keeper (`pages.file`, `from` the
     page they left); its own page row, card and versions stay as they are.
     ONE `page.merged` row names every ref moved and what the entries held
     before, so `unmerge` undoes it. Nothing is deleted.
   * different: held apart (the interests row's `apart` list, the very one
     `merge_duplicates` reads) and not judged again until either page gains
     a told or found row (since its `had`; for a 560 hold, filed after it).
   * cannot tell: stays two, NO QUESTION TO HIM (withdrawn: what he says is a
     told row like any other); judged again when either page gains a told,
     found or seen row.

BRIEF 964: THE TIE IS IN CODE, BEFORE ANY CALL (`tie_of`): a pair is offered
only when the two cards' current vectors are `PAGE_TIE_COSINE` near or the
names are near; shared rows, a re-cut card or a new member never offer one
by themselves, and the judge can only refuse what the tie offers. AN UNDO IS
A RECORDED ACT (`undo_plan`, `unmerge`, `tools/undo_page_merge.py`), and the
pair it makes two is held apart for good (`UNDONE`): only his word re-opens
it. The keeper's card writer no longer un-merges a page silently
(`page_cards.folded_here`).

NO CHAIN (`chain_refusal`): a merge is between two pages judged same
directly. A page merged tonight is not judged again tonight, and no merge is
made while any page already merged into one side was judged two with any
page of the other.
"""

from __future__ import annotations

import difflib
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from . import interests, pages
from .common import StoreLike, append_ledger, iso, once, read_state, truncate

log = logging.getLogger("mind.page_same")

WRITER = pages.WRITER
LEDGER_SOURCE = pages.LEDGER_SOURCE
EV_JUDGED = "page.judged"
EV_MERGED = "page.merged"
EV_UNMERGED = "page.unmerged"
EVENTS: tuple[str, ...] = (EV_JUDGED, EV_MERGED, EV_UNMERGED)
#: The pass row's member holding the pairs the `pages` leg found due.
DUE_MEMBER = "same_due"
CONSUMER = "pages.same"

SAME = "same"
DIFFERENT = "different"
CANNOT_TELL = "cannot_tell"
VERDICTS: tuple[str, ...] = (SAME, DIFFERENT, CANNOT_TELL)
#: BRIEF 964 (c): what the record says of a pair an undo made two.
UNDONE = "undone"

#: A word of one name this near a word of the other's is the same word
#: ("jon" / "john" 0.857; `tools/repair_734.py`'s `NEAR_WORD`).
NEAR_WORD = 0.85
#: Two whole names this near are near in text ("Alison" / "Allison").
NEAR_NAME = 0.85
#: BRIEF 964 (a): THE TIE, IN CODE, BEFORE ANY CALL. Two pages are offered
#: to the judge only when both hold a CURRENT card vector (written for the
#: card they have now) this near in meaning, or their names are near
#: (`how_near`, aliases included). Shared rows, a re-cut card or a new
#: member no longer make an offer by themselves; the judge can only refuse.
PAGE_TIE_COSINE = 0.83
#: BRIEF 964 (c): a pair once un-merged is held apart for good.
REFUSED_UNDONE = "the two were made two again by an undo; only his word re-opens them"
REFUSED_UNTIED = "no tie: neither the cards' meaning nor the names are near"
#: Bounds on one call's input, in this package's tokens (chars / 4,
#: `page_cards._tokens`): each page's rows, and the rows that tie them.
SIDE_TOKENS = 1200
TIE_TOKENS = 800
ROW_CHARS = 400
#: The reply's ceiling: a verdict, a reason, a handful of tokens.
MAX_TOKENS = 600

REFUSED_NAMES_ONLY = "a same resting on nothing beyond the two names"
REFUSED_NO_CITE = "a different citing no row it was shown"
REFUSED_NO_VERDICT = "no verdict"
REFUSED_OLD_EVIDENCE = "a same resting on nothing newer than the ruling that held them apart"

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset({"a", "an", "and", "of", "s", "the"})
_TOKEN = re.compile(r"(?<![a-z0-9])([abt]\d+)(?![a-z0-9])")

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "reason": {"type": "string", "minLength": 1},
        "cites": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "reason", "cites"],
}

SYSTEM = (
    "You keep a page on each person and subject you know about. Two of your pages "
    "may be about one and the same {kind}. You are shown both pages' cards, the rows "
    "filed on each ([a..] on page A, [b..] on page B) and every row that ties the two "
    "([t..]: filed on both, or naming both). Each row says how it is known: told (he "
    "said it), found (from a source), seen, heard, or thought (your own).\n"
    "Answer with a verdict: same (one {kind}, called by both names), different, or "
    "cannot_tell. Cite in `cites` the token of every row the verdict rests on.\n"
    "Names that look or sound alike are NOT evidence. A same must cite a row that "
    "ties the two ([t..]) and says or shows they are one; without one, the answer is "
    "cannot_tell. A different must cite the rows that show two (a different surname, "
    "a fact one page holds that the other contradicts). Do not guess."
)


# ------------------------------------------------------------------ names


def words(text: object) -> list[str]:
    """A name's or a row's words, lowered: "Jon/John Funk's" is jon, john,
    funk. Pure."""
    said = str(text or "").lower().replace("’", "'").replace("'s", " ")
    return [w for w in _WORD.findall(said) if w not in _STOP]


def near_word(a: str, b: str) -> bool:
    if a == b:
        return True
    return min(len(a), len(b)) >= 3 and \
        difflib.SequenceMatcher(None, a, b).ratio() >= NEAR_WORD


def names_of(page: Mapping[str, Any], entry: Mapping[str, Any] | None = None) -> list[str]:
    """The names a page goes by: its own, its entry's topic and `names`, and
    the page's `names`. Pure."""
    out: list[str] = []
    for n in (page.get("name"), (entry or {}).get("topic"),
              *((entry or {}).get(interests.NAMES_FIELD) or ()), *(page.get("names") or ())):
        text = " ".join(str(n or "").split())
        if text and text.lower() not in [o.lower() for o in out]:
            out.append(text)
    return out


def how_near(a_names: Sequence[str], b_names: Sequence[str]) -> str:
    """"contained" when every word of one name is (near) a word of the
    other's, "near" when the two names are near in text, else "". Pure."""
    for x in a_names:
        for y in b_names:
            wx, wy = words(x), words(y)
            if not wx or not wy:
                continue
            short, long_ = (wx, wy) if len(wx) <= len(wy) else (wy, wx)
            if all(any(near_word(s, t) for t in long_) for s in short):
                return "contained"
            if difflib.SequenceMatcher(None, " ".join(wx), " ".join(wy)).ratio() >= NEAR_NAME:
                return "near"
    return ""


def names_both(text: object, a_names: Sequence[str], b_names: Sequence[str]) -> bool:
    """Does a row NAME BOTH pages, each by a name of its own? Every word of a
    name of A and every word of a name of B are words of the row, and
    neither name is held inside the other (a row naming "John Smith" names
    "John" only as part of that one name). Pure."""
    have = set(words(text))
    for x in a_names:
        wx = set(words(x))
        if not wx or not wx <= have:
            continue
        for y in b_names:
            wy = set(words(y))
            if wy and wy <= have and not (wx <= wy or wy <= wx):
                return True
    return False


def card_refs(page: Mapping[str, Any]) -> set[str]:
    """The rows the card's known and unsure lines cite. Pure."""
    return {str(r) for k in (*(page.get("known") or ()), *(page.get("unsure") or ()))
            if isinstance(k, Mapping) for r in (k.get("refs") or ())}


def pair_key(a: str, b: str) -> str:
    x, y = sorted((str(a), str(b)))
    return f"{x}|{y}"


def cosine(u: Sequence[float] | None, v: Sequence[float] | None) -> float | None:
    """The cosine of two vectors; None when either is missing, of another
    width, or all zero. Pure."""
    if not u or not v or len(u) != len(v):
        return None
    dot = sum(float(x) * float(y) for x, y in zip(u, v, strict=True))
    nu = sum(float(x) * float(x) for x in u) ** 0.5
    nv = sum(float(y) * float(y) for y in v) ** 0.5
    if not nu or not nv:
        return None
    return round(dot / (nu * nv), 4)


def card_vector(store: StoreLike, page: Mapping[str, Any]) -> list[float] | None:
    """BRIEF 964 (a): the page's stored card vector (`mind.page_vector.<id>`,
    written by `brain.context.page_vectors` after the window) when it is
    CURRENT: written for the card the page has now (`card_at`). None when
    the page has no card, no vector, or one from an older card."""
    from .page_cards import has_card

    if not has_card(page) or not page.get("card_at"):
        return None
    held = read_state(store, pages.vector_key(str(page.get("id") or "")))
    if not isinstance(held, Mapping) or str(held.get("card_at") or "") != str(page["card_at"]):
        return None
    vec = held.get("vector")
    return [float(x) for x in vec] if isinstance(vec, list) and vec else None


def tie_of(na: Sequence[str], nb: Sequence[str], va: Sequence[float] | None,
           vb: Sequence[float] | None) -> dict[str, Any]:
    """BRIEF 964 (a): THE TIE. `tied` when both cards' current vectors are
    at least `PAGE_TIE_COSINE` near, or the names are near (`how_near`,
    the 0.85 measure, every alias read). The two numbers are kept on the
    verdict row: `cosine` (None without both vectors) and `name_alike`.
    Pure."""
    cos = cosine(va, vb)
    how = how_near(na, nb)
    return {"cosine": cos, "name_how": how, "name_alike": name_alike(na, nb),
            "tied": bool(how) or (cos is not None and cos >= PAGE_TIE_COSINE)}


# ---------------------------------------------------------------- the record


def records(store: StoreLike) -> dict[str, dict[str, Any]]:
    """The last `page.judged` / `page.merged` / `page.unmerged` /
    `page.apart` row of each pair, by `pair_key`, with its ledger `_id`, and
    `_ruled_at` / `_ruled_id`: when, and at which ledger row, the pair was
    last RULED TWO (a 560 hold, a different, an undo), which a same must
    cite a row newer than. Raises on a store fault."""
    out: dict[str, dict[str, Any]] = {}
    ruled: dict[str, tuple[float, int]] = {}
    undone: set[str] = set()
    for row in pages.series(store, (*EVENTS, pages.EV_APART)):
        pair = row.get("pair")
        if row.get("event") == pages.EV_APART:
            pair = [row.get("page"), row.get("other")]
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2 and all(pair)):
            continue
        key = pair_key(str(pair[0]), str(pair[1]))
        out[key] = row
        if settled(row) == DIFFERENT:
            ruled[key] = (_stamp(row.get("at") or row.get("ts")), int(row.get("_id") or 0))
        if row.get("event") == EV_UNMERGED:
            undone.add(key)
    for key, (at, rid) in ruled.items():
        out[key] = {**out[key], "_ruled_at": at, "_ruled_id": rid}
    for key in undone:
        #: BRIEF 964 (c): an undo holds the pair apart FOR GOOD, whatever
        #: row about the pair comes after it.
        out[key] = {**out[key], "_undone": True}
    return out


#: `{page id: {ref: (ledger id, standing)}}` of the `page.filed` rows after
#: a ledger id: what a ruling that kept no `had` is judged again on.
Later = Mapping[str, Mapping[str, tuple[int, str]]]


def filed_since(store: StoreLike, recs: Mapping[str, Mapping[str, Any]]) -> dict[
        str, dict[str, tuple[int, str]]]:
    """The `page.filed` rows after the oldest ruling the record holds, by
    page (one read a pass, bounded below by that ruling's id). BRIEF 766
    (3): a row MOVED from another page (its `from`: 560's re-file, a merge's
    move) is no new evidence: it was known before it moved, so it neither
    makes a held pair due nor is a tie newer than the ruling. Raises on a
    store fault."""
    ids = [int(r.get("_ruled_id") or 0) for r in recs.values() if r.get("_ruled_id")]
    out: dict[str, dict[str, tuple[int, str]]] = {}
    if not ids:
        return out
    rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": [pages.EV_FILED],
                                        "id": {">": min(ids)}}, order="id")
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, Mapping) and payload.get("event") == pages.EV_FILED \
                and not payload.get("from"):
            out.setdefault(str(payload.get("page") or ""), {})[str(payload.get("ref") or "")] = (
                int(row.get("id") or 0), str(payload.get("standing") or ""))
    return out


def _stamp(value: object) -> float:
    """A time as epoch seconds (a float, or an ISO stamp), 0.0 when none."""
    from .common import epoch

    if isinstance(value, (int, float)):
        return float(value)
    return float(epoch(value) or 0.0)


def standing_refs(page: Mapping[str, Any]) -> dict[str, list[str]]:
    """What a verdict is judged again on: the page's told and found rows
    (`tf`) and its seen rows (`seen`). Pure."""
    tf = sorted(str(m["ref"]) for m in pages.members(page)
                if m.get("standing") in (pages.TOLD, pages.FOUND))
    seen = sorted(str(m["ref"]) for m in pages.members(page)
                  if m.get("standing") == pages.SEEN)
    return {"tf": tf, "seen": seen}


def _gained(rec: Mapping[str, Any], pid: str, page: Mapping[str, Any],
            kinds: Sequence[str], later: Later | None = None) -> bool:
    """Has the page a told or found (or seen) row the record did not? A
    judged row kept what each page held (`had`); a 560 hold (`page.apart`)
    kept nothing, so a member whose `page.filed` row is after it is new."""
    if "had" not in rec:
        since = int(rec.get("_id") or 0)
        want = {pages.TOLD, pages.FOUND} | ({pages.SEEN} if "seen" in kinds else set())
        held = {str(m["ref"]) for m in pages.members(page)}
        return any(ref in held and at > since and standing in want
                   for ref, (at, standing) in ((later or {}).get(pid) or {}).items())
    had = (rec.get("had") or {}).get(pid) or {}
    now = standing_refs(page)
    return any(set(now[k]) - set(had.get(k) or ()) for k in kinds)


def settled(rec: Mapping[str, Any] | None) -> str:
    """What the record says of a pair: "", or the verdict that stands
    (`different`, `cannot_tell`, `same`, or `merged`). An undo is a ruling
    that the two are two. Pure."""
    if not rec:
        return ""
    if rec.get("_undone"):
        return UNDONE
    event = rec.get("event")
    if event == EV_MERGED:
        return "merged"
    if event in (EV_UNMERGED, pages.EV_APART):
        #: BRIEF 735 (round 2): a pair 560 held apart (the card writer ruled
        #: a row of one is the other's) is a different, like an undo.
        return DIFFERENT
    verdict = str(rec.get("verdict") or "")
    if verdict == SAME and not rec.get("merged"):
        #: A same that made no merge (refused for a chain) waits like a
        #: cannot-tell for what either page gains.
        return CANNOT_TELL
    return verdict if verdict in VERDICTS else CANNOT_TELL


def due_why(rec: Mapping[str, Any] | None, a: Mapping[str, Any],
            b: Mapping[str, Any], later: Later | None = None) -> str:
    """Why a pair is due a judgement, or "" when the record settles it.
    Never judged: due. Different: due only once either page gains a told or
    found row. Cannot tell: once either gains a told, found or seen row.
    Pure."""
    state = settled(rec)
    if not state:
        return "never judged"
    if state in ("merged", UNDONE) or rec is None:
        return ""
    kinds = ("tf",) if state == DIFFERENT else ("tf", "seen")
    for page in (a, b):
        if _gained(rec, str(page["id"]), page, kinds, later):
            return (f"{page.get('name') or page['id']} gained a told or found row"
                    if state == DIFFERENT else
                    f"{page.get('name') or page['id']} gained a told, found or seen row")
    return ""


# --------------------------------------------------------------- candidates


def _live(page: Mapping[str, Any] | None, entry: Mapping[str, Any] | None) -> bool:
    return (page is not None and entry is not None and not page.get("forgotten")
            and not page.get("merged_into") and not entry.get(interests.MERGED_INTO_FIELD)
            and str(page.get("id") or "") != pages.PRIMARY and bool(pages.members(page)))


def candidates(store: StoreLike, state: Mapping[str, Any],
               held: Mapping[str, Mapping[str, Any]],
               recs: Mapping[str, Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The `pages` leg's pairs due a judgement, NO MODEL CALL: two live pages
    of one kind that are TIED (BRIEF 964 (a), `tie_of`: names near or
    contained, or current card vectors at least `PAGE_TIE_COSINE` near;
    cards citing one row no longer offer a pair), that the record does not
    settle (`due_why`). People first, then names and cards both, names
    alone, cards alone; by id within each. Reads the ledger once."""
    recs = records(store) if recs is None else recs
    later = filed_since(store, recs)
    live = []
    for pid in sorted(held):
        page = held[pid]
        entry = interests.by_id(state, pid)
        if _live(page, entry):
            live.append((page, entry, names_of(page, entry), card_vector(store, page)))
    out: list[dict[str, Any]] = []
    for i, (pa, ea, na, va) in enumerate(live):
        for pb, eb, nb, vb in live[i + 1:]:
            if interests.kind_of(ea) != interests.kind_of(eb):
                continue
            #: BRIEF 964 (a): THE TIE first; nothing else offers a pair.
            tie = tie_of(na, nb, va, vb)
            if not tie["tied"]:
                continue
            how = []
            if tie["name_how"]:
                how.append(f"names {tie['name_how']}")
            if tie["cosine"] is not None and tie["cosine"] >= PAGE_TIE_COSINE:
                how.append(f"cards {tie['cosine']}")
            rec = recs.get(pair_key(pa["id"], pb["id"]))
            why = due_why(rec, pa, pb, later)
            if why:
                #: BRIEF 771: `last`, the ledger row of the pair's last
                #: ruling (0: never judged), so `note_due` carries a pair's
                #: `since` on only while no judgement came between.
                out.append({"a": str(pa["id"]), "b": str(pb["id"]),
                            "names": [str(pa.get("name") or ""), str(pb.get("name") or "")],
                            "kind": interests.kind_of(ea), "how": how, "why": why,
                            "last": int((rec or {}).get("_id") or 0),
                            "cosine": tie["cosine"], "name_alike": tie["name_alike"]})
    #: People first (Ryan's "John" is the case that asked for this), then a
    #: pair whose names AND cards meet, then names alone, then cards alone.
    out.sort(key=lambda c: (c["kind"] != interests.KIND_PERSON,
                            not any(h.startswith("names") for h in c["how"]),
                            not any(h.startswith("cards") for h in c["how"]),
                            c["a"], c["b"]))
    return out


def note_due(row: dict[str, Any], due: Sequence[Mapping[str, Any]], *, now: float) -> None:
    """Put the night's due pairs on the pass row (the caller writes it).
    BRIEF 771: each pair carries `since`, when it was first found due: a
    pair the row already held due, with no ruling since (`last` unchanged),
    keeps its `since`, so a pair a window did not reach is judged first the
    next night (oldest due first, `judge`)."""
    ts = round(float(now), 3)
    held = row.get(DUE_MEMBER) if isinstance(row, Mapping) else None
    before: dict[str, Mapping[str, Any]] = {}
    for p in ((held or {}).get("pairs") or ()) if isinstance(held, Mapping) else ():
        if isinstance(p, Mapping) and p.get("since"):
            before[pair_key(str(p.get("a") or ""), str(p.get("b") or ""))] = p
    pairs = []
    for c in due:
        old = before.get(pair_key(str(c.get("a") or ""), str(c.get("b") or "")))
        keep = old is not None and int(old.get("last") or 0) == int(c.get("last") or 0)
        pairs.append({**c, "since": float(old["since"]) if keep and old else ts})
    row[DUE_MEMBER] = {"at": iso(now), "ts": ts, "pairs": pairs}


def load_due(store: StoreLike) -> tuple[float, list[dict[str, Any]]]:
    row = read_state(store, pages.PASS_STATE) or {}
    held = row.get(DUE_MEMBER) if isinstance(row, Mapping) else None
    if not isinstance(held, Mapping):
        return 0.0, []
    return float(held.get("ts") or 0.0), [dict(p) for p in (held.get("pairs") or ())
                                          if isinstance(p, Mapping)]


# ---------------------------------------------------------------- evidence


def _store_rows(store: StoreLike, *, day: str) -> list[dict[str, Any]]:
    """The questions and facts the store holds, as rows a tie may be read
    from when neither page holds them. Never raises."""
    from . import people, residents

    out: list[dict[str, Any]] = []
    try:
        found = pages.sourced_curiosities(store)
        for key, row in residents.read_curiosities(store):
            question = " ".join(str(row.get("question") or row.get("text") or "").split())
            if question:
                out.append({"ref": key, "kind": pages.K_CURIOSITY,
                            "standing": pages.FOUND if key in found else pages.THOUGHT,
                            "when": str(row.get("last_seen") or row.get("first_seen") or ""),
                            "text": f"a question of mine: {question}"})
        for key, payload in pages._fact_rows(store):
            if payload.get("fact") and people.tool_fact_in_force(payload, date=day):
                out.append({"ref": key, "kind": pages.K_FACT,
                            "standing": pages.fact_standing(payload),
                            "when": str(payload.get("at") or ""),
                            "text": " ".join(str(payload["fact"]).split())})
    except Exception:  # noqa: BLE001 - a tie is offered, never required
        log.warning("page_same: the store's questions and facts could not be read",
                    exc_info=True)
    return out


def _bounded(rows: Sequence[dict[str, Any]], budget: int, first: set[str]
             ) -> list[dict[str, Any]]:
    """Inside `budget` tokens: the card-cited rows first, then newest first;
    shown in their own order."""
    from .page_cards import _tokens

    keep: set[str] = set()
    for row in [r for r in rows if r["ref"] in first] + sorted(
            (r for r in rows if r["ref"] not in first),
            key=lambda r: str(r.get("when") or ""), reverse=True):
        cost = _tokens(row["text"]) + 8
        if cost > budget and keep:
            continue
        keep.add(row["ref"])
        budget -= cost
    return [r for r in rows if r["ref"] in keep]


def evidence(store: StoreLike, pa: Mapping[str, Any], pb: Mapping[str, Any], *,
             na: Sequence[str], nb: Sequence[str], day: str,
             extra: Sequence[Mapping[str, Any]] = (),
             cache: dict[str, list[dict[str, Any]]] | None = None,
             later: Later | None = None) -> list[dict[str, Any]]:
    """What the one call is shown, each row `{token, side, ref, kind,
    standing, when, text}`: page A's rows (`a1`..), page B's (`b1`..), and
    the rows that TIE them (`t1`..) -- filed on both, or naming both
    (`names_both`), from either page or from the store's questions and
    facts (`extra`). A row filed on either page after the oldest ruling
    (`later`) carries `filed_id`, its `page.filed` row's id. Reads only."""
    filed: dict[str, int] = {}
    for pid in (str(pa["id"]), str(pb["id"])):
        for ref, (at, _standing) in ((later or {}).get(pid) or {}).items():
            filed[ref] = max(filed.get(ref, 0), at)
    rows_a = [{**r, "on_page": True, "filed_id": filed.get(r["ref"], 0)}
              for r in _rows(store, pa, day, cache)]
    rows_b = [{**r, "on_page": True, "filed_id": filed.get(r["ref"], 0)}
              for r in _rows(store, pb, day, cache)]
    on_b = {r["ref"] for r in rows_b}
    ties: dict[str, dict[str, Any]] = {}
    for row in [*rows_a, *rows_b, *extra]:
        ref = str(row["ref"])
        if ref in ties:
            continue
        both = (ref in on_b and any(r["ref"] == ref for r in rows_a))
        if both or names_both(row.get("text"), na, nb):
            ties[ref] = {k: row.get(k)
                         for k in ("ref", "kind", "standing", "when", "on_page", "filed_id",
                                   "text")}
            ties[ref]["text"] = truncate(" ".join(str(row.get("text") or "").split()), ROW_CHARS)
    side_a = _bounded([r for r in rows_a if r["ref"] not in ties], SIDE_TOKENS, card_refs(pa))
    side_b = _bounded([r for r in rows_b if r["ref"] not in ties], SIDE_TOKENS, card_refs(pb))
    tied = _bounded(list(ties.values()), TIE_TOKENS, set())
    out: list[dict[str, Any]] = []
    for side, rows in (("a", side_a), ("b", side_b), ("t", tied)):
        for n, row in enumerate(rows, 1):
            out.append({**row, "side": side, "token": f"{side}{n}"})
    return out


def _rows(store: StoreLike, page: Mapping[str, Any], day: str,
          cache: dict[str, list[dict[str, Any]]] | None) -> list[dict[str, Any]]:
    """A page's rows (`page_cards.all_rows`), read once a pass."""
    from .page_cards import all_rows

    pid = str(page["id"])
    if cache is None:
        return all_rows(store, page, day=day)
    if pid not in cache:
        cache[pid] = all_rows(store, page, day=day)
    return cache[pid]


def newer(row: Mapping[str, Any], ruled_at: float, ruled_id: int) -> bool:
    """Is a shown row newer than the ruling that held the pair apart? A row
    on either page: its `page.filed` row is after the ruling's ledger row. A
    row neither page holds: its own date is after the ruling's."""
    if row.get("on_page"):
        return int(row.get("filed_id") or 0) > ruled_id
    return _stamp(row.get("when")) > ruled_at


def messages(pa: Mapping[str, Any], pb: Mapping[str, Any], *, na: Sequence[str],
             nb: Sequence[str], kind: str, shown: Sequence[Mapping[str, Any]]
             ) -> list[dict[str, str]]:
    """The one call's prompt."""
    from .page_cards import has_card, render_card

    def row_line(r: Mapping[str, Any]) -> str:
        when = f", {str(r['when'])[:10]}" if r.get("when") else ""
        return f"[{r['token']}] ({r.get('standing')}, {r.get('kind')}{when}) {r.get('text')}"

    body: list[str] = []
    for label, page, names, side in (("A", pa, na, "a"), ("B", pb, nb, "b")):
        also = [n for n in names if n != page.get("name")]
        body += [f"Page {label}: {page.get('name')}"
                 + (f" (also goes by: {', '.join(also)})" if also else "")]
        body += ["Its card:", *(f"  {line}" for line in render_card(page))] \
            if has_card(page) else ["Its card: (none written yet)"]
        body += [f"Rows filed on page {label}:",
                 *([row_line(r) for r in shown if r["side"] == side] or ["  (none)"]), ""]
    body += ["Rows that tie the two (filed on both, or naming both):",
             *([row_line(r) for r in shown if r["side"] == "t"] or ["  (none)"])]
    return [{"role": "system", "content": SYSTEM.format(kind=kind)},
            {"role": "user", "content": "\n".join(body)}]


def read_verdict(reply: Mapping[str, Any], shown: Sequence[Mapping[str, Any]],
                 *, ruled_at: float = 0.0, ruled_id: int = 0) -> dict[str, Any]:
    """The reply as a verdict, every rule applied IN CODE: a cite is a token
    the call was shown (`goals.cited`'s rule; any other is dropped and
    counted); a same with no cited row that ties the two is refused, and so
    is a different citing nothing -- each kept as cannot tell, with why.
    A pair once ruled two (`ruled_at`: a 560 hold, a different, an undo)
    is made one only on a cited tie row NEWER than that ruling: a same on
    the evidence the ruling already had is refused. Pure."""
    by_token = {str(r["token"]): r for r in shown}
    cited: list[dict[str, Any]] = []
    unknown = 0
    raw = reply.get("cites")
    for item in raw if isinstance(raw, Sequence) and not isinstance(raw, str) else [raw]:
        found = _TOKEN.findall(str(item or "").lower())
        if not found:
            unknown += 1
        for tok in found:
            row = by_token.get(tok)
            if row is None:
                unknown += 1
            elif row not in cited:
                cited.append(row)
    said = str(reply.get("verdict") or "").strip().lower().replace(" ", "_")
    verdict, refused = said, ""
    if said not in VERDICTS:
        verdict, refused = CANNOT_TELL, REFUSED_NO_VERDICT
    elif said == SAME and not any(r["side"] == "t" for r in cited):
        verdict, refused = CANNOT_TELL, REFUSED_NAMES_ONLY
    elif said == SAME and ruled_id and not any(
            r["side"] == "t" and newer(r, ruled_at, ruled_id) for r in cited):
        verdict, refused = CANNOT_TELL, REFUSED_OLD_EVIDENCE
    elif said == DIFFERENT and not cited:
        verdict, refused = CANNOT_TELL, REFUSED_NO_CITE
    return {"verdict": verdict, "said": said, "refused": refused,
            "reason": truncate(" ".join(str(reply.get("reason") or "").split()), 300),
            "cites": [str(r["ref"]) for r in cited],
            "ties": [str(r["ref"]) for r in cited if r["side"] == "t"],
            "unknown_cites": unknown}


# --------------------------------------------------------- what it does


def _group(state: Mapping[str, Any], pid: str) -> set[str]:
    """A page and every entry merged into it."""
    out = {pid}
    for entry in interests.entries(state, status=None):
        if entry.get(interests.MERGED_INTO_FIELD):
            target = interests._merged_target(state, entry)
            if str(target.get(interests.ID_FIELD) or "") == pid:
                out.add(str(entry.get(interests.ID_FIELD) or ""))
    return out - {""}


def chain_refusal(state: Mapping[str, Any], recs: Mapping[str, Mapping[str, Any]],
                  a: str, b: str) -> str:
    """NO CHAIN: why `a` and `b` may not be made one though judged same, or
    "": a page already merged into one side was judged two with a page of
    the other (or the two were undone). BRIEF 766 (1): EVER judged two, not
    only last: a later cannot-tell does not lift the different before it
    (`_ruled_id`); only a merge of that pair does. Pure."""
    for x in sorted(_group(state, a)):
        for y in sorted(_group(state, b)):
            rec = recs.get(pair_key(x, y))
            if (x, y) != (a, b) and rec and (
                    settled(rec) == DIFFERENT
                    or (rec.get("_ruled_id") and settled(rec) != "merged")):
                return f"{x} and {y}, merged into these two, were judged two"
    return ""


def keeper(pa: Mapping[str, Any], pb: Mapping[str, Any], ea: Mapping[str, Any],
           eb: Mapping[str, Any], *, now: float) -> tuple[str, str]:
    """`(kept, gone)`: the page with more told and found rows keeps its key;
    on a tie the stronger interest, then the older page. Pure."""
    def rank(page: Mapping[str, Any], entry: Mapping[str, Any]) -> tuple[Any, ...]:
        return (-len(standing_refs(page)["tf"]),
                -abs(interests.decayed_charge(entry, now)),
                str(entry.get("created") or entry.get("last") or ""), str(page["id"]))

    first, second = sorted(((pa, ea), (pb, eb)), key=lambda pe: rank(*pe))
    return str(first[0]["id"]), str(second[0]["id"])


@interests.one_writer
def merge(store: StoreLike, a: str, b: str, *, cites: Sequence[str], judged: int | None,
          now: float) -> dict[str, Any]:
    """Make two pages one, AS THEY ARE NOW (read here, under the lock): ONE
    `page.merged` row first, naming every ref it moves and what the entries
    held, then the re-filings, the entry retired into the keeper, the name,
    and the two page rows. `{"refused": why}` with nothing written when the
    two are no longer two live pages of one kind, or a chain forbids it.
    Nothing is deleted."""
    from . import page_cards

    state = interests.load(store)
    ea, eb = interests.by_id(state, a), interests.by_id(state, b)
    pa, pb = pages.load_page(store, a), pages.load_page(store, b)
    if not (_live(pa, ea) and _live(pb, eb)) or interests.kind_of(ea) != interests.kind_of(eb):
        return {"refused": "not two live pages of one kind"}
    assert pa is not None and pb is not None and ea is not None and eb is not None
    recs = records(store)
    if settled(recs.get(pair_key(a, b))) == UNDONE:
        return {"refused": REFUSED_UNDONE}
    chain = chain_refusal(state, recs, a, b)
    if chain:
        return {"refused": chain}
    kept, gone = keeper(pa, pb, ea, eb, now=now)
    pk, pg = (pa, pb) if kept == a else (pb, pa)
    ek, eg = (ea, eb) if kept == a else (eb, ea)
    ruled = pk.get("unfiled") or {}
    have = {str(m["ref"]) for m in pages.members(pk)}
    moving = [m for m in pages.members(pg) if str(m["ref"]) not in have
              and (str(m["ref"]) not in ruled or ruled[str(m["ref"])] in pages.REFILED_AFTER)]
    name = str(eg.get("topic") or pg.get("name") or gone)
    added_names = [n for n in names_of(pg, eg)
                   if n.lower() not in [x.lower() for x in names_of(pk, ek)]]
    lifted = interests.held_apart(state, ek, eg)
    #: BRIEF 766 (2): the keeper's charge and its stamp, so an undo gives
    #: back what it had (decaying from there), never what is left after
    #: subtracting a carried charge from one that has since decayed.
    before = {"keep": {"names": list(ek.get(interests.NAMES_FIELD) or []),
                       "evidence": list(ek.get("evidence") or []),
                       "charge": float(ek.get("charge") or 0.0),
                       "last": ek.get("last")},
              "gone": {"status": eg.get("status"), "faded_at": eg.get("faded_at")},
              "keep_page": {"names": list(pk.get("names") or []),
                            "names_from": dict(pk.get("names_from") or {})}
              if "names_from" in pk else {}}
    moved = interests.retire_into(ek, eg, now, on=[])
    eg["merged_by"] = "judged"
    ek[interests.NAMES_FIELD] = [*(ek.get(interests.NAMES_FIELD) or []), *added_names]
    if lifted:
        state[interests.APART_MEMBER] = [
            p for p in (state.get(interests.APART_MEMBER) or ())
            if not (isinstance(p, (list, tuple)) and sorted(map(str, p)) == sorted((a, b)))]
    row = {"event": EV_MERGED, "pair": sorted((a, b)), "page": kept, "keep": kept,
           "gone": gone, "name": name, "names": added_names,
           "refs": [str(m["ref"]) for m in moving], "judged": judged,
           "cites": [str(c) for c in cites], "apart_lifted": lifted, "before": before,
           "carried": moved["carried"], "added": moved["added"],
           "at": round(float(now), 3), "ts": iso(now)}
    #: ONE row naming every ref moved, before any of them is, so a merge cut
    #: short is still undone from it. BRIEF 766 (5): BEFORE the entry is
    #: retired, and checked: NO MERGE WITHOUT ITS UNDO ROW. `once` hands a
    #: re-run (the interests row moved under the save) the row already
    #: written, never a second one.
    row_id = once(("page_same.merged", a, b), lambda: append_ledger(
        store, LEDGER_SOURCE, row, writer=WRITER))
    if row_id is None:
        return {"refused": "the merge row was not written"}
    interests.save(store, state, now=now)
    for m in moving:
        pages.file(store, pk, str(m["ref"]), kind=str(m.get("kind") or ""),
                   via=str(m.get("via") or pages.VIA_KEY),
                   standing=str(m.get("standing") or pages.THOUGHT), now=now,
                   words=m.get("words") or (), of=m.get("at"),
                   text=str(m.get("text") or ""), moved_from=gone)
    if "names_from" in pk:
        #: The card writer's names (550) carry the merged name, resting on
        #: the rows the verdict cited, so `sync_names` keeps it on the entry.
        pk["names"] = [*(pk.get("names") or []), *added_names]
        pk["names_from"] = {**(pk.get("names_from") or {}),
                            **{n: [str(c) for c in cites] for n in added_names}}
    page_cards.jump(pk, f"one page with {name}", now=now)
    pk["dirty"] = True
    pg["merged_into"] = kept
    pages.save_page(store, pk, now=now)
    pages.save_page(store, pg, now=now)
    return {"merged": row_id, "keep": kept, "gone": gone, "moved": len(moving), "name": name}


def _ledger_row(store: StoreLike, row_id: int) -> dict[str, Any] | None:
    rows = store.query("ledger", where={"id": int(row_id)}, limit=1)
    payload = rows[0].get("json") if rows else None
    return dict(payload) if isinstance(payload, Mapping) else None


@interests.one_writer
def unmerge(store: StoreLike, row_id: int, *, now: float, back: Sequence[str] | None = None,
            expect: int | None = None) -> dict[str, Any]:
    """UNDO a judged merge from its `page.merged` row: the rows it moved
    leave the keeper (`page.unfiled`, `pages.WHY_UNMERGED`: no ruling on the
    row), the name it gave leaves the keeper's names, the retired entry is
    live again with the status it had, the keeper's entry gives back the
    charge and evidence it took, and the two are held apart (the undo is a
    ruling that they are two; `settled`). ONE `page.unmerged` row. The page
    that went keeps every row it ever had, so both pages are as before.
    Nothing is deleted.

    BRIEF 964 (c): `back`, the refs `undo_plan` names (what the folded page
    held before the merge and what was filed under its name since), go back
    to the folded page instead of the row's own `refs`: each is filed on it
    when it is not there, then unfiled from the keeper, so the undo leaves
    no ref on both. `expect`: the count the dry run printed; any other
    count refuses with nothing written. Both cards are queued; the pair is
    held apart for good (`UNDONE`)."""
    row = _ledger_row(store, row_id)
    if row is None or row.get("event") != EV_MERGED:
        return {"refused": "not a merge row"}
    if any(r.get("of") == int(row_id) for r in pages.series(store, (EV_UNMERGED,))):
        return {"refused": "already undone"}
    back = [str(r) for r in (row.get("refs") or ())] if back is None else [str(r) for r in back]
    if expect is not None and len(back) != int(expect):
        return {"refused": f"{len(back)} refs go back, not the {int(expect)} expected"}
    kept, gone = str(row.get("keep") or ""), str(row.get("gone") or "")
    state = interests.load(store)
    ek, eg = interests.by_id(state, kept), interests.by_id(state, gone)
    pk, pg = pages.load_page(store, kept), pages.load_page(store, gone)
    if ek is None or eg is None or pk is None or pg is None:
        return {"refused": "a page of the merge is gone"}
    added = [str(n) for n in (row.get("names") or ())]
    before = row.get("before") or {}
    if before.get("keep_page"):
        pk["names"] = list(before["keep_page"].get("names") or [])
        pk["names_from"] = dict(before["keep_page"].get("names_from") or {})
    else:
        pk["names"] = [n for n in (pk.get("names") or ()) if n not in added]
        if isinstance(pk.get("names_from"), Mapping):
            pk["names_from"] = {k: v for k, v in pk["names_from"].items() if k not in added}
    ek[interests.NAMES_FIELD] = [n for n in (ek.get(interests.NAMES_FIELD) or ())
                                 if n not in added]
    took = set(map(str, row.get("added") or ()))
    had = before.get("keep") or {}
    if "charge" in had:
        #: BRIEF 766 (2): the charge it had, decaying from the stamp it had.
        ek["charge"] = round(max(-interests.CHARGE_MAX, min(
            interests.CHARGE_MAX, float(had.get("charge") or 0.0))), 6)
        ek["last"] = had.get("last") or ek.get("last")
    else:
        #: A merge row from before 766 kept no charge: subtract what it
        #: carried, never past zero (a liking undone is no dislike).
        interests._commit_decay(ek, now)
        now_charge = float(ek.get("charge") or 0.0)
        less = now_charge - float(row.get("carried") or 0.0)
        ek["charge"] = round(max(0.0, less) if now_charge >= 0 else min(0.0, less), 6)
    #: The evidence it had (what the cap pushed off comes back), then what it
    #: gained since that the merge did not bring.
    had_ev = [str(e) for e in (had.get("evidence") or ())]
    since = [e for e in (ek.get("evidence") or ())
             if str(e) not in took and str(e) not in had_ev]
    ek["evidence"] = [*had_ev, *since][-interests.EVIDENCE_KEEP:] if had_ev else [
        e for e in (ek.get("evidence") or ()) if str(e) not in took]
    for field in (interests.MERGED_INTO_FIELD, interests.MERGED_AT_FIELD,
                  interests.MERGED_ON_FIELD, "merged_by"):
        eg.pop(field, None)
    was = before.get("gone") or {}
    eg["status"] = str(was.get("status") or interests.ACTIVE)
    if was.get("faded_at"):
        eg["faded_at"] = was["faded_at"]
    else:
        eg.pop("faded_at", None)
    from .page_cards import _hold_apart

    _hold_apart(state, kept, gone)
    #: The interests row first (a moved row re-runs this writer cleanly).
    interests.save(store, state, now=now)
    pg["merged_into"] = ""
    for ref in back:
        m = pages.member(pk, ref)
        if m is not None and pages.member(pg, ref) is None:
            pages.file(store, pg, ref, kind=str(m.get("kind") or ""),
                       via=str(m.get("via") or pages.VIA_KEY),
                       standing=str(m.get("standing") or pages.THOUGHT), now=now,
                       words=m.get("words") or (), of=m.get("at"),
                       text=str(m.get("text") or ""), moved_from=kept)
        pages.unfile(store, pk, ref, why=pages.WHY_UNMERGED, now=now)
    from .page_cards import jump

    name = str(row.get("name") or gone)
    jump(pk, f"made two again with {name}", now=now)
    jump(pg, f"made two again with {pk.get('name') or kept}", now=now)
    pk["dirty"] = True
    pg["dirty"] = True
    pages.save_page(store, pk, now=now)
    pages.save_page(store, pg, now=now)
    out_id = append_ledger(store, LEDGER_SOURCE, {
        "event": EV_UNMERGED, "pair": sorted((kept, gone)), "page": kept, "of": int(row_id),
        "keep": kept, "gone": gone, "refs": list(row.get("refs") or ()), "back": back,
        "had": {kept: standing_refs(pk), gone: standing_refs(pg)},
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return {"unmerged": out_id, "keep": kept, "gone": gone, "back": len(back)}


def undo_plan(store: StoreLike, folded: str, kept: str) -> dict[str, Any]:
    """BRIEF 964 (c): what undoing FOLDED's merge into KEPT would move, READ
    ONLY. `{"refused": why}` unless FOLDED is merged into KEPT now (its page's
    `merged_into`) by a `page.merged` row not undone. Else `row_id` (the
    newest such row, the one `unmerge` undoes) and `back`: the refs on the
    keeper that go back to the folded page --

    * every ref any standing merge of this pair moved (`refs`), and
    * every row filed on the keeper since the first of them under a name of
      the folded page's own (the row's words hold every word of the merged
      name, or a name the merge added, and no name the keeper had before),

    less `stays`: a ref the folded page's own card ruled out of it (it is
    not filed back where it was ruled out; it stays on the keeper)."""
    pk, pg = pages.load_page(store, kept), pages.load_page(store, folded)
    if pk is None or pg is None:
        return {"refused": "a page of the pair is not in the store"}
    if str(pg.get("merged_into") or "") != kept:
        return {"refused": f"{folded} is not merged into {kept} now"}
    undone = {int(r.get("of") or 0) for r in pages.series(store, (EV_UNMERGED,))}
    rows = [r for r in pages.series(store, (EV_MERGED,))
            if str(r.get("keep") or "") == kept and str(r.get("gone") or "") == folded
            and int(r.get("_id") or 0) not in undone]
    if not rows:
        return {"refused": f"no standing page.merged row of {folded} into {kept}"}
    first = int(rows[0]["_id"])
    keep_had = {n.lower() for r in rows for n in
                ((r.get("before") or {}).get("keep") or {}).get("names") or ()}
    keep_had |= {str(pk.get("name") or "").lower()}
    own = [n for n in dict.fromkeys(str(x) for r in rows
                                    for x in (r.get("name"), *(r.get("names") or ())) if x)
           if n.lower() not in keep_had and words(n)]
    on_keeper = {str(m["ref"]) for m in pages.members(pk)}
    moved = [str(ref) for r in rows for ref in (r.get("refs") or ())]
    since: list[str] = []
    for row in store.query("ledger", where={"source": LEDGER_SOURCE, "event": [pages.EV_FILED],
                                            "id": {">": first}}, order="id"):
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("event") != pages.EV_FILED \
                or str(payload.get("page") or "") != kept:
            continue
        said = set(words(" ".join([str(payload.get("text") or ""),
                                   *map(str, payload.get("words") or ())])))
        if str(payload.get("from") or "") == folded or any(
                set(words(n)) <= said for n in own):
            since.append(str(payload.get("ref") or ""))
    ruled = pg.get("unfiled") or {}
    back, stays = [], []
    for ref in dict.fromkeys([*moved, *since]):
        if not ref or ref not in on_keeper:
            continue
        if ref in ruled and ruled[ref] not in pages.REFILED_AFTER:
            stays.append(ref)
        else:
            back.append(ref)
    return {"row_id": int(rows[-1]["_id"]), "merges": [int(r["_id"]) for r in rows],
            "folded": folded, "kept": kept, "folded_name": str(pg.get("name") or folded),
            "kept_name": str(pk.get("name") or kept), "back": back, "stays": stays,
            "moved": len([r for r in dict.fromkeys(moved) if r in on_keeper]),
            "since": len([r for r in dict.fromkeys(since) if r in on_keeper])}


def standing_merges(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 964 (c): `undo_plan` for every page whose `merged_into` is set
    now, by folded id. READ ONLY."""
    return [undo_plan(store, str(p["id"]), str(p["merged_into"])) | {
        "folded": str(p["id"]), "kept": str(p["merged_into"])}
        for p in sorted(pages.all_pages(store), key=lambda p: str(p.get("id") or ""))
        if p.get("merged_into")]


@interests.one_writer
def apply_verdict(store: StoreLike, a: str, b: str, verdict: Mapping[str, Any], *,
                  now: float, tie: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One verdict kept as a `page.judged` row, with what each page held
    (`had`: what a later judgement is due on) and, BRIEF 964 (a), the tie
    that offered the pair (`cosine`, `name_alike`), and done: same merges
    (`merge`), different holds the two apart, cannot tell does nothing
    more -- no question is put to him."""
    from .page_cards import _apart

    pa, pb = pages.load_page(store, a), pages.load_page(store, b)
    if pa is None or pb is None:
        return {"refused": "a page is gone"}
    out: dict[str, Any] = {"verdict": verdict.get("verdict")}
    if verdict.get("verdict") == DIFFERENT:
        #: The interests row first (a moved row re-runs this writer cleanly).
        state = interests.load(store)
        if _apart(store, state, a, b, now=now):
            interests.save(store, state, now=now)
        out["apart"] = True
    row = {"event": EV_JUDGED, "pair": sorted((a, b)), "page": a, "other": b,
           **{k: verdict.get(k) for k in ("verdict", "said", "refused", "reason", "cites",
                                          "ties", "unknown_cites")},
           "had": {a: standing_refs(pa), b: standing_refs(pb)},
           "at": round(float(now), 3), "ts": iso(now)}
    if tie is not None:
        row.update({k: tie.get(k) for k in ("cosine", "name_alike", "name_how")})
    out["judged"] = once(("page_same.judged", a, b), lambda: append_ledger(
        store, LEDGER_SOURCE, row, writer=WRITER))
    if verdict.get("verdict") == SAME:
        out.update(merge(store, a, b, cites=verdict.get("cites") or (),
                         judged=out["judged"], now=now))
    return out


# ---------------------------------------------------------------- the night


def name_alike(a_names: Sequence[str], b_names: Sequence[str]) -> float:
    """How alike two pages' names are: the best ratio of any two of their
    names' words. Pure."""
    best = 0.0
    for x in a_names:
        for y in b_names:
            wx, wy = " ".join(words(x)), " ".join(words(y))
            if wx and wy:
                best = max(best, difflib.SequenceMatcher(None, wx, wy).ratio())
    return round(best, 4)


def tonight_merged(store: StoreLike, since: float) -> set[str]:
    """BRIEF 766 (4): both pages of every `page.merged` row at or after
    `since` (the night's due list), less any undone. Raises on a store
    fault, as the rest of the pass does."""
    out: set[str] = set()
    if not since:
        return out
    undone = {int(r.get("of") or 0) for r in pages.series(store, (EV_UNMERGED,))}
    for row in pages.series(store, (EV_MERGED,)):
        if int(row.get("_id") or 0) in undone or _stamp(row.get("at") or row.get("ts")) < since:
            continue
        out |= {str(p) for p in (row.get("pair") or ()) if p}
    return out


def judge(store: StoreLike, digest: Any, *, now: float, day: str,
          started: Callable[[], float], closed: Callable[[], bool],
          waited: Callable[[Sequence[Mapping[str, Any]], str], Any]) -> dict[str, Any]:
    """The night's judgements, at the HEAD of the `page_cards` leg, before
    its cards (BRIEF 771): ONE CALL A DUE PAIR (`page_cards.ask`, its tier,
    its hold, its parse retry). NO COUNT BOUNDS THEM (Ryan's rule: pressure,
    not caps): the pair due longest goes first (`since`), then a pair with a
    row tying it beyond the names, then the pairs by how alike their names
    are (`name_alike`), and calls are started while the
    pass's turn (`page_cards.turn_s`, the leg's own budget) and the window
    last. A voice turn holds a call as it holds a card's (`call_json`'s
    wait on the gateway's hold); a hold the window outlasts, or a call no
    model answered, stops the calls (`stop`, `deferred`: the night is offered
    again). Whatever is not reached stays due, in this order, and a turn
    that ran out says so (`turned`: the leg yields and is offered again
    inside the window). A pair one of whose pages merged tonight waits for
    the next night (NO CHAIN)."""
    from . import page_cards
    from .nightly import HELD_WHY, deferrable_why

    due_at, due = load_due(store)
    out: dict[str, Any] = {"due": len(due), "calls": 0, "judged": {}, "merged": [],
                           "refused": {}, "failed": {}, "unreached": [], "stop": "",
                           "deferred": False, "turned": False, "order": []}
    if not due:
        return out
    recs = records(store)
    later = filed_since(store, recs)
    state = interests.load(store)
    extra = _store_rows(store, day=day)
    cache: dict[str, list[dict[str, Any]]] = {}
    ready: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for pair in due:
        a, b = str(pair.get("a") or ""), str(pair.get("b") or "")
        pa, pb = pages.load_page(store, a), pages.load_page(store, b)
        ea, eb = interests.by_id(state, a), interests.by_id(state, b)
        if not (_live(pa, ea) and _live(pb, eb)):
            continue
        assert pa is not None and pb is not None
        rec = recs.get(pair_key(a, b))
        if not due_why(rec, pa, pb, later):
            continue  # judged since it was found due (a pass after a yield)
        na, nb = names_of(pa, ea), names_of(pb, eb)
        #: BRIEF 964 (a): the tie again, as the pages stand now (a due list
        #: written before 964, or a card re-cut since, offers nothing).
        tie = tie_of(na, nb, card_vector(store, pa), card_vector(store, pb))
        if not tie["tied"]:
            out["refused"][pair_key(a, b)] = REFUSED_UNTIED
            continue
        shown = evidence(store, pa, pb, na=na, nb=nb, day=day, extra=extra, cache=cache,
                         later=later)
        tied = any(r["side"] == "t" for r in shown)
        alike = name_alike(na, nb)
        #: BRIEF 771: oldest due first (a pair a window left unjudged opens
        #: the next night), then a tie beyond the names, then names alike.
        since = float(pair.get("since") or due_at)
        ready.append(((since, not tied, -alike, a, b),
                      {"a": a, "b": b, "pa": pa, "pb": pb, "na": na, "nb": nb,
                       "shown": shown, "kind": str(pair.get("kind") or "subject"),
                       "tie": tie,
                       "ruled_at": float((rec or {}).get("_ruled_at") or 0.0),
                       "ruled_id": int((rec or {}).get("_ruled_id") or 0)}))
    ready.sort(key=lambda r: r[0])
    out["order"] = [pair_key(r[1]["a"], r[1]["b"]) for r in ready]
    #: BRIEF 766 (4): a page merged TONIGHT (since the `pages` leg found the
    #: due pairs), in an earlier pass before a yield too, is not judged again.
    touched: set[str] = tonight_merged(store, due_at)
    for _rank, item in ready:
        a, b = item["a"], item["b"]
        key = pair_key(a, b)
        if not out["stop"] and not closed() and \
                page_cards.turn_clock() - started() > page_cards.turn_s():
            out["turned"] = True
        if out["stop"] or out["turned"] or closed() or a in touched or b in touched:
            out["unreached"].append(key)
            continue
        asked = messages(item["pa"], item["pb"], na=item["na"], nb=item["nb"],
                         kind=item["kind"], shown=item["shown"])
        reply, why, tries = page_cards.ask(
            digest, asked, SCHEMA, schema_name="page_same", max_tokens=MAX_TOKENS,
            consumer=CONSUMER, pid=key, started=started())
        out["calls"] += len(tries)
        waited(tries, key)
        if reply is None:
            out["failed"][key] = why
            out["unreached"].append(key)
            if why == HELD_WHY or deferrable_why({"why": why}) or why.startswith("no gateway"):
                out["stop"] = why
                out["deferred"] = why == HELD_WHY or bool(deferrable_why({"why": why}))
            continue
        verdict = read_verdict(reply, item["shown"], ruled_at=item["ruled_at"],
                               ruled_id=item["ruled_id"])
        done = apply_verdict(store, a, b, verdict, now=now,
                             tie={k: v for k, v in item["tie"].items() if k != "tied"})
        out["judged"][key] = verdict["verdict"]
        if verdict["refused"]:
            out["refused"][key] = verdict["refused"]
        if done.get("merged") is not None:
            out["merged"].append({"keep": done["keep"], "gone": done["gone"],
                                  "name": done.get("name"), "ties": verdict["ties"]})
            touched |= {a, b}
        elif done.get("refused"):
            out["refused"][key] = str(done["refused"])
        log.info("page_same: %s judged %s%s", key, verdict["verdict"],
                 f" ({verdict['refused']})" if verdict["refused"] else "")
    return out


__all__ = [
    "CANNOT_TELL", "CONSUMER", "DIFFERENT", "DUE_MEMBER", "EVENTS", "EV_JUDGED", "EV_MERGED",
    "EV_UNMERGED", "PAGE_TIE_COSINE", "REFUSED_NAMES_ONLY", "REFUSED_OLD_EVIDENCE",
    "REFUSED_NO_CITE", "REFUSED_UNDONE", "REFUSED_UNTIED", "SAME", "UNDONE",
    "SCHEMA", "VERDICTS", "apply_verdict", "candidates", "card_vector", "chain_refusal",
    "cosine", "due_why", "standing_merges", "tie_of", "undo_plan",
    "evidence", "how_near", "judge", "keeper", "load_due", "merge", "messages", "name_alike",
    "newer", "filed_since",
    "names_both", "names_of", "note_due", "read_verdict", "records", "settled",
    "standing_refs", "tonight_merged", "unmerge", "words",
]
