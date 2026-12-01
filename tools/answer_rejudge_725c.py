#!/usr/bin/env python3
"""Brief 725c: the live nearest-path closes, judged again by 725c's rule.

From 2026-12-01T11:27:00Z (725 live) until 725c is published, the after-turn
judgement (`brain.mind_loop.curiosity_answers`) closed the rows it was shown
NEAREST in meaning to his words, beside the rows the line before had asked
aloud, on the model's word alone; the backlog's dry run showed such closes
false ("Doing what?" closed "What are you making?"). This tool finds them and
asks each again under 725c.

SELECTION (`select`). Every `curiosity.answered` ledger row (source `memory`)
of pass `exchange` or `sweep`, judged, whose `at` is inside [start, end): each
key it closed as answered that is NOT in its `voiced` list, and each
realization it settled that is not. A sibling it closed with such a key ("the
same question as <key>") follows that key's verdict; a sibling of a voiced
row is not selected. A row with no `voiced` field (before 725) has none.

RE-JUDGEMENT (`rejudge`). The rows before 725c carry no statement, so a pick
re-read now would fail 725c's (ii) by construction: the judgement is ASKED
AGAIN, once per selected ledger row, as the backlog asks it -- his turn and
the robot's reply rebuilt from `turns`, the line before his turn read again --
shown the rows that judgement had as voiced (first, as asked aloud) and the
selected rows (`AnswerJudge.rejudge`, which writes nothing). A row KEEPS its
close only if the new judgement closes (or settles) it again; otherwise it is
REOPENED, with the rule's reason. A call that failed, or a turn that could
not be read, is `unjudged` and left as it is; a row no longer holding that
close (resolved since by anything else) is `moved` and left.

THE ROUTE (`apply`), as `tools/answer_retire_725.py`: ONE ledger row
`answer.rejudge` (source `memory`); each re-open through `mind.common.cas_row`
(writer `mind.curiosity`) -- `status` open, the close kept whole under
`reopened` and as `answer_was` / `resolved_at_was`, the close's fields off the
row, `resolve_via` kept -- and only while the row still holds that close; each
told fact linked to a re-opened row from that turn KEPT AS HIS WORDS ALONE
(`people.told_fact` with no question or curiosity, his turn as `told_in`) and
the linked row marked `superseded` (`brain.tools.memory._withdraw`); then one
render. NOTHING IS DELETED.

DRY RUN IS THE DEFAULT and opens the store read-only; it makes the model
calls (yielding to the voice: `tools/answer_backlog_725.py`'s `VoiceYield`)
and prints, per key, {turn, heard, question, verdict, why, statement} and the
counts; `--out` keeps that plan. `--apply --plan FILE` makes NO model call: it
re-opens the plan's `reopen` keys, after asserting that the number still
holding their close equals the plan's count (else it writes nothing).

USAGE
    tools/answer_rejudge_725c.py --end ISO [--start ISO] [--db PATH]
                                 [--env-file PATH] [--out FILE]
    tools/answer_rejudge_725c.py --end ISO --apply --plan FILE [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import pathlib
import sys
import time
from typing import Any

DB = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = pathlib.Path.home() / ".config/hexapod/brain.env"
START = "2026-12-01T11:27:00Z"
EVENT = "answer.rejudge"
LEDGER_SOURCE = "memory"
WRITER = "tools.answer_rejudge_725c"
PASSES = ("exchange", "sweep")
SIBLING_WHY = "the same question as "

KEEP = "keep"
REOPEN = "reopen"
UNJUDGED = "unjudged"
MOVED = "moved"


def _json(row: Any) -> dict:
    body = row.get("json") if isinstance(row, dict) else None
    return body if isinstance(body, dict) else {}


def _row(store, key: str) -> dict:
    return _json(store.get("state", key))


def _epoch(value: Any) -> float | None:
    from mind.common import epoch

    return epoch(value)


def select(store, start: float, end: float) -> list[dict]:
    """The judgements in [start, end) and the keys each closed NOT voiced,
    oldest first. A sibling follows the key it was closed with."""
    from brain.mind_loop.curiosity_answers import LEDGER_EVENT
    from mind.common import iso

    #: The store stamps a row when it lands, after the judgement's `at`.
    rows = store.query("ledger", where={"source": LEDGER_SOURCE, "ts": {">=": iso(start)}},
                       order="id asc")
    out = []
    for row in rows:
        j = _json(row)
        at = _epoch(j.get("at"))
        if (j.get("event") != LEDGER_EVENT or j.get("pass") not in PASSES
                or j.get("outcome") != "judged" or at is None or not start <= at < end):
            continue
        voiced = [str(k) for k in j.get("voiced") or ()]
        closed = [c for c in j.get("closed") or () if isinstance(c, dict)]
        keys = [str(c.get("key")) for c in closed
                if not str(c.get("why") or "").startswith(SIBLING_WHY)
                and str(c.get("key")) not in voiced]
        keys += [str(k) for k in j.get("settled") or () if str(k) not in voiced
                 and str(k) not in keys]
        siblings = {}
        for c in closed:
            why = str(c.get("why") or "")
            if why.startswith(SIBLING_WHY) and why[len(SIBLING_WHY):] in keys:
                siblings[str(c.get("key"))] = why[len(SIBLING_WHY):]
        if keys:
            out.append({"ledger": int(row["id"]), "at": j.get("at"), "pass": j.get("pass"),
                        "turn": int(j.get("turn") or 0), "run_id": str(j.get("run_id") or ""),
                        "voiced": voiced, "keys": keys, "siblings": siblings})
    return out


def exchange(store, turn_id: int, session_id: str):
    """His turn rebuilt as the backlog rebuilds it, or None."""
    from brain.mind_loop.curiosity_answers import Exchange, _speech, robot_before

    rows = store.query("turns", where={"id": int(turn_id)}, limit=1)
    if not rows:
        return None
    turn = rows[0]
    run_id = str(turn.get("run_id") or "")
    said = ""
    if run_id:
        replies = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                              order="id asc")
        said = " ".join(_speech(r.get("text")) for r in replies).strip()
    session = str(turn.get("session_id") or session_id)
    return Exchange(heard=str(turn.get("text") or ""), said=said, who="", run_id=run_id,
                    session_id=session, turn_id=int(turn_id),
                    asked=robot_before(store, session, int(turn_id)))


def holds_close(body: dict, source: str) -> bool:
    """Still closed by THAT turn: resolved, from it."""
    return (str(body.get("status") or "") == "resolved"
            and str(body.get("resolved_source") or "") == source)


async def rejudge(store, judge, selection: list[dict], *, session_id: str = "reachy") -> dict:
    """Each selected judgement asked again; a verdict per key. Writes nothing."""
    keys: list[dict] = []
    for sel in selection:
        source = f"turn:{sel['turn']}"
        ex = await asyncio.to_thread(exchange, store, sel["turn"], session_id)
        got = None
        if ex is not None:
            got = await judge.rejudge(ex, voiced_keys=sel["voiced"], keys=sel["keys"])
        closes = {c["key"]: c for c in (got or {}).get("closes", ())} | \
            {c["key"]: c for c in (got or {}).get("settles", ())}
        refused = {r["key"]: r for r in (got or {}).get("refused", ())}
        verdicts: dict[str, dict] = {}
        for key in sel["keys"]:
            if got is None or got.get("error"):
                verdict, why, statement = UNJUDGED, (got or {}).get("error") or \
                    "his turn or the row could not be read", ""
            elif key in closes:
                verdict, why, statement = KEEP, "", closes[key].get("statement", "")
            elif key in refused:
                verdict, why, statement = REOPEN, refused[key]["why"], refused[key]["statement"]
            else:
                verdict, why, statement = REOPEN, got.get("reading") or "not picked", ""
            verdicts[key] = {"verdict": verdict, "why": why, "statement": statement}
        for sib, primary in sel["siblings"].items():
            verdicts[sib] = {**verdicts[primary], "sibling_of": primary}
        for key, found in verdicts.items():
            body = _row(store, key)
            moved = found["verdict"] == REOPEN and not holds_close(body, source)
            keys.append({"key": key, "turn": sel["turn"], "ledger": sel["ledger"],
                         "heard": ex.heard if ex is not None else "",
                         "question": str(body.get("question") or body.get("text") or "")[:240],
                         **found,
                         **({"verdict": MOVED, "why": f"no longer closed by {source}"}
                            if moved else {})})
    counts = {name: sum(k["verdict"] == name for k in keys)
              for name in (KEEP, REOPEN, UNJUDGED, MOVED)}
    return {"judgements": len(selection), "selected": len(keys), "counts": counts,
            "keys": keys}


def _reopen(store, key: str, source: str, why: str, *, by: int, now: float) -> bool:
    from mind.common import cas_row, iso

    from mind import curiosity

    def change(row):
        if row is None or not holds_close(row, source):
            return None
        row["reopened"] = {
            "why": why, "by": int(by), "at": iso(now),
            **{k: row.get(k) for k in ("answer", "resolved_at", "resolved_source",
                                       "resolved_why", "resolve_via")}}
        if row.get("answer"):
            row["answer_was"] = row.get("answer")
        if row.get("resolved_at"):
            row["resolved_at_was"] = row.get("resolved_at")
        for field in ("answer", "resolved_at", "resolved_source", "resolved_why",
                      "resolved_frivolous"):
            row.pop(field, None)
        row["status"] = "open"
        row["last_touched_ts"] = now
        return row

    return cas_row(store, key, change, writer=curiosity.ROW_WRITER) is not None


def linked_facts(store, key: str, source: str) -> list[str]:
    """The told facts linking his turn's words to this row, not withdrawn."""
    from mind.people import FACT_WITHDRAWN

    out = []
    for row in store.query("state", where={"key": {"like": "fact.%"}}):
        j = _json(row)
        if (str(j.get("curiosity") or "") == key and str(j.get("told_in") or "") == source
                and str(j.get("status") or "") not in FACT_WITHDRAWN):
            out.append(str(row["key"]))
    return out


def his_words(fact: dict) -> str:
    """His words out of a told fact's text (`... he said: "<words>"`)."""
    text = str(fact.get("fact") or "")
    mark = 'he said: "'
    at = text.rfind(mark)
    return text[at + len(mark):].rstrip().removesuffix('"') if at >= 0 else ""


class PlanMismatch(RuntimeError):
    """The store no longer matches the dry run: nothing is written."""


def apply(store, plan: dict, *, now: float | None = None) -> dict:
    """Re-open the plan's `reopen` keys by the route; refused whole when the
    number still holding their close differs from the plan's count."""
    from brain.tools.memory import FAMILY, _withdraw
    from mind.common import append_ledger, iso
    from mind.people import FACT_SUPERSEDED, told_fact

    from mind import curiosity

    now = time.time() if now is None else now
    todo = [k for k in plan.get("keys") or () if k.get("verdict") == REOPEN]
    want = int((plan.get("counts") or {}).get(REOPEN, -1))
    acting = [k for k in todo if holds_close(_row(store, k["key"]), f"turn:{k['turn']}")]
    if len(todo) != want or len(acting) != want:
        raise PlanMismatch(f"the plan re-opens {want}; {len(todo)} listed, {len(acting)} "
                           "still hold their close: nothing written")
    by = append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT, "at": iso(now), "brief": "725c",
        "keys": {k["key"]: {"turn": k["turn"], "why": k["why"]} for k in acting}},
        writer=WRITER)
    base = {"event": EVENT, "family": FAMILY, "run_id": None, "session_id": None}
    done = []
    for k in acting:
        source = f"turn:{k['turn']}"
        why = f"brief 725c: judged again, {k['why']}"
        facts = linked_facts(store, k["key"], source)
        ok = _reopen(store, k["key"], source, why, by=int(by or 0), now=now)
        kept = []
        for fact in facts if ok else ():
            new = told_fact(store, {}, his_words(_row(store, fact)), curiosity="",
                            source=source, now=now)
            if new:
                _withdraw(store, FAMILY, fact, base, status=FACT_SUPERSEDED,
                          superseded_by=new)
                kept.append({"fact": fact, "superseded_by": new})
        done.append({"key": k["key"], "done": ok, "facts": kept})
    curiosity._render(store, now)
    return {"ledger": by, "keys": done}


def _backlog_tool():
    path = pathlib.Path(__file__).resolve().parent / "answer_backlog_725.py"
    spec = importlib.util.spec_from_file_location("answer_backlog_725", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def dry(args: argparse.Namespace, start: float, end: float) -> dict:
    from brain.mind_loop.curiosity_answers import AnswerJudge
    from brain.store import Store
    from perception.speech_onset import NOT_BUSY_UNREADABLE

    tool = _backlog_tool()
    gw, session, env = tool.gateway(pathlib.Path(args.env_file).expanduser())
    reader = tool.onset_reader(env)
    if reader.read().reason == NOT_BUSY_UNREADABLE:
        raise SystemExit(f"the brain's speech-onset file {reader.path} cannot be read: "
                         "refused, a re-judgement that cannot see the voice does not run")
    with Store.open_read_only(args.db) as store:
        judge = AnswerJudge(store, gw, hold=lambda: None, session_id=session,
                            yielding=tool.VoiceYield(gw, reader))
        out = await rejudge(store, judge, select(store, start, end), session_id=session)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--start", default=START)
    ap.add_argument("--end", required=True, help="the window's end (ISO, exclusive)")
    ap.add_argument("--out", default="", help="keep the dry run's plan here")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--plan", default="", help="the dry run's plan (with --apply)")
    args = ap.parse_args(argv)
    start, end = _epoch(args.start), _epoch(args.end)
    if start is None or end is None or not start < end:
        raise SystemExit("--start and --end must be ISO times, start before end")
    if not args.apply:
        out = asyncio.run(dry(args, start, end))
        out = {"dry_run": True, "start": args.start, "end": args.end, **out}
        text = json.dumps(out, indent=1, ensure_ascii=False)
        if args.out:
            pathlib.Path(args.out).write_text(text, encoding="utf-8")
        print(text)
        return 0
    if not args.plan:
        raise SystemExit("--apply needs --plan: the dry run's plan, which it re-opens")
    plan = json.loads(pathlib.Path(args.plan).read_text(encoding="utf-8"))
    if plan.get("start") != args.start or plan.get("end") != args.end:
        raise SystemExit("the plan's window is not this window")
    from brain.store import Store

    with Store.open(args.db) as store:
        try:
            out = apply(store, plan)
        except PlanMismatch as exc:
            print(json.dumps({"dry_run": False, "refused": str(exc)}))
            return 1
    print(json.dumps({"dry_run": False, "reopened": sum(k["done"] for k in out["keys"]),
                      **out}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
