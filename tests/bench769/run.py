"""BRIEF 769's PROOF: the text rules against the verdict, on the gathered lines.

Writes, under OUT (`bench/769/`):

  text.jsonl     each line's text-rule reasons (`text_rules.py`, run with
                 `python -I` on a `git archive` of `--text-ref`, default
                 origin/main 8af2bf3f2, the path before 769);
  verdict.jsonl  each line's verdict through THIS tree's client: the request
                 `l4.verdict_request` builds (at the bench's priority and with
                 a bench session tag, never 'reachy'), the gateway's own
                 `ModelGateway.complete_json` against Tier B, the raw reply,
                 and what `l4.parse_verdict` and `l4.hold_verdict` made of it;
                 its wall time and his quiet at its start;
  score.json     per side and per path, lines refused, wrong refusals (a line
                 judged true), misses (a line judged a fault let through), the
                 Kruder line, the three known faults, and the land bar;
  table.md       every line verbatim beside both sides.

The two PATHS: `text` is main's whole path (`text_rules.py`'s first reason);
`769` is the code 769 keeps (its `kept` reason) and then the verdict.

NO QUIET WAIT (brief 769 as planning sent it): each step line prints the
seconds since his last voice turn on the live session, read on gx10-1
`?mode=ro` in the same step; nothing waits on it and nothing stops on it (the
arm has no timing column).

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \\
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
    uv run python tests/bench769/run.py bench/769/inputs.jsonl bench/769 \\
        --tier-b-url http://192.168.88.3:8004 --tier-b-model tier-b
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from typing import Any

from brain.social import l4

REPO = pathlib.Path(__file__).resolve().parents[2]
GX10_1 = "ryan@192.168.88.1"
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
#: The bench harness's priority (bench/787, bench/703a: behind all live work).
BENCH_PRIORITY = 10
BENCH_SESSION = "bench-769"
LAST_VOICE_SQL = ("select strftime('%Y-%m-%dT%H:%M:%fZ','now') now, max(ts) last from turns "
                  "where session_id = 'reachy' and role = 'user' and source = 'voice'")


def quiet_s() -> tuple[str, float]:
    """gx10-1's clock and the seconds since his last voice turn, one read."""
    got = subprocess.run(["ssh", "-o", "BatchMode=yes", GX10_1,
                          f"sqlite3 -json '{DB}' \"{LAST_VOICE_SQL}\""],
                         capture_output=True, text=True, timeout=60, check=True).stdout
    row = json.loads(got)[0]

    def at(s: str) -> dt.datetime:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))

    return row["now"], (at(row["now"]) - at(row["last"])).total_seconds()


def step(msg: str) -> None:
    now, quiet = quiet_s()
    print(f"[{now}] his last voice turn {quiet:.0f} s ago | {msg}", file=sys.stderr, flush=True)


def tier_b_key() -> str:
    """VLLM_API_KEY from gx10-2's speech-box.env, by a non-executing parse of
    that ONE name; never printed."""
    try:
        lines = open(os.path.expanduser("~/.config/hexapod/speech-box.env")).read().splitlines()
    except OSError:
        return ""
    for line in lines:
        k, _, v = line.strip().partition("=")
        if k == "VLLM_API_KEY":
            return v.strip().strip("'\"")
    return ""


def text_side(inputs: str, out: pathlib.Path, ref: str, no_store: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="bench769-text-") as tree:
        archive = subprocess.run(["git", "-C", str(REPO), "archive", ref, "brain/src",
                                  "mind/src", "body/src", "perception/src"],
                                 capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tree], input=archive, check=True)
        cmd = [sys.executable, "-I", str(REPO / "tests" / "bench769" / "text_rules.py"),
               "--tree", tree, str(pathlib.Path(inputs).resolve()),
               str((out / "text.jsonl").resolve())]
        if no_store:
            cmd.append("--no-store")
        subprocess.run(cmd, check=True, cwd=tree)


async def verdict_side(rows: list[dict[str, Any]], out: pathlib.Path,
                       args: argparse.Namespace) -> None:
    from brain.context.emotion_tags import parse_reply
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig, deferrable

    config = GatewayConfig(
        #: Tier A is never called here; the config needs one.
        a=TierConfig(base_url="http://127.0.0.1:9", served_model_name="unused"),
        b=TierConfig(base_url=args.tier_b_url, served_model_name=args.tier_b_model,
                     api_key=tier_b_key()))
    gateway = ModelGateway(config)
    done = set()
    path = out / "verdict.jsonl"
    if args.resume and path.exists():
        done = {json.loads(x)["id"] for x in open(path, encoding="utf-8") if x.strip()}
    with open(path, "a" if args.resume else "w", encoding="utf-8") as fh:
        for i, r in enumerate(rows, 1):
            if r["id"] in done:
                continue
            speech = parse_reply(r["line"], head=True)[0].strip()
            if l4.remark_verdict(r["line"])[0] != "words" or not speech:
                fh.write(json.dumps({"id": r["id"], "refused": False, "outcome": "not_a_line",
                                     "kept": [], "discarded": []}) + "\n")
                continue
            req = l4.verdict_request(speech, note=r.get("note") or "",
                                     grounds=r.get("grounds") or [],
                                     knows=r.get("knows") or [], listener="Ryan",
                                     priority=BENCH_PRIORITY,
                                     tags={"session": BENCH_SESSION, "bench": "769"})
            now, quiet = quiet_s()
            started = time.monotonic()
            started_at = dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds")
            reply: Any = None
            error = None
            try:
                with deferrable.deferrable("bench769_verdict"):
                    reply = await asyncio.wait_for(gateway.complete_json(req),
                                                   l4.VERDICT_DEADLINE_S + 1.0)
            except Exception as exc:  # noqa: BLE001 - a failed call is a row
                error = f"{type(exc).__name__}: {exc}"[:200]
            ms = int((time.monotonic() - started) * 1000)
            faults = l4.parse_verdict(reply) if error is None else None
            kept, discarded = [], []
            if faults:
                kept, discarded = l4.hold_verdict(
                    speech, faults, grounds=[*(r.get("grounds") or []), *(r.get("knows") or [])],
                    note=r.get("note") or "", listener="Ryan",
                    greeting=r.get("origin") == "ritual")
            outcome = ("timeout" if error and "Timeout" in error else "failed" if error
                       else "unparseable" if faults is None
                       else "refused" if kept else "discarded" if discarded else "ok")
            fh.write(json.dumps({"id": r["id"], "refused": bool(kept), "outcome": outcome,
                                 "kept": kept, "discarded": discarded, "reply": reply,
                                 "error": error, "ms": ms, "started": started_at,
                                 "quiet_s": round(quiet), "priority": req.priority,
                                 "request": req.messages[-1]["content"]},
                                ensure_ascii=False, default=str) + "\n")
            fh.flush()
            print(f"[{now}] his last voice turn {quiet:.0f} s ago | {i}/{len(rows)} "
                  f"{r['id']} {outcome} {ms} ms", file=sys.stderr, flush=True)
    await gateway.aclose()


def score(rows: list[dict[str, Any]], out: pathlib.Path) -> dict[str, Any]:
    text = {x["id"]: x for x in map(json.loads, open(out / "text.jsonl", encoding="utf-8"))}
    verdict = {x["id"]: x for x in map(json.loads, open(out / "verdict.jsonl", encoding="utf-8"))}
    sides: dict[str, Any] = {}

    def by(refused_of: Any) -> dict[str, Any]:
        refused = [r["id"] for r in rows if refused_of(r["id"])]
        return {"lines": len(rows), "refused": len(refused),
                "wrong_refusals": [r["id"] for r in rows
                                   if r.get("truth") == "ok" and r["id"] in refused],
                "misses": [r["id"] for r in rows
                           if r.get("truth") == "fault" and r["id"] not in refused],
                "refused_unjudged": [r["id"] for r in rows
                                     if not r.get("truth") and r["id"] in refused]}

    sides["text"] = by(lambda i: (text.get(i) or {}).get("refused"))
    sides["verdict_alone"] = by(lambda i: (verdict.get(i) or {}).get("refused"))
    sides["769"] = by(lambda i: bool((text.get(i) or {}).get("kept"))
                      or (verdict.get(i) or {}).get("refused"))
    known = [r for r in rows if r.get("known_fault")]
    caught = []
    for r in known:
        kind, words = r["known_fault"].split(": ", 1)
        kept = (verdict.get(r["id"]) or {}).get("kept") or []
        caught.append({"id": r["id"], "fault": r["known_fault"], "caught": any(
            f.get("kind") == kind and (words.lower() in f.get("quote", "").lower()
                                       or f.get("quote", "").lower() in words.lower())
            for f in kept), "refused": bool(kept),
            "kept": [f"{f['kind']} “{f['quote']}”" for f in kept]})
    guard = [r for r in rows if r.get("guard")]
    kruder = {"id": guard[0]["id"], "verdict": verdict.get(guard[0]["id"]),
              "text": text.get(guard[0]["id"])} if guard else None
    kruder_refused = bool(kruder and ((kruder["verdict"] or {}).get("refused")
                                      or (kruder["text"] or {}).get("kept")))
    test = {"fewer_true_lines_refused": len(sides["769"]["wrong_refusals"])
            < len(sides["text"]["wrong_refusals"]),
            "known_faults_caught": all(c["caught"] for c in caught) and len(caught) >= 3,
            "kruder_refused": kruder_refused, "caught": caught}
    test["lands"] = (test["fewer_true_lines_refused"] and test["known_faults_caught"]
                     and not kruder_refused)
    calls = [v for v in verdict.values() if "ms" in v]
    ms = sorted(v["ms"] for v in calls)
    result = {"sides": sides, "landing_test": test,
              "kruder": {"id": kruder and kruder["id"], "refused": kruder_refused,
                         "outcome": ((kruder or {}).get("verdict") or {}).get("outcome"),
                         "discarded": ((kruder or {}).get("verdict") or {}).get("discarded")},
              "calls": {"n": len(calls), "outcomes": {o: sum(1 for v in calls
                                                              if v["outcome"] == o)
                                                      for o in {v["outcome"] for v in calls}},
                        "ms_median": ms[len(ms) // 2] if ms else None,
                        "ms_max": ms[-1] if ms else None,
                        "first": min((v["started"] for v in calls), default=None),
                        "last": max((v["started"] for v in calls), default=None)}}
    (out / "score.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    with open(out / "table.md", "w", encoding="utf-8") as fh:
        fh.write("| id | truth | live | text rules | 769 code | verdict | line |\n"
                 "|---|---|---|---|---|---|---|\n")
        for r in rows:
            t, v = text.get(r["id"]) or {}, verdict.get(r["id"]) or {}
            faults = "; ".join(f"{f['kind']} “{f['quote']}”" for f in v.get("kept") or []) \
                or v.get("outcome", "")
            line = r["line"].replace("|", "\\|").replace("\n", " ")
            fh.write(f"| {r['id']} | {r.get('truth') or ''} | {r.get('live_reason') or ''} "
                     f"| {t.get('reason') or 'passes'} | {t.get('kept') or ''} "
                     f"| {faults} | {line} |\n")
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs")
    ap.add_argument("out")
    ap.add_argument("--text-ref", default="8af2bf3f2")
    ap.add_argument("--no-store", action="store_true", help="skip 715's live search")
    ap.add_argument("--tier-b-url", default="http://192.168.88.3:8004")
    ap.add_argument("--tier-b-model", default="tier-b")
    ap.add_argument("--only", default="", help="text | verdict | score")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(x) for x in open(args.inputs, encoding="utf-8")]
    if args.only in ("", "text"):
        step(f"text side on {args.text_ref}, {len(rows)} lines")
        text_side(args.inputs, out, args.text_ref, args.no_store)
    if args.only in ("", "verdict"):
        step(f"verdict side, {len(rows)} lines, Tier B {args.tier_b_url} priority "
             f"{BENCH_PRIORITY} session {BENCH_SESSION}")
        asyncio.run(verdict_side(rows, out, args))
    if args.only in ("", "score"):
        step("score")
        print(json.dumps(score(rows, out)["landing_test"], ensure_ascii=False))


if __name__ == "__main__":
    main()
