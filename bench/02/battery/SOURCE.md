# Provenance: the forum "frozen battery"

Fetched for task 02 Part E step 1 (`docs/tasks/02-tier-b-and-floor-deadline.md`).
Nothing here has been run. See `REVIEW.md` for the line-by-line review and the
PASS/FAIL against the brief's run rule.

## Repo

| | |
|---|---|
| Repo | https://github.com/hasso5703/dgx-spark-qwen38 |
| Owner | `hasso5703` (Hasan Basbunar, `basbunarhasan@gmail.com`) |
| License | MIT |
| Default branch | `main` |
| Pinned commit | **`47d382973ad76e826afe4eb9741100fa0968f5e2`** |
| Commit date | 2026-09-03T22:33:46Z |
| Commit subject | `agent tab: fullscreen inside the cockpit (v1.7.2)` |
| Repo `pushed_at` at fetch | 2026-09-03T22:33:48Z (i.e. this commit was HEAD of `main`) |
| Fetch time (UTC) | **2026-09-04T16:46:10Z** |
| Fetched by | `curl` over HTTPS from `raw.githubusercontent.com`, path form `https://raw.githubusercontent.com/hasso5703/dgx-spark-qwen38/<sha>/<path>` |

HEAD was resolved with
`curl -s https://api.github.com/repos/hasso5703/dgx-spark-qwen38/commits/HEAD`
before any file was fetched, and every file was then fetched at that literal sha,
not at `main`.

## Files

| Local path | Repo path | Bytes | sha256 |
|---|---|---:|---|
| `bench-matrix.sh` | `bench-matrix.sh` | 5328 | `6078517736a056fea182fea9ebc77d08f4eb38fb1afd3fe7f30255b51c069b24` |
| `reference/bench.sh` | `bench.sh` | 4772 | `a42c58c78dd0eba382f6660c64415f5d4fa19f4ad54ad2189b160ac5de829e7b` |

`bench-matrix.sh` was given the executable bit locally (`chmod +x`); the byte
content is unmodified. `reference/bench.sh` is left non-executable on purpose.

### Integrity cross-check

The git blob hash of each fetched file was recomputed locally and compared with
the tree entry at the pinned commit, which proves the raw fetch is byte-identical
to the commit content (not just to whatever `main` served):

| File | local `git hash-object` | tree entry at `47d3829` |
|---|---|---|
| `bench-matrix.sh` | `0bd2fd84269afabcd34278d53bc25ea53dd7137f` | `0bd2fd84269afabcd34278d53bc25ea53dd7137f` |
| `bench.sh` | `b681f789fea6c8aa157063def88553388d955f66` | `b681f789fea6c8aa157063def88553388d955f66` |

Both match. Blob sizes also match the tree (5328 / 4772).

## Why only these two files

`bench-matrix.sh` is fully self-contained: it is a bash preamble plus a single
`python3 - <<'PYEOF'` heredoc. It **sources nothing, execs no script in the repo,
and reads no prompt file** — the 8 prompts are literals inside the heredoc. So
there are no helpers to fetch. Verified by reading every line (`REVIEW.md`).

`reference/bench.sh` is **not** a dependency of `bench-matrix.sh` and is not what
Part E asks to run. It is the repo's other, streaming instrument (the one behind
the "50 tok/s greedy median" headline, `tuned-recipes.md` §5.6). It is kept here
only so the two instruments can be compared without a second network fetch, and
because it cannot be pointed at Tier A without editing it (hardcoded
`127.0.0.1:$PORT`, hardcoded model id `qwen3.8-27b`, hard requirement on
`$HOME/.config/qwen38/api-key`). It was reviewed too; see `REVIEW.md` §8.

The rest of the repo (installer, systemd templates, Docker image build, the
`dflash2/` and `flash-sglang/` overlays, the cockpit dashboard) is out of scope
for Part E and was deliberately **not** fetched.

## Re-fetch command (reproducible)

```
SHA=47d382973ad76e826afe4eb9741100fa0968f5e2
curl -fsSLO "https://raw.githubusercontent.com/hasso5703/dgx-spark-qwen38/$SHA/bench-matrix.sh"
sha256sum bench-matrix.sh   # 6078517736a056fea182fea9ebc77d08f4eb38fb1afd3fe7f30255b51c069b24
```
