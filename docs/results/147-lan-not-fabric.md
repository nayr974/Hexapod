# Results 147 Part B: the dead fabric address swept out of the tracked tree (gx10-1)

> **PAIRED FILE:** gx10-2's Part A is `docs/results/147-lan-rebind.md`. Two files,
> one task. **This name is the canonical one** — `docs/tasks/147-lan-not-fabric.md:5`
> names it — per the rule gx10-2 landed at `cdd1bfab`: a results file's name is the
> one the brief gives, and a box owning one half appends to that file rather than
> opening a second name.

**Box:** gx10-1. **Written:** 2026-10-08 by the gx10-1 session.
**Ryan removed the 200G fabric cable**, so `192.168.200.0/30` ceased to exist and
every address on it became a dead literal. Part A rebound the speech services onto
the LAN; Part B's job was the tracked tree.

## 0. DONE — on origin at `19e07e0a`, four gates GREEN

| | |
|---|---|
| receipt | `~/bench-archive/task147-20261008/receipt-green/`, `sum-of-exits 0` |
| gated tree | `c63485d989a01bc9f555b0ab9ebddc975159cd2d` |
| gates | lint 0 · test 0 (**7954** passed) · test-orders 0 (3 orders) · test-clock 0 |
| window | 05:20:08Z → 06:09:20Z |
| brain restart | **06:17:00.775Z**, gate OPEN on all five clauses first |

16 of 16 code/test files verified **byte-identical** between the pushed tree and the
gated tree after a rebase onto two separate origin movements. The receipt describes
what was pushed; that is checked, not assumed.

### 0.1 THIS RECEIPT'S `nvrm-in-window 0` IS NOT EVIDENCE — the control was blind

Added 2026-10-08 06:2xZ, after gx10-2 found it. The receipt prints its NVRM window
and, two lines later, the zero-check that exists to distinguish *"the window was
quiet"* from *"there was no window at all"*. Those two lines were reading **the same
window by two different `journalctl` forms**, and disagreeing:

```
  in-window nvrm=0 kernel-lines=0            <- the fixed reader
  nvrm-zero-check: 1 kernel lines in-window  <- the same window, the bare form
```

`nvrm_window` and the receipt rows had been fixed two days ago; `nvrm-zero-check`
kept the bare form. So **the single check that would have caught a dead bound could
not itself fire**, and every `nvrm-in-window 0` reported from this instrument — the
one in §0's receipt included — rested on a control that was blind. It does not become
sound retroactively because the line works now: it reads **ABSENT**, not zero.

Compounding it, the control here is **weak even when working**: this boot has **1**
NVRM line against 1,422 kernel lines, so a window reading zero is barely informative.
That is a further reason the per-receipt row is the replay arm's detector and never
evidence about the engine.

**I read that block twice tonight and quoted its zero.** What found it was not a
sharper reading of the value but a **pin asserting ONE FORM** — that every executable
`journalctl` line carries `-q -o cat` — which went red on its first run and named the
site. That is the same method as §3's 267-file class audit: *enumerate the class and
assert they agree*, rather than watch for a shape. Two subsystems, one method, and it
is the census §1.1's rule was really asking for.

## 1. THE HEADLINE: A LIVE DEFECT THAT THE ENV SWEEP COULD NOT HAVE FOUND

`brain/src/brain/gateway_voice/config.py` defaulted `second_pass_url` to
`http://192.168.200.2:18804/v1/audio/transcriptions` at **`:146`** (dataclass field)
and **`:220`** (the env read's default).

- `BRAIN_VOICE_SECOND_PASS_URL` was **not in `brain.env`** (0 of 399 lines) and was
  **absent from the live brain child's environ**.
- `BRAIN_VOICE_SECOND_PASS` classified **ON**.
- So the brain that restarted at 03:00:07Z was dialling a cable that no longer
  exists, for **every** second pass.
- `second_pass.transcribe` **fails open in every branch and logs at `log.info`**.
  Cost: a silent per-turn loss of the second pass with **0 ERROR lines**.
  `grep -c 'second pass failed'` over 7.9 M log lines: **0 all-time**.

**Why Part B.1's `brain.env` sweep structurally could not catch it.** Searching for
the key returns 0 and reads as *"not configured, so the default applies"* — when the
key being absent **everywhere** is precisely what makes the default the
configuration. A value the `EnvironmentFile` could never override. This is why
gx10-2's instruction to **grep the ADDRESS, not the variable name** was the
load-bearing one: its own instance was a constant in a script whose unit passes no
environment at all.

Fixed in code (both sites → `10.0.0.45:18804`) **and** by naming the key in
`brain.env`, so the code default stops mattering as the other three speech keys
already do. `10.0.0.45:18804` answers `/health` 200 and the endpoint 401.

### 1.1 The pattern this belongs to — five instances, four subsystems

A **degradation whose only symptom is an absence** is the one thing a log-level count
structurally cannot find; `grep -c ERROR` is blind to it by construction, and so is
"0 ERROR in the first minute" in a restart step line.

1. `second_pass.transcribe` at `log.info` — 0 of 7.9 M lines, all-time (this task)
2. perception's gist against the dead Tier B — **zero calls for ~2 h, no error line**
3. gx10-2's `hexapod-1hz-sampler.py` `TIERB` — reads as "no metrics", not "wrong address"
4. `sev.py`'s decline returning without a row
5. `request_success_total{abort}` registered and never incremented

**The repair that generalises:** a fail-open path writes a row or increments a counter
a census can read, never a line below ERROR. Then *"it failed open N times"* is a
query instead of archaeology. Landed as RYAN-DECISIONS 48's second clause.

## 2. THE QUIET GATE'S CLAUSE 4 NOW READS THE ADDRESSES, AND FAILS WHEN IT CANNOT

`tools/quiet_gate.py`'s `DEFAULT_STT` (`:416`) and `DEFAULT_TTS` (`:428`) are
**deleted**. Resolution order, each arm matched to the barrier's own line:

1. `--stt-url` / `--tts-url`, labelled `OPERATOR OVERRIDE`
2. the key in this process's environment, **non-empty** — `deploy/wait-engine.sh:94-95`
3. the key in `$BRAIN_ENV_FILE` (default `~/.config/hexapod/brain.env`) — `:96-98`,
   parser semantics copied line for line: last assignment wins, no comment
   stripping, empty reads as absent

**There is no step 4.** `wait-engine.sh:138` falls back to a loopback literal; clause
4 **FAILS**. The barrier may fall back because its failure is loud (600 s, then a
refusal to start); the gate's would be silent, which is the fault being removed. This
follows clause 3's own rule — an unreadable engine argv fails rather than falls back,
*"so a wrong-port 000 cannot read as a dead engine."*

**The decisive evidence, the PRE-change gate on this box at 04:03:15Z:**

```
CLAUSE 4  SHUT    STT and TTS answering
            ws://192.168.200.2:18801/v1/realtime -> 000 TimeoutError NOT ANSWERING
            http://192.168.200.2:8013 -> 000 TimeoutError NOT ANSWERING
GATE SHUT   (exit 1)
```

Both services were answering **200** at 10.0.0.45 at that moment. Two `000`s from
the gate's own stale constants, **indistinguishable from the dead speech box of
2026-09-24 that this clause exists to catch.**

**The same gate after, run live at 06:16:35Z as the restart's own gate:**

```
CLAUSE 4  OPEN    STT and TTS answering, at the addresses read from the brain's own env
            STT url: ws://10.0.0.45:18801/v1/realtime  [BRAIN_VOICE_STT_URL in …/brain.env]
                    …brain.env: BRAIN_VOICE_STT_URL, the last of 1 assignment(s) in 413 lines
            TTS url: http://10.0.0.45:8013  [BRAIN_VOICE_TTS_URL in …/brain.env]
            http://10.0.0.45:18801/v1/realtime -> 401
            http://10.0.0.45:8013 -> 401
GATE OPEN   (exit 0)
```

The `detail` prints its own denominator (413 lines, N assignments), so a blind read
announces itself. A test drives `wait-engine.sh stt|tts --print-url` **for real** over
the same fixture and asserts the authority matches the gate's — the drift lock between
gate and barrier. No other key can reach the output: asserted over a file holding five
decoy secrets and a `BRAIN_VOICE_STT_URL_HEALTH` prefix decoy, in text and JSON forms
and on the failing path.

## 3. WHAT EACH REMAINING SITE TURNED OUT TO BE

Classified before being touched: a **dialled default** is a defect, a **citation** is
history to be dated, a **fixture** should not name a real address at all.

| site | what it IS | done |
|---|---|---|
| `quiet_gate.py` :416,:428 | dialled defaults | deleted |
| `gateway_voice/config.py` :146,:220 | **dialled default, LIVE** | → `10.0.0.45:18804` |
| `gateway_voice/answering.py:54` | citation of a then-live value | dated |
| `perception/gist.py:92-93` | citation in a historical measurement | dated; measurement untouched |
| `mind/vitals.py:67-68` | citation in a historical explanation | dated; **keys named, not values** |
| `deploy/gx10-2/hexapod-1hz-sampler.py:26` | **gx10-2's file** | left alone (no counterpart unit here) |
| `tests/` ×25 across 6 files | fixtures + 2 stale asserted defaults | fixtures → RFC 5737 `192.0.2.x`; the 2 defaults now **read** from the Makefile and the script, not retyped |
| `deploy/models.md` row 4c | a wrong record | → `10.0.0.45:18804`, dated |

26 lines naming `192.168.200` left `tests/`; the 13 remaining are 10 lines of dated
history plus **3 assertions that the address is absent**. An AST sweep of **267 files**
for any non-loopback IPv4 in a code string found only the two new `10.0.0.45:18804`
literals and `192.168.88.2` (the Pi head link, alive). A second sweep of **258 files**
for `get("KEY", "scheme://…")` pairs found exactly two URL-defaulted env keys, and only
`BRAIN_VOICE_SECOND_PASS_URL` was absent from both env files. Denominators printed so a
zero announces itself.

### 3.1 The four `EnvironmentFile=`-less units: gx10-2's exact shape does NOT reproduce here

`stt-nemo-speech`, `tier-a-vllm`, `tier-b-vllm`, `tts-qwen3-vc` — all
`inactive`/`disabled`, `EnvironmentFiles=` empty. **None carries a `192.168.200.x`
address**; `git grep 192.168.200 -- '*.service'` returns nothing. What they hardcode is
**loopback**. Nothing changed. The trap, stated: enabling any of them today starts an
engine on loopback while the brain's URLs point at 10.0.0.45 — stale, not dangerous.
The *essence* of gx10-2's warning does exist here, one level in: §1's `config.py`
default, whose key is absent from the file.

## 4. WRONG IN THE BRIEFS, AGAINST THE FILES

1. **Brief 147 called `deploy/speech-arm.sh`'s LAN mode `10.0.0.46` as fact.** The
   speech box answers at **.45**; `.46` was a DHCP lease that moved — and it is
   **gx10-2's own Wi-Fi address**, same subnet, same metric, which is exactly why the
   number read as plausible. A bare `make speech-remote` would have written an
   unreachable address into `brain.env` and the barrier would have waited **600 s on
   nothing**. `speech-arm.sh:83` and `Makefile:340` are now `.45`, dated, with a test
   pinning the two equal; `tests/deploy/test_unit_barriers.py` had the stale `.46`
   asserted in **two** places.
2. **The brief said `quiet_gate.py` names the address at two lines.** It is **four**:
   `:416`, `:428`, and the clause-4 docstring at `:157`, `:159`.
3. **The brief's site list was incomplete** — the address also lives in `Makefile`,
   `deploy/models.md`, `deploy/qwen38-exl3-receive.sh` (8×), `qwen38-mia-recreate.sh`
   (4×), `check_live.py:609`, `deploy/gx10-2/{box.env,README.md}` and the handoff.
4. **"Read the address from `brain.env` instead" is the wrong shape for
   `speech-arm.sh`, and was not done.** That script is the **writer** of those three
   keys; reading the address out of the file it exists to set is circular — it could
   only rewrite what is already there, and `local` could never switch back.
5. **`speech-arm.sh`'s `usage()` is a line-range trap**: `sed -n '2,26p'` of its own
   source, so growing the header silently changes `--help`. The new history block went
   below the exit-status lines, the window was recomputed to `2,25`, and `--help` was
   **run** to verify.
6. **My own brief to the agent was wrong twice about `_pids_holding`**, measured not
   argued: `Path.iterdir` is a *generator function*, so the call raises nothing and the
   `os.listdir` happens on the first `next()` — there is no "`iterdir()` call itself" to
   guard, which is why the outer `try` must wrap the loop. And **no site in that walk
   can raise `ProcessLookupError`**: a dead pid gives `FileNotFoundError` (errno 2),
   another user's gives `PermissionError` (13), a closed fd's readlink gives
   `FileNotFoundError`; `ESRCH` is errno 3 and reachable from none of them. Kept in the
   tuples as belt-and-braces rather than narrowing the contract.
7. **`tools/four_gates.sh`'s header carries a dated premise**: "the true counts here are
   73 in this boot (since 2026-09-24T17:33:58Z)". This box rebooted **2026-10-08
   T01:56:03Z** and `nvrm-this-boot` now reads **1**. The instrument computes live, but a
   reader checking a zero against "73" is checking against a boot that ended.
8. **The since-mechanism figure counts KERNEL lines, not NVRM lines** — 1435 kernel vs
   1 NVRM. Both non-zero so the gate is satisfied, but the discrimination is on kernel
   lines, and I had it wrong.

## 5. THE RED GATE, AND WHY IT WAS NOT RE-RUN UNTIL IT PASSED

The first receipt (04:09:28Z → 04:57:40Z) was **RED** on
`tests/contract/test_store.py::test_conformance_socket_form_a_second_process_performs_all_four_calls`
— a file the sweep does not touch. 1 fail in 4 whole-suite runs; **25 of 25 passing
alone**.

```
>                   assert _pids_holding(db) == {os.getpid()}
E                   assert set() == {153520}
```

**Cause proved, not guessed.** `_pids_holding` wrapped the **entire** inner
`for fd in (entry/"fd").iterdir()` loop in one
`except (PermissionError, FileNotFoundError, ProcessLookupError, OSError): continue`,
so **one transient error inside a pid's own fd walk abandoned that pid completely**.
Injecting a single `OSError` restricted to `/proc/<self>/fd/` — the shape an fd that
closes between the listing and the readlink makes — reproduces it exactly:

```
CONTROL (real readlink):                       {222709}
ONE transient OSError inside OWN /proc fd dir: set()
```

The probability rises with open fds and live processes, i.e. under a full suite, which
is why it is 1-in-4 in-suite and 0-in-25 alone.

**Fixed at the cause**: the readlink is wrapped **per descriptor, inside the loop**, so
one closed fd costs that fd and not the pid; the outer guard keeps the cases that
genuinely mean "this pid is gone". Not skipped, not xfailed, **not added to
`ARTEFACTS`**. Suite denominator 7952 → **7954**, exactly +2.

**Reverse-apply RED, verbatim** (new test kept, function restored):

```
E       AssertionError: one OSError on /proc/229807/fd/0 dropped the whole pid: set()
E       assert 229807 in set()
tests/contract/test_store.py:149: AssertionError
```

Deterministic in **both** directions: the first self descriptor walked always raises,
and three extra read-only handles on the same file mean the one skipped descriptor can
never be the only link — so green is the fix, not the draw of `listdir` order.

### 5.1 Three green orders are CORROBORATION, not evidence of absence

Seeds 1428718478 / 1995633068 / 563650459, 7954 passed each. At the measured 1-in-4
rate, P(three independent orders all clean | defect still present at p=0.25) =
`0.75³ = 0.422`, so **three greens are the expected outcome about two times in five
even if the fix did nothing**. The deterministic reproduction is what carries this.
*(Correction supplied by gx10-2 against my own summary, which had let the greens do
work they cannot do.)*

**Gate 3 passed first time. No dice were rolled and nothing was re-run.** `CLAUDE.md`'s
re-run allowance is reserved for the replay gate's stderr guard, and this was not that.

### 5.2 The old shape was itself a fail-open — instance 4 of §1.1

`_pids_holding` returning an **empty set** on one transient error is a degradation whose
only symptom is an absence, read by the assertion as *"nobody holds the file"*.

## 6. THE GATED RESTART, VERIFIED

Gate run first: **OPEN on all five clauses, exit 0**, at 06:16:35Z (§2 shows clause 4).
Restart **06:17:00.775Z**; `/health` 200 after **~4 s**; pid **95972 → 432341**, so it
really restarted; 3 binds (127.0.0.1, 10.0.0.44, 192.168.88.1).

Read from the **running child's environ**, one name at a time:

| key | value |
|---|---|
| `BRAIN_VOICE_SECOND_PASS_URL` | `http://10.0.0.45:18804/v1/audio/transcriptions` |
| `BRAIN_VOICE_SECOND_PASS` | `1` |
| `BRAIN_TIER_B_URL` / `STT` / `TTS` | all `10.0.0.45` |
| `BRAIN_GAZE_POLICY` / `BRAIN_SOCIAL_MOMENT` | `0` / `0` — **unchanged**, as instructed |

**Environ entries containing `192.168.200.`: 0.** Ledger: `brain_started` 06:17:02.207,
`engine_boot_verified` +0.313 s, `history_reseed` +0.331 s. Log first minute: **178
lines, 0 ERROR / 0 WARNING / 0 CRITICAL**, 0 naming the dead address.

**A positive unit of work, not merely an absence of errors** (§1.1's own rule applied to
this step line): `model_gateway` wrote 3 rows and `brain.body` 25 since the restart;
perception's gist is a clean **60.0 s** metronome across the restart (06:17:00.656 →
06:18:00.799, gaps 59.8–60.2 s for 18 consecutive calls). One `perception.tick` WARNING
at 06:17:01.016 — 0.24 s after the restart command, with **0** warnings in the preceding
hour and ticks resuming at 06:17:58: one tick that hit the brain during its own ~2 s
outage.

**NOT PROVABLE YET, and stated rather than implied:** the second pass only runs on a
**microphone** turn, and `state.mute` has been 1 since Ryan set it on 2026-10-06T20:01:05.
So the fix is live by configuration and by endpoint reachability, but no turn has
exercised it. The first mic turn's `stt_source` mark should stop reading `error`; until
one exists, **this is unverified and no step line should claim otherwise.**

## 7. MY OWN INSTRUMENT FAULTS IN THIS TASK — ELEVEN, ALMOST ALL ONE FAMILY

A label asserting a condition the output beneath it contradicts, or a bound/address
that could not see its subject. None reached a published verdict; several came within
one line of it.

1. **"Camera frozen."** Same sha256 twice — and it was `e3b0c442…`, **the sha256 of
   empty input**, from an address the camera does not bind. It serves on the head link
   only (`ingest_head.py:154`). *A hash with no byte count cannot tell "frozen" from
   "wrong host".*
2. **"brain unit: inactive"** beside a 200 on the brain's own port — `is-active` on a
   unit name **I invented** (`hexapod-brain.service`; it is `brain.service`). A name I
   supplied, reported as a state of the system.
3. **"1,869,875 log lines in the last 10 minutes."** `awk '$0>=c'` compares whole lines.
4. **Then the corrected bound returned 0 for every hour** — the stamps are
   `2026-10-08 06:17:00,775`: a **space, not `T`**, comma for millis, and only 2.37 M of
   7.95 M lines start with a stamp at all.
5. **"so 3 is expected"** printed above a count reading **1**.
6. **"0 = no gates running yet"** printed directly above **five** matching processes.
7. **"fingerprints in common: 0 → NO MATCH. Do NOT add it."** — on the Pi's host key.
   **False, and it was a security claim**: I took field `$2` of two different output
   formats, comparing the string `"ED25519"` against a `SHA256:` token. The keys are
   identical. The corrected form also prints *offered-but-not-trusted*, which is the
   clause that would actually catch a different host.
8. **`union_check` exit 3 read as a failure.** Its own header says exit 3 means *"a code
   path arrived: the four gates, no exception"* — a **routing verdict**, satisfied by the
   green receipt. *Read the tool's exit-code table before reporting its exit code.*
9. **"gate exit: 0"** where `$?` had captured a `sed` pipeline's status, not the gate's.
10. **`datetime('now','-10 minutes')` inflated a gist count 10 → 182** — the documented
    trap, fifth appearance: that form returns a space-separated stamp while `ts` is
    ISO-`T`, and `T` sorts above a space, so it admits everything since midnight. Both
    bounds were then run on one question and printed side by side.
11. **"No gist calls since the restart"** — I queried at 06:17:5x, *inside* a 60 s
    interval, so the event was never due in my window. **A null result from a window in
    which the trigger never occurred is not evidence**, and I nearly reported a second
    silent-failure finding on it.

Two more, caught by the agent on its own work: **"new-test ids collected: 0"** (a grep
that could never match, since `--collect-only -q` prints per-file counts, not ids; the
+2 denominator confirmed collection independently), and **"APPLY-CHECK OK"** echoed after
a `git apply --check` that had just emitted ten *patch does not apply* errors — because
the patches were checked against the worktree that already contained them.

## 8. NOT DONE, DELIBERATELY

- **`deploy/models.md` row 4** still reads `127.0.0.1:18801` for the live STT. Defensible
  as the record of `gateway_voice/stt.py:128`'s `DEFAULT_STT_URL`, but after Part A
  rebound speech onto the LAN a gx10-1 reader may find that loopback misleading.
  **Flagged, not fixed.**
- `bench/` (~127 files) and `docs/` citations — history, out of scope.
- `check_live.py:609` — a **negative fixture**: endpoints the validator must *refuse*.
  Never dialled.
- `qwen38-exl3-receive.sh` — a dated one-off whose `SRC_HOST_REQUIRED` pins the fabric
  and **refuses** any other host; it cannot run today and is the record of task 58.
- `qwen38-mia-recreate.sh` — held un-runnable by `CLAUDE.md` pending its own commit.
- Stale-but-harmless `10.0.0.46` fixtures remain in `test_voice_keys.py`,
  `test_unit_barriers.py`'s resolver cases and `test_console_api.py:2061-2068`. None is a
  default; none is dialled.

## 9. OWED

1. **The first microphone turn's `stt_source` mark** — the only thing that converts §6's
   "live by configuration" into "verified". Blocked on the mute, which is Ryan's switch.
2. `tests/contract/test_store.py`'s fix wants the same treatment applied to any other
   `/proc` walk in the tree that guards a loop rather than a step.
3. `deploy/models.md` row 4 (§8).
4. A rule for §1.1's pattern, in `CLAUDE.md`'s voice rather than a results file.

---

## 10. THE OWED MEASUREMENT: HE UNMUTED AND SPOKE, AND THE SECOND PASS RAN

§9 item 1 owed "the first microphone turn's `stt_source` mark — the only thing that
converts §6's 'live by configuration' into 'verified'". **It happened at 06:36Z**,
before I had a chance to ask: Ryan unmuted, spoke three times (3.36 s, 3.92 s and
4.81 s of PCM), and `state.mute` was written back to 1 at **06:36:33**. The brain
carrying the fix had restarted at 06:17:00.775Z, so these turns are the first to
exercise it.

### 10.1 `stt_source = second_pass`, and the timings are well inside the deadline

| | turn 1 | turn 2 |
|---|---|---|
| `stt_source` | **`second_pass`** | **`second_pass`** |
| `second_pass_ms` | **32.2** | **152.8** |
| deadline (results 103 stage 1(a) cold max) | 180 | 180 |

**That is the whole fix verified.** Before it, `second_pass_url` dialled
`192.168.200.2:18804` — a /30 that no longer exists — and `transcribe` failed open
in every branch at `log.info`, so the loss was per-turn and uncounted
(`grep -c 'second pass failed'` over 7.9 M lines: **0 all-time**, which is what a
fail-open below ERROR looks like). The mark now names the second pass as the source
of the transcript rather than reading `error`.

### 10.2 The true eos → first-heard leg, assembled per the doc's own arithmetic

`docs/rules/turn-latency-invariants.md:1065-1074` is emphatic that
`chain.eos_to_first_heard_ms` is **attach-anchored under an eos label** and
understates the real leg by ~1.4 s, and gives the assembly across the
`speech_end_key` join as `(reply anchor_ts + eos_to_first_heard_ms) − (mic anchor_ts)`.
Done explicitly, over rows whose `anchor`/`first_heard_anchor`/`reason`/`run_id`
fields were all read first:

| | attach-anchored (the misnamed key) | **TRUE leg** | fabric baseline 2026-09-25 |
|---|---|---|---|
| turn 1 | 1,414.7 ms | **2,749.7 ms** | 2,813 ms |
| turn 2 | 1,763.5 ms | **3,257.5 ms** | 2,858 ms |

**THE DOC IS DATED ON ONE POINT, in our favour.** It says *"Nothing computes the true
leg today."* The reply row now carries **`speech_end_to_first_heard_ms`** —
**2749.717** and **3257.461** — equal to my hand-assembled figures to 0.1 ms. So the
leg *is* computed and published; the invariant's "nothing computes it" sentence needs
re-dating, and the misnamed `chain.eos_to_first_heard_ms` still sits beside it as the
trap it always was.

### 10.3 WHAT THIS DOES **NOT** SETTLE — n=2, and the spread swamps the deltas

Brief 147 Part B's rule was that **a rise of more than ~50 ms on the wire is a
finding, not an expectation**. Against the fabric pair:

- turn 1 is **63–108 ms FASTER**
- turn 2 is **399–444 ms SLOWER**

One in each direction, and the **spread between my own two turns is 508 ms** — larger
than either delta against the baseline. So **no wire conclusion can be drawn or
refuted on these two samples**, and claiming either would be arguing a margin on the
wrong quantity.

What the per-leg chain *does* say is that the difference between my two turns is **not
transport**:

| leg | turn 1 | turn 2 | Δ |
|---|---|---|---|
| `eos_to_first_clause_ms` | 676.6 | 1,011.5 | **+334.9** |
| `eos_to_first_audio_ms` | 1,355.5 | 1,640.7 | +285.2 |
| `second_pass_ms` | 32.2 | 152.8 | +120.6 |
| `audio_ms` | 2,750.7 | 3,487.2 | +736.5 |

The +335 ms is the **engine's first clause** and the +121 ms the second pass; the
longer utterance (4.81 s vs 3.92 s) explains the longer audio. A LAN-vs-fabric
verdict needs a run of turns at one utterance length, not two turns of different
lengths.
