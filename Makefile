# Hexapod, task 07 Part C.
#
# Four targets, and each does only what task 07 actually did on this box.
# Nothing here starts an engine, downloads a model, or touches the system
# Python: `uv` owns the environment (CLAUDE.md, "Rules for the GX10 session").

# uv lives in ~/.local/bin on gx10-1 and is not always on a non-login PATH.
UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
UNIT_DIR ?= $(HOME)/.config/systemd/user

# Task 09 Part A. The three robot targets are stdlib-only scripts, so they run
# on the box's python3 and do not need `uv sync` to have happened -- a deploy
# has to work before and after the workspace is built.
#   DRY=1     pass --dry-run: print every command, run none.
#   YES=1     pass --yes: skip the confirmation before writing the robot's .env.
#   ARGS=...  anything else (--full-install, --skip-coral, ...; see --help).
# RRROBOT_SSH_KEY is the GX10 key authorised for pollen@10.0.0.43 (task 09,
# "Ryan's parts"); the script's own default (~/.ssh/reachy_robot) is not on
# this box.
PY ?= python3
DEPLOY_DIR := body/deploy
export RRROBOT_SSH_KEY ?= $(HOME)/.ssh/id_ed25519
# Every pytest a recipe starts (test, test-replay, test-clock, precheck, ...)
# runs with the fault handler on, so a SIGSEGV prints the Python stacks and not
# a bare 139 (planning, after the three 139s of 12-03). `tools/test_shards.py`'s
# GATE_ENV sets the same for a shard or clock arm started outside make.
export PYTHONFAULTHANDLER := 1
ROBOT_FLAGS := $(if $(DRY),--dry-run,) $(if $(YES),--yes,) $(ARGS)

.DEFAULT_GOAL := help
.PHONY: help precheck test land-env test-overlay uv-cache-check uv-cache-fill test-orders test-clock test-clock-edge test-clock-span seams test-replay lint shadow shadow-list row-keys row-keys-list models-check models-check-full units-install \
        robot-pull-env robot-deploy robot-rollback robot-build-wheel \
        speech-local speech-remote

help:  ## this list
	@echo "Hexapod make targets:"
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) \
	    | sed 's/:.*## /\t/' | awk -F'\t' '{printf "  %-18s %s\n", $$1, $$2}'

# THE PRE-CHECK (brief 247). `make lint`, then ONE pytest over the span's own
# test files -- the ones it changed, the ones importing a module it changed, and
# the ones NAMING a path it changed (`tools/span_tests.py` picks them and prints
# which of the three matchers chose each). On green it writes
# `.precheck/<tree-id>`, and `tools/four_gates.sh` and `tools/window_receipt.sh`
# REFUSE TO ARM without a marker for the tree they are handed (exit 98).
#
# THE RULE WAS ALREADY IN CLAUDE.md AND NOTHING ENFORCED IT: "a pre-check runs
# EVERY gate the receipt runs", written after gates207, and a receipt could
# still be armed on a tree nobody had linted. What that cost is in the tool's
# own header -- gates246 spent a FULL window (about eighty minutes, Tier A down)
# to report 40 failures in two files its span did not name.
#
# `--repo $(CURDIR)` IS NOT DECORATION: the script derives its own root from
# `BASH_SOURCE`, prints RESOLVED beside HANDED and refuses when they differ, so
# a `make` run from one tree against another tree's tools dies here instead of
# certifying a tree id nobody tested (CLAUDE.md: a tool takes the place it acts
# on as an argument).
# **THE DISCRIMINATING EXIT CODE IS THE SCRIPT'S, NOT THIS TARGET'S**, and that
# is a fact about `make` rather than a choice: a failed recipe exits 2 whatever
# the recipe returned, so `make precheck` tells a caller GREEN from NOT-GREEN and
# nothing finer. `tools/precheck.sh` carries the five (0 green, 1 a red gate,
# 2 refused, 4 an empty set over a code span, 5 a dirty tree); call it directly
# when a chain has to tell them apart, and `tests/test_precheck.py` drives the
# script, never this target, for exactly that reason.
precheck:  ## lint + the span's own tests, then certify this tree for a receipt (247)
	tools/precheck.sh --repo $(CURDIR) $(if $(BASE),--base $(BASE),)

# THE ROW-KEYS LINT RUNS FIRST (task 36 Part J.2). It is an AST pass over
# fourteen registered files -- 0.12 s measured on gx10-1, 2026-09-14 -- and it
# needs no fixture, so it fails before pytest has finished collecting. That is
# the point: the fault it closes is a reader naming a key no writer writes, and
# such a reader passes every test it has. `make row-keys` runs it alone;
# `make row-keys-list` prints the registry, the surfaces each file is checked
# against, and the keys that are declared but deliberately NOT linted.
#
# AND WHAT `make test` DOES NOT RUN. The SEV detector's tests need `cv2`,
# which is in the deployed unit's `uv run --with` overlay and deliberately NOT
# in this workspace's venv (`deploy/perception.service:193`). Under plain
# `make test` `tests/rules/test_perception_sev.py` SKIPS, naming the command it
# needs -- so it is a green run that exercised none of it, which is the shape
# of task 35's two replays that "passed" from the bare venv. `make test-overlay`
# is that command; run it when perception changes.
# **THE `live` SET IS DESELECTED BY NAME, IN EVERY MODE** (task 204, after
# gx10-1's gates191d). Until 2026-10-16 nothing deselected it: the 11 `live`
# tests SKIPPED THEMSELVES when the tier was down, and a FULL receipt stops
# Tier A before its gates, so they had never run inside one (162). LIGHT does
# not stop the engine -- so under LIGHT the same `make test` RAN them, against
# the robot's serving engine, and wrote their output into the tracked tree.
#
# Two defects in one fixture: a receipt that certifies a DIFFERENT SET
# depending on which mode it happens to run in, and a receipt that sends
# requests to the live engine as a side effect of certifying a tree. Named by
# the marker rather than left to each test's own skip, because a skip is a
# property of the box at that instant and a deselection is a property of the
# command -- and only the second makes LIGHT and FULL certify the same set.
#
# `make test-live` is how the set is run on purpose, with the engine up, which
# is what 162 ruled: "a landing that touches a live test's subject runs the
# `live` set by hand with the engine UP in the publish step line".
# **`-rs` ON BOTH INVOCATIONS (brief 280 step 5, 2026-10-25).** The perception
# rule says "a receipt NAMES skipped gates and why"; gates274 ran both of these
# under `-q` with no `-rs`, so the skip COUNTS (16 and 2) went into the record
# and the skip NAMES did not -- the rule met by count only, which is the
# figure-without-its-subject shape. A hand `--collect-only` afterwards is
# another process and not the gate. Measured here 2026-10-26: under one `-q`,
# `-rs` adds one `SKIPPED [n] <file>:<line>: <reason>` line per skip reason,
# including the single entry a column-0 `importorskip` leaves for a file that
# collected NOTHING -- which is the only line an uncollected file ever prints.
# It costs nothing and no instrument reads it: `tools/four_gates.sh` anchors on
# `^FAILED `, `^ERROR `, `N deselected` and the summary line, none of which
# `SKIPPED [` can match.
#
# **`REPLAY_GATE=0` OMITS THE SECOND INVOCATION, AND IT IS THE RECEIPT'S LIGHT PATH
# THAT PASSES IT** (brief 283 step 5, broadened 2026-10-29 from gx10-1's finding in
# results 294 part 6.4). The replay arm competes with the live engine for the one GPU:
# a FULL receipt stops the engine first and a LIGHT receipt stops nothing, so under
# LIGHT any span could red on a CUDA allocation failure it did not cause -- gates294
# went red exactly that way (two GPU arms outside a tools-only span, one SIGSEGV 139,
# 20 of 20 in-window NVRM `NV_ERR_NO_MEMORY` lines, Tier A up). The NVRM lines are the
# replay arm's own detector and never evidence about the engine.
#
# Nothing replay-relevant loses its replays: `tools/receipt_mode.py` sends every
# `perception/` path AND every replay-marked test to FULL, where the engine is down by
# design, so a span that reaches LIGHT is a span the replay arm has nothing to say
# about. `four_gates.sh` prints the omitted set BY COUNT, which is why the else branch
# COLLECTS the set instead of merely naming it: an omission with no number is the same
# sentence whether 6 tests or 0 were held back, and a marker that silently stopped
# matching would read as a clean receipt. `--collect-only` imports and does not run, so
# it touches no GPU (measured on gx10-1 2026-10-29: 6 of 10,796 in 3.78 s).
#
# The DEFAULT IS 1: a bare `make test` by hand is the full thing, and only a caller who
# has declared why drops an arm.
REPLAY_GATE ?= 1
# 776: THE SUITE IN SHARDS=N PROCESSES AT ONCE (`tools/test_shards.py`): the test
# FILES split N ways by the kept timings (`tools/test_shard_timings.json`), each
# shard its own pytest with its own basetemp and TMPDIR, the outcomes summed and the
# sum held to ONE collection's count (a truncated run also exits 0). SHARDS=1 is the
# one-process run this replaced, unchanged. UNSET, THE COUNT IS THE BOX'S MEMORY'S:
# min(12, (MemAvailable - 8 GiB) / 1.4 GiB), at least 1, read when the run starts and
# printed as its first line (12 was the fastest of 4/8/12 on gx10-2; gx10-1 with Tier
# A up has ~18.5 GiB free and gets 7). An explicit SHARDS=N above that cap is lowered
# to it and says so. A red only a sharded run shows is a cross-file
# leak: the test is fixed, never pinned to a shard. SHARD_TIMINGS_OUT=<path> writes
# this run's per-file seconds there (merged over the kept file): how the kept file is
# refreshed, deliberately, never as a side effect of a gate.
SHARDS ?=
SHARD_ARGS = $(if $(SHARDS),--shards $(SHARDS)) $(if $(SHARD_TIMINGS_OUT),--write-timings $(SHARD_TIMINGS_OUT))
test:  ## the row-keys lint, the suite (SHARDS=N processes at once; SHARDS=1 is one), then the replay gate ALONE (REPLAY_GATE=0 omits it)
	$(UV) run python tools/row_keys_lint.py
	if [ "$(SHARDS)" = 1 ]; then \
	    $(UV) run pytest -q -rs -m "not replay and not live"; \
	else \
	    UV="$(UV)" $(PY) tools/test_shards.py $(SHARD_ARGS) -- -q -rs -m "not replay and not live"; \
	fi
	@if [ "$(REPLAY_GATE)" = 1 ]; then \
	    echo "--- the replay gate, alone: nothing else in the suite is live ---"; \
	else \
	    echo "--- the replay gate OMITTED: REPLAY_GATE=$(REPLAY_GATE) (283 step 5)."; \
	    echo "--- Its SIZE, collected and NOT run, so the omission carries a count:"; \
	fi
	@if [ "$(REPLAY_GATE)" = 1 ]; then \
	    $(UV) run pytest -q -rs -m replay; \
	else \
	    $(UV) run pytest -q -m replay --collect-only; \
	fi

test-live:  ## the `live` set, ON PURPOSE, with the engine up (task 204 / 162)
	@echo "--- the live set: these SEND REQUESTS to the serving engine ---"
	$(UV) run pytest -q -m live --live

# 647: THE OVERLAY RESOLVES OFFLINE, FROM THE BOX'S uv CACHE. gates638c2 lost
# this stage to a dropped uplink: `uv run --with` revalidated the index page at
# pypi.org and died on "dns error ... Temporary failure in name resolution". A
# gate needs no internet; `make uv-cache-check` (the gate's first seconds)
# proves the cache holds what this line and the body-wheel test need, and
# `make uv-cache-fill` is the one command that fills it, run while online.
OVERLAY_PIN := opencv-python-headless==5.0.0.93
test-overlay:  ## the tests that need perception's cv2 overlay (task 42 Part B), offline from the uv cache (647)
	$(UV) run --offline --with $(OVERLAY_PIN) pytest -q \
	    tests/rules/test_perception_sev.py

# 647: EVERY PIECE THE OFFLINE STAGES NEED, CHECKED BY DOING EXACTLY WHAT THEY DO,
# offline, into a temporary directory: the body wheel's isolated build (its
# `hatchling` backend, as `tests/body/test_shell_packaging.py` builds it), the
# overlay's `--with` resolution (as `test-overlay` resolves it), and the
# perception replay's `--with` overlays (as `tests/replay/test_perception_gate.py`
# resolves them, read out of `deploy/perception.service` the same way). An exact
# rehearsal and not a reading of uv's cache layout, which changes between uv
# versions. `UV_CACHE_WHEEL`, `UV_CACHE_OVERLAY` and `UV_CACHE_REPLAY` pick the
# pieces a receipt's gates will use (four_gates.sh sets them per mode and phase).
# The replay overlays are NOT APPLICABLE on a box with no recordings under
# `REPLAY_ARCHIVE`: the replay arms skip there before they call uv. One
# `uv-cache: MISSING <piece> (...) -- <uv's own reason>` line per gap; exit 1 if
# any. No retry, no mirror: a gap is filled by `make uv-cache-fill` online.
REPLAY_WITH := $(strip $(shell grep -m1 '^ExecStart=.*perception-tick' deploy/perception.service 2>/dev/null | grep -o -- '--with [^ ]*' | tr '\n' ' '))
REPLAY_ARCHIVE ?= $(HOME)/bench-archive/31
UV_CACHE_WHEEL ?= 1
UV_CACHE_OVERLAY ?= 1
UV_CACHE_REPLAY ?= 0
uv-cache-check:  ## 647: the uv cache holds what the offline stages resolve; MISSING lines and exit 1 if not
	@tmp=$$(mktemp -d); rc=0; \
	why() { tr '\n' ' ' <"$$1" | tr -s ' ' | grep -oE '[A-Za-z0-9_.=-]+ (was not found in the cache|needs to be downloaded from a registry)' | head -1; }; \
	if [ "$(UV_CACHE_WHEEL)" != 1 ]; then \
	    echo "uv-cache: wheel build NOT CHECKED (UV_CACHE_WHEEL=$(UV_CACHE_WHEEL): this receipt builds no body wheel)"; \
	elif $(UV) build --offline --wheel --out-dir $$tmp/wheel body >$$tmp/build.log 2>&1; then \
	    echo "uv-cache: OK body wheel build (hatchling, offline)"; \
	else \
	    echo "uv-cache: MISSING hatchling (the body wheel's build backend) -- $$(why $$tmp/build.log)"; \
	    sed 's/^/  build: /' $$tmp/build.log | tail -6; rc=1; \
	fi; \
	if [ "$(UV_CACHE_OVERLAY)" != 1 ]; then \
	    echo "uv-cache: overlay NOT CHECKED (UV_CACHE_OVERLAY=$(UV_CACHE_OVERLAY): this receipt runs no test-overlay)"; \
	elif $(UV) run --offline --with $(OVERLAY_PIN) python -c 'import cv2' >$$tmp/overlay.log 2>&1; then \
	    echo "uv-cache: OK overlay $(OVERLAY_PIN) (offline)"; \
	else \
	    echo "uv-cache: MISSING $(OVERLAY_PIN) (the test-overlay cv2) -- $$(why $$tmp/overlay.log)"; \
	    sed 's/^/  overlay: /' $$tmp/overlay.log | tail -6; rc=1; \
	fi; \
	if [ "$(UV_CACHE_REPLAY)" != 1 ]; then \
	    echo "uv-cache: replay overlays NOT CHECKED (UV_CACHE_REPLAY=$(UV_CACHE_REPLAY): this receipt runs no replay arm)"; \
	elif [ ! -d "$(REPLAY_ARCHIVE)" ]; then \
	    echo "uv-cache: replay overlays NOT APPLICABLE (no recordings at $(REPLAY_ARCHIVE): the replay arms skip before they call uv)"; \
	elif [ -z "$(strip $(REPLAY_WITH))" ]; then \
	    echo "uv-cache: MISSING replay-overlay-specs (no --with on deploy/perception.service's perception-tick ExecStart)"; rc=1; \
	elif $(UV) run --no-sync --offline $(REPLAY_WITH) python -c pass >$$tmp/replay.log 2>&1; then \
	    echo "uv-cache: OK replay overlays $(strip $(REPLAY_WITH)) (offline)"; \
	else \
	    r=$$(why $$tmp/replay.log); \
	    echo "uv-cache: MISSING $${r%% *} (the perception replay overlays: $(strip $(REPLAY_WITH))) -- $$r"; \
	    sed 's/^/  replay: /' $$tmp/replay.log | tail -6; rc=1; \
	fi; \
	rm -rf "$$tmp"; exit $$rc

uv-cache-fill:  ## 647: ONLINE, put the wheel build's, the overlay's and the replay overlays' pieces into the uv cache
	@tmp=$$(mktemp -d); \
	$(UV) build --wheel --out-dir $$tmp/wheel body && \
	$(UV) run --with $(OVERLAY_PIN) python -c 'import cv2' && \
	{ [ ! -d "$(REPLAY_ARCHIVE)" ] || $(UV) run --no-sync $(REPLAY_WITH) python -c pass; }; rc=$$?; \
	rm -rf "$$tmp"; exit $$rc

# WHAT `make test` CANNOT TELL YOU: whether the tests are independent of each
# other. `make test` runs them in the one order pytest happens to collect, and
# a green run in that order says nothing about a test that only passes because
# the file before it left a loop holding a task, a socket open, a singleton set
# or a clock patched. Task 97's three remaining intermittents (prefix warm,
# wsclient, the voice-protocol flush) were one such defect, and the receipt
# Part B.2 asked for was the whole tree green in three DIFFERENT orders. This
# target is that receipt as a command instead of something somebody did by hand
# (task 97 D.2).
#
# THE SHUFFLE IS AT MODULE GRANULARITY, each file's own order kept intact
# (tools/pytest_order_shuffle.py). Cross-FILE leakage is the defect class; a
# full intra-file shuffle would additionally break tests that legitimately
# share a module-scoped fixture, and those failures would not be real.
#
# NO NEW DEPENDENCY. `pytest-randomly` and `pytest-random-order` are both
# absent and CLAUDE.md forbids `uv sync --all-extras` on a box serving the
# brain, so the shuffler is one stdlib file under tools/ loaded with
# `-p pytest_order_shuffle` off PYTHONPATH: no conftest.py change, no package,
# nothing installed.
#
# THE COLLECTION-COUNT CHECK IS PART OF THE TARGET, and it is the part that
# makes the receipt honest: A TRUNCATED COLLECTION ALSO EXITS 0. If a
# reordering ever dropped items, three green runs would prove nothing. So an
# unshuffled `--collect-only` is taken first as the baseline (6152 tests in 208
# files on 2026-09-24), and every order is measured against it TWICE: the
# plugin is handed the baseline's numbers and refuses the run at collection
# time, so a mismatched order costs two seconds instead of six and a half
# minutes; and the driver compares the count the run actually wrote, so an
# order that wrote no count at all fails too rather than pass by saying
# nothing. `make test-orders DROP=1` is that check being SEEN TO FAIL, in about
# five seconds; run it if you ever doubt the check is wired up.
#
# A COUNT MISMATCH HAS TWO CAUSES and `git status` tells them apart: the
# reordering dropped items, or a test file was added or removed under the run.
# The second is not hypothetical -- it happened on the first drive of this
# target, 2026-09-24 23:06:03Z, when a concurrent agent added a test file four
# minutes into order 1. A receipt is taken on a tree nobody is writing to.
#
# EVERY ORDER IS REPLAYABLE. Each order's seed is fresh, printed before its run
# and again in the summary, and a failing order comes back with
# `make test-orders ORDERS=1 SEEDS=<the seed>`. The env var the plugin reads is
# PYTEST_ORDER_SEED, so one file can be re-run in a failing order by hand:
# `PYTEST_ORDER_SEED=<seed> PYTHONPATH=tools uv run pytest -p
# pytest_order_shuffle tests/<file>.py`.
#
# IT RUNS THE WHOLE TREE EACH TIME, because that is what the receipt is: a
# subset cannot show cross-file leakage from the files it left out. Three whole
# orders cost about 19 minutes on gx10-1 (372.8, 377.4 and 379.8 s, measured
# 2026-09-24 23:22-23:41Z with the GPU between 3 and 14 percent; the crop
# budget's margin depends on what the GPU is doing, task 97 Part C, so each
# order prints utilisation and power before and after itself). Narrow it with
# ARGS when you are chasing one file rather than taking a receipt.
#
#   make test-orders                     3 fresh orders, whole tree, ~19 min
#   make test-orders ORDERS=5            five of them
#   make test-orders ORDERS=1 SEEDS=123  one named order (the replay)
#   make test-orders COLLECT_ONLY=1      collect each order, ~5 s: the machinery
#   make test-orders DROP=1              the count check, SEEN TO FAIL, ~5 s
#   make test-orders ARGS="tests/contract"   a subset (NOT a receipt)
#
# The row-keys lint is deliberately NOT run here: `make test` owns that, this
# target owns the orders, and running it three more times tells you nothing.
ORDERS ?= 3
test-orders:  ## the whole tree N times in N different module orders, counts checked (task 97 D.2)
	UV="$(UV)" $(PY) tools/test_orders.py --orders $(ORDERS) \
	    $(if $(SEEDS),--seeds "$(SEEDS)",) \
	    $(if $(DROP),--drop $(DROP),) \
	    $(if $(COLLECT_ONLY),--collect-only,) -- -m "not replay and not live" $(ARGS)
	@if [ "$(REPLAY_GATE)" = 1 ]; then \
	    echo "--- the replay gate, alone, after the orders ---"; \
	    $(UV) run pytest -q -m replay; \
	else \
	    echo "--- the replay gate OMITTED after the orders: REPLAY_GATE=$(REPLAY_GATE) (421: it runs in the window, \`make test-replay\`)"; \
	fi

# 421: THE REPLAY ARMS, AND NOTHING ELSE -- THE ONLY GATES A FULL RECEIPT RUNS WITH
# THE ENGINE STOPPED. `make test` and `make test-orders` each end in one replay
# invocation, and on gx10-1 those two invocations are the whole reason the engine
# is stopped (the SIGSEGV / NV_ERR_NO_MEMORY family; `tools/receipt_mode.py`
# trigger 2). Until 421 a FULL window held all four gates -- about 107 minutes on
# 2026-11-09 (test 15, orders 46, clock 45) -- for two invocations of about 80 s
# each (results 275: 73.90 s and 88.74 s on gx10-1). So the window phase of a
# FULL receipt (`tools/four_gates.sh --phase window`) runs THIS target alone,
# with the engine down, and the engine-free phase runs `test` and `test-orders`
# with `REPLAY_GATE=0` and `test-clock` (which never collected the replay set)
# with the engine LIVE. Both invocations are kept, in the order the two gates ran
# them, so the window loses none of the coverage it used to give: the first is
# `make test`'s, the second `make test-orders`'s "after the orders". `-rs` on both,
# so the skip NAMES reach the receipt (brief 280 step 5).
test-replay:  ## the replay arms ALONE, twice, as test and test-orders ran them: the window's only gate (421)
	@rc=0; \
	echo "--- the replay gate, alone (make test's invocation) ---"; \
	$(UV) run pytest -q -rs -m replay || rc=1; \
	echo "--- the replay gate, alone (make test-orders' invocation, after the orders) ---"; \
	$(UV) run pytest -q -rs -m replay || rc=1; \
	exit $$rc

row-keys:  ## the row-keys lint alone (task 36 Part J.2)
	$(UV) run python tools/row_keys_lint.py

row-keys-list:  ## what the row-keys lint checks, and where its line is drawn
	$(UV) run python tools/row_keys_lint.py --list

# THE SHADOW LINT RUNS BESIDE RUFF (task 112 C.7), and it is here rather than in
# `make test` because it is a lint: an AST pass over the same 476 files ruff
# reads, whose exclude list it takes FROM `pyproject.toml` so the two cannot
# drift. It closes a fault none of ruff's four candidate rules sees -- PLW2901
# (enabled), PLR1704, B020 and A001 all read zero on the shape -- a `for`,
# `with` or `except` target that rebinds a name the enclosing scope still needs.
# Its first whole-tree run found one live defect in the brain's voice path.
# `make shadow` runs it alone; `make shadow-list` prints the tree it reads and
# the four shapes it deliberately does not catch.
lint:  ## ruff, the shadowing lint (112 C.7), then the record check (179)
	$(UV) run ruff check .
	$(UV) run python tools/shadow_lint.py
#: TASK 179, LAST and inside `lint` on purpose: `tools/four_gates.sh` and
#: `tools/push_gate.sh` both call `make lint`, so they inherit this with
#: nothing added to either -- a direct call in a gate script would be a second
#: place to keep it, and the one that would go stale. Stdlib, no tree imports,
#: under a second: it runs in gate 1 of every receipt on both boxes.
	$(UV) run python tools/record_check.py

# THE CLOCK SWEEP (task 112 C.10/C.11). Three whole suites, so it is NOT a push
# gate: run it before any publish that touches a TTL, a linger or a window, and
# on a quiet stretch otherwise. Its docstring names the five artefact failures
# (tests asserting the age of a file they created) so nobody files those as
# findings, and the three offsets exist because one offset probes only windows
# shorter than itself.
# EVERY OFFSET PRINTS ITS OWN VERDICT, and the target exits non-zero if any of
# them failed. The first draft piped `-q` output through a grep for `FAILED` and
# `passed`, and `-q` prints NEITHER on a clean run: a green sweep produced no
# output at all, which is indistinguishable from a sweep that never ran. Silence
# is not success -- the rule this repo already has for a monitor's filter, in a
# make target.
#
# `-m "not replay"`, AND NO SECOND `-m replay` RUN. This was the only target in
# the tree that collected the replay gate (pyproject.toml:73: "run ALONE"),
# where `test` and `test-orders` both split it out into an invocation of its
# own. THE CLOCK SWEEP HAS NOTHING TO SAY ABOUT THE REPLAY: the replay child's
# clock is the recording's file times by design (`perception/tick.py`'s
# "THE CLOCK IS THE FILE TIMES AND NOTHING ELSE" -- `ReplayClock` is handed to
# ingest, tick, the stages and wall, and every rule in `replay.py::assert_rules`
# works off `row["t"]`), so the in-process shift plugin cannot reach it and
# SHOULD NOT: shifting it would break what the replay asserts. What the sweep
# did instead was load the real detector three more times and import the box's
# own weather as a calendar finding -- on 2026-10-02 it went red on a GPU
# decoder transient (`nvjpeg error #5 (allocator failure)`, one added stderr
# line, child exited 0) caught by task 113's stderr guard, a true finding about
# this box and nothing to do with the clock. `test` and `test-orders` already
# run the gate alone; tripling its model loads inside a 20-minute sweep is what
# this removes.
#
# `PYTHONPATH=tools:$$PYTHONPATH`, APPENDED, NEVER ASSIGNED. The bare
# `PYTHONPATH=tools` replaced the caller's PYTHONPATH, and the venv's four
# `.pth` files point at the LIVE tree, so from a worktree this target ran the
# worktree's tests against /home/ryan/Repos/Hexapod's packages: every worktree
# clock-gate result taken before 2026-10-02 is void, and a new name in a
# worktree's diff died at collection with zero tests run, which makes the five
# artefact failures look as if they had stopped failing.
#
# `--tb=line` IS FOR LEGIBILITY AND IS NOT A RESPONSE TO A FAILURE OF THIS GATE.
# It is the standing rule, already recorded: CLAUDE.md (the clock-sweep
# paragraph) -- "the clock sweep's `--tb=no -q` discards the assertion message
# of a genuine clock-sensitive red (a `== 1` on a keyframe count that could be
# 0 or 2, unknowable from the log; task 135 Part B's receipt, 2026-10-03), so
# the sweep runs with `--tb=line`". That is the case for it: a red whose CAUSE
# is unrecoverable from the log costs a whole 20-minute sweep to re-read.
# This gate meanwhile is green and its EXPECTED STATE IS FIVE FAILURES PER
# OFFSET, so the same flag also serves the re-derivation that `--check`'s stale
# half exists to force: `line` gives one `path:lineno: message` per failure,
# which is what re-deriving the ARTEFACTS list needs and all of it.
#
# IT DOES NOT REACH THE VERDICT, verified rather than assumed (2026-10-03).
# `tools/pytest_clock_shift.py`'s `check()` collects test ids from lines that
# `startswith(("FAILED ", "ERROR "))` AT COLUMN 0. Measured: at this repo's
# verbosity (`addopts` already carries `-q`, so the `-q` below is the SECOND
# one) `--tb=line` adds a `FAILURES` header, `E   `-prefixed repr lines, and
# `path:lineno:` lines -- none at column 0 with those two words. An assertion
# message containing a literal `FAILED tests/x.py::test_y` was driven through
# it: pytest indents the continuation by six spaces, so it cannot be read as a
# test id. `tests/test_clock_shift.py` keeps that case.
#
# THE `tail -1` ECHO IS GONE, and this is the change to argue about. At
# verbosity -2 pytest prints no stats line, so the log's last line was the LAST
# OF THE FIVE EXPECTED `FAILED` LINES -- one arbitrary expected failure, with no
# verdict and no count, echoed into the receipt as if it were news. That is the
# shape of the `tail -3` that cut six failures to three on this box on
# 2026-10-01. The verdict is the next line either way: `--check`'s own
# `OK: the 5 known artefacts and nothing else`. It is NOT replaced by a
# `grep -c '^FAILED '`, because an anchored FAILED count is the wrong instrument
# here -- it reads 5 both when the five artefacts fail and when five OTHER tests
# do. What replaces it names the log, so the reader knows where the newly
# legible lines are.
#
# 348: `CLOCK_TESTS` NARROWS THE RUN TO NAMED TEST FILES and `CLOCK_LOG` moves the
# per-offset logs, which is how `tools/push_gate.sh --land` runs the shift over a
# LIGHT span's own test files (`test-clock-span`) without a second spelling of
# this loop and without writing over a FULL receipt's `/tmp/test-clock.*` logs.
# A narrowed run passes its files to `--check`, which then expects only THOSE
# files' artefacts; the default (`tests/`) is the whole suite and expects all.
CLOCK_TESTS ?= tests/
CLOCK_LOG ?= /tmp/test-clock
# 661b (F): THE SEAM SET, FOUND NOT LISTED (661b-2). `tools/seams.py` scans
# tests/**/test_*.py when it runs and takes every file whose own source reads the
# product's source or prompts (ast.parse, getsource, a path under a src tree,
# prompts/ or docs/, a registry or census import), every contract / census /
# seam file, and the census- and SHAPE-named tests in the rest; it prints the
# file count, and this the wall time. A red land on a test it missed is fixed by
# widening its pattern, never by naming the file. A build is handed back BUILT
# only after its subagent ran this plus its own targeted tests
# (docs/rules/worker-conduct.md rule 5). Not a push gate.
seams:  ## 661b: every test that reads the product's source (the BUILT handback's set)
	@t0=$$(date +%s); ids=$$($(UV) run python tools/seams.py --count) || exit 1; \
	$(UV) run pytest -q -p no:randomly -m "not replay and not live" $$ids; rc=$$?; \
	echo "seams: wall $$(( $$(date +%s) - t0 )) s, exit $$rc" >&2; exit $$rc

# 661b (D): THE EDGE ARM, run by `test-clock` after its three offsets and alone as
# `test-clock-edge`. NARROWED: `tools/pytest_clock_shift.py --edge-select` greps
# CLOCK_TESTS (default tests/) for the day helpers and the 04:00 boundary when the
# arm runs, and only those files run. Collection is at +30 days; at
# `pytest_collection_finish` the plugin moves "now" to one second before the next
# 04:00 local (America/Vancouver), and the run steps across it -- the turnover
# between a file's import and its tests that took test_535_timers red (71f832ad).
# An empty selection (a span with no such file) runs nothing and says so.
test-clock-edge:  ## 661b: the day-helper tests stepping across 04:00 local at +30 days
	@echo "=== edge: 1 s before 04:00 local at +30 days, stepping across it ==="; \
	files=$$(PYTHONPATH=tools:$$PYTHONPATH $(UV) run python tools/pytest_clock_shift.py \
	    --edge-select $(CLOCK_TESTS)); \
	if [ -z "$$files" ]; then echo "  edge arm: none of these files touches a day helper or 04:00"; exit 0; fi; \
	echo "  edge arm: $$(printf '%s\n' $$files | wc -l) file(s); log $(CLOCK_LOG).edge.log"; \
	PYTEST_CLOCK_SHIFT_DAYS=30 PYTEST_CLOCK_EDGE=1 PYTHONPATH=tools:$$PYTHONPATH \
	    $(UV) run pytest -p pytest_clock_shift -p no:warnings \
	    --tb=line -q -q -m "not replay and not live" $$files > $(CLOCK_LOG).edge.log 2>&1; \
	grep -m1 '^clock-edge: collected' $(CLOCK_LOG).edge.log \
	    || { echo "  edge arm: the log has no clock-edge line, so the clock was NOT moved"; exit 1; }; \
	$(UV) run python tools/pytest_clock_shift.py --check $(CLOCK_LOG).edge.log --files $$files

# 776: THE ARMS AT ONCE (`tools/clock_arms.py`; 804 added the night arm). +30, +180, +400 and the edge
# arm were four runs of the same files in series; they share nothing but the files,
# so they are four processes started together, each with its own log
# ($(CLOCK_LOG).<arm>.log) and its own `--check` verdict, printed after all four end
# in the order the serial loop printed them. 804: EVERY ARM IS SHARDED through
# `make test`'s runner (`tools/test_shards.py`: one collection, the count held, the
# offset set on each shard), and the shards of the arms at once share ONE MemAvailable
# cap (`clock_arms.allot`): short of memory the arms run fewer at once, down to one
# after another, and the plan line says how many and why. CLOCK_SHARDS=N is a per-arm
# ceiling (0, the default: sized from memory). A red in any arm is the gate's red, its
# unexpected test ids under `clock arm <arm> RED`. `test-clock-edge` still runs the
# edge arm alone.
CLOCK_SHARDS ?= 0
test-clock:  ## +30, +180, +400 days, the 04:00 edge and the 01:30 night arm AT ONCE (776, 804); CLOCK_TESTS= narrows it (348)
	@UV="$(UV)" $(PY) tools/clock_arms.py --log $(CLOCK_LOG) --shards $(CLOCK_SHARDS) $(CLOCK_TESTS) \
	    -- -p pytest_clock_shift -p no:warnings --tb=line -q -q -m "not replay and not live"

# 776: A FULL RECEIPT'S CLOCK GATE IS THE SPAN'S, as a LIGHT land's has been since 348:
# `make test-clock` over the test files `tools/span_tests.py` says the span reaches
# (merge-base with origin/main). The WHOLE-TREE sweep and `test-orders` run in the
# 09:30Z nightly on gx10-2 against origin/main (`tools/nightly_receipt.sh`). No file
# reached prints so and runs nothing; an unreadable span is a red (exit 21's rule).
test-clock-span:  ## 776: test-clock over the span's own test files (FULL's clock gate)
	@reached=$$(mktemp "$${TMPDIR:-/tmp}/clock-span.XXXXXX") || exit 1; \
	PYTHONPATH= $(PY) -B tools/span_tests.py --repo $(CURDIR) --reached-out "$$reached" >/dev/null 2>&1; rc=$$?; \
	files=$$(paste -sd' ' "$$reached"); rm -f "$$reached"; \
	case $$rc in 0|4) ;; *) echo "test-clock-span UNMEASURED: span_tests.py exited $$rc"; exit 1 ;; esac; \
	if [ -z "$$files" ]; then echo "test-clock-span none -- no test file is reached by this span, so nothing ran"; exit 0; fi; \
	echo "test-clock-span: $$(printf '%s\n' $$files | wc -l) test file(s) this span reaches"; \
	$(MAKE) --no-print-directory test-clock CLOCK_TESTS="$$files" CLOCK_LOG="$(CLOCK_LOG)"

# 821: A FULL RECEIPT OF A SPAN THAT TOUCHES THE LAND PATH runs these files ONCE
# MORE under the land's environment (`tools/gate_room.sh` gate_test_env land, which
# sets TEST_SHARDS_LOAD_RERUN as `push_gate.sh --land` does): `four_gates.sh` names
# them in LAND_ENV_TESTS. Never the whole suite: an empty list is a red, not a run.
land-env:  ## 821: LAND_ENV_TESTS= under the land's environment (four_gates.sh sets both)
	@if [ -z "$(strip $(LAND_ENV_TESTS))" ]; then echo "land-env: LAND_ENV_TESTS is empty -- nothing named, so nothing is run"; exit 2; fi
	@echo "land-env: $(words $(LAND_ENV_TESTS)) file(s) under TEST_SHARDS_LOAD_RERUN=$${TEST_SHARDS_LOAD_RERUN:-<unset>}"
	$(UV) run pytest -q -rs $(LAND_ENV_TESTS)

shadow:  ## the shadowing lint alone (task 112 C.7)
	$(UV) run python tools/shadow_lint.py

shadow-list:  ## the tree it reads, and the shapes it does not catch
	$(UV) run python tools/shadow_lint.py --list

models-check:  ## deploy/check-models.sh -- every model file present, right size
	deploy/check-models.sh

models-check-full:  ## ... and re-hash all 35.4 GiB (~25 s)
	deploy/check-models.sh --full

# Part A of task 07 installs and debugs the units by hand. This target is the
# mechanical copy only: it does NOT enable, start, or edit anything, and it
# does not run `loginctl enable-linger`. Read each unit's header before you
# start it -- the start order is tier-a, tier-b, tts, each gated on the
# previous one's /health (deploy/models.md).
#
# THE LOG DIRECTORY IS CREATED HERE (task 19 Part A.3, from task 17's finding
# on the second box). Every unit in deploy/ writes StandardOutput=append: into
# ~/.local/state/hexapod/log, and systemd OPENS THAT FILE BEFORE it runs the
# first ExecStartPre -- so each unit's own `mkdir -p` cannot create its own log
# directory, and on a box where the directory has never existed the first start
# dies with status=209/STDOUT (measured in task 07 on the TTS unit; hit again
# bringing gx10-2 up in task 17). One line here, before the copy, so a clean
# box's first start does not need the mkdir the unit headers ask for by hand.
#
# THE ABSOLUTE REPO PATH IS REWRITTEN INTO THE COPY (task 19 Part A close).
# The committed units carry ONE absolute path, gx10-1's checkout, on their
# WorkingDirectory and Exec* lines -- systemd expands no `~`, resolves no
# relative path, and %h only ever gets as far as the home directory, which is
# not where a checkout necessarily lives (gx10-2's is /home/ryan/repos/Hexapod,
# lower-case). So the units in git stay literal and readable, and the COPY that
# lands in $(UNIT_DIR) has $(UNIT_REPO_PATH) replaced with $(CURDIR) -- the
# repo this `make` was run from -- on those lines only. Documentation= lines
# and comments are left as written: they are prose about this repo, and
# systemd never opens them. Installing from a checkout at the committed path
# (this box) is a no-op substitution. Pinned by
# tests/deploy/test_unit_barriers.py, which installs into a temp directory from
# a temp checkout at a DIFFERENT path and reads the result.
UNIT_REPO_PATH ?= /home/ryan/Repos/Hexapod
INSTALLED_UNITS := $(patsubst deploy/%,$(UNIT_DIR)/%,$(wildcard deploy/*.service))

units-install:  ## copy deploy/*.service to ~/.config/systemd/user (repo path -> $(CURDIR)) and daemon-reload
	mkdir -p $(HOME)/.local/state/hexapod/log
	mkdir -p $(UNIT_DIR)
	cp -v deploy/*.service $(UNIT_DIR)/
	sed -i -E '/^(WorkingDirectory=|Exec[A-Za-z]*=|[[:space:]])/s|$(UNIT_REPO_PATH)|$(CURDIR)|g' $(INSTALLED_UNITS)
	systemctl --user daemon-reload
	@echo "Units copied to $(UNIT_DIR); their WorkingDirectory/Exec paths say $(CURDIR). Nothing was enabled or started."

# --- task 09 Part A: the robot ----------------------------------------------

robot-pull-env:  ## scp the robot's live .env into body/env (read-only on the Pi)
	$(PY) $(DEPLOY_DIR)/robot_env.py $(if $(DRY),--dry-run,) $(ARGS)

robot-deploy:  ## build + deploy the Pi app, then write the merged .env (DRY=1 first)
	$(PY) $(DEPLOY_DIR)/robot_deploy.py $(ROBOT_FLAGS)

robot-rollback:  ## reinstall the previous wheel and restore the previous .env
	$(PY) $(DEPLOY_DIR)/robot_rollback.py $(ROBOT_FLAGS)

robot-build-wheel:  ## uv build the Pi wheel into body/env/wheels; robot untouched
	$(PY) $(DEPLOY_DIR)/robot_deploy.py --build-only $(if $(DRY),--dry-run,) $(ARGS)

# --- task 19 Part A.4: which box serves the speech engines -------------------
#
# One switch, both directions, and it is the same three URLs either way:
# BRAIN_VOICE_STT_URL, BRAIN_VOICE_TTS_URL and BRAIN_TIER_B_URL in
# ~/.config/hexapod/brain.env (bench/17/speech-box.env holds the remote three).
# Tier A never moves. deploy/speech-arm.sh does the edit, the units and the
# brain restart, then prints the brain's /health, the four engines' /health at
# the addresses the brain is now using, and this box's memory.
#
# WHICH ADDRESS gx10-2 IS REACHED AT is `SPEECH_HOST`, and it is the whole of
# the move between the two links. The three URLs are written from it, the
# brain's readiness barriers (deploy/wait-engine.sh) read those same three keys
# back out of brain.env, so the barriers follow the URLs and one
# `make speech-remote` is the entire change of link -- no unit edit, no second
# command. Tier A never moves: BRAIN_TIER_A_URL is not touched by either arm.
#
#   make speech-remote DRY=1     print every step, change nothing (do this first)
#   make speech-remote           gx10-2's engines at $(SPEECH_HOST); stops the local three
#   make speech-local            back to loopback; starts the three in order
#
#   make speech-remote SPEECH_HOST=10.0.0.45       a named address (the default)
#
# ARGS still reaches the script, and a `--host` in it wins over SPEECH_HOST
# (the script takes the last one it is given).
#
# HISTORY, 2026-10-07/08 (task 147): this block used to offer a second arm,
# `SPEECH_HOST=192.168.200.2`, "the 200G fabric: gx10-2's address on the first
# pair NIC", with 10.0.0.46 as the Wi-Fi/LAN default. Ryan unplugged the fabric
# cable, so every 192.168.200.x address is unreachable (the adapters themselves
# are untouched: RYAN-DECISIONS 47), and the speech box's LAN address is
# 10.0.0.45, not the 10.0.0.46 of task 17 Part C.3 -- read from gx10-1 at
# 2026-10-08 03:46:09Z. deploy/speech-arm.sh's header carries the full note.
SPEECH_HOST ?= 10.0.0.45

speech-local:  ## point the brain at this box's speech engines and start them (DRY=1 first)
	deploy/speech-arm.sh local $(if $(DRY),--dry-run,) $(ARGS)

speech-remote:  ## point the brain at gx10-2's speech engines (SPEECH_HOST) and stop the local three
	deploy/speech-arm.sh remote --host $(SPEECH_HOST) $(if $(DRY),--dry-run,) $(ARGS)
