#!/usr/bin/env python3
"""Task 41 Part D arm 1: task 28 Part C.3's decode benchmark, re-taken.

Copied verbatim from bench/28/gx10-1/partC-standalone/decode_bench.py on
2026-09-18; the only change is `"priority": 1` in build_body (see below).

Task 28 Part C.3 -- standalone decode benchmark, MTP-off arm.

The brief (docs/tasks/28-qwen-single-box.md, Part C.3):

  "Standalone, before the brain: single stream at temperature 0, warm, three
   runs each of count-to-100, code and prose, tokens per second with MTP off;
   the same three with MTP=2 in a second launch, so the cost of turning the
   drafter off is a number of ours ... Then MTP off stays."

WHAT THIS SCRIPT ACTUALLY MEASURES -- read this before quoting a number.

  The brief says "standalone, before the brain".  On gx10-1 tonight the brain
  (pid 1397763) is LIVE and serving Ryan's robot against this same engine, and
  the standing rules forbid stopping it.  So the figure this script produces is

      single stream against the engine with an idle brain resident,

  NOT "bare engine".  The difference is not cosmetic: the brain holds a 16k
  aligned prefix in the engine's prefix cache, it issues its own
  POST /v1/chat/completions for prefix warms and ambient jobs, and the robot
  speaks on its own every 3 to 11 minutes.  Those turns cannot be prevented,
  only detected and excluded -- which is what the contamination check below
  does.  A run that overlapped brain traffic is discarded and retried; the
  statistics are computed over clean runs only.  The residual is the engine's
  memory-side state (prefix cache occupancy, KV pool) that an idle brain keeps
  warm and a truly bare engine would not have.  Report the number with that
  qualifier attached.

CONTAMINATION -- three detectors, all rows printed, never just a count.

  A. the brief's literal rule: lines matching
         yield: ambient jobs held (first token of <runid>)
     with a timestamp inside the run's window.
  B. turn spans: each `yield: ambient jobs held (...)` opens a turn and the
     next `yield: ambient jobs resumed after Xs (...)` closes it; a run whose
     window OVERLAPS such a span is contaminated.  This catches the hole in
     rule A -- a turn that started BEFORE the run began and was still decoding
     while the run ran leaves no "held" line inside the window at all.
  C. engine traffic: the brain's own
         httpx: HTTP Request: POST http://127.0.0.1:18300/...
     lines inside the window (prefix warms, ambient jobs, tokenize).  These
     contend for the same GPU and are not covered by A or B.

  Default rule is `strict` = A or B or C.  `--contamination-rule brief` falls
  back to A alone, which is the brief's literal wording and is weaker; the
  chosen rule is recorded verbatim in every output file.

  This script's OWN requests never appear in brain.log -- brain.log is written
  by the brain process, this is a separate process -- so no detector can match
  our own traffic.  That is checked, not assumed: the netloc we match on is
  the brain's httpx client line, and our requests are made with urllib here.

  A window is never called clean on the strength of an empty match.  Before a
  window is judged, the log must have advanced PAST the window's end (the
  brain's scheduler emits a line at least every ~10 s; observed max gap on
  2026-09-11 was 10.02 s).  If it has not advanced within --settle-max, or the
  window falls outside the range of log actually scanned, the verdict is
  UNKNOWN and the run is discarded -- not clean.

THINKING MUST BE OFF.  This engine, asked with thinking on, returns
content=None and puts the whole reply in reasoning_tokens, which would produce
a silently wrong tokens/sec.  Every request sends
  "chat_template_kwargs": {"enable_thinking": false}
and every response is checked: content must be a non-empty string, and if the
response carries usage.completion_tokens_details.reasoning_tokens it must be 0.
A violation aborts loudly rather than being averaged in.

MISSING FIELDS are reported, never defaulted.  If usage.completion_tokens is
absent the run records completion_tokens: null, lists the missing field, and is
discarded as invalid.  No substitution, no zero, no guess.

TRUNCATION.  finish_reason == "length" means the cap cut the reply off; that
is not a valid tokens/sec sample.  Such a run is recorded in full, flagged
truncated, discarded, and retried.  It is never averaged.

STREAMING.  Tokens/sec is computed from a NON-streaming call:
usage.completion_tokens over total wall.  A separate, clearly labelled
streaming pass records time-to-first-token only (one per workload, same
contamination gate).  TTFT is never inferred from a non-streaming call and
tokens/sec is never taken from the streaming pass.  --no-ttft skips it.

Stdlib only.  Run it with uv, never system python.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# --------------------------------------------------------------------------
# workloads -- names are exactly count / code / prose, as the brief requires
# --------------------------------------------------------------------------

WORKLOADS: dict[str, dict] = {
    "count": {
        "prompt": "Count from 1 to 100, one number per line, nothing else.",
        # ~100 lines of 3-4 tokens each plus framing; 900 leaves headroom so the
        # cap is not what ends the reply.  finish_reason is checked regardless.
        "max_tokens": 900,
    },
    "code": {
        "prompt": (
            "Write a Python function that merges two sorted lists of integers "
            "into one sorted list, without using sorted() or list.sort(). "
            "Include a docstring and type hints. Code only, no explanation."
        ),
        "max_tokens": 700,
    },
    "prose": {
        "prompt": (
            "Write a single paragraph of exactly 150 words describing a "
            "workshop bench at dawn. Prose only: no title, no preamble, no "
            "lists, no closing remark."
        ),
        "max_tokens": 700,
    },
}

# --------------------------------------------------------------------------
# dry-run fixtures: stub responses + real historical windows out of brain.log
# --------------------------------------------------------------------------

# Real windows measured on brain.log on 2026-09-11.  The "bad" one brackets
# the held/resumed turn at 06:31:12.592 -> 06:31:34.899 and its engine POSTs.
# The clean ones sit inside observed quiet gaps of 50 s or more.  If brain.log
# has rotated past these, the dry run reports UNKNOWN and says so -- it does
# not quietly report clean.
DRY_BAD_WINDOW = ("2026-09-11 06:31:05.000", "2026-09-11 06:31:18.000")
DRY_CLEAN_WINDOWS = [
    ("2026-09-11 06:21:40.000", "2026-09-11 06:21:53.000"),
    ("2026-09-11 06:26:10.000", "2026-09-11 06:26:23.000"),
    ("2026-09-11 06:29:00.000", "2026-09-11 06:29:13.000"),
    ("2026-09-11 06:32:40.000", "2026-09-11 06:32:53.000"),
    ("2026-09-11 06:35:10.000", "2026-09-11 06:35:23.000"),
    ("2026-09-11 06:36:30.000", "2026-09-11 06:36:43.000"),
    ("2026-09-11 06:39:00.000", "2026-09-11 06:39:13.000"),
    ("2026-09-11 06:41:10.000", "2026-09-11 06:41:23.000"),
    ("2026-09-11 06:43:00.000", "2026-09-11 06:43:13.000"),
]

# (stub kind, completion_tokens) per attempt, per workload.  Exercises:
# a contaminated retry, a cap-truncated retry, a missing-usage retry, and the
# happy path, so the aggregation runs over exactly three clean runs.
DRY_PLAN: dict[str, list[tuple[str, int]]] = {
    "count": [
        ("ok", 404),          # warm-up, discarded by design
        ("ok", 412),          # lands in the contaminated window
        ("truncated", 900),   # cap hit -> invalid, retried
        ("ok", 412),
        ("ok", 409),
        ("ok", 415),
    ],
    "code": [
        ("ok", 172),          # warm-up
        ("ok", 178),
        ("no_usage", 0),      # usage absent -> invalid, retried, never defaulted
        ("ok", 181),
        ("ok", 176),
    ],
    "prose": [
        ("ok", 199),          # warm-up
        ("ok", 205),
        ("ok", 203),
        ("ok", 208),
    ],
}

DRY_TTFT_MS = {"count": 268, "code": 291, "prose": 274}

LOG_FMT = "%Y-%m-%d %H:%M:%S,%f"


# --------------------------------------------------------------------------
# time helpers
# --------------------------------------------------------------------------

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso_ms(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_log_ts(s: str) -> datetime:
    """brain.log stamps are naive local time.  main() refuses to run unless the
    box is on UTC, so treating them as UTC is checked, not assumed.

    Accepts both the log's own "," millisecond separator and the "." used in
    the dry-run window table."""
    return datetime.strptime(s.replace(".", ","), LOG_FMT).replace(
        tzinfo=timezone.utc)


def stamp() -> str:
    return iso_ms(utcnow())


def say(msg: str) -> None:
    print(f"[{stamp()}] {msg}", flush=True)


# --------------------------------------------------------------------------
# brain.log scanning
# --------------------------------------------------------------------------

RE_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})")
RE_HELD_FIRST = re.compile(r"yield: ambient jobs held \(first token of ([^)]*)\)")
RE_HELD_ANY = re.compile(r"yield: ambient jobs held \(([^)]*)\)")
RE_RESUMED = re.compile(r"yield: ambient jobs resumed after ([0-9.]+)s \(([^)]*)\)")


class LogSnapshot:
    def __init__(self) -> None:
        self.first_ts: datetime | None = None
        self.last_ts: datetime | None = None
        self.lines = 0
        self.held_first: list[tuple[datetime, str, str]] = []   # ts, runid, raw
        self.spans: list[tuple[datetime, datetime | None, str, str]] = []  # open, close, open_reason, close_reason
        self.engine_hits: list[tuple[datetime, str]] = []       # ts, raw


class BrainLogReader:
    """Read-only.  Opens 'rb', seeks, reads.  Never writes, never truncates,
    never rotates, never touches git."""

    def __init__(self, path: str, netloc: str, tail_bytes: int) -> None:
        self.path = path
        self.netloc = netloc
        self.engine_needle = f"POST http://{netloc}/"
        size = os.path.getsize(path)
        self.start_offset = 0 if tail_bytes <= 0 else max(0, size - tail_bytes)
        self.size_at_start = size

    def last_ts_quick(self, probe: int = 65536) -> datetime | None:
        """Last timestamp in the file, read from the final `probe` bytes only.

        Used by the settle wait so polling does not reparse megabytes."""
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return None
        with open(self.path, "rb") as fh:
            fh.seek(max(0, size - probe))
            blob = fh.read().decode("utf-8", "replace")
        for line in reversed(blob.splitlines()):
            m = RE_TS.match(line)
            if m:
                return parse_log_ts(m.group(1))
        return None

    def scan(self) -> LogSnapshot:
        snap = LogSnapshot()
        open_span: tuple[datetime, str] | None = None
        with open(self.path, "rb") as fh:
            fh.seek(self.start_offset)
            if self.start_offset:
                fh.readline()  # discard the partial first line
            for raw in fh:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                m = RE_TS.match(line)
                if not m:
                    continue
                ts = parse_log_ts(m.group(1))
                snap.lines += 1
                if snap.first_ts is None:
                    snap.first_ts = ts
                snap.last_ts = ts
                mf = RE_HELD_FIRST.search(line)
                if mf:
                    snap.held_first.append((ts, mf.group(1), line))
                mh = RE_HELD_ANY.search(line)
                if mh:
                    if open_span is None:
                        open_span = (ts, mh.group(1))
                    continue
                mr = RE_RESUMED.search(line)
                if mr:
                    if open_span is not None:
                        snap.spans.append((open_span[0], ts, open_span[1], mr.group(2)))
                        open_span = None
                    continue
                if self.engine_needle in line and "HTTP Request" in line:
                    snap.engine_hits.append((ts, line))
        if open_span is not None:
            # a turn still in flight at the end of the scan: open-ended
            snap.spans.append((open_span[0], None, open_span[1], "(still open)"))
        return snap


def wait_for_log_past(reader: BrainLogReader, until: datetime, settle_max: float,
                      poll: float = 0.5) -> tuple[LogSnapshot, bool]:
    """Poll until brain.log carries a timestamped line at or after `until`.

    This is the guard against the emptiest of false negatives -- judging a
    window clean because nothing had been written yet, or because the log had
    stopped being written at all.  It cannot match itself: this process writes
    nothing to brain.log, and the condition is 'a line stamped later than the
    run ended', not 'any output', so it can neither fire on an empty file nor
    be satisfied by something we wrote.  Returns (snapshot, advanced).

    The poll uses the cheap tail probe, not a full parse, so waiting costs
    almost no CPU on a box whose GPU we are timing."""
    deadline = time.monotonic() + settle_max
    while True:
        last = reader.last_ts_quick()
        if last is not None and last >= until:
            return reader.scan(), True
        if time.monotonic() >= deadline:
            return reader.scan(), False
        time.sleep(poll)


def check_window(snap: LogSnapshot, start: datetime, end: datetime,
                 rule: str) -> dict:
    """Verdict for one run window.  Always carries the ROWS, never a bare count."""
    covered = (
        snap.first_ts is not None
        and snap.last_ts is not None
        and snap.first_ts <= start
        and snap.last_ts >= end
    )

    rows_a = [
        {"ts": iso_ms(ts), "run_id": rid, "line": raw}
        for ts, rid, raw in snap.held_first
        if start <= ts <= end
    ]
    rows_b = []
    for o, c, oreason, creason in snap.spans:
        c_eff = c if c is not None else datetime.max.replace(tzinfo=timezone.utc)
        if o <= end and c_eff >= start:
            rows_b.append({
                "held_ts": iso_ms(o),
                "resumed_ts": iso_ms(c) if c else None,
                "held_reason": oreason,
                "resumed_reason": creason,
                "span_s": None if c is None else round((c - o).total_seconds(), 3),
            })
    rows_c = [
        {"ts": iso_ms(ts), "line": raw}
        for ts, raw in snap.engine_hits
        if start <= ts <= end
    ]

    if not covered:
        verdict = "unknown"
    elif rows_a:
        verdict = "contaminated"
    elif rule == "strict" and (rows_b or rows_c):
        verdict = "contaminated"
    else:
        verdict = "clean"

    return {
        "rule": rule,
        "verdict": verdict,
        "window_covered_by_scan": covered,
        "scan_first_ts": iso_ms(snap.first_ts) if snap.first_ts else None,
        "scan_last_ts": iso_ms(snap.last_ts) if snap.last_ts else None,
        "scan_lines": snap.lines,
        "A_first_token_rows": rows_a,
        "B_turn_span_rows": rows_b,
        "C_engine_request_rows": rows_c,
    }


def print_contamination(c: dict, indent: str = "        ") -> None:
    """Print the rows.  A count is not evidence."""
    if not c["window_covered_by_scan"]:
        print(f"{indent}UNKNOWN: window is not inside the scanned log range "
              f"[{c['scan_first_ts']} .. {c['scan_last_ts']}] "
              f"({c['scan_lines']} timestamped lines scanned)", flush=True)
    for r in c["A_first_token_rows"]:
        print(f"{indent}A first-token  {r['ts']}  run_id={r['run_id']}", flush=True)
        print(f"{indent}   | {r['line']}", flush=True)
    for r in c["B_turn_span_rows"]:
        print(f"{indent}B turn-span    held {r['held_ts']} ({r['held_reason']}) "
              f"-> resumed {r['resumed_ts']} ({r['resumed_reason']}) "
              f"span={r['span_s']}s", flush=True)
    for r in c["C_engine_request_rows"]:
        print(f"{indent}C engine-req   {r['ts']}", flush=True)
        print(f"{indent}   | {r['line']}", flush=True)
    if (not c["A_first_token_rows"] and not c["B_turn_span_rows"]
            and not c["C_engine_request_rows"] and c["window_covered_by_scan"]):
        print(f"{indent}no A/B/C rows in the window "
              f"(scan covered {c['scan_first_ts']} .. {c['scan_last_ts']}, "
              f"{c['scan_lines']} lines)", flush=True)


# --------------------------------------------------------------------------
# engine I/O
# --------------------------------------------------------------------------

class DryRunNetworkBlocked(RuntimeError):
    pass


def build_body(model: str, prompt: str, max_tokens: int, stream: bool) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": max_tokens,
        # thinking OFF: with it on this engine returns content=None and bills
        # the reply to reasoning_tokens, which would be a silent wrong number.
        "chat_template_kwargs": {"enable_thinking": False},
        # Task 41 Part D arm 1 deviation from task 28's script.  The brain
        # sends every call a person waits on at priority 0; a bench probe on
        # the engine Ryan's robot talks to sends at 1, one step below an
        # interactive turn, as task 41's earlier probes did.
        #
        # Read before quoting it: the LIVE engine's argv carries NO
        # --scheduling-policy flag (checked 2026-09-18 03:12Z against
        # /proc/1730946/cmdline, 32 arguments, no scheduling-policy), so vLLM
        # is on the default fcfs policy and this field is ACCEPTED AND INERT.
        # It is sent because the brief asks for it and because it is the right
        # field if the policy is ever turned on -- not because it defers to
        # Ryan's turns today.  Nothing else in this file is changed.
        "priority": 1,
    }
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
    return body


def post_json(url: str, body: dict, timeout: float) -> tuple[int, dict]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode())


def get_json(url: str, timeout: float) -> tuple[int, dict]:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode())


def parse_completion(resp: dict) -> dict:
    """Pull what we need out of an OpenAI-shaped reply.

    Every field that is absent is NAMED in `missing_fields`.  Nothing is
    defaulted, substituted or guessed."""
    out: dict = {
        "missing_fields": [],
        "completion_tokens": None,
        "prompt_tokens": None,
        "total_tokens": None,
        "reasoning_tokens": None,
        "finish_reason": None,
        "content_chars": None,
        "content_sha256_12": None,
        "content_head": None,
        "content_is_none": None,
    }
    choices = resp.get("choices")
    if not isinstance(choices, list) or not choices:
        out["missing_fields"].append("choices[0]")
    else:
        ch = choices[0]
        if "finish_reason" not in ch:
            out["missing_fields"].append("choices[0].finish_reason")
        else:
            out["finish_reason"] = ch["finish_reason"]
        msg = ch.get("message")
        if not isinstance(msg, dict):
            out["missing_fields"].append("choices[0].message")
        elif "content" not in msg:
            out["missing_fields"].append("choices[0].message.content")
        else:
            content = msg["content"]
            out["content_is_none"] = content is None
            if isinstance(content, str):
                out["content_chars"] = len(content)
                out["content_sha256_12"] = hashlib.sha256(
                    content.encode()).hexdigest()[:12]
                out["content_head"] = content[:400]

    usage = resp.get("usage")
    if not isinstance(usage, dict):
        out["missing_fields"].append("usage")
    else:
        for key in ("completion_tokens", "prompt_tokens", "total_tokens"):
            if key not in usage:
                out["missing_fields"].append(f"usage.{key}")
            else:
                out[key] = usage[key]
        det = usage.get("completion_tokens_details")
        if isinstance(det, dict) and "reasoning_tokens" in det:
            out["reasoning_tokens"] = det["reasoning_tokens"]
    return out


def parse_sse(lines) -> dict:
    """Parse an OpenAI SSE stream.  Returns TTFT bookkeeping.

    Factored out so --dry-run can feed it stub chunks and exercise the same
    code the live pass uses.  `lines` yields (monotonic_offset_s, raw_line)."""
    out = {
        "ttft_s": None,
        "first_content_chunk_index": None,
        "chunks": 0,
        "content_chars": 0,
        "finish_reason": None,
        "completion_tokens": None,
        "prompt_tokens": None,
        "usage_present": False,
        "last_chunk_offset_s": None,
        "decode_error_lines": 0,
    }
    idx = 0
    for offset, raw in lines:
        line = raw.strip()
        if not line or not line.startswith("data:"):
            continue
        payload = line[len("data:"):].strip()
        if payload == "[DONE]":
            break
        try:
            obj = json.loads(payload)
        except json.JSONDecodeError:
            out["decode_error_lines"] += 1
            continue
        out["chunks"] += 1
        out["last_chunk_offset_s"] = offset
        usage = obj.get("usage")
        if isinstance(usage, dict):
            out["usage_present"] = True
            out["completion_tokens"] = usage.get("completion_tokens")
            out["prompt_tokens"] = usage.get("prompt_tokens")
        for ch in obj.get("choices") or []:
            if ch.get("finish_reason"):
                out["finish_reason"] = ch["finish_reason"]
            delta = ch.get("delta") or {}
            piece = delta.get("content")
            if isinstance(piece, str) and piece != "":
                out["content_chars"] += len(piece)
                if out["ttft_s"] is None:
                    out["ttft_s"] = offset
                    out["first_content_chunk_index"] = idx
        idx += 1
    return out


def stream_lines(url: str, body: dict, timeout: float):
    t0 = time.monotonic()
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json",
                                          "Accept": "text/event-stream"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            yield time.monotonic() - t0, raw.decode("utf-8", "replace")


# --------------------------------------------------------------------------
# stubs for --dry-run
# --------------------------------------------------------------------------

def stub_response(kind: str, workload: str, tokens: int, max_tokens: int) -> dict:
    text = {
        "count": "1\n2\n3\n",
        "code": "def merge(a: list[int], b: list[int]) -> list[int]:\n    \"\"\"...\"\"\"\n",
        "prose": "The bench wakes grey before the window does, ",
    }[workload] + f"[stub body, {tokens} completion tokens]"
    if kind == "truncated":
        finish = "length"
    else:
        finish = "stop"
    resp: dict = {
        "id": f"chatcmpl-stub-{workload}",
        "object": "chat.completion",
        "model": "qwen3.8-flash-next",
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": text},
            "finish_reason": finish,
        }],
        "usage": {
            "prompt_tokens": 24,
            "completion_tokens": tokens,
            "total_tokens": 24 + tokens,
            "completion_tokens_details": {"reasoning_tokens": 0},
        },
    }
    if kind == "no_usage":
        del resp["usage"]
    return resp


def stub_sse(workload: str, ttft_ms: int):
    yield 0.004, 'data: {"choices":[{"delta":{"role":"assistant"},"index":0}]}\n'
    yield ttft_ms / 1000.0, 'data: {"choices":[{"delta":{"content":"1"},"index":0}]}\n'
    yield ttft_ms / 1000.0 + 0.031, 'data: {"choices":[{"delta":{"content":"\\n2"},"index":0}]}\n'
    yield ttft_ms / 1000.0 + 4.200, 'data: {"choices":[{"delta":{},"index":0,"finish_reason":"stop"}]}\n'
    yield ttft_ms / 1000.0 + 4.205, 'data: {"choices":[],"usage":{"prompt_tokens":24,"completion_tokens":131,"total_tokens":155}}\n'
    yield ttft_ms / 1000.0 + 4.206, "data: [DONE]\n"


# --------------------------------------------------------------------------
# one attempt
# --------------------------------------------------------------------------

def do_attempt(args, reader, workload: str, wl: dict, attempt: int,
               warmup: bool, dry_ctx: dict | None) -> dict:
    url = args.base_url.rstrip("/") + "/v1/chat/completions"
    body = build_body(args.model, wl["prompt"], wl["max_tokens"], stream=False)

    rec: dict = {
        "arm": args.arm,
        "arm_source": args.arm_source,
        "workload": workload,
        "attempt": attempt,
        "warmup": warmup,
        "stream": False,
        "dry_run": bool(dry_ctx),
        "model": args.model,
        "base_url": args.base_url,
        "temperature": 0,
        "max_tokens": wl["max_tokens"],
        "prompt": wl["prompt"],
        "enable_thinking": False,
    }

    if dry_ctx is not None:
        kind, tokens = dry_ctx["stub"]
        start = parse_log_ts(dry_ctx["window"][0])
        end = parse_log_ts(dry_ctx["window"][1])
        wall = (end - start).total_seconds()
        resp = stub_response(kind, workload, tokens, wl["max_tokens"])
        status = 200
        err = None
    else:
        start = utcnow()
        t0 = time.monotonic()
        try:
            status, resp = post_json(url, body, args.timeout)
            err = None
        except urllib.error.HTTPError as e:
            status, resp, err = e.code, {}, f"HTTPError {e.code}: {e.reason}"
        except Exception as e:  # noqa: BLE001 -- record and carry on
            status, resp, err = None, {}, f"{type(e).__name__}: {e}"
        wall = time.monotonic() - t0
        end = start + timedelta(seconds=wall)

    rec["utc_start"] = iso_ms(start)
    rec["utc_end"] = iso_ms(end)
    rec["wall_s"] = round(wall, 4)
    rec["http_status"] = status
    rec["error"] = err

    parsed = parse_completion(resp)
    rec.update(parsed)

    invalid: list[str] = []
    if err:
        invalid.append("request_error")
    if parsed["missing_fields"]:
        invalid.append("missing_fields")
    if parsed["content_is_none"] is True:
        invalid.append("content_is_none_thinking_leak")
    if parsed["reasoning_tokens"]:
        invalid.append("reasoning_tokens_nonzero_thinking_leak")
    if parsed["finish_reason"] == "length":
        invalid.append("truncated_by_max_tokens")
    rec["truncated"] = parsed["finish_reason"] == "length"

    ct = parsed["completion_tokens"]
    if isinstance(ct, int) and wall > 0 and not invalid:
        rec["tokens_per_sec"] = round(ct / wall, 4)
    else:
        rec["tokens_per_sec"] = None

    # contamination
    if dry_ctx is not None:
        snap = reader.scan()
        advanced = True
    else:
        snap, advanced = wait_for_log_past(reader, end, args.settle_max)
    cont = check_window(snap, start, end, args.contamination_rule)
    if not advanced:
        cont["verdict"] = "unknown"
        cont["log_advanced_past_window"] = False
    else:
        cont["log_advanced_past_window"] = True
    rec["contamination"] = cont
    rec["clean"] = cont["verdict"] == "clean"
    if cont["verdict"] != "clean":
        invalid.append(f"log_verdict_{cont['verdict']}")

    rec["invalid_reasons"] = invalid
    rec["valid"] = not invalid
    rec["kept"] = bool(rec["valid"] and rec["clean"] and not warmup)
    rec["discarded"] = not rec["kept"]
    return rec


def do_ttft(args, reader, workload: str, wl: dict, dry: bool) -> dict:
    url = args.base_url.rstrip("/") + "/v1/chat/completions"
    body = build_body(args.model, wl["prompt"], wl["max_tokens"], stream=True)
    rec: dict = {
        "arm": args.arm, "workload": workload, "stream": True,
        "dry_run": dry, "note": "TTFT ONLY -- tokens/sec is never taken from this pass",
    }
    if dry:
        start = parse_log_ts(DRY_CLEAN_WINDOWS[-1][0])
        end = parse_log_ts(DRY_CLEAN_WINDOWS[-1][1])
        parsed = parse_sse(stub_sse(workload, DRY_TTFT_MS[workload]))
        wall = (end - start).total_seconds()
        err = None
    else:
        start = utcnow()
        t0 = time.monotonic()
        try:
            parsed = parse_sse(stream_lines(url, body, args.timeout))
            err = None
        except Exception as e:  # noqa: BLE001
            parsed, err = {"ttft_s": None}, f"{type(e).__name__}: {e}"
        wall = time.monotonic() - t0
        end = start + timedelta(seconds=wall)

    rec.update(parsed)
    rec["utc_start"] = iso_ms(start)
    rec["utc_end"] = iso_ms(end)
    rec["wall_s"] = round(wall, 4)
    rec["error"] = err
    if not parsed.get("usage_present"):
        rec["usage_note"] = ("usage absent from the stream: stream_options."
                             "include_usage produced no usage chunk -- reported, "
                             "not defaulted")
    if dry:
        snap = reader.scan()
        advanced = True
    else:
        snap, advanced = wait_for_log_past(reader, end, args.settle_max)
    cont = check_window(snap, start, end, args.contamination_rule)
    cont["log_advanced_past_window"] = advanced
    if not advanced:
        cont["verdict"] = "unknown"
    rec["contamination"] = cont
    rec["clean"] = cont["verdict"] == "clean"
    return rec


# --------------------------------------------------------------------------
# aggregation and output
# --------------------------------------------------------------------------

STATS_NOTE = ("statistics are computed over CLEAN runs only "
              "(clean = no contamination rows in the run's window, "
              "and the run is valid: no missing fields, no thinking leak, "
              "finish_reason != \"length\"); "
              "discarded runs are recorded in full and never averaged")


def aggregate(workload: str, runs: list[dict]) -> dict:
    kept = [r for r in runs if r["kept"]]
    tps = [r["tokens_per_sec"] for r in kept if r["tokens_per_sec"] is not None]
    agg = {
        "workload": workload,
        "statistics_note": STATS_NOTE,
        "attempts_total": sum(1 for r in runs if not r["warmup"]),
        "warmups": sum(1 for r in runs if r["warmup"]),
        "clean_kept": len(kept),
        "discarded_total": sum(1 for r in runs if r["discarded"] and not r["warmup"]),
        "discarded_contaminated": sum(
            1 for r in runs if not r["warmup"] and not r["clean"]),
        "discarded_truncated": sum(
            1 for r in runs if not r["warmup"] and r.get("truncated")),
        "discarded_missing_fields": sum(
            1 for r in runs if not r["warmup"] and r.get("missing_fields")),
        "kept_tokens_per_sec": tps,
        "kept_completion_tokens": [r["completion_tokens"] for r in kept],
        "kept_prompt_tokens": [r["prompt_tokens"] for r in kept],
        "kept_wall_s": [r["wall_s"] for r in kept],
        "kept_finish_reasons": [r["finish_reason"] for r in kept],
        "kept_run_windows": [[r["utc_start"], r["utc_end"]] for r in kept],
    }
    if tps:
        agg["tps_p50"] = round(statistics.median(tps), 3)
        agg["tps_min"] = round(min(tps), 3)
        agg["tps_max"] = round(max(tps), 3)
        agg["tps_mean"] = round(statistics.fmean(tps), 3)
    else:
        agg["tps_p50"] = agg["tps_min"] = agg["tps_max"] = agg["tps_mean"] = None
    return agg


def write_markdown(path: str, args, aggs: list[dict], ttfts: list[dict],
                   meta: dict) -> None:
    L = []
    L.append(f"# Task 28 Part C.3 -- standalone decode, arm `{args.arm}`")
    L.append("")
    L.append(f"- generated: {meta['generated_utc']}")
    L.append(f"- engine: `{args.base_url}` model `{args.model}`, temperature 0, "
             f"thinking OFF (`chat_template_kwargs.enable_thinking=false`)")
    L.append(f"- arm asserted by the operator: `{args.arm}` -- source: {args.arm_source}")
    L.append(f"- **what this measures: single stream with an idle brain resident, "
             f"NOT a bare engine.** The brain (live, serving) shares this engine; "
             f"runs that overlapped its traffic are discarded, but its warm prefix "
             f"cache and KV pool remain.")
    L.append(f"- warm-up: one discarded run per workload before the measured runs "
             f"(the brief's \"warm\"); warm-ups are recorded and never averaged")
    L.append(f"- single stream, strictly sequential; never concurrent")
    L.append(f"- tokens/sec = `usage.completion_tokens` / total wall of a "
             f"NON-streaming call")
    L.append(f"- contamination rule: `{args.contamination_rule}` "
             f"({meta['rule_description']})")
    L.append(f"- {STATS_NOTE}")
    L.append("")
    L.append("| workload | clean runs | tok/s p50 | tok/s min | tok/s max | "
             "completion tokens (clean) | discarded | truncated | attempts |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for a in aggs:
        L.append("| {w} | {n} | {p50} | {mn} | {mx} | {ct} | {d} | {t} | {at} |".format(
            w=a["workload"], n=a["clean_kept"],
            p50=a["tps_p50"], mn=a["tps_min"], mx=a["tps_max"],
            ct=", ".join(str(x) for x in a["kept_completion_tokens"]) or "-",
            d=a["discarded_total"], t=a["discarded_truncated"],
            at=a["attempts_total"]))
    L.append("")
    if ttfts:
        L.append("## streaming pass -- time to first token only")
        L.append("")
        L.append("TTFT is measured on a separate streaming call. It is never "
                 "derived from the non-streaming runs, and tokens/sec is never "
                 "taken from these.")
        L.append("")
        L.append("| workload | TTFT s | chunks | stream finish_reason | usage in stream | clean |")
        L.append("|---|---|---|---|---|---|")
        for t in ttfts:
            L.append("| {w} | {ttft} | {c} | {f} | {u} | {cl} |".format(
                w=t["workload"],
                ttft="missing" if t.get("ttft_s") is None else round(t["ttft_s"], 3),
                c=t.get("chunks"), f=t.get("finish_reason"),
                u="yes" if t.get("usage_present") else "NO (reported, not defaulted)",
                cl=t.get("clean")))
        L.append("")
    L.append("## discarded runs")
    L.append("")
    L.append("| workload | attempt | reason(s) | window | contamination rows |")
    L.append("|---|---|---|---|---|")
    any_d = False
    for a in aggs:
        for r in meta["runs_by_workload"][a["workload"]]:
            if r["kept"] or r["warmup"]:
                continue
            any_d = True
            c = r["contamination"]
            rows = (f"A={len(c['A_first_token_rows'])} "
                    f"B={len(c['B_turn_span_rows'])} "
                    f"C={len(c['C_engine_request_rows'])} "
                    f"(rows in the JSON)")
            L.append(f"| {r['workload']} | {r['attempt']} | "
                     f"{', '.join(r['invalid_reasons']) or '-'} | "
                     f"{r['utc_start']} .. {r['utc_end']} | {rows} |")
    if not any_d:
        L.append("| - | - | none | - | - |")
    L.append("")
    L.append("Full contamination rows, with run ids and timestamps, are in the "
             "per-run JSON files -- a count is not the evidence, the rows are.")
    L.append("")
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(
        description="Task 28 C.3 standalone decode benchmark (MTP-off arm).")
    p.add_argument("--base-url", default="http://127.0.0.1:18300")
    p.add_argument("--model", default="qwen3.8-flash-next")
    p.add_argument("--arm", default="mtp-off",
                   help="label recorded with every result; the launch decides "
                        "the truth, this only records the claim")
    p.add_argument("--arm-source",
                   default="bench/28/gx10-1/C1-serve.log: "
                           "'qwen38-flash starting on :18300 ... mtp=0'",
                   help="where the arm label comes from (section 9's rule)")
    p.add_argument("--out-dir", default=here)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--max-attempts", type=int, default=8)
    p.add_argument("--max-tokens", type=int, default=None,
                   help="override the per-workload cap (default: count 900, "
                        "code 700, prose 700)")
    p.add_argument("--timeout", type=float, default=600.0)
    p.add_argument("--cooldown", type=float, default=3.0,
                   help="seconds between attempts")
    p.add_argument("--settle-max", type=float, default=30.0,
                   help="max seconds to wait for brain.log to advance past a "
                        "run's end before the verdict is UNKNOWN")
    p.add_argument("--brain-log",
                   default="/home/ryan/.local/state/hexapod/log/brain.log")
    p.add_argument("--log-tail-bytes", type=int, default=8 << 20,
                   help="bytes of brain.log tail to scan (0 = whole file)")
    p.add_argument("--contamination-rule", choices=["strict", "brief"],
                   default="strict")
    p.add_argument("--ttft", dest="ttft", action="store_true", default=True)
    p.add_argument("--no-ttft", dest="ttft", action="store_false")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    if args.max_tokens:
        for wl in WORKLOADS.values():
            wl["max_tokens"] = args.max_tokens

    rule_desc = ("A first-token lines OR B overlapping turn spans OR "
                 "C brain requests to the engine, all inside the window"
                 if args.contamination_rule == "strict"
                 else "A first-token lines inside the window only -- the "
                      "brief's literal wording, weaker than strict")

    print("=" * 78)
    print("Task 28 Part C.3 -- standalone decode benchmark")
    print("=" * 78)
    say(f"mode           : {'DRY RUN (no request is sent to the engine)' if args.dry_run else 'LIVE'}")
    say(f"arm            : {args.arm}   source: {args.arm_source}")
    say(f"engine         : {args.base_url}  model={args.model}  temperature=0")
    say(f"thinking       : OFF via chat_template_kwargs.enable_thinking=false")
    say(f"workloads      : {', '.join(WORKLOADS)} "
        f"(max_tokens {', '.join(str(w['max_tokens']) for w in WORKLOADS.values())})")
    say(f"plan           : 1 discarded warm-up + {args.runs} CLEAN runs per "
        f"workload, single stream, strictly sequential, max "
        f"{args.max_attempts} attempts each")
    say(f"contamination  : rule={args.contamination_rule} -- {rule_desc}")
    say(f"brain.log      : {args.brain_log} (READ ONLY)")
    say(f"measures       : single stream with an IDLE BRAIN RESIDENT, not a "
        f"bare engine -- the brain is live and may not be stopped")

    # timezone guard: brain.log stamps are naive; we read them as UTC.
    off = datetime.now().astimezone().utcoffset()
    if off != timedelta(0):
        say(f"ABORT: box local time is UTC{off}, but brain.log stamps are naive "
            f"local time and this script reads them as UTC. Fix the assumption "
            f"before trusting any window.")
        return 2
    say(f"tz check       : local == UTC, so brain.log's naive stamps are UTC")

    if not os.path.exists(args.brain_log):
        say(f"ABORT: brain.log not found at {args.brain_log}")
        return 2

    tail = args.log_tail_bytes
    if args.dry_run:
        tail = 0  # whole file, so the historical dry-run windows are covered
    reader = BrainLogReader(
        args.brain_log,
        urllib.parse.urlparse(args.base_url).netloc,
        tail)
    say(f"log scan range : from byte {reader.start_offset} of "
        f"{reader.size_at_start} ({'whole file' if tail == 0 else f'{tail} byte tail'})")
    snap0 = reader.scan()
    say(f"log baseline   : {snap0.lines} timestamped lines, "
        f"{iso_ms(snap0.first_ts) if snap0.first_ts else 'none'} .. "
        f"{iso_ms(snap0.last_ts) if snap0.last_ts else 'none'}; "
        f"{len(snap0.held_first)} first-token lines, {len(snap0.spans)} turn "
        f"spans, {len(snap0.engine_hits)} engine requests in range")
    if snap0.lines == 0:
        say("ABORT: no timestamped lines in the scanned range -- the "
            "contamination check would pass on emptiness, which is not evidence")
        return 2

    if not args.dry_run:
        try:
            st, models = get_json(args.base_url.rstrip("/") + "/v1/models", 30)
            ids = [m.get("id") for m in (models.get("data") or [])]
            say(f"preflight      : /v1/models -> {st} {ids}")
            if args.model not in ids:
                say(f"ABORT: model {args.model!r} is not served here; got {ids}")
                return 2
        except Exception as e:  # noqa: BLE001
            say(f"ABORT: preflight /v1/models failed: {type(e).__name__}: {e}")
            return 2

    os.makedirs(args.out_dir, exist_ok=True)
    runs_dir = os.path.join(args.out_dir, f"runs-{args.arm}")
    os.makedirs(runs_dir, exist_ok=True)

    runs_by_workload: dict[str, list[dict]] = {}
    aggs: list[dict] = []
    ttfts: list[dict] = []
    short = []

    for workload, wl in WORKLOADS.items():
        print("-" * 78)
        say(f"workload {workload}: prompt = {wl['prompt'][:70]!r}"
            f"{'...' if len(wl['prompt']) > 70 else ''}  max_tokens={wl['max_tokens']}")
        records: list[dict] = []
        plan = list(DRY_PLAN[workload]) if args.dry_run else []
        dry_i = 0

        # warm-up: one discarded run, per the brief's "warm"
        dry_ctx = None
        if args.dry_run:
            dry_ctx = {"stub": plan[dry_i],
                       "window": DRY_CLEAN_WINDOWS[dry_i % len(DRY_CLEAN_WINDOWS)]}
            dry_i += 1
        say(f"{workload}: WARM-UP run (discarded by design, the brief says "
            f"\"warm\") ...")
        rec = do_attempt(args, reader, workload, wl, attempt=0, warmup=True,
                         dry_ctx=dry_ctx)
        records.append(rec)
        say(f"{workload}: warm-up done -- {rec['completion_tokens']} tok in "
            f"{rec['wall_s']} s, finish={rec['finish_reason']}, "
            f"verdict={rec['contamination']['verdict']} -- DISCARDED (warm-up)")

        kept = 0
        attempt = 0
        while kept < args.runs and attempt < args.max_attempts:
            attempt += 1
            if args.cooldown and not args.dry_run:
                time.sleep(args.cooldown)
            dry_ctx = None
            if args.dry_run:
                stub = plan[dry_i] if dry_i < len(plan) else ("ok", 100)
                # the contaminated window is used for count's first attempt
                if workload == "count" and attempt == 1:
                    win = DRY_BAD_WINDOW
                else:
                    win = DRY_CLEAN_WINDOWS[(dry_i + 2) % len(DRY_CLEAN_WINDOWS)]
                dry_ctx = {"stub": stub, "window": win}
                dry_i += 1
            say(f"{workload}: attempt {attempt}/{args.max_attempts} "
                f"(clean so far {kept}/{args.runs}) -- sending ...")
            rec = do_attempt(args, reader, workload, wl, attempt=attempt,
                             warmup=False, dry_ctx=dry_ctx)
            records.append(rec)
            v = rec["contamination"]["verdict"]
            tag = "CLEAN" if rec["kept"] else f"DISCARDED ({', '.join(rec['invalid_reasons'])})"
            say(f"{workload}: attempt {attempt} window "
                f"{rec['utc_start']} .. {rec['utc_end']}  "
                f"tok={rec['completion_tokens']} prompt={rec['prompt_tokens']} "
                f"wall={rec['wall_s']}s tok/s={rec['tokens_per_sec']} "
                f"finish={rec['finish_reason']} -> {tag}")
            print_contamination(rec["contamination"])
            if rec["missing_fields"]:
                say(f"{workload}: attempt {attempt} MISSING FIELDS (not "
                    f"defaulted): {rec['missing_fields']}")
            if rec["kept"]:
                kept += 1
            fn = os.path.join(runs_dir, f"{args.arm}-{workload}-a{attempt:02d}.json")
            with open(fn, "w") as fh:
                json.dump(rec, fh, indent=2)

        # the warm-up file
        with open(os.path.join(runs_dir, f"{args.arm}-{workload}-warmup.json"), "w") as fh:
            json.dump(records[0], fh, indent=2)

        if kept < args.runs:
            short.append((workload, kept))
            say(f"{workload}: CAP REACHED -- {kept} clean of {args.runs} wanted "
                f"after {attempt} attempts, "
                f"{sum(1 for r in records if r['discarded'] and not r['warmup'])} "
                f"discarded. Not padded, not substituted.")

        runs_by_workload[workload] = records
        aggs.append(aggregate(workload, records))

        if args.ttft:
            say(f"{workload}: streaming pass for TTFT only (tokens/sec is NOT "
                f"taken from it) ...")
            t = do_ttft(args, reader, workload, wl, dry=args.dry_run)
            ttfts.append(t)
            say(f"{workload}: TTFT = "
                f"{'MISSING (no content chunk seen)' if t.get('ttft_s') is None else str(round(t['ttft_s'], 3)) + ' s'}"
                f", chunks={t.get('chunks')}, usage_in_stream="
                f"{t.get('usage_present')}, verdict={t['contamination']['verdict']}")
            print_contamination(t["contamination"])
            with open(os.path.join(runs_dir, f"{args.arm}-{workload}-ttft.json"), "w") as fh:
                json.dump(t, fh, indent=2)

    meta = {
        "generated_utc": stamp(),
        "rule_description": rule_desc,
        "runs_by_workload": runs_by_workload,
    }
    summary = {
        "task": "28 Part C.3 standalone decode",
        "arm": args.arm,
        "arm_source": args.arm_source,
        "generated_utc": meta["generated_utc"],
        "dry_run": args.dry_run,
        "what_this_measures": (
            "single stream against the engine with an IDLE BRAIN RESIDENT, not "
            "a bare engine: the brain is live and serving and may not be "
            "stopped, so its warm prefix cache and KV pool are present; runs "
            "that overlapped brain traffic are detected and discarded"),
        "engine": {"base_url": args.base_url, "model": args.model,
                   "temperature": 0, "enable_thinking": False},
        "method": {
            "stream_for_tokens_per_sec": False,
            "tokens_per_sec": "usage.completion_tokens / total wall seconds",
            "warmup": "one discarded run per workload before the measured runs",
            "concurrency": "single stream, strictly sequential, never concurrent",
            "runs_wanted": args.runs,
            "max_attempts": args.max_attempts,
            "statistics_note": STATS_NOTE,
            "contamination_rule": args.contamination_rule,
            "contamination_rule_description": rule_desc,
            "brain_log": args.brain_log,
            "log_scan_start_byte": reader.start_offset,
            "log_liveness_guard": (
                "a window is judged only after brain.log carries a line at or "
                "after the window end; otherwise the verdict is UNKNOWN, never "
                "clean"),
        },
        "workloads": {k: {"prompt": v["prompt"], "max_tokens": v["max_tokens"]}
                      for k, v in WORKLOADS.items()},
        "aggregates": aggs,
        "ttft": ttfts,
        "runs": runs_by_workload,
    }
    sfn = os.path.join(args.out_dir, f"summary-{args.arm}.json")
    with open(sfn, "w") as fh:
        json.dump(summary, fh, indent=2)
    mfn = os.path.join(args.out_dir, f"summary-{args.arm}.md")
    write_markdown(mfn, args, aggs, ttfts, meta)

    print("=" * 78)
    say("SUMMARY")
    print(f"{'workload':10s} {'clean':>5s} {'p50':>9s} {'min':>9s} {'max':>9s} "
          f"{'disc':>5s} {'trunc':>5s}")
    for a in aggs:
        print(f"{a['workload']:10s} {a['clean_kept']:5d} "
              f"{str(a['tps_p50']):>9s} {str(a['tps_min']):>9s} "
              f"{str(a['tps_max']):>9s} {a['discarded_total']:5d} "
              f"{a['discarded_truncated']:5d}")
    print()
    say(STATS_NOTE)
    say("the figure is SINGLE STREAM WITH AN IDLE BRAIN RESIDENT, not a bare "
        "engine")
    say(f"wrote {sfn}")
    say(f"wrote {mfn}")
    say(f"wrote per-run JSON under {runs_dir}/")
    for fn in sorted(os.listdir(runs_dir)):
        print(f"    {os.path.join(runs_dir, fn)} "
              f"({os.path.getsize(os.path.join(runs_dir, fn))} bytes)")
    total = sum(os.path.getsize(os.path.join(runs_dir, f))
                for f in os.listdir(runs_dir)) + os.path.getsize(sfn) + os.path.getsize(mfn)
    say(f"total output {total} bytes ({total / 1048576:.3f} MiB) -- the 5 MB "
        f"bench/ limit is not approached")

    if args.dry_run:
        print()
        say("DRY RUN: no request was sent to the engine. The stub responses "
            "above exercised the response parsing (including a cap-truncated "
            "reply and one with usage absent), the contamination logic against "
            "REAL historical windows of brain.log, the retry loop and the "
            "aggregation. Numbers above are stub numbers and are not results.")

    if short:
        say("EXIT NON-ZERO: " + "; ".join(
            f"{w} collected {k}/{args.runs} clean" for w, k in short))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
