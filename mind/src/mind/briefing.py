"""The briefing summary: a fresh cache or "no news today", and nothing between.

`docs/rules/mind-faculties.md` s21 is the pair of jobs. The **fetch** half
(`update-cache.py`, job `briefing-fetch`, `0 6,9,12,15,18,21`) is the brain's
-- it is a network job and it belongs with the integration whose reachability
it consults (`brain/integrations/briefing.py`, task 12 Part D). The
**summarize** half is here, because it is a model call the night owns:

* **Input**: `cache/all_items.json`, items with score > 0, top 30; exit 1 with
  no write if the file is missing (`briefing-summarize.py:36,275-280`).
* **Digest**: POST text to `/v1/complete` with model `claude-sonnet-4-6`
  (overridden to the one-shot tier), timeout 60; the prompt asks for 5-7
  stories, an opener and `## Highlights`; writes `briefing/today.md`; on
  failure writes a sentinel "digest model unavailable" and records health
  `briefing_digest` false (`briefing-summarize.py:40-41,198-259`).
* **Prune**: cluster files older than 7 days deleted, `today.md` kept
  (`briefing-summarize.py:39,262-271`).

and one recorded gap, D10, which is what this module is for:

> **"Briefing summarize writes 'no news today' when there is no fresh cache."**
> Today a missing cache exits 1 with no write, a stale cache is used as-is, and
> only a model failure writes a sentinel
> (`briefing-summarize.py:246-253,275-277`).

`REWRITE-PLAN.md` 6.4: "The briefing summarize job runs on Tier A at priority 2
when there is a fresh cache and writes 'no news today' otherwise." Three
outcomes, then, and each is a *written* one -- the whole point of D10 is that
an absent briefing must be a fact in the store rather than a job that exited 1
and left yesterday's file in place:

| the cache is | what is written to `state.mind.briefing.today` |
|---|---|
| fresh, with items | the model's summary: an opener and `## Highlights` |
| absent, empty or stale | `no news today` |
| fresh, but the call failed | `digest model unavailable` (s21's own sentinel) |

**Why the summary is not "the last briefing file".** `mind/becoming.py`'s
`_news_lines` (s20's News row) reads exactly this row's `today` field -- "first
3 lines, last 800 chars" -- so the row is the digest's news row's whole input.
A stale cache summarised as if it were fresh puts yesterday's headlines into
today's memory, under today's date, in the robot's own voice. "no news today"
is the honest line, and it is the one 6.4 asks for.

Freshness
---------
`FRESH_S` is **new design**: s26 records that no freshness rule exists in
RRRobot ("A 'no news today' output in briefing-summarize" is *Not found*), so
the number has to be derived rather than carried, and here is the derivation.

The port's fetch runs on `17 */3 * * *` (`brain/integrations/briefing.py`,
`FETCH_CRON`), so the newest cache the window can ever see is the 23:17 one:
the window opens at 01:45, before that night's 02:17 fetch. One cadence (3 h)
would therefore call a *perfectly normal* night stale. Two cadences means at
least one whole fetch produced nothing -- the box was offline, or every source
refused -- and that is exactly when there is no news to speak of. Six hours it
is, and it sits far below the scheduler's own `after:` staleness bound of 26 h
(s1, `scheduler.py:35`), so a two-day-old cache can never read as news.

The knob is `BRAIN_BRIEFING_FRESH_S`, read by the brain and passed in; the
faculty itself takes it as an argument so a test states it.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    epoch,
    truncate,
    write_state,
)

log = logging.getLogger("mind.briefing")

WRITER = "mind.briefing"

#: `brain/integrations/briefing.py` writes it; `docs/contracts/store.md`,
#: "`state.briefing.cache`". Not under the `mind.` prefix: it is the
#: integration's row, and this faculty is its reader.
CACHE_STATE = "briefing.cache"

#: The row this faculty owns. `mind/becoming.py`'s `_news_lines` reads its
#: `today` field for s20's News row, which is why the field is named for the
#: file it replaces (`briefing/today.md`).
BRIEFING_STATE = "mind.briefing"

#: See the module docstring: two fetch cadences of `FETCH_CRON` (`17 */3`).
FRESH_S = 6 * 3600.0

#: s21: "items with score > 0, top 30".
ITEM_LIMIT = 30

#: s21: "the prompt asks for 5-7 stories, opener + `## Highlights`".
STORIES_MIN = 5
STORIES_MAX = 7
HIGHLIGHTS = "## Highlights"

#: s21: "POST text to `/v1/complete` ... timeout 60".
MODEL_TIMEOUT_S = 60.0

#: 6.4 as corrected. The only new string in this module, and the one D10 asks
#: for. Lower case because it is a *line of the digest*, not a heading.
NO_NEWS = "no news today"

#: s21, verbatim: "on failure writes a sentinel 'digest model unavailable' and
#: records health `briefing_digest` false". The reason it is written at all
#: rather than left silent is recorded in the same file
#: (`briefing-summarize.py:20-21`): "silence is exactly what hid the
#: system-cron keychain bug".
SENTINEL = "digest model unavailable"
HEALTH_KEY = "briefing_digest"

#: How much of the summary is kept. s20 reads the *last* 800 characters of
#: `briefing/today.md` for the digest's News row; a summary far longer than
#: that is a summary whose top the digest would never see.
SUMMARY_CHARS = 4000

#: The longest headline carried into the prompt. A feed title is a stranger's
#: string on its way into a model call.
ITEM_CHARS = 300

#: Model-free work is milliseconds; the call is capped at `MODEL_TIMEOUT_S`.
#: The faculty's own timeout is that plus the read and the two writes.
FACULTY_TIMEOUT_S = 120.0

#: Not carried, and why. s21's clustering constants -- token Jaccard >= 0.18,
#: singleton score >= 1.2 (`briefing-summarize.py:37-38,124-195`) -- and the
#: `PRUNE_DAYS = 7` cluster-file sweep (`:39,262-271`) all operate on a
#: **scored** `all_items.json` produced by `update-cache.py`, whose scoring the
#: extraction did not table, and on a `briefing/` directory of per-cluster
#: markdown files that the port does not have (its cache is one `state` row,
#: replaced whole by each fetch, and there is nothing to prune). Carrying a
#: threshold without the score it thresholds would be inventing the score. The
#: port dedupes identical headlines instead, which is the part of clustering
#: that survives without a score, and s21's other three constants are recorded
#: here as deliberately absent.
NOT_CARRIED = ("JACCARD_MIN 0.18", "SINGLETON_SCORE_MIN 1.2", "PRUNE_DAYS 7")


# ---------------------------------------------------------------- the cache


def cache(store: StoreLike) -> dict[str, Any]:
    """`state.briefing.cache` as a dict. `{}` when the fetch has never run."""
    try:
        row = store.get("state", CACHE_STATE)
    except Exception:  # noqa: BLE001 - a reader never kills the night
        log.warning("briefing: %s could not be read", CACHE_STATE, exc_info=True)
        return {}
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, Mapping) else {}


def age_s(record: Mapping[str, Any], now: float) -> float | None:
    """Seconds since `fetched_at`, or None if the cache has no stamp."""
    at = epoch(record.get("fetched_at"))
    return None if at is None else max(0.0, now - at)


def fresh(record: Mapping[str, Any], now: float, *, fresh_s: float = FRESH_S) -> bool:
    """Is there a cache young enough to summarise, with something in it?

    Three ways to be unfresh, and they are one predicate on purpose: a cache
    with no stamp, a cache older than `fresh_s`, and a cache with no items are
    all "there is nothing to say today", and D10's correction is that all three
    write the same honest line.
    """
    if not record or not items(record):
        return False
    age = age_s(record, now)
    return age is not None and age <= fresh_s


def items(record: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The cache's items, deduped by headline, newest source order preserved.

    s21 takes "items with score > 0, top 30" from a scored file; the port's
    fetch carries no score (`NOT_CARRIED`), so what is left of that rule is the
    cap and the dedupe -- two feeds carrying the same wire story should not
    become two stories.
    """
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for raw in record.get("items") or ():
        if not isinstance(raw, Mapping):
            continue
        title = truncate(raw.get("title") or "", ITEM_CHARS).strip()
        if not title:
            continue
        key = " ".join(title.lower().split())
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": title, "source": str(raw.get("source") or "")})
        if len(out) >= ITEM_LIMIT:
            break
    return out


# --------------------------------------------------------------- the prompt


def prompt(rows: Sequence[Mapping[str, Any]], target_date: _date,
           *, persona: str = "") -> list[dict[str, str]]:
    """s21's prompt: 5-7 stories, an opener, then `## Highlights`.

    The register is the persona's -- the brief names the persona files as "the
    anchor for the summary's register" -- and when they are placeholders the
    faculty says so in its outcome rather than pretending
    (`mind/becoming.py`'s `persona_note`).
    """
    lines = [f"- {r.get('title')}" for r in rows]
    system = (
        "You are writing the news briefing the household hears in the morning. "
        f"Pick the {STORIES_MIN} to {STORIES_MAX} stories that matter most from "
        "the headlines below and write them up in your own voice.\n"
        "Open with one or two plain sentences saying what the day's news is "
        f"about, then a line reading exactly '{HIGHLIGHTS}', then one short "
        "paragraph per story.\n"
        "Use only what is in the list. Do not invent a detail, a number or a "
        "name that is not there, and do not pad the list to reach a count: "
        f"fewer than {STORIES_MIN} stories is right when the list is thin."
    )
    if persona:
        system += f"\n({persona})"
    user = (
        f"Headlines gathered for {target_date.isoformat()} "
        f"({len(lines)} of them):\n" + "\n".join(lines)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def call_text(ctx: Any, messages: Sequence[Mapping[str, Any]],
              *, deadline_s: float = MODEL_TIMEOUT_S) -> tuple[str, str]:
    """One Tier A call at the pool's priority. Returns `(text, why)`.

    Never raises: a held call and a failed one are outcomes the faculty writes
    down, exactly as `mind/becoming.py`'s `call_json` does. The tier and the
    priority are forced by the pool (`mind/nightly.py`, `GatewayProxy`), so
    this faculty cannot promote itself out of 6.1's yield rule.
    """
    gateway = getattr(ctx, "gateway", None)
    if gateway is None:
        return "", "no gateway"
    try:
        text = gateway.complete(list(messages), deadline_s=deadline_s,
                                consumer="briefing")
    except Exception as exc:  # noqa: BLE001 - a failed call is an outcome
        name = type(exc).__name__
        why = "held" if name == "GatewayHeld" else f"{name}: {exc}"
        log.info("briefing: the summary call did not complete (%s)", why)
        return "", why
    return truncate(text, SUMMARY_CHARS).strip(), ""


# -------------------------------------------------------------- the faculty


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            now: float | None = None, fresh_s: float | None = None) -> dict[str, Any]:
    """The `briefing` faculty. Tier A at priority 2, inside the window.

    Writes `state.mind.briefing` in every branch -- that is D10 -- and merges
    the digest's News row so s20's block carries the same words the Self block
    and the console will.
    """
    from .music import set_digest_row  # the shared digest-row merge; Part D's

    day = target_date.isoformat()
    at = float(now) if now is not None else _now()
    window = float(fresh_s) if fresh_s is not None else _fresh_of(digest)
    record = cache(store)
    rows = items(record)
    age = age_s(record, at)

    status, text, why = _summarise(digest, record, rows, at, window, target_date)

    payload = {
        "date": day,
        "today": text,
        "status": status,
        "fetched_at": record.get("fetched_at"),
        "age_s": None if age is None else round(age, 1),
        "fresh_s": window,
        "items": len(rows),
        "sources": len(record.get("sources") or ()),
        "why": why,
    }
    if status == "summarised":
        payload["paragraphs"] = 1 + text.count("\n\n")
    write_state(store, BRIEFING_STATE, payload, writer=WRITER)
    set_digest_row(store, "news", _news_row(text), target_date, writer=WRITER)
    append_ledger(store, LEDGER_SOURCE, {
        "event": "briefing_summary", "date": day, "status": status,
        "items": len(rows), "age_s": payload["age_s"], "why": why,
        # s21: "records health `briefing_digest` false" on a model failure.
        HEALTH_KEY: status != "unavailable",
    }, writer=WRITER)
    log.info("briefing: %s for %s (%d item(s), age %s)", status, day, len(rows),
             "unknown" if age is None else f"{age:.0f}s")
    return {
        "ok": status != "unavailable",
        "date": day,
        "status": status,
        "items": len(rows),
        "age_s": payload["age_s"],
        "chars": len(text),
        "why": why,
        "gaps": dict(getattr(digest, "gaps", None) or {}),
    }


def _summarise(digest: Any, record: Mapping[str, Any], rows: list[dict[str, Any]],
               at: float, window: float,
               target_date: _date) -> tuple[str, str, str]:
    """`(status, text, why)`. The three branches of the table above."""
    if not fresh(record, at, fresh_s=window):
        age = age_s(record, at)
        why = (
            "no cache" if not record
            else "no items" if not rows
            else f"stale: {age:.0f}s > {window:.0f}s" if age is not None
            else "cache has no fetched_at"
        )
        return "no news", NO_NEWS, why
    text, why = call_text(digest, prompt(rows, target_date, persona=_persona()))
    if not text:
        return "unavailable", SENTINEL, why or "empty reply"
    return "summarised", text, ""


def _news_row(text: str) -> list[str]:
    """s20's News row: "first 3 lines of `briefing/today.md`, last 800 chars".

    Applied here rather than left to the reader because this faculty runs
    *after* the daily digest (`deps`) and so is the row's writer; the numbers
    are Part B's `DIGEST_NEWS_LINES` and `DIGEST_NEWS_CHARS`, read at call time
    so there is exactly one copy of each.
    """
    chars, count = 800, 3
    try:
        from .becoming import DIGEST_NEWS_CHARS, DIGEST_NEWS_LINES

        chars, count = DIGEST_NEWS_CHARS, DIGEST_NEWS_LINES
    except Exception:  # noqa: BLE001 - the numbers above are the same rule
        log.debug("briefing: becoming's digest constants are not importable")
    tail = str(text or "")[-chars:]
    return [line.strip() for line in tail.splitlines() if line.strip()][:count]


def _persona() -> str:
    """The persona note, when becoming can tell us one. "" otherwise."""
    try:
        from .becoming import persona_note

        return str(persona_note() or "")
    except Exception:  # noqa: BLE001 - the persona files are Ryan's open item
        return ""


#: The knob. Read from the environment because a faculty runs in a spawned
#: child of the brain's process and inherits its environment, which is the one
#: channel a knob has into the pool that does not widen `Faculty`.
FRESH_ENV = "BRAIN_BRIEFING_FRESH_S"


def _fresh_of(digest: Any) -> float:
    """The freshness window: the context's, then the environment's, then the
    module's derived default."""
    import os

    for value in (getattr(digest, "briefing_fresh_s", None), os.environ.get(FRESH_ENV)):
        try:
            if value:
                return float(value)
        except (TypeError, ValueError):
            continue
    return FRESH_S


def _now() -> float:
    import time

    return time.time()


#: The same argument `mind/music.py` records: `ledger.source` is
#: CHECK-constrained, migration 0008 is Part B's, and the briefing's rows are
#: the briefing integration's -- the fetch job already writes `integration`.
LEDGER_SOURCE = "integration"


def register_faculties() -> None:
    """`mind/faculties.py`: ORDER 94, Tier A at priority 2, after the digest.

    `deps=("daily_digest",)`: s1.1 runs briefing-summarize before the daily
    digest by the clock (21:01 against 23:30) so the digest's News row has that
    day's briefing, but Part B registers `daily_digest` at ORDER 5 and a
    faculty that merely sorted earlier would race it at pool size 2. Depending
    on it and merging the row afterwards makes the ordering a fact the pool
    enforces. A `daily_digest` that failed is a gap, not a skip (D1): the row
    is written anyway, on a block this faculty creates.
    """
    from .faculties import ORDER
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: briefing-summarize ran as its own
    #: job under s1's blanket 1800 s (scheduler.py:34,255-258), the window's
    #: ceiling here. s21's 60 s (briefing-summarize.py:40-41) is the digest
    #: call's deadline, carried as MODEL_TIMEOUT_S; FACULTY_TIMEOUT_S is that
    #: call plus the read and the two writes.
    register(
        Faculty(
            name="briefing",
            run=nightly,
            timeout_s=FACULTY_TIMEOUT_S,
            deps=("daily_digest",),
            tier="a",
            priority=2,
            order=ORDER["briefing"],
        )
    )


__all__ = [
    "BRIEFING_STATE",
    "CACHE_STATE",
    "FACULTY_TIMEOUT_S",
    "FRESH_ENV",
    "FRESH_S",
    "HEALTH_KEY",
    "HIGHLIGHTS",
    "ITEM_CHARS",
    "ITEM_LIMIT",
    "LEDGER_SOURCE",
    "MODEL_TIMEOUT_S",
    "NOT_CARRIED",
    "NO_NEWS",
    "SENTINEL",
    "STORIES_MAX",
    "STORIES_MIN",
    "SUMMARY_CHARS",
    "WRITER",
    "age_s",
    "cache",
    "call_text",
    "fresh",
    "items",
    "nightly",
    "prompt",
    "register_faculties",
]
