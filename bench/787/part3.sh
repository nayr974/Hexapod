#!/bin/sh
# 787 Part 3 driver (gx10-2): each small VLM beside the live units, one at a time.
# $1 = arm name (P3a|P3b), $2 = model dir under /home/ryan/models/bench787.
W=/home/ryan/build/wt-787b; LOG=$W/bench/787/raw/part3_$1.txt
ts() { date -u +%FT%T.%3NZ; }
echo "$(ts) $1 $2 MemAvailable $(awk '/MemAvailable/{print $2}' /proc/meminfo) kB" >> $LOG
systemd-run --user --unit=small-memguard-bench787 --collect /bin/sh $W/bench/787/memguard_small.sh $W/bench/787/raw/memguard_$1.log
systemd-run --user --unit=small-vlm-bench787 --collect --working-directory=/home/ryan /bin/sh $W/bench/787/run_small.sh "$2"
i=0; until curl -sf -o /dev/null http://127.0.0.1:18420/v1/models; do i=$((i+1)); [ $i -gt 300 ] && break; sleep 3; done
echo "$(ts) engine ready=$([ $i -le 300 ] && echo yes || echo no) MemAvailable $(awk '/MemAvailable/{print $2}' /proc/meminfo) kB" >> $LOG
[ $i -le 300 ] && BENCH787_SCRATCH=$BENCH787_SCRATCH $BENCH787_SCRATCH/venv/bin/python -I $W/bench/787/arms787.py run $1 >> $LOG 2>&1
echo "$(ts) arm rc=$?" >> $LOG
journalctl --user -u small-vlm-bench787 --no-pager -o cat | grep -E "Model loading took|KV cache|non-default args|Error|error" | cut -c1-400 > $W/bench/787/raw/startlines_$1.log
systemctl --user stop small-vlm-bench787.service
systemctl --user stop small-memguard-bench787.service
echo "$(ts) engine stopped; MemAvailable $(awk '/MemAvailable/{print $2}' /proc/meminfo) kB" >> $LOG
