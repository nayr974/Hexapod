# 925: a very small vision model (Cactus-Compute/mirage) as the gist's reader

A MEASUREMENT (brief 925; decisions 348 and 371). It changes nothing the robot
runs, so no `docs/architecture/personality.md` audit row moved. Raw rows are under `bench/925/raw/` (ids and text only; no frame). Times
are UTC from gx10-2's clock. Run 2026-12-12 12:04-12:13Z on gx10-2.

**Verdict.** Mirage cannot take the gist's closed reading. Through its form interface
it gives the same three answers on every frame, a black frame included:
people 0, interruptible 0.7, and activity left blank. That holds on all 120
yardstick frames and on 11 dark ones. Its default `describe()` does see people:
it lists a "man" or "person" on 56 of the 60 frames where the live reader counts
one. It is fast on CPU, about 0.44 s per frame on one core for both calls, and it
uses 190 MB. **Against his labels** (all 120 labelled, frame mismatches 0;
the parent's read, "Score" below): live people 117/120, doing 49/58,
interruptible 92/120; mirage's form 59/120, 0/58, 74/120. Every one of mirage's
hits is an empty room or a "free" label, the one answer it always gives.

## What it is, and what was read before any run

From `bench/925/raw/fetch.txt`, `package_read.txt` and `engine_read.txt`:
- **Package:** `cactus-compute` 4.3.1 (Apache-2.0), from the PyPI wheel, sha 024b00f3...
- **Engine:** the package's pin, `libcactus.so` 4.2.2 for manylinux2014_aarch64. Its runtime wheel's sha matched the pinned release manifest (bf121e6c...).
- **Weights:** `mirage.cact` at the package's own pin, revision 76c1e9e5, 21.6 MB. Its sha (4249a0f7...) matched the pin.
- **Size:** the config is a 512-dim model stored at 2 bits. The fp32 safetensors file is 216 MB, so about 54 M parameters.
- **Fetches:** each file was fetched once with curl and no token, apart from the runs.
- **Engine source:** the GitHub tag v4.2.2 holds Python only. No C or C++ source of the engine is published. The binary was read with readelf, nm and strings, and then watched under strace.

**The Python package (source read).**
- It has telemetry: `_telemetry.py` POSTs usage counts to a supabase URL. The Cactus/Needle text agent, Whistle and the CLI call it. The Mirage path does not.
- `Mirage()` with no weights argument downloads `config.json` with `force_download` every time it is constructed (`_register_download`), even when the weights are cached. It does this before it fetches anything else.
- `CACTUS_MIRAGE_WEIGHTS` and `CACTUS_LIB_PATH` return before any download. Both were set in every run, and so was `CACTUS_TELEMETRY=0`.

**The engine (binary read).**
- It needs only libm, libc, libpthread and libdl.
- It imports no socket, connect, getaddrinfo, send, recv, exec, fork or dlopen.
- It does import `syscall` and `dlsym`, so strace is the check.
- Its only path strings are `/sys/devices/system/cpu/...`, which it uses for core capacity.
- It has no GPU backend: no string matches cuda, vulkan, opencl or gpu. No Mirage code is in the package's JAX or MLX paths.

**Every run:** `sh bench/925/run925.sh <tag> <script> ...`
- The container is the local vllm v0.28.0 image (Python 3.12, nothing pulled), with `--network none`.
- It runs as uid 1000 with a read-only root. `/tmp` is a 64 MB tmpfs.
- It runs on cores 15-18 with a 4 GiB cap.
- strace `-f -e trace=%network,%process,%file` writes to a file.

`python3 -I bench/925/strace_summary925.py strace_*.txt` gives `raw/strace_summary.txt`. Across all six runs (prep, probe, t4, t4b, t1, t1all):
- **Network calls: 0** (no socket, no connect).
- **execve:** only `python3`.
- **Writes:** only the out file. The prep run also wrote `/frames/g640`.
- **/tmp:** one temp file and one temp dir, each created and removed within 0.3 ms. They come from `filelock`'s import-time hard-link probe: `Mirage()` imports `huggingface_hub` before it checks the override.
- **Reads:** the image's own trees, `/pkg`, `/engine`, `/weights`, the frames and `/sys` cpu files.

## How the arms ran (the same 120 frames)

**Frames.** The yardstick is frozen version 2, 120 items: 66 clips and 54 gists, the 787 set.
- On gx10-1, `ls` of `~/bench-archive/perception/yardstick/<day>/` gives each item's files. A clip's frame is its middle file (`files[len//2]`), as in 787.
- Those 120 frames were copied with tar over ssh into a mode-700 `~/bench-archive/perception/yardstick/` on gx10-2, with files at mode 600.
- `prep925.py` then encoded each one once with the gist's own `downscale_jpeg` (640 px, q85, cv2 5.0.0) into `g640/`.
- **Both arms read the same bytes.** All of it was removed afterwards (see the end).

**live** (`bench/925/live925.py`, live venv, 12:11:04-12:12:25Z):
- The request is `perception.gist.TierBClient`'s body, unchanged: `GIST_SYSTEM` + `QUESTION`, `max_tokens` 81, thinking off, JUDGING sampling 0.2/0.8/20.
- It goes straight to Tier B at 192.168.88.3:8004 (`tier-b`, Qwen3.6-35B-A3B).
- Two fields are added for the bench: `priority` 10 and `user: "bench-925"` (the bench session id; the gist sends none, and none is 'reachy').
- **His activity was not checked first:** that is a store read I may not make. This arm ran beside whatever Tier B was serving.

**mirage** (`bench/925/mirage925.py`, mappings fixed in its docstring before the scored run):
- Mirage takes no free-text instruction.
- **The description** is `describe()` with no options. Its output has no sentence (`scene` is {setting, lighting, atmosphere}, then objects, regions, events), so the line is built mechanically.
- **The closed lines** are one `extract()` form with the gist's own three field names, in order:
  - `people_in_frame`: integer 0..9;
  - `activity`: the gist's seven words;
  - `interruptible`: choices 0.0..1.0.
- Each field's description is the gist's own words. A one-frame probe showed the description changes nothing: the probabilities were identical with and without it.
- The bins are 787's: free >= 0.67, occupied <= 0.33.
- A `null` value (the engine's abstain "-" won) is no answer and scores wrong.
- **Secondary rows** are named as secondary:
  - the best non-abstain choice;
  - a people count from describe()'s object names, using generic person nouns.

## Results without labels (`python3 -I bench/925/tally925.py bench/925/raw`, `raw/tally.txt`)

| | live (Tier B gist) | mirage |
|---|---|---|
| people 0 / 1 / 2+ (120) | 60 / 60 / 0 | form 120 / 0 / 0; describe-count 49 / 70 / 1 |
| doing | idle 67, desk 49, eating 4 | form: no answer 120/120 (abstain median 0.82); best non-abstain resting 44, desk 33, unknown 29, idle 8, talking 6 |
| interruptible | free 63, partly 14, occupied 43 | form: 0.7 (free) 94, no answer 26; best non-abstain 0.7 on 120/120 |
| same answer as live | - | people 60/120, doing 0/120, interruptible 59/120; describe-count people 100/120 |
| description | one sentence ("A man with a beard and glasses sits at a desk ...") | scene words + object list ("scene: office, bright, professional; objects: window, monitor, man, ...") |
| ms per frame | median 667, p90 905 (gist items 524, clip items 800); Tier B GPU, shared | 1 thread: describe 250 + form 190 = median 441, p90 550; CPU |
| memory | Tier B's resident engine (no added cost) | process peak 190 MB (VmHWM; 38 MB before load, 108 MB loaded, weights 21.6 MB); GPU: none, the engine has no GPU path |
| tokens | 410 in, 28 out (median), all `stop` | - |

**Thread count:** 4 threads are slower than 1.
- Under the same `--seccomp-bpf` strace, `raw/mirage_runs.txt` gives median 600 ms at 4 threads (t4b) against 441 ms at 1 thread (t1all).
- The 4-thread run spent 89.6 s of system time against 0.5 s for one thread, which reads as the pool spinning. The tally shows 725 ms under the slower trace that stops on every call.
- The answers are identical across thread counts: 131/131.

**Dark and empty.**
- **Black frame:** a synthetic 640x480 black frame was described as "scene: white, minimalist; objects: black square".
- **Darkened frames:** ten frames at 5% brightness (made in memory, never written) were described as dim, dark or blurry. Four of them still had a "person".
- **Form answers:** every dark and black frame got people 0, interruptible 0.7 and no activity: the same as every lit frame.
- **Empty room** (the live reader's 60 zeros):
  - Mirage's form says 0 on all 60, but it says 0 everywhere.
  - Its describe-count says 0 on 45 of the 60. On the other 15 it names a person in an empty room.

**Agreement with his labels per field, and ten disagreements verbatim each way: OWED (below).**
- What the constant answers already fix: the form's people answer is right exactly on his people=0 items (59/120 by 787's label counts). Its doing answer is 0 on the 58 non-other items. Its interruptible answer is right at most on his `free` items among the 94 it answers.
- A scorer dry run on SYNTHETIC labels (the live arm's own answers, not committed) checked that `score925.py` runs. It is not a result.

## Read

- **Mirage's form answers do not depend on the image.** They come out the same on a lit room, an empty room and a black frame. So the form cannot carry the gist's closed reading.
- **The gist's words make no difference.** The engine accepts a field description and ignores it.
- **Its detector does see people.** A people count read off describe()'s objects agrees with the live reader on 100/120 frames. That is a different reader (object detection with a noun list), not the gist's instruction.
- **Nothing in describe() answers activity or interruptible.**
- **It is cheap:** 0.44 s per frame on one CPU core, 190 MB, no GPU. It could run every few seconds beside the live units. But on these answers it would not replace the minute gist.

## Score against his labels (the parent, 2026-12-12, `bench/925/raw/score925.txt`)

Sample frozen 2026-12-05T22:24:01Z, version 2: 120 items, 120 labelled, frame mismatches 0.

| arm | people | doing | interruptible |
|---|---|---|---|
| live (Tier B gist) | 117/120 (98%) | 49/58 (84%) | 92/120 (77%) |
| mirage (form) | 59/120 (49%) | 0/58 (0%) | 74/120 (62%) |
| mirage secondary (describe count) | 97/120 (81%) | 3/58 (5%) | 74/120 (62%) |

- **By label value:** mirage's form gets people=0 59/59 and people=1 0/61; interruptible free 74/82, occupied 0/31, partly 0/7.
- **Empty room** (his people=0, n=59): live 0 on 58, mirage form on 59, describe count on 43.
- **Disagreements:** live right and mirage wrong on 62 items; mirage right and live wrong on 17, all on interruptible, where live said occupied or partly and he said free. Ten each way are verbatim in the file.

## The label read and score commands (as run)

```
# on gx10-2, from /home/ryan/build/wt-925 (store mode=ro; prints clips' three labels + mid frame name only)
(umask 077; ssh ryan@192.168.88.1 'python3 -I -' < bench/925/read_labels925.py > "$SCRATCH/labels925.json")
python3 -I bench/925/score925.py "$SCRATCH/labels925.json" bench/925/raw/live.jsonl \
  bench/925/raw/mirage_t1.jsonl bench/925/raw/items925.json bench/925/raw/score925.json > bench/925/raw/score925.txt
```

`score925.txt` gives four things:
- the per-field table for both arms (and the secondary rows);
- the per-label-value cells;
- a frame-mismatch check against the sample's own `files[len//2]`;
- ten disagreements verbatim each way, and the empty-room line.

## Left behind: nothing

These were removed by exact path after the runs:
- on gx10-2, `~/bench-archive/perception/` (the 120 frames, `g640/` and the dirs this task created);
- the scratch `m925/` (wheel, engine, weights, source tarball, strace files).

No container is left (`--rm`). No live unit was touched.
