#!/usr/bin/env python3
"""Brief 956's bar: each moment's subconscious pass remade with the NEW code.

`--moments <json>` is a list of `{item, ledger_id, at}`: the `ledger_id` of a
`subconscious.thought` row and its `at`. For each, the pass's input is
rebuilt AS IT WOULD BE AT `at` with the new code over the live store:

  * EVENTS: the original row's `cites` (what started that pass), each row
    re-read and classified at `at` (`classify_ledger` / `classify_turn`);
  * THE TALK: `subconscious.read_talk` on the live session up to the newest
    turn at or before the row (`until_id`), at `at`; the overheard lines'
    speakers from their rows;
  * YOUR DAY SO FAR: the subconscious's own thoughts in the `DAY_S` before the
    row (at most `DAY_MAX`), each with what started it, re-read the same way;
  * SEEN: the Tier A look the pass took (`subconscious.look` row with the same
    `at`), when it took one.

NOT REBUILT (no row holds them as they stood): the wants, the room, HERE,
EXPECTED BUT NOT, ME and the image; each output row says so under
`not_rebuilt`. Then ONE call on Tier B (the pass's schema, cap, priority and
sampling) tagged with the BENCH session `SESSION` (never 'reachy'), and the
new validation and cite checks (`validate`, `check_cites`). Per moment the
output holds the thought kept (text, kind, strength, touches, `heard`: each
cited line number with its row's turn id, speaker and side; `seen`), what was
dropped and why, the filing if the thought was dropped whole, the input
shown (the user message), `shown_lines` (REWORK: exactly the numbered lines
the pass was shown, each with its row id, speaker, side, how it came and its
text) and the call's `ms`. `--out` is `{summary, moments}`; the summary
holds the median and p90 ms and the count of calls over the live 3 s.
BRIEF 956c: each moment's `drops` says whether the repeat check or the
order check removed its thought, a kept thought carries its `repeat`,
`earlier_line` and `later_line`, and the summary counts both drops and
lists every kept thought with `repeat` unset, with its text.

READ-ONLY: the store is opened by `Store.open_read_only`; nothing is stored.
The engine: `--url`, else `BRAIN_TIER_B_URL` (and `_MODEL`, `_KEY`) read from
`--env` by a non-executing parser, one name each, nothing printed.

USAGE
    tools/remake_956_moments.py --moments M.json --out OUT.json [--db PATH]
        [--env PATH] [--url URL] [--live-session reachy] [--deadline 60]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
#: The bench session the call is tagged with: never his ('reachy').
SESSION = "bench-956"
CONSUMER = "bench.956"
#: The live session whose turns are READ (the talk); no call goes to it.
LIVE_SESSION = "reachy"
DEADLINE_S = 60.0
#: YOUR DAY SO FAR: the thoughts of this span before the row, at most this many.
DAY_S = 7200.0
DAY_MAX = 12
DAY_SCAN = 200
NOT_REBUILT = ("wants", "room", "here", "expected", "me", "image")
#: The live pass's deadline (`subconscious.DEADLINE_S`, 3 s), in ms.
OVER_MS = 3000.0


def env_value(path: str | Path, name: str) -> str:
    """ONE name's value from an env file, by a non-executing parser."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        text = line.strip()
        if text.startswith("export "):
            text = text[len("export "):].strip()
        if text.startswith(f"{name}="):
            return text.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _json(row: Mapping[str, Any] | None) -> dict[str, Any]:
    body = (row or {}).get("json")
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            return {}
    return dict(body) if isinstance(body, Mapping) else {}


def _one(store: Any, table: str, row_id: Any) -> dict[str, Any] | None:
    try:
        rows = store.query(table, where={"id": int(row_id)}, limit=1)
    except Exception:  # noqa: BLE001 - an unread row is no event
        return None
    return dict(rows[0]) if rows else None


def events_of(store: Any, cites: Sequence[Any], at: float) -> list[Any]:
    """The starting rows a thought cites, re-read and classified at `at`,
    oldest first. A row gone or no longer a starting row is left out."""
    from brain.mind_loop import subconscious as S

    out = []
    for c in cites or ():
        if not isinstance(c, Mapping) or c.get("table") not in ("ledger", "turns"):
            continue
        row = _one(store, str(c["table"]), c.get("id"))
        if row is None:
            continue
        got = (S.classify_ledger(row, now=at) if c["table"] == "ledger"
               else S.classify_turn(row, now=at))
        if got is not None:
            out.append(got)
    return sorted(out, key=lambda e: (e.at, e.row_id))


def until_turn(store: Any, ts: str) -> int | None:
    """The newest turn id stamped at or before `ts` (the row's own stamp)."""
    try:
        rows = store.query("turns", where={"ts": {"<=": ts}}, order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        return None
    return int(rows[0]["id"]) if rows else None


def day_so_far(store: Any, ledger_id: int, at: float) -> list[dict[str, Any]]:
    """The subconscious's own thoughts before the row, as its stream keeps
    them: what changed (the cites re-read) and the thought."""
    from brain.mind_loop import subconscious as S
    from mind.common import as_float

    try:
        rows = store.query("ledger", where={"source": S.LEDGER_SOURCE,
                                            "id": {"<": int(ledger_id)}},
                           order="id desc", limit=DAY_SCAN)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows or ():
        body = _json(row)
        if body.get("event") != S.LEDGER_EVENT:
            continue
        when = as_float(body.get("at"))
        if at - when > DAY_S:
            break
        events = events_of(store, body.get("cites") or (), when)
        out.append({"at": when, "changed": "; ".join(e.text for e in events),
                    "thought": body.get("thought") or "", "kind": body.get("kind"),
                    "strength": body.get("strength")})
        if len(out) >= DAY_MAX:
            break
    return list(reversed(out))


def seen_of(store: Any, ledger_id: int, at_raw: Any) -> str:
    """The Tier A look's account the pass carried: the `subconscious.look`
    row just before the thought with the same `at`, if it took one."""
    from brain.mind_loop import subconscious as S
    from brain.row_keys import LOOK_EVENT

    try:
        rows = store.query("ledger", where={"source": S.LEDGER_SOURCE,
                                            "id": {"<": int(ledger_id)}},
                           order="id desc", limit=10)
    except Exception:  # noqa: BLE001
        return ""
    for row in rows or ():
        body = _json(row)
        if body.get("event") == LOOK_EVENT and body.get("at") == at_raw and body.get("ok", True):
            return str(body.get("text") or "")
    return ""


def rebuild(store: Any, moment: Mapping[str, Any], *, live_session: str = LIVE_SESSION,
            prompt: str | None = None) -> dict[str, Any]:
    """The pass's input at the moment, with the new code. PURE but for reads."""
    from brain.mind_loop import subconscious as S
    from mind.common import as_float, epoch

    lid = int(moment["ledger_id"])
    row = _one(store, "ledger", lid)
    body = _json(row)
    if body.get("event") != S.LEDGER_EVENT:
        return {"error": "not a subconscious.thought row"}
    at = as_float(body.get("at")) or epoch(moment.get("at")) or epoch((row or {}).get("ts"))
    events = events_of(store, body.get("cites") or (), at)
    until = until_turn(store, str((row or {}).get("ts") or moment.get("at") or ""))
    talk, heard_as = S.read_talk(store, at, session=live_session, events=events,
                                 until_id=until)
    shown = S.without_his_echo(events, talk)
    lines = S.number_talk(talk, shown, heard_as, now=at)
    seen = seen_of(store, lid, body.get("at"))
    fresh = S.render_fresh(shown, room="", here=[], turns=[s.line for s in lines],
                           in_talk={s.ref: s.n for s in lines})
    state = {"wants": [], "carry": [], "stream": day_so_far(store, lid, at)}
    messages = S.build_messages(prompt if prompt is not None else S.load_prompt(str(PROMPTS)),
                                state, fresh=fresh, seen=seen or None)
    names = sorted({e.who for e in events if e.who} | {s.who for s in lines if not s.mine})
    return {"at": at, "events": events, "lines": lines,
            "messages": messages, "touchable": names,
            "shown": S.shown_lines(lines),
            "scenes": S.scenes_shown(shown, room=False, frame=bool(seen)),
            "input": messages[-1]["content"],
            "shown_lines": shown_lines_of(lines)}


def shown_lines_of(lines: Sequence[Any]) -> list[dict[str, Any]]:
    """BRIEF 956 REWORK: exactly the numbered lines the pass was shown, each
    with its row id, speaker, side, how it came and its text as shown."""
    return [{"n": s.n, "turn_id": s.turn_id, "speaker": s.who, "side": s.speaker.side,
             "how": s.how, "line": s.line} for s in lines]


def summary(rows: Sequence[Mapping[str, Any]], *, over_ms: float = OVER_MS) -> dict[str, Any]:
    """The calls' latency: median, p90 (nearest rank) and how many went over
    the live deadline; and the counts. PURE."""
    ms = sorted(float(r["ms"]) for r in rows if "ms" in r)

    def rank(q: float) -> float | None:
        return ms[max(0, math.ceil(q * len(ms)) - 1)] if ms else None

    return {"moments": len(rows), "calls": len(ms),
            "errors": sum(1 for r in rows if "error" in r),
            "kept": sum(1 for r in rows if r.get("kept")),
            "median_ms": rank(0.5), "p90_ms": rank(0.9),
            "over_live_deadline": sum(1 for m in ms if m > over_ms), "over_ms": over_ms,
            #: BRIEF 956c: what the two new drops removed, and every kept
            #: thought with `repeat` unset, its text, for the parent to read.
            "dropped_repeat": sum((r.get("drops") or {}).get("repeat", 0) for r in rows),
            "dropped_order": sum((r.get("drops") or {}).get("order", 0) for r in rows),
            "kept_repeat_unset": [{"item": r.get("item"), "thought": k.get("thought")}
                                  for r in rows for k in r.get("kept") or ()
                                  if not k.get("repeat")]}


def judge(reply: Any, built: Mapping[str, Any]) -> dict[str, Any]:
    """The new validation and cite checks on one reply. PURE."""
    from brain.mind_loop import subconscious as S

    t = S.validate(reply, touchable=built["touchable"], meetable=())
    t = S.check_cites(t, built["shown"], built["scenes"])
    kept = [] if t.kind == S.KIND_NOTHING else [{
        "thought": t.thought, "kind": t.kind, "strength": t.strength, "touches": t.touches,
        "heard": [dict(h) for h in t.heard], "seen": list(t.seen),
        "repeat": t.repeat, "earlier_line": t.earlier_line, "later_line": t.later_line,
        "source": S.cited_source(t) or S.noticed_source(built["events"])}]
    #: BRIEF 956c: what each new drop removed (0 or 1 a moment).
    drops = {"repeat": int(t.filed == S.FILED_REPEAT), "order": int(t.filed == S.FILED_ORDER)}
    return {"kept": kept, "dropped": list(t.dropped), "filed": t.filed or None,
            "drops": drops,
            "model_kind": (reply or {}).get("kind") if isinstance(reply, Mapping) else None}


def request(messages: Sequence[Mapping[str, Any]], *, deadline_s: float = DEADLINE_S) -> Any:
    """The pass's call, as the pass makes it, on the BENCH session."""
    from brain.gateway import JsonRequest
    from brain.mind_loop import subconscious as S
    from brain.turn import sampling

    return JsonRequest(tier=S.TIER, priority=S.PRIORITY, deadline_s=deadline_s,
                       messages=[dict(m) for m in messages], schema=S.schema(),
                       schema_name="subconscious", max_tokens=S.MAX_TOKENS,
                       **sampling.request_kwargs(sampling.THINKING),
                       tags={"consumer": CONSUMER, "component": "bench",
                             "session_id": SESSION})


async def remake(store: Any, gw: Any, moments: Sequence[Mapping[str, Any]], *,
                 live_session: str = LIVE_SESSION,
                 deadline_s: float = DEADLINE_S) -> list[dict[str, Any]]:
    out = []
    for m in moments:
        head = {"item": m.get("item"), "ledger_id": m.get("ledger_id"), "at": m.get("at"),
                "not_rebuilt": list(NOT_REBUILT)}
        built = rebuild(store, m, live_session=live_session)
        if "error" in built:
            out.append({**head, "error": built["error"]})
            continue
        t0 = time.monotonic()
        try:
            reply, error = await gw.complete_json(request(built["messages"],
                                                          deadline_s=deadline_s)), None
        except Exception as exc:  # noqa: BLE001 - one failed call is one row
            reply, error = None, f"{type(exc).__name__}: {exc}"
        ms = round((time.monotonic() - t0) * 1000, 1)
        row = {**head, "ms": ms, "input": built["input"], "shown_lines": built["shown_lines"]}
        if error is not None:
            out.append({**row, "error": error})
            continue
        out.append({**row, **judge(reply, built), "reply": reply})
    return out


def gateway_from(args: argparse.Namespace) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_B_URL")
    if not url:
        raise SystemExit("refused: no --url and no BRAIN_TIER_B_URL in --env")
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b",
                      api_key=env_value(args.env, "BRAIN_TIER_B_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--moments", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--live-session", default=LIVE_SESSION)
    ap.add_argument("--deadline", type=float, default=DEADLINE_S)
    args = ap.parse_args(argv)
    from brain.store import Store

    moments = json.loads(Path(args.moments).read_text())
    gw = gateway_from(args)
    with Store.open_read_only(args.db) as store:
        rows = asyncio.run(remake(store, gw, moments, live_session=args.live_session,
                                  deadline_s=args.deadline))
    head = summary(rows)
    Path(args.out).write_text(json.dumps({"summary": head, "moments": rows},
                                         ensure_ascii=False, indent=1))
    print(json.dumps(head), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
