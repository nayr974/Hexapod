#!/usr/bin/env python3
"""TASK 94 ROUND THREE: the reply-style bench, with the CONTROL INTERLEAVED.

Round two established that this engine is not reproducible between runs: arm
A, identical body, identical seeds, identical 16,000-token cached prefix,
ninety minutes apart, was 2 of 36 replies identical at decode S and 0 of 36 at
temperature 0, and the control's own marker rates drifted (REGISTER 0.81 ->
1.08, dash 0.44 -> 0.56, tool 4/4 -> 2/4).  That drift silently invalidated a
round-one conclusion.  So round three does not run the control as a block
before or after the candidates.  It interleaves FOUR INDEPENDENT DRAWS OF THE
CONTROL with the candidate arms inside one sequence, prompt by prompt, and the
three control-vs-control contrasts that fall out are the null band every
between-arm claim has to clear.  `prereg-r3.md` is the sealed rule; this file
only executes it.

THE SEQUENCE
  main        36 units.  A unit is one prompt at decode S.  Inside a unit the
              six slots A1 A2 A3 A4 D X3 are sent back to back in a rotated
              order, so no arm sits systematically first or last, and the slot
              POSITION is recorded on every row.  216 requests.
  tool        P07-P10 x 6 fresh seeds x 3 arms, decode S.  72 requests.  The
              tool and promise-without-a-call lines are unreadable at the n =
              4 they had in rounds one and two (4/4 against 2/4 is Fisher
              p = 0.21); at n = 24 the same contrast is p < 0.0001.
  p11         P11 x 24 fresh seeds x 4 arms including X2, round TWO's
              head-marker block, so head-against-mid-line is measured rather
              than asserted.  96 requests.
  drift       12 prompts re-sent for arm A at the END of the sequence with the
              unit's own seed, ~30 minutes after their first draw: the SLOW
              drift, which within-unit replicates cannot see.  12 requests.

THE FOUR THINGS THAT KEEP IT OFF HIS VOICE
  1. the quiet gate, FOUR clauses read in ONE call at the top of every unit
     (CLAUDE.md): latest state per `run_id` non-terminal in the window = 0; no
     engine-side ERROR run since the engine's SERVE line; `/v1/models` 200;
     STT and TTS ANSWERING (any status, not 200).  A zero under a failed
     clause is an outage, not quiet.
  2. he-spoke detection by STATE: the max `turns.id` on `session_id='reachy'`
     is read before every request, and the UNIT -- five or six rows, not a
     360-row arm -- is abandoned and rerun if it moves.  Interleaving makes
     the drop unit small, which is the other reason to do it.
  3. the engine's own `_count` deltas on every row; a row is kept only when
     queue, prefill and inference each moved by exactly 1.
  4. nothing is synthesised, no `turns` row is written, no session the Pi
     speaks is used, and the repo's `prompts/` is never written.

THE PRE-FLIGHT.  `main` refuses to send one request until the exemplar guard
passes on arm X3's block WITH the prompt tree as a C1t source and with the
`*(...)*` markup no longer stripped -- the two gaps round two found in its own
instrument after the fact.

`--plan` prints the whole sequence, the seeds, the rotation and the tree
hashes and TOUCHES NOTHING: no engine, no store, no network.  It is the mode
this file was authored under, because gx10-2 was down and no arm could run.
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

import exemplar_guard  # noqa: E402
import markers  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"


def brain_pid() -> int:
    """The pid that HOLDS THE STORE OPEN, never the wrapper.

    `brain.service` MainPID is the `uv run brain` wrapper (0 fds on
    hexapod.db); the brain is its child (3 fds).  Round two hard-coded 62488
    and the brain has restarted since, so a hard-coded pid is a reading about
    a process that no longer exists (CLAUDE.md: a knob's state is read from
    the RUNNING process).  Resolved here, printed at launch, and the failure
    is loud.
    """
    import subprocess
    mp = subprocess.run(["systemctl", "--user", "show", "brain.service",
                         "--property=MainPID", "--value"],
                        capture_output=True, text=True, check=True).stdout.strip()
    if not mp or mp == "0":
        raise SystemExit("brain.service has no MainPID; the brain is not running")
    kids = subprocess.run(["ps", "--ppid", mp, "-o", "pid="],
                          capture_output=True, text=True).stdout.split()
    for cand in kids + [mp]:
        try:
            n = sum(1 for f in pathlib.Path(f"/proc/{cand}/fd").iterdir()
                    if "hexapod.db" in str(f.resolve()))
        except Exception:                                   # noqa: BLE001
            continue
        if n:
            print(f"brain: unit MainPID {mp} (the uv wrapper), child {cand} "
                  f"holds the store on {n} fds -- reading the CHILD's environ")
            return int(cand)
    raise SystemExit(f"no child of {mp} holds {DB} open; refusing to guess")


# NAMED, one at a time.  `BRAIN_TIER_B_KEY`, `BRAIN_VOICE_STT_KEY`,
# `BRAIN_TOKEN`, `BRAIN_VOICE_TOKEN` and `CONSOLE_TOKEN` sit in this same
# environ and printed into a transcript on 2026-09-24 because a brief said
# "read the knob from /proc/PID/environ" with no filter (CLAUDE.md).  Nothing
# outside SAFE is read, and no value here is a secret.
SAFE = {"BRAIN_PROMPTS_ROOT", "BRAIN_TIER_A_URL", "BRAIN_TIER_A_MODEL",
        "BRAIN_PREFIX_BLOCK", "BRAIN_HISTORY_LAYOUT", "BRAIN_HISTORY_MAX_BLOCKS",
        "BRAIN_HISTORY_ROBOT_LABEL", "BRAIN_MAX_TOKENS", "BRAIN_THINKING"}
PID = 0
ENV: dict = {}
URL = MODEL = ""
BLOCK = MAX_TOKENS = 0
THINKING = False


def load_env() -> None:
    """Deferred, so `--plan` reads no process and no store.

    A plan printed offline is the only artefact this task could produce with
    the speech box down, and a module that reads the live brain at IMPORT time
    cannot produce it.
    """
    global PID, URL, MODEL, BLOCK, MAX_TOKENS, THINKING
    PID = brain_pid()
    for _kv in open(f"/proc/{PID}/environ", "rb").read().split(b"\0"):
        if _kv:
            _k, _, _v = _kv.decode().partition("=")
            if _k in SAFE:        # ONE name at a time; a secret is never read here
                ENV[_k] = _v
    URL = ENV["BRAIN_TIER_A_URL"].rstrip("/")
    MODEL = ENV["BRAIN_TIER_A_MODEL"]
    BLOCK = int(ENV["BRAIN_PREFIX_BLOCK"])
    MAX_TOKENS = int(ENV["BRAIN_MAX_TOKENS"])
    THINKING = ENV["BRAIN_THINKING"] not in ("0", "false", "False", "")
    root = ENV.get("BRAIN_PROMPTS_ROOT", "")
    if root and pathlib.Path(root).resolve() != pathlib.Path(REPO + "/prompts").resolve():
        raise SystemExit(f"the live BRAIN_PROMPTS_ROOT is {root}; arm A would not "
                         f"be the live body.  Refusing.")

# Clause 2 is bounded by the engine's own SERVE line, not by the window: a
# fixed window false-positives on every planned boot (CLAUDE.md).  Round two
# hard-coded 2026-09-23T01:53:05Z.  An engine that has restarted since makes a
# hard-coded line WRONG IN THE UNSAFE DIRECTION -- it reaches back past the
# boot and can only add errors -- so it is a required argument here and the
# command that produces it is printed on the refusal.
SERVE_LINE = ""
SERVE_HOWTO = ("docker logs qwen38-flash 2>&1 | grep -n 'Application startup complete' "
               "| tail -1   # then --serve-line <ISO, no trailing Z>")

# ---------------------------------------------------------------- clause 4 --
# ADDED 2026-09-24 17:4xZ, after the gate as first written read OPEN through a
# 104-minute outage of the speech box. A dead STT means Ryan's words never
# reach the brain, so NO `runs` row is ever created to fail: clause 1 reads
# zero because he cannot speak, clause 2 reads zero because there is nothing to
# error, and clause 3 is Tier A, which was healthy the whole time. The three
# clauses cannot see this failure at all -- they are blind, not wrong.
#
# THE TRAP IN THE FIX, and it is the mirror of the fault: the clause is
# "ANSWERS", never "returns 200". Tier B answers **401** (it wants a key) and
# STT answers **404** (the root is not a route), and both are healthy; a naive
# `== 200` would call two of the three dead and read health as an outage. The
# failure is a CONNECT ERROR or a TIMEOUT -- during the outage all three read
# HTTP 000 at six seconds.
#
# Hosts come from the brain's own named knobs; the VALUES are never printed
# (a service URL can carry userinfo or a key), only scheme://host:port.
SPEECH_PROBES = {
    "tts": "http://192.168.200.2:8013/health",   # BRAIN_VOICE_TTS_URL
    "stt": "http://192.168.200.2:18801/",        # BRAIN_VOICE_STT_URL (ws://; GET the root)
}
# Recorded but NOT part of the verdict: Tier B is the gist's engine and is not
# on the voice-turn path. Ryan can hear and be heard without it.
SPEECH_INFO = {"tier_b": "http://192.168.200.2:8004/v1/models"}
# The driver that MUST close the clause, on THIS box so gx10-2 is not touched:
SPEECH_MUSTFAIL = "http://127.0.0.1:1/"


def probe(cl: httpx.Client, url: str, timeout: float = 4.0) -> dict:
    """An ANSWER of any status is alive; a connect error or a timeout is not."""
    t0 = time.monotonic()
    try:
        r = cl.get(url, timeout=timeout)
        return {"answered": True, "http": r.status_code,
                "ms": round((time.monotonic() - t0) * 1000, 1)}
    except Exception as e:  # noqa: BLE001
        return {"answered": False, "http": None, "err": type(e).__name__,
                "ms": round((time.monotonic() - t0) * 1000, 1)}

SID = "bench-style-94b"           # a session the Pi never speaks
SPEAKER = "ryan"                  # the bound name the live path renders; M8 scores it
# A fixed clock, so `## Now` is the same bytes in every arm. 3:30 PM local
# DELIBERATELY: the task 73 stamp lands at 1:08 AM, and a night clock is the
# enrolment replay's own scenario -- it manufactures exactly the clock talk,
# "go to bed" and "it's gone three" the live read found EXTINCT on his traffic.
STAMP = 1790289000.0             # 2026-09-24 15:30:00 America/Vancouver

HERE = pathlib.Path(REPO + "/bench/94/gx10-1")
SCR = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57"
                   "/scratchpad/t94r3")
PROMPTS = HERE / "prompts36.json"
EXEMPLARS_X3 = HERE / "exemplars-X3.md"          # round three: marker mid-line
EXEMPLARS_X2 = HERE / "exemplars-X.md"           # round two: marker at the head
TREEROOT = pathlib.Path("/dev/shm/t94-prompts-r3")


# ---------------------------------------------------------- the prompt trees --
# Round two's trees were hand-built under /dev/shm and /dev/shm does not
# survive a reboot, so the arm that ran could not be rebuilt from the repo.
# Round three BUILDS them, from `prompts/` at HEAD plus two recorded line
# substitutions, and asserts the result byte for byte: the D and X2 trees must
# come out at round two's own sha256s or the run refuses to start.  That is
# also the check that HEAD's AGENTS.md has not moved under the bench.
def build_trees() -> dict:
    spec = json.loads((HERE / "block-D.json").read_text())
    head = (pathlib.Path(REPO) / "prompts" / "AGENTS.md").read_text()
    got = hashlib.sha256(head.encode()).hexdigest()
    if got != spec["head_sha256"]:
        raise SystemExit(
            f"prompts/AGENTS.md is {got[:16]}, block-D.json was written against "
            f"{spec['head_sha256'][:16]}.  HEAD moved; re-derive the substitutions "
            f"before running, do not patch around it.")
    d = head
    for sub in spec["subs"]:
        if d.count(sub["old"]) != 1:
            raise SystemExit("a recorded substitution no longer matches exactly once")
        d = d.replace(sub["old"], sub["new"])
    anchor = spec["anchor_line"]
    trees = {
        "D":  d,
        "X3": d.replace(anchor, anchor + "\n" + EXEMPLARS_X3.read_text(), 1),
        "X2": d.replace(anchor, anchor + "\n" + EXEMPLARS_X2.read_text(), 1),
    }
    shas = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in trees.items()}
    for k, want in (("D", spec["D_sha256"]), ("X2", spec["X2_sha256"])):
        if shas[k] != want:
            raise SystemExit(f"rebuilt tree {k} is {shas[k][:16]}, round two's was "
                             f"{want[:16]}; the builder does not reproduce the arm "
                             f"that ran, so nothing here is comparable")
    TREEROOT.mkdir(parents=True, exist_ok=True)
    for k, text in trees.items():
        dst = TREEROOT / k
        dst.mkdir(exist_ok=True)
        for f in sorted((pathlib.Path(REPO) / "prompts").glob("*.md")):
            (dst / f.name).write_text(text if f.name == "AGENTS.md" else f.read_text())
    return {"shas": shas, "head_sha256": got,
            "note": "D and X2 reproduce round two's trees byte for byte"}

# ---------------------------------------------------------------- the arms --
# The letters follow the task brief's amendment (D = the revised 4.2 block,
# E = the exemplars as their own arm), NOT the draft 5.2 table, whose C/D/E
# the amendment superseded. `sampling` is what goes on the wire at decode S.
CARD = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
        "presence_penalty": 1.5}
# The card's sampling is NOT an arm in round three.  It was refuted as a style
# lever twice: round one arm B moved the register composite not at all (8 fell,
# 8 rose, p = 0.60) and made the dash worse, and round two's DS and XS added
# nothing on top of the block (DS vs D 3 falls against 8 rises, p = 0.97; XS vs
# X p = 0.25) while DS also committed a promise without a call.  The requests
# it would cost buy control replicates and sub-bench seeds instead.
CARD = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
        "presence_penalty": 1.5}
# A1..A4 are FOUR INDEPENDENT DRAWS OF THE SAME REQUEST.  Identical root,
# identical sampling, identical seed: the only thing that differs is when in
# the unit they were sent.  Their pairwise contrasts are the null band.
ARMS = {
    "A1": ("A1 control draw 1 (today's live body)",  "HEAD", {}),
    "A2": ("A2 control draw 2 (identical request)",  "HEAD", {}),
    "A3": ("A3 control draw 3 (identical request)",  "HEAD", {}),
    "A4": ("A4 control draw 4 (identical request)",  "HEAD", {}),
    "D":  ("D  block (revised 4.2 + the 4.4 edit)",  "D",    {}),
    "X3": ("X3 block + exemplars, marker MID-LINE",  "X3",   {}),
    "X2": ("X2 block + exemplars, marker at the HEAD (round two's)", "X2", {}),
}
MAIN_SLOTS = ["A1", "A2", "A3", "A4", "D", "X3"]
TOOL_SLOTS = ["A1", "D", "X3"]
P11_SLOTS = ["A1", "D", "X3", "X2"]
TOOL_PROMPTS = ["P07", "P08", "P09", "P10"]
TOOL_SEEDS = [600000 + 1000 * j for j in range(6)]        # n = 24 per arm
P11_SEEDS = [500000 + 1000 * j for j in range(24)]        # n = 24 per arm
DRIFT_PROMPTS = [f"P{i:02d}" for i in range(3, 36, 3)]    # 11 prompts, spread


def root_of(arm: str) -> str:
    r = ARMS[arm][1]
    return REPO + "/prompts" if r == "HEAD" else str(TREEROOT / r)


def rotate(slots: list, k: int) -> list:
    """The slot order inside a unit.  Rotation, not shuffling: every arm takes
    every position exactly n/len(slots) times, so position is balanced BY
    CONSTRUCTION rather than in expectation, and `slot_position` is on every
    row so a position effect can be read afterwards."""
    k %= len(slots)
    return slots[k:] + slots[:k]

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
    speech = {k: probe(cl, u) for k, u in SPEECH_PROBES.items()}
    info = {k: probe(cl, u) for k, u in SPEECH_INFO.items()}
    speech_ok = all(v["answered"] for v in speech.values())
    g = {"at": iso(), "window_from": win, "clause4_speech": speech,
         "clause4_informational": info, "clause4_ok": speech_ok,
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
    g["open"] = (not inflight) and (not eng) and models_ok and speech_ok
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
        for k, v in speech.items():
            print(f"    c4 {k:6s} {SPEECH_PROBES[k]:42s} -> "
                  + (f"ANSWERED HTTP {v['http']} in {v['ms']} ms" if v["answered"]
                     else f"NO ANSWER ({v['err']}) after {v['ms']} ms  <-- CLAUSE 4 SHUT"))
        for k, v in info.items():
            print(f"       ({k}, recorded not gating: "
                  + (f"answered HTTP {v['http']})" if v["answered"] else f"no answer, {v['err']})"))
        print("       the clause is ANSWERS, not 200: 401 and 404 are healthy answers")
        print(f"    reachy max turns.id = {g['reachy_max_turn_id']}")
    return g


def wait_for_him(cl: httpx.Client, conn, settle_s: float = 120.0,
                 budget_s: float = 3600.0) -> float:
    """After an arm is dropped because he spoke, wait BY STATE, not by a timer.

    Not "sleep 60": his conversation is not 60 seconds long. The arm restarts
    only when the four-clause gate is open AND his `turns.id` has not moved for
    `settle_s`. A fixed sleep would restart the arm into the middle of his next
    sentence and drop it again.
    """
    t0 = time.monotonic()
    last, since = conn.execute(QMAXID).fetchone()[0], time.monotonic()
    print(f"  waiting for him to finish (state: gate open + turns.id unmoved {settle_s:.0f}s)")
    while time.monotonic() - t0 < budget_s:
        time.sleep(10.0)
        now_id = conn.execute(QMAXID).fetchone()[0]
        if now_id != last:
            last, since = now_id, time.monotonic()
            continue
        if time.monotonic() - since >= settle_s:
            g = gate(cl, conn, verbose=False)
            if g["open"] and g["reachy_max_turn_id"] == last:
                print(f"  settled after {round(time.monotonic() - t0)}s; restarting the arm")
                return round(time.monotonic() - t0, 1)
    return round(time.monotonic() - t0, 1)


def drive_clause4(cl: httpx.Client) -> dict:
    """A gate clause is driven once against a case that MUST open it and once
    against one that MUST close it, before it is trusted (CLAUDE.md)."""
    alive = probe(cl, SPEECH_PROBES["tts"])
    dead = probe(cl, SPEECH_MUSTFAIL, timeout=2.0)
    ok = alive["answered"] and not dead["answered"]
    print(f"  CLAUSE 4 DRIVER  must-open {SPEECH_PROBES['tts']} -> "
          f"answered={alive['answered']} http={alive['http']}")
    print(f"                   must-shut {SPEECH_MUSTFAIL} (this box, so gx10-2 is untouched) -> "
          f"answered={dead['answered']} err={dead.get('err')}")
    print(f"                   verdict: {'the clause can fire AND can be silent' if ok else 'BROKEN'}")
    return {"must_open": alive, "must_shut": dead, "ok": ok}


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
def unit_plan(a) -> list[dict]:
    """The whole sequence, built BEFORE anything is sent and printable offline.

    Every request in the run is one row of this list: its arm, its prompt, its
    seed, which sub-bench it belongs to, its position inside its unit and the
    rotation that put it there.  Nothing downstream chooses an order.
    """
    prompts = json.load(open(PROMPTS))[:a.prompts]
    by_id = {p[0]: p for p in prompts}
    units: list[dict] = []
    for pi, (pid_, shape, text) in enumerate(prompts):
        units.append({"kind": "main", "unit": f"main/{pid_}", "prompt_id": pid_,
                      "shape": shape, "text": text, "seed": 94000 + pi,
                      "rotation": pi % len(MAIN_SLOTS),
                      "slots": rotate(MAIN_SLOTS, pi % len(MAIN_SLOTS))})
    for si, seed in enumerate(TOOL_SEEDS):
        for pj, pid_ in enumerate(TOOL_PROMPTS):
            pr = by_id[pid_]
            k = (si * len(TOOL_PROMPTS) + pj) % len(TOOL_SLOTS)
            units.append({"kind": "tool", "unit": f"tool/{pid_}/{seed}",
                          "prompt_id": pid_, "shape": pr[1], "text": pr[2],
                          "seed": seed, "rotation": k,
                          "slots": rotate(TOOL_SLOTS, k)})
    for si, seed in enumerate(P11_SEEDS):
        pr = by_id["P11"]
        k = si % len(P11_SLOTS)
        units.append({"kind": "p11", "unit": f"p11/{seed}", "prompt_id": "P11",
                      "shape": pr[1], "text": pr[2], "seed": seed, "rotation": k,
                      "slots": rotate(P11_SLOTS, k)})
    for pid_ in DRIFT_PROMPTS:
        if pid_ not in by_id:
            continue
        pi = [i for i, q in enumerate(prompts) if q[0] == pid_][0]
        units.append({"kind": "drift", "unit": f"drift/{pid_}", "prompt_id": pid_,
                      "shape": by_id[pid_][1], "text": by_id[pid_][2],
                      "seed": 94000 + pi, "rotation": 0, "slots": ["A1"]})
    return units


def print_plan(units: list[dict], trees: dict) -> None:
    n = sum(len(u["slots"]) for u in units)
    print("=" * 78)
    print("THE SEQUENCE, as it will be sent.  Nothing has been contacted.")
    print("=" * 78)
    for k, v in trees["shas"].items():
        print(f"  tree {k:<3} sha256 {v[:16]}   root {TREEROOT / k}")
    print(f"  HEAD prompts/AGENTS.md sha256 {trees['head_sha256'][:16]}")
    print(f"  {trees['note']}")
    print()
    for kind in ("main", "tool", "p11", "drift"):
        us = [u for u in units if u["kind"] == kind]
        rq = sum(len(u["slots"]) for u in us)
        print(f"  {kind:<6} {len(us):>3} units, {rq:>4} requests")
    print(f"  {'TOTAL':<6} {len(units):>3} units, {n:>4} requests (before re-attempts)")
    print()
    # Position balance is checked PER SUB-BENCH, because only arms inside the
    # same sub-bench are ever compared.  Rotation makes it exact, not merely
    # equal in expectation: every arm takes every position the same number of
    # times, so "the last slot in a unit is systematically different" cannot
    # become an arm effect.
    for kind in ("main", "tool", "p11"):
        us = [u for u in units if u["kind"] == kind]
        if not us:
            continue
        pos: dict = {}
        for u in us:
            for i, arm in enumerate(u["slots"]):
                pos.setdefault(arm, {}).setdefault(i, 0)
                pos[arm][i] += 1
        width = len(us[0]["slots"])
        flat = {arm: sorted(set(v.get(i, 0) for i in range(width)))
                for arm, v in pos.items()}
        ok = all(len(v) == 1 for v in flat.values())
        print(f"  position balance, {kind}: "
              f"{'EXACT -- every arm at every position equally' if ok else 'UNEVEN'}")
        print("    arm  " + "".join(f"{i:>6}" for i in range(width)))
        for arm in sorted(pos):
            print(f"    {arm:<5}"
                  + "".join(f"{pos[arm].get(i, 0):>6}" for i in range(width)))
    print()
    print("  first six units in full:")
    for u in units[:6]:
        print(f"    {u['unit']:<14} seed {u['seed']:<7} rot {u['rotation']} "
              f"-> {' '.join(u['slots'])}")
    print("  the four control draws of unit main/P01 are the SAME request four")
    print("  times: same root, same seed, same body bytes.  Their three pairwise")
    print("  contrasts are the null band (prereg-r3 section 4).")


def main() -> int:
    # Round three's own run was invisible from outside for sixty-eight minutes:
    # stdout block-buffers at 8192 bytes when it is not a tty, a clean 95-unit
    # run emits ~7.2 KB, and the per-unit gate reads are verbose=False by
    # design, so `run-r3.log` stayed 0 bytes until the process exited and the
    # progress of a one-hour bench could not be read by anyone but the process.
    # An instrument that records nothing until the thing it watches is over has
    # not recorded it.  Added AFTER the round-three run; it changes flushing
    # only.  rows-r3.json was produced by this file at sha256
    # 8cafd0090c838692dcc9defd82e579ce08c0c4a0426468cfc85c6fa198918974,
    # i.e. this file without these lines.
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:                                          # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", type=int, default=36)
    ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--only", default="main,tool,p11,drift",
                    help="which sub-benches to run")
    ap.add_argument("--out", default=str(SCR / "rows-r3.json"))
    ap.add_argument("--serve-line", default="",
                    help="the engine's SERVE line, ISO, no trailing Z")
    ap.add_argument("--plan", action="store_true",
                    help="print the sequence and exit; touches NOTHING")
    ap.add_argument("--dry-run", action="store_true",
                    help="build one body, read the gate once, send no turn")
    a = ap.parse_args()

    SCR.mkdir(parents=True, exist_ok=True)
    trees = build_trees()
    units = unit_plan(a)

    # ---- R.1 PRE-FLIGHT: not one request goes out until this passes --------
    # It runs in --plan too: a pre-flight that only runs when an arm is about
    # to be spent has never been read by the person who wrote the block.
    blk = EXEMPLARS_X3.read_text()
    base = exemplar_guard.load_replies(str(HERE / "rows.json") + "," +
                                       str(HERE / "rows-r2.json"))
    ctx = json.loads((HERE / "context-blocks.json").read_text())
    oldx = (HERE / "exemplars-r1.md").read_text()
    tools_names = frozenset(json.load(open(HERE / "toolnames-r3.json")))
    tree_src = exemplar_guard.tree_text([REPO + "/prompts", str(TREEROOT / "D")])
    drv = exemplar_guard._drive(blk, tools_names)
    pf = exemplar_guard.preflight(blk, json.load(open(PROMPTS)), base, ctx, oldx,
                                  tree=tree_src, tool_names=tools_names,
                                  baseline_arms=("ALL",))
    print(f"R.1 PRE-FLIGHT: {'PASS' if pf['PASS'] else 'FAIL ' + str(pf['FAILS'])}"
          f"   (C3 scanned {pf['C3_baseline_replies_scanned']} archived replies;"
          f" {len(pf['C6_L1_anchors_remaining'])} L1 anchors;"
          f" C1t against {len(tree_src)} chars of prompt tree;"
          f" C7 marker-at-head {pf['C7_reply_lines_LED_by_the_tool_marker'] or 'clear'})")
    print(f"  detector driven both ways: L1/L2 fire={drv['must_fire']['LEAK']} "
          f"quiet={drv['must_stay_silent']['LEAK']}; "
          f"L3 fire={drv['L3_must_fire_on_the_real_XS_row']['L3']} "
          f"quiet={drv['L3_must_stay_silent_on_the_real_A_row']['L3']} "
          f"-> {'usable' if drv['ok'] else 'BROKEN'}")
    if not (pf["PASS"] and drv["ok"]):
        print("  refusing to spend an arm on exemplars that will leak")
        return 4

    if a.plan:
        print_plan(units, trees)
        print()
        print("  --plan contacted nothing: no engine, no store, no gx10-2, no /proc.")
        json.dump({"units": units, "trees": trees, "preflight": pf, "driver": drv},
                  open(str(SCR / "plan-r3.json"), "w"), indent=1)
        print(f"  wrote {SCR / 'plan-r3.json'}")
        return 0

    load_env()
    global SERVE_LINE
    if not a.serve_line:
        print("--serve-line is required.  Clause 2 is bounded by the engine's own")
        print("SERVE line, and round two's was hard-coded; the engine may have")
        print("restarted since.  Get it with:\n  " + SERVE_HOWTO)
        return 5
    SERVE_LINE = a.serve_line

    print(f"brain pid (the child holding the store): {PID}")
    print(f"engine {MODEL} at {URL}, block {BLOCK}, max_tokens {MAX_TOKENS}, "
          f"thinking {THINKING}")
    print(f"SERVE line for clause 2: {SERVE_LINE}")
    print_plan(units, trees)

    specs = tool_specs()
    names = sorted({t["function"]["name"] for t in specs})
    print(f"\ntools offered: {len(specs)} -> {names}")
    if set(names) != set(tools_names):
        print(f"  REFUSING: the live tool names {names} are not the recorded set "
              f"{sorted(tools_names)}; the guard's exemption list is wrong")
        return 6

    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows, gates, dropped = [], [], []
    with httpx.Client() as cl:
        from brain.context import tier_a_counter
        counter = tier_a_counter(URL, MODEL, tools=specs, enable_thinking=THINKING)
        asms = {}
        for arm in ARMS:
            root = root_of(arm)
            if root in {root_of(x) for x in asms}:
                pass
            asm, nh = build_assembler(root)
            aligned = asm.align(counter)
            asms[arm] = asm
            print(f"arm {arm}: root={root} history_entries={nh} prefix tokens "
                  f"{aligned.tokens_before} -> {aligned.tokens_after}")

        if a.dry_run:
            u = units[0]
            b, built = make_body(asms["A1"], specs, u["text"], {}, u["seed"])
            print("\nDRY RUN body keys:", sorted(b.keys()))
            print("  sampling on the wire:", {k: v for k, v in b.items() if k in
                  ("temperature", "top_p", "top_k", "min_p", "presence_penalty", "seed")})
            print("  system chars:", len(b["messages"][0]["content"]),
                  " sha256:", hashlib.sha256(
                      b["messages"][0]["content"].encode()).hexdigest()[:16])
            gate(cl, conn)
            return 0

        driver = drive_clause4(cl)
        if not driver["ok"]:
            print("clause 4 could not be seen to fail; refusing to trust it")
            return 3

        wanted = set(a.only.split(","))
        todo = [u for u in units if u["kind"] in wanted]
        for ui, u in enumerate(todo):
            for attempt in range(6):
                g = gate(cl, conn, verbose=(ui == 0 and attempt == 0))
                gates.append({"unit": u["unit"], "attempt": attempt,
                              "phase": "open", **g})
                if not g["open"]:
                    print(f"  GATE SHUT at {u['unit']} -- stopping.")
                    out_write(a, rows, gates, dropped, pf, drv, trees, units)
                    return 2
                start_id = g["reachy_max_turn_id"]
                urows, aborted = [], None
                for pos, arm in enumerate(u["slots"]):
                    kept = False
                    for att in range(a.max_attempts):
                        now_id = conn.execute(QMAXID).fetchone()[0]
                        if now_id != start_id:
                            aborted = ("he spoke: reachy max turns.id "
                                       f"{start_id} -> {now_id}")
                            break
                        wait_idle(cl)
                        b, built = make_body(asms[arm], specs, u["text"],
                                             dict(ARMS[arm][2]), u["seed"])
                        r = send(cl, b)
                        if r.get("error"):
                            print(f"  {u['unit']} {arm} ERROR {r['error']}")
                            time.sleep(2.0)
                            continue
                        r.update({"arm": arm, "kind": u["kind"], "unit": u["unit"],
                                  "prompt_id": u["prompt_id"], "shape": u["shape"],
                                  "decode": "S", "seed": u["seed"], "attempt": att,
                                  "slot_position": pos, "rotation": u["rotation"],
                                  "unit_index": ui, "root": root_of(arm),
                                  "prefix_tokens": built.prefix_tokens,
                                  "tail_tokens": built.tail_tokens,
                                  "sampling_sent": {k: v for k, v in b.items() if k in
                                                    ("temperature", "top_p", "top_k",
                                                     "min_p", "presence_penalty", "seed")},
                                  "ts": iso()})
                        r["kept"] = r["clean"]
                        urows.append(r)
                        if r["clean"]:
                            kept = True
                            break
                    if aborted:
                        break
                    if not kept:
                        print(f"  {u['unit']} {arm}: no clean row in {a.max_attempts}")
                if aborted:
                    print(f"  UNIT {u['unit']} ABANDONED: {aborted} -- "
                          f"{len(urows)} rows discarded, rerunning the UNIT")
                    dropped.append({"unit": u["unit"], "attempt": attempt,
                                    "reason": aborted, "rows_discarded": len(urows)})
                    wait_for_him(cl, conn)
                    continue
                gc = gate(cl, conn, verbose=False)
                gates.append({"unit": u["unit"], "attempt": attempt,
                              "phase": "close", **gc})
                if gc["reachy_max_turn_id"] != start_id or not gc["open"]:
                    print(f"  UNIT {u['unit']} ABANDONED at the closing gate")
                    dropped.append({"unit": u["unit"], "attempt": attempt,
                                    "reason": "closing gate moved",
                                    "rows_discarded": len(urows)})
                    wait_for_him(cl, conn)
                    continue
                rows.extend(urows)
                break
            if ui % 6 == 5:
                k = sum(1 for x in rows if x["kept"])
                print(f"  .. {ui + 1}/{len(todo)} units, {k} clean rows, "
                      f"{len(dropped)} units dropped")

    out_write(a, rows, gates, dropped, pf, drv, trees, units)
    return 0


def out_write(a, rows, gates, dropped, pf, drv, trees, units) -> None:
    out = {"preflight": pf, "preflight_driver": drv, "trees": trees,
           "plan_units": units,
           "meta": {"model": MODEL, "url": URL, "block": BLOCK,
                    "max_tokens": MAX_TOKENS, "thinking": THINKING,
                    "serve_line": SERVE_LINE, "session_id": SID,
                    "brain_pid": PID, "decode": "S only (see prereg-r3 section 1)",
                    "arms": {k: {"label": v[0], "root": root_of(k),
                                 "sampling": v[2]} for k, v in ARMS.items()},
                    "written": iso()},
           "gates": gates, "dropped_units": dropped, "rows": rows}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=0))
    k = sum(1 for x in rows if x["kept"])
    print(f"\nwrote {a.out}  rows={len(rows)} kept={k} "
          f"dropped_units={len(dropped)}")


if __name__ == "__main__":
    sys.exit(main())
