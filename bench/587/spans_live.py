#!/usr/bin/env python3
"""BRIEF 587, population 1: one voice turn of his as consecutive spans, from
the telemetry the live brain already writes. Read only (`?mode=ro`).

    python3 spans_live.py FROM_TS [TO_TS] [--db PATH] [--json OUT]

Joins, per run (all on the brain's clock):
  turn_admitted (session reachy, trigger voice; turns.source IN voice/web)
  -> the reply's `turn_marks` (same run_id) -> the mic row whose `anchor_ts`
  is the reply's `speech_end_key` -> `model_gateway` consumer=turn burst 1/2
  -> `tts_trace`, `decode_pacing`, `tool_loop`, `body.speaker` (same run_id).
Spans (ms), consecutive, summing to speech_end -> first_heard:
  endpoint   speech_end -> commit                (mic marks_ms.commit)
  stt        commit -> final (incl. second pass) (mic marks_ms.final - commit)
  assembly   final -> request 1 start            (model_gateway ts - total_ms)
  prefill    request 1 start -> first token      (model_gateway ttft_ms)
  to_clause  first token -> first clause cut     (reply anchor + marks_ms.first_clause)
  tts        clause 0 handed over -> engine first byte (tts_trace clauses[0])
  playout    engine first byte -> first heard    (reply marks_ms.first_heard)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import statistics
import sys

DB = "/home/ryan/.local/share/hexapod/hexapod.db"


def ep(stamp: str) -> float:
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def load(raw: str):
    d = json.loads(raw)
    return json.loads(d) if isinstance(d, str) else d


def stats(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "median": round(statistics.median(vals), 1),
            "p90": round(vals[min(len(vals) - 1, int(0.9 * len(vals)))], 1),
            "max": round(vals[-1], 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("start")
    ap.add_argument("end", nargs="?", default="9999")
    ap.add_argument("--db", default=DB)
    ap.add_argument("--json")
    a = ap.parse_args()
    c = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    q = lambda sql, *p: c.execute(sql, p).fetchall()  # noqa: E731
    print("read at", dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
          "window", a.start, a.end)
    his = q("select source, count(*) from turns where session_id='reachy' and role='user' "
            "and source in ('voice','web') and ts>=? and ts<? group by 1", a.start, a.end)
    print("his turns (turns, role=user, source IN voice/web):", his)
    adm = q("select json from ledger where source='gateway' and "
            "json_extract(json,'$.event')='turn_admitted' and ts>=? and ts<? "
            "and json_extract(json,'$.session_id')='reachy' order by id", a.start, a.end)
    lo = a.start
    hi = a.end if a.end != "9999" else "9999"

    def by_run(event: str) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for (raw,) in q("select json from ledger where source='gateway' and "
                        "json_extract(json,'$.event')=? and ts>=? and ts<?", event, lo, hi):
            d = load(raw)
            out.setdefault(d.get("run_id") or "", []).append(d)
        return out

    marks = by_run("turn_marks")
    mic = {}
    for rows in marks.values():
        for d in rows:
            if d.get("anchor") == "speech_end" and d.get("anchor_ts"):
                mic[d["anchor_ts"]] = d
    tts, pac, loop, spk = (by_run(e) for e in ("tts_trace", "decode_pacing", "tool_loop",
                                                "body.speaker"))
    mg: dict[str, list[dict]] = {}
    for ts, raw in q("select ts, json from ledger where source='model_gateway' and ts>=? "
                     "and ts<?", lo, hi):
        d = load(raw)
        tags = d.get("tags") or {}
        if tags.get("consumer") == "turn" and tags.get("run_id"):
            d["_end"] = ep(d["ts"])
            mg.setdefault(tags["run_id"], []).append(d)
    rows, skipped = [], {}

    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1

    for (raw,) in adm:
        d = load(raw)
        run = d.get("run_id")
        src = q("select source from turns where id=?", d.get("turn_id"))
        if not src or src[0][0] not in ("voice", "web"):
            skip("not voice/web turn")
            continue
        if src[0][0] == "web":
            skip("web (no voice spans)")
            continue
        reply = next((m for m in marks.get(run, []) if m.get("marks_ms", {}).get("first_heard")
                      is not None), None)
        if reply is None:
            skip("no reply turn_marks with first_heard")
            continue
        m = mic.get(reply.get("speech_end_key"))
        if m is None:
            skip("no mic speech_end row on the key")
            continue
        reqs = sorted(mg.get(run, []), key=lambda r: r["_end"] - r["total_ms"] / 1000)
        if not reqs or reqs[0].get("ttft_ms") is None:
            skip("no model_gateway turn request with ttft")
            continue
        tl = (loop.get(run) or [{}])[0]
        if tl.get("calls"):
            skip("tool turn (first words after a tool call)")
            continue
        tr = (tts.get(run) or [None])[0]
        if not tr or not tr.get("clauses"):
            skip("no tts_trace")
            continue
        pc = (pac.get(run) or [{}])[0]
        se = ep(m["anchor_ts"])
        mm = m["marks_ms"]
        ra, rm = ep(reply["anchor_ts"]), reply["marks_ms"]
        r1 = reqs[0]
        r1_start = r1["_end"] - r1["total_ms"] / 1000
        ft = r1_start + r1["ttft_ms"] / 1000
        t0 = ep(tr["t0_ts"])
        c0 = tr["clauses"][0]
        t = {
            "speech_end": se, "commit": se + mm["commit"] / 1000,
            "final": se + mm["final"] / 1000, "admit": d["admitted_ts"],
            "req1_start": r1_start, "first_token": ft, "req1_end": r1["_end"],
            "attach": ra + rm.get("attach", 0) / 1000,
            "first_clause": ra + rm["first_clause"] / 1000,
            "tts_request": t0 + c0["t_request_ms"] / 1000,
            "tts_first_byte": t0 + c0["t_engine_first_byte_ms"] / 1000,
            "first_audio": ra + rm["first_audio"] / 1000,
            "first_heard": ra + rm["first_heard"] / 1000,
        }
        ms = lambda x, y: round((t[y] - t[x]) * 1000, 1)  # noqa: E731
        later = tr["clauses"][1:]
        cont = reqs[1] if len(reqs) > 1 else None
        row = {
            "run_id": run, "ts": m["anchor_ts"],
            "endpoint": ms("speech_end", "commit"), "stt": ms("commit", "final"),
            "assembly": ms("final", "req1_start"), "prefill": ms("req1_start", "first_token"),
            "to_clause": ms("first_token", "first_clause"),
            "tts": ms("first_clause", "tts_first_byte"),
            "playout": ms("tts_first_byte", "first_heard"),
            "sum": ms("speech_end", "first_heard"),
            "row_total": reply.get("speech_end_to_first_heard_ms"),
            # the parts
            "second_pass_ms": m.get("second_pass_ms"), "stt_source": m.get("stt_source"),
            "final_to_admit": ms("final", "admit"), "admit_to_req1": ms("admit", "req1_start"),
            "ft_to_req1_end": ms("first_token", "req1_end"),
            "ft_to_attach": ms("first_token", "attach"),
            "req1_end_to_clause": ms("req1_end", "first_clause"),
            "clause_to_tts_request": ms("first_clause", "tts_request"),
            "tts_engine": round(c0["t_engine_first_byte_ms"] - c0["t_request_ms"], 1),
            "fb_to_first_audio": ms("tts_first_byte", "first_audio"),
            "first_audio_to_heard": ms("first_audio", "first_heard"),
            "first_clause_chars": pc.get("first_clause_chars"),
            "first_clause_spoken_chars": pc.get("first_clause_spoken_chars"),
            "first_clause_tokens": pc.get("first_clause_tokens"),
            "abort_used": pc.get("abort_used"), "hold_s": pc.get("hold_s"),
            "uncached": (r1.get("prompt_tokens") or 0) - (r1.get("cached_tokens") or 0)
            if r1.get("cached_tokens") is not None else None,
            "c0_emit": c0.get("emit_reason"), "c0_chars": c0.get("chars"),
            "c0_audio_s": c0.get("audio_seconds"),
            # the rest of the reply
            "cont_tok_s": (round(cont["completion_tokens"] / ((cont["total_ms"] - cont["ttft_ms"])
                                                              / 1000), 1)
                           if cont and cont.get("completion_tokens") and cont.get("ttft_ms")
                           and cont["total_ms"] > cont["ttft_ms"] else None),
            "later_rtf": [round(x["audio_seconds"] / ((x["t_last_chunk_ms"] - x["t_request_ms"])
                                                      / 1000), 3)
                          for x in later if x.get("t_last_chunk_ms") and x.get("audio_seconds")],
            "later_text_wait_ms": [round(later[i]["t_request_ms"]
                                         - tr["clauses"][i]["t_end_ms"], 1)
                                   for i in range(len(later)) if tr["clauses"][i].get("t_end_ms")],
            "reply_rtf": (tr.get("totals") or {}).get("audio_s_per_wall_s"),
            "clauses": len(tr["clauses"]),
            "underruns_speech": (spk.get(run) or [{}])[0].get("underruns_speech"),
        }
        rows.append(row)
    print("voice turns joined:", len(rows), "skipped:", skipped)
    keys = ["endpoint", "stt", "assembly", "prefill", "to_clause", "tts", "playout", "sum",
            "row_total", "second_pass_ms", "final_to_admit", "admit_to_req1", "ft_to_req1_end",
            "ft_to_attach", "req1_end_to_clause", "clause_to_tts_request", "tts_engine",
            "fb_to_first_audio", "first_audio_to_heard", "first_clause_spoken_chars",
            "first_clause_tokens", "uncached", "c0_audio_s", "cont_tok_s", "reply_rtf",
            "clauses", "underruns_speech"]
    for k in keys:
        print(f"  {k:24s} {stats([r[k] for r in rows])}")
    flat = lambda k: [v for r in rows for v in r[k]]  # noqa: E731
    print(f"  {'later_rtf':24s} {stats(flat('later_rtf'))}")
    tw = flat("later_text_wait_ms")
    print(f"  {'later_text_wait_ms':24s} {stats(tw)}  (>5 ms: TTS idle on text: "
          f"{sum(1 for v in tw if v > 5)} of {len(tw)})")
    print("  c0 emit reasons:", {k: sum(1 for r in rows if r['c0_emit'] == k)
                                 for k in {r['c0_emit'] for r in rows}})
    print("  sum-vs-row max abs diff ms:",
          max((abs(r["sum"] - r["row_total"]) for r in rows if r["row_total"] is not None),
              default=None))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
