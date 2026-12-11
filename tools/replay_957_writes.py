#!/usr/bin/env python3
"""Brief 957 (rework)'s dry run: the last stored writes at the gated sites,
asked again what they rest on, and judged by the new rule. NOTHING IS STORED.

For each of the newest `--n` (60) writes at the sites 957 gates -- a moment
(`mark_moment`, the tool's and the inner life's NOTE / REFLECT / REMEMBER), a
curiosity (`note_curiosity`), the inner life's gist (`mind.inner_life` with a
`gist`), a self-observation (`self.offered`), a fact filed under the robot
itself (`remember_fact`) -- the input of the pass or turn behind it is rebuilt
from the store (`item_input`: the run's own turns and tool calls, and the
live session's turns before the write, each with its id, the robot's own lines
labelled as said), and Tier B is asked, ONE structured call per item in one
batch on a bench session (`SESSION`, never 'reachy'), what the stored line
rests on: the closed field (`mind.own_word.RESTS`) and its ref. Code then
judges it (`own_word.judge`, read-only: it never writes the refusal row) and
the record says, per item: the site, the stored text, the field and ref the
new pass gave, the outcome (stored / stored as guess / refused and why), and
whether the ref it needed was among the rows in its input. A summary counts
items by field and by outcome.

WHAT IS REBUILT, NOT RECOVERED: no past prompt is kept. The input is the rows
of the run (its turns and tool calls) and the live session's last `--rows`
turns before the write; the pass's frame, mood, scene and tools are not
rendered. The question is put plainly with the rule; the reply is JSON
(`SCHEMA`, capped by `position.cap_of`).

THE GUARD: every request goes through `benchguard` (refused while his last
voice turn is under 600 s old, stopped at his onset), its watch run on this
box (`bakeoff.LocalSource`), as the bake-off does. The store is opened
read-only (`Store.open_read_only`).

USAGE (on gx10-1, from a tree that carries 957r)
    tools/replay_957_writes.py --out OUT.json [--n 60] [--rows 8]
        [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

#: The bench session: never his ('reachy').
SESSION = "bench-957"
LIVE_SESSION = "reachy"
THINKING_SESSION = "reachy-iv"
CONSUMER = "bench.957"
N = 60
ROWS = 8
TEXT_CHARS = 280
DEADLINE_S = 120.0
#: How far before a write the inner life's pass turn is looked for.
PASS_WINDOW_S = 900.0
DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"

#: The sites, as the ledger keeps them.
SITE_MOMENT = "mark_moment"
SITE_CURIOSITY = "note_curiosity"
SITE_GIST = "inner_life.gist"
SITE_SELF = "selfhood"
SITE_FACT = "remember_fact"

SYSTEM = (
    "You wrote the line below during the pass or the turn whose rows are shown. "
    "Say what it RESTS ON, one of four: 'happened' (something that happened: give "
    "its row from the rows shown, e.g. 'tool 12', 'ledger 88'), 'he_said' "
    "(something he said: give his turn, 'turn 61681'), 'i_said' (only something "
    "you said out loud holds it), 'guess' (your own guess). Use only rows shown. "
    "A line of yours marked 'you said (out loud)' is something you said, not a "
    "record of what happened.")


def schema() -> dict[str, Any]:
    from mind import own_word

    return {"type": "object", "additionalProperties": False,
            "required": [own_word.FIELD, own_word.REF_FIELD],
            "properties": {own_word.FIELD: {"type": "string", "enum": list(own_word.RESTS)},
                           own_word.REF_FIELD: {"type": "string",
                                                "maxLength": own_word.REF_CHARS}}}


def _at(row: Mapping[str, Any]) -> float:
    from mind.common import epoch

    return float(epoch(row.get("ts")) or 0.0)


def _json(row: Mapping[str, Any]) -> dict[str, Any]:
    got = row.get("json")
    return dict(got) if isinstance(got, Mapping) else {}


def site_of(row: Mapping[str, Any]) -> tuple[str, str] | None:
    """`(site, stored text)` for one ledger row, or None when it is not a
    gated write. PURE."""
    from brain.tools.memory import SELF_WHO

    j, source = _json(row), str(row.get("source") or "")
    event = str(j.get("event") or "")
    if source == "memory" and event == "mark_moment":
        origin = str(j.get("source") or "")
        site = f"inner_life.{origin.removeprefix('inner_life_') or 'note'}" \
            if origin.startswith("inner_life") else SITE_MOMENT
        return site, str(j.get("moment") or "")
    if source == "memory" and event == "note_curiosity":
        return SITE_CURIOSITY, str(j.get("question") or "")
    if source == "memory" and event == "remember_fact" \
            and str(j.get("who") or "").strip().lower() in SELF_WHO:
        return SITE_FACT, str(j.get("fact") or "")
    if source == "route" and event == "mind.inner_life" and j.get("gist"):
        return SITE_GIST, str(j.get("gist") or "")
    if source == "becoming" and event == "self.offered" and j.get("obs"):
        return SITE_SELF, str(j.get("obs") or "")
    return None


def collect(store: Any, n: int = N) -> list[dict[str, Any]]:
    """The newest `n` gated writes, newest first. Reads only."""
    from mind import selfhood

    rows: list[Mapping[str, Any]] = []
    for source, event in (("memory", "mark_moment"), ("memory", "note_curiosity"),
                          ("memory", "remember_fact"), ("route", "mind.inner_life"),
                          ("becoming", "self.offered")):
        rows += store.query("ledger", where={"source": source, "event": event},
                            order="id desc", limit=n * 4) or []
    every = None
    out: list[dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: -int(r["id"])):
        got = site_of(row)
        if got is None:
            continue
        site, text = got
        if site == SITE_SELF:
            every = every if every is not None else selfhood.observations(store)
            text = str((every.get(text) or {}).get("sentence") or "")
        if not text.strip():
            continue
        out.append({"ledger_id": int(row["id"]), "ts": row.get("ts"), "site": site,
                    "text": text, "run_id": _json(row).get("run_id")})
        if len(out) >= n:
            break
    return out


def _pass_run(store: Any, at: float) -> str:
    """The inner life's pass behind a write with no run: its newest turn on
    the thinking session at or before the write, within `PASS_WINDOW_S`."""
    rows = store.query("turns", where={"session_id": THINKING_SESSION}, order="id desc",
                       limit=200) or []
    for row in rows:
        t = _at(row)
        if t <= at + 1.0 and at - t <= PASS_WINDOW_S:
            return str(row.get("run_id") or "")
    return ""


def render_turn(row: Mapping[str, Any]) -> str:
    """One turn with its id; its own lines labelled as said. PURE."""
    from brain.mind_loop.deliver import attribute_turn

    text = " ".join(str(row.get("text") or "").split())[:TEXT_CHARS]
    who, text = attribute_turn(row, text)
    return f"[turn {row.get('id')}] {who}: {text}"


def item_input(store: Any, item: Mapping[str, Any], rows: int = ROWS) -> dict[str, Any]:
    """The rebuilt input behind one write: its lines and the refs they show."""
    at = _at({"ts": item.get("ts")})
    run = str(item.get("run_id") or "") or _pass_run(store, at)
    lines: list[str] = []
    shown: set[str] = set()
    live = [r for r in (store.query("turns", where={"session_id": LIVE_SESSION},
                                    order="id desc", limit=rows * 6) or [])
            if _at(r) <= at + 1.0][:rows]
    run_turns = store.query("turns", where={"run_id": run}, order="id") if run else []
    for row in [*reversed(live), *[r for r in run_turns or [] if r not in live]]:
        lines.append(render_turn(row))
        shown.add(f"turns:{row.get('id')}")
    for call in (store.query("tool_calls", where={"run_id": run}, order="id") if run else []) \
            or []:
        lines.append(f"[tool {call.get('id')}] {call.get('name')}")
        shown.add(f"tool_calls:{call.get('id')}")
    return {"run_id": run, "lines": lines, "shown": sorted(shown)}


def messages_for(item: Mapping[str, Any], given: Mapping[str, Any]) -> list[dict[str, str]]:
    """The one call's messages. PURE."""
    body = "\n".join(given.get("lines") or ()) or "(no rows)"
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"ROWS:\n{body}\n\nTHE LINE YOU WROTE "
                                        f"({item.get('site')}): {item.get('text')}"}]


def parse_reply(raw: Any) -> dict[str, str]:
    """The reply's field and ref; unparseable is no field. PURE."""
    from mind import own_word

    try:
        got = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
    except (ValueError, TypeError):
        got = {}
    return {own_word.FIELD: str(got.get(own_word.FIELD) or ""),
            own_word.REF_FIELD: str(got.get(own_word.REF_FIELD) or "")}


def record(store: Any, item: Mapping[str, Any], given: Mapping[str, Any],
           reply: Mapping[str, str], error: str | None = None) -> dict[str, Any]:
    """One item's record: the judgement CODE makes of the reply (read-only).
    Whether the ref it needed was in its input: the judged ref among the rows
    shown (for a stored `happened`/`he_said`), or any ref it named."""
    from mind import own_word

    verdict = own_word.judge(store, reply.get(own_word.FIELD), reply.get(own_word.REF_FIELD))
    named = own_word.as_refs(reply.get(own_word.REF_FIELD) or "")
    shown = set(given.get("shown") or ())
    outcome = {own_word.STORED: "stored", own_word.STORED_GUESS: "stored as guess",
               own_word.REFUSED: "refused"}[verdict["outcome"]]
    if error:
        #: A FAILED CALL IS ITS OWN OUTCOME (gx10-1's first run: 60 calls 401
        #: Unauthorized, all counted as refused): no reply was judged.
        outcome, verdict = "error", {"why": ""}
    return {"ledger_id": item.get("ledger_id"), "site": item.get("site"),
            "stored_text": item.get("text"), own_word.FIELD: reply.get(own_word.FIELD),
            own_word.REF_FIELD: reply.get(own_word.REF_FIELD), "outcome": outcome,
            "why": verdict.get("why") or None,
            "ref_in_input": bool(named) and all(r in shown for r in named),
            "input_rows": len(given.get("lines") or ()), "error": error}


def summary(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts by field, by outcome, and by site x outcome. PURE."""
    from mind import own_word

    return {"items": len(records),
            "by_field": dict(Counter(str(r.get(own_word.FIELD) or "") for r in records)),
            "by_outcome": dict(Counter(str(r.get("outcome")) for r in records)),
            "by_why": dict(Counter(str(r.get("why")) for r in records if r.get("why"))),
            "by_site_outcome": dict(Counter(f"{r.get('site')}|{r.get('outcome')}"
                                            for r in records)),
            "errors": sum(1 for r in records if r.get("outcome") == "error"),
            "ref_in_input": sum(1 for r in records if r.get("ref_in_input"))}


Ask = Callable[[list[dict[str, str]]], tuple[Any, str | None]]


def replay(store: Any, items: Sequence[Mapping[str, Any]], ask: Ask, *,
           rows: int = ROWS, check: Callable[[], None] = lambda: None) -> list[dict[str, Any]]:
    """Each item asked once and judged. `ask(messages)` -> `(raw reply, error)`.
    `check` runs before each record (the guard's). Reads only."""
    out = []
    for item in items:
        given = item_input(store, item, rows=rows)
        raw, error = ask(messages_for(item, given))
        check()
        out.append(record(store, item, given, parse_reply(raw), error))
    return out


def tier_b_key(env: str) -> str:
    """`BRAIN_TIER_B_KEY`, ONE name read from the env file by the
    non-executing reader (`env_value`; decision 405 allows this read for a
    bench). Never printed or logged."""
    import catch_up_935_links as C

    return C.env_value(env, "BRAIN_TIER_B_KEY")


def guarded_ask(guard: Any, url: str, model: str, *, key: str = "") -> Ask:
    """ONE Tier B structured call per item through the guard, thinking off,
    capped by `cap_of` its schema, tagged with the bench session, with the
    Tier B key as its Bearer header (gx10-1's first run sent none: 401)."""
    import urllib.request

    from mind.position import cap_of

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    def ask(messages: list[dict[str, str]]) -> tuple[Any, str | None]:
        body = {"model": model, "messages": messages, "max_tokens": cap_of(schema()),
                "temperature": 0.0, "user": SESSION,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": "rests", "schema": schema(), "strict": True}}}
        req = urllib.request.Request(url.rstrip("/").removesuffix("/v1") + "/v1/chat/completions",
                                     data=json.dumps(body).encode(), method="POST",
                                     headers=dict(headers))
        try:
            with guard.urlopen(req, timeout=DEADLINE_S) as resp:
                data = json.loads(resp.read())
        except Exception as exc:  # noqa: BLE001 - a failed call is its item's row
            if type(exc).__name__ == "Stopped":
                raise
            return None, f"{type(exc).__name__}: {exc}"
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content"), None
    return ask


def main(argv: list[str] | None = None) -> int:
    import bakeoff
    import benchguard
    import catch_up_935_links as C

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=N)
    ap.add_argument("--rows", type=int, default=ROWS)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    from brain.store import Store

    url = args.url or C.env_value(args.env, "BRAIN_TIER_B_URL")
    if not url:
        raise SystemExit("refused: no --url and no BRAIN_TIER_B_URL in --env")
    model = C.env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b"
    with Store.open_read_only(args.db) as store:
        items = collect(store, args.n)
        print(json.dumps({"items": len(items)}), file=sys.stderr)
        guard = benchguard.start(source=bakeoff.LocalSource())
        try:
            t0 = time.monotonic()
            records = replay(store, items,
                             guarded_ask(guard, url, model, key=tier_b_key(args.env)),
                             rows=args.rows, check=guard.check)
            guard.check()
        finally:
            guard.close()
    Path(args.out).write_text(json.dumps({
        "session": SESSION, "n": args.n, "rows": args.rows,
        "wall_s": round(time.monotonic() - t0, 1), "summary": summary(records),
        "items": records}, ensure_ascii=False, indent=1))
    print(json.dumps({"written": args.out, **summary(records)}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
