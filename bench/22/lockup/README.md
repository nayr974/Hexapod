# The `gx10-2` kernel lockup of 2026-09-08, 02:30–02:44Z

Raw kernel evidence for the incident recorded in
`docs/results/22-speech-box-keys.md`. Box: `gx10-2`. Kernel
`6.17.0-1032-nvidia #32-Ubuntu`, ASUSTeK GX10, BIOS
`GX10DGX.0105.2026.0505.1153`.

## The finding, in one line

**`mstflint` was run against the ConnectX-7 and its out-of-tree
`mstflint_access` module dereferenced a NULL function pointer inside a PCI
config read, dying with interrupts disabled and a held preempt count. RCU
never recovered, and the box locked up and had to be powered off by hand.**

The robot lost its voice as a consequence. The TTS engine was not at fault.

## Files

| file | what |
|---|---|
| `kernel-b-1.txt` | `journalctl -b -1 -k -o short-precise`, the whole kernel log of the boot that died (306 KB) |
| `last-300-before-boot.txt` | the last 300 lines of the full journal before the reboot marker — userspace as well as kernel (40 KB) |

The **complete** journal of that boot is too large for `bench/` under
`CLAUDE.md`'s 5 MB rule and is on the box:

```
~/bench-archive/22/gx10-2-lockup-20260908.journal.txt
2,403,597 bytes, 17,885 lines
sha256  f7b7d11c39ee6a999c55643112ae4bac58c800db67ff490fbb9ff4525185b52b
```

## The first fault, verbatim

```
Sep 07 19:30:36.336554  Internal error: Oops: 0000000086000004 [#1]  SMP
Sep 07 19:30:36.336671  CPU: 9 UID: 0 PID: 988544 Comm: mstflint Tainted: G  O  6.17.0-1032-nvidia
Sep 07 19:30:36.336678  Tainted: [O]=OOT_MODULE
Sep 07 19:30:36.336711  pc : 0x0
Sep 07 19:30:36.336720  lr : pci_bus_read_config_dword+0x8c/0x118
                        Call trace:
                          0x0 (P)
                          pci_read_config_dword+0x3c/0x98
                          _vendor_specific_sem+0xc0/0x178 [mstflint_access]
                          mst_ioctl+0x1844/0x1cd8 [mstflint_access]
                          unlocked_ioctl+0x30/0x90 [mstflint_access]
                          __arm64_sys_ioctl+0xd0/0x160
Sep 07 19:30:36.336982  note: mstflint[988544] exited with irqs disabled
Sep 07 19:30:36.336993  note: mstflint[988544] exited with preempt_count 1
```

`pc : 0x0` with `lr` in `pci_bus_read_config_dword` is a call through a NULL
function pointer — the PCI config accessor for that bus was not populated,
and `mstflint_access` called it anyway from its `_vendor_specific_sem`
path (the vendor-specific semaphore it takes before touching the card).

**The two `note:` lines are why the box did not survive it.** The process was
killed *inside the kernel with interrupts disabled and `preempt_count 1`* —
it never released what it held. A single driver oops is usually survivable;
one that leaks a preempt count and an IRQ-disabled section on a CPU is not,
because nothing can ever again reach a quiescent state on it.

## Timeline

| time (UTC) | event |
|---|---|
| **02:30:36** | `mstflint` oops. Kernel tainted `D`=DIE. Process exits with IRQs disabled, `preempt_count 1` |
| 02:31:39 | last successful TTS request (from `gx10-1`'s trace) — the box is already limping |
| **02:31:46** | `rcu: INFO: rcu_preempt detected stalls on CPUs/tasks` — first RCU stall |
| ~02:32 | `192.168.200.2:8013` still accepts TCP but answers nothing; two brain requests hang established |
| 02:34:56 | further call traces, now on `swapper/9` — the idle path itself is stuck |
| **02:41:10** | `watchdog: BUG: soft lockup - CPU#10 stuck for 22s! [rcu_exp_gp_kthr:17]` |
| 02:41:38 | soft lockup, 48s |
| 02:43:02 | soft lockup, **127s** — five in total |
| 02:42:48 | `systemd-logind: Failed to get load state of poweroff.target: Connection timed out`; GNOME shutdown times out |
| — | **Ryan at the console: the desktop login spinning, and the power button not shutting the box down. He hard-powered it off.** That is this lockup seen from the front |
| **02:43:50** | boot |
| 02:46:40 | all three engines healthy again on the fabric, unattended |

Earlier evidence, before anything looked wrong: a 47 s reply reached the Pi
32 s late with 487 of 2,237 chunks slow, **on a 0.04 ms link**. That was read
at the time as the TTS engine producing below real time. It was the box
losing CPU to a stalling kernel, and it is the earliest symptom in the whole
night — about a minute after the oops.

## The missing container log

There is no TTS container log for the hang. The unit runs
`docker run --rm`, so the reboot removed the container and its logs with it;
`docker logs --tail 200 qwen3-tts-vc` at 02:45:09Z returned
`Error response from daemon: No such container`. No OOM, CUDA or
stuck-request evidence exists for that window and none can be recovered.

If that evidence is wanted for a future incident, the unit needs either a
logging driver that outlives the container or `--rm` dropped — a change to
`deploy/gx10-2/tts-qwen3-vc.service`, not made here.

## What this says about the pair bench

The gating question was whether the fault predates the night's work. On this
evidence **it does not**: it was triggered by running `mstflint` against the
ConnectX-7 at 02:30:36Z, and the box had been up and serving since
2026-09-06 23:30 without a kernel fault.

That is not the same as the box being sound. `mstflint` is the standard tool
for exactly the firmware inspection the pair bench will want, and on this
kernel and this card it took the machine down on its first use. **Until the
lockup's own brief answers why, `mstflint` should not be run on this box**,
and that is the finding the pair bench needs, not a general verdict on the
hardware.

Nobody in this session ran `mstflint`; the worker's own commands that night
were `systemctl`, `ss`, `ip`, `ethtool`, `ibdev2netdev`, `curl`, `ping`,
`journalctl` and `/sys` reads.
