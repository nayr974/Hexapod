# gx10-1 attempt 1: what actually crossed the fabric, and the MERGE_NICS question

Raw: `bench/24/gx10-1/03-rdma-counters.txt` (three read-only snapshots of
`/sys/class/infiniband/<dev>/ports/1/counters/` taken during the boot).
Log: `bench/24/gx10-1/rank1-docker.log`.

## The unit: `port_rcv_data` / `port_xmit_data` are in 4-byte words, not bytes

The InfiniBand architecture defines `PortRcvData` and `PortXmitData` as

> the total number of data octets, **divided by 4**, received (transmitted) on
> all virtual lanes at the port

(IBTA vol. 1, PMA `PortCounters` attribute; the Linux `sysfs-class-infiniband`
ABI file exposes those attributes unchanged, and `mlx5` does not rescale them.)
So every figure in `03-rdma-counters.txt` must be **multiplied by 4** to get
bytes.

This box's own data confirms it, without needing the spec. At 05:08:00Z the
first snapshot caught the very first handshake packets on `rocep1s0f0`:

| counter | value |
|---|---|
| `port_rcv_data` | 348 |
| `port_rcv_packets` | 16 |
| `port_xmit_data` | 332 |
| `port_xmit_packets` | 15 |

If the unit were **4-byte words**: 348x4/16 = **87.0 bytes per received packet**,
332x4/15 = **88.5 bytes per transmitted packet**. Both are exactly the size of a
small RoCE v2 connection-management / RC-setup packet.
If the unit were **bytes**: 348/16 = **21.75 bytes per packet**, which is
impossible -- a RoCE v2 packet cannot be smaller than its own headers (BTH is
12 bytes, ICRC 4, plus UDP 8 and IP 20 before you count a single byte of
payload). The x4 reading is the only one that is physically possible.

`hw_counters/` on this driver (mlx5, fw 28.45.4028) offers
`rx_read_requests`, `rx_write_requests`, `out_of_buffer`, the CNP counters and
so on, but **no `rx_bytes`/`tx_bytes`**, so there is no second byte counter on
the device to cross-check against:

```
$ ls /sys/class/infiniband/rocep1s0f0/ports/1/hw_counters/
duplicate_request implied_nak_seq_err lifespan local_ack_timeout_err np_cnp_sent
np_ecn_marked_roce_packets out_of_buffer out_of_sequence packet_seq_err
req_cqe_error req_cqe_flush_error req_remote_access_errors
req_remote_invalid_request req_rnr_retries_exceeded req_transport_retries_exceeded
resp_cqe_error resp_cqe_flush_error resp_local_length_error
resp_remote_access_errors rnr_nak_retry_err roce_adp_retrans roce_adp_retrans_to
roce_slow_restart roce_slow_restart_cnps roce_slow_restart_trans rp_cnp_handled
rp_cnp_ignored rx_atomic_requests rx_dct_connect rx_icrc_encapsulated
rx_read_requests rx_write_requests
```

(The counters read 0 today: the box rebooted at 05:44:57Z and nothing has used
the fabric since.)

## The deltas, 05:10:57Z -> 05:16:41Z (344 s)

05:10:57Z is 10 s after "Loading weights took 183.50 seconds" and is the last
snapshot at which both HCAs were still essentially idle; 05:16:41Z is 2 s after
the last line the container ever wrote.

| HCA | direction | delta, 4-byte units | bytes | GiB | GB |
|---|---|---|---|---|---|
| `rocep1s0f0` (`enp1s0f0np0`, 192.168.200.1) | rcv | 2,709,733,176 | 10,838,932,704 | **10.09** | 10.84 |
| `rocep1s0f0` | xmit | 2,709,137,279 | 10,836,549,116 | **10.09** | 10.84 |
| `roceP2p1s0f0` (`enP2p1s0f0np0`, 192.168.201.1) | rcv | 2,733,135,620 | 10,932,542,480 | **10.18** | 10.93 |
| `roceP2p1s0f0` | xmit | 2,708,575,434 | 10,834,301,736 | **10.09** | 10.83 |
| **both HCAs** | **rcv** | | 21,771,475,184 | **20.28** | 21.77 |
| **both HCAs** | **xmit** | | 21,670,850,852 | **20.18** | 21.67 |
| **both HCAs** | **both** | | 43,442,326,036 | **40.46** | 43.44 |

Over 344 s that is **31.6 MB/s received per HCA** and **126 MB/s aggregate
across both rails and both directions** -- nowhere near the link, which is what
you would expect of TP-2 collectives during weight repack, the encoder profile
and the kernel warm-ups rather than a bulk transfer. Nothing here is a fabric
problem.

The `roceP2p1s0f0` counters started this window at exactly 0 (it had carried
nothing at all up to 05:10:57Z), so its delta is its absolute total.

Wrap check: the largest value read is 2,733,135,620, which is 63.6 % of
2^32-1. These are 32-bit PMA counters, so a longer run **will** wrap; a second
attempt should snapshot more often than every 6 minutes, or read the
64-bit extended counters if the firmware exposes them.

## Did both HCAs carry traffic? Yes, and almost exactly evenly

- receive: 10.839 GB on `rocep1s0f0` vs 10.933 GB on `roceP2p1s0f0` -- **0.86 %
  apart**
- transmit: 10.837 GB vs 10.834 GB -- **0.02 % apart**

Two rails carrying the same byte count to within 1 % is not coincidence; it is
NCCL striping one logical connection across a merged virtual device. So
`NCCL_IB_MERGE_NICS=1` (set in `bench/24/env.sh`, present verbatim in
`rank1-launch-command.txt`) **took effect**, and the dual-HCA fabric with
`NCCL_IB_GID_INDEX` left unset worked. **The fabric is not the failure.**

## About the missing "Skipping makeVDevice" line -- read this carefully

`NET/IB : Skipping makeVDevice, NCCL_IB_MERGE_NICS=0` is the line NCCL prints
when merging is off. It is **not** in `rank1-docker.log`. The string is real --
it is in the shipped library:

```
$ strings /home/ryan/venvs/vllm/lib/python3.12/site-packages/nvidia/nccl/lib/libnccl.so.2 \
    | grep -i 'makeVDevice, NCCL_IB_MERGE_NICS'
NET/IB : Skipping makeVDevice, NCCL_IB_MERGE_NICS=0
```

(host copy, NCCL 2.29.7; the container's NCCL could not be checked because
nothing may be run in it.)

But that message is emitted at NCCL's **INFO** level, and we launched with
`NCCL_DEBUG=WARN`. In fact `rank1-docker.log` contains **no NCCL output
whatsoever** -- not one `NET/IB`, `Ring`, `Channel` or `Connected` line; the
only line in all 63 that even says "nccl" is

```
(Worker pid=332) INFO 09-08 05:02:55 [parallel_state.py:1638] world_size=2 rank=1 local_rank=0 distributed_init_method=tcp://192.168.200.2:29521 backend=nccl
```

which is vLLM's own print, not NCCL's. So the absence of the skip line is
exactly what `NCCL_DEBUG=WARN` produces whether merging happened or not: it is
**consistent with** merging but proves nothing on its own. The proof is the
counter symmetry above. If attempt 2 wants the line-level confirmation as well,
it costs one environment variable: `NCCL_DEBUG=INFO` with
`NCCL_DEBUG_SUBSYS=INIT,NET` for the first boot only.

## What the traffic tells us about the failure

Nothing crossed the fabric after 05:16:41Z that we can see, because that is the
last snapshot the box was able to take. The counters up to that point are
healthy and balanced, `port_rcv_errors`, `port_xmit_discards` and the CNP/retry
hw_counters were never observed non-zero in the snapshots taken, and the ranks
had been talking for nine minutes. The four `mlx5_core ... Link down` lines in
the kernel log at 05:41:09-05:41:51Z (see `04-prev-boot-kernel.txt`) are gx10-2
being hard-powered by Ryan, 25 minutes **after** this box had already stopped
scheduling userspace -- an effect of the failure, not a cause.
