#!/usr/bin/env bash
# Task 17 Part A.1 / D.1: network, PCIe and DMI probe on gx10-2.
# Mirrors the command set bench/01/sysinfo-net.txt used on gx10-1.
set -u
run() {
  echo ""
  echo "===== \$ $* ====="
  "$@" 2>&1 || echo "[exit $? -- command failed or not present]"
}
echo "# Task 17 network/PCIe/DMI probe"
echo "# host: $(hostname)  collected: $(date -Is)"
run lspci -nn
run bash -c 'lspci -vv -s 0007:01:00.0'
run ethtool enP7s7
run ethtool -i enP7s7
run ethtool wlP9s9
run bash -c 'ls /sys/class/net; echo "--- infiniband:"; ls /sys/class/infiniband 2>&1'
run bash -c "lsmod | grep -i -E 'mlx|ib_'"
run bash -c "journalctl -b --no-pager | grep -i -E 'mlx|connectx' | head -40"
run bash -c "journalctl -b --no-pager | grep -i mlx5"
run bash -c 'ls /sys/bus/pci/devices/'
run bash -c 'lspci -nn -d 15b3:'
run bash -c "journalctl -b --no-pager | grep -i -E 'connectx|qsfp|pciehp|hotplug'"
run bash -c 'ls /sys/bus/pci/slots/'
run bash -c 'for s in /sys/bus/pci/slots/*/; do echo "$s address=$(cat $s/address 2>/dev/null) power=$(cat $s/power 2>&1)"; done'
run bash -c 'for d in 0000:00:00.0 0002:00:00.0; do echo "$d runtime_status=$(cat /sys/bus/pci/devices/$d/power/runtime_status 2>&1) control=$(cat /sys/bus/pci/devices/$d/power/control 2>&1)"; done'
run bash -c 'cat /sys/class/dmi/id/bios_version /sys/class/dmi/id/bios_date /sys/class/dmi/id/board_name /sys/class/dmi/id/board_vendor /sys/class/dmi/id/product_name /sys/class/dmi/id/sys_vendor'
run bash -c 'cat /sys/class/dmi/id/product_serial 2>&1 || echo "(needs root)"'
run bash -c 'nvidia-smi --query-gpu=compute_cap,name,serial,uuid --format=csv'
run bash -c 'cat /etc/dgx-release 2>&1'
run ip -br addr
run ip route
