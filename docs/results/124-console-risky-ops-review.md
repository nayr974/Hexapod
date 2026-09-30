# Task 124: a review of the console's riskiest operations, and the fixes

Ryan, 2026-09-30, in the cloud session ("all, in order"), item 4: an outside
review of the console's riskiest operations (the memory wipe, the robot app
restart, enrolment, relabel, the voice clone, the unit routes), for bugs and
security holes, with fixes.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `390cfd3`.
- **Repo only.** Brain code (live after a gated brain restart on gx10-1) and
  the console bundle (live on pull).

## 1. How it was reviewed

Two read-only reviewers ran in parallel, both at `390cfd3`:
- **security:** `bench/124/cloud/review_security.md`;
- **correctness:** `bench/124/cloud/review_correctness.md`.

Each brief carried the refusals: no repo writes, no servers, no network, no
env files, no secrets printed. Neither report holds a token or key value;
this was checked by pattern before either was committed.

**Every finding was re-read in the code before it was fixed.** Where a
reviewer's claim needed the rest of the system, it was widened:
- For H1, a census of every `state` key writer across brain, mind and
  perception, not just the one family the reviewer named.
- For H2, a case the reviewer did not name. My own test typed the name in
  lower case, and the route allowed it (section 2).

## 2. Fixed

| # | finding (verified) | fix |
|---|---|---|
| **H1** | The wipe kept `fact.<who>.<kind>.<slug>`, what the robot learned about a person (`tools/memory.py:fact_key`). That is Mind and Names by Ryan's ruling (entry 23). | `"fact."` added to `WIPE_STATE_PREFIXES`. The census of every `state` writer found no other family of personal memory kept: the rest are the room, the body, settings and bookkeeping. |
| **H2** | Naming a stranger with a name the robot already knows re-pointed `id:<name>.face_person_id` at the stranger's pid (`write_enrolment`). Perception links a name to one pid, so the known person's bank was orphaned in one click. **Found beyond the review:** `named_key` keeps case, so "ryan" beside "Ryan" became a second person under one name. | The route refuses (409) when any named person row, compared WITHOUT case, holds a different face. |
| **M5** | The route did not refuse a retired row (task 35's phantom repair), though results 116 section 1.1 said it did. | 409 on `retired_reason`. |
| **M1** | Only the detached process wrote `begin`, so a wipe that died before its first line showed the PREVIOUS run's "ok". | The route writes `launch <unit> <ts>` before starting the process, and the verdict reader starts a run at `launch` or `begin`. |
| **M3** | Two confirms seconds apart launched two wipes. Two app restarts could interleave their stop and start calls against the daemon, which is how it wedges at "stopping". | One wipe per brain process (409 after the first; the wipe replaces the process anyway). App restarts hold an `asyncio.Lock`, and a second one is 409 without calling the daemon. |
| **M4** | Unit actions ran under the status reads' 2 s timeout, so a perception restart answered 502 (rc 124) while systemd carried on. | `systemctl --user <action> --no-block <unit>`, and the answer says `queued`, never done. |
| **M6** | The forwarder passed the speech box's 401 straight through, and the page read it as its own token refused and showed the login gate. | A far-side 401/403 is a 502 naming the speech box's refusal. |
| **M7** | A cloned clip written into gx10-2's checkout was not ignored, so `git add -A` could commit a person's voice. | `.gitignore`: `deploy/tts-qwen3-vc/*-*.wav`, which matches every clone (`<id>-<sha8>.wav`) and not `voice.wav`, which stays tracked. The dirty `voices.json` remains brief 119 Part B's to fix. |
| **M8** | The app restart returned ok on the first "running", whichever app it was. | If the daemon names the app and the name is another app's, the restart fails. The recorded `current-app-status` shape (`docs/rules/pi-daemon.md`) carries only `state`, so the answer says `app_confirmed: false` when no name comes back. The camera 200 and perception-sees-a-person steps are named as a person's. |
| **M10** | The Speakers page said "the robot was told". Body protocol v2 section 8 lists no robot consumer for `speaker_relabel`, so the claim meant nothing. | The page says the name is stored as that turn's voice. |
| **sec L1** | `hmac.compare_digest` on a non-ASCII `str` raises: `?token=%C3%A9` answered 500 with a traceback. | The comparison runs on UTF-8 bytes, which is still constant-time. |

## 3. Asked, not decided: RYAN-DECISIONS 25

**M9, the ledger.** The wipe keeps it, and it carries more than results 116
said:
- `turn_cut` partial transcripts;
- names in enrolment and relabel rows;
- a search index over all of it.

The backup and SQLite's freed pages also keep erased text until the file is
compacted. Whether to keep the ledger, keep it minus the rows with words and
names plus a VACUUM (recommended), or erase it is Ryan's; entry 25 puts it
to him.

## 4. Found, not fixed, each with its reason

- **The console token crosses the LAN in cleartext.** This is the security
  review's one medium. The Pi's faces poller carries the console token
  (`FACE_WIDE_SERVICE_TOKEN`, results 31) over plain HTTP four times a
  second, and that token opens every route.
  - **Fix:** a separate read-only token for the three perception routes the
    Pi reads, then a rotation of `CONSOLE_TOKEN`, then TLS or a tunnel.
  - **Why not here:** the brain half is small, but the Pi's config, the
    rotation and the live env are operations on the boxes, so it is written
    here for gx10-1 rather than half-built.
- **`?token=` is accepted on every route, not only the event stream.** It was
  NOT restricted: the robot's faces poller is RRRobot's code, not in this
  repo, so whether it sends the token in the query cannot be read from here.
  Restricting it could blind the robot's face overlay. gx10-1 can read the
  poller and then restrict it.
- **`reaches_robot_socket` has no caller.** Contract v2 section 8's delivery
  rule is defined in `brain/body/v2.py` and never applied, so `speaker_relabel`
  (and `user_message`, `tool_call`) still reach the robot socket. Enforcing it
  changes the live link, so it goes to the planning session.
- **Request bodies are capped only by `Content-Length`.** A chunked body gets
  past the brain's 32 MiB clone cap and `_json_body`, and past the speech
  box's `/voices` cap. Only a token holder can send one. A streaming cap is a
  small follow-up.
- **Heavy `/api/state` and `/api/ledger` reads run on the event loop,** so a
  `like` over the ledger stalls the voice socket while it runs. Token
  holders only.
- **`/docs`, `/redoc`, `/openapi.json` and `/health` are open without the
  token,** and there is no Host-header check against DNS rebinding. That is
  metadata only.
- **The wipe's recount often refuses (M2).** The dry run counts while the
  brain and perception still write, and the recount runs after both stop. The
  refusal is deliberate (CLAUDE.md: a live count that differs from its dry run
  stops), and it costs one stop-start of both units.
- **The wipe's remaining edges:** a SIGTERM to the wipe process skips its
  `finally` (L1); nothing stops a unit being started mid-wipe (L2); the plan
  runs on the event loop (L3); the backup has small durability gaps (L4). All
  are in the report.
- **The relabel route and the enrolment flow:** relabel does not check that a
  full key is a real turn of that session (L6), and console enrolment leaves
  the conversation's pending name for that pid (L7).
- **Checked and sound, with lines, in both reports:**
  - every one of 45 handlers calls `authorize` first;
  - the SQL surface binds values and checks columns against the schema;
  - no user string reaches a subprocess argv or a filesystem path unchecked;
  - no HTML is built from store text.

## 5. Verified

**New and changed tests:**
- `test_console_danger.py` (+4):
  - the wipe erases a `fact.` row written by the memory tool's own
    `fact_key` and `_upsert_state`, and the dry run counts seven erased
    `state` rows;
  - a second wipe from one brain is 409;
  - a launched wipe reads `running`, not the last run's `ok`;
  - the app restart fails when the daemon names another app, and a second
    restart is 409 with nothing sent to the daemon.
- `test_console_people.py` (+2): a retired row is refused; a known name
  ("Ryan", and "ryan") is not given to another face.
- `test_console_api.py`:
  - unit actions carry `--no-block` and answer `queued`;
  - the speech box's 401 and 403 are 502;
  - a non-ASCII token is 401.
- `test_console_spa.py`: the relabel note makes no delivery claim.

**Mutation audit** (`bench/124/cloud/mutate.py`, `mutate.txt`, with the
verdict counter corrected in task 123): **13 of 13 caught**, one mutant per
fix, including the case-folding. All 4 files were sha256-restored.

## 6. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 492 files.
- **`make test`** on the final tree, 2026-09-30 05:05:24Z to 05:13:16Z:
  - **6,903 passed, 30 skipped, 1 xfailed, exit 0**, with zero test-verdict
    lines;
  - no file was written during the run; nothing else was running;
  - the 30 skips are results 114 section 6's population.
- **Not this task's receipt:** a `make test-orders` run started at 04:43Z (task
  125) was overlapped by this task's edits from its second order on. It is
  void as a receipt and is re-run on a committed tree in task 125.

## 7. For gx10-1

- **Brain code, live after a gated brain restart.** Until then the old
  routes answer as before, including the wipe that keeps `fact.` rows.
  **No wipe should be run before that restart;** the only planned wipe is
  Ryan's Phase 5 reset (entry 14).
- **The token split** (section 4) is the first operational item worth a
  window: a read-only token for the Pi's three perception routes, the Pi's
  config, then a rotation of `CONSOLE_TOKEN`.
