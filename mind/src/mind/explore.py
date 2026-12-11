"""BRIEF 928: EXPLORING, a solo act that reads outward from its own ground.

personality.md 4.4, 5.2, 5.3, 6; decisions 331, 385, 387; Ryan: "I'd like it
to have sources of its own, yes". Bored, the robot may choose (relief's
`explore`) to read outward from what is its own:

* WHAT IT LIKES, read through ONE function, `likes` ("what it likes, most
  first": its gated positive tastes on the standing row, then its strong likes
  among its opinions). Brief 947b moves that seam and nothing else here.
* its WORKED interests (an interest with evidence, never a person's, never
  one about its own workings);
* the soul's CARE observations (`mind.self.*`, section `care`, never his view).

Each is a GROUND. The pass reads a NEIGHBOUR of one (something near it that it
has not read about) or a story of the day from his feed that touches one; his
feed stays his for everything else. Which by pressure (`pick`), never a
schedule or a quota: a ground's weight, times the worth an interest it found
by exploring near it adds (`OWN_WORTH`), times its recency damping (it rests
after it was explored, halving back in `DAMP_HL_S`).

WHAT IT TAKES (`take`, after the pass, by the inner life's mull): a pass that
kept a sourced finding AND named it on a `FOUND:` line (what it read and
wants more of) mints an interest of origin `own` with that first finding and
its source (`interests.mint_own`); each site it read is noted on its own short
list of sources.

ITS OWN SOURCES GO BY USE (brief 928b; none is seeded, no threshold gates
them). A site `h` carries a use `u_h` in [0, L) (`USE_LIMIT` L = 1) that
fades continuously while unread and rises at each read by less the nearer it
is to L (its shape, not a clamp):

    u(t)     = u(t0) * 0.5 ** ((t - t0) / H)        H = `USE_HL_S` (10 days)
    u_read   = u + g * (L - u)                      g = `READ_GAIN` (0.2)

Read every P, it settles (just after a read) at `g / (1 - (1-g) * 0.5**(P/H))`:
0.789 under a read a day, 0.394 a week, 0.222 a month (30 d). The list is the
sites most used first (`kept_sources`); every stored site is on it. Storage
tidies a site whose use has faded under `USE_FLOOR` (0.001, about 76 days
after one read): a storage tidy, not a gate, since below it the site is last
on the list anyway. A source the pass is exploring near is OPENED (the most
used near it): fetched as web text (the feed's guarded read) and shown to the
pass FENCED AS DATA (`goals.fenced_reading`); opening it is a read, so a
source it keeps reading stays used and one it never opens fades. ONE opened
source per pass, `OPENED_CHARS` of it, is the PROMPT BUDGET (`OPEN_MAX`).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    clamp,
    epoch,
    iso,
    local_date,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.explore")

WRITER = "mind.explore"
STATE = "mind.explore"
LEDGER_SOURCE = "becoming"
EVENT = "explore.pass"

#: The grounds' kinds.
GROUND_TASTE = "taste"
GROUND_INTEREST = "interest"
GROUND_CARE = "care"
GROUND_KINDS: tuple[str, ...] = (GROUND_TASTE, GROUND_INTEREST, GROUND_CARE)
#: What it reads near a ground: a neighbour found by its own search, or a
#: story of the day from his feed that touches the ground.
VIA_NEIGHBOUR = "neighbour"
VIA_FEED = "feed"
VIA_SOURCE = "source"

#: An opinion of its own (`subject` reachy) is a strong like at this taste
#: (`interests.STRONG_TASTE`, `becoming`'s promotion bar).
STRONG_LIKE = 0.5
#: The soul's care observations weigh by their strength, cut at this.
CARE_FLOOR = 0.2
#: A care sentence as a ground's label.
LABEL_CHARS = 120
#: How many grounds of each kind are weighed.
GROUNDS_EACH = 6
#: An interest found by exploring raises the worth of exploring near its
#: ground by its charge times this.
OWN_WORTH = 1.0
#: A ground just explored rests: its damping is `1 - 0.5 ** (age / DAMP_HL_S)`.
DAMP_HL_S = 6 * 3600.0
#: A story of the day that touches a ground is fresher than a neighbour its
#: own search finds: its weight times this.
FEED_EDGE = 1.2
#: The feed rows read: the day's.
FEED_DAY_S = 86400.0

#: THE SOURCE LIST'S SHAPE, by use (module docstring): its limit, the half-
#: life of its fade, what a read adds of the room left under the limit.
USE_LIMIT = 1.0
USE_HL_S = 10 * 86400.0
READ_GAIN = 0.2
#: A STORAGE TIDY, NOT A GATE: a site whose use has faded under this is
#: removed from the stored row (it would be last on the list anyway).
USE_FLOOR = 0.001
#: The grounds a site was read near (its labels), newest kept.
ABOUT_MAX = 3
#: THE PROMPT BUDGET: how many of its sources are opened into one pass's
#: prompt, and a fetched source's text shown to the pass, fenced.
OPEN_MAX = 1
OPENED_CHARS = 1200

#: The pass's yields, `mood.RELIEF_SHARES[mood.ACT_EXPLORE]`'s keys.
YIELD_KEPT = "kept"
YIELD_WROTE = "wrote"
YIELD_DRY = "dry"

TOPIC_CHARS = 160

#: The frame the exploring pass is shown, beside `TOPIC_OBSERVATION`.
FRAME_NEIGHBOUR = (
    "You are exploring on your own, outward from {ground}. Read about something "
    "NEAR it that you have not read about yet, a neighbour of it, and not "
    "{label} itself. Nobody asked you to; this is your own reading.")
FRAME_FEED = (
    "You are exploring on your own: a story of the day from his news feed "
    "touches {ground}. Read it for what touches {label}, your own liking; the "
    "story is his feed's, the reading is yours.")
FRAME_WANT = (
    "If you read something you want more of, end with one line "
    "FOUND: <its short name>.")
GROUND_WORDS: Mapping[str, str] = {
    GROUND_TASTE: "something you like, {label}",
    GROUND_INTEREST: "an interest you have worked on, {label}",
    GROUND_CARE: "something you care about ({label})",
}


# -------------------------------------------------------------- the grounds


def likes(store: StoreLike) -> list[tuple[str, float]]:
    """THE TASTE SEAM (928; brief 947b moves it): WHAT IT LIKES, MOST FIRST,
    as `(label, charge)`. Its gated positive tastes of things in the world
    (the standing row, `taste.load_standing`; a concept-taste about a kind of
    moment and a feeling about its circumstances are not among them), then its
    strong likes among its own opinions (`subject` reachy), one per label,
    the stronger kept. Never raises."""
    from . import taste

    best: dict[str, tuple[str, float]] = {}

    def add(label: str, charge: float) -> None:
        label = " ".join(str(label or "").split())
        key = label.lower()
        if label and charge > 0 and (key not in best or charge > best[key][1]):
            best[key] = (label, round(float(charge), 4))

    try:
        standing = taste.load_standing(store)
        for key, row in (standing.get("targets") or {}).items():
            if not isinstance(row, Mapping) or str(key).startswith(taste.CONCEPT_PREFIX):
                continue
            add(str(row.get("label") or key), taste.gated(row))
    except Exception:  # noqa: BLE001 - no taste read is no taste ground
        log.warning("explore: the tastes could not be read", exc_info=True)
    try:
        from .interests import TASTE_SUBJECT
        from .spent import opinion_taste

        row = read_state(store, "mind.opinions") or {}
        for key, o in (row.get("opinions") or {}).items():
            if not isinstance(o, Mapping) or str(o.get("subject") or "") != TASTE_SUBJECT \
                    or str(o.get("status") or "active") != "active":
                continue
            liked = opinion_taste(o)
            if liked >= STRONG_LIKE:
                add(str(o.get("target") or key), liked)
    except Exception:  # noqa: BLE001
        log.warning("explore: the opinions could not be read", exc_info=True)
    return sorted(best.values(), key=lambda t: (-t[1], t[0].lower()))


def _worked(store: StoreLike) -> list[tuple[str, float, float]]:
    """Its worked interests: `(topic, charge, own_charge)`; `own_charge` is
    the charge of an interest of origin `own` (it found it by exploring)."""
    from . import interests

    out = []
    for e in interests.top(interests.load(store), None):
        topic = str(e.get("topic") or "").strip()
        if not topic or not e.get("evidence") or e.get(interests.HELD_FIELD) \
                or interests.kind_of(e) == interests.KIND_PERSON \
                or interests.is_workings(topic):
            continue
        charge = clamp(as_float(e.get("charge")), 0.0, 1.0)
        own = charge if str(e.get(interests.ORIGIN_FIELD) or "") == interests.ORIGIN_OWN \
            else 0.0
        out.append((topic, charge, own))
    return out


def _cares(store: StoreLike, now: float) -> list[tuple[str, float]]:
    """The soul's care observations, its own (never his view), by strength."""
    from . import selfhood

    out = []
    for obs in selfhood.observations(store).values():
        if str(obs.get("section") or "") != "care" or obs.get("his_view") \
                or str(obs.get("origin") or "") == selfhood.ORIGIN_HIS:
            continue
        s = selfhood.strength(obs, now)
        text = " ".join(str(obs.get("sentence") or "").split())
        if text and s >= CARE_FLOOR:
            out.append((truncate(text, LABEL_CHARS), round(s, 4)))
    out.sort(key=lambda t: -t[1])
    return out


def grounds(store: StoreLike, now: float) -> list[dict[str, Any]]:
    """Its own ground, each `{kind, label, weight}`: its likes (`likes`), its
    worked interests and its care observations, `GROUNDS_EACH` of each kind.
    Each leg fail-soft."""
    out: list[dict[str, Any]] = []
    out += [{"kind": GROUND_TASTE, "label": label, "weight": w}
            for label, w in likes(store)[:GROUNDS_EACH]]
    try:
        out += [{"kind": GROUND_INTEREST, "label": t, "weight": round(c, 4)}
                for t, c, _own in _worked(store)[:GROUNDS_EACH]]
    except Exception:  # noqa: BLE001
        log.warning("explore: the interests could not be read", exc_info=True)
    try:
        out += [{"kind": GROUND_CARE, "label": t, "weight": s}
                for t, s in _cares(store, now)[:GROUNDS_EACH]]
    except Exception:  # noqa: BLE001
        log.warning("explore: the soul's care could not be read", exc_info=True)
    return out


def touches(text: object, label: object) -> bool:
    """A text (a story's title) is on a ground: the one matcher's turn mode."""
    from . import subject

    return bool(str(text or "").strip() and str(label or "").strip()
                and subject.turn_on(str(text), str(label)))


def _day_feed(store: StoreLike, now: float) -> list[dict[str, Any]]:
    """The day's `feed_item` rows (title, link, source): his feed's. Never
    reads the briefing's config."""
    from . import feed

    try:
        rows = feed.new_rows(store, None, now=now)
    except Exception:  # noqa: BLE001 - no feed read is no story
        log.warning("explore: the feed rows could not be read", exc_info=True)
        return []
    out = []
    for r in rows:
        at = epoch(r.get("first_seen")) or as_float(r.get("at"), now)
        if str(r.get("title") or "").strip() and now - at <= FEED_DAY_S:
            out.append({"title": str(r["title"]).strip(), "link": str(r.get("link") or ""),
                        "source": str(r.get("source") or "")})
    return out


def damping(state: Mapping[str, Any], label: str, now: float) -> float:
    """A ground explored at `t` rests: `1 - 0.5 ** ((now - t) / DAMP_HL_S)`."""
    at = (state.get("explored") or {}).get(str(label).lower())
    if not isinstance(at, (int, float)):
        return 1.0
    return round(1.0 - 0.5 ** (max(0.0, now - float(at)) / DAMP_HL_S), 4)


def worth(store: StoreLike, label: str) -> float:
    """An interest it found by exploring near `label` raises the worth of
    exploring there: `1 + OWN_WORTH x` the charge of its own interests whose
    ground is `label` (or that are on it)."""
    from . import interests

    lift = 0.0
    for e in interests.entries(interests.load(store)):
        if str(e.get(interests.ORIGIN_FIELD) or "") != interests.ORIGIN_OWN:
            continue
        first = e.get(interests.FIRST_FINDING_FIELD) or {}
        ground = str(first.get("ground") or "") if isinstance(first, Mapping) else ""
        if ground.lower() == str(label).lower() or touches(e.get("topic"), label):
            lift += clamp(as_float(e.get("charge")), 0.0, 1.0)
    return round(1.0 + OWN_WORTH * lift, 4)


def pick(store: StoreLike, now: float) -> dict[str, Any] | None:
    """WHAT IT EXPLORES NOW, by pressure: every ground's neighbour at
    `weight x worth x damping`, and every story of the day that touches a
    ground at that times `FEED_EDGE`; the highest. None with no ground (an
    empty ground is a true answer). Its plan: `{via, topic, why, ground,
    story?, open?, score}`; `open` is a listed source of its own it read
    near this ground, to be fetched and shown fenced."""
    found = grounds(store, now)
    if not found:
        return None
    state = load(store)
    stories = _day_feed(store, now)
    best: tuple[float, dict[str, Any]] | None = None
    for g in found:
        base = as_float(g["weight"]) * worth(store, g["label"]) * damping(state, g["label"], now)
        if base <= 0:
            continue
        cands = [(base, {"via": VIA_NEIGHBOUR, "ground": g})]
        cands += [(base * FEED_EDGE, {"via": VIA_FEED, "ground": g, "story": s})
                  for s in stories if touches(s["title"], g["label"])]
        for score, plan in cands:
            if best is None or score > best[0]:
                best = (score, plan)
    if best is None:
        return None
    score, plan = best
    g = plan["ground"]
    label = str(g["label"])
    if plan["via"] == VIA_FEED:
        plan["topic"] = truncate(plan["story"]["title"], TOPIC_CHARS)
        plan["why"] = f"exploring: a story of the day touches {label}"
    else:
        plan["topic"] = truncate(f"a neighbour of {label}", TOPIC_CHARS)
        plan["why"] = f"exploring outward from {g['kind']} {label}"
    opened = open_for(state, label, now)
    if opened:
        plan["open"] = opened
    plan["score"] = round(score, 4)
    return plan


def frame(plan: Mapping[str, Any], read: Sequence[Mapping[str, Any]] = ()) -> str:
    """The lines the exploring pass is shown: what it explores from, the
    FOUND line it marks a want with, and its own source's text FENCED AS
    DATA when one was opened."""
    g = plan.get("ground") if isinstance(plan.get("ground"), Mapping) else {}
    label = str(g.get("label") or "")
    ground = GROUND_WORDS.get(str(g.get("kind") or ""), "{label}").format(label=label)
    head = FRAME_FEED if plan.get("via") == VIA_FEED else FRAME_NEIGHBOUR
    lines = [head.format(ground=ground, label=label), FRAME_WANT]
    if read:
        from .goals import fenced_reading

        lines.append("A source of your own you came back to, near it:")
        lines.append(fenced_reading([{"source": r.get("source"),
                                      "text": truncate(r.get("text"), OPENED_CHARS)}
                                     for r in read]))
    return "\n".join(lines)


# ------------------------------------------------------------ the source list


def empty_state() -> dict[str, Any]:
    return {"sources": {}, "explored": {}}


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE) or {}
    sources = row.get("sources") if isinstance(row.get("sources"), Mapping) else {}
    explored = row.get("explored") if isinstance(row.get("explored"), Mapping) else {}
    return {**{k: v for k, v in row.items() if k not in ("sources", "explored")},
            "sources": {str(k): (dict(v) if "use" in v else _seed_use(v))
                        for k, v in sources.items() if isinstance(v, Mapping)},
            "explored": {str(k): float(v) for k, v in explored.items()
                         if isinstance(v, (int, float))}}


def host_of(url: object) -> str:
    """A source's site: its host, `www.` off. "" for no web address."""
    try:
        host = (urlsplit(str(url or "").strip()).hostname or "").lower()
    except ValueError:
        return ""
    return host.removeprefix("www.")


def use_at(entry: Mapping[str, Any], now: float) -> float:
    """A site's use now: its stored `use` faded from `at` by `USE_HL_S`."""
    u = as_float(entry.get("use"))
    dt = max(0.0, float(now) - as_float(entry.get("at"), float(now)))
    return u * 0.5 ** (dt / USE_HL_S)


def _read_use(u: float) -> float:
    """One read: `u + READ_GAIN * (USE_LIMIT - u)`, less the nearer the limit."""
    return u + READ_GAIN * (USE_LIMIT - u)


def _seed_use(entry: Mapping[str, Any], tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """MIGRATION (928b): a 928 row kept its distinct read days (`days`, local
    dates) and its newest read (`last`); its use is seeded by replaying one
    read on each of those days, placed back from `last` by their distance in
    days, so it fades from there as any read would."""
    from datetime import date

    out = {k: v for k, v in entry.items() if k not in ("days", "listed")}
    last = as_float(entry.get("last"))
    try:
        newest = date.fromisoformat(local_date(last, tz))
        back = sorted({(newest - date.fromisoformat(str(d))).days
                       for d in entry.get("days") or ()}, reverse=True)
    except ValueError:
        back = [0]
    u, at = 0.0, None
    for k in back or [0]:
        t = last - max(0, k) * 86400.0
        u = _read_use(use_at({"use": u, "at": at if at is not None else t}, t))
        at = t
    out["use"], out["at"] = round(u, 6), round(last, 3)
    return out


def note_read(state: dict[str, Any], url: str, *, label: str, now: float,
              tz: str = DEFAULT_TZ) -> str:
    """One read of a site: its use faded to now, then raised by a read.
    Returns the host, or "" for no web address. Pure on `state`."""
    del tz  # by use, not by day
    host = host_of(url)
    if not host:
        return ""
    sources = state.setdefault("sources", {})
    entry = dict(sources.get(host) or {"url": str(url)[:300], "about": []})
    entry["use"] = round(_read_use(use_at(entry, now)), 6)
    entry["at"] = entry["last"] = round(float(now), 3)
    about = [a for a in entry.get("about") or () if str(a).lower() != label.lower()]
    entry["about"] = ([*about, label] if label else about)[-ABOUT_MAX:]
    sources[host] = entry
    return host


def fade(state: dict[str, Any], now: float) -> list[str]:
    """THE STORAGE TIDY (not a gate): a site whose use has faded under
    `USE_FLOOR` is removed from the stored row. Returns the hosts removed.
    Pure on `state`."""
    sources = state.setdefault("sources", {})
    dropped = [h for h, e in sources.items() if use_at(e, now) < USE_FLOOR]
    for h in dropped:
        sources.pop(h, None)
    return dropped


def kept_sources(state: Mapping[str, Any], now: float) -> list[str]:
    """Its own list: every site it keeps, the most used now first."""
    sources = state.get("sources") or {}
    return sorted(sources, key=lambda h: (-use_at(sources[h], now), h))


def open_for(state: Mapping[str, Any], label: str, now: float) -> dict[str, str] | None:
    """The most used source it read near `label` (`OPEN_MAX`, the prompt
    budget, is one), as `{host, url}`; None when none is."""
    sources = state.get("sources") or {}
    near = [h for h in kept_sources(state, now)
            if label.lower() in (str(a).lower() for a in sources[h].get("about") or ())]
    if not near:
        return None
    host = near[:OPEN_MAX][0]
    return {"host": host, "url": str(sources[host].get("url") or f"https://{host}/")}


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, dict(state), writer=WRITER)


# ---------------------------------------------------------------- the take


def yield_of(got: Mapping[str, Any]) -> str:
    """What the pass yielded: `kept` a sourced finding, `wrote` a line, `dry`."""
    found = [f for f in (got.get("found") or ())
             if isinstance(f, Mapping) and str(f.get("text") or "").strip()
             and str(f.get("source") or "").strip()]
    if found:
        return YIELD_KEPT
    if str(got.get("gist") or "").strip() or any(str(n or "").strip()
                                                  for n in got.get("noted") or ()) \
            or any(str(w or "").strip() for w in got.get("wondered") or ()):
        return YIELD_WROTE
    return YIELD_DRY


def take(store: StoreLike, plan: Mapping[str, Any], got: Mapping[str, Any], *,
         now: float, tz: str = DEFAULT_TZ,
         opened: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """After an exploring pass: the sites it read and the source it opened go
    on its list (`note_read`, then `fade`); a sourced finding it marked on a
    `FOUND:` line (wanting more of it) mints an interest of origin `own` with
    that first finding and its source. One `explore.pass` row. Never raises."""
    from . import interests

    g = plan.get("ground") if isinstance(plan.get("ground"), Mapping) else {}
    label = str(g.get("label") or "")
    out: dict[str, Any] = {"event": EVENT, "at": round(float(now), 3), "ts": iso(now),
                           "via": str(plan.get("via") or ""), "ground": dict(g),
                           "topic": str(plan.get("topic") or ""),
                           "yield": yield_of(got), "run_id": got.get("run_id")}
    try:
        state = load(store)
        state["explored"][label.lower()] = round(float(now), 3)
        read = [str(r.get("url") or r.get("source") or "") for r in opened if r.get("ok")]
        found = [f for f in (got.get("found") or ())
                 if isinstance(f, Mapping) and str(f.get("text") or "").strip()
                 and str(f.get("source") or "").strip()]
        hosts = [note_read(state, u, label=label, now=now, tz=tz)
                 for u in [*read, *(str(f["source"]) for f in found)]]
        out["read"] = sorted({h for h in hosts if h})
        out["dropped"] = fade(state, now)
        out["kept"] = kept_sources(state, now)
        state["last_pass"] = {k: out[k] for k in ("at", "via", "topic", "yield")}
        save(store, state)
    except Exception:  # noqa: BLE001 - the list never costs the finding
        log.warning("explore: the source list was not kept", exc_info=True)
    name = " ".join(str(got.get("found_name") or "").split())
    if found and name:
        first = found[0]
        out["own"] = interests.mint_own(
            store, name, finding=str(first.get("text") or ""),
            source=str(first.get("source") or ""), ground=label,
            ref=f"explore:{got.get('run_id') or round(float(now), 3)}", now=now)
    append_ledger(store, LEDGER_SOURCE, out, writer=WRITER)
    return out


__all__ = [
    "EVENT", "GROUND_CARE", "GROUND_INTEREST", "GROUND_TASTE", "OPEN_MAX", "READ_GAIN",
    "STATE", "USE_FLOOR", "USE_HL_S", "USE_LIMIT", "VIA_FEED", "VIA_NEIGHBOUR", "damping",
    "fade", "frame", "grounds", "host_of", "kept_sources", "likes", "load",
    "note_read", "open_for", "pick", "take", "touches", "use_at", "worth", "yield_of",
]
