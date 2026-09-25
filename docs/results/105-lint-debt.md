# Task 105: the lint debt (gx10-2, repo-only work)

Brief: `docs/tasks/105-lint-debt.md`. No runtime on either box was touched:
no `uv sync`, no venv, no unit, no container. Repo files only.

`make lint` went from **300 errors to "All checks passed!"**. That headline is
true and it is also the least informative way to say what happened, so the
first table below splits it.

## The number, split: 115 fixed, 185 excluded

The 300 did not become 0 by 300 fixes. Measured three ways, in a detached
worktree at the base commit `6f9695a7` so the baseline is the real one and not
a remembered one:

| measurement | errors |
|---|---|
| A. base tree + base config — what `make lint` said before the task | **300** |
| B. final tree + final config — what `make lint` says now | **0** |
| C. base tree + **final** config — the config's share, with no code changed | **115** |

So **185 of the 300 (62%) were removed by the two config decisions in B.5**,
and **115 were fixed by editing code**. Both halves are legitimate; they are
not the same claim, and a reader who sees only "300 → 0" would take the wrong
one. The 185 breaks down exactly:

| excluded artifact | baseline errors | why |
|---|---|---|
| `deploy/tts-standin/model_orig.py` | 80 | verbatim half of a vendored pair |
| `deploy/tts-standin/model_patched.py` | 80 | patched half; the pair's whole value is a **40-line** diff across 1,406/1,440 lines |
| `deploy/tts-standin/sampling_orig.py` | 4 | same pair |
| `tests/rules/test_enrolment_wake_replay.py` | 12 E501 | a markdown results table inside a docstring; `# noqa` cannot reach inside a string literal |
| `deploy/model-performance-d9d10/make_patch.py` | 9 E501 | long lines are **shell payload text**, not code (see finding 1) |
| | **164 + 21 = 185** | |

Reformatting either half of the TTS pair buries the forty lines that are the
pair's entire reason to exist — the same argument the exclude list already
made for the motion lift. `model_orig.py` also carries seven line-number
citations in `docs/`, which a reflow would silently falsify.

## Before / after by rule

Every rule went to zero. The baseline column is the measured `6f9695a7` tree;
`fixed in code` is what remained once the final config was applied to that
same tree, so the split is measured rather than attributed.

Worth reading off this table rather than the totals: **three whole rule
families — UP006 (48), UP045 (46), UP007 (24), 118 errors between them —
were fixed zero times.** Every one of them lived inside the three vendored
TTS files, so the modernisation those rules ask for has not happened in this
repo; it has been scoped out of the question. If those files are ever
un-vendored, that 118 comes back in full.

| rule | before | fixed in code | removed by exclusion | after |
|---|---|---|---|---|
| E501 line-too-long | 110 | 58 | 52 | 0 |
| UP006 deprecated generics | 48 | 0 | 48 | 0 |
| UP045 `Optional[X]` → `X \| None` | 46 | 0 | 46 | 0 |
| UP007 `Union` → `\|` | 24 | 0 | 24 | 0 |
| I001 unsorted imports | 18 | 18 | 0 | 0 |
| UP035 deprecated import | 12 | 3 | 9 | 0 |
| UP031 printf formatting | 11 | 11 | 0 | 0 |
| B905 `zip()` without `strict=` | 7 | 1 | 6 | 0 |
| F841 unused local | 4 | 4 | 0 | 0 |
| F401 unused import | 4 | 4 | 0 | 0 |
| B904 `raise ... from` | 4 | 4 | 0 | 0 |
| UP037 quoted annotation | 3 | 3 | 0 | 0 |
| UP017 `datetime.UTC` | 3 | 3 | 0 | 0 |
| UP015 redundant `open` mode | 2 | 2 | 0 | 0 |
| E402 import not at top | 2 | 2 | 0 | 0 |
| E741 ambiguous name `l` | 1 | 1 | 0 | 0 |
| B007 unused loop variable | 1 | 1 | 0 | 0 |
| **total** | **300** | **115** | **185** | **0** |

## Before / after by directory

| directory | before | after |
|---|---|---|
| `deploy/` | 251 | 0 |
| `tests/` | 37 | 0 |
| `brain/` | 5 | 0 |
| `tools/` | 4 | 0 |
| `perception/` | 2 | 0 |
| `body/` | 1 | 0 |

`deploy/`'s 251 is why it dominated: 164 of them were the three vendored TTS
files, leaving 87 of real code, which became 7 and then 0.

## The commits

In order. Each was scoped so it could not collide with a file another task held.

| hash | scope | churn |
|---|---|---|
| `b01370c6` | `tests/` lint, 37 → 12, no behaviour changed | 14 files, +44 −36 |
| `3fbac403` | pyproject exclusions, with the reasons written beside them | 1 file, +30 |
| `4e107417` | `tools/`, `perception/`, `body/`, 7 → 0 | 3 files, +20 −19 |
| `5c5865e7` | `deploy/` lint, 87 → 7, one doc citation kept true | 9 files, +364 −129 |
| `2ae092f5` | `brain/`, the two unheld-and-cleared files | 2 files, +5 −4 |
| `47079894` | the last seven, and the noqa that would have corrupted a patch payload | 2 files, +17 −1 |
| `4a3e7d24` | `gateway_voice` import sort, on gx10-1's clearance | 2 files, +4 −4 |
| `384bab36` | the clock-dependent date test (B.7) | 1 file, +7 −1 |

Formatting was applied per-line (`ruff format --range`), never per-file, and
each formatting commit was checked by **comparing the parsed AST before and
after** — not by reading the diff. That is what caught finding 1.

## B.7 — the date test was not flaky, it was correct-by-timezone

`tests/contract/test_console_api.py::test_the_speech_rows_carry_the_gate_and_reason_the_contract_promises`
seeded rows through `store.append`, which stamps `ts` with `utcnow()` — UTC,
`store.py:102-104` — and then asked `date.today()`, which is **local**, for the
day to query. On this box (America/Vancouver, UTC−7) the two dates differ from
17:00 local until midnight: about **seven hours every evening**, during which
the test asked for a day that had no rows in it and failed on
`AssertionError: the seeded day has turns`.

It was failing in `make test` every evening and passing every morning, which
is exactly the shape that gets miscalled flaky and re-run rather than fixed.

The fix takes the day off the stamp the seeded row actually carries:

```python
day = seeded.query("turns", order="id desc", limit=1)[0]["ts"][:10]
```

Reading a second UTC clock would have closed the seven-hour window but not the
midnight seam, where a row stamped at 23:59:59.9Z can still be queried on the
next day. Consulting no clock at all closes both.

### The drive, with the dates forced apart

Run at 00:13Z, the old code and the new across four zones. `make test` in the
same window is the failing run the brief asked for beside the pass:

| TZ | local | UTC | apart? | old code | new code |
|---|---|---|---|---|---|
| `America/Vancouver` | 2026-09-24 | 2026-09-25 | **yes** | **FAILED** | pass |
| `Pacific/Auckland` | 2026-09-25 | 2026-09-25 | no | pass | pass |
| `UTC` | 2026-09-25 | 2026-09-25 | no | pass | pass |
| `Pacific/Kiritimati` | 2026-09-25 | 2026-09-25 | no | pass | pass |

The old code fails in the skew window and **nowhere else**, which is the
positive control: the failure is the timezone and nothing else about the test.

One limit stated rather than papered over: at 00:13Z every zone ahead of UTC is
also already on the 25th, so only the **behind-UTC** direction of skew was
reachable at that hour. The ahead-UTC direction was not driven. The fix does
not depend on the direction — it consults no clock — but the drive covers one
direction, not two.

The failing run at HEAD before the fix, for the record:

```
FAILED tests/contract/test_console_api.py::test_the_speech_rows_carry_the_gate_and_reason_the_contract_promises
1 failed, 6134 passed, 25 skipped, 1 xfailed, 184 warnings in 341.90s
```

## B.8 — three findings, each an instrument reporting on the wrong thing

### 1. A `# noqa` inside a triple-quoted string is payload, not a comment

`deploy/model-performance-d9d10/make_patch.py` writes shell into a patch file.
Five of its six long lines were inside triple-quoted payload strings. Appending
`# noqa: E501` to them **silently altered two shell payloads the module emits**
— the comment became eight characters of shell.

The diff read as correct: `# noqa` on a long line is exactly what the fix is
supposed to look like. What caught it was comparing the module's **string
constants** before and after. Reverted; the file took a `per-file-ignores`
E501 entry instead.

> A lint fix in a file that writes files is verified by the bytes it writes,
> never by its diff.

### 2. A pattern matching a word inside a test *name* reads collected tests as failures

`grep -iE "...|Error"` matched `_error` and `_passed` **inside test function
names** — `test_an_error_is_discriminated_on_its_own_code[...]` and friends —
so a list of tests that had been collected and had passed was read back as
failures. This happened twice.

pytest anchors its own result lines. The pattern is `^FAILED ` — anchored, case
sensitive — and never a bare word that a test author is free to put in a name.

### 3. A `>` inside a command created a file named `20.00,`

A `>` intended as text was taken by the shell as a redirect and created an
empty file `20.00,` in the repo root. Removed. The existing rule already covers
it: `git status` is read before every commit, and a stray file shows there.

## B.9 — two more instruments, from a stack check during this write-up

Not lint, but the same failure and ruled into this record rather than left in
a private note. At 03:40Z I checked the live stack and reported two faults to
myself. **Both were my instruments; the stack was entirely healthy.**

### 4. `is-active` on a name that is not a unit answers "inactive", not an error

I asked for `stt-parakeet.service`. No such unit exists — the STT engine is
`stt-nemo-speech.service`. `systemctl --user is-active` returned **`inactive`**,
which reads exactly like a stopped engine, and I recorded STT as down.
`LoadState` said `not-found`.

The sharp part: **this task had already written that rule into the watchdog
gate** — read `LoadState` before `ActiveState`, refuse on a name that does not
resolve — after a guessed unit name once started a 27B beside three live
engines. I enforced it in the tool and then did not apply it to a check I typed
by hand. A rule that lives only in the tool it was written for is not yet a rule.

Do not reconstruct these unit names from the model inside them.

### 5. A loopback probe of a fabric-bound engine returns `000`, which is correct

`curl http://127.0.0.1:8004/v1/models` returned `000` — no response — while the
engine was serving normally. The listener is `192.168.200.2:8004` and nothing
else, which is the standing rule working as designed: a server binds the one
address its consumer is on, never `0.0.0.0`. So `000` from loopback is what a
**healthy** correctly-bound engine looks like through the wrong instrument.
On the address it binds it answers `401` — up, and correctly keyed.

`ss -ltnp` shows the bound address in one line and would have prevented it.

### What the stack actually read, once measured properly

| unit | state |
|---|---|
| `tier-b-qwen36-a3b.service` | active, `:8004` → 401 |
| `tier-b-qwen36-a3b-watchdog.service` | active |
| `stt-nemo-speech.service` | active |
| `tts-qwen3-vc.service` | active |
| `hexapod-1hz.service`, `hexapod-contention.timer` | active |

56 GiB available, memory pressure `0.00`, Tier B up 4 hours.

Five findings in this task, and **all five are an instrument answering
confidently about something other than what was asked** — a comment that was
payload, a pattern that read names as results, a redirect that was meant as
text, a unit name that did not exist, an address nothing was listening on.
None of them announced itself as an error. Each was caught by checking the
thing itself rather than the readout: the bytes written, the anchored line,
`git status`, `LoadState`, `ss -ltnp`.

## The gate

`make lint` is clean on the whole tree, so it can now gate the push.

`make test` and `make test-orders` both stood at `1 failed, 6134 passed` before
B.7 — that one failure being the date test above. After the fix, the full suite
run at 03:41Z:

```
6135 passed, 25 skipped, 1 xfailed, 184 warnings in 343.60s (0:05:43)
```

Zero failures. The count moved 6134 → 6135 because the failing test now passes,
not because a test was added or skipped.

`make test-orders` is green too, and the two seeds that failed before B.7 were
replayed by name rather than trusted to a fresh random draw — three new seeds
passing says nothing about those two:

| run | seed | exit | collected | secs |
|---|---|---|---|---|
| shuffle 1 | 1997945740 | 0 | 6160 in 209 | 346.7 |
| shuffle 2 | 976655679 | 0 | 6160 in 209 | 347.1 |
| shuffle 3 | 738949814 | 0 | 6160 in 209 | 347.2 |
| **replay** | **790858152** | **0** | 6160 in 209 | 344.9 |
| **replay** | **1280967365** | **0** | 6160 in 209 | 344.4 |

Both previously-failing seeds now pass, so those failures were the date test and
not an order dependency. 6160 collected reconciles with the `make test` line as
6135 passed + 25 skipped. Both halves of the gate are green.

## What this task did not do

* No blanket `F841` sweep (B.4): `gist.py:1408` is a leftover *name* on a
  load-bearing line, not dead code, and a sweep would have removed the line.
* `bench/` was already excluded before the task — checking that first avoided
  7,114 errors of pure churn.
* Two `gateway_voice` lines were held until gx10-1 cleared them (`4a3e7d24`).
