"""Shared harness for the topic-pages tests (`test_pages_*.py`).

EVERY FIXTURE IS BUILT BY CALLING THE WRITER: a fact is `remember_fact`, a
question is `curiosity.add`, a goal is `goals.mint`, a finding is
`goals.record_lookup`, a person record is `people.note`, a turn is a `turns`
append. No page row and no `page.*` ledger row is written by hand.

EVERY STAMP COMES FROM THE CLOCK (`wall`), and the night's target date is the
day of that stamp (`day_of`): no date literal anywhere.

THE STORE IS THE REAL `brain.store.Store` on tmp_path, so the `(source,
event, id)` index, the `ledger.source` CHECK and the `turns` columns are the
production ones.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import itertools
import time
from typing import Any

from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest

from mind import curiosity, goals, pages

SESSION = "reachy"
WRITER = "test.pages"
DAY = 86400.0
SOURCE_URL = "https://example.org/a-page"


def wall(store: Any) -> float:
    """The store's own clock, read back from a row it just stamped (494's
    `seeded_wall`), so every stamp a test compares is the store's."""
    store.append("ledger", {"source": "social", "json": {"event": "bench.pages.seed"}},
                 writer=WRITER)
    at = epoch(store.query("ledger", order="id desc", limit=1)[0].get("ts"))
    assert at is not None
    return float(at)


def day_of(at: float) -> _dt.date:
    """The ROBOT-DAY of a stamp (04:00 to 04:00 local, `reach_out.robot_day`):
    the night's target date is derived from the row it seeds, never typed,
    and a run between midnight and 04:00 still reads its own turns."""
    from mind import reach_out

    return _dt.date.fromisoformat(reach_out.robot_day(at, DEFAULT_TZ))


#: Each pass's clock is a second after the last one handed out.
_PASSES = itertools.count()


def night_now(at: float) -> float:
    """A clock for the pass that is after everything seeded at `at`, never
    before the target day's noon (the clamp `pages.nightly` and
    `page_cards.nightly` take, applied here so a pass called directly reads
    the same clock), and a second after the previous pass: from 04:00 local
    to noon every pass would otherwise stand at that noon, and a merge made
    tonight would read as made before the due list (`tonight_merged`)."""
    from mind.becoming import ref_epoch

    noon = ref_epoch(day_of(at), tz=DEFAULT_TZ)
    return max(at, time.time(), noon) + 60.0 + next(_PASSES)


def ctx(day: _dt.date, gateway: Any = None, **digest: Any) -> Digest:
    return Digest(target_date=day, data=dict(digest), gateway=gateway, session_id=SESSION)


def run_pages(store: Any, at: float, gateway: Any = None, *, by_meaning: bool = True,
              **digest: Any) -> dict[str, Any]:
    """The filing pass, then (BRIEF 932) the rows due a judgement by meaning
    judged by `nominees_judge`: the tests of OTHER rules keep the setup the
    one matcher gave them. `by_meaning=False` runs the pass alone (932's own
    tests judge with their stub model through `page_reads`)."""
    day = day_of(at)
    got = pages.nightly(store, ctx(day, gateway, **digest), day, now=night_now(at))
    if by_meaning:
        got["by_meaning_filed"] = nominees_judge(store, day, now=night_now(at))
    return got


def nominees_judge(store: Any, day: _dt.date, *, now: float) -> int:
    """A STUB JUDGEMENT, no model: each row due (`pages.due_matched`) is
    answered with exactly the pages its words nominated, resting on those
    words, and filed by the real filer (`file_matched`) and noted judged."""
    filed = 0
    for item in pages.due_matched(store, day, session=SESSION):
        answered = []
        for pid in item["nominees"]:
            if pid in item["barred"]:
                continue
            words = " ".join((item.get("nominated_by") or {}).get(pid) or ())
            if pages.file_matched(store, item, pid, words=words, now=now):
                filed += 1
                answered.append(pid)
        pages.note_matched(store, item, answered, list(item["nominees"]), now=now)
    return filed


# ------------------------------------------------------------- the writers


def his_turn(store: Any, text: str, *, source: str = "voice", run_id: str = "",
             session: str = SESSION) -> int:
    row: dict[str, Any] = {"session_id": session, "role": "user", "source": source,
                           "text": text}
    if run_id:
        row["run_id"] = run_id
    return int(store.append("turns", row, writer=WRITER))


def tools() -> dict[str, Any]:
    return {t.name: t for t in memory_tool.build(ToolsConfig.from_env({}))}


def tool_ctx(store: Any, *, run_id: str = "run-pages", turn_source: str | None = "voice",
             read_only: bool = False) -> ToolContext:
    return ToolContext(store=store, session_id=SESSION, run_id=run_id,
                       turn_source=turn_source, read_only=read_only)


def call(store: Any, name: str, args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    if name in ("mark_moment", "note_curiosity"):
        args = {"rests_on": "guess", **args}  # BRIEF 957: the field, required
    return asyncio.run(tools()[name].executor(args, tool_ctx(store, **kw)))


def forget(store: Any, args: dict[str, Any], *, run_id: str = "run-forget",
           **kw: Any) -> dict[str, Any]:
    """BRIEF 677: `forget_fact` runs only on his asking turn, so his "forget
    that <the fact's words>" is the run's turn before the call."""
    row = store.get("state", str(args.get("key") or "")) or {}
    words = (row.get("json") or {}).get("fact") or args.get("fact") or ""
    his_turn(store, f"please forget that {words}", run_id=run_id)
    return call(store, "forget_fact", args, run_id=run_id, **kw)


def told_fact(store: Any, who: str, fact: str, *, kind: str = "relation",
              run_id: str = "run-told", source: str = "voice",
              provenance: str | None = None) -> str:
    """A fact he told it: a turn of his (`source`) and the `remember_fact`
    call of the run that answered it. Returns the fact's key."""
    #: The turn's words name the person and NOT the fact, so a test can
    #: find the fact's own row by its words among the rows a call is shown.
    his_turn(store, f"let me tell you something about {who}", source=source, run_id=run_id)
    args = {"who": who, "fact": fact, "kind": kind}
    if provenance:
        args["provenance"] = provenance
    got = call(store, "remember_fact", args, run_id=run_id, turn_source=source)
    assert got["ok"], got
    return str(got["key"])


def question(store: Any, text: str, *, about: str = "", at: float) -> str:
    made = curiosity.add(store, text, now=at, about=about)
    assert made["key"], made
    return str(made["key"])


def goal(store: Any, title: str, *, subject: str, at: float, step: str = "") -> dict:
    state = goals.load(store)
    made = goals.mint(state, title=title, now=at,
                      next_step=step or f"Look up {title.lower()} online")
    assert made is not None
    made[goals.SUBJECT_FIELD] = subject
    goals.save(store, state, now=at)
    return made


def finding(store: Any, goal_id: str, text: str, *, at: float) -> str:
    out = goals.record_lookup(store, goal_id, {"run_id": "r-pages", "found": [
        {"kind": "DETAIL", "text": text, "source": SOURCE_URL}]}, now=at, by="test")
    assert out["advanced"], out
    return goals.finding_key(goal_id, int(out["finding"]))


# -------------------------------------------------------------- the readers


def events(store: Any, *names: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") in names]


def refs(page: dict[str, Any] | None, *, held: str | None = None) -> set[str]:
    assert page is not None, "no such page"
    return {m["ref"] for m in pages.members(page, held=held)}


def raw_rows(store: Any) -> dict[str, Any]:
    """Every row a pass must leave byte-equal: all turns, and every `state`
    row that is not the pages' own view or the interests index (which a mint
    writes). Ledger rows are append-only: the ones present before are
    compared by id."""
    import json

    #: BRIEF 941: a page's index row is the pages' own too (`save_page`).
    own = (pages.STATE_PREFIX, pages.INDEX_PREFIX, pages.PASS_STATE, "mind.interests")
    state = {r["key"]: json.dumps(r.get("json"), sort_keys=True)
             for r in store.query("state", order="key")
             if not str(r["key"]).startswith(own)}
    ledger = {r["id"]: json.dumps(r.get("json"), sort_keys=True)
              for r in store.query("ledger", order="id")}
    turns = {r["id"]: json.dumps({k: r.get(k) for k in ("role", "source", "text")},
                                 sort_keys=True)
             for r in store.query("turns", order="id")}
    return {"state": state, "ledger": ledger, "turns": turns}


def unchanged(before: dict[str, Any], after: dict[str, Any]) -> None:
    assert after["state"] == before["state"], "a raw state row was rewritten"
    assert after["turns"] == before["turns"], "a turn was rewritten"
    for row_id, body in before["ledger"].items():
        assert after["ledger"].get(row_id) == body, f"ledger row {row_id} was rewritten"


class Gateway:
    """A scripted nightly gateway: `complete_json` answers from `replies` in
    order (a callable is handed the messages), and records every call."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        self.calls.append({"messages": list(messages), "schema": dict(schema),
                           "schema_name": schema_name, "consumer": consumer})
        if not self.replies:
            raise AssertionError(f"an unscripted model call: {consumer}")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply(list(messages)) if callable(reply) else reply


class NoCalls:
    """A gateway that fails the test if any model call is made."""

    def complete_json(self, *a: Any, **kw: Any) -> Any:
        raise AssertionError("a model call was made where none is allowed")

    stream_json = complete_json


# ------------------------------------------------------- the card (landing 3)


def run_cards(store: Any, at: float, gateway: Any = None) -> dict[str, Any]:
    from mind import page_cards

    day = day_of(at)
    return page_cards.nightly(store, ctx(day, gateway), day, now=night_now(at))


def night(store: Any, at: float, gateway: Any = None) -> dict[str, Any]:
    """Both legs in the night's order: filing (45), then the cards (62)."""
    run_pages(store, at)
    return run_cards(store, at, gateway)


def shown_rows(messages: Any) -> dict[str, str]:
    """`{token: the row's line}` as the card call was shown them."""
    import re

    body = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    return dict(re.findall(r"^\[(r\d+)\] (.*)$", body, flags=re.M))


def token(messages: Any, needle: str) -> str:
    """The token of the one shown row whose line holds `needle`."""
    found = [t for t, line in shown_rows(messages).items() if needle in line]
    assert len(found) == 1, (needle, shown_rows(messages))
    return found[0]


def card_reply(*, known: Any = (), missing: Any = (), unsure: Any = (), not_about: Any = (),
               gist: str = "", gist_from: Any = (1,), summary: str = "",
               summary_from: Any = (1,)) -> Any:
    """A scripted card. `known` and `unsure` are `(text, [needles])`: each
    needle is resolved to the token the call was shown for the row holding
    it (a needle starting `!` is passed through raw, for a token never
    shown). `not_about` is `(needle, reason, belongs_to)`."""

    def build(messages: Any) -> dict[str, Any]:
        def toks(needles: Any) -> list[str]:
            return [n[1:] if n.startswith("!") else token(messages, n) for n in needles]

        return {
            "gist": gist, "gist_from": list(gist_from),
            "summary": summary, "summary_from": list(summary_from),
            "known": [{"text": text, "refs": toks(needles)} for text, needles in known],
            "missing": list(missing),
            "unsure": [{"text": text, "refs": toks(needles)} for text, needles in unsure],
            "not_about": [{"ref": token(messages, needle), "reason": reason,
                           "belongs_to": belongs} for needle, reason, belongs in not_about],
        }

    return build
