# task 19 window on gx10-2
window : 2026-09-07 13:40:00 .. 2026-09-07 13:55:00 (logging bounds; the brief's measured window sits inside)
host   : gx10-2   bind: 10.0.0.46 (Wi-Fi wlP9s9; enP7s7 has no carrier)
samples: 856 at 1 Hz

## requests seen, by peer
  tier-b-vllm: 847 lines, 845 from gx10-1 (10.0.0.44)
  tts-qwen3-vc: 0
0 lines, 0
0 from gx10-1 (10.0.0.44)
  stt-nemo-speech: 0
0 lines, 0
0 from gx10-1 (10.0.0.44)

## GPU over the window
  util.gpu  mean 3.4%  peak 96%
  power     mean 11.3 W  peak 26.4 W
  temp peak 44 C

## MemFree over the window (GB10: CUDA follows MemFree, not MemAvailable)
  min 40.97 GiB  mean 41.05 GiB  max 41.11 GiB
