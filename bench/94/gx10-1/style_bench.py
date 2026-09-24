#!/usr/bin/env python3
"""TASK 94 Part B: the reply-style bench. Engine-direct, off Ryan's session.

Five arms x 36 invented prompts x two decodes, built through the brain's own
assembler against candidate prompt trees under /dev/shm. Nothing is
synthesised, no `turns` row is written, no session the Pi speaks is used, and
the repo's `prompts/` is never written.

THE THREE THINGS THAT KEEP IT OFF HIS VOICE
  1. the quiet gate, three clauses read in ONE call with the first request of
     each arm (CLAUDE.md): latest state per `run_id` non-terminal in the
     window = 0; no engine-side ERROR run since the engine's SERVE line;
     `/v1/models` 200.  A zero under a failed third clause is an outage.
  2. he-spoke detection, by STATE not by clock: the max `turns.id` on
     `session_id='reachy'` is read before the arm and before every request,
     and the arm is ABANDONED AND RERUN if it moves. Never read around.
  3. the engine's own `_count` deltas on every row (queue, prefill,
     inference); a row is kept only when each is exactly 1. The engine
     serves ~9 background requests a minute on this box, so a row without
     those detectors absorbs one silently.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import sys
import time
import types

REPO = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, REPO + "/brain/src")
sys.path.insert(0, REPO + "/bench/94/gx10-1")

import httpx  # noqa: E402

import markers  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
PID = 62488                       # the CHILD of the uv wrapper; the unit's MainPID is the wrapper
SAFE = {"BRAIN_PROMPTS_ROOT", "BRAIN_TIER_A_URL", "BRAIN_TIER_A_MODEL",
        "BRAIN_PREFIX_BLOCK", "BRAIN_HISTORY_LAYOUT", "BRAIN_HISTORY_MAX_BLOCKS",
        "BRAIN_HISTORY_ROBOT_LABEL", "BRAIN_MAX_TOKENS", "BRAIN_THINKING"}
ENV = {}
for _kv in open(f"/proc/{PID}/environ", "rb").read().split(b"\0"):
    if _kv:
        _k, _, _v = _kv.decode().partition("=")
        if _k in SAFE:            # ONE name at a time; a secret is never read here
            ENV[_k] = _v
URL = ENV["BRAIN_TIER_A_URL"].rstrip("/")
MODEL = ENV["BRAIN_TIER_A_MODEL"]
BLOCK = int(ENV["BRAIN_PREFIX_BLOCK"])
MAX_TOKENS = int(ENV["BRAIN_MAX_TOKENS"])
THINKING = ENV["BRAIN_THINKING"] not in ("0", "false", "False", "")

# The engine's own SERVE line: docker logs qwen38-flash -> "Application startup
# complete." at 09-23 01:53:05. Clause 2 is bounded by this, not by the window.
SERVE_LINE = "2026-09-23T01:53:05Z"

SID = "bench-style-94b"           # a session the Pi never speaks
SPEAKER = "ryan"                  # the bound name the live path renders; M8 scores it
# A fixed clock, so `## Now` is the same bytes in every arm. 3:30 PM local
# DELIBERATELY: the task 73 stamp lands at 1:08 AM, and a night clock is the
# enrolment replay's own scenario -- it manufactures exactly the clock talk,
# "go to bed" and "it's gone three" the live read found EXTINCT on his traffic.
STAMP = 1790289000.0             # 2026-09-24 15:30:00 America/Vancouver

SCR = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t94b")

# ---------------------------------------------------------------- the arms --
# The letters follow the task brief's amendment (D = the revised 4.2 block,
# E = the exemplars as their own arm), NOT the draft 5.2 table, whose C/D/E
# the amendment superseded. `sampling` is what goes on the wire at decode S.
CARD = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
        "presence_penalty": 1.5}
ARMS = {
    "A": ("A baseline (today's body)",        REPO + "/prompts",        {}),
    "B": ("B sampling only",                  REPO + "/prompts",        dict(CARD)),
    "D": ("D block (revised 4.2 + 4.4 edit)", "/dev/shm/t94-prompts/D", {}),
    "E": ("E block + exemplars",              "/dev/shm/t94-prompts/E", {}),
    "F": ("F everything (E + sampling)",      "/dev/shm/t94-prompts/E", dict(CARD)),
}

# ------------------------------------------------- the fixed synthetic tail --
# INVENTED. Nothing of Ryan's, nothing of the household's. The same bytes in
# every arm, so an arm difference is the intervention and not the context.
ROOM = """## Room model (live)

People:
- ryan (identity, seen 4s ago)

Objects:
- table (object)
- lamp (object)
- window (object)
(3 more not listed.)"""

SELF = """## Self (live)

Mood: content, energy moderate.
Stance: attentive.
Uptime: 6h 12m. All stages nominal."""

PRELUDE = ("\n\nSynthetic benchmark namespace: task-94-reply-style. "
           "This prefix is a bench reconstruction and is not a live session.\n")

# Twelve invented turns, six user/assistant pairs, rendered through the real
# SessionHistory so the model sees a region shaped like the live one.
HIST_TURNS = [
    ("is the window open?", "Not right now. Want it open?"),
    ("nah, it's cold", "Fair enough. I'll leave it."),
    ("what's on the table", "A lamp and a couple of books, from what I can see."),
    ("any of them mine", "I couldn't tell you. They've been there since this morning."),
    ("okay, thanks", "Anytime."),
    ("I'm going to make tea", "Good call. It's that kind of afternoon."),
]


def synthetic_rows() -> list[dict]:
    rows, rid = [], 0
    base = dt.datetime(2026, 9, 24, 9, 0, 0, tzinfo=dt.timezone.utc)
    for i, (u, a) in enumerate(HIST_TURNS):
        run = f"bench94-{i:02d}"
        for role, text in (("user", u), ("assistant", a)):
            rid += 1
            rows.append({"id": rid, "role": role, "run_id": run, "text": text,
                         "speaker": SPEAKER if role == "user" else None,
                         "ts": (base + dt.timedelta(seconds=30 * rid)).strftime(
                             "%Y-%m-%dT%H:%M:%S.000Z")})
    return rows


# ------------------------------------------------------------- the metrics --
COUNTERS = {"q_cnt": "vllm:request_queue_time_seconds_count",
            "p_cnt": "vllm:request_prefill_time_seconds_count",
            "i_cnt": "vllm:request_inference_time_seconds_count",
            "success": "vllm:request_success_total",
            "ptc": "vllm:prompt_tokens_cached_total",
            "running": "vllm:num_requests_running",
            "waiting": "vllm:num_requests_waiting"}


def metrics(cl: httpx.Client) -> dict:
    t = cl.get(URL + "/metrics", timeout=20.0).text
    by = {v: k for k, v in COUNTERS.items()}
    o: dict = {}
    for line in t.splitlines():
        if not line or line[0] == "#":
            continue
        head, _, val = line.rpartition(" ")
        nm = head.split("{", 1)[0]
        if nm in by:
            try:
                o[by[nm]] = o.get(by[nm], 0.0) + float(val)
            except ValueError:
                pass
    return o


def iso(offset_s: float = 0) -> str:
    return (dt.datetime.now(dt.timezone.utc)
            + dt.timedelta(seconds=offset_s)).strftime("%Y-%m-%dT%H:%M:%S")


# ----------------------------------------------------------------- the gate --
# `runs` holds one row per state TRANSITION, so clause 1 is the LATEST state per
# run_id, never a count of PENDING rows (task 71).
Q1 = ("SELECT r.run_id, r.state FROM runs r JOIN "
      "(SELECT run_id, MAX(id) mid FROM runs GROUP BY run_id) m ON r.id=m.mid "
      "WHERE r.run_id IN (SELECT run_id FROM runs WHERE ts>=?) "
      "AND r.state IN ('PENDING','STREAMING')")
Q1CTRL = ("SELECT r.run_id, r.state FROM runs r JOIN "
          "(SELECT run_id, MAX(id) mid FROM runs GROUP BY run_id) m ON r.id=m.mid "
          "WHERE r.run_id IN (SELECT run_id FROM runs WHERE ts>=?)")
Q2 = "SELECT run_id,ts,error FROM runs WHERE ts>=? AND state='ERROR' ORDER BY id"
Q2CTRL = "SELECT count(*) FROM runs WHERE state='ERROR'"
Q2SHUT = "SELECT count(*) FROM runs WHERE state='ERROR' AND error LIKE '%TierUnavailable%'"
NAIVE = "SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING')"
QMAXID = "SELECT COALESCE(MAX(id),0) FROM turns WHERE session_id='reachy'"


def engine_side(msg: str | None) -> bool:
    m = msg or ""
    if m.startswith(("AmbientAborted", "AmbientHeld")):
        return False              # the priority system working, not an engine fault
    return ("TierUnavailable" in m or "ConnectError" in m or "ConnectTimeout" in m
            or "ReadError" in m or bool(re.search(r"\b5\d\d\b", m)))


def gate(cl: httpx.Client, conn, *, verbose: bool = True) -> dict:
    win = iso(-900)               # no trailing Z: a `Z` bound drops its own boundary second
    inflight = conn.execute(Q1, (win,)).fetchall()
    errs = conn.execute(Q2, (SERVE_LINE,)).fetchall()
    eng = [e for e in errs if engine_side(e[2])]
    r = cl.get(URL + "/v1/models", timeout=20.0)
    models_ok = r.status_code == 200
    ctrl_all = conn.execute(Q1CTRL, ("2026-09-01",)).fetchall()
    g = {"at": iso(), "window_from": win,
         "clause1_inflight": [tuple(x) for x in inflight],
         "clause1_control_alltime_runs": len(ctrl_all),
         "clause1_wrong_shape_count": conn.execute(NAIVE).fetchone()[0],
         "clause2_error_rows_since_serve": len(errs),
         "clause2_engine_side": [(e[0], e[1], (e[2] or "")[:60]) for e in eng][:5],
         "clause2_control_alltime_errors": conn.execute(Q2CTRL).fetchone()[0],
         "clause2_control_rows_that_MUST_shut": conn.execute(Q2SHUT).fetchone()[0],
         "clause2_driver_on_a_shutting_row": engine_side("TierUnavailable: tier a dropped it"),
         "clause3_models_http": r.status_code,
         "reachy_max_turn_id": conn.execute(QMAXID).fetchone()[0]}
    g["open"] = (not inflight) and (not eng) and models_ok
    if verbose:
        print(f"  GATE {g['at']}  open={g['open']}")
        print(f"    c1 {Q1}\n       param='{win}' -> {len(inflight)} non-terminal {g['clause1_inflight']}")
        print(f"       control (must find rows): all-time latest-state runs = {g['clause1_control_alltime_runs']};"
              f"  the WRONG shape ({NAIVE}) = {g['clause1_wrong_shape_count']}")
        print(f"    c2 {Q2}\n       param='{SERVE_LINE}' -> {len(errs)} ERROR rows, {len(eng)} engine-side")
        print(f"       control: {g['clause2_control_alltime_errors']} ERROR all-time, "
              f"{g['clause2_control_rows_that_MUST_shut']} TierUnavailable rows exist; "
              f"the driver closes on one = {g['clause2_driver_on_a_shutting_row']}")
        print(f"    c3 GET /v1/models -> HTTP {g['clause3_models_http']}"
              + ("" if models_ok else "   <-- a zero above is an OUTAGE, not quiet"))
        print(f"    reachy max turns.id = {g['reachy_max_turn_id']}")
    return g


# ------------------------------------------------------------- the assembler --
def build_assembler(root: str):
    from brain.context.assembly import ContextAssembler
    from brain.context.history import SessionHistory

    asm = ContextAssembler(pathlib.Path(root), block=BLOCK, live=None,
                           clock=lambda: STAMP,
                           history_max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                           history_robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],
                           history_layout=ENV["BRAIN_HISTORY_LAYOUT"])
    asm.set_prelude(PRELUDE)
    region = SessionHistory(SID, block=BLOCK,
                            max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                            robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],
                            layout=ENV["BRAIN_HISTORY_LAYOUT"])
    n = region.append_rows(synthetic_rows())
    asm.histories[SID] = region
    asm.history = types.SimpleNamespace(refresh=lambda r: 0)   # no store is touched
    return asm, n


def tool_specs():
    from brain.app import Config as BrainConfig
    from brain.tools.families import register_core_families
    from brain.tools.registry import ToolRegistry

    class RoStore:
        path = DB

        def __init__(self):
            self.c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
            self.c.row_factory = sqlite3.Row

        def get(self, table, key):
            try:
                r = self.c.execute(f"select * from {table} where key=?", (key,)).fetchone()
            except Exception:
                return None
            return dict(r) if r else None

        def query(self, table, where=None, order=None, limit=None):
            return []

        def current_session_id(self):
            return None

    reg = ToolRegistry()
    register_core_families(reg, store=RoStore(), gateway=object(),
                           config=BrainConfig.from_env())
    return reg.specs()


def make_body(asm, specs, text: str, sampling: dict, seed: int | None):
    from brain.gateway.gateway import _body
    from brain.gateway.types import GatewayConfig, TurnRequest

    built = asm.build(text, recall="", room=ROOM, self_block=SELF,
                      speaker=SPEAKER, now=STAMP, session_id=SID, system_context="")
    req = TurnRequest(tier="a", priority=0, deadline_s=60.0, thinking=THINKING,
                      messages=built.messages, tools=specs, max_tokens=MAX_TOKENS,
                      seed=seed, **sampling)
    b = _body(GatewayConfig.default().a, req, stream=True)
    b["model"] = MODEL
    b["stream_options"] = {"include_usage": True}
    return b, built


# ------------------------------------------------------------------- send ----
def send(cl: httpx.Client, body: dict) -> dict:
    m0 = metrics(cl)
    text, calls, usage, fin, ttft = "", [], None, None, None
    t0 = time.monotonic()
    with cl.stream("POST", URL + "/v1/chat/completions", json=body, timeout=180.0) as r:
        if r.status_code != 200:
            return {"error": f"HTTP {r.status_code}", "body": r.read().decode()[:300]}
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            p = line[5:].strip()
            if not p or p == "[DONE]":
                continue
            o = json.loads(p)
            if o.get("usage"):
                usage = o["usage"]
            for ch in o.get("choices") or []:
                d = ch.get("delta") or {}
                if d.get("content"):
                    if ttft is None:
                        ttft = round((time.monotonic() - t0) * 1000, 1)
                    text += d["content"]
                for tc in d.get("tool_calls") or []:
                    i = tc.get("index", 0)
                    while len(calls) <= i:
                        calls.append({"name": "", "args": ""})
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        calls[i]["name"] += fn["name"]
                    if fn.get("arguments"):
                        calls[i]["args"] += fn["arguments"]
                    if ttft is None:
                        ttft = round((time.monotonic() - t0) * 1000, 1)
                if ch.get("finish_reason"):
                    fin = ch["finish_reason"]
    m1 = metrics(cl)
    d = {k: round(m1.get(k, 0) - m0.get(k, 0), 3) for k in
         ("q_cnt", "p_cnt", "i_cnt", "success", "ptc")}
    return {"ms": round((time.monotonic() - t0) * 1000, 1), "ttft_ms": ttft,
            "text": text, "calls": calls, "finish": fin, "usage": usage, "deltas": d,
            "clean": all(abs(d[k] - 1) < 1e-6 for k in ("q_cnt", "p_cnt", "i_cnt")),
            "running_before": m0.get("running", 0)}


def wait_idle(cl: httpx.Client, budget_s: float = 20.0, quiet_s: float = 1.2) -> float:
    """Hold by STATE, never by phase.

    The engine's own gauges are the state: nothing running, nothing waiting,
    and the completion counters unmoved for `quiet_s`. That last clause is what
    buys a free window -- it means a background request has just finished and
    the next one has not started. It is a STATE read, not a clock window: the
    periodic warm (`context/warm_loop.py:462`, tick 5 s, fire 120 s) and SEV's
    low-fire (`perception/sev.py:1866`, 25 s, cooldown 6 s) both run free on
    `time.monotonic()` and drift, so a phase dodge is wrong by the next day
    (CLAUDE.md). Nothing here is dropped or kept on the clock; the `_count`
    deltas still decide every row.
    """
    t0 = time.monotonic()
    last, since = None, time.monotonic()
    while time.monotonic() - t0 < budget_s:
        m = metrics(cl)
        key = (m.get("q_cnt", 0), m.get("i_cnt", 0))
        if key != last:
            last, since = key, time.monotonic()
        if (m.get("running", 0) == 0 and m.get("waiting", 0) == 0
                and time.monotonic() - since >= quiet_s):
            return round(time.monotonic() - t0, 2)
        time.sleep(0.25)
    return round(time.monotonic() - t0, 2)


# ------------------------------------------------------------------- main ----
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="A,B,D,E,F")
    ap.add_argument("--prompts", type=int, default=36)
    ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--out", default=str(SCR / "rows.json"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    prompts = json.load(open(SCR / "prompts36.json"))[:a.prompts]
    specs = tool_specs()
    print(f"tools offered: {len(specs or [])} -> {sorted(s['function']['name'] for s in specs or [])}")
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

    rows, gates, dropped_arms = [], [], []
    with httpx.Client() as cl:
        from brain.context import tier_a_counter
        counter = tier_a_counter(URL, MODEL, tools=specs, enable_thinking=THINKING)
        asms = {}
        for arm in a.arms.split(","):
            root = ARMS[arm][1]
            asm, nh = build_assembler(root)
            aligned = asm.align(counter)
            asms[arm] = asm
            print(f"arm {arm}: root={root} history_entries={nh} "
                  f"prefix tokens {aligned.tokens_before} -> {aligned.tokens_after} "
                  f"(+{aligned.tokens_after - aligned.tokens_before} padding)")
        if a.dry_run:
            arm = a.arms.split(",")[0]
            b, built = make_body(asms[arm], specs, prompts[0][2], ARMS[arm][2], 9400)
            print("\nDRY RUN body keys:", sorted(b.keys()))
            print("  model:", b["model"], " max_tokens:", b.get("max_tokens"),
                  " thinking:", b.get("chat_template_kwargs"),
                  " tools:", len(b.get("tools") or []))
            print("  sampling on the wire:", {k: v for k, v in b.items() if k in
                  ("temperature", "top_p", "top_k", "min_p", "presence_penalty", "seed")})
            print("  system chars:", len(b["messages"][0]["content"]),
                  " user message:", repr(b["messages"][1]["content"][-120:]))
            print("  system sha256:", hashlib.sha256(
                b["messages"][0]["content"].encode()).hexdigest()[:16])
            gate(cl, conn)
            return 0

        first = True
        for arm in a.arms.split(","):
            label, root, sampling = ARMS[arm]
            for rerun in range(3):
                print(f"\n=== {label}  (root {root})  attempt {rerun + 1} ===")
                g = gate(cl, conn)
                gates.append({"arm": arm, "rerun": rerun, "phase": "open", **g})
                if not g["open"]:
                    print("  GATE SHUT -- stopping.")
                    return 2
                start_id = g["reachy_max_turn_id"]
                armrows, aborted = [], None
                for pi, (pid_, shape, text) in enumerate(prompts):
                    for decode in ("T0", "S"):
                        seed = 94000 + pi
                        samp = dict(sampling)
                        if decode == "T0":
                            samp["temperature"] = 0.0
                        kept = False
                        for att in range(a.max_attempts):
                            now_id = conn.execute(QMAXID).fetchone()[0]
                            if now_id != start_id:
                                aborted = ("he spoke: reachy max turns.id "
                                           f"{start_id} -> {now_id}")
                                break
                            wait_idle(cl)
                            b, built = make_body(asms[arm], specs, text, samp, seed)
                            r = send(cl, b)
                            if r.get("error"):
                                print(f"  {pid_} {decode} ERROR {r['error']}")
                                time.sleep(2.0)
                                continue
                            r.update({"arm": arm, "prompt_id": pid_, "shape": shape,
                                      "decode": decode, "seed": seed, "attempt": att,
                                      "prefix_tokens": built.prefix_tokens,
                                      "tail_tokens": built.tail_tokens,
                                      "sampling_sent": {k: v for k, v in b.items() if k in
                                                        ("temperature", "top_p", "top_k",
                                                         "min_p", "presence_penalty", "seed")},
                                      "ts": iso()})
                            r["kept"] = r["clean"]
                            armrows.append(r)
                            if r["clean"]:
                                kept = True
                                break
                        if aborted:
                            break
                        if not kept:
                            print(f"  {pid_} {decode}: no clean row in {a.max_attempts}")
                    if aborted:
                        break
                    if pi % 6 == 5:
                        u = armrows[-1].get("usage") or {}
                        print(f"  .. {pid_} kept={sum(1 for x in armrows if x['kept'])}"
                              f"/{len(armrows)}  cached={(u.get('prompt_tokens_details') or {}).get('cached_tokens')}")
                if aborted:
                    print(f"  ARM {arm} ABANDONED: {aborted}  -- dropped, not annotated; rerunning")
                    dropped_arms.append({"arm": arm, "rerun": rerun, "reason": aborted,
                                         "rows_discarded": len(armrows)})
                    time.sleep(60)
                    continue
                gclose = gate(cl, conn, verbose=False)
                gates.append({"arm": arm, "rerun": rerun, "phase": "close", **gclose})
                if gclose["reachy_max_turn_id"] != start_id or not gclose["open"]:
                    print(f"  ARM {arm} ABANDONED at the closing gate -- rerunning")
                    dropped_arms.append({"arm": arm, "rerun": rerun,
                                         "reason": "closing gate moved",
                                         "rows_discarded": len(armrows)})
                    time.sleep(60)
                    continue
                rows.extend(armrows)
                k = sum(1 for x in armrows if x["kept"])
                print(f"--- arm {arm}: {k} clean of {len(armrows)} sent "
                      f"({len(armrows) - k} dropped as contaminated) ---")
                break
            first = False

    out = {"meta": {"model": MODEL, "url": URL, "block": BLOCK,
                    "max_tokens": MAX_TOKENS, "thinking": THINKING,
                    "serve_line": SERVE_LINE, "session_id": SID,
                    "arms": {k: {"label": v[0], "root": v[1], "sampling": v[2]}
                             for k, v in ARMS.items()},
                    "written": iso()},
           "gates": gates, "dropped_arms": dropped_arms, "rows": rows}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=0))
    print(f"\nwrote {a.out}  rows={len(rows)}  dropped_arms={len(dropped_arms)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
