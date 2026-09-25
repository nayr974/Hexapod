# Task 112: the console's Organism View

Brief: `docs/tasks/112-console-organism-view.md`. Research:
`docs/tasks/drafts/console-organism-view-research.md`.

# Part B — the server surface

## B.4 — the audit: does every route have a test that would NOTICE?

**A route whose test has never failed is a route with no test.** So this was
driven, not asserted: for each of the 39 routes in `CONTRACT_ROUTES`, the
handler in `api.py` was made to `return {}` before doing anything, the whole
contract suite was run, and the route counts as guarded only if something
failed.

**Result: 39 of 39 guarded.** Every route has at least one test that notices a
wrong shape.

| route | tests that failed when its shape was broken |
|---|---|
| `GET /api/state/{table}` | 2 |\n| `GET /api/state/{table}/{key}` | 2 |\n| `GET /api/overview` | 4 |\n| `GET /api/mind/domains` | 1 |\n| `GET /api/mind/domain/{name}` | 2 |\n| `GET /api/perception/objects` | 1 |\n| `GET /api/series` | 1 |\n| `GET /api/series/{name}` | 5 |\n| `GET /api/runs` | 3 |\n| `GET /api/turns` | 2 |\n| `GET /api/jobs` | 5 |\n| `GET /api/ledger` | 2 |\n| `GET /api/health` | 8 |\n| `GET /api/knobs` | 2 |\n| `GET /api/prompt` | 1 |\n| `GET /api/prompt/latest` | 1 |\n| `GET /api/prompt/{prompt_id}` | 1 |\n| `GET /api/mind/affect` | 6 |\n| `GET /api/mind/route` | 5 |\n| `GET /api/mind/night` | 6 |\n| `GET /api/mind/speech` | 6 |\n| `PUT /api/knobs/{name}` | 6 |\n| `POST /api/robot/{action}` | 11 |\n| `POST /api/voice/clone` | 3 |\n| `PUT /api/voice/settings` | 2 |\n| `PUT /api/stt/substitutions` | 3 |\n| `POST /api/speakers/{id}/relabel` | **by hand: 4** |\n| `POST /api/session/reset` | 3 |\n| `GET /api/perception/frame` | 11 |\n| `GET /api/perception/mint-crop` | 1 |\n| `GET /api/perception/room` | 8 |\n| `GET /api/perception/gallery` | 4 |\n| `POST /api/perception/enroll` | 3 |\n| `GET /api/perception/faces.json` | 3 |\n| `GET /api/perception/object_bearing` | 28 |\n| `GET /api/perception/attention/refresh_target` | 10 |\n| `GET /api/perception/person` | 6 |\n| `GET /api/perception/faults` | 5 |\n| `GET /api/events` | 7 |

`POST /api/speakers/{id}/relabel` is the one the harness could not reach, and
the reason is itself a small finding: the contract writes `{id}` and the code
writes `{speaker_id}`. The contract test normalises that through
`PARAM_ALIASES`, so nothing was wrong — but a harness matching the literal
path missed it. Driven by hand instead: **4 tests noticed.**

### The harness was wrong twice before it was right, and both ways were loud

**This is the part worth keeping.** A harness that answers "is anything
testing this?" is itself an instrument, and mine gave a confident wrong answer
twice:

1. **It swapped `route.endpoint` on the live app from a pytest fixture.**
   FastAPI captures the handler when the route is built, so the swap did
   nothing. It reported `/api/overview` — whose tests assert seven domain keys
   — as having no test that noticed.
2. **Fixed to mutate the source, it then parsed `"(\d+) failed"` out of the
   tail of pytest's output** and found nothing even when four tests had
   failed. Same verdict, different cause.

Either version, believed, would have condemned the entire contract suite as
untested. What caught both was **checking the instrument against a case whose
answer was already known**: breaking `/api/overview` by hand and watching three
of its own tests fail. The final harness counts pytest's own anchored
`FAILED `/`ERROR ` lines rather than parsing a summary whose position it had
guessed.

### Bounds the audit found undocumented

Four routes carried a bound in code and none in the contract. Now stated there,
read off the source: `POST /api/voice/clone` 32 MiB body;
`GET /api/perception/attention/refresh_target` 200 people / 200 objects and
±60° of yaw; `GET /api/events` a 1,000-event replay ring and a 15 s heartbeat.
The fourth, `PUT /api/voice/settings`, is bounded **differently rather than
unbounded** — by an allow-list of keys, which is the useful bound for a
settings write where a byte cap would not stop one wrong key.

### row_keys

The three new view modules are **read-only**: `store.query` and `store.get`
only, no `append`, `set` or `delete`, so they declare no row keys. The one key
added to a declared surface — `/health.history_seal_deferrals` (task 96 B) —
is declared in `HEALTH_WRITES`. `/health` is the only console *route* that is
a `Surface`; the rest of `row_keys` governs ledger and state rows, which these
routes do not write.

### The three faults B.1-B.3 corrected, for the record

* **B.1**: `_rows` returned `[]` whether a table was empty or unreadable, so a
  count over a missing table published **0** — a reading — for "unknown".
  That is exactly what `absent` exists to prevent, committed by the module
  that defines it.
* **B.2**: the mood series read `valence`/`arousal`; the row's keys are `v`
  and `a`. It returned an empty chart forever with a clean 200 and no log
  line. The guard is now a test that builds a row from `mind.mood.history_row`
  itself.
* **B.2**: every rate was a per-hour estimate and 15-65x high. Measured
  per-24 h instead, because the day is bimodal — about twenty minutes of
  Ryan's speech in it — and an hourly rate downstream of his voice is either
  ~0 or ~180 and never the average.
