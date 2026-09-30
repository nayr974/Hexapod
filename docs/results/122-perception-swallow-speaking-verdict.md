# Task 122: the perception swallow census, finished

Ryan, 2026-09-30, in the cloud session ("all, in order"), item 2: finish
flagging perception's hidden exceptions.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `fbb65a6`.
- **Repo only.** Perception code is live only after gx10-1's gated
  perception restart.

## 1. The census, re-run

`bench/113/gx10-2/swallow_census.py` was run unchanged on today's tree:

| | |
|---|---|
| `except Exception` handlers in `perception/` | **80** |
| re-raise | 5 |
| swallow | 75 |
| …silent | 25 |
| …debug | 3 |
| …warning | 36 |
| …exception | 10 |
| …error | 1 |

These are the same numbers as results 113 recorded after B.7, so no handler
has arrived since. The one `error` entry is the recorder's own guard.

## 2. The one handler nobody decided

Results 113 ranked the 21 handlers that B.6 did not choose. B.7 then re-read
its "named verdict" group:
- it instrumented `sev._verdict` and `speech_onset._verdict`;
- it re-excluded `sev._presence` ×2, `sev._actor` and `sev._pose_px` by name,
  because they hand their caller a value and let it decide.

**`gist.speaking_verdict` was in that group and appears in neither outcome.**
It was not instrumented and not re-excluded. Read now:
- **The handler:** it swallows a `json.loads` failure on the gateway's
  `state.voice.speaking` row (`gist.py`, the `isinstance(state, str)` branch),
  with no log call.
- **What it decides:** it returns `(False, SCHEMA_UNKNOWN)`. Its only caller,
  `SpeechProbe.busy` (`gist.py`, the state read), acts on the `False` itself
  and returns NOT BUSY with an empty detail, so the gist stage proceeds. The
  verdict string does not reach the caller's caller.
- **Its direction:** it decides in the direction nobody notices. A torn row
  reads "not speaking", and a gist call can start inside a reply, the fault
  task 75 fixed.

That meets the criterion exactly as B.7 applied it to its two twins, so it is
instrumented:
- **The site:** `SWALLOWED_SITE_GIST_SPEAKING_VERDICT = "gist.speaking_verdict"`
  (`perception/row_keys.py`), in `SWALLOWED_SITES`. That makes eleven sites.
- **The function:** `speaking_verdict(row, now, swallowed=None)` calls the
  recorder in that one handler. `SpeechProbe.busy` passes its own
  `self._swallowed`, the recorder injected at construction like the other
  ten; there is no module singleton.
- **Unchanged:** the verdict, the return value and the direction.
- **Not a swallow:** a row that parses but carries a foreign schema is a
  verdict, and writes no row. The test asserts that too.

**Nothing else was added.** The other 17 not-chosen handlers keep their
recorded reasons: a value the caller sees, their own instrument, or a
tool/probe/build.

## 3. Verified

**`tests/rules/test_perception_swallowed.py`** (15 pass):
- new `test_the_speaking_verdict_writes_a_row_on_a_torn_state_row`, driven
  through `SpeechProbe.busy` with the torn row as a store client hands it
  back. It asserts NOT BUSY, exactly one row at the new site with
  `JSONDecodeError`, and no row for a foreign schema;
- the site-count test now reads eleven.

`tests/rules/test_row_keys.py` (the two halves' mirror) passes; with the site
suite that is 294 tests.

**Seen to fail.** Each mutant had its `.pyc` dropped and its mtime pushed
forward:
- deleting the recorder call fails exactly the new test, and nothing else;
- the caller not passing `swallowed=self._swallowed` fails exactly the new
  test, and nothing else;
- `gist.py` was restored sha256-identical (`3dcc70d266bd018e…`), and the suite
  re-ran green.

## 4. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 491 files.
- **`make test`** on the final tree, 2026-09-30 04:14:31Z to 04:22:29Z:
  - **6,887 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - no file was written during the run. A read-only classification agent for
    task 123 ran alongside it, and it read the tree and wrote only outside it;
  - the 30 skips are results 114 section 6's population. The golden replays
    are among them: they SKIP here because their recordings live only on
    gx10-1 (CLAUDE.md). This change touches no rule a replay asserts, but
    gx10-1's own receipt before the restart is the one that runs them.

## 5. For gx10-1

This is staged for the next perception restart, not a restart of its own. The
first read after it is `swallowed_exception` rows by `site` in the new child's
first minute. They are counted, never listed, and zero is the healthy state.
