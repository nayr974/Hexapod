# `hexapod-vllm-iouring` — candidate per-container AppArmor profile (task 194, stage 3)

Written 2026-10-16 on gx10-1. **The profile is not loaded.** No `sudo` was used
to produce it. Loading it is Ryan's step.

- Profile: `/dev/shm/hx190/bench/194/stage3/hexapod-vllm-iouring`
- This file: `/dev/shm/hx190/bench/194/stage3/README-apparmor.md`

## What the file is

`docker-default` — as the **installed** dockerd generates it — **plus one added
rule**, `io_uring (sqpoll, override_creds),`. Nothing else differs but the
profile name. A comment-stripped diff against the rendered `docker-default`
shows exactly one added line. Deny-rule count: **15 in the dockerd template,
15 in this profile**; the deny-rule *sets* are identical in both directions
(no rule lost, none added, none reworded).

The base was extracted from the Go template embedded in `/usr/bin/dockerd`
(docker 29.2.1, build a5c7197) and the rule lines were copied from that
extraction, not retyped. The **live loaded** `docker-default` could not be read:
`/sys/kernel/security/apparmor/profiles` is `-r--r--r-- root`. That is the one
unverified input — see the profile's own PROVENANCE header.

## Read this before loading: the profile needs `--policy-features`

Measured on `apparmor_parser` 4.0.1 on this box:

- The profile carries **no `abi` line**, because `docker-default` carries none
  and this file must differ in one rule only.
- With no `abi` line the parser falls back to its *default policy feature abi*,
  which does **not** include `io_uring`. Under it the parser warns
  `io_uring rules not enforced`, and the compiled policy is **byte-identical**
  with and without the io_uring rule.
- Adding `abi <abi/3.0>,` does not help: **neither** `/etc/apparmor.d/abi/3.0`
  **nor** `/etc/apparmor.d/abi/4.0` declares `io_uring`.
- `--kernel-features` alone does not help either — compiled output unchanged.
- Only `--policy-features /sys/kernel/security/apparmor/features` makes the rule
  real: the warning disappears and the compiled policy grows by 8 bytes.

**So a plain `sudo apparmor_parser -r <file>` would load the profile with the
io_uring rule compiled away to nothing.** Use the command below as written.

## Load (Ryan, with his own sudo)

```bash
sudo apparmor_parser -r \
  --policy-features /sys/kernel/security/apparmor/features \
  /dev/shm/hx190/bench/194/stage3/hexapod-vllm-iouring

# confirm it is in the loaded set (root needed to read the profile set)
sudo aa-status | grep hexapod-vllm-iouring
```

## Verify — the probe is the proof, not the parse

The profile is a **candidate**. Its proof is the io_uring probe reporting `OK`
instead of `EPERM` from inside a container under it. Run a throwaway container
with the engine's confinement plus the new profile (the engine itself is not
touched, and Tier A keeps serving):

```bash
docker run --rm --name iou-probe-194-aa \
  --cap-add CAP_SYS_NICE --cap-add CAP_SYS_PTRACE \
  --security-opt label=disable \
  --security-opt apparmor=hexapod-vllm-iouring \
  -v /dev/shm/hx190/bench/194/stage3/iouring_probe.py:/probe.py:ro \
  <pinned-image-digest> python3 /probe.py
```

Expect the probe to print `apparmor profile: hexapod-vllm-iouring (enforce)`.
**If it prints `docker-default`, the `--security-opt` did not take and the
result means nothing.** Check that line before reading the verdict.

Then, if it passed, tighten: re-load with `io_uring (sqpoll),` alone and
re-probe. Do not leave the full-class grant in place if a narrower one suffices.

## Read this too: the EPERM is probably **not** AppArmor's

The measured evidence points at **seccomp**:

- The probe failed with `errno=1 EPERM`. AppArmor mediation denials surface as
  `EACCES` (13). Docker's builtin seccomp profile denies un-allowlisted
  syscalls with `SCMP_ACT_ERRNO` / `defaultErrnoRet: 1` = `EPERM`.
- The string `io_uring` occurs **zero** times in `/usr/bin/dockerd`, while other
  syscall names from the same embedded allowlist blobs do occur (`accept4`,
  `clone3`, `io_setup`, `ioprio_get`, `memfd_create`). `io_uring_setup` is not
  allowlisted.
- `docker info` reports `name=seccomp,profile=builtin`; there is no
  `/etc/docker/daemon.json` overriding it.
- seccomp filters run at syscall entry, **before** any LSM hook, so a seccomp
  `EPERM` short-circuits the syscall and AppArmor is never consulted.
- Independently: `docker-default` has no `abi` line either, so the
  dockerd-loaded `docker-default` most likely does not mediate `io_uring` at
  all — it could not have denied the call.

**Distinguishing experiment** (one container, ~15 s, engine untouched). Run the
probe with `docker-default` kept and seccomp dropped instead:

```bash
docker run --rm --name iou-probe-194-sec \
  --cap-add CAP_SYS_NICE --cap-add CAP_SYS_PTRACE \
  --security-opt label=disable \
  --security-opt seccomp=unconfined \
  -v /dev/shm/hx190/bench/194/stage3/iouring_probe.py:/probe.py:ro \
  <pinned-image-digest> python3 /probe.py
```

- Probe **passes** here → seccomp was the blocker, and the AppArmor profile is
  not the fix. The engine would need a seccomp profile allowing
  `io_uring_setup`, `io_uring_enter`, `io_uring_register`.
- Probe still **fails** here → seccomp is not the (only) blocker, and the
  AppArmor profile becomes the live candidate.
- Run this one **first**: it costs the same as the AppArmor test and it is the
  one that discriminates.

## Roll back

Nothing to roll back until it is loaded, and nothing in the engine's startup
references the profile until the `--security-opt` flag is added.

1. Drop `--security-opt apparmor=hexapod-vllm-iouring` from the engine's run
   command. The container reverts to `docker-default` (dockerd's default) on its
   next start. **Keep `--security-opt label=disable`** — this profile does not
   replace it.
2. Unload the profile:
   ```bash
   sudo apparmor_parser -R /dev/shm/hx190/bench/194/stage3/hexapod-vllm-iouring
   sudo aa-status | grep hexapod-vllm-iouring   # expect no output
   ```
   Do not unload while a container is running under it.

Nothing was written under `/etc/apparmor.d/`, so there is no boot-persistent
change to undo. Conversely: the profile lives in `/dev/shm` and **will not
survive a reboot** — if it is kept, it needs a real home, and
`/home/ryan/Repos/Hexapod` is the live tree and not it.

## Parse-check output obtained (no load; `-Q` = `--skip-kernel-load`)

Exit status captured bare into a variable in every case — never through a pipe.

| # | command | rc | output |
|---|---------|----|--------|
| 1 | `apparmor_parser -Q -K hexapod-vllm-iouring` | **0** | *(0 bytes — silent)* |
| 2 | `apparmor_parser -Q -K` on the same profile with the io_uring rule removed | **0** | *(0 bytes — silent)* |
| 3 | check 1 plus `--warn=rule-not-enforced --warn=abi` | **0** | missing-feature-abi fallback; `abstractions/base` abi mismatch; `io_uring rules not enforced`; `network rules not enforced` ×3 |
| 4 | check 1 plus `--policy-features /sys/kernel/security/apparmor/features` and both warn flags | **0** | only the `abstractions/base` abi-mismatch note — **no `io_uring rules not enforced`** |

Check 5, the rule's effect on the compiled policy
(`-K -S --policy-features /sys/kernel/security/apparmor/features`, rc=0 both):

| profile | bytes | sha256 (first 24) |
|---|---|---|
| with `io_uring (sqpoll, override_creds),` | 12969 | `05d656c4411f3a76c68b198a` |
| same file, rule removed | 12961 | `a49e72f14a489bb5d215cd2b` |

Differ → the rule is encoded. Under check 3's default policy abi they are
byte-identical → it is not. That is why the load command carries
`--policy-features`.

**Caution:** this parser does not validate io_uring permission names.
`io_uring (bogus_perm),` parses at rc=0 and compiles to the *same* policy as the
full class. A typo in that rule silently grants everything rather than failing.
