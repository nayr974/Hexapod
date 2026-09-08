# env.sh on the two boxes

`bench/24/env.sh` is one file, gx10-2's (commit 9e5f2ee), sourced on both boxes
as `source bench/24/env.sh <0|1>`; the rank and the host address come from the
argument, so the file is byte-identical on both checkouts and `git diff` between
them is empty by construction. What the diff cannot show is that the NIC and
RDMA names inside it are right on each box: each worker verifies them on its
own box (`ibdev2netdev`, `ip -br addr`) and records the verification in the
results, gx10-1's under `### Part C.1` → "Reconciliation". gx10-1's independently
written version is kept as `bench/24/gx10-1/env.sh.proposed` for the record.
