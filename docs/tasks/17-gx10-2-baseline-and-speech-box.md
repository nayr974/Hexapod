# Task 17: gx10-2 baseline, and the speech engines on a second box

For the worker on `gx10-2`. Ryan brought the second GX10 online on
2026-09-06 with a Remote Control session, without the QSFP cable between
the boxes yet. Two things it is for now. First, parity: the box described
and brought to the same software baseline as `gx10-1`, using the scripts
and lockfiles the first box produced, so nothing is measured twice. Second,
the two-box question the whole of tasks 02 to 14 kept arriving at: every
remaining second of first-audio latency and every underrun on `gx10-1`
comes from the reply's decode and the speech engines time-slicing one GPU.
This task puts the speech engines on `gx10-2`, reachable over the LAN, so
that `gx10-1`'s brain can be pointed at them and the contention measured
with a second GPU, before the cable and before any decision about what
runs where on the robot. Ryan's later intent, DeepSeek V4 Flash across the
pair, gets its preparation in Part D and waits for the cable.

Read `CLAUDE.md` first, then `REWRITE-PLAN.md` sections 3 and 6.2,
`DESIGN-SUMMARY.md` 6.3, and the task 01, 02, 05, 06, 07 and 09 results
for what `gx10-1` measured and how. This box's numbers are recorded the
same way and are not assumed equal to the first box's.

Results go to `docs/results/17-gx10-2-baseline-and-speech-box.md`. Raw
output under `bench/17/`. Every file names the box it was taken on.

## Part A: identity and position

1. `bench/01/collect_sysinfo.sh` run on this box into `bench/17/sysinfo.txt`,
   and the task 01 Part A summary table repeated for it, noting every
   difference from `gx10-1` (firmware, driver, kernel, DGX OS, memory,
   NVMe, the ConnectX-7 state).
2. Network position: every interface with its address and link state; the
   path to `gx10-1` (its Wi-Fi address is `10.0.0.44`; its Ethernet port is
   the robot's head link and not on the LAN); `ping` at 1 Hz for 60 s and a
   10 MB HTTP transfer each way against `gx10-1`'s console static path, so
   the LAN hop between the boxes has numbers.
3. `docker info` and the CDI check from task 02 Part G. If the socket is
   refused, record it; Ryan adds the docker group and the box needs the
   page-cache rule and the `sg docker` wrapper task 07 found until a
   reboot.
4. Push access: this box needs its own deploy key on the repository. The
   worker generates no keys and edits no SSH config; record whether
   `~/.ssh/id_ed25519.pub` exists and, if not, that Ryan runs
   `ssh-keygen -t ed25519 -N "" -C "gx10-2 hexapod worker"` and adds the
   public key as a write deploy key, and that `origin` must be the SSH
   remote. Until then, results are committed locally and the worker says
   so.

## Part B: parity

1. `uv` and the vLLM 0.28.0 venv as task 01 Part D built it (the wheel,
   the uv-managed Python with headers, `PATH` for the FlashInfer JIT), and
   the NeMo-Speech.cpp binary as task 04 fetched it.
2. Models per `deploy/models.lock`: download what this box needs for the
   speech role (the TTS weights and tokenizer, the STT model, Tier B's
   weights; Tier A's weights too, since Part D wants the box able to serve
   it), verify every hash with `deploy/check-models.sh`, and record the
   download times and the disk used.
3. The faster-qwen3-tts image: built locally from the same packaging repo
   commit and upstream pin `deploy/models.md` records for `gx10-1`, since
   the image is local-only there; record the new image id and that the two
   boxes' images were built from the same inputs.
4. Units: install `stt-nemo-speech.service`, `tts-qwen3-vc.service` and
   `tier-b-vllm.service` as user units on this box (`make units-install`
   after adjusting for the box: no `tier-a` dependency, since Tier A stays
   on `gx10-1`; record the unit diffs as `deploy/gx10-2/` overlays, not
   edits to the shared units), linger enabled, the page-cache drop where
   task 07 put it, cold start in order, `/health` on all three. Tier B at
   0.20 as on the first box; with no Tier A here, note what memory is left
   and do not change the fraction.

## Part C: the speech engines on the LAN

1. Bind the three engines on this box's LAN address as well as loopback:
   the STT server, the TTS container's port, and Tier B. None of the three
   authenticates; the LAN is Ryan's home network and this is an experiment,
   so record the exposure in the results and in `deploy/gx10-2/README.md`,
   and bind only the LAN interface, never `0.0.0.0`.
2. Verify from `gx10-1` (ask its worker through the planning session, or
   run `curl` from this box against itself first): `/health` on each, one
   STT session opened and closed, one TTS synthesis of a fixed sentence
   through the streaming endpoint with its first-chunk time and real-time
   factor recorded on this box with the GPU otherwise idle, and one Tier B
   completion. These are this box's standalone numbers.
3. Record the exact URLs and the environment lines `gx10-1`'s brain needs
   to point at them (`BRAIN_STT_URL`, the TTS adapter's base URL, the
   gateway's Tier B `base_url`, whatever the brain's config calls them;
   read `brain/` in this repo for the names) in
   `bench/17/speech-box.env`, gitignored if it carries anything private,
   otherwise committed. The measurement itself, the brain on `gx10-1`
   pointed at these engines and ten harness turns, is `gx10-1`'s task 18;
   this part ends when the engines are reachable and their standalone
   numbers are recorded.

## Part D: the pair, prepared and not run

1. The ConnectX-7 on this box: the task 01 probe (`journalctl -b` for
   `mlx5_core`, `/sys/bus/pci/devices/*/power/runtime_status` for the two
   root ports), so the box's own state is on record before a cable exists.
2. The DeepSeek V4 Flash recipe Ryan wants to try
   (`DESIGN-SUMMARY.md` 6.3 and its sources): the image and patch files,
   pulled and hash-verified, the model checkpoint the recipe names
   downloaded to this box with its hashes, the memory it will need per box
   written down against what this box has, and a written plan for the
   two-box launch (interfaces, addresses, NCCL environment, the order the
   two vLLM ranks start) as `docs/tasks/drafts/pair-launch-plan.md`.
   Nothing is launched: without the cable there is no second rank, and the
   recipe wants the whole box.
3. GLM-5.3-Flash's recipe from the same section, scoped only: image, model,
   memory, what differs from the DeepSeek plan. No downloads beyond the
   config files.

## Acceptance

- Part A's table and network numbers, the docker and push-access states.
- Part B's parity record: venv, models verified, image built, three units
  cold-started, with this box's cold-start timings.
- Part C's standalone engine numbers on this box and the environment
  lines `gx10-1` needs.
- Part D's checkpoint on disk with hashes and the launch plan written.
- Everything recorded with commands, versions and times as `CLAUDE.md`
  requires; committed locally if push access is not yet there, and said so.

## Ryan's parts

- The docker group on `gx10-2` (`sudo usermod -aG docker ryan`), and if the
  daemon is down as it was on the first box, the same restart.
- The deploy key for `gx10-2`: run the `ssh-keygen` line in Part A.4 on
  the box, add the public key as a write deploy key on the repository, and
  say so; or paste the public key to the planning session, which can add
  the box's key to nothing but can relay it.
- The QSFP cable, when it arrives, is the start of the pair bench.

## Out of scope

Anything on `gx10-1` (its worker owns it), the robot, the brain's code,
launching any pair model, and any engine or model change on the first box.
If something blocks a step, record it and continue.
