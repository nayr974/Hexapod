# Review of `bench-matrix.sh` — the forum's frozen battery

Task 02 Part E step 1. Source, commit and hashes: `SOURCE.md`.
Reviewed at commit **`47d382973ad76e826afe4eb9741100fa0968f5e2`**, 96 lines,
5328 bytes, every line read. **The script has not been run.**

## 1. One-line summary (for the results file)

> `bench-matrix.sh` (`hasso5703/dgx-spark-qwen38` @ `47d3829`) is a 96-line
> bash+python3-stdlib battery that sends 8 fixed single-turn prompts (math/code/
> explain/reasoning/prose across EN, DE, FR) twice each at `temperature 0`,
> non-streaming, concurrency 1, to one OpenAI-compatible `/v1/chat/completions`
> endpoint, and reports decode tok/s per prompt as the two-call delta
> `(completion_tokens@680 - completion_tokens@80) / (wall_time@680 -
> wall_time@80)`, which cancels TTFT and prefill; it writes one JSON file,
> `bench-matrix-<LABEL>.json`, in the current directory and nothing else.

## 2. Verdict against the brief's run rule

The brief allows running it only if it does nothing beyond HTTP calls to the URL
we give it and writing files under the current directory.

### **PASS.**

Why, concretely, from the code:

- **Every network call goes to `$BASE_URL` and nowhere else.** There is no
  hardcoded hostname, IP, domain or URL anywhere in the file except the
  `$BASE_URL`/`$BASE` variables we set. No telemetry, no result upload, no
  update check, no dependency download. The closing line prints
  `"(post it: results are comparable...)"` — that is advice to the human; the
  script posts nothing.
- **Exactly one file is written**, `bench-matrix-<LABEL>.json`, via
  `json.dump(out, open(path, "w"))` with `path = f"bench-matrix-{LABEL}.json"` —
  a bare relative name, so it lands in the process's current working directory.
  No absolute paths, no `mkdir`, no temp files, no logs, no dotfiles. The python
  program itself is fed to `python3` on **stdin** (`<<'PYEOF'`), so not even a
  scratch `.py` is created.
- **Nothing is deleted, moved, chmod'd or chown'd.** No `rm`, `mv`, `unlink`,
  `os.remove`, `shutil`, `truncate`.
- **No privilege escalation, no package management, no containers.** No `sudo`,
  `su`, `doas`, `pkexec`, `systemctl`, `docker`, `podman`, `apt`, `pip`, `uv`,
  `hf`, `git`, `make`, no `curl | sh` / `wget | bash`, no `eval`, no `exec` of a
  downloaded artifact, no `os.system`, no `subprocess`, no `pickle`.
- **The only external binaries invoked** are `curl` (reachability probe),
  `python3`, and shell builtins/coreutils `echo`, `tr`, `tail`, `sleep`, `cat`
  (`cat` only on the branch described in §3, which our invocation does not take).
- **No listener, no background process, no signal handler, no `trap`.**
- **`$HOME` is touched in exactly one place, and only as a read, and only if we
  let it** — see §3. Under the invocation in §6 it is not touched at all.

The one thing worth stating out loud rather than burying: the script **is** an
arbitrary-prompt client pointed at whatever endpoint we name, and it will put
whatever API key it finds into an `Authorization: Bearer` header **on requests to
that endpoint only**. Since the endpoint is our own loopback Tier A and the key
is empty, nothing leaves the box.

## 3. The single `$HOME` access, and how it is suppressed

```
KEY_FILE="${API_KEY_FILE:-$HOME/.config/qwen38/api-key}"      # line 18
API_KEY="${API_KEY-$( [ -s "$KEY_FILE" ] && cat "$KEY_FILE" || true )}"   # line 19
```

This is a **read** of `~/.config/qwen38/api-key` (the key the repo's own
installer would have written). It is never written to, and the value is used only
as a bearer token on requests to `$BASE_URL`.

Note the expansion is `${API_KEY-...}`, **not** `${API_KEY:-...}`. Bash expands
the default word only when the parameter is *unset*, so passing `API_KEY=`
(set-but-empty, as `tuned-recipes.md` §7.1 already does) means the command
substitution never runs and the file is never opened. Verified empirically on
this box with an instrumented copy of those two lines:

```
$ API_KEY= bash t.sh     ->  API_KEY=[]              (no side effect)
$ bash t.sh              ->  SIDE-EFFECT-RAN
                             API_KEY=[]
```

On gx10-1 the file does not exist anyway (`/home/ryan/.config/qwen38/` is absent),
so even the unset path is a harmless stat-and-skip. Pass `API_KEY=` regardless.

## 4. Complete side-effect inventory

| Class | What the code does | Where |
|---|---|---|
| Network (bash) | `curl -s -m 5 "$BASE_URL/v1/models"`, up to 3 attempts with `sleep 5` between; `exit 1` if all three fail | l.22–26 |
| Network (python) | `GET $BASE/v1/models`, timeout 10 s, failure swallowed (`served = "?"`) | l.66–71 |
| Network (python) | `POST $BASE/v1/chat/completions`, timeout **900 s** each, **17 calls total** (1 warm-up + 8 probes × 2) | l.47–63, 77, 80–81 |
| Network — other hosts | **none** | — |
| Files written | `./bench-matrix-<LABEL>.json` (relative → cwd), one file, overwritten if present | l.93–94 |
| Files read | `$API_KEY_FILE` (default `$HOME/.config/qwen38/api-key`) — only when `API_KEY` is unset; see §3 | l.18–19 |
| Env read | `PORT`, `BASE_URL`, `MODEL`, `API_KEY_FILE`, `API_KEY`, `LABEL`, `HOME` | l.15–20 |
| Env exported to child | `BASE_URL`, `MODEL`, `API_KEY`, `LABEL` (prefix assignment on the `python3` call only — the parent shell's environment is not mutated) | l.28 |
| stdout/stderr | a header, one line per probe, one "written:" line | l.73–95 |
| Exit behaviour | `set -euo pipefail`; `exit 1` if no server; `SystemExit` on HTTP error or on a missing `usage.completion_tokens` | l.14, 24, 58, 62 |
| `sudo` / privilege | none | — |
| Package installs | none | — |
| Docker | none | — |
| Deletion | none | — |
| Shell-out / eval | none beyond the `curl` probe and the `cat` in §3 | — |

## 5. What it measures, exactly

**Prompts — 8, fixed, single-turn, no system prompt, no few-shot.** They are
literals in the heredoc (l.36–45) and the header says not to edit them in place
("Add a v2 battery instead"), which is what makes rows comparable with
`tuned-recipes.md` §5.9. Token lengths below are measured with the **Tier A
tokenizer** (`unsloth/Qwen3.8-27B-NVFP4`, snapshot `57926ba`), user content only,
no chat template, no special tokens:

| # | Probe label (verbatim) | Language | Content type | chars | tokens |
|---|---|---|---|---:|---:|
| 1 | `math (EN, eval-style)` | EN | GSM8K-style word problem ("Natalia sold clips…", "Think step by step.") | 150 | 43 |
| 2 | `code (EN)` | EN | write an LRU cache class, O(1) get/put, docstrings + usage example | 112 | 27 |
| 3 | `code (DE)` | DE | write a `RingBuffer` class, O(1) push/pop, docstrings + test | 95 | 24 |
| 4 | `technical explain (FR)` | FR | explain a B-tree index in a relational DB, with an insertion example | 130 | 27 |
| 5 | `reasoning (FR)` | FR | two-train meeting-time problem, Paris/Lyon, show the reasoning | 172 | 64 |
| 6 | `free prose (EN)` | EN | descriptive prose, autumn-forest walk | 150 | 32 |
| 7 | `free prose (FR)` | FR | same prompt in French | 158 | 41 |
| 8 | `free prose (DE)` | DE | same prompt in German | 189 | 43 |

Range 24–64 tokens, consistent with `tuned-recipes.md` §5.6's "~20–60 tokens".
Plus one discarded warm-up call, `"Say OK."` (3 tokens) at `max_tokens 24`.

All eight are benign natural-language/coding prompts. Nothing adversarial, no
jailbreak, no prompt injection, no PII, no request that would make our server do
anything but generate text.

**Sampling and transport**

| Knob | Value | Line |
|---|---|---|
| `max_tokens` pair | **80 then 680** (delta 600 decoded tokens) | l.80–81 |
| `temperature` | **0.0** (greedy) — no `top_p`, `top_k`, `seed`, `stop`, `n` sent | l.49 |
| Streaming | **no** — `stream` is absent, so a single blocking POST per call | l.48–49 |
| Concurrency | **1** — a plain sequential `for` loop, no threads, no async | l.79 |
| Request body | exactly `{model, messages:[{role:user,content}], temperature, max_tokens}` — nothing else | l.48–49 |
| Headers | `Content-Type: application/json`, plus `Authorization: Bearer <key>` only if the key is non-empty | l.50–52 |
| Timeout | 900 s per completion, 10 s for `/v1/models` | l.56, 69 |

**tok/s formula.** For each probe, `d, c = call(prompt, max_tok)` returns the
**wall-clock duration of the whole HTTP request** and `usage.completion_tokens`
from the response body. Then (l.87):

```
tps = (c2 - c1) / (d2 - d1)          # c,d from the 680-token and 80-token calls
```

Because both calls carry the same prompt, prefill/TTFT/HTTP overhead appear in
both `d1` and `d2` and cancel in the difference — decode rate net of prefill,
without needing streaming support. A cell is **refused** (`tok_s: null`, printed
as "unreliable sample") if `c2 - c1 < 50` **or** `d2 - d1 < 2.0 s` (l.82–86),
which catches short answers, cold starts and cache artefacts.

**Output.** A human table on stdout, and `bench-matrix-<LABEL>.json` containing
`battery_version` (1), `endpoint`, `model_id` (read back from `/v1/models`, first
entry), `method` string, and `results` = `[{probe, tok_s}, …]`. Note it records
**only** tok/s per probe — no timestamps, no raw token counts, no durations. If
we want those for the results file we take them from the stdout capture and from
the server's own metrics, not from this JSON.

## 6. Exact invocation for our Tier A

`/v1` is appended by the script (`f"{BASE}/v1/chat/completions"`, `"$BASE_URL/v1/models"`),
so **`BASE_URL` must NOT carry a `/v1` suffix**. `MODEL` must match Tier A's
`--served-model-name`, which `bench/01/vllm/serve.sh` line 25 sets to `tier-a`.
The output file lands in the **current working directory**, so `cd` first.

```
cd /home/ryan/Repos/Hexapod/bench/02/battery
BASE_URL=http://127.0.0.1:8000 \
MODEL=tier-a \
API_KEY= \
LABEL=partd-mtp3 \
./bench-matrix.sh 2>&1 | tee bench-matrix-partd-mtp3.txt
```

→ writes `bench-matrix-partd-mtp3.json` (and the tee'd stdout) in that directory.

`tuned-recipes.md` §7.1's `BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY=`
is **verified correct against the code at this commit**; `LABEL` is optional but
should be set, because its default is `$BASE_URL` stripped to alphanumerics and
truncated to the last 12 characters (l.20), which would name the file
`bench-matrix-1270018000.json` — useless for an A/B where every run has the same
URL. Use a distinct `LABEL` per configuration (`partd-mtp3`, `mtp2`, `mtp4`,
`mtp5`, `dflash2`) or each run overwrites the last.

`PORT` is only a fallback used to build the default `BASE_URL` (default 30000,
the repo's SGLang port); it is ignored once `BASE_URL` is given.

## 7. Dependencies — checked on gx10-1, 2026-09-04

| Need | Present | Version / path |
|---|---|---|
| `bash` | yes | 5.2.21(1) aarch64, `/usr/bin/bash` |
| `curl` | yes | 8.5.0, `/usr/bin/curl` |
| `python3` | yes | 3.12.3, `/usr/bin/python3` |
| `jq` | yes | jq-1.7, `/usr/bin/jq` — **not used by the script**; handy for reading the JSON afterwards |
| `bc` | yes | 1.07.1, `/usr/bin/bc` — **not used by the script** |

**No third-party python packages are needed.** The heredoc imports only
`json, os, time, urllib.request` (l.29) — all stdlib. Verified importable in the
system interpreter. So **run it with the system `python3`**; there is no reason to
involve `/home/ryan/venvs/vllm/bin/python` (which has `httpx`/`openai`), and no
CLAUDE.md conflict, because nothing is installed into the system Python.

One latent detail: line 57 catches `urllib.error.HTTPError` while only
`urllib.request` was imported. This works — `urllib.request` imports
`urllib.error` as a side effect — but it means a *non*-HTTP failure
(`URLError`, connection refused, timeout) escapes as an unhandled traceback
rather than the intended message. Cosmetic; not a reason to hold the run.

## 8. Notes for whoever runs it (behaviour, not security)

1. **Thinking is not disabled.** The body carries no `chat_template_kwargs`,
   `enable_thinking` or `reasoning_effort`. On Tier A (which needs a reasoning
   parser) reasoning tokens are still counted in `usage.completion_tokens`, so
   they are included in the tok/s. That is the same condition as post #51's
   `bench-matrix.sh`-on-vLLM+unsloth+MTP row (~21.4 average), so the comparison
   in `tuned-recipes.md` §5.9 holds — but it is **not** the thinking-off
   condition task 01's load-generator runs used. Record it in the results file.
2. **No `priority` field is sent**, so on a `--scheduling-policy priority` server
   every probe runs at the default priority.
3. **Prefix caching will hit.** The 80-token and 680-token calls send the
   identical prompt back to back, so the second call's prefill is served from
   cache on a prefix-caching server. This is deliberate (it is part of what the
   delta cancels), but it means the battery does not exercise cold prefill at
   all, and it will inflate the prefix-cache hit rate on any metrics scraped over
   the same window.
4. **Runtime**: 17 blocking calls, ~600 decoded tokens each on the 680-token
   half. At 16–20 tok/s that is roughly 8–12 minutes per battery. Per-call
   timeout is 900 s, so a wedged server stalls a long time before erroring.
5. **`set -e` plus `SystemExit`**: any HTTP error aborts the whole battery
   mid-way and no JSON is written. Partial results exist only in the tee'd
   stdout — hence the `| tee` in §6.
6. **The box must be otherwise idle.** `tuned-recipes.md` §6.2 item 3 puts
   8–30 % on box load, and Part E step 2 asks for `uptime`, load average and
   time-since-server-start alongside each row.

## 9. `reference/bench.sh` — reviewed, not to be run as-is

Fetched only for context (`SOURCE.md` explains why). 87 lines, read in full.
Same shape and same class of side effects: `set -euo pipefail`, a `curl` health
probe, one `python3` stdin heredoc, stdlib only, no writes at all (it prints and
exits), no sudo/docker/installs/deletions, no host but `127.0.0.1:$PORT`.

It is **not usable against Tier A without editing it**, and Part E does not ask
for it:

- it *requires* `$HOME/.config/qwen38/api-key` to exist and be non-empty, and
  `exit 1`s otherwise (l.7) — no `API_KEY=` escape hatch;
- `BASE` is hardcoded to `http://127.0.0.1:$PORT` with no `BASE_URL` override;
- the model id is hardcoded `"qwen3.8-27b"` (l.35), which our server would 404;
- it probes `/health`, not `/v1/models`.

Behaviourally it is the *other* instrument: **streaming**, decode net of TTFT
measured from first to last content chunk, 4 probes × 2 repeats (code greedy
1200 tok; reasoning greedy 1200 tok; math temp 0.6 2048 tok; free prose greedy
800 tok), and the prose probe is **excluded from the reported median by design**
(l.30, l.76). That is the "50 tok/s greedy median" headline of
`tuned-recipes.md` §5.6 — a median of three structured probes with the worst
content type removed. It is *not* comparable to §5.9's table. If a streaming
number is ever wanted for Tier A, write our own rather than editing this one, so
the pinned copy stays a faithful record of the source.

## 10. Mechanical audit (so the reading can be re-checked cheaply)

```
grep -nEi 'sudo|doas|pkexec|systemctl|docker|podman|apt-get|pip |uv |npm|rm -|rmdir|unlink|
shutil|os\.remove|os\.system|subprocess|eval|exec |pickle|chmod|chown|mkdir|>>|tee |nc |ssh |
scp |git |wget|https?://' bench-matrix.sh
```

returns three lines, all benign and all accounted for above:

- l.10 — a `BASE_URL=http://127.0.0.1:8000` example in the header comment;
- l.16 — the `BASE_URL` default, `http://127.0.0.1:$PORT`;
- l.37 — the math prompt, which matches only because the probe label contains the
  substring **"eval"** in *"eval-style"*.

`grep -nE 'open\(|json\.dump'` finds exactly one write (l.94) and one read (l.19,
the API-key `cat`). `grep -nE 'BASE|URL|http'` finds no host other than
`$BASE_URL`. Both greps are reproduced here so the next reader can confirm the
verdict in seconds rather than re-reading 96 lines.

## 11. Status

Fetched, hash-verified against the commit tree, read line by line, reviewed.
**Not run.** Part E step 2 onward (running it against Tier A, the
`num_speculative_tokens` A/B, DFlash2) is still to do.
