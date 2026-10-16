# 194 stage 3: the blocker is SECCOMP, not AppArmor. gx10-1, 2026-10-16.

The AppArmor profile in this directory is a **dead end, kept for the record**.
It was written because the EPERM was assumed to be AppArmor's. It is not.

## The discriminating experiment

Two throwaway containers from the pinned image digest, identical but for one
flag, each running a single `io_uring_setup(425, 8, &params)` with a zeroed
struct (flags == 0). Caps, label=disable and the image all match the live
engine's confinement. No GPU, no host network, no published port.

| arm | apparmor profile | seccomp | result |
|---|---|---|---|
| 1 (control) | `docker-default (enforce)` | builtin, `Seccomp: 2` | **EPERM (errno 1)** |
| 2 | `docker-default (enforce)` -- KEPT | `unconfined`, `Seccomp: 0` | **OK, fd=3, features=0x3ffff** |

AppArmor was identical in both arms and enforcing in both. Only seccomp
changed, and that flipped the outcome. **docker-default was never the blocker.**

Corroboration, each with a sound control:
- `io_uring` occurs **0 times** in `/usr/bin/dockerd` (docker 29.2.1), against
  non-zero controls in the same call: io_setup 1, ioprio_get 1, memfd_create 1,
  clone3 1, accept4 3. So io_uring_setup is not in the builtin allowlist.
- `docker info` reports `name=seccomp,profile=builtin`, and
  `/etc/docker/daemon.json` is ABSENT, so the builtin profile is in force.
- seccomp filters at syscall entry, before any LSM hook, so a seccomp EPERM
  short-circuits the call and AppArmor is never consulted.
- errno is **1 (EPERM)**, which is seccomp's defaultErrnoRet; AppArmor
  mediation denials surface as EACCES (13).
- Decisively, from the kernel's own published mask
  (`/sys/kernel/security/apparmor/features/io_uring/mask` = `sqpoll
  override_creds`): **neither permission is checked for a bare setup.** `sqpoll`
  is consulted only when IORING_SETUP_SQPOLL is passed and `override_creds`
  only for IORING_REGISTER_PERSONALITY. The probe passes flags == 0. So no
  AppArmor io_uring rule of any form could have changed this call's outcome.

## Two traps in the AppArmor file, recorded because they are general

1. **The rule silently does nothing without `--policy-features`.** With no
   `abi` line -- which is what docker-default has, so what the profile
   reproduces -- the parser warns `io_uring rules not enforced` and the
   compiled policy is **byte-identical with and without the rule**. Neither
   `abi <abi/3.0>,` nor `--kernel-features` rescues it; neither
   `/etc/apparmor.d/abi/3.0` nor `abi/4.0` declares io_uring. Only
   `--policy-features /sys/kernel/security/apparmor/features` makes the grant
   real (policy grows by 8 bytes).
2. **A typo in an io_uring rule fails OPEN.** `io_uring (bogus_perm),` parses
   at rc=0 -- this parser does not validate io_uring permission names -- and
   compiles to the same policy as the full class. So a parse-check passing is
   not evidence a grant exists. My own earlier "all five syntaxes parse, rc=0,
   with a sound control" proved the harness and said nothing about the grant.

## What the fix actually requires, and what is NOT on this box

A minimal grant is docker's builtin allowlist **plus** io_uring_setup (425),
io_uring_enter (426) and io_uring_register (427), selected per container with
`--security-opt seccomp=<file>`. Two facts shape the decision:

- **Selection needs no root.** Arm 2 above proves a non-root user can pass
  `--security-opt seccomp=`, so unlike the AppArmor profile this needs no sudo
  load. It is a per-container flag, not a host change.
- **The builtin profile is NOT on disk.** Checked: no seccomp.json under
  /usr/share/containers, /etc/docker, /usr/share/docker, docker.io's examples
  or a snap path, and nothing seccomp-shaped shipped by dpkg. It is generated
  in Go inside dockerd. So "builtin plus three syscalls" cannot be built by
  editing a file here, and the allowlist must NOT be retyped from memory --
  a 300-name list reconstructed by guess is the same fault class as a guessed
  JSON path, with a security blast radius.

The options, with their costs, for whoever rules:
  (a) fetch moby's default.json for v29.2.1, add the three syscalls, and
      VALIDATE it two ways -- probe passes with io_uring added, and probe still
      EPERMs with the fetched profile unmodified (which proves the fetched file
      is equivalent to builtin for this purpose rather than merely permissive);
  (b) `--security-opt seccomp=unconfined` on the engine -- one flag, no sudo,
      and far broader than three syscalls;
  (c) a daemon-level profile in /etc/docker/daemon.json -- needs root and is
      host-wide for every container;
  (d) a build whose PLE path does not need io_uring.
This session takes none of them: the grant is a security decision, and the
AppArmor route recommended under RYAN-DECISIONS 82 targets a mechanism that
these measurements rule out.

Containers left behind (docker rm is refused here): iou-probe-194,
iou-arm1-default, iou-arm2-seccomp, t194-provenance. All exited or created,
none running.
