# D9/D10 review package — no deployment

**Intended D9/D10 path:** [OPERATIONAL.md](OPERATIONAL.md) reuses
the owner's existing immutable MTP0 mounts and verifies a stopped Docker
candidate against its captured live configuration. It avoids all staging
and extraction. `live_plan.py`, `boot_actor.py` and `check_live.py` implement
and test that route. **The initial `launcher.patch` is superseded for this
experiment.** It and its checks remain as review evidence; do not apply it
as part of the immutable route. Reboot persistence remains separate and is
not a gate to a supervised planned boot.

Transfer these exact small files for owner qualification: `live_plan.py`,
`boot_actor.py`, `check_live.py`, `OPERATIONAL.md`, and this README. The
owner starts with `capture`, then `create-stopped` and `check-stopped` while
the source keeps running. Only the subsequent announced window may stop,
rename or boot containers. Owner-specific captures and candidate receipts
are generated on that box; never transfer a fixture plan as live input.
Only `live_plan.py` and `boot_actor.py` are operational dependencies, using
the standard library. `check_live.py` is author-test evidence and retains
gx10-2's local recipe/fixture paths; it is not an owner deployment command.
Candidate boot and rollback each run their complete start/watchdog/readiness/
policy sequence in a separate systemd user SERVICE with a log and ceiling.
Neither path starts an engine in the foreground. Watchdog archives use the
window log's parent directory (`log.parent/archive`), explicitly tested.

Stopped-candidate comparison treats only explicit null and false values of
`HostConfig.OomKillDisable` as equivalent. Both mean the OOM killer is not
disabled: [Moby v28.3.3 defaulting](https://github.com/moby/moby/blob/v28.3.3/daemon/daemon_unix.go#L351-L354)
sets a nil value to false. True, missing values, and non-Boolean values
are refused. No other null field is normalized. Capture payloads and source
fingerprints retain their raw values, so existing captures remain valid
only if their source and file receipts still pass the unchanged recheck.
The author fixture now models the owner-reported null-to-false creation
result; 36 offline checks pass. This versioned source reference is not a
claim that the owner runs that Docker version; operational qualification
still belongs to the owner.

## DATED NOTE, 2026-10-03: the harness no longer writes its own evidence

`check_live.py`'s default run is **read-only**. It rebuilds the two
`immutable-live-*.json` files and **compares** them to the records committed
under `bench/model-performance-d9d10/<hostname>/`, exiting non-zero and naming
the differing keys on a disagreement or an absent record; `--regenerate` is the
only path that writes, and it stamps each file with the run and the UTC time
that made it. Before this it ended with two unconditional `write_text(...)`
calls, so every run rewrote both files -- and one run on gx10-2 restated its
committed fixture plan in the post-cutover engine's values before it was
reverted byte-for-byte. [OPERATIONAL.md](OPERATIONAL.md)'s dated ruling of the
same date has the whole reasoning and the output forms.

Two things in this README are re-dated by it, and both are left as written
above because they were true when written:

* "`check_live.py` ... retains gx10-2's local recipe/fixture paths" (above) was
  corrected on 2026-10-03: both boxes' spellings are named in the file and
  tried in order, `D9D10_RECIPE` overrides, and a miss prints every path it
  tried. Before that the harness had never once run on gx10-1.
* "36 offline checks pass" (above) is gx10-2's count in its own revision. On
  gx10-1 the harness records **42** passes and **1 not run** -- this box's
  recipe checkout holds the five generator scripts and none of the nine
  pristine originals, so the generation evidence cannot be reproduced here and
  is recorded as not run with its missing paths named, never manufactured. A
  count quoted without the run that produced it is worth nothing, which is the
  whole reason the files became records.

**A SIXTH FILE NOW SITS IN THIS DIRECTORY, AND IT IS PINNED.** The comparison,
the redaction and the stamp live in `record_gate.py`, which `check_live.py`
imports. **The pinned set is therefore SIX, not the five named above, from
2026-10-03**, and the transfer list above grows by that file: `live_plan.py`,
`boot_actor.py`, `check_live.py`, `record_gate.py`, `OPERATIONAL.md` and this
README.

The reason is the one that decided it: **a pin that covers the importer and not
the imported covers the shell and not the substance**, and the substance here is
the **redactor** -- the one component in this package whose failure prints
Ryan's words into a report. A package verifiable except for its redactor is not
verified where it matters, which is the whole purpose the pins serve for a
transferred package. Pinning was ruled by this tooling's owner; the agent that
added the file recorded the gap and declined to move the pinned set itself,
because which files are pinned is a decision and not a detail, and
`tests/deploy/test_d9d10_pins.py` writes that set down for exactly that reason.
Its `PINNED` constant carries the sixth entry, and its seen-to-fail assertion
(`len(PINNED) == 6`) is what notices a file leaving the set entirely -- invisible
to every other check in that file, because both manifests would still agree with
each other and with disk.

`record_gate.py` is still **not an operational dependency**: `live_plan.py` and
`boot_actor.py` do not import it, so nothing on the owner's boot or rollback path
touches it. It is behaviour of the author-test harness, pinned because that
harness's report is read, and covered by `tests/deploy/test_d9d10_records.py`
inside `make test`.

### LANDING RECIPE: a harness change is not landed until EVERY box has regenerated

**A change to `check_live.py` that moves what it would write is only half
landed when it is committed.** The records live under
`bench/model-performance-d9d10/<hostname>/`, and the harness reads and writes
only under its own hostname (commit `7da5aaf3`) -- so **neither box can
regenerate the other's record.** Landing is therefore per box, and the sequence
is:

1. Commit the harness change on one box, with that box's own two records
   regenerated under `check_live.py --regenerate` in the same change.
2. **On each other box**, from a checkout that holds the change, run
   `python3 deploy/model-performance-d9d10/check_live.py --regenerate` and
   commit the two files it rewrites. Nobody else can do this step for that box.
   The flag is the only writer, and it prints the keys it moved before it
   writes them.
3. Only then is the change landed everywhere.

This was learned the expensive way on 2026-10-03. The new
`tests/deploy/test_d9d10_records.py` was **green on gx10-1, whose record was
current, and red on gx10-2, whose record was the older 36-case one** -- two
failures, 39 differing keys, and a red union receipt for the box that had
changed nothing. Step 2 had no name and so did not happen.

**THE TEST'S SKIP IS WHAT MAKES A LAGGING BOX VISIBLE RATHER THAN BLOCKED.** A
record whose case roster is a different size from the one the running harness
produces is **skipped, not failed**, and the skip **names both counts and the
command** -- "its `immutable-live-checks.json` has 36 cases, the harness
running here produces 43 ... `check_live.py --regenerate`". A box at step 1 of
3 reads as a box at step 1 of 3. It is not red, because it has broken nothing;
it is not silent either, because a bare skip is indistinguishable from a check
that never ran. A record **at the same roster size** that still disagrees is
**red**, which is what the comparison exists for.

### The superseded file is named IN the record, from 2026-10-03

A regenerated record's `regenerated` block carries `note`, `by`, `run`, `at`,
`box`, the `replaced` list of differing keys -- and, from this date,
**`superseded_sha256`: the sha256 of the whole file it overwrote, bytes as they
were on disk.** The key list says *what* moved; the digest says *which file*
moved, so a reader holding the record and a candidate predecessor can
`sha256sum` the candidate and match without consulting git. It is `null` only
for a brand-new record. The digest is taken by `record_gate.compare()` from the
very bytes it read for the comparison and carried to the writer, so it is the
bytes that were replaced and not whatever a later re-read would have found.

**Records regenerated BEFORE this change do not carry the key, and name their
predecessor only in the commit message that replaced them.** gx10-2's two
records, regenerated at `835ba217`, superseded a 36-case blob identified only
as commit `3a9ad747` in that message. They are not retrofitted here: a record
edited to satisfy a later assertion stops being a record, and they are that
box's to regenerate under step 2 above whenever it next does so.

## Historical staging proposal — superseded, evidence retained

This is an unapplied patch, not a replacement launcher. The shared gx10-2
`deploy/qwen38-mia-recreate.sh` is older and is deliberately untouched.
Apply/review only against the supplied D1–D8 source with LF SHA256
`3ac06490d1c79a3b1f8383e9dd83784545796ade618270ee81ebf0e3731c69da`.
The planning owner reports that hash matches gx10-1; this worker did not
inspect gx10-1 or its live argv.

The patch uses `argv.py` beside it. `make_patch.py` refuses a different
base. `check.py` applies `launcher.patch` with zero fuzz to its own tmpfs
replica, never the shared launcher, and exercises only offline paths.

## Proposed profile

Defaults retain the base's MTP-3, seqs-4/batch-2048 profile and D8 loopback.
For the intended MTP-off experiment, explicit overrides are:

```text
MTP_TOKENS=0
MIA_MAX_NUM_SEQS=8
MIA_MAX_NUM_BATCHED_TOKENS=8192
```

Only default MTP3/4/2048, baseline MTP0/4/2048, and proposed MTP0/8/8192
are accepted. The increased pair is indivisible; unsupported numbers fail
before Docker. Logging, priority and internal loopback cannot be disabled
in these reviewed profiles. The staged `.env` COPY receives the two known
line replacements; the pinned recipe itself generates the flags and capture
sizes. MTP0/seqs8 requires captures `[1,2,3,4,5,6,7,8]`. It does not force
block size: **1600 is an expectation pending a boot log**, not an assertion
about a running engine. Context262144, FP8 KV, BF16 Mamba state and the
0.753/96g budget checks stay. Larger activation/capture memory is unmeasured.

The expanded stage defaults to
`/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d9d10`, protecting
the older MTP0 stage. Code mounts must be exact read-only `.py` files below
that persistent stage; symlink escapes and tmpfs/third-party stage roots
are refused. No proposed stage directory is created by the checks.

## Offline reproduction

The supplied review input must be available locally. Normalize CRLF only,
verify the hash above, and put the LF copy at
`/dev/shm/model-performance-d9d10/base.sh`. Then, from Hexapod:

```sh
python3 deploy/model-performance-d9d10/make_patch.py
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check.py
```

The harness runs the patched tmpfs launcher's `DRY_RUN=1
D9_D10_ARGV_ONLY=1` with `D9_D10_INPUT` pointing at a labeled fixture.
The same `parse_written → transform → RUN` array feeds its eventual real
execution. Argv-only exits before preflight, Docker, memory gates or staging;
it is **not** an operational readiness pass. Sentinel commands fail and
record any attempt to call Docker, systemctl or systemd-run.

Each fixture starts at the published smoke `.env`, applies D7's literal
MTP change when requested, and runs the actual `stage_env()` writer against
an owned tmpfs copy (only its persistent-location guard is mocked). It then
parses that env as data and executes the **exact pinned recipe's Build vLLM
args segment**, including native auto-capture generation. The Docker prefix
and 0.753/96g values are historical fixtures; mounts are relocated to the
proposed stage. Full start.sh, its budgets, extraction, patch generation,
Docker heredoc and full staging transaction are **not exercised**. A no-op
writer mutant produces the wrong settings and must fail verification.

## Separate review item: written-command parser

The base `parse_written` sources generated shell in a restricted PATH.
That does not disable shell builtins, redirections or absolute executable
paths. The new externally supplied offline fixtures must be treated as data;
the package therefore replaces this parser with restricted `shlex` parsing,
rejecting substitutions, control operators and likely credential arguments
before output. This is a safety prerequisite for the new offline input mode,
**not a model-performance optimization**. Review that hunk independently.
If it is declined, do not retain the arbitrary fixture-input feature around
the old sourcing parser. Tests cover the recipe's quoting, empty continuation
lines and JSON; broader shell grammar is deliberately unsupported.

## Before any later operational use

Reconcile with the owning worker's actual live argv and qualified current
source. Place helper and patch together; do not apply to the stale gx10-2
launcher or assume the supplied base remains current. Confirm every writer
has stopped. Check all existing containers' mount sources before reusing
any stage; the inherited guard only inspects the named engine, which is
insufficient to prove no other consumer uses it. The dry fixture does not
prove mounted files exist or match a deployed image.

Inherited staging is **not approved** by this patch: start.sh --no-launch
still extracts modules, writes stage files, invokes image-dependent patch
generators and can otherwise act. The pinned recipe's original extraction
does not implement this dispatch's exact-file size-first/tmpfs protocol.
That needs a separate reviewed solution before staging. The `.env` source
must remain authenticated and secret-free; neither tests nor this patch
authorize sourcing arbitrary secret files. No build/download/launch is part
of this package.

Watchdog and restart-policy actor bodies are byte-identical to the supplied
base, checked by source comparison; their runtime behavior was not tested.
The base warns but continues if memwatch cannot start. A later qualification
must address that fail-open path before relying on it, and must retain its
own systemd SERVICE, log, ceiling and scheduled reads. Whole-tree validation,
the three-clause gate, announced outage, rollback and post-SERVE checks are
still required for deployment.

## Reboot-persistent memwatch design only

Replace the transient memwatch service with a reviewed, installed **user
service**, enabled under `default.target` with user lingering verified.
Its executable and patched mount sources must live on persistent storage.
A user unit cannot order itself after the system manager's `docker.service`;
a small wrapper must wait for Docker and the exact expected container
identity with a bounded startup timeout, then supervise memwatch. Do not
use a process-name pattern or start/recreate the engine from the watchdog.

Keep the existing 6/2/10-GiB floors, five samples and 30-second graceful
stop, explicit log/archive paths, separate cgroup and bounded log retention.
The wrapper can wait across ordinary engine absence/recreation, validating
the container identity before each monitoring interval. On memwatch exit 2
(memory trip), persist a trip latch and exit 2; use
`Restart=on-failure` with `RestartPreventExitStatus=2`, so an engine protected
by a deliberate stop is not silently revived. Startup checks must honor the
latch after reboot. Operator restoration clears it only after the cause is
resolved. Do not confuse daemon unavailability with a clean stopped engine.

Container `unless-stopped` restart and watchdog startup have a race at boot.
To guarantee there is never an unmonitored boot, a later lifecycle design
must arrange Docker/container startup under a persistent supervisor that
arms the watchdog first; simply enabling a watcher provides eventual
monitoring, not that guarantee. Decide that lifecycle change explicitly;
do not silently change the policy in this two-knob experiment. Validate a
stand-in reboot, Docker late start, restart, identity replacement, memory
trip/latch, watcher crash, planned stop and restoration. No unit was written,
installed, reloaded or enabled here.
