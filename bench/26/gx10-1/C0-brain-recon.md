# Task 26 Part C.0 — brain recon before the cutover (gx10-1)

Read-only reconnaissance, 2026-09-10. **No system state was changed**: no
docker, no `systemctl` verb but `cat` / `is-enabled` / `is-active` /
`list-unit-files`, no edit under `~/.config/`, no request to any engine, no git
write. The pair on `192.168.200.2:8000` was not touched, and neither was the
robot.

Brief: `docs/tasks/26-deepseek-as-the-brain.md`, Part C (`:56-79`).

Every claim below is a file:line read. Where the code does not answer a
question, it says so rather than guessing.

---

## 1. The exact setting names

The brain has exactly one env reader for these: `Config.from_env`
(`brain/src/brain/app.py:427-546`), plus `VoiceConfig.from_env`
(`brain/src/brain/gateway_voice/config.py:110-160`) for the two speech URLs.
There is no YAML, no TOML and no other config module in the path: the "gateway
config" the brief points at is `brain/src/brain/gateway/types.py`, which is
populated from `Config` and reads **no environment at all**.

| what | env var | read at | default |
|---|---|---|---|
| Tier A base URL | `BRAIN_TIER_A_URL` | `app.py:454` | `http://127.0.0.1:8000` (`app.py:139`) |
| Tier B base URL | `BRAIN_TIER_B_URL` | `app.py:455` | `http://127.0.0.1:8004` (`app.py:140`) |
| Tier A model name | **`BRAIN_TIER_A_MODEL`** | `app.py:456` | `tier-a` |
| Tier B model name | **`BRAIN_TIER_B_MODEL`** | `app.py:457` | `tier-b` |
| Tier A key | **does not exist** — see below | — | — |
| Tier B key | `BRAIN_TIER_B_KEY` | `app.py:458` | `""` |
| TTS URL | `BRAIN_VOICE_TTS_URL` | `gateway_voice/config.py:146` | `http://127.0.0.1:8013` |
| STT URL | `BRAIN_VOICE_STT_URL` | `gateway_voice/config.py:122` | `ws://127.0.0.1:18801/v1/realtime` (`gateway_voice/stt.py:72`) |

**The brief's four names are correct.** `BRAIN_TIER_A_URL`,
`BRAIN_TIER_B_URL`, `BRAIN_VOICE_TTS_URL` and `BRAIN_VOICE_STT_URL` are the
real names, spelled exactly as the brief spells them. The two names the brief
did not give are `BRAIN_TIER_A_MODEL` and `BRAIN_TIER_B_MODEL`; both go
straight into `TierConfig.served_model_name` (`app.py:747-757`) and from there
into the request body's `"model"` field (`gateway/gateway.py:1009`).

### FINDING 1 — there is no `BRAIN_TIER_A_KEY`. The brief's "the three keys" is right, and it is right for a reason worth stating.

`app.py:258-266`, verbatim:

```
    #: There is deliberately no Tier A equivalent yet: Tier A runs on gx10-1
    #: itself, on loopback, and has nothing to authenticate to. When it needs
    #: one it is the same two lines.
```

It is not merely an unread env name: `TierConfig` for tier **a** is
constructed at `app.py:747` with **no `api_key=` argument at all** —

```
                a=TierConfig(base_url=cfg.tier_a_url, served_model_name=cfg.tier_a_model),
```

— so `TierConfig.api_key` defaults to `""` (`gateway/types.py:39`) and tier A
can never send an `Authorization` header. The three keys in `brain.env` are
`BRAIN_TIER_B_KEY`, `BRAIN_VOICE_TTS_KEY`, `BRAIN_VOICE_STT_KEY`
(`app.py:458`, `gateway_voice/config.py:149`, `:126`). Confirmed independently
by `docs/results/22-speech-box-keys.md:82`: *"No `BRAIN_TIER_A_KEY` was
added."*

For Part C this is harmless — the pair has no key — but it is a **standing
one-way door**: the moment task 25's exposure paragraph is closed and the pair
takes a key, **Tier A cannot reach it** and `app.py:747` needs a two-line code
change. Recorded here so it is not discovered live.

Two more names that exist and are *not* the ones above, so they are not
confused with them: `BRAIN_TIER_A_HEALTH_URL` / `BRAIN_TIER_B_HEALTH_URL`
(read only by `deploy/wait-engine.sh:126-133`, never by the brain) and
`BRAIN_STT_URL` (appears once in the tree, in a doc, and is read by nothing —
the live name is `BRAIN_VOICE_STT_URL`).

---

## 2. The current `brain.env`, and the exact lines Part C changes

`~/.config/hexapod/brain.env`, mode `600`, 5,895 bytes, mtime 2026-09-08
01:51. **No key value is reproduced here.** Every `*_KEY` / `*_TOKEN` is
reported only as set / unset.

Every uncommented assignment in the file, by line:

| line | setting | value |
|---|---|---|
| 27 | `BRAIN_PORT` | `18792` |
| 38 | `BRAIN_HOST` | `127.0.0.1,10.0.0.44,192.168.88.1` |
| 43 | `BRAIN_TOKEN` | **set** |
| 48 | `BRAIN_STORE_PATH` | `/home/ryan/.local/share/hexapod/hexapod.db` |
| 53 | `BRAIN_STORE_SOCKET` | `/run/hexapod/store.sock` |
| 57 | `BRAIN_PROMPTS_ROOT` | `/home/ryan/Repos/Hexapod/prompts` |
| 60 | `BRAIN_ALIGN_PREFIX` | `1` |
| **64** | **`BRAIN_TIER_A_URL`** | **`http://127.0.0.1:8000`** |
| **65** | **`BRAIN_TIER_B_URL`** | **`http://192.168.200.2:8004`** |
| **66** | **`BRAIN_TIER_A_MODEL`** | **`tier-a`** |
| **67** | **`BRAIN_TIER_B_MODEL`** | **`tier-b`** |
| 69 | `BRAIN_MAX_TOKENS` | `512` |
| 74 | `BRAIN_SESSION_ID` | `reachy` |
| 78 | `BRAIN_DEBUG_FRAMES` | `0` |
| 79 | `BRAIN_LOG_LEVEL` | `INFO` |
| 88 | `BRAIN_VOICE_ENABLED` | `1` |
| 89 | `BRAIN_VOICE_PORT` | `18800` |
| 90 | `BRAIN_VOICE_TOKEN` | **set** |
| 91 | `BRAIN_VOICE_STT_URL` | `ws://192.168.200.2:18801/v1/realtime` |
| 92 | `BRAIN_VOICE_TTS_URL` | `http://192.168.200.2:8013` |
| 93 | `BRAIN_VOICE_VAD_MODEL` | `/home/ryan/build/silero-vad/silero_vad.onnx` |
| 94 | `BRAIN_VOICE_DRIVE_TURNS` | `0` |
| 97 | `BRAIN_DECODE_PACING` | `first_clause_hold` |
| 98 | `BRAIN_FIRST_CLAUSE_RELEASE` | `event` |
| 101 | `CONSOLE_TOKEN` | **set** |
| 102 | `BRAIN_HISTORY` | `1` |
| 103 | `BRAIN_HISTORY_MAX_BLOCKS` | `8` |
| 104 | `BRAIN_HISTORY_LAYOUT` | `per_turn` |
| 105 | `BRAIN_MIND_LOOP` | `1` |
| 106 | `BRAIN_MIND_YIELD` | `1` |
| 107 | `BRAIN_TTS_TRACE` | `1` |
| **108** | **`BRAIN_TIER_B_KEY`** | **set** (uncommented) |
| 109 | `BRAIN_VOICE_TTS_KEY` | **set** |
| 110 | `BRAIN_VOICE_STT_KEY` | **set** |
| 111 | `BRAIN_HISTORY_ROBOT_LABEL` | `Reachy` |

Not present in the file, therefore at its code default and relevant here:
`BRAIN_PREFIX_BLOCK` (unset → ask the engine), `BRAIN_TIER_A_LOG` (unset →
`~/.local/state/hexapod/log/tier-a-vllm.log`, `context/align.py:70`),
`BRAIN_TOOL_FAMILIES` (unset → **all four** core families),
`BRAIN_TOOL_MAX_ITERATIONS` (unset → 8), `BRAIN_INTEGRATIONS` (unset → on, but
see below), `BRAIN_PREFIX_WARM` (unset → on).

### The two voice URLs already need no change

Lines 91 and 92 are already on `192.168.200.2`, exactly as task 22 left them
(`docs/results/22-speech-box-keys.md`, and `docs/results/21-…:1801` shows the
same pair of addresses live). **Part C.1's "`BRAIN_VOICE_TTS_URL` and
`BRAIN_VOICE_STT_URL` on 192.168.200.2 as task 22 left them" is already true.**
Lines 109 and 110 also stay: gx10-2's TTS and STT engines **do** carry keys
(task 22 Part C), unlike the pair.

### The edit

Five lines. Nothing else in the file is touched.

```
 64  -BRAIN_TIER_A_URL=http://127.0.0.1:8000
 64  +BRAIN_TIER_A_URL=http://192.168.200.2:8000
 65  -BRAIN_TIER_B_URL=http://192.168.200.2:8004
 65  +BRAIN_TIER_B_URL=http://192.168.200.2:8000
 66  -BRAIN_TIER_A_MODEL=tier-a
 66  +BRAIN_TIER_A_MODEL=deepseek-v4-flash-dspark
 67  -BRAIN_TIER_B_MODEL=tier-b
 67  +BRAIN_TIER_B_MODEL=deepseek-v4-flash-dspark
108  -BRAIN_TIER_B_KEY=<the task 22 key>
108  +#BRAIN_TIER_B_KEY=<the task 22 key, left in the file, commented>
```

Recommended sixth line, added (see section 5 for why it is not optional in
practice):

```
     +BRAIN_PREFIX_BLOCK=256
```

The served model name `deepseek-v4-flash-dspark` is the one the pair actually
answers to: `docs/results/25-deepseek-pair.md:1784` — *"served model name
`deepseek-v4-flash-dspark` — the name any client must select"* — and
`--served-model-name deepseek-v4-flash-dspark` in
`bench/25/rendered-rank0-fixed.yaml:7`.

The restore line for Part F, from the same five: lines 64/66 back to
`http://127.0.0.1:8000` / `tier-a`, 65/67 back to
`http://192.168.200.2:8004` / `tier-b`, 108 uncommented, the
`BRAIN_PREFIX_BLOCK` line removed.

---

## 3. The bearer-key behaviour

**The brief is right about the mechanism, and its instruction is a change, not
a no-op — line 108 is currently uncommented.**

One place builds the header, `gateway/gateway.py:980-983`:

```python
def _headers(cfg: TierConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    return headers
```

`cfg.api_key` for tier b is `Config.tier_b_key` (`app.py:757`), which is
`get("BRAIN_TIER_B_KEY", "")` (`app.py:458`). Empty string → falsy → **no
header on the wire at all**, not an empty one. `app.py:755-756` says the same
in a comment: *"`gateway.py` sends `Authorization: Bearer` only when this is
non-empty, so an unkeyed Tier B is untouched."* The same `if key` guard exists
on the two speech clients (`gateway_voice/tts.py:697`,
`gateway_voice/stt.py:286`). Tier A has no key path at all (finding 1).

**If a key is set but the pair has none: it is ignored, not 401.** vLLM's
OpenAI server only checks a bearer when it was started with `--api-key` or
`VLLM_API_KEY`; the pair's command line (`bench/25/rendered-rank0-fixed.yaml:7`)
carries neither. `docs/results/22-speech-box-keys.md:87` states the general
rule as measured on this box's engines: *"every engine ignores a key until it
is configured to check one — means the brain can take its keys first,
harmlessly, against engines that are still unkeyed"*, and task 22 ran exactly
that ordering live.

So commenting line 108 is **hygiene, not a functional requirement**: leaving it
set would also work. It is worth doing anyway, for one reason the brief implies
and one it does not: (a) it makes "the pair is unkeyed" visible in the file
rather than inferred, and (b) it removes the failure mode where a *later*
`--api-key` on the pair silently starts being satisfied by a key that belongs
to a different engine. Record it either way, as the brief asks.

---

## 4. The Tier A start barrier

### FINDING 2 — there is no Tier A barrier. The brief's premise here is wrong, and the direction of the error is in our favour.

The brief says *"The brain's start barrier on Tier A (`:8000` on loopback)…
must follow the env"*. Read from the installed unit — `systemctl --user cat
brain`, byte-identical to `deploy/brain.service` (`diff` is empty) — the brain
has **exactly two** `ExecStartPre` barriers, and neither is on Tier A:

```
deploy/brain.service:243  ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log
deploy/brain.service:248  ExecStartPre=/bin/mkdir -p %h/.local/share/hexapod
deploy/brain.service:256  ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh tts
deploy/brain.service:266  ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh stt
```

`deploy/brain.service:113` gives the reason in the unit's own words: *"WHY THE
BARRIER IS ON TTS AND NOT ON TIER A. … TTS is the LAST engine in the chain and
it already waits on Tier B, which waits on Tier A, so waiting for :8013 waits
for all three transitively."* That transitivity is dead now — Tier A and the
local Tier B are down and TTS lives on gx10-2 — but the consequence is that
**nothing in the brain's start path probes `:8000` at all.**

`After=` (`deploy/brain.service:207`) names `tier-a-vllm.service` and three
others, but `deploy/brain.service:176-183` records the reading that matters:
*"no `Requires=`, no `BindsTo=`, no `PartOf=`"* — `After=` orders units that
are being started in the same transaction and **pulls nothing**. All five units
are `disabled` / `inactive` on this box right now (checked with
`systemctl --user is-enabled` / `is-active`), so `enable --now brain` starts
the brain and nothing else.

**Answer to the brief's question: the barrier would not block, because it does
not exist.** No change to any unit or drop-in is needed for Part C, and the
`BRAIN_TIER_A_HEALTH_URL` knob stays unused.

### What the two barriers that *do* exist will do

`deploy/wait-engine.sh` resolves each URL from the same `brain.env` the brain
reads (`:100-110` for the lookup, `:126-133` for the key table), deriving
`scheme://authority/health` and turning `ws` into `http` (`:105-121`). With the
file as it stands:

| barrier | resolves to | served by |
|---|---|---|
| `wait-engine.sh tts` | `http://192.168.200.2:8013/health` | gx10-2, Part B.1 |
| `wait-engine.sh stt` | `http://192.168.200.2:18801/health` | gx10-2, Part B.1 |

600 tries at 1 s with `-m 2` each, and *a timeout is a refusal to start*
(`deploy/wait-engine.sh:158-160`). `TimeoutStartSec=1260` covers both.

**This is a real sequencing constraint on Part C.3:** `systemctl --user enable
--now brain` must not run until gx10-2's Part B.1 has both engines answering
`/health` on `192.168.200.2`. Otherwise the brain sits 600 s on the TTS probe
and then refuses to start. Cheap pre-check that touches no engine of ours and
is a plain `/health` GET to gx10-2 (not to the pair, not to the robot):
`deploy/wait-engine.sh tts --once` and `… stt --once`, or
`deploy/wait-engine.sh tts --print-url` to confirm the resolution without any
network at all.

---

## 5. The `/tokenize` prefix aligner and the block size

### The endpoint and the request shape

`brain/src/brain/context/tokenizer.py:38-80`, `tier_a_counter`. One endpoint:

```python
    url = base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
```

— i.e. `POST http://192.168.200.2:8000/tokenize`, **on the root app, not under
`/v1`** (`tokenizer.py:3-4`). The body (`tokenizer.py:64-75`):

```python
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": text}],
            "add_generation_prompt": False,
            "add_special_tokens": False,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if rendered:
            body["tools"] = rendered
```

and it expects exactly one field back: `return int(response.json()["count"])`
(`tokenizer.py:78`). `response.raise_for_status()` first, so a 4xx is an
exception, not a zero.

The `count` field is confirmed present on this image: `bench/25/gx10-1/measure-100k.py:8-9`
called `POST http://192.168.200.2:8000/tokenize` during task 25 Part E.4 and
read `.get("count")` successfully. **That was the `prompt` form, not the
`messages`+`tools` form the brain uses** — the messages form runs the chat
template and is where a template incompatibility would surface. Not verified,
and not verifiable without a request to the engine.

Called from `Brain.prefix_token_counter` (`app.py:1564-1570`) with
`self.config.tier_a_url` and `self.config.tier_a_model` — so it follows the env
and will go to the pair once line 64 and line 66 change. Up to
`MAX_ALIGN_ITERS = 10` sequential POSTs (`context/align.py:65`), 120 s timeout
each (`tokenizer.py:36`).

### Where the block size comes from

`context/align.py:194-232`, `resolve_block_size`, four sources in order
(`align.py:23-34`): `BRAIN_PREFIX_BLOCK` → Tier A's `/metrics` → the Tier A
unit log → the compiled-in 1,568. Called once at `app.py:810-814` with
`metrics_url=cfg.tier_a_url` and `log_path=cfg.tier_a_log`.

**The exact metric name and label** (`align.py:83-86`, `:138-169`):

```python
METRICS_BLOCK_RE = re.compile(r'[{,]block_size="(\d+)"')
```

applied only to lines starting `vllm:cache_config_info`, fetched as
`GET {root}/metrics` with a **2 s** timeout (`align.py:198`, `app.py:810-814`
passes no `timeout=`, so the default 2.0 stands).

**Does `vllm:cache_config_info` plausibly exist on 0.21.1rc1.dev339?** Almost
certainly yes as a gauge — it is emitted from `CacheConfig`'s metrics info and
long predates that revision — and the `block_size` label is the oldest field on
it. This repo has a captured example from *this box's own* vLLM,
`bench/06/runs/partC/qwen3_tts_fq2/no-tts-with-load/load/metrics.prom:538`,
where the label set is `{_block_size_resolved="True",block_size="1568",…}` and
the regex's `[{,]` boundary correctly avoids the neighbouring
`mamba_block_size="16"` and `user_specified_block_size="False"`. **But there is
no `/metrics` capture from the pair anywhere under `bench/24/` or `bench/25/`,
and I did not fetch one (the hard limits forbid it).** So: plausible, not
verified. Whether an MLA/`nvfp4_ds_mla` build reports `block_size="256"` or
some padded value is also unknown.

### FINDING 3 — the fallback is actively wrong here, and it will not announce itself as wrong

If `/metrics` does not answer within 2 s, or the line/label is absent, the
resolver falls to `block_size_from_log` (`align.py:172-192`) reading
`~/.local/state/hexapod/log/tier-a-vllm.log` — **the 27B's log, which is still
on disk** (4.5 MB, mtime 2026-09-08 05:50). Its last matching line is:

```
(EngineCore pid=4110) INFO 09-08 05:47:31 [interface.py:911] Setting attention block size to 1568 tokens to ensure that attention page size is >= mamba page size.
```

So the brain would pad the prefix to a multiple of **1,568** against an engine
whose block is **256**, log `prefix block: 1568 tokens (source log: …)` — a
line that reads like success — and never warn. The `WARNING` at `align.py:211`
only fires when the log is *also* silent.

1568 mod 256 = 32, so the mis-aligned prefix costs at most one partial 256-block
of cache residency — small. The real cost is elsewhere, see finding 4. Either
way the fix is one line: **`BRAIN_PREFIX_BLOCK=256`**, which is source `env`,
is logged as such (`align.py:203`, `app.py:2675` reports it on `/health` as
`prefix_block`), and cannot be silently wrong.

### FINDING 4 — a 256-token block quietly shrinks the history region by ~6x

`BRAIN_HISTORY_MAX_BLOCKS=8` is a count of **blocks**, and the block is the
same resolved number. `context/history.py:1277`:

```python
        budget = (int((self.max_blocks - 1) * self.block * WORDS_PER_TOKEN)
                  - self.head_words - self.summary_words)
```

At block 1,568 that is 7 × 1,568 = 10,976 tokens of verbatim session memory. At
block 256 it is 7 × 256 = **1,792**. With `BRAIN_HISTORY_LAYOUT=per_turn` —
which is what line 104 sets — `history.py:234` notes *"One seal is one turn is
one block, so `max_blocks` becomes a count of turns"*, and the ceiling at
`history.py:1561-1567` triggers the Tier A background summary far sooner. Part
D's ten-turn table may therefore hit a summary mid-run that task 15's did not.
This is a *consequence of doing the alignment correctly*, not a bug; it is
listed so that a short memory in Part D/E is read as this and not as a
regression. If the region matters more than the alignment for this run, the
lever is `BRAIN_HISTORY_MAX_BLOCKS` (a raise to ~48 restores roughly the old
token budget) — **do not change it without recording it**, since it changes the
task 15 comparison.

### What the aligner does on failure

Two layers, and **both degrade quietly**:

1. `PrefixAligner.align` raises `AlignmentError` (`align.py:255-257`,
   `:315-318`) when 10 token counts do not land on a multiple.
2. `Brain._align` (`app.py:1606-1634`) catches **bare `Exception`**:

```python
        except Exception as exc:  # noqa: BLE001 - a tier that is down must not stop the brain
            log.warning(
                "context: Tier A /tokenize is unreachable (%s); serving the "
                "unaligned prefix",
                exc,
            )
            return
```

Note the message is misleading: it says *"unreachable"* for **every** failure,
including an `AlignmentError`, an HTTP 400 from a template that rejects
`chat_template_kwargs`, or a `KeyError: 'count'`. **When reading `brain.log`
during Part C, do not stop at that line — the `(%s)` in parentheses is the only
thing that says which of the three happened.** The brain starts either way and
serves an unaligned prefix.

The prefix warm is separately guarded (`app.py:1297-1300`, *"a tier that is
down must not block readiness"*) and `self.ready = True` is set in a `finally`,
so a failed warm also does not block start.

### Where `cached_tokens` is recorded

Chain, engine → ledger:

- `gateway/gateway.py:172-175` reads it off the usage block:
  `details = usage.get("prompt_tokens_details") or {}` then
  `self.cached = details["cached_tokens"]`. **`usage.prompt_tokens_details.cached_tokens`
  is the only place it is read from** — a flat `usage.cached_tokens` is not.
- `gateway/gateway.py:764` emits it on the final `UsageDelta`, and
  `gateway/gateway.py:194` puts it on the `LedgerRow`
  (`gateway/ledger.py:42`).
- The row lands in the store's **`ledger`** table via `store_ledger_sink`
  (`app.py:745`).
- It is also summed onto the run: `turn/engine.py:1728`
  `run.cached_tokens = _add(run.cached_tokens, delta.cached_tokens)`, written
  to the **`runs`** table (`docs/contracts/store.md:72`).
- And it is reported on the prefix warm's own log line,
  `app.py:1305-1312`: `"context: prefix warm %d ms for session %s (prompt %s,
  cached %s, …)"` — **this is the fastest read of "is the prefix cached" for
  Part C.1's question**, available before any turn.

**Risk on this image:** if the pair does not populate
`prompt_tokens_details.cached_tokens`, every `cached_tokens` in the ledger is
`None` and the Part C/D question "is the prefix cached" becomes unanswerable
from the ledger. Not verified — the field's presence on this build was not
probed, and `bench/25/gx10-1/measure-*.py` never read usage details.

---

## 6. Tool calling — where the specs enter the prefix, and the switch

### Where the specs are built into the prefix

One renderer, three callers, deliberately identical:

- `ToolRegistry.specs()` (`tools/registry.py:401-413`) — returns `None`, never
  `[]`, when the registry is empty.
- The turn: `RunEngine._tool_specs` (`turn/engine.py:2015`), consumed at
  `turn/engine.py:1015-1021`.
- The warm and the alignment: `Brain.warm_tool_specs` (`app.py:1139-1163`),
  passed to `tier_a_counter(..., tools=...)` at `app.py:1566-1570`.
- On the wire: `gateway/gateway.py:1032-1033`, `if getattr(req, "tools",
  None): body["tools"] = list(req.tools)` — a falsy value omits the field
  entirely.

The registry is built **before** `_align` on purpose (`app.py:766-778`),
because *"the chat template renders the tool definitions at the HEAD of the
system message"* and on the 27B that was **1,436 tokens** of stable prefix
(`docs/results/12-brain-slice-3.md`). The four core families are `camera`,
`deep_think`, `memory`, `web` (`tools/config.py:182`).

### FINDING 5 — the switch, and the trap in it

**The switch to name is `BRAIN_TOOL_FAMILIES`** (`tools/config.py:283-289`,
`tools/families.py:74-76`).

**The trap: `BRAIN_TOOL_FAMILIES=` (empty) means ALL FOUR, not none.**
`tools/config.py:285-289`:

```python
        families = (
            tuple(name.strip() for name in raw_families.split(",") if name.strip())
            if raw_families
            else CORE_FAMILIES
        )
```

To disable the specs, set it to a **non-empty value naming no core family**:

```
BRAIN_TOOL_FAMILIES=none
```

`tools/families.py:74` computes `wanted` as the intersection with
`CORE_FAMILIES` → empty; `:75-76` logs one warning,
`"tools: BRAIN_TOOL_FAMILIES names 'none', which is not a core family"`; the
registry stays empty; `specs()` returns `None`; the alignment, the warm and
every turn all render the no-tools prompt **consistently**. That consistency is
the point.

Belt and braces, since integration families register into the same registry and
would trigger a realign (`app.py:1635-1648`): `BRAIN_INTEGRATIONS=0`. In
practice they cannot fire anyway — `~/.config/hexapod/integrations.env` does
not exist on this box (`DEFAULT_INTEGRATIONS_ENV`,
`integrations/secrets.py:41`), so no integration has credentials to probe with.

**The switch NOT to use for this purpose is `BRAIN_TOOL_MAX_ITERATIONS=0`.**
It does suppress the `tools` field on the turn — `turn/engine.py:1031-1032`,
`with_tools = run.tool_iterations < self.max_tool_iterations` is `0 < 0` →
False → `run.tool_specs = None` — and `deploy/brain.env.example:247-250` sells
it as *"the switch to reach for if a tool family ever misbehaves in front of a
person"*. But `warm_tool_specs()` is **not** gated by it (`app.py:1139-1163`),
so the alignment and the prefix warm would still count and send the tool
definitions while the turn does not: the seal would sit ~1,436 tokens off the
prompt actually sent, which is precisely the mistake `app.py:769-778` was
written to prevent. Use it only to stop tools *executing*, never to take them
out of the prefix.

---

## 7. The robot's two sockets — the exact log lines to grep

The Pi connects to `ws://192.168.88.1` on two ports. `BRAIN_HOST` (line 38)
already binds `192.168.88.1`.

| socket | port | path | brain log line | source |
|---|---|---|---|---|
| body protocol v1 | 18792 (`BRAIN_PORT`) | `/robot` | `robot <id> connected to session <session>` | `body/server.py:170` |
| voice / cortex | 18800 (`BRAIN_VOICE_PORT`) | `/v1/realtime` (`BRAIN_VOICE_PATH`) | `voice: socket open on session <id> (drive=…, speak=…, driven_ok=…, vad=…)` | `gateway_voice/server.py:160-167` |

Format strings, verbatim:

```
body/server.py:170            log.info("robot %s connected to session %s", client.id, session_id)
gateway_voice/server.py:160   "voice: socket open on session %s (drive=%s, speak=%s, driven_ok=%s, vad=%s)"
```

Alongside them, uvicorn's own access lines — the ones task 21 used as evidence
(`docs/results/21-live-verification-of-slice-3.md:1801-1802`):

```
192.168.88.2:<port> - "WebSocket /robot" [accepted]
192.168.88.2:<port> - "WebSocket /v1/realtime?token=<masked>" [accepted]
```

(`<masked>` is the brain's own scrubber, `app.py:3004-3021`, not a redaction I
made.) And the STT dial-out, which proves the voice half reached gx10-2:

```
gateway_voice/stt.py:304      log.info("voice: STT session %d open on %s", self._sessions, self.url)
```

→ `voice: STT session 1 open on ws://192.168.200.2:18801/v1/realtime`.

One grep for all of it:

```
grep -nE 'connected to session|voice: socket open|STT session .* open on|WebSocket /(robot|v1/realtime)' \
     ~/.local/state/hexapod/log/brain.log
```

The disconnect sides, for completeness: `robot %s disconnected from session %s`
(`body/server.py:202`) and `voice: socket closed on session %s`
(`gateway_voice/server.py:208`).

---

## 8. Risks and blockers for Part C, ranked

### R1 — `priority` on every request, and the pair has no priority scheduler. Likely a hard 400 on every ambient call.

**The highest-consequence finding in this recon, and the one the brief does not
anticipate.**

The gateway forwards `priority` unconditionally on **every** request, both
tiers — `gateway/gateway.py:1012`:

```python
        "priority": req.priority,
```

`docs/contracts/model-gateway.md:175` makes it an invariant: *"`priority` is
forwarded on every request, on both tiers."* Values are `0` interactive, `1`
ambient, `2` nightly (`model-gateway.md:48`, `gateway/gateway.py:71`
`AMBIENT_PRIORITY = 1`).

**Both engines the brain has ever spoken to were started with
`--scheduling-policy priority`:** `deploy/tier-a-vllm.service:300` and
`deploy/gx10-2/tier-b-vllm.service:195`. **The pair is not.** Its full command
line (`bench/25/rendered-rank0-fixed.yaml:7`) has no `--scheduling-policy` at
all, so it runs the default FCFS.

vLLM's V1 processor rejects a non-zero `priority` when the policy is not
`priority` (`Got priority N but Priority scheduling is not enabled.`),
surfacing as a 400 on the OpenAI route. If that check is present in
`0.21.1rc1.dev339`, then on the pair:

- **interactive turns (`priority=0`) are fine** — the spoken path, Part C.4's
  readiness turn, and Part D's ten turns all survive;
- **every ambient consumer fails**: the mind loop's appraiser / intent /
  predict jobs, the floor classifier, the history summary and reseal, the
  prefix warm (see below) — all at `priority=1`, all writing an error row per
  tick, every ten seconds, on both "tiers" now that both point at the pair.

**I could not verify this**, because verifying it means sending a request to
`192.168.200.2:8000`, which the hard limits forbid. It is inferred from the
pair's command line versus the brain's invariant.

*Cheapest live check, first thing in Part C after the env edit and before
`enable --now`:* one `priority: 1` completion against the pair (that is a Part
C action, not a recon one). *If it fails*, the options, in order of preference:

1. a two-line gateway change to omit `priority` when it is 0-or-unsupported —
   but `make test` and `model-gateway.md:175` both pin the invariant, so this
   is a **named code change with its reason**, which the brief's acceptance
   criteria explicitly allow (*"if one is needed, it is named with its
   reason"*);
2. `BRAIN_MIND_LOOP=0` and `BRAIN_HISTORY=0` to silence the ambient callers —
   cheap, no code, but it guts Part D's `cached_tokens`/history columns and
   changes what Part E measures;
3. adding `--scheduling-policy priority` to the pair — **out of scope**, the
   brief forbids recipe-flag changes beyond Part A.1's two.

Note the prefix warm's own priority: `gateway/gateway.py:851` defaults
`priority: int = 1`. If R1 is real, **the warm fails too** — caught at
`app.py:1297-1300`, logged `context: prefix warm failed (…); serving anyway`,
`self.ready = True` regardless. So the brain will come up looking healthy with
no cached prefix and no `cached_tokens` to report. **That is the single most
likely way Part C looks fine and is not.**

### R2 — the block size resolves to 1,568 from a stale log, and says nothing

Finding 3 in full above. `/metrics` has a 2 s budget (`align.py:198`) across
the fabric while the pair is decoding; a miss falls silently to the 27B's log
file, which is still on disk and still says 1568. Mitigation is one line,
`BRAIN_PREFIX_BLOCK=256`, and it is cheap enough that it should just be set.
Secondary consequence in finding 4: at a true block of 256 the history region
shrinks ~6x and the per-turn summary fires much earlier — expect it, record it,
do not read it as a regression.

### R3 — `chat_template_kwargs` collision: the brain sends `enable_thinking`, the pair was started with `thinking`

`gateway/gateway.py:1013` sends `"chat_template_kwargs": {"enable_thinking": bool(req.thinking)}`
on **every** chat request, and `context/tokenizer.py:71` sends the same key on
every `/tokenize` call. The pair was started with
`--default-chat-template-kwargs '{"thinking":false}'`
(`bench/25/rendered-rank0-fixed.yaml:7`) — a **different key name**, matching
the deepseek_v4 template.

Two ways this bites, neither verified:

- if a per-request `chat_template_kwargs` **replaces** the server default
  rather than merging into it, then `{"enable_thinking": false}` drops
  `thinking:false` and the model **thinks on every turn** — turning task 25's
  cosmetic `</think>` leak (R4) into a full reasoning stream in `content`, and
  wrecking every TTFT number Part D is meant to produce;
- if the deepseek_v4 template raises on an unknown kwarg, `/tokenize` 400s and
  `_align` logs the misleading *"Tier A /tokenize is unreachable"* (section 5).

Watch for it in the first Part C turn: `reasoning_content: None` was task 25's
E.1 result (`docs/results/25-deepseek-pair.md:1786`); if reasoning suddenly
appears, this is why. Note the brain routes reasoning away from audio already
(`turn/engine.py:2111`, *"reasoning never reaches the robot socket or TTS"*),
so the damage is latency and tokens, not a spoken monologue — unless it arrives
as `content`, which is R4.

### R4 — the leaked `</think>` reaches the robot and the TTS engine unfiltered

`docs/results/25-deepseek-pair.md:1817` recorded content beginning:

```
48273.</think>The calibration constant for joint seven is 48273.
```

**Nothing in the brain strips it.** The only text sanitisers on the spoken path
are the emotion/action-tag strip, which handles the bracket grammar
`[EMOTION:x]`, `[LOOK:x]`, `[DANCE:x]`, `[FACE_TRACKING:…]`, `[STOP]` only
(`context/emotion_tags.py:14-19`), and `gateway_voice/tts.py:509-511`, which
rewrites dashes and removes emoji. Angle-bracket markup passes straight
through. So a leaked `</think>` would be **spoken aloud** by the TTS engine and
rendered verbatim on the robot socket and in the console. Part E puts Ryan in
front of that.

It is also worse under the first-clause hold: `BRAIN_DECODE_PACING=first_clause_hold`
(line 97) cuts and sends the **first clause** as soon as it forms
(`BRAIN_VOICE_TTS_FIRST_CUT_CHARS`), so a leading `</think>` lands in the first
audio chunk — the one Part D times. If it appears, the smallest honest fix is a
strip in `gateway_voice/tts.py`'s existing sanitiser, named as a code change
with its reason.

### R5 — Part C.3 will hang 600 s if gx10-2's speech engines are not up first

Section 4. `enable --now brain` runs `wait-engine.sh tts` then `stt` against
`192.168.200.2:8013` and `:18801`. Ordering constraint against Part B.1, not a
defect. Pre-check with `deploy/wait-engine.sh tts --once` / `stt --once`.

### R6 — `continue_final_message` on the paced path may not survive the deepseek_v4 template

`BRAIN_DECODE_PACING=first_clause_hold` is set (line 97), and that path sends
`continue_final_message: true` with `add_generation_prompt: false`
(`gateway/gateway.py:1026-1031`; `turn/engine.py:264`). vLLM requires the final
message to be an assistant turn and the template to cooperate. Never exercised
against a deepseek_v4 template. If the second request of a paced turn 400s, the
fallback is `BRAIN_DECODE_PACING=off` — recorded, and it changes what Part D
measures against task 19, so record it loudly if used.

### R7 — `cached_tokens` may simply be absent

Section 5. Read only from `usage.prompt_tokens_details.cached_tokens`
(`gateway/gateway.py:172-175`). If this build omits it, every `cached_tokens`
in the ledger and in Part D's table is `None`, and the brief's C.1 question
("whether the prefix is cached — the `cached_tokens` count in the ledger's
first turn") has no answer from the ledger. The fallback evidence is the
alignment log line plus TTFT on turn 2 versus turn 1.

### R8 — `max_num_seqs 12` against the brain's ambient fan-out

The pair serves `--max-num-seqs 12` (`bench/25/rendered-rank0-fixed.yaml:7`).
The brain's mind loop is on (`BRAIN_MIND_LOOP=1`) and, with both tiers pointed
at one engine, its ambient consumers, the floor classifier, the intent
extractor, the history summary, the prefix warm and the interactive turn now
all queue at the same place — where previously Tier A and Tier B were two
separate engines with two separate queues. Task 18's engine-contention audit
found `mind.intent` calls straddling a third of the replies' audio windows at
p50 ~2.2 s **when they were on a different engine**. On one engine that
contention is strictly worse, and it lands on exactly the number Part D exists
to measure. Moot if R1 kills the ambient calls outright.

---

## Things I could not determine, stated plainly

- Whether `vllm:cache_config_info` is exposed by this build, and whether its
  `block_size` label reads `256`. No `/metrics` capture from the pair exists in
  `bench/`, and fetching one is forbidden here.
- Whether the pair rejects `priority: 1` (R1). Inferred from the absence of
  `--scheduling-policy priority` on its command line, not observed.
- Whether the pair's `/tokenize` accepts the brain's **messages + tools +
  chat_template_kwargs** form. Only the `prompt` form is on record
  (`bench/25/gx10-1/measure-100k.py:8`).
- Whether per-request `chat_template_kwargs` merges with or replaces
  `--default-chat-template-kwargs` on this build (R3).
- Whether `usage.prompt_tokens_details.cached_tokens` is populated (R7).
- What the deepseek_v4 chat template costs in tokens for the four tool specs —
  the 1,436-token figure is the 27B's template
  (`docs/results/12-brain-slice-3.md`) and does not carry.

Each of these is one live request away from an answer, and each of those
requests belongs to Part C proper, not to this recon.
