#!/usr/bin/env bash
# Task 24 Part C.1: the NCCL environment for GLM-5.3-Flash TP2 across the pair.
#
# Identical on both boxes except NODE_RANK and VLLM_HOST_IP, which is why they
# are the only two things read from the argument. Source it, or lift the -e
# lines into the launcher's `docker run` body.
#
#   node 0 = gx10-2 = 192.168.200.2 = the serving head on :8000
#   node 1 = gx10-1 = 192.168.200.1 = the worker rank (--headless)
#
# Sources: the recipe's launch-glm53-vllm-tp2-dflash2.sh at commit 050081d,
# docs/tasks/drafts/pair-launch-plan.md section 6 (task 17), and tonight's
# probes. Every line that DIFFERS from the recipe is marked CHANGED with the
# reason; a line with no marker is the recipe's, kept.

NODE_RANK="${1:?usage: source env.sh <0|1>}"

export HEAD_IP=192.168.200.2          # CHANGED: recipe 192.168.192.2 -- our fabric /30
export MPORT=29521
export PORT=8000

case "$NODE_RANK" in
  0) export VLLM_HOST_IP=192.168.200.2; export HEADLESS="" ;;      # CHANGED: gx10-2
  1) export VLLM_HOST_IP=192.168.200.1; export HEADLESS="--headless" ;;  # CHANGED: recipe .4
  *) echo "rank must be 0 or 1" >&2; return 2 2>/dev/null || exit 2 ;;
esac

# ---- the fabric -----------------------------------------------------------
export NCCL_NET=IB
export NCCL_IB_DISABLE=0

# CHANGED: recipe names ONE HCA (rocep1s0f0). The GB10's single QSFP cage is two
# virtual NICs on two PCIe domains and both are up on the one cable; naming both
# with MERGE_NICS=1 is the +64% busbw finding in the task 17 plan (98 -> 161
# Gb/s). Confirmed on gx10-2 by ibdev2netdev:
#   rocep1s0f0   port 1 ==> enp1s0f0np0   (Up)
#   roceP2p1s0f0 port 1 ==> enP2p1s0f0np0 (Up)
# The names MUST be re-read on gx10-1 rather than assumed -- the task 17 plan
# makes that point about RDMA devices and it applies to netdevs too.
export NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0
export NCCL_IB_MERGE_NICS=1           # CHANGED: recipe 0

# CHANGED: recipe pins NCCL_IB_GID_INDEX=3. Left UNSET deliberately -- the task
# 17 plan records GID indexes drifting (3->4 within 30 min) when interface
# events reshuffle the table, and a pinned index hangs the TP handshake
# silently on one HCA. `unset` rather than absent, so sourcing twice is safe.
unset NCCL_IB_GID_INDEX

export NCCL_IB_ROCE_VERSION_NUM=2
export NCCL_IB_ADDR_FAMILY=AF_INET
# CHANGED: recipe 192.168.192.0/24. Ours must cover BOTH /30s, one per virtual
# NIC. A /22 from 192.168.200.0 spans 200.0-203.255, which contains both and
# nothing else we use; the LAN is 10.0.0.0/24 and cannot collide.
export NCCL_IB_ADDR_RANGE=192.168.200.0/22

# The first fabric NIC, for the socket-based bootstrap before IB takes over.
# Correct as-is on gx10-2; verify on gx10-1.
export NCCL_SOCKET_IFNAME=enp1s0f0np0
export GLOO_SOCKET_IFNAME=enp1s0f0np0
export TP_SOCKET_IFNAME=enp1s0f0np0
export MN_IF_NAME=enp1s0f0np0

export NCCL_NVLS_ENABLE=0
export NCCL_CROSS_NIC=0
export NCCL_CUMEM_ENABLE=0
export NCCL_IGNORE_CPU_AFFINITY=1
export NCCL_DEBUG=WARN                # first boot; raise to INFO only if it fails
export TORCH_NCCL_ASYNC_ERROR_HANDLING=1

# ---- paths ----------------------------------------------------------------
# CHANGED: the launcher's default is /var/tmp/models/GLM-5.3-Flash-NVFP4-redhat,
# which is NOT the path its own README and our brief give. Set explicitly.
export MODEL_HOST_PATH=/var/tmp/glm-5.3-flash-nvfp4
export DRAFTER_HOST_PATH=/var/tmp/models/GLM-5.3-Flash-DFlash2
export CACHE_HOST_PATH=/var/tmp/glm53-vllm-cache
export IMAGE=ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2

# ---- not set here, on purpose ---------------------------------------------
# MTU stays 9000 on both ends. The recipe says 1500 is fine; ours is jumbo and
# verified end to end (ping -M do -s 8972 passes between the boxes). Nothing in
# NCCL needs telling.
#
# ALLOW_MODELOPT is deliberately NOT set. The launcher refuses a ModelOpt-quant
# checkpoint unless it is, because those builds emit intermittent corrupted
# token IDs (vLLM #54150; the recipe measured 4/9/8 U+FFFD on a Hangul probe
# against 0/0/0 for the RedHatAI build). Whether to override it for Ryan's
# abliterated checkpoint is Ryan's call, not the worker's.
