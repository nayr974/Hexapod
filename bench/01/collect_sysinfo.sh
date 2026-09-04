#!/usr/bin/env bash
# Task 01 Part A: system inventory. Every section is labelled with the command
# that produced it. Failures are recorded, not hidden.
set -u
run() {
  echo ""
  echo "===== \$ $* ====="
  "$@" 2>&1 || echo "[exit $? -- command failed or not present]"
}
echo "# Task 01 Part A system inventory"
echo "# host: $(hostname)  collected: $(date -Is)"
run uname -a
run cat /etc/os-release
run cat /etc/dgx-release
run lsb_release -a
run nvidia-smi
run bash -c 'nvidia-smi -q | head -80'
run nvidia-smi -q -d POWER,TEMPERATURE,CLOCK
run nvcc --version
run bash -c 'cat /usr/local/cuda/version.json 2>/dev/null'
run free -h
run df -h
run lsblk
run lscpu
run lsusb
run lsusb -t
run lspci
run ip link
run bash -c 'lshw -C network 2>/dev/null'
run bash -c 'iw list 2>/dev/null | grep -A12 "Supported interface modes"'
run bash -c 'python3 --version'
run bash -c 'which uv && uv --version'
run bash -c 'which docker && docker --version && docker info 2>&1 | head -30'
run bash -c 'dpkg -l | grep -i -E "nvidia-container|cuda-toolkit" | head -20'
run sensors
run bash -c 'for d in /sys/class/thermal/thermal_zone*; do [ -e "$d/type" ] && echo "$d $(cat $d/type) $(cat $d/temp 2>/dev/null)"; done'
run bash -c 'for d in /sys/class/hwmon/hwmon*; do echo "== $d name=$(cat $d/name 2>/dev/null)"; ls $d; done'
run bash -c 'ls -la /sys/class/power_supply/ ; for p in /sys/class/power_supply/*/; do echo "== $p"; cat $p/uevent 2>/dev/null; done'
