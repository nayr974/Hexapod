# bench/17: raw output for task 17 (gx10-2)

Every file here was produced on **`gx10-2`**. Results: `docs/results/17-gx10-2-baseline-and-speech-box.md`.

| File | What it is | Command that produced it |
|---|---|---|
| `sysinfo.txt` | Part A.1 system inventory, 687 lines, 2026-09-06T23:33:07-07:00 | `bash bench/01/collect_sysinfo.sh > bench/17/sysinfo.txt` (task 01's script, unmodified) |
| `collect_sysinfo_net.sh` | Part A.1 / D.1 network, PCIe and DMI probe; mirrors the command set of `bench/01/sysinfo-net.txt` | written for this task |
| `sysinfo-net.txt` | its output, 305 lines, 2026-09-06T23:34-07:00 | `bash bench/17/collect_sysinfo_net.sh > bench/17/sysinfo-net.txt` |
| `ping-gx10-1.txt` | Part A.2, 60 ICMP samples at 1 Hz to `gx10-1` | `ping -i 1 -c 60 -W 2 10.0.0.44` |
| `http_xfer.sh` | Part A.2 sequential 10 MiB HTTP transfer | see the script header |
| `http-download.txt` | its output: 10.01 MiB in 2.511 s, 33.42 Mbit/s | `bash bench/17/http_xfer.sh` |
| `http-parallel.txt` | Part A.2 bandwidth ceiling, 8 parallel streams: 10.05 MiB in 0.479 s, 175.95 Mbit/s | 8 concurrent `curl` runs of 26 GETs each |
| `docker-cdi.txt` | Part A.3 docker version, CDI spec, and the GPU-in-container check | `docker info`, `docker pull`, `docker run --device nvidia.com/gpu=all` |

Two notes on reproducing these:

- **The path measured is Wi-Fi to Wi-Fi.** `gx10-1` is reached at its Wi-Fi
  address `10.0.0.44`, and this box's wired port had no carrier at the time, so
  it answered from Wi-Fi `10.0.0.46`. See difference 3 in the results.
- **`curl` with several URLs needs one `-o` per URL.** A first version of
  `http_xfer.sh` passed a single `-o /dev/null`, which applies only to the first
  URL; every later body went to stdout and corrupted the `-w` accounting. The
  committed script pairs `-o /dev/null` with each URL. The number in
  `http-download.txt` is from the corrected script.

## `bench/17/partB/` — task 17 Part B

| File | What it is |
|---|---|
| `bootstrap.log` | `uv`, uv-managed Python 3.12.14, the vLLM 0.28.0 venv, its version check, and the NeMo-Speech.cpp fetch/extract/version, with timestamps |
| `fetch_models.sh` | the HF download driver; revisions are `deploy/models.lock`'s, nothing resolves `main` |
| `models-download.txt` | its output: per-repo wall time, disk delta and rate. **Wi-Fi, not wired** |
| `vad-silero.txt` | `silero_vad.onnx` taken out of the PyPI wheel; size and sha256 match task 09 |
| `check-models.txt` | `deploy/check-models.sh --full` runs, ending in 76/76 size+sha256 |
| `nemo-doctor.txt` | `nemo-speech doctor`: feature line and device list |
| `tts-image-build.txt` | packaging-repo clone at the pinned commit, the `docker build`, the new image id, and the in-image versions |
| `units-install.txt` | `systemctl --user link` of the three overlays and `systemd-analyze --user verify` |
| `wait_health.sh` | task 09's health-wait instrument with the host as a parameter (these engines are on `10.0.0.46`, not loopback) |
| `cold-start.txt` | the ordered cold start, both failed attempts and the clean one, with memory before/after |

`cold-start.txt` keeps the two failures deliberately, and both were this session's:
starting the units without first creating `~/.local/state/hexapod/log`, which every
unit header warns about and task 07 already measured (`209/STDOUT`), and an
apostrophe that broke a single-quoted `ExecStartPre`. Both are written up in the
results; a failure is a result.

## `bench/17/partC/` — task 17 Part C

| File | What it is |
|---|---|
| `standalone.py` | the probe: `/health` on all three, one STT session opened and closed, one TTS synthesis of a fixed sentence streamed as PCM with first-chunk time and RTF, one Tier B completion |
| `standalone.txt` | its output, 2026-09-07T00:53:21-07:00, engines loaded and GPU otherwise idle |

`bench/17/speech-box.env` (one level up) holds the three environment lines
`gx10-1`'s brain needs. It is committed rather than gitignored: it carries no
token, key or private URL.

Two things the probe had to learn, kept in the script's comments so the next
reader does not repeat them: Tier B needs
`chat_template_kwargs: {"enable_thinking": false}` or a short budget is spent
entirely on reasoning and `content` returns null; and the engines are on
`10.0.0.46`, not loopback, so loopback-hardcoded instruments do not see them.

## `bench/17/partD/` — task 17 Part D

| File | What it is |
|---|---|
| `recipe-pull.txt` | the recipe repo cloned at `d841fdbc…`, its contents, launcher hashes checked against `CURRENT.md`'s own published record, and sha256 for the seven patch files and two overlay sources |
| `checkpoint-plan.txt` | which checkpoint and why (the prep script's default is the superseded preview), the 0731 download, and the hash verification |
| `verify_checkpoint.py` | verifies each file against the Hub's published `lfs.sha256`, dropping each file's page cache as it goes |
| `image-provenance.txt` | where the runtime image comes from, the GHCR digest recorded before the pull, the pull itself, and the second lane's digest-pinned image |
| `glm-scoping.txt` | Part D.3: GLM-5.3-Flash from API metadata and `config.json` only |

Three things in here are failures kept on purpose:

- The **wrong checkpoint** was started first, following `prepare-dspark-model-cache.sh`'s
  default, which `DEFAULT-CONFIG.md` supersedes. ~9.7 GiB in, stopped, partial deleted,
  restarted on 0731. The two differ by 4,981 bytes in total size, so disk size would not
  have caught it.
- The **first hash verification was a false pass** — `0 ok, 0 bad`, exit 0 — because the
  script read `lfs.oid` where this endpoint publishes `lfs.sha256`. It now fails loudly
  rather than falling through to a size-only check.
- The **image pull and the hashing were each killed once for low memory.** The 155 GiB
  download left 76 GiB in page cache and MemFree at 6.7 GiB; `deploy/drop-pagecache.py`
  recovered it to 73.5 GiB. That is task 04's finding reproducing on this box, and it is
  why the verifier now fadvises each file as it finishes it.
